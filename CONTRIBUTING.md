# 参与开发

先试 [离线演示](README.md)。问题和改进建议请提供系统版本、发布版本、用虚构数据复现的步骤、期望结果和实际结果。不要贴授权码、密钥、聊天内容、家庭资料或真实截图。安全问题请走[私密报告](SECURITY.md)。

## 模块分工

- `family_ai/store.py` 管理成员版本、启停和收发记录。修改档案时校验版本，已过期的任务不能继续提交回复。
- `family_ai/service.py` 按人运行。绑定、收件、模型调用和分段发送经过同一成员编号校验。测试可替换消息和模型接口。
- `family_ai/recovery.py` 管理额度恢复检查。用虚构的时钟和接口验证互不阻塞、预算、暂停、重启及防重，不得把聊天信息放进检查请求。
- `family_ai/providers.py` 控制连接、模型参数和错误提示。新增服务商时同时更新 `web/panel.js` 的选项和相应的请求测试。不得把原连接的密钥带到新地址。
- `family_ai/budget.py` 负责按成员预留、结算和切换，`pricing.py` 解析用量和单价。修改价格需更新核对日期、[依据](docs/budget.md)和测试。用本机模拟两个服务，检查切换只回复一次、旧密钥没有转发、费用能跨重启核对。
- `family_ai/wechat.py` 和 `photos.py` 负责一对一私聊和可选图片。回复对象仅来自绑定记录。
- `family_ai/__main__.py`、`tray.py` 和 `web/` 提供本机界面。管理入口只应在本机使用。
- `family_ai/public_search.py` 提取地点和天气并校验结果与链接。`family_ai/auto_search.py` 负责跨主题检索词的检查。`tests/test_web.py` 使用虚构地名和模拟接口检查敏感信息过滤、楼层、来源、用量、网络中断以及不同成员间的独立开关。请勿提交真实的搜索响应。

## 提交前验证

Use a clean checkout and fake identities. No paid model calls or personal accounts are needed to run the tests.

```sh
python -m unittest discover -s tests
ruff check .
ruff format --check .
```

请额外用演示模式检查窄屏和桌面布局，验证两位家人使用不同模型、修改一位的记忆不会影响另一位。更改消息处理时检查重复来信、绑定错误、暂停时正在生成以及发送结果不明。存储和托盘功能需要在 Windows 测试。

## Windows build

```sh
python tools/build_windows.py --cache .cache --out dist/Family-WeChat-Assistant-v0.5.0-windows-x64.zip
```

The builder accepts only the explicitly listed project files and the pinned artifacts in `tools/windows-lock.json`. Use `--offline` with a verified cache. Choose a new output file for each build. Unzip into a fresh folder and test the demo, tray and optional libraries. Never distribute a working data directory. Include the SHA-256 and relevant license notices with a release.

提交贡献表示你同意按项目 [MIT 许可证](LICENSE) 发布该贡献。
