# Family WeChat Assistant

[中文](README.md) · [Portable Windows x64 download](https://github.com/markingtang/family-wechat-assistant/releases/download/v0.5.0/Family-WeChat-Assistant-v0.5.0-windows-x64.zip) · [Releases and checksums](https://github.com/markingtang/family-wechat-assistant/releases)

Manage a separate AI assistant for each family member on one trusted Windows PC. Each person talks through their own WeChat direct conversation. The manager has a Chinese-language interface.

![Two fictional members in the offline demo](docs/members.png)

## Try it

1. Extract the entire ZIP. The unsigned portable package includes the runtime. Verify the published SHA-256 before use.
2. Double-click **Demo.cmd** to try a temporary workspace with two fictional members. It connects to neither WeChat nor a model. Exit from the tray to clear the demo.
3. For real use, double-click **Start.cmd** and choose **添加家人**. Configure a provider, model ID, optional reasoning effort and the memories the person agrees to keep. Choose whether to retain up to six short text turns, accept a single still image per message, or use WeChat-provided voice transcripts.
4. Review data access, local storage, the chosen provider and deletion options with the member. Save the profile. Choose **绑定微信** and let only that person scan the QR code. Avoid scanning accounts already connected to another tool. Confirm the match, then choose **开启自动回复** to enable replies to new messages.
5. Keep the PC awake and online. Click the tray icon or launch the same startup file to reopen the manager. Right-click the tray icon to exit. After restarting Windows, launch the application again.

Each member can send **查看记忆** to review their notes, **记住：** followed by a preference to add one, **清空记忆** to erase notes and recent context, **清空上下文** to remove recent context, or **停止服务** to stop their connection. Memory commands require text. Confirm renewed consent before restarting a stopped connection.

## Monthly spending and fallback

Open a member's **预算与备用** page. Spending starts unlimited and automatic fallback starts off. Set a monthly CNY or USD cap with a warning percentage, or keep unlimited spending and set an optional reminder amount. Alerts stay on the PC. Estimates use reported token counts and configured rates. Check invoices for actual charges and enforce critical limits with the provider.

With the member's consent, specify an alternate model on the same API or an independent connection. Explicit quota exhaustion can trigger a single switch. Early switching and temporary rate-limit fallback are optional. Both routes use the same member's budget, notes and enabled context. Once the cap is reached, only a confirmed free local route can continue. A timeout never sends the same request to another provider.

For an official OpenAI API primary with a local fallback, choose a per-member interval under **自动切回主模型**. This option is off by default. Only explicit quota exhaustion starts the timer. Each check sends a short fixed prompt to the primary model and may incur a small charge against the same budget. No personal messages or memories are sent for checks. After the expected response arrives, checks stop and the next message returns to the primary. A local reply in progress can finish normally.

To upgrade, exit the previous version from the tray and extract the new package to a fresh folder. Start it under the same Windows account to keep existing data. Cost tracking begins at upgrade. See [the illustrated guide in Chinese](docs/budget.md) for reconciliation and examples.

## Let the assistant decide when to search

Edit a member, select OpenAI and turn on “按需联网查询” for place and weather lookups. Enable “AI 自主判断” to let the model request a public fact check on other topics. Save and re-enable replies for that member. Upgrades preserve the previous setting and leave the new option off.

For example, a question about the latest stable software release can trigger a lookup. Rewriting a note usually needs only a direct response. Say “不要联网” to skip search. Only individual text messages and WeChat transcripts are eligible.

The first request can use the member’s configured context. The search request uses separate public keywords. Filtering is imperfect, so keep sensitive details out of questions. A sourced answer requires a completed search and HTTPS citations. Check the linked pages for changes.

Search requires an official OpenAI GPT-6.3 Astra primary connection with automatic USD pricing and no monthly cap. A fact check can use two model requests and one search. The estimated USD 0.01 tool fee is in addition to model usage, including retrieved content. See [OpenAI pricing](https://developers.openai.com/api/docs/pricing).

## Scope

Use your own authorized API or local model. Providers include OpenAI Responses, DeepSeek, Kimi China, HTTPS-compatible APIs and local Chat Completions servers. API charges, availability and permitted uses depend on the provider. No credentials or subscriptions are included. Version 0.5.0 was tested using offline fixtures, local endpoints and simulated search responses. Live pairing and paid inference need verification in your own environment.

The management server listens on loopback only. Real data is kept under `%LOCALAPPDATA%\FamilyWechatAssistant\Standalone` with sensitive fields protected using Windows DPAPI. The Windows user managing the PC can view and edit long-term memory. Prompts, approved context and enabled media may be sent to the selected provider. Read [Security and privacy](SECURITY.md) before inviting anyone.

## Develop

Use Python 3.11 or newer. Create a virtual environment and run these commands inside it.

```sh
python -m pip install --require-hashes -r requirements.txt
python -m family_ai --demo
python -m unittest discover -s tests
```

Use `python -m family_ai --tray` for persistent storage on Windows. Source-based image support requires Pillow and cryptography. See [Contributing](CONTRIBUTING.md) for release builds and [third-party notices](THIRD_PARTY_NOTICES.md) for acknowledgements.

Independent community software. No affiliation with WeChat or model providers. [MIT](LICENSE).
