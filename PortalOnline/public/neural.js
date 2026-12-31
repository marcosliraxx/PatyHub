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
  // Commands always go through the existing, CSRF-protected form for
  // the selected device. Choosing an activity never executes a command.
  function chooseKind(value,focus=true) {
    const kind=shell.querySelector("#neural-kind"), objective=shell.querySelector("#neural-objective");
    if(!kind||!objective||![...kind.options].some(o=>o.value===value))return false;
    kind.value=value;kind.dispatchEvent(new Event("change",{bubbles:true}));
    refreshControls();
    if(focus)objective.focus();
    return true;
  }
  function refreshControls(){
    const kind=shell.querySelector('[name="kind"]')?.value;
    const composer=shell.querySelector("#neural-objective");
    if(composer)composer.placeholder=kind==="computer"?"O que quer que eu faça?":kind==="mission"?"Descreva a tarefa":"Fale comigo";
    for(const el of shell.querySelectorAll("[data-remote-kind]")){
      const active=el.dataset.remoteKind===kind;
      el.classList.toggle("active",active);el.setAttribute("aria-pressed",String(active));
    }
  }
  const sidebarToggle=shell.querySelector("[data-sidebar-toggle]"), mobile=window.matchMedia("(max-width:820px)");
  const sidebarKey="patyhub-sidebar-collapsed";
  let desktopCollapsed=false;
  try{desktopCollapsed=localStorage.getItem(sidebarKey)==="1"}catch{}
  function sidebarState(){
    const open=mobile.matches?shell.classList.contains("sidebar-visible"):!desktopCollapsed;
    shell.classList.toggle("sidebar-collapsed",!mobile.matches&&desktopCollapsed);
    if(sidebarToggle){sidebarToggle.setAttribute("aria-expanded",String(open));sidebarToggle.setAttribute("aria-label",open?"Recolher navegação":"Expandir navegação");sidebarToggle.title=open?"Recolher navegação":"Expandir navegação"}
  }
  sidebarState();mobile.addEventListener?.("change",()=>{shell.classList.remove("sidebar-visible");sidebarState()});
  shell.addEventListener("click",event=>{
    const control=event.target.closest?.("[data-remote-kind]");
    if(control&&!control.disabled){
      const kind=shell.querySelector("#neural-kind"),fallback=control.dataset.defaultKind;
      const next=control.hasAttribute("data-toggle-pilot")&&kind?.value===control.dataset.remoteKind?fallback:control.dataset.remoteKind;
      chooseKind(next);
    }
    const toggle=event.target.closest?.("[data-sidebar-toggle]");
    if(toggle){if(mobile.matches)shell.classList.toggle("sidebar-visible");else{desktopCollapsed=!desktopCollapsed;try{localStorage.setItem(sidebarKey,desktopCollapsed?"1":"0")}catch{}}sidebarState()}
    const menu=event.target.closest?.(".neural-picker,.neural-profile,.neural-settings-menu");
    for(const d of shell.querySelectorAll(".neural-picker[open],.neural-profile[open],.neural-settings-menu[open]"))if(menu!==d&&!d.contains(event.target))d.open=false;
  });
  document.addEventListener("keydown",event=>{
    if(event.key==="Escape"){
      for(const d of shell.querySelectorAll(".neural-picker[open],.neural-profile[open],.neural-settings-menu[open]")){d.open=false;d.querySelector("summary")?.focus()}
      if(mobile.matches){shell.classList.remove("sidebar-visible");sidebarState()}
    }
  });
  shell.addEventListener("keydown", event => {
    if(event.target?.id!=="neural-objective"||event.key!=="Enter"||event.shiftKey||event.ctrlKey||event.altKey||event.metaKey||event.isComposing)return;
    const form=event.target.form,send=form?.querySelector('button[type="submit"]');
    if(!form||!send||send.disabled||!event.target.value.trim())return;
    event.preventDefault();form.requestSubmit(send);
  });

  // The browser mic captures HERE only, never the remote Windows microphone.
  // Only a visible, explicit activation starts speech recognition; the browser
  // may ask its own microphone permission or use an online transcription
  // service. Dictation becomes editable text; no hidden recording or sending.
  const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;
  const dialog=shell.querySelector("#portal-feature-dialog");
  const voicePanel=dialog?.querySelector("[data-feature-voice]");
  const talk=dialog?.querySelector("[data-feature-speak]");
  const voices=dialog?.querySelector("[data-feature-voice-select]");
  const start=dialog?.querySelector("[data-feature-start]");
  const voiceStatus=shell.querySelector("[data-voice-status]");
  const synth=window.speechSynthesis;
  let recognition=null,recognitionInput=null,speechVoice=null,readAloud=false,seen=new Set(),toastTimer=0,submittingChat=false;
  const voiceKey="patyhub-browser-voice-once";
  function notice(message){if(!voiceStatus)return;voiceStatus.hidden=!message;voiceStatus.textContent=message;clearTimeout(toastTimer);if(message)toastTimer=setTimeout(()=>{voiceStatus.hidden=true},6000)}
  function voiceButtons(active){
    for(const b of shell.querySelectorAll("[data-portal-voice]")){
      b.setAttribute("aria-pressed",String(active));b.classList.toggle("active",active);
      b.title=active?"Parar microfone":"Ditar pelo microfone";b.setAttribute("aria-label",b.title);
    }
  }
  function stopRecognition(){const old=recognition;recognition=null;recognitionInput=null;if(old)try{old.abort()}catch{};voiceButtons(false)}
  function stopSpeech(){readAloud=false;if(talk)talk.checked=false;try{synth?.cancel()}catch{}}
  function fillVoices(){
    if(!voices)return;
    const old=voices.value,list=(synth?.getVoices?.()||[]).filter(v=>v.localService&&/^pt(?:-|_)/i.test(v.lang));
    voices.replaceChildren(...list.map(v=>{const o=new Option(v.name+" · "+v.lang,v.voiceURI);return o}));
    if(!list.length){voices.append(new Option("Nenhuma voz portuguesa local disponível",""));voices.disabled=true;if(talk){talk.checked=false;talk.disabled=true}}
    else{voices.disabled=false;if(talk)talk.disabled=false;if(list.some(v=>v.voiceURI===old))voices.value=old}
  }
  synth?.addEventListener?.("voiceschanged",fillVoices);
  function currentMessages(){return [...shell.querySelectorAll('[data-chat-role="assistant"][data-chat-message]')]}
  function speakLatest(onlyNew=true){
    const messages=currentMessages();
    if(!readAloud||document.hidden||!speechVoice)return;
    const fresh=messages.filter(n=>!seen.has(n.dataset.chatMessage));
    messages.forEach(n=>seen.add(n.dataset.chatMessage));
    const latest=(onlyNew?fresh:messages).at(-1);
    const value=latest?.querySelector(".neural-chat-result")?.textContent?.trim();
    if(!value)return;
    try{const utterance=new SpeechSynthesisUtterance(value);utterance.voice=speechVoice;utterance.lang=speechVoice.lang;utterance.onstart=()=>notice("Paty está falando no navegador.");utterance.onerror=()=>notice("O navegador não conseguiu reproduzir a resposta.");synth.cancel();synth.speak(utterance)}catch{notice("Voz do navegador indisponível.")}
  }
  function presentFeature(kind){
    if(!dialog)return;
    const title=dialog.querySelector("#portal-feature-title"),description=dialog.querySelector("[data-feature-description]"),status=dialog.querySelector("[data-feature-status]");
    title.textContent=kind==="vision"?"Visão":"Voz";
    voicePanel.hidden=kind!=="voice";status.textContent="";
    if(kind==="vision"){
      description.textContent="A visão usa janelas ou telas escolhidas e autorizadas diretamente na Central. O portal ainda não recebe imagem da tela do computador. Nenhuma captura foi iniciada.";
    }else{
      description.textContent="O microfone é o deste aparelho. O navegador pode usar um serviço de reconhecimento de fala. A transcrição entra na mensagem para você revisar e enviar; nenhuma gravação é enviada à Central.";
      fillVoices();start.disabled=!Speech;if(!Speech)status.textContent="Este navegador não oferece ditado de voz. Use o microfone local da Central ou outro navegador compatível.";
    }
    if(!dialog.open)dialog.showModal();
  }
  function beginDictation(){
    const input=shell.querySelector("#neural-objective");
    if(!Speech||!input||shell.querySelector(".neural-composer [data-portal-voice]")?.disabled||input.form?.querySelector('button[type="submit"]')?.disabled||!chooseKind("chat",false))return;
    stopRecognition();
    if(talk?.checked&&synth&&voices?.value){
      speechVoice=synth.getVoices().find(v=>v.localService&&v.voiceURI===voices.value)||null;
      readAloud=!!speechVoice;seen=new Set(currentMessages().map(n=>n.dataset.chatMessage));

    }else stopSpeech();
    dialog?.close();
    const r=new Speech();recognition=r;recognitionInput=input;r.lang="pt-BR";r.continuous=false;r.interimResults=true;
    let base=input.value,typing=false;
    const onTyping=()=>{if(!typing&&recognition===r)base=input.value};
    input.addEventListener("input",onTyping);
    r.onstart=()=>{voiceButtons(true);notice("Ouvindo neste aparelho…")};
    r.onresult=e=>{
      if(recognition!==r||!recognitionInput?.isConnected)return;
      const transcript=Array.from(e.results).map(x=>x[0]?.transcript||"").join(" ");
      const separator=base&&!/\s$/.test(base)?" ":"";
      typing=true;input.value=(base+separator+transcript).slice(0,input.maxLength>0?input.maxLength:24000);
      input.dispatchEvent(new Event("input",{bubbles:true}));typing=false;
    };
    r.onerror=e=>notice(e.error==="not-allowed"?"Acesso ao microfone negado.":"Não foi possível reconhecer a fala.");
    r.onend=()=>{input.removeEventListener("input",onTyping);if(recognition===r){recognition=null;recognitionInput=null;voiceButtons(false);input.focus();notice("Ditado encerrado. Revise a mensagem antes de enviar.")}};
    try{r.start()}catch{stopRecognition();notice("Microfone indisponível.")}
  }
  shell.addEventListener("click",event=>{
    const voice=event.target.closest?.("[data-portal-voice]");
    if(voice&&!voice.disabled){if(recognition){stopRecognition();notice("Microfone desligado.")}else presentFeature("voice")}
    if(event.target.closest?.("[data-portal-vision]"))presentFeature("vision");
    if(event.target.closest?.("[data-feature-close]"))dialog?.close();
    if(event.target.closest?.("[data-feature-start]"))beginDictation();
    if(event.target.closest?.("[data-feature-listen]")){
      if(!synth||!voices?.value){notice("Nenhuma voz local disponível neste navegador.");return;}
      speechVoice=synth.getVoices().find(v=>v.localService&&v.voiceURI===voices.value)||null;
      readAloud=!!speechVoice;dialog?.close();speakLatest(false);
      if(!talk?.checked)readAloud=false;
    }
  });
  shell.addEventListener("submit",event=>{
    stopRecognition();
    // Preserve consent for the next response only across the form's ordinary
    // navigation. No microphone starts automatically on the next page.
    const form=event.target;
    if(!readAloud||form?.querySelector('[name="action"]')?.value!=="device_submit"||form.querySelector('[name="kind"]')?.value!=="chat")return;
    try{
      const current=shell.querySelector('[data-live-panel="history"]')?.dataset.activeChat||"";
      const request=form.querySelector('[name="request_id"]')?.value||"";
      sessionStorage.setItem(voiceKey,JSON.stringify({device:shell.dataset.activeDevice,chat:current,request,voice:speechVoice?.voiceURI,seen:[...seen],expires:Date.now()+120000}));
      submittingChat=true;
    }catch{}
  });
  function restoreVoiceConsent(){
    try{
      const raw=sessionStorage.getItem(voiceKey);if(!raw)return;
      const record=JSON.parse(raw),url=new URL(location.href);
      const active=shell.querySelector('[data-live-panel="history"]')?.dataset.activeChat||"";
      if(record.device!==shell.dataset.activeDevice||record.expires<Date.now()||(!record.chat&&url.searchParams.get("request")!==record.request)||(record.chat&&active!==record.chat)){sessionStorage.removeItem(voiceKey);return;}
      const selected=synth?.getVoices?.().find(v=>v.localService&&v.voiceURI===record.voice);
      if(!selected)return;
      sessionStorage.removeItem(voiceKey);speechVoice=selected;seen=new Set(Array.isArray(record.seen)?record.seen:[]);readAloud=true;speakLatest(true);
    }catch{}
  }
  restoreVoiceConsent();
  synth?.addEventListener?.("voiceschanged",restoreVoiceConsent);

  document.addEventListener("visibilitychange",()=>{if(document.hidden){stopRecognition();stopSpeech()}});
  window.addEventListener("pagehide",()=>{stopRecognition();stopSpeech();if(!submittingChat)try{sessionStorage.removeItem(voiceKey)}catch{}});
  document.addEventListener("portal:live-updated",()=>{
    refreshControls();if(recognition&&(!recognitionInput?.isConnected||shell.querySelector(".neural-composer [data-portal-voice]")?.disabled))stopRecognition();
    if(readAloud)speakLatest(true);
  });
  refreshControls();
})();

for(const notice of document.querySelectorAll('.neural-alert')){notice.querySelector('[data-notice-dismiss]')?.addEventListener('click',()=>notice.remove());if(notice.matches('[data-notice-auto]'))setTimeout(()=>notice.remove(),6500);}
