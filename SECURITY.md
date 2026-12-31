# 安全与隐私

请勿在 Issue、讨论区或聊天中贴出密钥、二维码、授权文件、聊天正文或带真实人名的截图。报告安全问题时请使用 GitHub 的私密漏洞报告入口。如果该入口暂时不可用，请先只提交不含细节的联系请求。

## 本地使用边界

* 正式版面向单个受信任的 Windows 登录账户。DPAPI 保护存放在磁盘上的凭据和内容。同一 Windows 账户下的其他程序和本机管理员仍属于受信任范围。成员数据在应用内分开，不提供多租户访问控制。
* 管理者可以查看、编辑和清除长期记忆。开始使用前需向家人说明数据保存和处理范围。默认没有会话正文浏览页。模型提供商收到提问、必要上下文和已同意保存的资料。开启图片时还会收到处理后的图片。
* 只向自己信任的服务输入相应密钥。远程自定义 API 要求 HTTPS。本机模型仅走回环地址。程序不自动切换服务商，不允许由一条微信消息指定接口、密钥或其他收件人。
* 管理服务只在 127.0.0.1 临时端口开放，检查来源和临时会话凭证。不要分享管理链接、做公网转发或关闭系统 TLS 校验。不要在公共设备、多人共用的 Windows 账号或不受信任的浏览器扩展环境使用。
* 暂停或删除不能撤回已发送给微信和模型提供商的请求。删除本地数据不会删除平台副本、系统备份或已发出的微信消息。过期和结果不明的消息不会自动补发。
* 扫码前核对对象。已在其他客户端使用的微信账号重新扫码，可能导致原会话失效。每位家人只保留一个接收客户端。

## Reporting

Use GitHub's private vulnerability reporting when available. Otherwise request a private contact without posting sensitive details. Never attach live credentials, transcripts, profile databases, private screenshots or pairing codes. Only the latest release is maintained at this stage.
