# ai鲲算力 · WorkBuddy 模型助手

**v0.3.0 测试版**　[下载安装包](https://raw.githubusercontent.com/50438/gpt/aikun666-skill/skill/install.zip) · [校验值](skill/install.zip.sha256) · [查看脚本](aikun666/scripts/setup.py) · [API 控制台](https://aikun666.com/api) · [价格](https://aikun666.com/api/pricing)

首次设置会请求打开 [ai鲲算力密钥管理](https://aikun666.com/api/console/keys)。新客户先[登录或注册](https://aikun666.com/api)，创建专用 Key，回到本机窗口填写。已有 Key 可以直接使用。后续可[查余额和充值](https://aikun666.com/api/console)或[查看用量](https://aikun666.com/api/console/usage)。

给本机 WorkBuddy 增加 GPT、Claude、Gemini、Grok 自定义模型。第三方 API 按实际调用计费。无需更改已有 Codex、CC Switch 或默认模型。

## 发给你的 Agent

复制下面这句话，发给可安装本地技能的桌面 Agent。

> 请下载 https://raw.githubusercontent.com/50438/gpt/aikun666-skill/skill/install.zip ，检查并安装里面的 aikun666 技能，装好后立即按 SKILL.md 启动首次接入，打开 ai鲲算力网站，引导我注册或登录并创建 Key。WorkBuddy 请添加四家可用模型，其他本地 Agent 请使用独立调用模式。保留原配置，让我自己在本机输入 Key 并确认费用。

如果 WorkBuddy 只能从技能市场对话安装，请走下面的上传入口。截图只能帮助识别地址，不能保证自动执行。

## WorkBuddy 安装

1. 下载 install.zip，核对 SHA-256。WorkBuddy 桌面端打开「专家·技能·连接器 → 技能 → 添加技能 → 上传技能」，选择 ZIP。按客户端提示启用，打开新会话。
2. 发送「使用 aikun666 帮我把四家可用模型加到 WorkBuddy，保留原模型，立即启动首次设置，打开网站引导我登录并创建 Key。」
3. 在自己的电脑上填入 ai鲲算力专用 Key，读取列表，选择需要的型号。每个新增型号测一次短对话，勾选工具调用会再测一次。确认计费和目标目录后导入。请保存撤回编号。
4. 重新打开 WorkBuddy，在输入框旁切换模型。若列表未刷新，先保存工作，再完全退出重开。首轮请用无敏感信息的短消息核对真实返回及后台用量。

本地辅助脚本需要 Python 3.9+ 和 Tk。也可解压后进入 aikun666 文件夹，Windows 运行 `py -3 scripts/setup.py start`，macOS 运行 `python3 scripts/setup.py start`。无 Tk 时在个人交互终端将 start 换为 install。preview 可离线预览，无需 Key。禁止把 Key 发到聊天或放入命令行。没有 Python 时可按 [使用说明](aikun666/SKILL.md) 手动添加。

## 其他本机 Agent

支持本地技能和 Python 3.9+ 执行的 Agent 可将 ZIP 解压到自己的技能目录，保留 aikun666 文件夹。启用技能后，请它「用 aikun666 打开独立调用配置」。如需手动操作，在技能目录运行 `python3 scripts/setup.py start --agent`，Windows 用 py -3。无 Tk 时用 install --agent。在个人电脑上输入本站 Key 并授权测试。脚本在 ~/.aikun666/models.json 明文保存独立配置，不读取 WorkBuddy 的 Key。

用 `python3 scripts/setup.py list` 查看本地已配置型号。发「请用 ai鲲算力的 Grok 写一句开场白」即可让具备脚本权限的 Agent 调用。每次 ask 仅发送一次用户明确指定的文本，按站内规则计费。此模式不改变宿主的模型下拉框，不支持纯网页聊天或无法执行脚本的客户端。撤回时额外加 --agent。

## 以后怎么用

- 「用 ai鲲算力帮我查余额」会打开控制台，由本人查看余额。
- 「我要给 ai鲲算力充值」会打开同一控制台。点击「充值」，自行选择金额并确认支付。
- 「查看 ai鲲算力的使用日志」会打开用量页。
- 「帮我更新 ai鲲算力的模型」重新读取本版支持的列表，保留已有条目。

安装 ZIP 本身不会执行代码。必须由客户请求「安装并接入」，或导入后启用技能再启动首次接入。发起浏览器跳转需要宿主允许在本机运行。当前版本需要用户在本机填写一次 Key，未启用设备码授权。不会替用户注册、购买或续费，不监听其他会话。脚本支持 start、gui、register、keys、balance、usage、pricing、topup，后六项仅打开对应网页。

## 默认候选

| 品牌 | 首选 | 可选 |
| --- | --- | --- |
| GPT | gpt-6.3-astra | gpt-6.2-astra、gpt-6.2-sol |
| Claude | claude-opus-5-6 | claude-sonnet-5-6、claude-opus-5-5 |
| Gemini | gemini-4-carbon | gemini-4-neon、gemini-4-hydrogen |
| Grok | grok-4.7 | grok-4.6、grok-4.5 |

以上为 ai鲲算力站内 ID。脚本取本版候选与当前 Key 的 /v1/models 交集，按表内顺序推荐，每家最多一款。未授权的选项不展示，后续新型号需更新名单。无匹配请核对[站内文档](https://aikun666.com/apidoc)与账户权限。

## 隐私、撤回与限制

仅使用 https://api.vv666.ai/v1 查询和测试。使用所选模型会将对话交给第三方网关处理。密钥明文保存在本机 models.json，原文件备份可能含旧密钥，勿共享配置目录。若同 ID 已存在，脚本保留原线路和旧 Key。需要换 Key 时在客户端编辑原条目。

在同一脚本目录运行 `python3 scripts/setup.py restore --token 撤回编号`，Windows 用 py -3。曾手动选目录则追加相同的 --dir 参数。若配置已改变，脚本拒绝覆盖，请在客户端逐条删除新增项。确认后清理对应的 aikun-编号.bak 和 aikun-编号.json。

本版本已完成模拟接口及配置合并测试，尚需真机验证。默认不声明图片、推理、工具能力，工具仅在额外测试通过时开启。部分渠道会重写返回型号，严格比对失败时会停止写入。一次短测试无法证明上游身份或完整的 Agent 兼容性。离线测试可在分支根目录执行 `python3 -B tests/check.py`。

[WorkBuddy 技能说明](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market) · [自定义模型](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Model)
