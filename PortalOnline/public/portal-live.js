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
        const selector = next.querySelector('[data-live-panel="device-selector"]');
        if (selector) document.querySelector('[data-live-panel="device-selector"]')?.replaceWith(document.importNode(selector, true));
        // On the management page an invalid previous selection becomes
        // unselected, without stopping updates to the remaining owned cards.
        const management = document.querySelector('[data-live-panel="device-cards"]');
        const nextManagement = next.querySelector('[data-live-panel="device-cards"]');
        if (management && nextManagement && nextShell.dataset.activeDevice === "0") {
          shell.dataset.activeDevice = "0";
          if (!management.contains(document.activeElement) && !management.querySelector("details[open]"))
            management.replaceWith(document.importNode(nextManagement, true));
          document.dispatchEvent(new window.Event("portal:live-updated"));
          return;
        }
        lockComposer("O computador não está mais disponível. Selecione novamente no topo.");
        return;
      }
      const panels = [...document.querySelectorAll("[data-live-panel]")];
      if (!panels.every(panel => next.querySelector('[data-live-panel="' + panel.dataset.livePanel + '"]'))) throw new Error("sessão");
      let unavailableDraft = false;
      for (const panel of panels) {
        const replacement = next.querySelector('[data-live-panel="' + panel.dataset.livePanel + '"]');
        if (panel.contains(document.activeElement) || panel.querySelector("details[open]") || panel.dataset.dirty === "1") {
          // If a different session pauses access or withdraws a permission, the
          // current draft must survive but the submit button cannot stay enabled.
          if (panel.dataset.livePanel === "composer") {
            const button = panel.querySelector('button[type="submit"]');
            const mode = panel.querySelector('[name="kind"]')?.value;
            const nextKind = replacement.querySelector('[name="kind"]');
            const stillAllowed = !!replacement.querySelector('button[type="submit"]') &&
              !!nextKind && (nextKind.tagName === "SELECT" ?
                [...nextKind.options].some(option => option.value === mode) : nextKind.value === mode);
            if (button) {
              button.disabled = !stillAllowed;
              unavailableDraft = !stillAllowed;
            }
          }
          continue;
        }
        panel.replaceWith(document.importNode(replacement, true));
      }
      document.dispatchEvent(new window.Event("portal:live-updated"));
      if (label) label.textContent = unavailableDraft ? "Acesso indisponível ou modo não autorizado. Teu rascunho foi mantido." : "Atualizado às " + new Date().toLocaleTimeString("pt-BR");
    } catch {
      if (label) label.textContent = "Atualização automática indisponível. Recarregue a página.";
    } finally { busy = false; }
  }
  window.setInterval(refresh, 8000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
})();
