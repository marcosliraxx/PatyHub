"use strict";
(() => {
 const activeMission=new Set(["planejando","executando","sintetizando","aplicando","cancelando"]);
 const activeQueue=new Set(["dispatching","running","paused","cancelling"]);
 const terminal=new Set(["success","failed","cancelled","blocked","review","interrupted"]);
 const filters=["[data-wb-search]","[data-wb-filter]","[data-wb-kind]"];
 let retainedDraft=null;
 const field=(form,name)=>form?.querySelector('[name="'+name+'"]');
 function filter(page) {
  const q=(page.querySelector(filters[0])?.value||"").trim().toLocaleLowerCase("pt-BR");
  const f=page.querySelector(filters[1])?.value||"",k=page.querySelector(filters[2])?.value||"";
  const rows=[...page.querySelectorAll("[data-wb-row]")];
  let visible=0;
  for(const row of rows){
   const s=row.dataset.state;
   row.hidden=!((!q||(row.dataset.title||"").toLocaleLowerCase("pt-BR").includes(q))&&(!k||k===row.dataset.kind)&&
    (!f||(f==="active"?(page.dataset.workbench==="tasks"?activeMission:activeQueue).has(s):f==="terminal"?terminal.has(s):f==="review"?["review","failed","blocked","interrupted"].includes(s):f===s)));
   if(!row.hidden)visible++;
  }
  for(const empty of page.querySelectorAll("[data-wb-filter-empty]"))empty.hidden=rows.length===0||visible!==0;
  const count=page.querySelector("[data-wb-count]");if(count)count.textContent=String(visible);
  for(const clear of page.querySelectorAll("[data-wb-clear]"))clear.hidden=!(q||f||k);
 }
 document.addEventListener("input",e=>{const page=e.target.closest("[data-workbench]");if(page&&e.target.matches(filters.join(",")))filter(page);});
 document.addEventListener("change",e=>{const page=e.target.closest("[data-workbench]");if(page&&e.target.matches(filters.join(",")))filter(page);});
 document.addEventListener("click",e=>{
  const clear=e.target.closest("[data-wb-clear]");if(!clear)return;
  const page=clear.closest("[data-workbench]");if(!page)return;
  for(const selector of filters){const input=page.querySelector(selector);if(input)input.value="";}
  filter(page);page.querySelector(filters[0])?.focus({preventScroll:true});
 });
 document.addEventListener("click",e=>{const button=e.target.closest("[data-wb-new]");if(!button)return;const pane=button.closest("[data-workbench]")?.querySelector("[data-wb-new-pane]");if(!pane)return;pane.hidden=!pane.hidden;button.setAttribute("aria-expanded",String(!pane.hidden));if(!pane.hidden)pane.querySelector("input[name=title],textarea")?.focus();});
 async function requestQueuePause(page,form){
  if(page.dataset.queuePauseSending==="1"||page.dataset.submitting==="1")return;
  const button=form.querySelector("button[type=submit]");
  const response=form.closest(".wb-policy")?.querySelector(".wb-queue-pause-response");
  if(!button||button.disabled||!response)return;
  page.dataset.queuePauseSending="1";page.dataset.queuePauseEpoch=String(Number(page.dataset.queuePauseEpoch||0)+1);button.disabled=true;
  const show=text=>{response.hidden=false;response.textContent=text;};
  try{
   const revision=field(form,"expected_revision")?.value,requestId=field(form,"request_id")?.value,csrf=field(form,"csrf")?.value,paused=field(form,"paused")?.value;
   if(!/^[a-f0-9]{64}$/.test(revision||"")||!/^[a-f0-9]{32}$/.test(requestId||"")||!csrf||!["0","1"].includes(paused))throw new Error("Configuração indisponível. Atualize para confirmar o estado.");
   show("Enviando configuração…");
   const result=await fetch(form.action,{method:"POST",credentials:"same-origin",cache:"no-store",redirect:"error",headers:{"Content-Type":"application/json","X-CSRF-Token":csrf},body:JSON.stringify({action:"device_settings",request_id:requestId,section:"queue_pause",expected_revision:revision,payload:{paused:paused==="1"}})});
   const value=await result.json();
   if(!result.ok||!value.ok||value.request_id!==requestId)throw new Error(typeof value.error==="string"?value.error:"Não foi possível confirmar o envio.");
   show("Solicitação registrada. Aguarde a confirmação da Central.");
  }catch(error){show(error.message||"Não foi possível confirmar o envio. Aguarde a sincronização.");}
  finally{delete page.dataset.queuePauseSending;}
  // No optimistic pause state or automatic retry. The regular fresh snapshot
  // replaces the disabled button, showing the actual Settings receipt.
 }
 document.addEventListener("submit",e=>{
  const page=e.target.closest?.("[data-workbench]");if(!page)return;
  if(e.target.matches("[data-settings-queue-pause]")){e.preventDefault();void requestQueuePause(page,e.target);return;}
  const when=e.target.querySelector("[data-wb-when]"),target=field(e.target,"not_before");
  if(when&&target){if(when.value){const date=new Date(when.value);if(!Number.isFinite(+date)){e.preventDefault();return;}target.value=date.toISOString().replace(/\.\d{3}Z$/,"Z");}else target.value="";}
  const confirm=e.submitter?.matches("[data-confirm-stop]")?"Pedir a parada desta tarefa? Efeitos já realizados não serão desfeitos.":
    e.submitter?.matches("[data-confirm-flow-stop]")?"Parar este fluxo? As etapas restantes serão canceladas; os efeitos anteriores permanecem.":
    e.submitter?.matches("[data-confirm-launch]")?"Iniciar o modelo da Central agora? O modelo usará as etapas autorizadas localmente, em ordem. As instruções das etapas não são compartilhadas no portal.":null;
  if(confirm&&!window.confirm(confirm)){e.preventDefault();return;}
  if(!e.defaultPrevented)page.dataset.submitting="1";
 });
 function binding(form,page){
  if(!form)return null;
  return JSON.stringify([page.dataset.workDevice,page.dataset.workbench,field(form,"action")?.value||"",field(form,"revision")?.value||""]);
 }
 function currentDraft(page,form){
  if(!form)return;
  const signature=binding(form,page),objective=field(form,"objective")?.value||"",title=field(form,"title")?.value||"",when=form.querySelector("[data-wb-when]")?.value||"";
  if(objective||title||when){retainedDraft={device:page.dataset.workDevice,view:page.dataset.workbench,signature,objective,title,kind:field(form,"kind")?.value||"",when,request:field(form,"request_id")?.value||""};}
  else if(retainedDraft?.signature===signature)retainedDraft=null;
 }
 function validDraft(page,form){
  if(!retainedDraft||!form||retainedDraft.signature!==binding(form,page))return false;
  return !retainedDraft.kind||[...field(form,"kind")?.options||[]].some(o=>o.value===retainedDraft.kind);
 }
 function restoreDraft(page,form){
  if(!validDraft(page,form))return false;
  for(const name of ["objective","title","kind"])if(field(form,name))field(form,name).value=retainedDraft[name];
  if(field(form,"request_id")&&retainedDraft.request)field(form,"request_id").value=retainedDraft.request;
  const when=form.querySelector("[data-wb-when]");if(when)when.value=retainedDraft.when;
  return true;
 }
 function showRetained(page){
  page.querySelector(".wb-retained")?.remove();
  if(!retainedDraft||retainedDraft.device!==page.dataset.workDevice||retainedDraft.view!==page.dataset.workbench)return;
  const pane=document.createElement("section");pane.className="wb-panel wb-retained";
  const label=document.createElement("label");label.textContent="Rascunho local · envio bloqueado";
  const input=document.createElement("textarea");input.value=retainedDraft.objective;input.readOnly=true;label.append(input);pane.append(label);if(retainedDraft.title){const title=document.createElement("p");title.textContent="Título: "+retainedDraft.title;pane.append(title);}if(retainedDraft.when){const when=document.createElement("p");when.textContent="Agendamento: "+retainedDraft.when;pane.append(when);}
  const note=document.createElement("p");note.textContent="O tipo de operação ou a autorização mudou. Este texto não foi enviado; copie-o se quiser criar uma nova solicitação.";pane.append(note);
  page.prepend(pane);
 }
 function openNew(page){const pane=page.querySelector("[data-wb-new-pane]");if(pane){pane.hidden=false;page.querySelector("[data-wb-new]")?.setAttribute("aria-expanded","true");}}
 function carryFilters(page,next){for(const selector of filters){const a=page.querySelector(selector),b=next.querySelector(selector);if(a&&b)b.value=a.value;}}
 function detailsKey(node){const parent=node.closest("[data-id],[data-job]");return parent?(parent.dataset.id||parent.dataset.job):null;}
 function carryDetails(page,next){
  const opened=new Set([...page.querySelectorAll("details[open]")].map(detailsKey).filter(Boolean));
  if(page.querySelector(".wb-receipts[open]")&&next.querySelector(".wb-receipts"))next.querySelector(".wb-receipts").open=true;
  for(const detail of next.querySelectorAll("details"))if(opened.has(detailsKey(detail)))detail.open=true;
 }
 function carryPower(page,next){
  const prior=page.querySelector("[data-computer-power]"),fresh=next.querySelector("[data-computer-power]");
  if(!prior||!fresh||prior.dataset.computerPower!==fresh.dataset.computerPower)return;
  for(const detail of prior.querySelectorAll("details[data-power-operation][open]")){
   const n=[...fresh.querySelectorAll("details[data-power-operation]")].find(d=>d.dataset.powerOperation===detail.dataset.powerOperation);
   if(!n)continue;n.open=true;
   const a=field(detail,"confirm_power"),b=field(n,"confirm_power");if(a&&b)b.checked=a.checked;
   const i=field(detail,"request_id"),j=field(n,"request_id");if(i&&j)j.value=i.value;
  }
 }
 function swapLive(page,next){
  // Preserve the actual input DOM node (including IME, caret and mobile
  // keyboard), while the authoritative rows, receipts and all controls refresh.
  for(const source of next.querySelectorAll("[data-wb-live]")){
   const key=source.dataset.wbLive;
   const old=[...page.querySelectorAll("[data-wb-live]")].find(n=>n.dataset.wbLive===key);
   if(old)old.replaceWith(source);
  }
  for(const key of ["workShared","workCurrent","workControl"])page.dataset[key]=next.dataset[key]||"0";
  page.querySelector(".wb-network-error")?.remove();
  filter(page);
 }
 function showNetworkError(page){
  for(const b of page.querySelectorAll("form button[type=submit]"))b.disabled=true;
  if(!page.querySelector(".wb-network-error")){const note=document.createElement("p");note.className="wb-notice wb-network-error";note.setAttribute("role","status");note.textContent="Conexão indisponível. Controles bloqueados até nova sincronização.";page.prepend(note);}
 }
 async function refresh(){
  const page=document.querySelector("[data-workbench]");if(!page||document.hidden||page.dataset.polling==="1"||page.dataset.submitting==="1"||page.dataset.queuePauseSending==="1")return;
  page.dataset.polling="1";const pauseEpoch=page.dataset.queuePauseEpoch||"0";
  try{
   const r=await fetch(location.pathname+location.search,{credentials:"same-origin",cache:"no-store",redirect:"error"});
   if(!page.isConnected||page.dataset.submitting==="1"||page.dataset.queuePauseSending==="1"||(page.dataset.queuePauseEpoch||"0")!==pauseEpoch)return;
   const oldForm=page.querySelector(".wb-compose form");currentDraft(page,oldForm);
   const next=new DOMParser().parseFromString(await r.text(),"text/html").querySelector("[data-workbench]");
   if(!page.isConnected||page.dataset.submitting==="1"||page.dataset.queuePauseSending==="1"||(page.dataset.queuePauseEpoch||"0")!==pauseEpoch)return;
   if(!r.ok||!next||next.dataset.workDevice!==page.dataset.workDevice||next.dataset.workbench!==page.dataset.workbench){
    page.replaceChildren(Object.assign(document.createElement("p"),{textContent:"Acesso indisponível. Atualize a página."}));showRetained(page);return;
   }
   const newForm=next.querySelector(".wb-compose form"),oldKind=field(oldForm,"kind")?.value;
   const sameScope=oldForm&&newForm&&binding(oldForm,page)===binding(newForm,next)&&(!oldKind||[...field(newForm,"kind")?.options||[]].some(o=>o.value===oldKind));
   const sameVisibility=page.dataset.workShared===next.dataset.workShared&&page.dataset.workCurrent===next.dataset.workCurrent&&page.dataset.workControl===next.dataset.workControl;
   const focus=document.activeElement,focusFilter=filters.find(selector=>focus?.matches(selector)&&page.contains(focus));
   const focusForm=oldForm?.contains(focus)&&focus.matches("textarea,input,select");
   const focusControl=focus?.closest(".wb-control")&&page.contains(focus)?focus.closest(".wb-control"):null;
   const controlBinding=form=>JSON.stringify(["device","source","target","operation","revision","template_revision"].map(name=>field(form,name)?.value||""));
   carryFilters(page,next);carryDetails(page,next);carryPower(page,next);
   if(sameVisibility&&((focusFilter&&((!oldForm&&!newForm)||sameScope))||(focusForm&&sameScope))){
    // Update candidate mode choices and network-disabled submit state without
    // replacing the focused form. A changed binding takes the full swap path.
    if(sameScope){
     const oldSelect=field(oldForm,"kind"),newSelect=field(newForm,"kind");
     if(oldSelect&&newSelect&&oldSelect.innerHTML!==newSelect.innerHTML){oldSelect.replaceChildren(...newSelect.querySelectorAll("option"));oldSelect.value=oldKind;}
     const send=oldForm.querySelector("button[type=submit]");if(send)send.disabled=false;
    }
    swapLive(page,next);return;
   }
   if(!page.querySelector("[data-wb-new-pane]")?.hidden)openNew(next);
   if(restoreDraft(next,newForm)){openNew(next);}else showRetained(next);
   const cursor=focusFilter&&focus.matches("input")?[focus.selectionStart,focus.selectionEnd]:null;
   page.replaceWith(next);filter(next);
   if(focusFilter){const replacement=next.querySelector(focusFilter);replacement?.focus({preventScroll:true});if(cursor&&cursor[0]!==null)try{replacement.setSelectionRange(...cursor);}catch{}}
   else if(focusControl){
    const replacement=[...next.querySelectorAll(".wb-control")].find(form=>controlBinding(form)===controlBinding(focusControl))?.querySelector("button:not(:disabled)");
    replacement?.focus({preventScroll:true});
   }
  }catch{if(page.isConnected)showNetworkError(page);}
  finally{delete page.dataset.polling;}
 }
 setInterval(refresh,8000);document.addEventListener("visibilitychange",()=>{if(!document.hidden)refresh();});
})();
