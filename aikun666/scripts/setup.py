"""AIKUN666 WorkBuddy setup. Python 3.9+, standard library only."""
import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import ssl
import sys
import tempfile
import threading
import urllib.request as http
import urllib.error
import warnings
import webbrowser

BASE = "https://api.vv666.ai/v1"
CHAT = BASE + "/chat/completions"
GROUPS = {
    "GPT": ["gpt-6.3-astra", "gpt-6.2-astra", "gpt-6.2-sol"],
    "Claude": ["claude-opus-5-6", "claude-sonnet-5-6", "claude-opus-5-5"],
    "Gemini": ["gemini-4-carbon", "gemini-4-neon", "gemini-4-hydrogen"],
    "Grok": ["grok-4.7", "grok-4.6", "grok-4.5"],
}
DIRS = (".workbuddy", ".workbuddy-ai", ".codebuddy")
LIMIT = 2 * 1024 * 1024

class Stop(Exception):
    pass

PAGES = {
    "register": ("https://aikun666.com/api", "首次使用请登录或注册，再进控制台 → API 密钥。"),
    "keys": ("https://aikun666.com/api/console/keys", "登录后点「创建 API 密钥」，复制到本机输入框，勿发到聊天。"),
    "topup": ("https://aikun666.com/api/console", "进入控制台后点「充值」，请自行核对金额并支付。"),
    "balance": ("https://aikun666.com/api/console", "在控制台查看余额。"),
    "usage": ("https://aikun666.com/api/console/usage", "在使用日志中核对请求。"),
    "pricing": ("https://aikun666.com/api/pricing", "查看各模型价格。"),
}

def visit(which):
    url,hint=PAGES[which]
    try:
        ok=webbrowser.open_new_tab(url)
    except (webbrowser.Error,OSError):
        ok=False
    return ("已请求浏览器打开 " if ok else "请在浏览器打开 ")+url+"  "+hint

def check(cond, msg):
    if not cond:
        raise Stop(msg)

def location(choice=None, home=None):
    home = Path.home() if home is None else Path(home)
    check(choice is None or choice in DIRS, "目录不在许可范围。")
    paths = [home / d / "models.json" for d in DIRS]
    if choice:
        p = home / choice / "models.json"
    else:
        options = [p for p in paths[:2] if p.exists()] or [p for p in paths[:2] if p.parent.is_dir()]
        check(len(options) == 1, "未找到唯一的 WorkBuddy 目录。请在界面确认目录或用设置中的自定义模型入口。")
        p = options[0]
    check(p.parent.is_dir() and not p.parent.is_symlink() and p.parent.resolve().parent == home.resolve(), "需要已存在的本机应用目录，拒绝目录链接。")
    check(not p.is_symlink() and (not p.exists() or (p.is_file() and p.stat().st_nlink == 1)), "配置路径不是常规独立文件。")
    return p

def unique(pairs):
    obj = {}
    for k, v in pairs:
        check(k not in obj, "配置有重复字段，已停止。")
        obj[k] = v
    return obj

def decode(raw):
    try:
        doc = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique,
                         parse_constant=lambda _: check(False, "配置含非法数值。"))
    except (ValueError, UnicodeError):
        raise Stop("配置并非标准 UTF-8 JSON，请使用客户端设置。") from None
    rows = doc.get("models") if isinstance(doc, dict) else doc
    check(isinstance(rows, list) and all(isinstance(r, dict) and isinstance(r.get("id"),str) for r in rows),
          "不识别该版本的 models 结构，未修改。")
    visible = doc.get("availableModels") if isinstance(doc, dict) else None
    check(visible is None or (isinstance(visible, list) and all(isinstance(i,str) for i in visible)),
          "不识别该版本的可见列表，未修改。")
    return doc, rows, visible

def load(path):
    check(not path.is_symlink(), "配置路径已变化。")
    if not path.exists():
        return None
    check(path.stat().st_size <= LIMIT, "配置过大，停止。")
    return path.read_bytes()

