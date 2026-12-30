"use strict";
(() => {
  if (!document.querySelector("[data-live-panel]")) return;
  let busy = false;
  const label = document.querySelector("[data-live-status]");
  async function refresh() {
    if (busy || document.hidden || document.querySelector("[data-live-panel] details[open]")) return;
    if (document.activeElement && document.activeElement.closest("[data-live-panel]")) return;
    busy = true;
    try {
      const res = await fetch(location.pathname + "?view=operation", { credentials: "same-origin", cache: "no-store", redirect: "error" });
      if (!res.ok) throw new Error("indisponível");
      const next = new DOMParser().parseFromString(await res.text(), "text/html");
      const panels = [...document.querySelectorAll("[data-live-panel]")];
      if (!panels.every(panel => next.querySelector('[data-live-panel="' + panel.dataset.livePanel + '"]'))) throw new Error("sessão");
      for (const panel of panels) {
        if (panel.contains(document.activeElement) || panel.querySelector("details[open]")) continue;
        const replacement = next.querySelector('[data-live-panel="' + panel.dataset.livePanel + '"]');
        panel.replaceWith(document.importNode(replacement, true));
      }
      if (label) label.textContent = "Atualizado às " + new Date().toLocaleTimeString("pt-BR");
    } catch {
      if (label) label.textContent = "Atualização automática indisponível. Recarregue a página.";
    } finally { busy = false; }
  }
  window.setInterval(refresh, 8000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
})();
