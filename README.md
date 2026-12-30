# ai鲲算力 V1.0.0　桌面 Agent 接入指南

本平台无免费体验额度，充值后即可使用；按量付费不包月、无自动续费，$1（约 ¥7）起步，221+ 模型低至官价 3 折

具体价格、汇率、可用型号和优惠以平台与账户实际展示为准。

复制这一段发给你的桌面 Agent

请下载并检查 https://raw.githubusercontent.com/50438/gpt/aikun666-skill/skill/install.zip ，安装里面的 aikun666 技能，装好后立即启动 auth 并打开 ai鲲算力官网。请引导我先注册登录，再充值激活，最后在本机填写我创建的 Key。WorkBuddy 帮我添加可用的 GPT、Claude、Gemini、Grok，其他本地 Agent 用 auth --agent 独立调用。保留原有配置，测试计费由我确认。

如果客户端不能通过聊天安装，下载 install.zip，进入 WorkBuddy 的专家·技能·连接器 → 技能 → 添加技能 → 上传技能。启用后新开会话，发送「用 aikun666 执行 auth」。只导入文件不会自动运行脚本。

1. 注册登录 → 2. 先充 $1（约 ¥7）激活余额 → 3. 新建并复制 sk- 开头 Key 粘贴回此处

此处仅指你自己电脑的本机向导。严禁在聊天对话框发送 Key。不要分享自己的完整配置、屏幕截图、日志或备份。安装包不包含可用 Key。账户已充值且有个人 Key 时可直接使用 sync。

注册登录　https://aikun666.com/api?from=skill
充值入口　https://aikun666.com/api/console?from=skill-topup
密钥管理　https://aikun666.com/api/console/keys?from=skill
使用日志　https://aikun666.com/api/console/usage?from=skill
查看价格　https://aikun666.com/api/pricing?from=skill

充值入口在控制台，点「充值」并自行确认支付。未登录若未回跳，请先从开放平台进入控制台。Key 页点「创建 API 密钥」。回到本机点击「同意验活并读取模型列表」。若余额不足，浏览器会打开充值控制台。完成后点「已完成充值，重新验证」，不用再次粘贴。可随时关闭向导取消。不会自动付款。

验证会优先查询余额，无法判断时进行一次 max_tokens=1 的最小计费测试。每个新增模型另需一次短对话验证，可选工具测试另加一次。每家选一款或跳过，已存在的同 ID 不覆盖。全部通过才写入。保存撤回编号和目标目录。验证后重开 WorkBuddy 核对下拉列表与使用日志。余额查询成功和模型菜单实际可用是两个环节。

首次候选顺序
GPT　gpt-6.3-astra、gpt-6.2-astra、gpt-6.2-sol
Claude　claude-opus-5-6、claude-sonnet-5-6、claude-opus-5-5
Gemini　gemini-4-carbon、gemini-4-neon、gemini-4-hydrogen
Grok　grok-4.7、grok-4.6、grok-4.5
只显示当前 Key 的模型目录与本版候选的交集。

手动启动方式
先解压 install.zip，进入含有 SKILL.md 的 aikun666 文件夹。需本机 Python 3.9+，图形窗口需要 Tk。
Windows　powershell.exe -NoProfile -File .\scripts\setup.ps1 auth
Windows 也可用　py -3 -B scripts/setup.py auth
macOS 或 Linux　sh scripts/setup.sh auth
没有 Tk 时在个人电脑交互终端给命令追加 --terminal。请勿把 Key 写进命令行。

五个子命令
auth　打开首次接入向导。
topup　打开控制台后点充值。
sync　重新验证并添加新型号，不覆盖同名配置。
doctor　检查本机配置。加 --preview 显示候选，--page balance 查余额，--page usage 查用量。
restore --token 撤回编号　还原上次变更。若手动选过目录，请加原 --dir 参数。独立模式还原要加 --agent。配置后又有修改时会拒绝覆盖。

WorkBuddy 默认直连。脚本请求使用主线路 https://api.vv666.ai/v1 ，连接失败或明确的部分网关错误最多回退一次到 https://api.lk666.ai/v1 。两者都可能收到密钥及请求。默认直连条目只记住测试通过的线路。要让日常对话也能切换线路并自动弹充值页，首次导入前先在单独终端运行 sync --serve，再用 auth --relay 导入。转发只监听 127.0.0.1:18967，窗口要保持运行，重启电脑后需重新运行 sync --serve。退出服务后这些条目暂停使用。请勿把本地转发地址提供给其他人。

其他支持本机技能和脚本的桌面助手可用 auth --agent。doctor --list 查看已配置 ID，sync --agent --ask 型号ID 从标准输入读取一次文本。独立调用不会更换宿主底座。配置与备份可能含明文 Key，仅供本人电脑使用。WorkBuddy 配置目录由向导显示，独立配置与转发凭据位于用户主目录的 .aikun666 中。停用时可在官网撤销对应 Key 并清理本机备份。

售后 QQ 群 1056378062。只提供脱敏错误码和客户端版本。
