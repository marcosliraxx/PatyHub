"use strict";
const $=id=>document.getElementById(id);
let csrf="",inFlight=false,paired=false,poll=null,submitting=false,submission=null,lastPolicy={},previewVersion="";
const names={
  waiting:"Na fila",queued:"Na fila",pending:"Na fila",running:"Em execução",completed:"Concluída",success:"Concluída",succeeded:"Concluída",
  failed:"Falhou",cancelled:"Cancelada",timeout:"Tempo esgotado",paused:"Pausada",interrupted:"Interrompida",
  draft:"Rascunho",rascunho:"Rascunho",aguardando:"Aguardando",aguardando_acoes:"Aguardando revisão",
  executando:"Em execução",concluida:"Concluída",falhou:"Falhou",pausada:"Pausada",interrompida:"Interrompida",cancelada:"Cancelada",prepared:"Preparada",review:"Aguardando revisão",cancelling:"Cancelando",planejando:"Planejando",sintetizando:"Sintetizando",aplicando:"Aplicando",cancelando:"Cancelando",
  blocked:"Bloqueada",needs_attention:"Precisa de atenção",dispatching:"Iniciando",starting:"Iniciando",done:"Concluída"
};
const active=new Set(["waiting","queued","pending","running","executando","aguardando","dispatching","starting","paused","pausada","aguardando_acoes","prepared","blocked","needs_attention","cancelling","planejando","sintetizando","aplicando","cancelando"]);
const paused=new Set(["paused","pausada","blocked","needs_attention"]);
function el(tag,text,className){const x=document.createElement(tag);if(text!==undefined)x.textContent=text;if(className)x.className=className;return x}
function message(text,error=false){const x=$("message");x.textContent=text;x.classList.toggle("error",error);}
async function req(path,data){
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),15000);
  try{
    const options={method:data===undefined?"GET":"POST",headers:{"Accept":"application/json"},credentials:"same-origin",cache:"no-store",signal:controller.signal};
    if(data!==undefined){options.body=JSON.stringify(data);options.headers["Content-Type"]="application/json";if(csrf)options.headers["X-Paty-Mobile-CSRF"]=csrf}
    const response=await fetch(path,options),res=await response.json();
    if(!response.ok||res.ok!==true){const e=new Error(res.error||"Solicitação não concluída.");e.status=response.status;throw e}
    return res;
  }finally{clearTimeout(timer)}
}
function hidePreview(){previewVersion="";const img=$("previewImage");img.removeAttribute("src");img.hidden=true;$("previewHint").hidden=false;$("previewTime").textContent="Sem imagem";}
let peer=null;
function endStream(){
 peer?.close();peer=null;$("live").hidden=true;$("live").srcObject=null;$("stream").textContent="Assistir via WebRTC"
}
$("stream").onclick=async()=>{
 if(peer)return endStream();
 try{
  let pc=new RTCPeerConnection({iceServers:[]});peer=pc;
  pc.addTransceiver("video",{direction:"recvonly"});
  pc.ontrack=e=>{if(peer!==pc)return;$("live").srcObject=new MediaStream([e.track]);$("live").hidden=false;hidePreview()};
  pc.onconnectionstatechange=()=>{if(peer===pc&&["failed","disconnected"].includes(pc.connectionState))endStream()};
  await pc.setLocalDescription(await pc.createOffer());
  if(pc.iceGatheringState!=="complete")await new Promise(resolve=>{pc.onicegatheringstatechange=()=>{if(pc.iceGatheringState==="complete")resolve()};setTimeout(resolve,2500)});
  const answer=await req("/api/mobile/live",{sdp:pc.localDescription.sdp});
  await pc.setRemoteDescription(answer);$("stream").textContent="Encerrar WebRTC"
 }catch(e){endStream();message(e.message,true)}
};
function renderPreview(data){
 if(data.blind||!data.browser_preview_enabled)endStream();
 if(peer)return;
  $("previewPanel").hidden=!data.browser_preview_enabled;
  const frame=data.browser_preview;
  if(!data.browser_preview_enabled||!frame||!frame.version){hidePreview();return;}
  const img=$("previewImage");
  if(frame.version!==previewVersion){hidePreview();previewVersion=frame.version;img.src="/api/mobile/preview?v="+encodeURIComponent(frame.version);}
  $("previewTime").textContent=new Date(frame.timestamp*1000).toLocaleTimeString("pt-BR",{hour:"2-digit",minute:"2-digit",second:"2-digit"});
}
$("previewImage").addEventListener("load",()=>{if(previewVersion){$("previewImage").hidden=false;$("previewHint").hidden=true}});
$("previewImage").addEventListener("error",hidePreview);
document.addEventListener("visibilitychange",()=>{if(document.hidden){hidePreview()}else if(paired){refresh()}});
function showPair(){hidePreview();paired=false;csrf="";$("pairing").hidden=false;$("dashboard").hidden=true;$("logout").hidden=true;}
function showDash(){paired=true;$("dashboard").hidden=false;$("pairing").hidden=true;$("logout").hidden=false;}
function controls(job){
  const div=el("div",undefined,"controls");
  if(active.has(job.status)){
    const choices=[];
    if(job.source==="queue"){if(["paused"].includes(job.status)||job.hold)choices.push(["resume","Retomar"]);else if(["queued","waiting","pending"].includes(job.status)||(job.status==="running"&&job.kind==="mission"))choices.push(["pause","Pausar"]);choices.push(["cancel","Parar"])}
    else if((job.source==="operator"&&["running","prepared"].includes(job.status))||(job.source==="mission"&&["planejando","executando","sintetizando","aplicando","aguardando","pausada"].includes(job.status))){choices.push(["cancel","Parar"]);if(job.source==="mission"&&job.status==="executando")choices.unshift(["pause","Pausar"])}
    for(const [action,label] of choices){const b=el("button",label,action==="cancel"?"stop":"");b.type="button";b.addEventListener("click",async()=>{if(action==="cancel"&&!window.confirm("Parar esta tarefa? Ações já concluídas não serão desfeitas."))return;b.disabled=true;try{await req("/api/mobile/control",{id:job.id,source:job.source,action});message("Comando recebido. Consultando o novo estado…");await refresh()}catch(err){message(err.message,true)}finally{b.disabled=false}});div.append(b)}
  }
  return div
}
function showJobs(list){
  const root=$("jobs"),oldOpen=new Set([...root.querySelectorAll("details[open]")].map(e=>e.dataset.key));root.replaceChildren();
  if(!list.length){root.append(el("p","Nenhuma atividade registrada ainda.","muted"));return}
  for(const job of list){
    const card=el("article",undefined,"job"),head=el("div",undefined,"job-head");
    const label=job.source==="queue"?(job.kind==="computer"?"Operador · Fila":"Missão · Fila"):job.source==="mission"?"Missão":"Operador";
    const top=el("div");top.append(el("small",label),el("h3",job.objective||"Tarefa"));head.append(top,el("span",job.hold?"Em espera":names[job.status]||job.status||"Desconhecido","pill"));card.append(head,el("small",job.updated_at?new Date(job.updated_at).toLocaleString("pt-BR"):""));
    if(job.progress)card.append(el("p",job.progress,"muted"));
    if(job.error)card.append(el("p",job.error,"err"));
    if(job.result){const det=el("details"),key=job.source+":"+job.id+":result";det.dataset.key=key;det.open=oldOpen.has(key);det.append(el("summary","Ver resultado"),el("pre",job.result));card.append(det)}
    if(job.events?.length){const det=el("details"),key=job.source+":"+job.id+":events";det.dataset.key=key;det.open=oldOpen.has(key)||active.has(job.status);const ul=el("ul");for(const item of job.events)ul.append(el("li",item.text));det.append(el("summary","Eventos registrados ("+job.events.length+")"),ul);card.append(det)}
    card.append(controls(job));root.append(card)
  }
}
function stat(num,label){const s=el("div",undefined,"stat");s.append(el("strong",String(num)),el("span",label));return s}
function syncSend(){$("send").disabled=!paired||submitting||!( $("mode").value==="computer"?lastPolicy.can_submit_computer:lastPolicy.can_submit_mission)}
$("mode").addEventListener("change",syncSend);
let manual=false;
$("privacy").onclick=async()=>{
  endStream();hidePreview();
  try{await req("/api/mobile/control",{source:"privacy",id:"operator",action:manual?"return":"blind"});await refresh()}
  catch(e){message(e.message)}
};
function render(data){
  manual=!!data.blind;
  $("privacy").textContent=manual?"Visão pausada · Devolver controle":"Pausar visão do operador";
  csrf=data.csrf;showDash();renderPreview(data);
  const policy=data.policy||{},mode=$("mode");
  lastPolicy=policy;
  const missionAllowed=!!policy.can_submit_mission,computerAllowed=!!policy.can_submit_computer;
  mode.querySelector('option[value="computer"]').disabled=!computerAllowed;
  mode.querySelector('option[value="mission"]').disabled=!missionAllowed;
  if(mode.value==="computer"&&!computerAllowed&&missionAllowed)mode.value="mission";
  if(mode.value==="mission"&&!missionAllowed&&computerAllowed)mode.value="computer";
  const can=missionAllowed||computerAllowed;
  syncSend();
  $("state").textContent=policy.paused?"Fila pausada":can?"Autonomia ativa":policy.enabled?"Autorização pendente":"Autonomia inativa";
  $("policyHint").textContent=can?policy.paused?"As tarefas serão guardadas até retomar a fila no computador.":"A tarefa será encaminhada à fila, com as permissões existentes.": "Ative e autorize primeiro a autonomia na Central do computador.";
  const list=[...(data.jobs||[]),...(data.missions||[]),...(data.operators||[])].sort((a,b)=>String(b.updated_at||b.created_at||"").localeCompare(String(a.updated_at||a.created_at||"")));
  $("stats").replaceChildren(stat(list.filter(x=>active.has(x.status)&&!paused.has(x.status)).length,"Em trabalho/fila"),stat(list.filter(x=>["completed","success","done","succeeded","concluida"].includes(x.status)).length,"Concluídas"),stat(list.filter(x=>paused.has(x.status)||["failed","falhou","timeout","interrompida","interrupted"].includes(x.status)).length,"Com impedimentos"));
  showJobs(list);message("Conectado · "+new Date(data.checked_at||Date.now()).toLocaleTimeString("pt-BR",{hour:"2-digit",minute:"2-digit",second:"2-digit"}));
}
async function refresh(){
  if(inFlight)return;inFlight=true;
  try{render(await req("/api/mobile/status"))}
  catch(err){hidePreview();if(err.status===403){showPair();message(err.message,true)}else{message("Não foi possível confirmar a Central. "+(err.message||"Confira o Tailscale e o computador."),true)}}
  finally{inFlight=false}
}
$("pairForm").addEventListener("submit",async e=>{e.preventDefault();const b=$("pairForm").querySelector("button"),code=$("pairCode").value.trim();b.disabled=true;try{await req("/api/mobile/pair",{code});$("pairCode").value="";await refresh()}catch(err){message(err.message,true)}finally{b.disabled=false}});
$("missionForm").addEventListener("submit",async e=>{
  e.preventDefault();if(submitting||!paired||$("send").disabled)return;
  const kind=$("mode").value,objective=$("objective").value.trim();if(!objective)return;
  // Same task after an uncertain network response keeps its original request id.
  if(!submission||submission.kind!==kind||submission.objective!==objective){submission={kind,objective,request_id:crypto.randomUUID()}}
  submitting=true;$("send").disabled=true;
  try{await req("/api/mobile/submit",submission);$("objective").value="";submission=null;message("Missão registrada na fila.");await refresh()}catch(err){message(err.message+" Se repetir o mesmo pedido, o identificador será mantido para evitar duplicação.",true)}finally{submitting=false;syncSend()}
});
$("refresh").addEventListener("click",refresh);
$("logout").addEventListener("click",async()=>{endStream();try{await req("/api/mobile/logout",{});showPair();message("Sessão encerrada. Gere um novo código para conectar novamente.")}catch(err){message(err.message,true)}});
refresh();poll=setInterval(()=>{if(paired&&!document.hidden)refresh()},6000);
