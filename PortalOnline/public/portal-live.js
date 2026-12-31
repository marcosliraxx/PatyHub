"use strict";
(() => {
  const shell = document.querySelector(".client-shell");
  // The settings script itself polls metadata and revocation. Fetching the
  // full settings page periodically would transfer the private instructions
  // repeatedly and could overwrite an unsaved draft.
  if (!shell || shell.dataset.liveSettings==="1" || !document.querySelector("[data-live-panel]")) return;
  let busy = false, stale = false, lastRefresh = 0;
  const label = document.querySelector("[data-live-status]");
  // Keep text and mode choices while polling. A refreshed permission state can
  // disable the send button without erasing the user's unfinished objective.
  function markDraft(event) {
    const composer = event.target.closest?.('[data-live-panel="composer"]');
    if (composer) composer.dataset.dirty = "1";
  }
  document.addEventListener("input", markDraft);
  document.addEventListener("change", markDraft);
  function setStatus(message) { if (label) label.textContent = message; }
  function disableSend() {
    for (const control of document.querySelectorAll('[data-live-panel="composer"] button[type="submit"]')) control.disabled = true;
  }
  function lockComposer(message) { stale = true; disableSend(); setStatus(message); }
  function replacePanel(panel, replacement) {
    if (!panel || !replacement || panel.outerHTML === replacement.outerHTML) return;
    if(panel.dataset.livePanel==="presence"){
      const a=panel.querySelector(".neural-orb"),b=replacement.querySelector(".neural-orb");
      if(a&&b&&a.dataset.patyLook===b.dataset.patyLook){a.dataset.state=b.dataset.state;a.dataset.patyTheme=b.dataset.patyTheme;const state=panel.querySelector('[role=status]'),nextState=replacement.querySelector('[role=status]');if(state&&nextState)state.textContent=nextState.textContent;return;}
    }
    const timeline = panel.dataset.livePanel === "history";
    const scroll = timeline ? panel.scrollTop : 0;
    const nearEnd = timeline && panel.scrollHeight - panel.clientHeight - scroll < 48;
    const node = document.importNode(replacement, true);
    const opened = timeline ? new Set([...panel.querySelectorAll("[data-job] .task-receipt-details[open]")].map(d=>d.closest("[data-job]").dataset.job)) : new Set();
    const active = timeline && panel.contains(document.activeElement)?document.activeElement:null;
    const activeId=active?.closest("[data-job]")?.dataset.job;
    const focusSelector=active?.matches(".task-action-icon")?(active.matches("summary")?"summary.task-action-icon":"button.task-action-icon"):null;
    for(const d of node.querySelectorAll("[data-job] .task-receipt-details"))if(opened.has(d.closest("[data-job]").dataset.job))d.open=true;
    if(panel.outerHTML===node.outerHTML)return;
    panel.replaceWith(node);
    if (timeline) node.scrollTop = nearEnd ? node.scrollHeight : scroll;
    if(activeId&&focusSelector){const row=[...node.querySelectorAll("[data-job]")].find(el=>el.dataset.job===activeId);row?.querySelector(focusSelector)?.focus({preventScroll:true});}
  }
  function nextPanel(next, name) { return next.querySelector('[data-live-panel="' + name + '"]'); }
  function currentPanel(name) { return document.querySelector('[data-live-panel="' + name + '"]'); }
  function updatePanel(next, name) { replacePanel(currentPanel(name), nextPanel(next,name)); }
  // Without ?chat= the server opens the most recently updated conversation, so
  // a message written on the computer would switch the chat under the reader.
  function pinConversation() {
    const timeline = currentPanel("history");
    if (timeline?.dataset.historyEnabled !== "1") return;
    const url = new URL(location.href);
    if (url.searchParams.has("chat") || url.searchParams.has("request")) return;
    const id = timeline.dataset.activeChat || (currentPanel("composer")?.dataset.dirty === "1" ? "new" : "");
    if (!id) return;
    url.searchParams.set("chat", id);
    window.history.replaceState(window.history.state, "", url.pathname + url.search + url.hash);
  }
  pinConversation();
  async function refresh() {
    if (busy || stale || document.hidden) return;
    busy = true;lastRefresh=Date.now();
    try {
      // Exact current URL preserves device, mission filter and drawer. Never
      // let a periodic fetch substitute a different remote target or session.
      const res = await fetch(location.pathname + location.search, { credentials:"same-origin",cache:"no-store",redirect:"error" });
      if (!res.ok) throw new Error("indisponível");
      const next = new DOMParser().parseFromString(await res.text(),"text/html");
      const nextShell = next.querySelector(".client-shell");
      if (!nextShell) throw new Error("sessão");
      if (nextShell.dataset.activeDevice !== shell.dataset.activeDevice) {
        updatePanel(next,"connection"); updatePanel(next,"device-selector"); updatePanel(next,"device-version");updatePanel(next,"remote-grant");updatePanel(next,"update");
        if (nextShell.dataset.activeDevice === "0") {
          updatePanel(next,"presence"); updatePanel(next,"connections"); updatePanel(next,"history");updatePanel(next,"chat-index");updatePanel(next,"workbench");
        }
        // Management may continue without a selected PC after another tab
        // revokes it. No automatic selection of a different computer.
        const management = currentPanel("device-cards");
        const nextManagement = nextPanel(next,"device-cards");
        if (management && nextManagement && nextShell.dataset.activeDevice === "0") {
          shell.dataset.activeDevice = "0";
          if (!management.contains(document.activeElement) && !management.querySelector("details[open]")) replacePanel(management,nextManagement);
          updatePanel(next,"composer");
          document.dispatchEvent(new window.Event("portal:live-updated"));
          return;
        }
        lockComposer("O computador não está mais disponível. Selecione novamente no topo.");
        return;
      }
      const panels = [...document.querySelectorAll("[data-live-panel]")];
      if (!panels.every(panel => nextPanel(next,panel.dataset.livePanel))) throw new Error("sessão");
      let unavailableDraft = false;
      for (const panel of panels) {
        const replacement = nextPanel(next,panel.dataset.livePanel);
        if(panel.dataset.livePanel==="workbench")continue; // Shared workbench owns its refresh/draft handling.
        // Permission revocation and deleted chats must erase rendered history,
        // even when a user is scrolling or using the chat selector.
        if(["history","chat-index"].includes(panel.dataset.livePanel) && panel.dataset.historyEnabled === "1" && (replacement.dataset.historyEnabled !== "1" || (panel.dataset.activeChat && panel.dataset.activeChat !== replacement.dataset.activeChat))) { replacePanel(panel,replacement); continue; }
        if(["connections","update"].includes(panel.dataset.livePanel)){
          const oldUpdate=panel.matches('.device-update')?panel:panel.querySelector('.device-update');
          const newUpdate=replacement.matches('.device-update')?replacement:replacement.querySelector('.device-update');
          if(oldUpdate?.dataset.updateRevision!==newUpdate?.dataset.updateRevision){
            const wasBusy=oldUpdate?.dataset.updateBusy==="1",wasOpen=!!oldUpdate?.querySelector("details[open]");
            // Keep the header result visible after a long install, even
            // when its initial request was made more than two minutes ago.
            if((wasBusy||wasOpen)&&newUpdate?.classList.contains("device-update-compact"))newUpdate.querySelector("details")?.setAttribute("open","");
            replacePanel(panel,replacement);continue;
          }
          // Header request IDs are freshly generated but the authorized
          // target and receipt have not changed. Preserve focus/open menu.
          if(panel.dataset.livePanel==="update"&&oldUpdate&&newUpdate)continue;
        }
        // Keep task receipt disclosure and focus, but never freeze its actual
        // delivery status simply because the result is expanded.
        if(panel.dataset.livePanel==="history"&&panel.querySelector(".task-receipt-actions")&&(!panel.contains(document.activeElement)||document.activeElement.matches(".task-action-icon"))){replacePanel(panel,replacement);continue;}
        if (panel.contains(document.activeElement) || panel.querySelector("details[open]") || panel.dataset.dirty === "1") {
          if (panel.dataset.livePanel === "composer") {
            const button = panel.querySelector('button[type="submit"]');
            const mode = panel.querySelector('[name="kind"]')?.value;
            const nextKind = replacement.querySelector('[name="kind"]');
            const chatField=panel.querySelector('[name="chat_id"]');
            const nextChat=replacement.querySelector('[name="chat_id"]');
            const chatSame = mode !== 'chat' || ((!chatField&&!nextChat)||(chatField&&nextChat&&chatField.value===nextChat.value));
            const stillAllowed = chatSame && !!replacement.querySelector('button[type="submit"]') &&
              !!nextKind && (nextKind.tagName === "SELECT" ?
                [...nextKind.options].some(option => option.value === mode) : nextKind.value === mode);
            if (button) { button.disabled = !stillAllowed; unavailableDraft = !stillAllowed; }
            // Controls are authorization-sensitive even while typing. Never
            // leave a pilot or mic active after a fresh permission revocation.
            for(const control of panel.querySelectorAll('[data-remote-kind],[data-portal-voice]')){
              const selector=control.matches('[data-portal-voice]')?'[data-portal-voice]':'[data-remote-kind="'+control.dataset.remoteKind+'"]';
              const nextControl=replacement.querySelector(selector);
              control.disabled=!nextControl||nextControl.disabled;
            }
          }
          continue;
        }
        replacePanel(panel,replacement);
      }
      pinConversation();
      document.dispatchEvent(new window.Event("portal:live-updated"));
      setStatus(unavailableDraft ? "Acesso indisponível ou modo não autorizado. Teu rascunho foi mantido." : "Atualizado às " + new Date().toLocaleTimeString("pt-BR",{timeZone:"America/Belem"}));
    } catch {
      disableSend();
      setStatus("Atualização automática indisponível. Teu rascunho foi mantido; aguarde ou recarregue.");
    } finally { busy = false; }
  }
  window.setInterval(()=>{const updating=!!document.querySelector('.device-update[data-update-busy="1"]');if(Date.now()-lastRefresh>=(updating?1800:8000))refresh();},1800);
  document.addEventListener("visibilitychange",() => { if (!document.hidden) refresh(); });
})();
