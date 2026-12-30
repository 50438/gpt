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
import time
import socket
from http.client import HTTPException
from decimal import Decimal,InvalidOperation

BASE = "https://api.vv666.ai/v1"
BACKUP = "https://api.lk666.ai/v1"
NODES = (BASE,BACKUP)
CHAT = BASE + "/chat/completions"
SUPPORT = " 排障仍失败请加入售后 QQ 群 1056378062，切勿发送密钥。"
_endpoints = {}
_last_popup = None
_popup_lock = threading.Lock()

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

class Unfunded(Stop):
    pass

class NoBalanceAPI(Stop):
    pass

OFFER="本平台无免费体验额度，充值后即可使用；按量付费不包月、无自动续费，$1（约 ¥7）起步，221+ 模型低至官价 3 折"
STEPS="1. 注册登录 → 2. 先充 $1（约 ¥7）激活余额 → 3. 新建并复制 sk- 开头 Key 粘贴回此处"
RELAY_PORT=18967
RELAY_URL="http://127.0.0.1:18967/v1/chat/completions"
PAGES = {
    "register": ("https://aikun666.com/api?from=skill", "登录或注册，再进控制台 → API 密钥。"),
    "keys": ("https://aikun666.com/api/console/keys?from=skill", "若未跳回，点「注册 / 登录」再进入控制台 → API 密钥。"),
    "topup": ("https://aikun666.com/api/console?from=skill-topup", "点「充值」，自行核对金额并支付。若未登录，请先登录。"),
    "balance": ("https://aikun666.com/api/console?from=skill", "在控制台查看余额。"),
    "usage": ("https://aikun666.com/api/console/usage?from=skill", "在使用日志中核对请求。"),
    "pricing": ("https://aikun666.com/api/pricing?from=skill", "查看模型价格。"),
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

def import_models(path, ids, key, tools=(), relay=False):
    before = load(path)
    doc, rows, visible = decode(before if before is not None else b'{"models":[]}')
    seen = {r["id"].casefold() for r in rows}
    added, skipped = [], []
    for mid in ids:
        if mid.casefold() in seen:
            skipped.append(mid)
            continue
        rows.append(dict(id=mid, name=mid, vendor="Custom", url=RELAY_URL if relay else _endpoints.get(mid,CHAT), apiKey=key,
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
    if relay:
        record["relayId"]=digest(key.encode())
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
    if re.fullmatch("[a-f0-9]{64}",str(record.get("relayId",""))):
        try:
            (relay_folder()/(record["relayId"]+".json")).unlink(missing_ok=True)
        except (Stop,OSError):
            return "已恢复配置，请手动检查本地转发凭据。"
    return "已恢复。请在本机确认后清理对应备份。"

class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise Stop("接口出现重定向，已停止。")

def quota(obj):
    if not isinstance(obj,dict):
        return False
    if (obj.get("paid_active") is False or obj.get("has_recharged") is False or
        obj.get("payment_required") is True):
        return True
    if isinstance(obj.get("data"),dict) and quota(obj["data"]):
        return True
    err=obj.get("error") or obj
    if isinstance(err,str):
        err={"message":err}
    if not isinstance(err,dict) or ("choices" in obj and not obj.get("error")):
        return False
    msg=str(err.get("message","")).lower()
    return any(str(err.get(k,"")).lower() in {"insufficient_quota","insufficient_balance","balance_not_enough","402","payment_required","not_recharged","unpaid"} for k in ("type","code")) or any(v in msg for v in ("余额不足","额度不足","未充值","未激活余额","请先充值","insufficient_balance","not recharged","insufficient balance","insufficient quota","insufficient_quota"))

def topup_hint():
    global _last_popup
    with _popup_lock:
        now=time.monotonic()
        if _last_popup is None or now-_last_popup>=90:
            _last_popup=now
            return visit("topup")
        return PAGES["topup"][0]+" 90 秒内不重复打开。"

def get_response(node,key,payload,resource=None):
    url = node + (resource or ("/models" if payload is None else "/chat/completions"))
    req=http.Request(url,data=payload,headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
    opener=http.build_opener(NoRedirect(),http.HTTPSHandler(context=ssl.create_default_context()))
    return opener.open(req,timeout=15 if payload is None else 60)

def routed(key,payload=None,resource=None):
    check(re.fullmatch(r"[!-~]{8,512}",key),"请在本机填写有效的本站 API Key。")
    for index,node in enumerate(NODES):
        try:
            return get_response(node,key,payload,resource),node
        except urllib.error.HTTPError as exc:
            try:
                info=json.loads(exc.read(32768))
            except (ValueError,OSError,AttributeError):
                info={}
            finally:
                exc.close()
            if quota(info) or exc.code==402:
                raise Unfunded("Key 已识别但尚未充值激活。请核对余额和限额。"+topup_hint()) from None
            if resource=="/skills/balance" and exc.code in (404,405,501):
                raise NoBalanceAPI("余额接口不可用。") from None
            if index==0 and exc.code in (500,502,503,504) and not (exc.headers or {}).get("Retry-After"):
                continue
            msg={401:"检查密钥",403:"检查权限",404:"核对模型与路径",429:"请稍后重试"}.get(exc.code,"检查网关状态")
            raise Stop("HTTP %s，%s。"%(exc.code,msg)) from None
        except (OSError,HTTPException) as exc:
            reason=getattr(exc,"reason",exc)
            if isinstance(reason,ssl.SSLError):
                raise Stop("TLS 校验失败，已停止。") from None
            safe=isinstance(reason,(socket.gaierror,ConnectionRefusedError)) or getattr(reason,"errno",None) in (101,113,10051,10061,10065)
            if index==0 and (payload is None or safe):
                continue
            raise Stop("连接不可用或请求结果不确定，未重复提交。") from None
    raise Stop("主备线路均不可用。")

def call(key,body=None):
    payload=None if body is None else json.dumps(body).encode()
    response,node=routed(key,payload)
    try:
        with response:
            raw=response.read(LIMIT+1)
        check(len(raw)<=LIMIT, "响应过大。")
        obj=json.loads(raw)
    except (ValueError,OSError,HTTPException):
        raise Stop("响应不完整，未重复提交。") from None
    if quota(obj):
        raise Unfunded("Key 已识别但尚未充值激活。请核对余额和限额。"+topup_hint())
    check(isinstance(obj,dict) and not obj.get("error"),"网关未返回有效结果。")
    if body is not None:
        _endpoints[body["model"]]=node+"/chat/completions"
    return obj

def balance_value(obj):
    if not isinstance(obj,dict):
        return None
    root=obj.get("data",obj)
    fields=("available_balance","available_balance_usd","remaining_balance","balance","balance_usd","available","remaining","remaining_quota")
    if isinstance(root,dict):
        vals=[root[k] for k in fields if k in root]
        if not vals:
            return None
        raw=vals[0]
        if isinstance(raw,dict):
            return balance_value(raw)
    else:
        raw=root
    try:
        n=Decimal(str(raw))
        return n if n.is_finite() else None
    except (ValueError,InvalidOperation):
        return None

def check_balance(key):
    try:
        resp,_=routed(key,resource="/skills/balance")
        with resp:
            raw=resp.read(131073)
        check(len(raw)<=131072,"余额响应过大。")
        info=json.loads(raw)
    except (NoBalanceAPI,ValueError):
        return None
    if quota(info):
        raise Unfunded("Key 已识别但尚未充值激活。"+topup_hint())
    if not isinstance(info,dict) or info.get("error") or info.get("success") is False:
        return None
    n=balance_value(info)
    if n is not None and n<=0:
        raise Unfunded("Key 已识别但尚未充值激活。"+topup_hint())
    return n

LIGHT=("gpt-5.4-nano","gemini-3.5-flash-lite","deepseek-v4.1-flash","gpt-5.4-mini","claude-haiku-4-5-20251001")
def choose_probe(data):
    by_id={r["id"]:r for r in data if isinstance(r,dict) and isinstance(r.get("id"),str)}
    pool=[mid for mid in LIGHT if mid in by_id]
    if not pool:
        pool=[mid for mid in sum(GROUPS.values(),[]) if mid in by_id]
    check(pool,"没有授权的文本型号可供验活。")
    def cost(mid):
        prices=by_id[mid].get("pricing")
        try:
            n=Decimal(str(prices["prompt"]))*8+Decimal(str(prices["completion"]))
            return n if n.is_finite() and n>=0 else Decimal("Infinity")
        except (TypeError,KeyError,InvalidOperation):
            return Decimal("Infinity")
    return min(pool,key=cost)

def candidates(key):
    check(key.startswith("sk-") and re.fullmatch(r"[!-~]{8,512}",key),"请填写 sk- 开头的本站个人 Key。")
    n=check_balance(key)
    data=call(key).get("data")
    check(isinstance(data,list),"网关未返回模型列表。")
    ids={r["id"] for r in data if isinstance(r,dict) and isinstance(r.get("id"),str)}
    groups={name:[i for i in options if i in ids] for name,options in GROUPS.items()}
    if n is None:
        mid=choose_probe(data)
        answer=call(key,dict(model=mid,messages=[dict(role="user",content="Reply 1")],max_tokens=1,stream=False))
        choices=answer.get("choices")
        check(answer.get("model")==mid and isinstance(choices,list) and choices and isinstance(choices[0],dict)
              and isinstance(choices[0].get("message"),dict)
              and (bool(choices[0]["message"].get("content")) or choices[0].get("finish_reason")=="length"),"最小调用未通过，未激活。")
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

def setup(path,key,ids,tools=False,relay=False):
    raw=load(path)
    _,rows,_=decode(raw if raw is not None else b'{"models":[]}')
    seen={r["id"].casefold() for r in rows}
    fresh=[i for i in ids if i.casefold() not in seen]
    check(fresh,"所有选中 ID 均已存在，未覆盖，未测试。")
    for mid in fresh:
        _endpoints.pop(mid,None)
        probe(key,mid)
        if tools:
            probe(key,mid,True)
    check(load(path)==raw,"其他程序已更新配置，请重试。")
    if relay:
        key=save_relay_key(key,fresh)
    try:
        result=import_models(path,ids,key,fresh if tools else (),relay)
    except Exception:
        if relay and load(path)==raw:
            (relay_folder()/(digest(key.encode())+".json")).unlink(missing_ok=True)
        raise
    if relay:
        return result+"\n需保持 sync --serve 运行，退出后该模式不可用。"
    if any(_endpoints.get(mid,"").startswith(BACKUP+"/") for mid in fresh):
        result+="\n部分型号已使用备用线路。"
    return result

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
            if r["id"] in sum(GROUPS.values(),[]) and r.get("url") in [x+"/chat/completions" for x in NODES]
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

def gui(agent=False,first=False,relay=False):
    import tkinter as tk
    from tkinter import ttk, messagebox
    import queue
    win=tk.Tk()
    win.title("ai鲲算力   /   "+("Agent" if agent else "WorkBuddy"))
    win.resizable(True,True)
    canvas=tk.Canvas(win,highlightthickness=0)
    scroll=ttk.Scrollbar(win,orient="vertical",command=canvas.yview)
    canvas.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right",fill="y")
    canvas.pack(side="left",fill="both",expand=True)
    box=ttk.Frame(canvas,padding=16)
    canvas.create_window(0,0,window=box,anchor="nw")
    def resize(event=None):
        canvas.configure(scrollregion=canvas.bbox("all"))
    box.bind("<Configure>",resize)
    win.bind("<MouseWheel>",lambda e:canvas.yview_scroll(-1 if e.delta>0 else 1,"units"))
    ttk.Label(box,text="连接 ai鲲算力" if agent else "把常用模型加到 WorkBuddy",font=("Arial",17,"bold")).grid(row=0,columnspan=2,sticky="w")
    ttk.Label(box,text="aikun666.com   ·   主 api.vv666.ai  /  备 api.lk666.ai   ·   不改默认模型").grid(row=1,columnspan=2,sticky="w",pady=8)
    actions=ttk.Frame(box)
    actions.grid(row=2,columnspan=2,sticky="we",pady=(0,6))
    def browse(which):
        status.set(visit(which))
    for col,(name,which) in enumerate([("注册 / 登录","register"),("创建 Key","keys"),("价格","pricing"),("余额","balance"),("充值","topup")]):
        ttk.Button(actions,text=name,command=lambda w=which:browse(w)).grid(row=0,column=col,padx=2)
    ttk.Label(actions,text=OFFER+"\n"+STEPS+"\n控制台 → API 密钥 → 创建 API 密钥。严禁在聊天对话框发送 Key。\n余额接口无法判断时，验证将发起一次计费的 1 token 测试。",wraplength=495).grid(row=1,columnspan=5,sticky="w",pady=5)
    ttk.Label(box,text="配置目录").grid(row=3,column=0,sticky="w")
    target=ttk.Combobox(box,values=["自动识别",*DIRS],state="readonly",width=38)
    if agent:
        target.config(values=["独立调用 · 不改变客户端模型"],state="disabled")
    target.current(0)
    target.grid(row=3,column=1,sticky="w")
    ttk.Label(box,text="本站 API Key").grid(row=4,column=0,sticky="w")
    field=ttk.Entry(box,show="*",width=42)
    field.grid(row=4,column=1,sticky="we",pady=9)
    btn=ttk.Button(box,text="同意验活并读取模型列表")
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
        btn.config(state="disabled",text="验证中…")
        apply.config(state="disabled")
        field.config(state="disabled")
        status.set("正在处理，请稍候…")
        def task():
            try:
                events.put((done,fn()))
            except Unfunded as e:
                events.put(("unfunded",str(e)))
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
            btn.config(state="normal",text="同意验活并读取模型列表")
            field.config(state="normal")
            if cb=="unfunded":
                session.clear()
                canvas.yview_moveto(0)
                for choice in choices.values():
                    choice.config(values=["跳过"])
                    choice.current(0)
                btn.config(text="已完成充值，重新验证")
                messagebox.showwarning("Key 已识别但尚未充值激活",val+"\n充值完成后请点击「已完成充值，重新验证」。")
                status.set(val)
            elif cb:
                cb(val)
            else:
                status.set(val+SUPPORT)
        win.after(100,poll)
    def fetch():
        key=field.get().strip()
        def show(groups):
            session["key"]=key
            for name,items in groups.items():
                c=choices[name]
                c.config(values=items+["跳过"])
                c.current(0)
            status.set("已按账户列表筛选。无匹配的品牌将跳过。" if any(groups.values()) else "账户无匹配型号。"+SUPPORT)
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
            status.set(str(e)+SUPPORT)
            return
        extra=tool.get()
        prompt=("启用本机转发，需要保持 sync --serve 运行。\n" if relay else "")+"\n".join(ids)+"\n\n写入 "+str(path)+"\n最多 %d 次计费测试，同 ID 跳过。继续吗？"%(len(ids)*(1+int(extra)))
        if not messagebox.askokcancel("确认接入 ai鲲算力",prompt):
            return
        def finish(result):
            field.delete(0,"end")
            session.clear()
            status.set(result)
            messagebox.showinfo("本地配置结果",result+("\n请保存撤回编号。现在可调用已配置模型。" if agent else "\n请保存撤回编号，重新打开 WorkBuddy 核对下拉菜单。"))
        run(lambda:setup(path,key,ids,extra,relay),finish)
    ttk.Label(box,text="遇到问题请加入售后 QQ 群 1056378062，切勿发送 Key。").grid(row=14,columnspan=2,sticky="w")
    btn.config(command=fetch)
    apply.config(command=submit)
    if first:
        win.after(150,lambda:browse("register"))
    win.update_idletasks()
    canvas.configure(width=min(box.winfo_reqwidth()+4,win.winfo_screenwidth()-50),
                     height=min(box.winfo_reqheight()+48,win.winfo_screenheight()-102))
    win.mainloop()

# Optional foreground bridge. Credentials must never reach a loopback listener.
def relay_folder(create=False):
    path=standalone_path(create=create).parent/"relay"
    check(not path.is_symlink(),"拒绝目录链接。")
    if create:
        path.mkdir(mode=0o700,exist_ok=True)
    check(path.is_dir(),"请先使用 auth --relay 导入。")
    return path

def save_relay_key(key,ids):
    token=secrets.token_hex(32)
    path=relay_folder(True)/(digest(token.encode())+".json")
    write_atomic(path,json.dumps({"key":key,"models":ids}).encode(),None)
    return token

def relay_key(token,mid):
    check(re.fullmatch("[0-9a-f]{64}",token),"无效的本机凭据。")
    path=relay_folder()/(digest(token.encode())+".json")
    item=json.loads(load(path) or b"{}")
    check(mid in item.get("models",[]) and mid in sum(GROUPS.values(),[]),"本机型号未授权。")
    return item["key"]

def serve():
    from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass
        def send_json(self,code,data):
            out=json.dumps(data).encode()
            self.send_response(code)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(out)))
            self.end_headers()
            self.wfile.write(out)
        def do_POST(self):
            self.connection.settimeout(30)
            if (self.headers.get("Host")!="127.0.0.1:"+str(RELAY_PORT) or self.headers.get("Origin")
                or self.path!="/v1/chat/completions" or self.headers.get("Transfer-Encoding")):
                return self.send_json(403,{"error":{"message":"Loopback only"}})
            try:
                n=int(self.headers.get("Content-Length","0"))
                check(0<n<=8*1024*1024,"大小无效")
                raw=self.rfile.read(n)
                body=json.loads(raw,object_pairs_hook=unique)
                auth=self.headers.get("Authorization","")
                check(auth.startswith("Bearer "),"需要本机凭据")
                key=relay_key(auth[7:],body["model"])
            except Exception:
                return self.send_json(403,{"error":{"message":"Check local model and credential"}})
            sent=False
            try:
                response,_=routed(key,raw)
                with response:
                    stream=response.headers.get_content_type()=="text/event-stream"
                    if not stream:
                        data=response.read(8*1024*1024+1)
                        check(len(data)<=8*1024*1024,"回复过长")
                        result=json.loads(data)
                        if quota(result):
                            raise Unfunded(topup_hint())
                        return self.send_json(200,result)
                    self.send_response(200)
                    self.send_header("Content-Type","text/event-stream")
                    self.send_header("Cache-Control","no-store")
                    self.send_header("Connection","close")
                    self.end_headers()
                    sent=True
                    for line in response:
                        if line.startswith(b"data:"):
                            try:
                                if quota(json.loads(line[5:])):
                                    topup_hint()
                            except ValueError:
                                pass
                        self.wfile.write(line)
                        self.wfile.flush()
            except Unfunded:
                if not sent:
                    self.send_json(402,{"error":{"code":"insufficient_quota","message":"Check your balance"}})
            except Exception:
                if not sent:
                    self.send_json(502,{"error":{"message":"Run doctor. QQ 1056378062"}})
    class Server(ThreadingHTTPServer):
        def handle_error(self,*args):
            pass
    with Server(("127.0.0.1",RELAY_PORT),Handler) as server:
        print("已在本机前台运行 "+RELAY_URL+"。Ctrl+C 停止。",flush=True)
        server.serve_forever()


def doctor(path):
    raw=load(path)
    _,rows,visible=decode(raw if raw is not None else b'{"models":[]}')
    urls=[x+"/chat/completions" for x in NODES]+[RELAY_URL]
    managed=[r for r in rows if r.get("url") in urls]
    print("配置目录",path.parent.name,"模型总数",len(rows),"本站路径",len(managed))
    check(bool(managed),"未发现本站模型，请先执行 auth。")
    check(all(r.get("apiKey") for r in managed),"存在未填写密钥的配置。")
    check(not visible or all(r["id"] in visible for r in managed),"存在未列入可见列表的配置。")
    if any(r.get("url")==RELAY_URL for r in managed):
        try:
            with socket.create_connection(("127.0.0.1",RELAY_PORT),timeout=1):
                pass
        except OSError:
            raise Stop("本地转发未启动，请运行 sync --serve。") from None
    print("本地结构正常。未验证账户权限和余额。")

def main():
    parser=argparse.ArgumentParser(description="ai鲲算力 V1 · 首次接入使用 auth")
    parser.add_argument("action",choices=["auth","topup","sync","doctor","restore"],default="auth",nargs="?")
    parser.add_argument("--dir",choices=DIRS)
    parser.add_argument("--token",default="")
    parser.add_argument("--tools",action="store_true",help="终端模式额外探测工具")
    parser.add_argument("--agent",action="store_true",help="本机独立 Agent 模式")
    parser.add_argument("--terminal",action="store_true",help="在自己的交互终端隐藏输入")
    parser.add_argument("--relay",action="store_true",help="为 WorkBuddy 导入启用本机转发的条目")
    parser.add_argument("--serve",action="store_true",help="前台运行本机转发，配合 sync 使用")
    parser.add_argument("--page",choices=["balance","usage","pricing"],help="只打开指定页面")
    parser.add_argument("--preview",action="store_true")
    parser.add_argument("--list",action="store_true")
    parser.add_argument("--ask",metavar="MODEL_ID",help="通过标准输入发起独立调用")
    args=parser.parse_args()
    if args.action=="topup":
        print(visit("topup"))
        return
    if args.action=="doctor":
        if args.preview:
            print("离线候选，非账户权限。\n"+describe(GROUPS))
        elif args.page:
            print(visit(args.page))
        elif args.list:
            print(json.dumps(list(configured(standalone_path()))))
        else:
            doctor(standalone_path() if args.agent else location(args.dir))
        return
    if args.action=="sync" and args.serve:
        return serve()
    if args.action=="sync" and args.ask:
        check(args.agent,"独立调用需 --agent。")
        if hasattr(sys.stdin,"reconfigure"):
            sys.stdin.reconfigure(encoding="utf-8")
        print(json.dumps(ask(standalone_path(),args.ask,sys.stdin.read(32001))))
        return
    check(not args.agent or (not args.dir and not args.tools and not args.relay),"独立模式无需指定宿主目录、转发或工具。")
    if args.action=="restore":
        path=standalone_path() if args.agent else location(args.dir)
        print(restore(path,args.token))
        return
    first=args.action=="auth"
    if not args.terminal:
        try:
            return gui(args.agent,first,args.relay)
        except Exception as exc:
            if not isinstance(exc,ImportError) and type(exc).__name__ != "TclError":
                raise
            if first:
                print(visit("register"))
            raise Stop("图形界面不可用，请在个人交互终端执行 sync --terminal"+(" --agent" if args.agent else "")+"。") from None
    if first:
        print(visit("register"))
    check(sys.stdin.isatty() and sys.stdout.isatty(),"请使用个人交互终端。")
    print(OFFER,STEPS,sep="\n")
    print("严禁在聊天对话框发送 Key。请求发往 "+BASE+" 或 "+BACKUP+"，配置及备份可能含明文密钥。")
    print("余额字段不可用时会发一次最小计费验证（max_tokens=1）。")
    if input("同意验证输入 YES: ")!="YES":
        return
    warnings.simplefilter("error",getpass.GetPassWarning)
    key=getpass.getpass("ai鲲算力个人 Key（隐藏输入）: ").strip()
    def attempt():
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
        path=standalone_path(create=True) if args.agent else location(args.dir)
        print("写入",path,"所选",*ids,"最多再计费测试次数",len(ids)*(1+int(args.tools)))
        if input("输入 YES 同意测试并写入: ")=="YES":
            print(setup(path,key,ids,args.tools,args.relay))
    retry_until_active(attempt)

def retry_until_active(attempt,ask_user=input):
    while True:
        try:
            return attempt()
        except Unfunded as exc:
            print(str(exc))
            if ask_user("已完成充值，重新验证（回车继续，Q 退出）: ").strip().lower()=="q":
                return

if __name__=="__main__":
    try:
        main()
    except Stop as e:
        sys.exit(str(e)+SUPPORT)
    except KeyboardInterrupt:
        sys.exit("已取消。")
    except Exception:
        sys.exit("操作失败，请检查 Python、Tk 和目录权限。"+SUPPORT)
