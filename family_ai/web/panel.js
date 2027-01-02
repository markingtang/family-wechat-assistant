"use strict";
(() => {
  const icons = {
    wallet:
      "M20 8V6c0-1-1-2-2-2H6a3 3 0 0 0-3 3v11c0 1 1 2 3 2h14V8H6a2 2 0 0 1-2-2m16 6h-4a2 2 0 0 0 0 4h4Z",
    plus: "M12 5v14M5 12h14",
    back: "m14 6-6 6 6 6",
    next: "m10 6 6 6-6 6",
    user: "M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0",
    check: "m5 12 5 5L20 7",
    close: "M6 6l12 12M6 18 18 6",
    qr: "M3 3h7v7H3zM14 3h7v7h-7ZM3 14h7v7H3Zm12 0h2v3h4m0 4h-3m3-7h.1M14 17v4",
    refresh: "M4 10a8 8 0 0 1 14-4l2 3m0-5v5h-5M20 14a8 8 0 0 1-14 4l-2-3m0 5v-5h5",
    model: "m12 3-2.5 6.5L3 12l6.5 2.5L12 21l2.5-6.5L21 12l-6.5-2.5z",
    book: "M12 6c-3-2-6-2-10-1v14c4-1 7-1 10 1 3-2 6-2 10-1V5c-4-1-7-1-10 1zm0 0v14",
    api: "M7 3v4m10-4v4M5 7h14v3a7 7 0 0 1-14 0Zm7 10v4",
    home: "M3 11 12 3l9 8v10H3Zm6 10v-7h6v7",
  };
  const $ = (tag, cls = "", text = "") => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== "") e.textContent = text;
    return e;
  };
  function icon(k) {
    const ns = "http://www.w3.org/2000/svg";
    const s = document.createElementNS(ns, "svg"),
      p = document.createElementNS(ns, "path");
    s.setAttribute("viewBox", "0 0 24 24");
    s.setAttribute("aria-hidden", "true");
    p.setAttribute("d", icons[k]);
    s.append(p);
    return s;
  }
  function group(cls, ...items) {
    const n = $("div", cls);
    n.append(...items);
    return n;
  }
  function button(name, run, style = "", glyph = "") {
    const b = $("button", "fa-btn " + style);
    b.type = "button";
    b.disabled = false;
    if (glyph) b.append(icon(glyph));
    b.append($("span", "", name));
    b.addEventListener("click", run);
    return b;
  }
  function field(name, initial = "", type = "text", limit = 145) {
    const n = $(type === "textarea" ? "textarea" : "input", "fa-input");
    if (type !== "textarea") n.type = type;
    n.maxLength = limit;
    n.value = initial || "";
    n.autocomplete = type === "password" ? "new-password" : "off";
    n.autocapitalize = "off";
    n.spellcheck = false;
    n.setAttribute("aria-label", name);
    return n;
  }
  function select(name, options, value) {
    const n = $("select", "fa-input");
    n.setAttribute("aria-label", name);
    setOptions(n, options, value);
    return n;
  }
  function setOptions(node, options, value) {
    node.replaceChildren();
    for (const [key, text] of Object.entries(options)) {
      const o = $("option", "", text);
      o.value = key;
      node.append(o);
    }
    if (Object.hasOwn(options, value)) node.value = value;
  }
  const desc = (name, sub = "") => group("fa-desc", $("strong", "", name), $("small", "", sub));
  function line(name, control, info = "") {
    return group("fa-field", $("div", "fa-label", name), control, $("small", "fa-help", info));
  }
  function toggle(name, info, initial) {
    const n = $("label", "fa-toggle"),
      c = $("input");
    c.type = "checkbox";
    c.checked = !!initial;
    c.setAttribute("aria-label", name);
    n.append(desc(name, info), c);
    return [n, c];
  }
  const providers = {
    openai: "OpenAI",
    deepseek: "DeepSeek",
    kimi: "Kimi 中国",
    compatible: "兼容 API · Chat Completions",
    responses: "兼容 API · Responses",
    local: "本机模型",
    sponsor: "本机已配 OpenAI",
  };
  const efforts = {
    auto: "跟随模型",
    none: "关闭推理",
    minimal: "极轻",
    low: "轻",
    medium: "中等",
    high: "高",
    xhigh: "极高",
    max: "最高",
    enabled: "开启推理",
  };
  const effortLabels = (p, m) => {
    let list = Object.keys(efforts).filter((k) => k !== "enabled");
    if (p === "deepseek") list = ["auto", "none", "low", "high", "max"];
    if (p === "kimi") list = /^kimi-k2\.[567]/i.test(m) ? ["auto", "none", "enabled"] : ["auto"];
    if (p === "kimi" && /^kimi-k3/i.test(m)) list = ["auto", "low", "high", "max"];
    if ((p === "openai" || p === "sponsor") && /^gpt-[67]/.test(m))
      list = ["auto", "low", "medium", "high", "xhigh", "max"];
    if ((p === "openai" || p === "sponsor") && /^gpt-[34]/.test(m)) list = ["auto"];
    return Object.fromEntries(list.map((k) => [k, efforts[k]]));
  };
  const checkLabel = "已征得本人同意，允许保存并在回答时使用这些记忆";
  const humanModel = (s) => String(s || "待选模型").replace(/^gpt-([\d.]+)-astra$/, "GPT-$1 Astra");
  const attention = new Set([
    "quota",
    "budget",
    "busy",
    "auth",
    "session",
    "rate",
    "offline",
    "failure",
    "uncertain",
    "format",
    "invalid",
    "media",
    "clock",
    "interrupted",
    "rejected",
    "revoked",
    "unsupported",
  ]);
  const status = (d) =>
    $("span", "fa-state " + (attention.has(d.state) ? "warn" : d.enabled ? "on" : ""), d.status);
  function avatar(title, owner = false) {
    const n = $("span", "fa-avatar" + (owner ? " fa-home" : ""));
    if (owner) n.append(icon("home"));
    else n.textContent = Array.from(title)[0] || "人";
    return n;
  }
  function section(title, body, ...actions) {
    return group("fa-block", group("fa-bar", $("h2", "", title), ...actions), body);
  }
  window.FamilyPanel = function (root, send, opts = {}) {
    root.classList.add("fa");
    let visible = false,
      task = 0,
      dirty = false,
      info = null,
      timer,
      flow,
      dialog = null,
      locked = false;
    const busyState = (v) => {
      locked = v;
      opts.changed?.();
    };
    const changed = (v) => {
      dirty = !!v;
      opts.changed?.();
    };
    const main = $("div", "fa-main"),
      feedback = $("div", "fa-toast");
    feedback.hidden = true;
    feedback.setAttribute("role", "status");
    feedback.setAttribute("aria-live", "polite");
    root.replaceChildren(main, feedback);
    let notif;
    function tip(text, err = false) {
      feedback.classList.toggle("fa-bad", err);
      feedback.textContent = text;
      feedback.hidden = false;
      clearTimeout(notif);
      notif = setTimeout(() => (feedback.hidden = true), 5200);
    }
    async function call(action, data = {}) {
      const response = await send({ action, ...data });
      if (!response || !response.ok) throw Error(response?.message || "暂时无法连接，请重试。");
      return response.result;
    }
    function fail(error) {
      tip(error?.message || "操作暂未完成，请重试。", true);
    }
    function ask(title, body, yes, run, danger = false) {
      if (dialog || locked) return;
      dialog = $("dialog", "fa-modal");
      const d = dialog;
      d.setAttribute("aria-label", title);
      const cancel = button("取消", () => d.close());
      const accept = button(
        yes,
        () => {
          d.close();
          dialog = null;
          run();
        },
        danger ? "fa-danger" : "fa-primary",
      );
      d.append($("h2", "", title), $("p", "", body), group("fa-actions", cancel, accept));
      d.addEventListener(
        "close",
        () => {
          d.remove();
          if (dialog === d) dialog = null;
        },
        { once: true },
      );
      root.append(d);
      d.showModal();
      cancel.focus();
    }
    function mayLeave(next) {
      if (locked) {
        tip("正在处理，请稍等。");
        return false;
      }
      if (!dirty) return true;
      ask(
        "放弃未保存的修改？",
        "离开后，刚才填写的内容不会保留。",
        "放弃修改",
        () => {
          changed(false);
          next();
        },
        true,
      );
      return false;
    }
    function clear() {
      clearTimeout(timer);
      if (flow) {
        call("cancelPair", flow).catch(() => {});
        flow = null;
      }
      if (dialog) {
        dialog.close();
        dialog = null;
      }
      main.querySelectorAll("input[type=password],textarea").forEach((x) => (x.value = ""));
      main.replaceChildren();
      changed(false);
      feedback.hidden = true;
    }
    function transition() {
      clear();
      task++;
      root.scrollTop = 0;
      main.scrollTop = 0;
      return task;
    }
    function alive(n) {
      return visible && task === n;
    }
    async function doAction(btn, fn) {
      if (locked) return;
      const n = task;
      busyState(true);
      if (btn) btn.disabled = true;
      try {
        await fn(n);
      } catch (error) {
        if (alive(n)) fail(error);
      } finally {
        busyState(false);
        if (btn) btn.disabled = false;
      }
    }
    function header(title, secondary, extras = [], back = null) {
      const left = group("fa-heading", $("h1", "", title), $("p", "", secondary));
      if (back)
        left.prepend(
          button(
            "家人列表",
            () => {
              if (mayLeave(back)) back();
            },
            "fa-back",
            "back",
          ),
        );
      const h = group("fa-header", left, group("fa-actions", ...extras));
      main.append(h);
      return h;
    }

    const fx = (kind, value) => {
      const n = Number(value);
      const sign = kind === "CNY" ? "¥" : "$";
      if (n > 0 && n < 0.000001) return "<" + sign + "0.000001";
      return (
        sign + n.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 6 })
      );
    };
    function budgetText(x) {
      if (!x) return "设置月预算、费用提醒和备用模型";
      const cash = (n) => fx(x.currency, n);
      const pieces = [
        (x.unknown ? "本月已计价约 " : "本月约 ") + cash(x.spent),
        x.limit ? "预算 " + cash(x.limit) : "不限制",
      ];
      if (x.unknown) pieces.push(x.unknown + " 笔待核对");
      if (x.capped) pieces.push("已达预算");
      else if (x.warning) pieces.push("已到提醒线");
      if (x.active) pieces.push("备用 · " + humanModel(x.backupModel));
      else if (x.message && x.reason !== "uncertain") pieces.push(x.message);
      if (x.exhausted && !x.review && x.recovery?.minutes)
        pieces.push(x.recovery.checking ? "检查主模型中" : "恢复后自动切回");
      return pieces.join(" · ");
    }
    const periods = { 15: "15 分钟", 30: "30 分钟", 60: "1 小时", 180: "3 小时", 360: "6 小时" };
    function recoveryText(x) {
      const s = x.recovery;
      if (!s?.minutes || x.review) return "";
      const time = (t) =>
        new Date(t * 1000).toLocaleString("zh-CN", {
          month: "numeric",
          day: "numeric",
          hour: "2-digit",
          minute: "2-digit",
          hour12: false,
        });
      if (!x.exhausted) {
        if (s.result === "restored") return time(s.last) + " 已自动切回主模型，检查已停止";
        return "自动切回已开启 · 仅在 OpenAI 额度不足后每 " + periods[s.minutes] + " 检查一次";
      }
      if (s.checking) return "正在检查 OpenAI 可用性，本机回复不受影响";
      const state = {
        quota: "额度仍不足",
        rate: "暂时限流",
        busy: "服务繁忙",
        offline: "连接未成功",
        format: "未收到有效回复",
        auth: "请核对主连接授权",
        invalid: "请核对主模型设置",
        changed: "设置已变更",
        interrupted: "上次检查中断",
        budget: "已到提醒线或预算不足，暂停付费检查",
      };
      if (s.result === "budget") return state.budget;
      const previous = s.last
        ? time(s.last) + " " + (state[s.result] || "尚未恢复")
        : "恢复后自动切回";
      return previous + (s.next ? " · 下次检查 " + time(s.next) : "");
    }
    function moneyLink(d, host = false) {
      const link = $("button", "fa-row fa-fee-link");
      link.type = "button";
      link.setAttribute("aria-label", "预算与备用");
      const more = desc("预算与备用", budgetText(d.budget));
      if (d.budget?.alert) more.lastChild.classList.add("fa-notice-text");
      link.append(icon("wallet"), more, icon("next"));
      link.onclick = () => {
        const go = () => openBudget(d, host);
        if (mayLeave(go)) go();
      };
      return link;
    }
    async function openBudget(person, host = false) {
      const here = task;
      const id = host ? "@host" : person.id;
      try {
        const data = await call("budget", { id });
        if (!alive(here) || dirty) return;
        renderBudget(person, id, data);
      } catch (e) {
        if (alive(here)) fail(e);
      }
    }
    function renderBudget(person, id, snapshot) {
      const n = transition(),
        host = id === "@host";
      const p = snapshot.policy,
        alt = p.backup,
        conn = alt?.connection || {};
      const head = header(
        person.name + "的预算与备用",
        "费用按电脑所在时区的自然月统计。",
        [],
        async () => {
          if (host) {
            const here = task;
            try {
              const fresh = await call("list");
              if (alive(here)) {
                info = fresh;
                hostPage();
              }
            } catch (e) {
              fail(e);
            }
          } else openEditor(id);
        },
      );
      head.querySelector(".fa-back span").textContent = "返回" + person.name;
      const body = $("div", "fa-fees");
      const summary = $("div", "fa-spend");
      const target = { id, revision: snapshot.revision, identity: snapshot.identity };
      const numeric = (caption, value = "", placeholder = "", max = 15) => {
        const node = field(caption, value, "text", max);
        node.inputMode = "decimal";
        node.placeholder = placeholder;
        return node;
      };
      const disabledWhileDirty = (run) => () => {
        if (dirty) {
          tip("请先保存设置，或返回后再打开。", true);
          return;
        }
        run();
      };
      async function update(op, params, message) {
        await doAction(null, async (seq) => {
          const saved = await call(op, { ...target, ...params });
          if (!alive(seq)) return;
          person.budget = saved;
          renderBudget(person, id, saved);
          tip(message);
        });
      }
      function reconcile() {
        if (dialog || locked) return;
        const box = (dialog = $("dialog", "fa-modal"));
        box.setAttribute("aria-label", "校准本月已用");
        const amount = numeric("本月已用金额", "", snapshot.currency);
        const cancel = button("取消", () => box.close());
        const apply = button(
          "确认校准",
          () => {
            const val = amount.value.trim();
            if (!/^\d{1,8}(\.\d{1,6})?$/.test(val)) {
              error.textContent = "请填非负金额，最多 6 位小数。";
              amount.focus();
              return;
            }
            const params = {
              confirm: true,
              amount: val,
              month: snapshot.month,
              stamp: snapshot.stamp,
            };
            box.close();
            dialog = null;
            update("reconcile", params, "已校准本月已用金额。");
          },
          "fa-primary",
        );
        const error = $("small", "fa-notice-text");
        box.append(
          $("h2", "", "校准本月已用"),
          $(
            "p",
            "",
            "按账单填写 " +
              person.name +
              " 这一个人本月的累计费用。将替换当前估算并解除待核对的预留。",
          ),
          line("本月已用金额 · " + snapshot.currency, amount),
          error,
          group("fa-actions", cancel, apply),
        );
        box.addEventListener(
          "close",
          () => {
            box.remove();
            if (dialog === box) dialog = null;
          },
          { once: true },
        );
        root.append(box);
        box.showModal();
        amount.focus();
      }
      function drawSummary(x) {
        const cash = (v) => fx(x.currency, v);
        const right = group(
          "fa-cost-value",
          $("strong", "", x.limit ? cash(x.remaining) : "不限制"),
          $("small", "", x.limit ? "可用预算" : "月预算"),
        );
        const left = group(
          "fa-cost-value",
          $("strong", "", cash(x.spent)),
          $("small", "", x.unknown ? "本月已计价 · 估算" : "本月已用 · 估算"),
        );
        const date = x.month.replace("-", " 年 ") + " 月";
        const statusText = x.active
          ? "备用 · " + humanModel(x.backupModel)
          : "主用 · " + humanModel(x.primaryModel);
        const title = group("fa-cost-head", $("span", "", date), $("span", "", statusText));
        summary.replaceChildren(title, group("fa-cost-head", left, right));
        if (x.limit) {
          const bar = $("progress", "fa-meter" + (x.capped ? " full" : x.warning ? " warn" : ""));
          bar.max = 100;
          bar.value = Math.min(100, (Number(x.spent) / Number(x.limit)) * 100);
          bar.setAttribute("aria-label", "本月已用比例");
          summary.append(bar);
        }
        const details = [];
        if (x.limit) details.push("预算 " + cash(x.limit));
        if (x.threshold) details.push("提醒线 " + cash(x.threshold));
        if (+x.reserved) details.push("预留 " + cash(x.reserved));
        if (x.calls) details.push(x.calls + " 次调用");
        if (x.recovery?.checks) details.push("本月检查 " + x.recovery.checks + " 次");
        if (x.adjusted) details.push("已手动校准");
        if (x.pending) details.push("正在计费");
        if (details.length) summary.append($("small", "fa-cost-line", details.join("　·　")));
        const notes = [];
        if (x.capped) notes.push("已达预算，停止新的付费请求。");
        else if (x.warning) notes.push("已到费用提醒线。");
        if (x.unknown) notes.push(x.unknown + " 笔用量待核对，请对照账单校准。");
        if (x.message && !["uncertain", "cap", "threshold"].includes(x.reason))
          notes.push(x.message + "。");
        if (x.active) notes.push("已使用备用模型。");
        if (+x.primaryCost || +x.backupCost) {
          summary.append(
            $(
              "small",
              "fa-cost-line",
              "模型调用估算　主用 " +
                cash(x.primaryCost) +
                "　·　备用 " +
                cash(x.backupCost) +
                (x.adjusted ? "（不含手动校准）" : ""),
            ),
          );
        }
        if (notes.length) summary.append($("div", "fa-cost-alert", notes.join("")));
        const recovery = recoveryText(x);
        if (recovery) {
          const message = $("small", "fa-cost-line", recovery);
          message.setAttribute("role", "status");
          summary.append(message);
        }
        const repair = button("校准本月已用", disabledWhileDirty(reconcile), "fa-link");
        repair.disabled = x.pending;
        const items = group("fa-bill-ops", repair);
        if (x.exhausted && !x.recovery?.checking) {
          items.append(
            button(
              "切回主模型",
              disabledWhileDirty(() =>
                ask(
                  "恢复主模型？",
                  "请先核对主 API 的可用额度。原来的预算、记忆和提醒线都保留。",
                  "确认切回",
                  () =>
                    update(
                      "resetRoute",
                      { confirm: true },
                      "已解除额度不足状态，下一条新消息按预算选择。",
                    ),
                ),
              ),
              "fa-link",
            ),
          );
        }
        summary.append(items);
      }
      drawSummary(snapshot);
      const mode = select(
        "月预算",
        { unlimited: "不限制", month: "设置每月上限" },
        p.limit ? "month" : "unlimited",
      );
      const currency = select("计费币种", { USD: "美元 USD", CNY: "人民币 CNY" }, p.currency);
      const cap = numeric("每月金额", p.limit, "例如 20.00");
      const capRow = line("每月金额", cap);
      const [warnRow, warn] = toggle("费用提醒", "仅在这台电脑的管理端和系统托盘提醒。", p.warn);
      const percent = numeric("提醒比例", String(p.percent), "80", 3);
      percent.inputMode = "numeric";
      const ratioHelp = $("small", "fa-help");
      const ratio = group(
        "fa-ratio",
        line("用到预算的百分之几时提醒", group("fa-inline", percent, $("span", "", "%"))),
        ratioHelp,
      );
      const threshold = numeric("提醒金额", p.notify, "留空则不设提醒线");
      const alertLine = line("本月用到多少时提醒", threshold, "达到金额后仍可使用。");
      const costs = group(
        "fa-form fa-fees-form",
        group("fa-split", line("月预算", mode), line("计费币种", currency)),
        capRow,
        warnRow,
        ratio,
        alertLine,
      );
      const [enableRow, enable] = toggle(
        "自动切换备用模型",
        "主 API 额度不足或剩余预算不够时，最多换一次。",
        !!alt,
      );
      const [earlyRow, early] = toggle("到提醒线就切换", "新月份自动恢复主模型。", p.early);
      const [busyRow, busy] = toggle(
        "短时限流也切换",
        "收到明确的限流或繁忙状态时，只切换本次。",
        p.busy,
      );
      const [imgRow, vision] = toggle(
        "备用模型可看图",
        "只在本人开启图片且备用模型支持时使用。",
        alt?.vision,
      );
      const [permitRow, permit] = toggle(
        "已确认本人同意使用备用连接",
        "切换后沿用本人的长期记忆和已开启的上下文。",
        !!alt && !snapshot.review,
      );
      const apis = { same: "沿用主 API，换模型", ...providers };
      if (!info.sponsor) delete apis.sponsor;
      if (info.demo)
        for (const k of Object.keys(apis)) if (!["same", "local"].includes(k)) delete apis[k];
      const api = select("备用 API", apis, conn.provider || "same");
      const key = field("备用密钥", "", "password", 1024);
      const url = field("备用接口地址", conn.base, "url", 300);
      const keyRow = line("备用密钥", key);
      const baseRow = line("备用接口地址", url);
      const model = field("备用模型 ID", conn.model);
      model.placeholder = info.demo ? "demo-plus" : "填写或读取备用模型";
      const altSource = () => (api.value === "same" ? snapshot.primaryProvider : api.value);
      const effort = select(
        "备用强度",
        effortLabels(altSource(), model.value),
        conn.effort || "auto",
      );
      const pick = select("备用可用模型", {}, "");
      pick.hidden = true;
      const connection = () => ({ provider: api.value, base: url.value, secret: key.value });
      const fetchModels = button(
        "读取模型",
        () =>
          doAction(fetchModels, async (seq) => {
            const original = connection();
            const rows = await call("backupModels", { ...target, connection: original });
            if (!alive(seq) || JSON.stringify(original) !== JSON.stringify(connection())) return;
            setOptions(
              pick,
              { "": "请选择备用模型", ...Object.fromEntries(rows.models.map((k) => [k, k])) },
              model.value,
            );
            pick.hidden = false;
            pick.focus();
          }),
        "fa-plain",
        "refresh",
      );

      function rateFields(label, spec, kind, idFn) {
        const input = numeric(label + "输入单价", spec?.input, "每百万 tokens");
        const output = numeric(label + "输出单价", spec?.output, "每百万 tokens");
        const cached = numeric(label + "缓存命中单价", spec?.cached, "选填，默认同输入");
        const costMode = select(label + "计价方式", {}, "");
        const infoLine = $("small", "fa-help");
        const custom = group(
          "fa-price-inputs",
          line("输入", input),
          line("输出", output),
          line("缓存命中", cached),
        );
        const priceTitle = $("span", "fa-label");
        const row = group(
          "fa-priced",
          group("fa-price-top", priceTitle, costMode),
          custom,
          infoLine,
        );
        function redraw(initial = false) {
          const opts = { auto: "参考单价", manual: "自填单价" };
          if (kind() === "local") opts.free = "确认本机免费";
          const val = initial ? spec?.mode || "auto" : costMode.value;
          setOptions(costMode, opts, val);
          const provider = kind() === "sponsor" ? "openai" : kind();
          const modelId = idFn().trim();
          priceTitle.textContent = label + "计价方式";
          const rowPrices = snapshot.tariffs[provider]?.[modelId];
          const tariff = Array.isArray(rowPrices) ? rowPrices : null;
          const local = kind() === "local";
          custom.hidden = costMode.value !== "manual";
          infoLine.classList.remove("fa-notice-text");
          if (costMode.value === "free") infoLine.textContent = "仅适用于完全不收费的本机服务。";
          else if (costMode.value === "manual")
            infoLine.textContent =
              "每百万 tokens 的单价，单位为 " + currency.value + "。两种模型需用同一种币种填写。";
          else if (tariff && currency.value === tariff[0]) {
            const values = tariff.slice(1).map((value) => fx(tariff[0], value));
            infoLine.textContent =
              "每百万 tokens 输入 " +
              values[0] +
              "，输出 " +
              values[1] +
              "，命中缓存 " +
              values[2] +
              (values[3] ? "，写入缓存 " + values[3] : "") +
              "。" +
              (provider === "deepseek" ? "按高峰价预估。" : "标准短上下文。") +
              "核对于 " +
              snapshot.asOf +
              "。";
          } else {
            const need = mode.value === "month" || (warn.checked && threshold.value.trim());
            const words = local
              ? "如不计费可选「确认本机免费」。"
              : tariff
                ? "参考价为 " + tariff[0] + "，请按当前币种填写。"
                : "可按供应商账单自填。";
            infoLine.textContent = (need ? "请提供单价。" : "暂无同币种参考价。") + words;
            if (need) infoLine.classList.add("fa-notice-text");
          }
        }
        costMode.onchange = () => redraw();
        redraw(true);
        function reset() {
          costMode.value = "auto";
          input.value = output.value = cached.value = "";
          redraw();
        }
        return {
          row,
          redraw,
          reset,
          value: () => ({
            mode: costMode.value,
            input: input.value.trim(),
            output: output.value.trim(),
            cached: cached.value.trim(),
          }),
        };
      }
      const mainRate = rateFields(
        "主模型",
        p.primary,
        () => snapshot.primaryProvider,
        () => snapshot.primaryModel,
      );
      const spareRate = rateFields("备用模型", alt?.rate, altSource, () => model.value);
      const interval = select(
        "自动切回主模型",
        {
          0: "关闭，手动切回",
          ...Object.fromEntries(
            Object.entries(periods).map(([key, duration]) => [key, "每 " + duration + " 检查"]),
          ),
        },
        p.returnMinutes || 0,
      );
      const intervalRow = line(
        "自动切回主模型",
        interval,
        "仅因 OpenAI 额度不足切到本机时检查。用固定短句验证主模型，不发送聊天和记忆。成功后自动切回并停止检查，可能产生少量费用。",
      );
      const listed = $("small", "fa-help fa-apinote");
      const fallbackForm = group(
        "fa-backup-row",
        line("备用 API", api),
        listed,
        baseRow,
        keyRow,
        group(
          "fa-split",
          line("备用模型 ID", group("fa-inline", model, fetchModels)),
          line("备用强度", effort),
        ),
        pick,
        spareRate.row,
        intervalRow,
        earlyRow,
        busyRow,
        imgRow,
        permitRow,
      );
      const switcher = group("fa-form fa-fees-form", enableRow, fallbackForm);
      function switchProvider(reset) {
        const custom = ["compatible", "responses", "local"].includes(api.value);
        intervalRow.hidden =
          !["openai", "sponsor"].includes(snapshot.primaryProvider) || api.value !== "local";
        if (reset) {
          interval.value = "0";
          key.value = "";
          permit.checked = false;
          pick.hidden = true;
          url.value =
            api.value === conn.provider
              ? conn.base || ""
              : api.value === "local"
                ? "http://127.0.0.1:11434/v1"
                : "";
          model.value = api.value === conn.provider ? conn.model || "" : "";
          effort.value = "auto";
          spareRate.reset();
        }
        baseRow.hidden = !custom;
        keyRow.hidden = info.demo || api.value === "same" || api.value === "sponsor";
        key.placeholder =
          conn.hasKey &&
          api.value === conn.provider &&
          (!custom || url.value.replace(/\/+$/, "") === conn.base)
            ? "已加密保存，留空沿用"
            : api.value === "local"
              ? "没有密钥时留空"
              : "填入该服务的密钥";
        baseRow.lastChild.textContent =
          api.value === "local" ? "例如 http://127.0.0.1:11434/v1" : "填写 HTTPS 根地址。";
        listed.textContent =
          api.value === "same"
            ? "同一账户的模型可能共用余额。防止断供，建议选独立 API 或本机模型。"
            : api.value === "sponsor"
              ? "使用本机已配置的 OpenAI API。"
              : "只在本人的备用模型启用时发送必要记忆和对话。";
        adjust();
      }
      function adjust() {
        const levels = effortLabels(altSource(), model.value);
        setOptions(effort, levels, effort.value || "auto");
        effort.disabled = Object.keys(levels).length === 1;
        spareRate.redraw();
      }
      function redraw() {
        const finite = mode.value === "month";
        capRow.hidden = !finite;
        capRow.firstChild.textContent = "每月金额 · " + currency.value;
        ratio.hidden = !finite || !warn.checked;
        ratioHelp.textContent =
          Number(cap.value) > 0 && +percent.value > 0 && +percent.value <= 100
            ? "本月约用到 " +
              fx(currency.value, (Number(cap.value) * Number(percent.value)) / 100) +
              " 时提醒"
            : "可填 1 到 100 的整数";
        alertLine.hidden = finite || !warn.checked;
        alertLine.firstChild.textContent = "本月用到多少时提醒 · " + currency.value;
        fallbackForm.hidden = !enable.checked;
        earlyRow.hidden = !warn.checked || (!finite && !threshold.value.trim());
        mainRate.redraw();
        spareRate.redraw();
      }
      api.onchange = () => switchProvider(true);
      url.oninput = () => {
        key.value = "";
        permit.checked = false;
        pick.hidden = true;
        switchProvider(false);
      };
      key.oninput = () => {
        pick.hidden = true;
        permit.checked = false;
      };
      model.oninput = adjust;
      pick.onchange = () => {
        if (pick.value) {
          model.value = pick.value;
          adjust();
          changed(true);
        }
      };
      for (const v of [cap, threshold, percent]) v.addEventListener("input", redraw);
      for (const v of [currency, mode, enable, warn]) v.addEventListener("change", redraw);
      currency.addEventListener("change", () => {
        cap.value = threshold.value = "";
        mainRate.reset();
        spareRate.reset();
        redraw();
        tip("币种已更换，请重新填写金额和单价。");
      });
      switchProvider(false);
      redraw();
      const modelTitle = $("strong", "fa-model-tag", humanModel(snapshot.primaryModel));
      const priceArea = group("fa-form fa-fees-form", modelTitle, mainRate.row);
      const note = $(
        "small",
        "fa-fee-note",
        "按返回用量估算，实际扣款以账单为准。设置月上限后会先预留本次费用，余额不够时只可用确认免费的本机模型。" +
          (host ? " 设置月上限时优先用微信语音转写，缺少转写再尝试本机识别。" : ""),
      );
      const apply = button(
        "保存预算与备用",
        () => {
          const finite = mode.value === "month";
          const primary = mainRate.value();
          const validAmount = /^\d{1,8}(\.\d{1,2})?$/;
          if (finite && (!validAmount.test(cap.value.trim()) || Number(cap.value) <= 0)) {
            cap.focus();
            tip("请填每月上限，最多保留两位小数。", true);
            return;
          }
          if (
            finite &&
            warn.checked &&
            (!/^\d+$/.test(percent.value) || +percent.value < 1 || +percent.value > 100)
          ) {
            percent.focus();
            tip("请填写 1 到 100 的整数。", true);
            return;
          }
          if (enable.checked && !model.value.trim()) {
            model.focus();
            tip("请填写备用模型 ID。", true);
            return;
          }
          if (enable.checked && !permit.checked) {
            permit.focus();
            tip("请先确认本人同意使用备用连接。", true);
            return;
          }
          const policy = {
            currency: currency.value,
            primary,
            limit: finite ? cap.value.trim() : "",
            percent: finite && warn.checked ? Number(percent.value) : p.percent,
            warn: warn.checked,
            notify: finite || !warn.checked ? "" : threshold.value.trim(),
            early: early.checked && !earlyRow.hidden,
            busy: busy.checked,
            returnMinutes: enable.checked && !intervalRow.hidden ? Number(interval.value) : 0,
            consent: permit.checked,
            backup: enable.checked
              ? {
                  connection: { ...connection(), model: model.value.trim(), effort: effort.value },
                  rate: spareRate.value(),
                  vision: vision.checked,
                }
              : null,
          };
          const go = () => update("saveBudget", { policy }, "已保存，下一条新消息生效。");
          if (enable.checked && (api.value !== "same" || !alt || snapshot.review)) {
            ask(
              "启用备用模型？",
              "仅 " +
                person.name +
                " 使用。切换后沿用本人的记忆，主备共用本月预算。" +
                (policy.returnMinutes
                  ? "额度不足后每 " +
                    periods[policy.returnMinutes] +
                    " 检查主模型，检查可能产生少量费用。"
                  : ""),
              "确认保存",
              go,
            );
          } else go();
        },
        "fa-primary",
        "check",
      );
      body.append(
        summary,
        section("每月预算与提醒", costs),
        section("主模型单价", priceArea),
        section("备用模型", switcher),
        note,
      );
      body.addEventListener("input", () => changed(true));
      body.addEventListener("change", () => changed(true));
      main.append(
        body,
        group(
          "fa-bottom",
          $("small", "fa-help", "只修改 " + person.name + " 的费用和备用设置。"),
          apply,
        ),
      );
      let warned = false;
      async function refreshCosts() {
        try {
          if (!alive(n) || dialog || locked || document.hidden) return;
          const x = await call("budget", { id });
          if (!alive(n) || dialog || locked) return;
          if (x.revision !== target.revision || x.identity !== target.identity) {
            if (!dirty) renderBudget(person, id, x);
            else if (!warned) {
              tip("模型或预算已更新，重新打开后核对。", true);
              warned = true;
            }
            return;
          }
          if (
            x.stamp !== snapshot.stamp ||
            x.month !== snapshot.month ||
            x.pending !== snapshot.pending
          ) {
            snapshot = x;
            drawSummary(x);
          }
        } catch (err) {
          if (alive(n)) fail(err);
        } finally {
          if (alive(n)) timer = setTimeout(refreshCosts, 6000);
        }
      }
      timer = setTimeout(refreshCosts, 6000);
    }
    function drawPeople(state) {
      const list = $("div", "fa-roster");
      const people = state.host ? [{ ...state.host, host: true }, ...state.people] : state.people;
      for (const d of people) {
        const b = $("button", "fa-person");
        b.type = "button";
        b.setAttribute("aria-label", "管理" + d.name);
        const detail = [
          providers[d.provider] || d.providerName || "自定义连接",
          humanModel(d.model),
          efforts[d.effort] || d.effort || "",
        ].filter(Boolean);
        const meta = desc(d.name, detail.join(" · "));
        if (d.host) meta.firstChild.append($("span", "fa-hostflag", "原有助手"));
        if (d.budget)
          meta.append(
            $("small", d.budget.alert ? "fa-notice-text" : "fa-minicost", budgetText(d.budget)),
          );
        b.append(avatar(d.name, d.host), meta, status(d), icon("next"));
        b.onclick = () => (d.host ? hostPage() : openEditor(d.id));
        list.append(b);
      }
      return list;
    }
    async function home() {
      const n = transition();
      const add = button("添加家人", () => edit(null), "fa-primary", "plus");
      const head = header("家人", "每人独立设置模型和记忆。", [add]);
      add.disabled = true;
      let roster, previous;
      const reload = async () => {
        try {
          const state = await call("list");
          if (!alive(n)) return;
          info = state;
          add.disabled = false;
          const sign = JSON.stringify(state);
          if (previous !== sign) {
            previous = sign;
            if (roster) roster.remove();
            if (state.demo && !main.querySelector(".fa-demo"))
              main.append($("div", "fa-demo", "离线演示 · 不连接真实微信或模型，退出后清空数据。"));
            const count = state.people.length + (state.host ? 1 : 0);
            const content = drawPeople(state);
            if (!count) {
              const empty = group(
                "fa-empty",
                avatar("", true),
                $("strong", "", "先添加一位家人"),
                $("p", "", "为家人设置称呼和 API，准备好后再让本人扫码。"),
              );
              content.append(empty);
            }
            const message = group(
              "fa-footnote",
              icon("qr"),
              $("span", "", "添加后默认暂停。本人扫码并确认后，再开启自动回复。"),
            );
            roster = group("fa-wrap", section("成员 · " + count, content), message);
            main.append(roster);
          }
        } catch (error) {
          if (alive(n)) fail(error);
        } finally {
          if (alive(n)) timer = setTimeout(reload, 6000);
        }
      };
      await reload();
    }
    async function openEditor(id) {
      const n = task;
      try {
        const data = await call("get", { id });
        if (alive(n)) edit(data);
      } catch (error) {
        if (alive(n)) fail(error);
      }
    }
    function memoryFields(d, host = false) {
      const m = field("长期记忆", d?.memory, "textarea", 4000);
      m.rows = 5;
      m.placeholder = "例如，喜欢用简短中文回答，做饭时通常按两人份计算。";
      const [label, consent] = toggle(checkLabel, "", !!d?.memory);
      const counter = $("small", "fa-count");
      const update = () => {
        label.hidden = !m.value.trim();
        counter.textContent = m.value.length + " / 4000";
      };
      m.addEventListener("input", update);
      update();
      const content = group(
        "fa-form",
        line(
          "长期记忆",
          m,
          host
            ? "补充原来的专属资料，清空这里不会修改原资料簿。"
            : "只供这位家人使用，切换模型后仍保留。",
        ),
        counter,
        label,
      );
      return { m, consent, content };
    }
    function hostPage() {
      const n = transition(),
        d = info.host;
      header(d.name, "原有微信入口、设置和资料继续使用。", [], home);
      const actions = $("div", "fa-rows");
      for (const [name, sub, key, ico] of [
        ["API 连接", d.providerName || providers[d.provider] || "当前服务商", "api", "api"],
        [
          "模型和强度",
          humanModel(d.model) + " · " + (efforts[d.effort] || d.effort),
          "general",
          "model",
        ],
        ["资料簿", "查看原有专属资料", "book", "book"],
      ]) {
        const b = $("button", "fa-row");
        b.type = "button";
        b.setAttribute("aria-label", name);
        b.append(icon(ico), desc(name, sub), icon("next"));
        b.onclick = () => {
          if (mayLeave(() => opts.jump?.(key))) opts.jump?.(key);
        };
        actions.append(b);
      }
      actions.append(moneyLink(d, true));
      main.append(section("原有设置", actions));
      call("hostRead")
        .then((data) => {
          if (!alive(n)) return;
          const { m, consent, content } = memoryFields(data, true);
          content.addEventListener("input", () => changed(true));
          const save = button(
            "保存补充记忆",
            () =>
              doAction(save, async (seq) => {
                const saved = await call("hostSave", {
                  memory: m.value,
                  revision: data.revision,
                  memoryOK: consent.checked,
                });
                if (alive(seq)) {
                  data.revision = saved.revision;
                  changed(false);
                  tip("已保存，仅在新的回复中使用。");
                }
              }),
            "fa-primary",
            "check",
          );
          main.append(section("补充记忆", content), group("fa-bottom", save));
        })
        .catch(fail);
    }
    function qr(d) {
      if (dialog || locked) return;
      const n = task;
      const box = (dialog = $("dialog", "fa-modal fa-pair"));
      box.setAttribute("aria-label", "绑定微信");
      const title = $("h2", "", "让" + d.name + "用本人微信扫码");
      const state = $("p", "", "正在申请专属二维码…"),
        canvas = $("canvas", "fa-code");
      canvas.hidden = true;
      const reset = button("关闭", () => box.close());
      box.append(
        title,
        state,
        canvas,
        $("small", "", "请勿转发给其他人。绑定成功后仍需手动开启。"),
        reset,
      );
      root.append(box);
      box.showModal();
      let t;
      box.addEventListener(
        "close",
        () => {
          if (dialog === box) dialog = null;
          box.remove();
          clearTimeout(t);
          if (flow) {
            call("cancelPair", flow).catch(() => {});
            flow = null;
          }
          if (alive(n)) openEditor(d.id);
        },
        { once: true },
      );
      function err(e) {
        if (dialog === box) {
          state.textContent = e?.message || "绑定尚未完成。";
          canvas.hidden = true;
        }
      }
      function draw(rows) {
        const len = rows.length;
        if (len > 192 || !len || !rows.every((r) => r.length === len && /^[01]+$/.test(r)))
          throw Error("二维码格式异常");
        const ctx = canvas.getContext("2d");
        canvas.width = canvas.height = len * 5;
        ctx.fillStyle = "#fff";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.fillStyle = "#000";
        rows.forEach((r, y) =>
          Array.from(r, (bit, x) => {
            if (bit === "1") ctx.fillRect(x * 5, y * 5, 5, 5);
          }),
        );
        canvas.hidden = false;
      }
      async function check() {
        if (dialog !== box || !flow || !alive(n)) return;
        try {
          const r = await call("pairStatus", flow);
          if (dialog !== box || !alive(n)) return;
          if (r.matrix && canvas.hidden) draw(r.matrix);
          if (r.state === "confirmed") {
            box.close();
            tip("已绑定。请检查设置后开启自动回复。");
            return;
          }
          if (r.state === "error" || r.state === "expired") {
            err(Error(r.message || "二维码已过期，请关闭后重新绑定。"));
            return;
          }
          state.textContent =
            r.state === "confirming"
              ? "已扫码，请在微信确认。"
              : r.matrix
                ? "请使用微信扫一扫"
                : "正在申请专属二维码…";
          t = setTimeout(check, 1400);
        } catch (e) {
          err(e);
        }
      }
      call("pair", { id: d.id, revision: d.revision, confirm: true })
        .then((data) => {
          if (data.simulated) {
            box.close();
            return;
          }
          const handle = { id: d.id, key: data.key };
          if (dialog !== box || !alive(n)) {
            call("cancelPair", handle).catch(() => {});
            return;
          }
          flow = handle;
          check();
        })
        .catch(err);
    }
    function edit(d) {
      const n = transition(),
        item = d || {
          name: "",
          model: "",
          effort: "auto",
          id: "",
          revision: 0,
          provider: "openai",
        };
      const saving = button(d ? "保存设置" : "保存家人", () => save(), "fa-primary", "check");
      const name = field("称呼", item.name, "text", 28);
      name.placeholder = "家人平时用的称呼";
      const targets = { id: item.id, revision: item.revision };
      const top = header(
        d ? d.name : "添加家人",
        d ? "只修改这位家人的设置。" : "先设置档案，稍后绑定微信。",
        d ? [status(d)] : [],
        home,
      );
      const content = $("div", "fa-fields");
      const choices = { ...providers };
      if (!info.sponsor) delete choices.sponsor;
      if (info.demo) {
        for (const k of Object.keys(choices)) if (k !== "local") delete choices[k];
      }
      const pick = select("API 连接", choices, info.demo ? "local" : item.provider);
      const key = field("API 密钥", "", "password", 1024);
      const base = field("接口地址", item.base, "url", 300);
      const [forgetRow, forget] = toggle("移除已保存的密钥", "下次开启前需要重新填写。", false);
      const keyField = line("API 密钥", key);
      const baseField = line("接口地址", base, "填写根地址，例如 https://example.com/v1");
      const connectionNote = $("div", "fa-hint");
      const optsModel = field("模型 ID", item.model);
      const strength = select("模型强度", effortLabels(pick.value, item.model), item.effort);
      const choicesList = select("可用模型", {}, "");
      choicesList.hidden = true;
      const fetchModels = button(
        "读取模型",
        () => {
          doAction(fetchModels, async (seq) => {
            const connection = {
              provider: pick.value,
              base: base.value,
              secret: key.value,
              forgetKey: forget.checked,
            };
            const out = await call("models", { ...targets, connection });
            if (
              !alive(seq) ||
              connection.provider !== pick.value ||
              connection.base !== base.value ||
              connection.secret !== key.value ||
              connection.forgetKey !== forget.checked
            )
              return;
            setOptions(
              choicesList,
              { "": "请选择模型", ...Object.fromEntries(out.models.map((k) => [k, k])) },
              optsModel.value,
            );
            choicesList.hidden = false;
            choicesList.focus();
            tip("读取到 " + out.models.length + " 个模型。请选支持对话的型号。");
          });
        },
        "fa-plain",
        "refresh",
      );
      choicesList.onchange = () => {
        if (!choicesList.value) return;
        optsModel.value = choicesList.value;
        changed(true);
        adjustStrength();
      };
      function adjustStrength() {
        const levels = effortLabels(pick.value, optsModel.value);
        setOptions(strength, levels, strength.value || "auto");
        strength.disabled = Object.keys(levels).length === 1;
      }
      function setConnection(change) {
        const p = pick.value,
          custom = ["compatible", "responses", "local"].includes(p);
        if (change) {
          key.value = "";
          forget.checked = false;
          choicesList.hidden = true;
          base.value =
            p === item.provider
              ? item.base || ""
              : p === "local"
                ? "http://127.0.0.1:11434/v1"
                : "";
          optsModel.value =
            p === item.provider
              ? item.model || ""
              : p === "sponsor"
                ? info.host?.suggested || ""
                : "";
          strength.value = "auto";
        }
        if (info.demo && !base.value) base.value = "http://127.0.0.1:11434/v1";
        const retain =
          p === item.provider &&
          (!custom || base.value.trim().replace(/\/+$/, "") === item.base) &&
          item.hasKey;
        baseField.hidden = !custom;
        forgetRow.hidden = !retain;
        keyField.hidden = p === "sponsor" || info.demo;
        key.placeholder = retain
          ? "已加密保存，留空沿用"
          : p === "local"
            ? "本机服务未设密钥时留空"
            : "可先留空，稍后填写";
        baseField.lastChild.textContent =
          p === "local"
            ? "仅限本机，例如 http://127.0.0.1:11434/v1"
            : "仅限 HTTPS。变更地址需要重新输入密钥。";
        optsModel.placeholder = info.demo
          ? "demo-light"
          : p === "openai" || p === "sponsor"
            ? "填写模型 ID 或从列表读取"
            : "填写已开通的模型 ID";
        connectionNote.hidden = p !== "sponsor";
        connectionNote.textContent =
          "由本机已配的 OpenAI API 付费。只共享费用，不复制任何人的记忆或密钥。";
        adjustStrength();
      }
      pick.onchange = () => setConnection(true);
      base.oninput = () => {
        key.value = "";
        forget.checked = false;
        choicesList.hidden = true;
        setConnection(false);
      };
      key.oninput = () => {
        choicesList.hidden = true;
        forget.checked = false;
      };
      forget.onchange = () => {
        if (forget.checked) key.value = "";
      };
      optsModel.oninput = adjustStrength;
      setConnection(false);
      const service = group(
        "fa-form",
        group("fa-split", line("称呼", name), line("API 连接", pick)),
        baseField,
        keyField,
        forgetRow,
        connectionNote,
        group(
          "fa-split",
          line("模型 ID", group("fa-inline", optsModel, fetchModels)),
          line("模型强度", strength),
        ),
        choicesList,
        $(
          "small",
          "fa-help",
          "选择「跟随模型」不会额外发送强度参数。自定义模型请按提供方支持的档位选择。",
        ),
      );
      const { m, consent, content: mem } = memoryFields(d);
      const [context, remember] = toggle(
        "接着上次聊",
        "保留最近 6 轮文字。更换服务商、密钥或长期记忆时清除旧上下文。",
        d?.remember,
      );
      const [image, images] = toggle(
        "接收图片",
        info.images ? "只把本条消息的首张图片交给支持看图的模型。" : "尚未安装可选的图片依赖。",
        d?.images,
      );
      const [audio, voice] = toggle(
        "接收语音转写",
        "使用微信随消息提供的转写文字。没有转写时跳过。",
        d?.voice,
      );
      const [lookup, web] = toggle(
        "按需联网查询",
        "仅 OpenAI 官方 GPT-6.3 Astra、美元自动计价且预算不限时可用。默认查地点和天气。每次搜索工具费约 0.01 美元，另计模型用量。",
        d?.web,
      );
      const [autoRow, auto] = toggle(
        "AI 自主判断",
        "扩展至所有公开主题。模型认为需要查证时，会提取公开关键词单独搜索，可能增加一次模型请求。闲聊可直接答复。",
        d?.webAuto,
      );
      function updateWeb() {
        const eligible = ["openai", "sponsor"].includes(pick.value);
        lookup.hidden = !eligible;
        web.disabled = !eligible;
        if (!eligible) web.checked = false;
        autoRow.hidden = !eligible || !web.checked;
        auto.disabled = autoRow.hidden;
        if (auto.disabled) auto.checked = false;
      }
      web.addEventListener("change", updateWeb);
      pick.addEventListener("change", updateWeb);
      updateWeb();
      images.disabled = !info.images;
      mem.append(context);
      const [clearRecent, forgetTurns] = toggle(
        "清掉已有上下文",
        "保存后生效，不会删除长期记忆。",
        false,
      );
      clearRecent.hidden = !d?.recent;
      mem.append(clearRecent);
      const options = group("fa-form", image, audio, lookup, autoRow);
      const pauseNote = $(
        "small",
        "fa-help",
        d?.enabled ? "改动后会暂停这位家人，请核对并重新开启。" : "",
      );
      const actions = group("fa-bottom", pauseNote, saving);
      function save() {
        if (!name.value.trim()) {
          name.focus();
          tip("请填写称呼。", true);
          return;
        }
        if (m.value.trim() && !consent.checked) {
          consent.focus();
          tip("请确认保存记忆的范围。", true);
          return;
        }
        const go = () =>
          doAction(saving, async (seq) => {
            const settings = {
              name: name.value,
              provider: pick.value,
              base: base.value,
              model: optsModel.value,
              effort: strength.value,
              secret: key.value,
              forgetKey: forget.checked,
              memory: m.value,
              memoryOK: consent.checked,
              clearRecent: forgetTurns.checked,
              remember: remember.checked,
              images: images.checked,
              voice: voice.checked,
              web: web.checked && !web.disabled,
              webAuto: auto.checked && !auto.disabled,
            };
            const result = await call("save", { ...targets, settings });
            if (!alive(seq)) return;
            edit(result);
            tip(
              d
                ? "设置已保存。"
                : result.ready
                  ? "已添加，可以绑定微信。"
                  : "已添加，请补齐 API 和模型后再开启。",
            );
          });
        if (d?.enabled && dirty)
          ask(
            "保存并暂停" + item.name + "？",
            "保存后请重新开启。其他家人照常使用。",
            "保存并暂停",
            go,
          );
        else go();
      }
      function run(action) {
        if (dirty) {
          tip("请先保存本页的修改。");
          return;
        }
        doAction(null, async (seq) => {
          const res = await call(action, { ...targets, confirm: true });
          if (!alive(seq)) return;
          if (action === "delete") {
            await home();
            tip("已删除这位家人在本机的档案。");
            return;
          }
          edit(res);
          tip(
            {
              start: "已开启，只回复新消息。",
              pause: "已暂停。",
              clear: "记忆已清空。",
              unbind: "本机绑定已解除。",
            }[action],
          );
        });
      }
      if (d) {
        let ctl;
        if (d.enabled) {
          ctl = button("暂停", () => run("pause"), "fa-plain");
        } else if (!d.bound) {
          ctl = button(
            info.demo ? "模拟绑定" : "绑定微信",
            () => {
              if (dirty) {
                tip("请先保存修改。");
                return;
              }
              ask(
                "准备给" + d.name + "绑定微信？",
                info.demo
                  ? "这次使用虚构编号，不会访问微信。"
                  : "请让本人扫码。请勿用正在其他助手中使用的微信重复扫码，以免旧连接失效。",
                info.demo ? "模拟绑定" : "显示二维码",
                () => qr(d),
              );
            },
            "fa-primary",
            "qr",
          );
        } else {
          ctl = button(
            "开启自动回复",
            () => {
              if (!d.ready) {
                tip("请先填好接口、密钥和模型。");
                return;
              }
              if (dirty) {
                tip("请先保存修改。");
                return;
              }
              ask(
                "为" + d.name + "开启回复？",
                info.demo
                  ? "仅演示开启状态，不连接真实服务。"
                  : (d.state === "revoked" ? "本人此前要求停止。请先取得新的同意。" : "") +
                      "确认是本人扫码，且同意通过所选服务处理新消息" +
                      (d.remember ? "并在本机保留最近上下文" : "") +
                      "。调用可能产生费用。",
                "确认开启",
                () => run("start"),
              );
            },
            "fa-primary",
          );
          ctl.disabled = !d.ready;
        }
        const msg = info.demo
          ? "仅演示，不接收真实消息"
          : !d.ready
            ? "请先补全 API 和模型"
            : d.enabled
              ? "只回复此人的新消息"
              : d.bound
                ? "已绑定，等待开启"
                : "本人扫码后再开启";
        const counts = (data) =>
          [
            data.calls + " 次调用",
            data.tokens.toLocaleString() + " tokens",
            data.accepted + " 条接口受理",
          ].join("　·　");
        const stats = $("small", "fa-usage", counts(d));
        const delivery = group(
          "fa-live",
          group("fa-line", icon("qr"), desc(d.bound ? "专属微信已绑定" : "专属微信", msg), ctl),
          stats,
        );
        if (d.unknown)
          delivery.append($("small", "fa-alert", d.unknown + " 条发送结果待确认，不自动补发。"));
        const feeShortcut = moneyLink(d);
        content.append(delivery, group("fa-rows fa-cost-route", feeShortcut));
        if (d.enabled && !info.demo) {
          let warned = false;
          const refresh = async () => {
            try {
              if (!alive(n) || locked || dialog || document.hidden) return;
              const state = await call("list");
              if (!alive(n) || locked || dialog) return;
              const current = state.people.find((entry) => entry.id === d.id);
              if (!current || current.revision !== d.revision) {
                if (dirty) {
                  if (warned) return;
                  warned = true;
                  tip("这份资料有更新。请先保留手头的修改，再从家人列表重新打开。", true);
                  return;
                }
                if (!current) return home();
                const latest = await call("get", { id: d.id });
                if (alive(n) && !dirty && !dialog && !locked) edit(latest);
                return;
              }
              stats.textContent = counts(current);
              if (current.budget) {
                const row = feeShortcut.querySelector("small");
                row.textContent = budgetText(current.budget);
                row.classList.toggle("fa-notice-text", !!current.budget.alert);
              }
              if (current.state !== d.state) {
                top.querySelector(".fa-state")?.replaceWith(status(current));
                d.state = current.state;
              }
            } catch (error) {
              if (alive(n)) fail(error);
            } finally {
              if (alive(n)) timer = setTimeout(refresh, 6500);
            }
          };
          timer = setTimeout(refresh, 6500);
        }
      }
      content.append(
        section("连接与模型", service),
        section("个人记忆", mem),
        section("支持的消息", options),
      );
      if (d) {
        const controls = group("fa-controls");
        const confirmDelete = (title, msg, btn, op) => () => {
          if (dirty) {
            tip("请先保存或放弃修改。");
            return;
          }
          ask(title, msg, btn, () => run(op), true);
        };
        const empty = button(
          "清空记忆",
          confirmDelete(
            "清空" + d.name + "的记忆？",
            "同时清除本机最近上下文，并暂停这位家人。",
            "确认清空",
            "clear",
          ),
          "fa-link",
        );
        controls.append(empty);
        if (d.bound) {
          const unpair = button(
            "解除绑定",
            confirmDelete(
              "解除" + d.name + "的微信绑定？",
              "仅清掉本机授权和上下文，长期记忆保留。微信端如需撤销授权，请在微信中操作。",
              "解除绑定",
              "unbind",
            ),
            "fa-link",
          );
          unpair.disabled = d.enabled;
          controls.append(unpair);
        }
        const del = button(
          "删除家人",
          confirmDelete(
            "删除" + d.name + "的档案？",
            "删除本机保存的绑定、密钥、记忆和用量记录，无法撤销。其他家人的设置不变。",
            "删除档案",
            "delete",
          ),
          "fa-link fa-red",
        );
        del.disabled = d.enabled;
        controls.append(del);
        content.append(controls);
        if (d.enabled)
          content.append($("small", "fa-help", "解除绑定或删除档案前，请先暂停这位家人。"));
      }
      content.addEventListener("input", () => changed(true));
      content.addEventListener("change", () => changed(true));
      main.append(content, actions);
      if (!d) name.focus({ preventScroll: true });
    }
    return {
      open() {
        visible = true;
        return home();
      },
      leave() {
        visible = false;
        task++;
        clear();
        info = null;
      },
      mayLeave,
      dirty: () => dirty,
      busy: () => locked,
    };
  };
})();
