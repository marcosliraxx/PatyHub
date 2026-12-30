"use strict";
(() => {
  const shell = document.querySelector(".neural-shell");
  if (!shell) return;
  const clock = shell.querySelector("[data-neural-clock]");
  if (clock) {
    try {
      const formatter = new Intl.DateTimeFormat("pt-BR", {timeZone:"America/Belem",hour:"2-digit",minute:"2-digit",hourCycle:"h23"});
      const render = () => { clock.textContent = formatter.format(new Date()); };
      render();
      window.setInterval(render, 1000);
    } catch {} // Server-rendered clock remains visible if Intl is unavailable.
  }
  const log = shell.querySelector(".neural-chat");
  if (log) log.scrollTop = log.scrollHeight;
  // The pilot button changes a real permitted form option, never launches a
  // computer on its own. The user must explicitly send their typed command.
  shell.addEventListener("click", event => {
    const control = event.target.closest?.("[data-remote-kind]");
    if (!control) return;
    const kind = shell.querySelector('#neural-kind');
    const objective = shell.querySelector('#neural-objective');
    if (!kind || !objective || ![...kind.options].some(option => option.value === control.dataset.remoteKind)) return;
    kind.value = control.dataset.remoteKind;
    kind.dispatchEvent(new window.Event("change",{bubbles:true}));
    objective.focus();
  });
  shell.addEventListener("keydown", event => {
    if (event.target?.id !== "neural-objective" || event.key !== "Enter" || event.shiftKey || event.ctrlKey || event.altKey || event.metaKey || event.isComposing) return;
    // Mobile software keyboards keep Enter for editing.
    if (!window.matchMedia?.("(pointer: fine)").matches) return;
    const form = event.target.form;
    const send = form?.querySelector('button[type="submit"]');
    if (!form || !send || send.disabled || !event.target.value.trim()) return;
    event.preventDefault();
    form.requestSubmit(send);
  });
  const drawer = shell.querySelector(".neural-drawer");
  if (drawer) {
    const close = drawer.querySelector("[data-drawer-close]");
    close?.focus({preventScroll:true});
    document.addEventListener("keydown", event => {
      if (event.key === "Escape" && close) {
        event.preventDefault();
        window.location.assign(close.href);
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = [...drawer.querySelectorAll('a[href],button:not([disabled]),input:not([disabled]):not([type="hidden"]),textarea:not([disabled]),select:not([disabled]),summary')]
        .filter(el => el.tabIndex >= 0 && el.getClientRects().length > 0);
      if (!focusable.length) { event.preventDefault(); drawer.focus(); return; }
      const first = focusable[0], last = focusable[focusable.length-1];
      if (event.shiftKey && (document.activeElement === first || !drawer.contains(document.activeElement))) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && (document.activeElement === last || !drawer.contains(document.activeElement))) { event.preventDefault(); first.focus(); }
    });
  }
})();
