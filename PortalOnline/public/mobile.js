"use strict";
const $=id=>document.getElementById(id);let csrf="",online=false,policy={},busy=false,pending=null;
const labels={pending:"Aguardando computador",sent:"Entregando",accepted:"Recebida",rejected:"Recusada",expired:"Não confirmada",queued:"Na fila",running:"Em execução",completed:"Concluída",failed:"Falhou",blocked:"Bloqueada",paused:"Pausada",cancelled:"Cancelada",interrupted:"Interrompida"};
function msg(s){$("message").textContent=s}
function make(tag,s){const el=document.createElement(tag);el.textContent=s||"";return el}
async function api(action,extra={}){
 const controller=new AbortController(),t=setTimeout(()=>controller.abort(),12000);
 try{const r=await fetch("index.php?api=1",{method:"POST",credentials:"same-origin",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify({action,csrf,...extra}),signal:controller.signal});const d=await r.json();if(!r.ok||d.ok!==true){const e=new Error(d.error||"Não concluído");e.status=r.status;throw e}return d}finally{clearTimeout(t)}
}
function sync(){$("send").disabled=busy||!online||!policy[$("kind").value]}
function showPair(){csrf="";online=false;$("pairing").hidden=false;$("dashboard").hidden=true;$("logout").hidden=true}
let refreshing=false;
async function refresh(){if(refreshing)return;refreshing=true;try{
 const d=await api("status");csrf=d.csrf;online=d.online;policy=d.policy||{};$("pairing").hidden=true;$("dashboard").hidden=false;$("logout").hidden=false;
 $("online").textContent=online?"Computador online":"Computador offline";$("policy").textContent=online?"A execução respeita as permissões ativadas no computador.":"Abra a Central no computador para enviar tarefas.";msg(online?"Central conectada.":"Aguardando conexão do computador.");
 const root=$("requests"),open=new Set([...root.querySelectorAll("details[open]")].map(x=>x.dataset.id));root.replaceChildren();
 for(const j of d.requests||[]){const c=make("article");c.append(make("h3",j.objective),make("p",labels[j.job?.status]||labels[j.status]||j.job?.status||j.status));
 if(j.message)c.append(make("p",j.message));if(j.job?.progress)c.append(make("p",j.job.progress));if(j.job?.error)c.append(make("p",j.job.error));if(j.job?.result){const det=make("details");det.dataset.id=j.id;det.open=open.has(j.id);det.append(make("summary","Resultado"),make("pre",j.job.result));c.append(det)}root.append(c)}
 if(!root.childNodes.length)root.append(make("p","Nenhuma tarefa enviada."));
 }catch(e){online=false;if(e.status===401)showPair();msg(e.status===401?"Pareie este aparelho para continuar.":e.message)}finally{refreshing=false;sync()}}
$("pairForm").onsubmit=async e=>{e.preventDefault();try{await api("pair",{code:$("code").value.trim()});$("code").value="";await refresh()}catch(err){msg(err.message)}};
$("submitForm").onsubmit=async e=>{e.preventDefault();if(busy||!online)return;busy=true;sync();const objective=$("objective").value.trim(),kind=$("kind").value;if(!pending||pending.objective!==objective||pending.kind!==kind){const bytes=crypto.getRandomValues(new Uint8Array(16));pending={objective,kind,request_id:[...bytes].map(x=>x.toString(16).padStart(2,"0")).join("")}}try{await api("submit",pending);pending=null;$("objective").value="";await refresh()}catch(err){msg(err.message)}finally{busy=false;sync()}};
$("kind").onchange=sync;$("refresh").onclick=refresh;$("logout").onclick=async()=>{try{await api("logout");showPair();msg("Sessão encerrada.")}catch(e){msg(e.message)}};
refresh();setInterval(()=>{if(!document.hidden)refresh()},4000);
