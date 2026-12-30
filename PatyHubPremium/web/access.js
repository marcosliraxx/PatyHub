"use strict";
(() => {
  const $=id=>document.getElementById(id);
  const token=document.querySelector('meta[name="paty-access-token"]').content;
  let busy=false,updating=false,installTicket=null,portalLink="",lastPoll=0,pollEvery=5000,latest=null;
  let statusTimer=null;
  const status=$("accessStatus"), form=$("accessForm"), pending=$("accessPending");
  const controls=["accessConnect","accessPoll","accessRetry","accessDisconnect","accessConfirmDisconnect"];
  function tell(message,error=false){
    const text=String(message||"").slice(0,500);
    if(status.textContent!==text)status.textContent=text;
    status.classList.toggle("error",error);
  }
  function setBusy(value){
    busy=value;
    for(const id of controls)$(id).disabled=value;
  }
  function officialLink(value){
    return typeof value==="string"&&/^https:\/\/patyhub\.digital\.log\.br\/\?view=native_authorize&request=[a-f0-9]{32}$/.test(value)?value:"";
  }
  async function api(action,body=undefined){
    const headers={"Accept":"application/json","X-Paty-Access":token};
    const options={method:body===undefined?"GET":"POST",headers,cache:"no-store",credentials:"same-origin"};
    if(body!==undefined){headers["Content-Type"]="application/json";options.body=JSON.stringify(body)}
    const response=await fetch("/api/access/"+action,options);
    const data=await response.json();
    if(!response.ok||data.ok===false)throw Error(data.error||data.message||"Não foi possível confirmar o acesso.");
    return data;
  }
  function render(s,announce=false){
    const priorMessage=latest?.message,wasBusy=latest?.busy===true;
    latest={...latest,...s};
    if(s.verified===true||s.account_verified===true){
      tell("Conta confirmada. Abrindo a Central...");
      clearInterval(statusTimer);
      location.replace("/");
      return;
    }
    if(typeof s.verification_url==="string"){
      portalLink=officialLink(s.verification_url);
      if(s.verification_url&&!portalLink){tell("O endereço de autorização não foi reconhecido.",true);return}
    }
    if(s.pending===false){portalLink="";$("accessConfirm").hidden=true}
    if(Number.isFinite(s.interval))pollEvery=Math.max(3000,Math.min(30000,s.interval*1000));
    if(Number.isFinite(s.retry_after))pollEvery=Math.max(3000,Math.min(30000,s.retry_after*1000));
    const needsPending=latest.pending===true;
    pending.hidden=!needsPending;
    const link=$("accessOpen");
    if(portalLink){link.href=portalLink;link.hidden=false}
    else{link.removeAttribute("href");link.hidden=true}
    form.hidden=latest.configured===true||(needsPending&&!!portalLink)||latest.busy===true;
    $("accessReconnect").hidden=latest.configured!==true||latest.busy===true;
    if(latest.busy===true){if(announce)tell("Aguardando resposta do servidor oficial...");return}
    if(announce||wasBusy||s.message!==undefined&&s.message!==priorMessage||s.pending===true)tell(s.message||(needsPending?"Aguardando autorização no portal.":"Entre na tua conta para continuar."));
  }
  async function run(action,payload){
    if(busy)return;
    setBusy(true);
    try{render(await api(action,payload),true)}
    catch(e){tell(e.message,true)}
    finally{setBusy(false)}
  }
  form.addEventListener("submit",e=>{
    e.preventDefault();
    if(!form.reportValidity())return;
    // No password or persistent credentials are collected by this application.
    lastPoll=Date.now();
    run("connect",{email:$("accessEmail").value.trim(),device_name:$("accessName").value.trim(),confirmed:true})
  });
  $("accessRetry").onclick=()=>run("retry",{});
  $("accessPoll").onclick=()=>{lastPoll=Date.now();run("poll",{})};
  $("accessDisconnect").onclick=()=>{$("accessConfirm").hidden=false};
  $("accessCancelDisconnect").onclick=()=>{$("accessConfirm").hidden=true};
  $("accessConfirmDisconnect").onclick=()=>{run("disconnect",{confirmed:true});$("accessConfirm").hidden=true};

  async function statusTick(initial=false){
    if(busy||document.hidden)return;
    try{
      const current=await api("status");
      render(current,initial);
      if(current.verified)return;
      if(current.pending&&!current.busy&&Date.now()-lastPoll>=pollEvery){
        lastPoll=Date.now();
        await run("poll",{});
      }
    }catch(e){if(initial)tell("Não foi possível consultar a Central local. Reabra o PatyHub.",true)}
  }
  // Token-bound access checks continue while the lock screen is visible.
  statusTick(true);statusTimer=setInterval(()=>statusTick(),3000);

  const updateStatus=$("accessUpdateStatus");
  function updateMessage(message,error=false){
    updateStatus.textContent=String(message||"").slice(0,500);updateStatus.classList.toggle("error",error);
  }
  function updateBusy(on){
    updating=on;$("accessUpdate").disabled=on;$("accessInstall").disabled=on;
  }
  async function pollUpdate(){
    if(!updating)return;
    try{
      const s=await api("update/state");
      if(s.status?.message)updateMessage(s.status.message+" ("+(Number(s.status.progress)||0)+"%)",s.status.phase==="failed");
      if(!s.active){updateBusy(false);return}
    }catch(e){
      updateMessage("A Central pode estar reiniciando. Aguarde ou reabra pelo atalho.");
      try{
        const res=await fetch("/access",{cache:"no-store"});
        if(res.ok){
          const d=new DOMParser().parseFromString(await res.text(),"text/html");
          const fresh=d.querySelector('meta[name="paty-access-token"]')?.content;
          if(fresh&&fresh!==token){location.reload();return}
        }
      }catch(_){}
    }
    setTimeout(pollUpdate,1500);
  }
  $("accessUpdate").onclick=async()=>{
    if(updating)return;
    updateBusy(true);installTicket=null;$("accessInstall").hidden=true;
    updateMessage("Conferindo canal oficial...");
    let keepPolling=false;
    try{
      const state=await api("update/state");
      if(state.active){keepPolling=true;pollUpdate();return}
      const result=await api("update/check",{});
      if(!result.available){updateMessage(result.message||"PatyHub já atualizado.");return}
      if(!state.available_on_windows){updateMessage("Nova versão "+result.target+". Execute o instalador oficial do Windows para atualizar.");return}
      installTicket={challenge:result.challenge,commit:result.commit,version:result.target};
      $("accessInstall").hidden=false;updateMessage("Versão "+state.version+" → "+result.target+". Instale para aplicar a atualização verificada.");
    }catch(e){updateMessage(e.message,true)}
    finally{if(!keepPolling)updateBusy(false)}
  };
  $("accessInstall").onclick=async()=>{
    if(updating||!installTicket)return;
    updateBusy(true);$("accessInstall").hidden=true;
    try{
      await api("update/install",installTicket);
      installTicket=null;updateMessage("Preparando atualização...");pollUpdate();
    }catch(e){updateMessage(e.message,true);updateBusy(false)}
  };
})();
