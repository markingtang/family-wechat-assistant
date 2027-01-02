# 家庭微信 AI 助手

[English](README.en.md) · [下载 Windows x64 便携版](https://github.com/markingtang/family-wechat-assistant/releases/download/v0.5.0/Family-WeChat-Assistant-v0.5.0-windows-x64.zip) · [发布记录与校验值](https://github.com/markingtang/family-wechat-assistant/releases) · [使用说明](使用说明.txt)

让家人在熟悉的微信里向 AI 提问。你在一台 Windows 电脑上选好服务商、模型和记忆，每位家人用自己的微信确认绑定，就能在各自的私聊里使用。

例如，家人甲喜欢简短的中文回答，可以用本地小模型。家人乙想练习英语，可以单独选云端模型。换掉甲的 API、清空甲的记忆或暂停甲的回复，乙可以照常使用。

![两位虚构家人的独立入口](docs/members.png)

## 每个人的预算与备用模型

进入 **家人 → 选择成员 → 预算与备用**。新成员默认不限制费用，自动切换默认关闭。升级会保留已有设置。升级时请先在托盘退出旧版，再把新包解压到新文件夹，使用原 Windows 账户启动。无需重新扫码。

例如，给一位家人设置每月 30 元、80% 提醒，用到 24 元时电脑会提醒管理者。还可以选择从下一条消息开始改用低价模型。另一位家人可以不设上限，只在用到指定金额时提醒。每个人的主备模型共用本人的月预算、长期记忆和已开启的最近对话。

主连接选 OpenAI、备用选本机模型时，可以设置「自动切回主模型」。额度耗尽后才会定时发送固定短句验证主模型。检查可能产生少量费用，不包含聊天或记忆。主模型恢复后停止检查并从下一条消息切回。这项功能默认关闭。

**本机金额是估算。** 计费从升级后开始，不能据此判断整个平台账户还剩多少钱。参阅[预算、校准和备用连接说明](docs/budget.md)。

## 让 AI 自己判断什么时候该查

家人问“这个软件现在最新的正式版本是什么”，助手可以主动查证并附上来源。问“能把这段话写得更亲切吗”，通常直接回答。家人也可以明确说“这次不要联网”。

1. 在「家人」中编辑成员，选择 OpenAI，打开「按需联网查询」。这一步保留地点和天气查询，例如“江畔广场负一楼有什么好吃的”。
2. 想让助手对其他主题也判断是否需要搜索，再打开「AI 自主判断」。保存设置并重新开启这位家人的自动回复。

每人独立设置。升级会保留已有的地点和天气选项，新增开关默认关闭。支持单条文字和微信语音转写。图片、引用及混合消息不会触发网页搜索。

当前支持官方 GPT-6.3 Astra 主连接、美元自动计价、预算不限制。按需查证可能用到两次模型请求和一次搜索。只在检索完成且有有效网页引用时显示带来源的结果。请核对重要信息的原始出处。详见[费用说明](docs/budget.md)和[搜索范围](SECURITY.md)。

## 先试用，接着再绑定

1. 下载 [Windows 压缩包](https://github.com/markingtang/family-wechat-assistant/releases/download/v0.5.0/Family-WeChat-Assistant-v0.5.0-windows-x64.zip)，解压全部文件。便携版含运行环境，无需自己安装 Python。便携版未做代码签名，可用发布页的校验值核对下载。
2. 双击 **Demo.cmd**。用虚构资料试试添加家人、切换模型、预警、模拟绑定和删除。演示不会连接微信或调用模型，完全退出后数据清空。
3. 准备正式使用时，双击 **Start.cmd**。点「添加家人」，填称呼、API 和模型。可以先保存不完整的档案，稍后补齐。
4. 和家人说清选用的服务、管理者能看到什么、什么会保存在电脑上，以及如何删除。经本人同意后填写长期记忆，按需开启「接着上次聊」、图片和微信语音转写。
5. 保存后点「绑定微信」。只让这位家人用自己的微信扫码。核对无误再点「开启自动回复」。**不要重复扫描已在其他助手中使用的微信**，以免让先前的登录失效。
6. 让家人发一条新消息。旧消息不会补发。管理页中「接口受理」指微信服务接受了请求，不代表对方已读。

关掉浏览器后，便携版会留在任务栏右下角。单击图标或再次双击启动文件即可返回，右键图标能完全退出。电脑需要保持联网、唤醒。重启后需重新打开程序。

<details>
<summary>查看一位家人的设置页</summary>

![离线演示中的连接、长期记忆和消息类型设置](docs/settings.png)

</details>

## 每个人可以单独选什么

| 选项 | 作用 |
| --- | --- |
| API 连接 | 支持 OpenAI Responses、DeepSeek、Kimi 中国，以及兼容 Chat Completions 或 Responses 的 HTTPS 接口。本机模型使用本机的兼容服务，例如 `http://127.0.0.1:11434/v1`。 |
| 模型与强度 | 可读取模型清单，也可填写模型 ID。不确定时选「跟随模型」。不同供应商和模型接受的强度不同，列表中可能包含非对话模型。 |
| 记忆 | 明确写入的记忆在换模型后保留。最近对话可选，最多保留 6 轮截短的文字。更改称呼、接口、密钥或长期记忆时会清掉该成员的最近上下文。 |
| 消息 | 支持文字，图片和语音转写分别开关。只处理当前消息的首张静态图片，需所选模型支持看图。语音只读微信附带的转写，没有转写时跳过。 |
| 按需联网查询 | 每位成员单独开启。支持文字和微信语音转写。可选仅查地点和天气，或允许模型按问题判断。 |
| 用量与暂停 | 每人有独立的调用、token 和受理计数。记录可能不完整，实际费用以供应商账单为准。修改主档案后需重新开启这位家人的回复。只改预算或备用设置时，新消息直接生效。 |

长期记忆最多 4,000 个字符。管理者可在本机更正、清空或删除。使用者可以向自己的助手发送下面的文字指令，程序在本机处理这些指令。

| 发给助手 | 结果 |
| --- | --- |
| 记住：回答时请给两人份的食材用量 | 把这条偏好加入自己的长期记忆 |
| 查看记忆 | 查看自己当前的长期记忆 |
| 清空上下文 | 清掉最近的几轮文字，保留长期记忆 |
| 清空记忆 | 同时清掉长期记忆和最近上下文 |
| 停止服务 | 暂停自己的接收和回复。重新启用前需再次取得本人同意 |

## 使用边界

- 公开版是独立的本机管理工具，支持一对一私聊。不扫描电脑上的微信聊天，不提供云端托管、群聊、远程管理或代替用户操作电脑的能力。
- 需要自行准备可用的模型服务及支持扫码的微信环境。项目不附赠额度，不收集会员密码、浏览器会话或个人订阅凭证。使用云端 API 可能收费，开通前请确认服务地区、费用和应用授权，例如 [OpenAI 支持的国家和地区](https://help.openai.com/en/articles/7947663-chatgpt-and-openai-api-supported-countries-and-territories) 与 [服务协议](https://openai.com/policies/services-agreement/)。
- Windows 正式数据位于 `%LOCALAPPDATA%\FamilyWechatAssistant\Standalone`。敏感内容受当前 Windows 账户保护。管理员可以查看长期记忆。必要的提问、记忆和已开启的媒体会传给选定的模型服务。详见[安全与隐私](SECURITY.md)。
- 0.5.0 已通过离线演示、查询与来源检查、并发计费、升级和打包运行测试。真实微信绑定与付费模型的完整链路需要在使用者自己的环境核验。请先用不敏感的内容试用。
- 本项目由社区独立开发，与微信及模型供应商无隶属关系。上游登录及消息接口可能发生变化。反馈问题前请去掉个人资料、密钥、二维码和真实聊天内容。

## 从源码运行

建议 Python 3.11 及以上。Windows 使用 PowerShell，当前目录为仓库根目录。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.txt
.\.venv\Scripts\python.exe -m family_ai --demo
```

退出演示后，将 `--demo` 换成 `--tray` 可在 Windows 运行正式版。正式存储依赖 Windows DPAPI。其他系统可用 `python -m family_ai --demo` 在内存里体验。源代码模式如需图片支持，额外安装 `Pillow` 和 `cryptography`。Windows 便携版已包含这些依赖。

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe tools\build_windows.py --cache .cache --out dist\Family-WeChat-Assistant-v0.5.0-windows-x64.zip
```

构建程序只打包列明的文件，按照 [Windows 版本清单](tools/windows-lock.json) 核验运行环境与依赖。已有缓存时可追加 `--offline`。详见[贡献说明](CONTRIBUTING.md)与[更新记录](CHANGELOG.md)。

## 致谢与许可

项目使用 [MIT 许可证](LICENSE)。感谢 [Hermes Agent](https://github.com/NousResearch/hermes-agent)、[乐乐家庭助手](https://github.com/oxmumu3/dsh-family-assistant) 和 [微信家庭 AI 网关](https://github.com/thekfjie/weixin-household-gateway) 提供的思路。具体参考范围和第三方软件许可见[致谢说明](THIRD_PARTY_NOTICES.md)。
