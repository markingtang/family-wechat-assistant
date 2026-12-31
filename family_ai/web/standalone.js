"use strict";
(() => {
  const auth = location.hash.slice(1);
  history.replaceState(null, "", "/");
  const root = document.getElementById("family");
  if (!auth) {
    root.textContent =
      "请点击任务栏右下角的助手图标，或再次双击启动文件，重新打开管理页。命令行模式可在启动窗口按回车。";
    return;
  }
  async function request(payload) {
    const response = await fetch("/manage", {
      method: "POST",
      cache: "no-store",
      credentials: "omit",
      redirect: "error",
      headers: { "Content-Type": "application/json", "X-Family-Session": auth },
      body: JSON.stringify(payload),
    });
    if (!response.ok) throw Error("本机连接已关闭，请从托盘或启动窗口重新打开。");
    return response.json();
  }
  const panel = window.FamilyPanel(root, request);
  panel.open();
  window.addEventListener("pagehide", panel.leave);
  window.addEventListener("beforeunload", (event) => {
    if (panel.dirty()) {
      event.preventDefault();
      event.returnValue = "";
    }
  });
})();
