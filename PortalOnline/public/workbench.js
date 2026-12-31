"use strict";
(() => {
 const active=new Set(["planejando","executando","sintetizando","aplicando","cancelando","dispatching","running","paused","cancelling"]);
 let retainedDraft=null;
 const terminal=new Set(["success","failed","cancelled","blocked","review","interrupted"]);
 function filter(page) {
  const q=(page.querySelector("[data-wb-search]")?.value||"").trim().toLocaleLowerCase("pt-BR");
  const f=page.querySelector("[data-wb-filter]")?.value||"", k=page.querySelector("[data-wb-kind]")?.value||"";
  for(const row of page.querySelectorAll("[data-wb-row]")) {
   const s=row.dataset.state;
   row.hidden=!( (!q||(row.dataset.title||"").toLocaleLowerCase("pt-BR").includes(q)) && (!k||k===row.dataset.kind) &&
    (!f||(f==="active"?active.has(s):f==="terminal"?terminal.has(s):f==="review"?["review","failed","blocked","interrupted"].includes(s):f===s)) );
  }
 }
 document.addEventListener("input",e=>{const page=e.target.closest("[data-workbench]");if(!page)return;if(e.target.matches("[data-wb-search]"))filter(page);if(e.target.matches("textarea,input:not([type=hidden]),select"))page.dataset.dirty="1";});
 document.addEventListener("change",e=>{const page=e.target.closest("[data-workbench]");if(page&&e.target.matches("[data-wb-filter],[data-wb-kind]")){page.dataset.dirty="1";filter(page);}});
 document.addEventListener("click", e=>{const newButton=e.target.closest("[data-wb-new]");if(!newButton)return;const page=newButton.closest("[data-workbench]"),pane=page.querySelector("[data-wb-new-pane]");pane.hidden=!pane.hidden;newButton.setAttribute("aria-expanded",String(!pane.hidden));if(!pane.hidden){page.dataset.dirty="1";pane.querySelector("textarea")?.focus();}});
 document.addEventListener("submit",e=>{const when=e.target.querySelector?.("[data-wb-when]"),field=e.target.querySelector?.("[name=not_before]");if(when&&field){if(when.value){const d=new Date(when.value);if(!Number.isFinite(+d)){e.preventDefault();return;}field.value=d.toISOString().replace(/\.\d{3}Z$/,"Z");}else field.value="";}if(e.submitter?.matches("[data-confirm-stop]")&&!window.confirm("Pedir a parada desta tarefa? Efeitos já realizados não serão desfeitos.")){e.preventDefault();}});
 function showRetained(page){
  if(!retainedDraft||retainedDraft.device!==page.dataset.workDevice||retainedDraft.view!==page.dataset.workbench)return;
  const pane=document.createElement("section");pane.className="wb-panel wb-retained";const label=document.createElement("label");label.textContent="Rascunho local · envio bloqueado";const input=document.createElement("textarea");input.value=retainedDraft.text;input.readOnly=true;label.append(input);pane.append(label);page.prepend(pane);
 }
 async function refresh(){
  const page=document.querySelector("[data-workbench]");if(!page||document.hidden||page.dataset.polling==="1")return;
  page.dataset.polling="1";
  try{
   const form=page.querySelector(".wb-compose form"),currentText=form?.querySelector("textarea")?.value;
   if(form&&currentText==="")retainedDraft=null;
   if(currentText)retainedDraft={device:page.dataset.workDevice,view:page.dataset.workbench,text:currentText,title:form.querySelector("[name=title]")?.value||"",kind:form.querySelector("[name=kind]")?.value||"",when:form.querySelector("[data-wb-when]")?.value||""};
   const r=await fetch(location.pathname+location.search,{credentials:"same-origin",cache:"no-store",redirect:"error"});
   const next=new DOMParser().parseFromString(await r.text(),"text/html").querySelector("[data-workbench]");
   if(!r.ok||!next||next.dataset.workDevice!==page.dataset.workDevice||next.dataset.workbench!==page.dataset.workbench){
    page.replaceChildren(Object.assign(document.createElement("p"),{textContent:"Acesso indisponível. Atualize a página."}));showRetained(page);return;
   }
   const noLongerShared=page.dataset.workShared==="1"&&next.dataset.workShared!=="1";
   const stale=page.dataset.workCurrent==="1"&&next.dataset.workCurrent!=="1";
   const oldForm=page.querySelector(".wb-compose form"),newForm=next.querySelector(".wb-compose form");
   const oldPane=page.querySelector("[data-wb-new-pane]"),newPane=next.querySelector("[data-wb-new-pane]");
   const oldType=oldForm?.querySelector("[name=kind]")?.value;
   const allowed=!!newForm&&(!oldType||[...newForm.querySelector("[name=kind]")?.options||[]].some(o=>o.value===oldType));
   const draft=oldForm?.querySelector("textarea").value||"";
   const focused=page.contains(document.activeElement)&&document.activeElement.matches("input,textarea,select");
   const nextHasControl=!!next.querySelector(".wb-control"),oldHasControl=!!page.querySelector(".wb-control");
   if(focused&&!noLongerShared&&!stale&&!(oldHasControl&&!nextHasControl)&&(!oldForm||allowed))return;
   if(newPane&&oldPane&&!oldPane.hidden){newPane.hidden=false;next.querySelector("[data-wb-new]")?.setAttribute("aria-expanded","true");}
   if(allowed){const saved=retainedDraft?.device===next.dataset.workDevice&&retainedDraft?.view===next.dataset.workbench?retainedDraft:null;newForm.querySelector("textarea").value=draft||saved?.text||"";if(oldType&&newForm.querySelector("[name=kind]"))newForm.querySelector("[name=kind]").value=oldType;const oldTitle=oldForm?.querySelector("[name=title]"),newTitle=newForm.querySelector("[name=title]");if(newTitle)newTitle.value=oldTitle?.value||saved?.title||"";const when=oldForm?.querySelector("[data-wb-when]"),newWhen=newForm.querySelector("[data-wb-when]");if(newWhen)newWhen.value=when?.value||saved?.when||"";if(saved&&newPane){newPane.hidden=false;next.querySelector("[data-wb-new]")?.setAttribute("aria-expanded","true");}}else showRetained(next);
   for(const selector of ["[data-wb-search]","[data-wb-filter]","[data-wb-kind]"]){const a=page.querySelector(selector),b=next.querySelector(selector);if(a&&b)b.value=a.value;}
   const opened=new Set([...page.querySelectorAll("details[open]")].map(d=>d.closest("[data-id],[data-job]")?.dataset.id||d.closest("[data-job]")?.dataset.job).filter(Boolean));
   if(page.querySelector(".wb-receipts[open]")&&next.querySelector(".wb-receipts"))next.querySelector(".wb-receipts").open=true;
   for(const d of next.querySelectorAll("details")){const parent=d.closest("[data-id],[data-job]");if(parent&&opened.has(parent.dataset.id||parent.dataset.job))d.open=true;}
   page.replaceWith(next);filter(next);
  }catch{for(const b of page.querySelectorAll("form button[type=submit]"))b.disabled=true;}
  finally{delete page.dataset.polling;}
 }
 setInterval(refresh,8000);document.addEventListener("visibilitychange",()=>{if(!document.hidden)refresh();});
})();
