"use strict";
(() => {
  const shell = document.querySelector(".client-shell");
  if (!shell || !document.querySelector("[data-live-panel]")) return;
  let busy = false, stale = false;
  const label = document.querySelector("[data-live-status]");
  // A periodic status update must never erase an objective being edited.
  document.addEventListener("input", event => {
    const composer = event.target.closest?.('[data-live-panel="composer"]');
    if (composer) composer.dataset.dirty = "1";
  });
  function lockComposer(message) {
    stale = true;
    for (const control of document.querySelectorAll('[data-live-panel="composer"] button[type="submit"]')) control.disabled = true;
    if (label) label.textContent = message;
  }
  async function refresh() {
    if (busy || stale || document.hidden) return;
    busy = true;
    try {
      // Preserve the explicit destination and the mission filter. A refresh
      // cannot silently switch to another device, even on another tab.
      const res = await fetch(location.pathname + location.search, { credentials: "same-origin", cache: "no-store", redirect: "error" });
      if (!res.ok) throw new Error("indisponível");
      const next = new DOMParser().parseFromString(await res.text(), "text/html");
      const nextShell = next.querySelector(".client-shell");
      if (!nextShell) throw new Error("sessão");
      if (nextShell.dataset.activeDevice !== shell.dataset.activeDevice) {
        const dot = next.querySelector('[data-live-panel="connection"]');
        if (dot) document.querySelector('[data-live-panel="connection"]')?.replaceWith(document.importNode(dot, true));
        lockComposer("O computador não está mais disponível. Selecione novamente no topo.");
        return;
      }
      const panels = [...document.querySelectorAll("[data-live-panel]")];
      if (!panels.every(panel => next.querySelector('[data-live-panel="' + panel.dataset.livePanel + '"]'))) throw new Error("sessão");
      for (const panel of panels) {
        if (panel.contains(document.activeElement) || panel.querySelector("details[open]") || panel.dataset.dirty === "1") continue;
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
