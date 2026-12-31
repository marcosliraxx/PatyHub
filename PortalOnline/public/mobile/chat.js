(()=>{'use strict';
const app=document.getElementById('mobile-chat');if(!app)return;
const form=document.getElementById('chat-form'),text=document.getElementById('message'),send=form.querySelector('.send'),dialog=document.getElementById('conversation-drawer'),picker=document.getElementById('emoji-picker'),toggle=form.querySelector('[data-action="emoji"]');
let busy=false,polling=false,blocked=false,networkRetry=false,epoch=0,timer=0;const anchor=()=>document.getElementById('chat-scroll');
const scrollEnd=()=>{const node=anchor();node.scrollTop=node.scrollHeight;};
const autoSize=()=>{text.style.height='0px';text.style.height=Math.min(110,Math.max(36,text.scrollHeight))+'px';};
// iOS Safari/Chrome pan the *visual* viewport to the focused textarea. Its
// top may be far below the layout viewport even when page scrolling is locked.
// Keep the entire flex shell on the visible viewport, not just its height.
const vv=window.visualViewport;
let initialHeight=vv?.height||window.innerHeight,initialWidth=vv?.width||window.innerWidth,layoutFrame=0;
function placeChat(){
 layoutFrame=0;
 const h=Math.max(1,Math.round(vv?.height||window.innerHeight)),w=vv?.width||window.innerWidth;
 if(Math.abs(w-initialWidth)>80){initialWidth=w;initialHeight=h;}
 if(document.activeElement!==text)initialHeight=Math.max(initialHeight,h);
 const top=Math.max(0,Math.round(vv?.offsetTop||0));
 const pane=anchor(),near=pane.scrollHeight-pane.scrollTop-pane.clientHeight<64;
 app.style.setProperty('--chat-height',h+'px');
 app.style.setProperty('--chat-top',top+'px');
 app.classList.toggle('keyboard-open',initialHeight-h>80&&document.activeElement===text);
 if(near)scrollEnd();
}
function queuePlace(){if(!layoutFrame)layoutFrame=requestAnimationFrame(placeChat);}
function settleChat(){queuePlace();for(const t of [80,200,400,700])setTimeout(queuePlace,t);}
text.addEventListener('focus',settleChat);text.addEventListener('blur',settleChat);
vv?.addEventListener('resize',queuePlace);vv?.addEventListener('scroll',queuePlace);
window.addEventListener('resize',queuePlace);window.addEventListener('scroll',queuePlace,{passive:true});
window.addEventListener('orientationchange',()=>{initialHeight=vv?.height||window.innerHeight;initialWidth=vv?.width||window.innerWidth;settleChat();});
placeChat();autoSize();scrollEnd();
const url=()=>new URL(app.dataset.canonical,location.origin);const notice=s=>{const n=app.querySelector('[data-part="notice"]');if(n)n.textContent=s;};
function canonicalize(){const u=url();if(u.origin===location.origin&&u.pathname==='/mobile/chat.php'&&u.href!==location.href)history.replaceState(null,'',u.pathname+u.search);}
if((app.dataset.openUpdates==='1'||app.dataset.openSearch==='1')&&dialog.showModal)dialog.showModal();canonicalize();
const MobileRecognition=window.SpeechRecognition||window.webkitSpeechRecognition,mobileSynth=window.speechSynthesis,voiceDialog=document.getElementById("mobile-voice-dialog"),readAnswers=document.getElementById("mobile-read-answers"),voiceChoice=document.getElementById("mobile-voice-choice"),voiceHint=document.getElementById("mobile-voice-hint");
let mobileRecognition=null,mobileVoice=null,readEnabled=false,spokenIds=new Set(),voiceChat=app.dataset.chat;
function stopMobileSpeech(clear=false){const current=mobileRecognition;mobileRecognition=null;if(current)try{current.abort()}catch{};form.querySelector('[data-action="voice"]')?.setAttribute("aria-pressed","false");if(clear){readEnabled=false;if(readAnswers)readAnswers.checked=false;try{mobileSynth?.cancel()}catch{}}}
function fillMobileVoices(){if(!voiceChoice)return;const previous=voiceChoice.value,list=(mobileSynth?.getVoices?.()||[]).filter(v=>v.localService&&/^pt(?:-|_)/i.test(v.lang));voiceChoice.replaceChildren(...list.map(v=>new Option(v.name+" · "+v.lang,v.voiceURI)));if(!list.length){voiceChoice.append(new Option("Voz local indisponível",""));voiceChoice.disabled=true;if(readAnswers){readAnswers.disabled=true;readAnswers.checked=false}}else{voiceChoice.disabled=false;if(readAnswers)readAnswers.disabled=false;if(list.some(v=>v.voiceURI===previous))voiceChoice.value=previous}}
mobileSynth?.addEventListener?.("voiceschanged",fillMobileVoices);
function mobileMessages(){return [...app.querySelectorAll('.incoming[data-message-id]')]}
function speakMobile(onlyNew=true){const items=mobileMessages(),fresh=items.filter(el=>!spokenIds.has(el.dataset.messageId));items.forEach(el=>spokenIds.add(el.dataset.messageId));const last=(onlyNew?fresh:items).at(-1);const content=last?.querySelector(".bubble-text")?.textContent?.trim();if(!mobileVoice||!content||document.hidden)return;try{const utterance=new SpeechSynthesisUtterance(content);utterance.voice=mobileVoice;utterance.lang=mobileVoice.lang;mobileSynth.cancel();mobileSynth.speak(utterance)}catch{notice("Voz do navegador indisponível.")}}
function selectMobileVoice(){mobileVoice=(mobileSynth?.getVoices?.()||[]).find(v=>v.localService&&v.voiceURI===voiceChoice?.value)||null;readEnabled=!!(mobileVoice&&readAnswers?.checked);spokenIds=new Set(mobileMessages().map(el=>el.dataset.messageId));voiceChat=app.dataset.chat}
function openMobileVoice(){if(mobileRecognition){stopMobileSpeech();return;}if(send.disabled||!voiceDialog)return;fillMobileVoices();if(voiceHint)voiceHint.textContent=MobileRecognition?"":"Ditado não disponível neste navegador.";const start=voiceDialog.querySelector('[data-action="voice-start"]');if(start)start.disabled=!MobileRecognition;voiceDialog.showModal()}
function startMobileVoice(){if(!MobileRecognition||send.disabled)return;stopMobileSpeech();selectMobileVoice();voiceDialog?.close();const r=new MobileRecognition();mobileRecognition=r;r.lang="pt-BR";r.interimResults=true;r.continuous=false;const base=text.value,sep=base&&!/\s$/.test(base)?" ":"";r.onstart=()=>{form.querySelector('[data-action="voice"]')?.setAttribute("aria-pressed","true");notice("Ouvindo neste aparelho…")};r.onresult=e=>{if(mobileRecognition!==r||send.disabled)return;text.value=(base+sep+Array.from(e.results).map(x=>x[0]?.transcript||"").join(" ")).slice(0,text.maxLength);text.dispatchEvent(new Event("input",{bubbles:true}))};r.onerror=()=>notice("Não foi possível usar o microfone.");r.onend=()=>{if(mobileRecognition===r){mobileRecognition=null;form.querySelector('[data-action="voice"]')?.setAttribute("aria-pressed","false");text.focus();notice("Revise a mensagem antes de enviar.")}};try{r.start()}catch{stopMobileSpeech();notice("Microfone indisponível.")}}
function allowed(){send.disabled=busy||blocked||app.dataset.ready!=='1';const mic=form.querySelector('[data-action="voice"]');if(mic)mic.disabled=send.disabled;if(send.disabled)stopMobileSpeech();}
function lock(msg,clear=false){blocked=true;allowed();notice(msg);if(clear){anchor().replaceChildren();dialog.querySelector('.catalog').replaceChildren();dialog.querySelector('[data-part=update]')?.replaceChildren();if(dialog.open)dialog.close();}}
function changePart(next,name){const a=app.querySelector('[data-part="'+name+'"]'),b=next.querySelector('[data-part="'+name+'"]');if(a&&b&&a.innerHTML!==b.innerHTML)a.replaceWith(document.importNode(b,true));}
function apply(doc,{afterSend=false}={}){
 const next=doc.querySelector('#mobile-chat');if(!next||next.dataset.device!==app.dataset.device){lock('A sessão ou o computador não está mais disponível. Volta aos computadores.',true);return false;}
 const oldChat=app.dataset.chat,oldHistory=app.dataset.history,nextChat=next.dataset.chat,nextHistory=next.dataset.history;
 // A draft must never silently move to a different chat or downgrade to a
 // new unsynced conversation when permissions change. The transcript itself
 // is always refreshed so revocation removes sensitive messages promptly.
 const changed=oldChat!==nextChat||oldHistory!==nextHistory;
 const sameReceipt=oldHistory===nextHistory&&!oldChat&&!!nextChat&&url().searchParams.has('request');
 const preserve=!!text.value&&!afterSend&&changed&&!sameReceipt;
 const old=anchor(),near=old.scrollHeight-old.scrollTop-old.clientHeight<48,scroll=old.scrollTop;
 if(app.querySelector('.mobile-settings-menu[open]'))next.querySelector('.mobile-settings-menu')?.setAttribute('open','');changePart(next,'header');changePart(next,'messages');if(oldHistory!==nextHistory||!app.querySelector('[data-part=catalog]')?.contains(document.activeElement))changePart(next,'catalog');const updateOpen=app.querySelector('[data-part=update] details[open]'),oldUpdate=app.querySelector('[data-part=update] .device-update'),newUpdate=next.querySelector('[data-part=update] .device-update');if(!updateOpen||oldUpdate?.dataset.updateRevision!==newUpdate?.dataset.updateRevision){if(oldUpdate?.dataset.updateBusy==='1'&&newUpdate?.querySelector('[data-update-outcome]'))newUpdate.querySelector('.update-receipt-details')?.setAttribute('open','');changePart(next,'update');}
 const newScroll=anchor();newScroll.scrollTop=(near||afterSend||changed)?newScroll.scrollHeight:scroll;
 if(!preserve){app.dataset.chat=nextChat;app.dataset.history=nextHistory;app.dataset.canonical=next.dataset.canonical;form.setAttribute('action',url().href);canonicalize();for(const key of ['csrf','chat_id','sync_chat','request_id']){const v=next.querySelector('[name="'+key+'"]');if(v&&(!networkRetry||key!=='request_id'))form.elements[key].value=v.value;}}
 app.dataset.ready=next.dataset.ready;app.dataset.pending=next.dataset.pending;blocked=preserve;allowed();if(oldChat&&oldChat!==nextChat){stopMobileSpeech(true)}else if(readEnabled&&app.dataset.ready==='1'){voiceChat=nextChat;speakMobile(true)}
 const msg=next.querySelector('[data-part="notice"]')?.textContent?.trim()||'';notice(preserve?'A conversa ou a autorização mudou. Copia teu rascunho e escolhe novamente a conversa.':msg);
 return true;
}
async function poll(){if(busy||polling||document.hidden)return;polling=true;const started=epoch;try{const response=await fetch(url(),{credentials:'same-origin',cache:'no-store',redirect:'follow'});if(started!==epoch||busy)return;const html=await response.text();if(started!==epoch||busy)return;const doc=new DOMParser().parseFromString(html,'text/html');if(!response.ok&&!doc.querySelector('#mobile-chat')){lock('Conexão indisponível. Tenta novamente.',response.status===401||response.status===403||response.status===404);return;}apply(doc);}catch{if(started===epoch&&!busy)lock('Sem conexão com o portal. O rascunho foi mantido.');}finally{polling=false;schedule();}}
text.addEventListener('input',()=>{autoSize();if(networkRetry){networkRetry=false;notice('Mensagem alterada. Atualiza a página antes de reenviar se o envio anterior ficou sem confirmação.');blocked=true;allowed();}});
form.addEventListener('submit',async ev=>{if(!window.fetch)return;ev.preventDefault();if(busy||blocked||send.disabled||!text.value.trim())return;const limit=app.dataset.history==='1'?24000:12000;if(new TextEncoder().encode(text.value.trim()).length>limit){notice('Texto acima do limite deste modelo local. Teu rascunho foi mantido; divida a mensagem.');return;}busy=true;epoch++;allowed();const draft=text.value;const data=new URLSearchParams(new FormData(form));try{const response=await fetch(form.getAttribute('action'),{method:'POST',body:data,credentials:'same-origin',cache:'no-store',redirect:'follow'});const html=await response.text();const doc=new DOMParser().parseFromString(html,'text/html');if(response.ok&&doc.querySelector('#mobile-chat')){if(text.value===draft){text.value='';autoSize();}networkRetry=false;apply(doc,{afterSend:true});}else if(response.status===422&&doc.querySelector('#mobile-chat')){networkRetry=false;apply(doc);notice(doc.querySelector('[data-part="notice"]')?.textContent||'Não foi possível enviar.');}else{networkRetry=true;lock('Envio não confirmado. O mesmo pedido pode ser reenviado depois de verificar a conexão.',!doc.querySelector('#mobile-chat'));}}catch{networkRetry=true;lock('Envio não confirmado. O rascunho foi mantido.');}finally{busy=false;allowed();schedule();}});
// Event delegation survives fresh headers and conversation catalogs.
app.addEventListener('click',ev=>{const btn=ev.target.closest('[data-action],[data-emoji]');if(!btn)return;if(btn.dataset.action==='vision'){notice('Visão da tela requer seleção e autorização na Central Windows.')}else if(btn.dataset.action==='voice'){openMobileVoice()}else if(btn.dataset.action==='voice-close'){voiceDialog?.close()}else if(btn.dataset.action==='voice-start'){startMobileVoice()}else if(btn.dataset.action==='voice-listen'){selectMobileVoice();voiceDialog?.close();speakMobile(false)}else if(btn.dataset.action==='history'){app.dataset.openUpdates='0';if(dialog.showModal)dialog.showModal();else dialog.setAttribute('open','');}else if(btn.dataset.action==='history-close'){if(dialog.close)dialog.close();else dialog.removeAttribute('open');}else if(btn.dataset.action==='emoji'){picker.hidden=!picker.hidden;toggle.setAttribute('aria-expanded',String(!picker.hidden));}else if(btn.dataset.action==='emoji-close'){picker.hidden=true;toggle.setAttribute('aria-expanded','false');text.focus();}else if(btn.dataset.emoji){const start=text.selectionStart??text.value.length,end=text.selectionEnd??start;const emoji=btn.dataset.emoji;if(text.value.length-(end-start)+emoji.length<=text.maxLength){text.setRangeText(emoji,start,end,'end');text.dispatchEvent(new Event('input',{bubbles:true}));}picker.hidden=true;toggle.setAttribute('aria-expanded','false');text.focus();}});
function schedule(){clearTimeout(timer);if(!document.hidden)timer=setTimeout(()=>{if(busy||polling)schedule();else poll();},app.dataset.pending==='1'||app.querySelector('.device-update[data-update-busy="1"]')?1700:4500);}document.addEventListener('visibilitychange',()=>{clearTimeout(timer);if(!document.hidden)poll();else stopMobileSpeech(true);});window.addEventListener('pagehide',()=>stopMobileSpeech(true));schedule();allowed();
})();