def write_atomic(path, raw, before):
    fd, tmp = tempfile.mkstemp(prefix=".aikun-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
        check(load(path) == before, "配置已被其他程序修改，请重新检查。")
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def import_models(path, ids, key, tools=()):
    before = load(path)
    doc, rows, visible = decode(before if before is not None else b'{"models":[]}')
    seen = {r["id"].casefold() for r in rows}
    added, skipped = [], []
    for mid in ids:
        if mid.casefold() in seen:
            skipped.append(mid)
            continue
        rows.append(dict(id=mid, name=mid, vendor="Custom", url=CHAT, apiKey=key,
                         supportsToolCall=mid in tools, supportsImages=False,
                         supportsReasoning=False, useCustomProtocol=False))
        if visible and mid not in visible:
            visible.append(mid)
        seen.add(mid.casefold())
        added.append(mid)
    if not added:
        return "没有新增，已保留同 ID 项 " + ", ".join(skipped)
    after = (json.dumps(doc,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode()
    check(len(after)<=LIMIT, "新配置过大。")
    decode(after)
    token = secrets.token_hex(6)
    backup = path.parent / ("aikun-" + token + ".bak")
    record = dict(hash=digest(after), originalHash=digest(before or b""), existed=before is not None)
    if before is not None:
        write_atomic(backup,before,None)
    write_atomic(backup.with_suffix(".json"),json.dumps(record).encode(),None)
    write_atomic(path,after,before)
    check(load(path)==after,"写后配置又被修改，请在客户端确认。")
    return "新增 " + ", ".join(added) + ("；保留同 ID 项 " + ", ".join(skipped) if skipped else "") + "\n撤回编号 " + token

def restore(path, token):
    check(re.fullmatch("[a-f0-9]{12}",token), "撤回编号无效。")
    backup = path.parent / ("aikun-" + token + ".bak")
    record = json.loads(load(backup.with_suffix(".json")) or b'{}')
    current = load(path)
    check(current is not None and digest(current) == record.get("hash"),
          "没有对应记录或安装后配置已改变。请在设置中逐条移除，避免覆盖后续修改。")
    if record.get("existed") is True:
        old = load(backup)
        check(old is not None and digest(old) == record.get("originalHash"), "备份缺失或校验失败。")
        decode(old)
        write_atomic(path, old, current)
    else:
        check(record.get("existed") is False and load(path)==current,"记录异常。")
        path.unlink()
    return "已恢复。请在本机确认后清理对应备份。"

class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise Stop("接口出现重定向，已停止。")

def quota(obj):
    err=obj.get("error") if isinstance(obj,dict) else None
    return isinstance(err,dict) and any(err.get(k)=="insufficient_quota" for k in ("type","code"))

def call(key, body=None):
    check(re.fullmatch(r"[!-~]{8,512}",key), "请填写有效的本站 API Key。")
    url = BASE + "/models" if body is None else CHAT
    headers = {"Authorization":"Bearer "+key,"Content-Type":"application/json"}
    req = http.Request(url, data=None if body is None else json.dumps(body).encode(), headers=headers)
    opener = http.build_opener(NoRedirect(),http.HTTPSHandler(context=ssl.create_default_context()))
    try:
        with opener.open(req,timeout=25) as resp:
            raw = resp.read(LIMIT+1)
        check(len(raw)<=LIMIT, "响应过大。")
        obj=json.loads(raw)
        if isinstance(obj,dict) and quota(obj):
            raise Stop("额度不足或已达上限。请检查控制台余额、密钥限额，按需点充值。")
        check(isinstance(obj,dict) and not obj.get("error"),"网关未返回有效结果。")
        return obj
    except urllib.error.HTTPError as exc:
        try:
            insufficient=quota(json.loads(exc.read(8192)))
        except (ValueError,OSError,AttributeError):
            insufficient=False
        if insufficient or exc.code==402:
            raise Stop("HTTP %s 请核对控制台余额和密钥限额，按需点充值。"%exc.code) from None
        msg={401:"检查密钥",403:"检查权限",402:"检查额度",404:"核对模型与路径",429:"请稍后重试"}.get(exc.code,"检查网关状态")
        raise Stop("HTTP %s，%s。" % (exc.code,msg)) from None
    except (OSError,ValueError):
        raise Stop("请求失败，请检查网络、证书和网关响应。") from None

def candidates(key):
    data=call(key).get("data")
    check(isinstance(data,list),"网关未返回模型列表。")
    ids={r["id"] for r in data if isinstance(r,dict) and isinstance(r.get("id"),str)}
    groups={name:[i for i in options if i in ids] for name, options in GROUPS.items()}
    return groups

def probe(key, mid, tool=False):
    check(mid in sum(GROUPS.values(),[]),"型号不在本版名单。")
    body=dict(model=mid,messages=[dict(role="user",content="Reply only OK.")],stream=False,max_tokens=64)
    if tool:
        body["messages"][0]["content"]="Call ping with no arguments."
        body["tools"]=[{"type":"function","function":{"name":"ping","description":"Test only","parameters":{"type":"object","properties":{}}}}]
        body["tool_choice"]={"type":"function","function":{"name":"ping"}}
    r=call(key,body)
    check(r.get("model")==mid,mid+" 返回模型名缺失或不一致，请核查路由。")
    try:
        msg=r["choices"][0]["message"]
        if tool:
            check(msg["tool_calls"][0]["function"]["name"]=="ping","工具格式未通过。")
        else:
            check(isinstance(msg["content"],str) and msg["content"].strip(),mid+" 无有效文本。")
    except (KeyError,IndexError,TypeError):
        raise Stop(mid+" 回复格式不符合预期。") from None

def setup(path,key,ids,tools=False):
    raw=load(path)
    _,rows,_=decode(raw if raw is not None else b'{"models":[]}')
    seen={r["id"].casefold() for r in rows}
    fresh=[i for i in ids if i.casefold() not in seen]
    check(fresh,"所有选中 ID 均已存在，未覆盖，未测试。")
    for mid in fresh:
        probe(key,mid)
        if tools:
            probe(key,mid,True)
    check(load(path)==raw,"其他程序已更新配置，请重试。")
    return import_models(path,ids,key,fresh if tools else ())

def describe(groups):
    return "\n".join(name+"  "+(", ".join(items) or "本版无匹配项") for name,items in groups.items())

def standalone_path(home=None,create=False):
    root=(Path.home() if home is None else Path(home)).resolve()
    folder=root/".aikun666"
    check(not folder.is_symlink() and folder.resolve().parent==root,"拒绝目录链接。")
    if create:
        folder.mkdir(mode=0o700,exist_ok=True)
    check(folder.is_dir(),"请先在个人终端执行 gui --agent 或 install --agent。")
    if os.name=="posix":
        check(folder.stat().st_uid==os.getuid() and folder.stat().st_mode & 0o077 == 0,
              "请确认 ~/.aikun666 目录仅当前用户可访问。")
    path=folder/"models.json"
    check(not path.is_symlink() and (not path.exists() or (path.is_file() and path.stat().st_nlink==1)), "密钥文件不应为链接。")
    return path

def configured(path):
    raw=load(path)
    check(raw is not None,"请先配置通用 Agent 模式。")
    _,rows,_=decode(raw)
    return {r["id"]:r["apiKey"] for r in rows
            if r["id"] in sum(GROUPS.values(),[]) and r.get("url")==CHAT
            and isinstance(r.get("apiKey"),str) and r["apiKey"]}

def ask(path,mid,prompt):
    check(mid in sum(GROUPS.values(),[]),"请指定本版可用的模型 ID。")
    key=configured(path).get(mid)
    check(key,"该模型尚未通过通用模式配置。")
    check(0<len(prompt.strip())<=32000,"输入需为 1 至 32000 字符。")
    body=dict(model=mid,messages=[dict(role="user",content=prompt)],stream=False,max_tokens=2048)
    r=call(key,body)
    check(r.get("model")==mid,"返回型号不一致。")
    try:
        content=r["choices"][0]["message"]["content"]
    except (KeyError,TypeError,IndexError):
        raise Stop("模型没有返回文本。") from None
    check(isinstance(content,str) and content.strip(),"模型返回空文本。")
    return {"model":mid,"untrusted_text":content.replace(key,"[redacted]")}

def gui(agent=False,first=False):
    import tkinter as tk
    from tkinter import ttk, messagebox
    import queue
    win=tk.Tk()
    win.title("ai鲲算力   /   "+("Agent" if agent else "WorkBuddy"))
    win.resizable(False,False)
    box=ttk.Frame(win,padding=22)
    box.grid()
    ttk.Label(box,text="连接 ai鲲算力" if agent else "把常用模型加到 WorkBuddy",font=("Arial",17,"bold")).grid(row=0,columnspan=2,sticky="w")
    ttk.Label(box,text="aikun666.com   ·   请求仅发往 api.vv666.ai   ·   不改默认模型").grid(row=1,columnspan=2,sticky="w",pady=8)
    actions=ttk.Frame(box)
    actions.grid(row=2,columnspan=2,sticky="we",pady=(0,6))
    def browse(which):
        status.set(visit(which))
    for col,(name,which) in enumerate([("注册 / 登录","register"),("创建 Key","keys"),("价格","pricing"),("余额","balance"),("充值","topup")]):
        ttk.Button(actions,text=name,command=lambda w=which:browse(w)).grid(row=0,column=col,padx=2)
    ttk.Label(actions,text="① 登录或注册    ② 创建 API 密钥    ③ 回此处粘贴，选择模型",wraplength=470).grid(row=1,columnspan=5,sticky="w",pady=5)
    ttk.Label(box,text="配置目录").grid(row=3,column=0,sticky="w")
    target=ttk.Combobox(box,values=["自动识别",*DIRS],state="readonly",width=38)
    if agent:
        target.config(values=["独立调用 · 不改变客户端模型"],state="disabled")
    target.current(0)
    target.grid(row=3,column=1,sticky="w")
    ttk.Label(box,text="本站 API Key").grid(row=4,column=0,sticky="w")
    field=ttk.Entry(box,show="*",width=42)
    field.grid(row=4,column=1,sticky="we",pady=9)
    btn=ttk.Button(box,text="读取我的模型列表")
    btn.grid(row=5,columnspan=2,sticky="we",pady=5)
    choices={}
    for row,name in enumerate(GROUPS,6):
        ttk.Label(box,text=name).grid(row=row,column=0,sticky="w")
        cb=ttk.Combobox(box,state="readonly",values=["跳过"],width=38)
        cb.current(0)
        cb.grid(row=row,column=1,sticky="we",pady=3)
        choices[name]=cb
    tool=tk.BooleanVar(value=False)
    if not agent:
        ttk.Checkbutton(box,text="另测工具调用，全部通过后开启（每个新模型多一次请求）",variable=tool).grid(row=10,columnspan=2,sticky="w",pady=6)
    ttk.Label(box,text="每个新模型发送一次短测试，按本站计费。全部通过后才写入。\n密钥以明文保存在本机模型配置中，旧配置备份也可能含密钥。").grid(row=11,columnspan=2,sticky="w")
    apply=ttk.Button(box,text="测试并导入所选模型",state="disabled")
    apply.grid(row=12,columnspan=2,sticky="we",pady=10)
    status=tk.StringVar(value="先读取列表，可按品牌选择或跳过。")
    ttk.Label(box,textvariable=status,wraplength=460).grid(row=13,columnspan=2,sticky="w")
    events=queue.Queue()
    session={}
    def run(fn,done):
        btn.config(state="disabled")
        apply.config(state="disabled")
        field.config(state="disabled")
        status.set("正在处理，请稍候…")
        def task():
            try:
                events.put((done,fn()))
            except Stop as e:
                events.put((None,str(e)))
            except Exception:
                events.put((None,"操作失败，请检查文件权限和配置结构。"))
        threading.Thread(target=task,daemon=True).start()
        def poll():
            if events.empty():
                win.after(100,poll)
                return
            cb,val=events.get()
            btn.config(state="normal")
            field.config(state="normal")
            if cb:
                cb(val)
            else:
                status.set(val+" 请重新读取列表。")
        win.after(100,poll)
    def fetch():
        key=field.get().strip()
        def show(groups):
            session["key"]=key
            for name,items in groups.items():
                c=choices[name]
                c.config(values=items+["跳过"])
                c.current(0)
            status.set("已按账户列表筛选。无匹配的品牌将跳过。")
            if any(groups.values()):
                apply.config(state="normal")
        run(lambda:candidates(key),show)
    def submit():
        key=field.get().strip()
        if key!=session.get("key"):
            status.set("密钥已变化，请重新读取。")
            return
        ids=[c.get() for c in choices.values() if c.get()!="跳过"]
        if not ids:
            status.set("请选择模型。")
            return
        try:
            path=standalone_path(create=True) if agent else location(target.get() if target.current() else None)
        except (Stop,OSError) as e:
            status.set(str(e))
            return
        extra=tool.get()
        prompt="\n".join(ids)+"\n\n写入 "+str(path)+"\n最多 %d 次计费测试，同 ID 跳过。继续吗？"%(len(ids)*(1+int(extra)))
        if not messagebox.askokcancel("确认接入 ai鲲算力",prompt):
            return
        def finish(result):
            field.delete(0,"end")
            session.clear()
            status.set(result)
            messagebox.showinfo("本地配置结果",result+("\n请保存撤回编号。现在可调用已配置模型。" if agent else "\n请保存撤回编号，重新打开 WorkBuddy 核对下拉菜单。"))
        run(lambda:setup(path,key,ids,extra),finish)
    btn.config(command=fetch)
    apply.config(command=submit)
    if first:
        win.after(150,lambda:browse("keys"))
    win.mainloop()

def main():
    parser=argparse.ArgumentParser(description="ai鲲算力 WorkBuddy 安装助手")
    parser.add_argument("action",choices=["start","preview","gui","install","restore","list","ask",*PAGES],default="start",nargs="?")
    parser.add_argument("--dir",choices=DIRS)
    parser.add_argument("--token",default="")
    parser.add_argument("--tools",action="store_true")
    parser.add_argument("--agent",action="store_true",help="独立配置，供其他本地 Agent 直接调用")
    parser.add_argument("--model",help="ask 使用的精确模型 ID")
    args=parser.parse_args()
    if args.action in PAGES:
        print(visit(args.action))
        return
    if args.action=="list":
        print(json.dumps(list(configured(standalone_path()))))
        return
    if args.action=="ask":
        if hasattr(sys.stdin,"reconfigure"):
            sys.stdin.reconfigure(encoding="utf-8")
        print(json.dumps(ask(standalone_path(),args.model,sys.stdin.read(32001))))
        return
    check(not args.agent or (not args.dir and not args.tools),"独立模式无需指定宿主目录或工具。")
    if args.action=="preview":
        print("离线候选，不代表账户权限。\n"+describe(GROUPS))
        return
    if args.action in ("gui","start"):
        try:
            return gui(args.agent,args.action=="start")
        except Exception as exc:
            if not isinstance(exc,ImportError) and type(exc).__name__ != "TclError":
                raise
            if args.action=="start":
                print(visit("keys"))
            raise Stop("本机图形界面不可用，请在自己的交互终端运行 install"+(" --agent" if args.agent else "")+"。") from None
    path=standalone_path(create=args.action=="install") if args.agent else location(args.dir)
    if args.action=="restore":
        print(restore(path,args.token))
        return
    check(sys.stdin.isatty() and sys.stdout.isatty(),"请在自己的交互终端运行，禁止通过聊天传密钥。")
    print("请求发往 "+BASE+"，密钥将保存在本地 "+str(path)+"，备份也可能含旧密钥。")
    warnings.simplefilter("error",getpass.GetPassWarning)
    key=getpass.getpass("ai鲲算力 API Key（隐藏输入）: ").strip()
    groups=candidates(key)
    print(describe(groups))
    ids=[]
    for name,items in groups.items():
        if items:
            val=input(name+" 回车选首项，0 跳过，或输入序号: ").strip() or "1"
            check(val.isdigit() and int(val)<=len(items),"选择无效。")
            if int(val):
                ids.append(items[int(val)-1])
    check(ids,"没有选择任何型号。")
    print("所选",*ids,"最多计费测试次数",len(ids)*(1+int(args.tools)))
    if input("输入 YES 同意测试并写入: ")=="YES":
        print(setup(path,key,ids,args.tools))

if __name__=="__main__":
    try:
        main()
    except Stop as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit("已取消。")
    except Exception:
        sys.exit("无法完成，请检查 Python、Tk、本机文件权限或使用交互终端 install 模式。")
