"use strict";
(() => {
  const icons = {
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
        item = d || { name: "", model: "", effort: "auto", id: "", revision: 0, provider: "openai" };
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
            p === item.provider ? item.base || "" : p === "local" ? "http://127.0.0.1:11434/v1" : "";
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
      images.disabled = !info.images;
      mem.append(context);
      const [clearRecent, forgetTurns] = toggle(
        "清掉已有上下文",
        "保存后生效，不会删除长期记忆。",
        false,
      );
      clearRecent.hidden = !d?.recent;
      mem.append(clearRecent);
      const options = group("fa-form", image, audio);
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
        content.append(delivery);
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
