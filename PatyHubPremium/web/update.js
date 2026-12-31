"use strict";
/* One truthful, animated update screen from check through verified install. */
(function(){
  let running=false,session=0,display=null,autoCheckDone=false,remoteId="",remoteReceipt=null,observing=false;
  const path="/api/github-update";
  const modal=document.getElementById("modal");
  function buttonBusy(on){const b=document.getElementById("refreshButton");if(b){b.disabled=on;b.classList.toggle("update-checking",on);b.setAttribute("aria-busy",String(on));}}
  function active(run){return running&&run===session&&display?.isConnected&&modal.open;}
  function draw(title,detail="",pct=null,phase="working"){
    if(!display?.isConnected)return;
    document.getElementById("githubUpdateStatus").textContent=title;
    document.getElementById("githubUpdateDetail").textContent=detail;
    const bar=document.getElementById("githubProgressBar"),number=document.getElementById("githubProgressNumber"),fill=document.getElementById("githubProgressFill");
    if(Number.isFinite(pct)){const p=Math.max(0,Math.min(100,Math.round(pct)));bar.value=p;fill.setAttribute("width",String(p));number.textContent=p+"%";display.dataset.measured="1";}else{bar.removeAttribute("value");fill.setAttribute("width","0");number.textContent="";display.dataset.measured="0";}
    display.dataset.phase=phase;
    const orb=display.querySelector("[data-paty-orb]");if(orb)orb.dataset.visualState=phase==="done"?"idle":phase==="error"?"idle":"thinking";
    const close=document.getElementById("githubUpdateDismiss");close.hidden=phase!=="error";
    for(const id of ["closeModal","cancelModal"]){const control=document.getElementById(id);if(control)control.disabled=phase==="restarting"||(phase==="working"&&modal.dataset.updateInstalling==="1");}
    modal.dataset.updateInstalling=phase==="restarting"?"1":(modal.dataset.updateInstalling||"0");
  }
  function finish(title,detail,ok=false){
    modal.dataset.updateInstalling="0";draw(title,detail,ok?100:null,ok?"done":"error");
    running=false;buttonBusy(false);
    const current=session;if(ok)setTimeout(()=>{if(current===session&&display?.isConnected&&modal.open)modalClose();},1800);
  }
  function showScreen(){
    modalOpen("Atualização do sistema",'<div class="update-stage" id="githubUpdateStage" data-phase="working"><div class="update-orb">'+(window.PatyCompanion?.orb?.("hero","thinking")||"")+'</div><span class="update-brand">PATY</span><strong id="githubUpdateStatus" role="status" aria-live="polite">Verificando versão…</strong><p id="githubUpdateDetail">Consultando o canal de atualizações</p><div class="update-progress"><div class="update-meter"><progress class="sr-only" id="githubProgressBar" max="100" aria-label="Progresso da atualização"></progress><svg viewBox="0 0 100 5" preserveAspectRatio="none" aria-hidden="true"><rect width="100" height="5" rx="1" fill="#14353e"/><rect id="githubProgressFill" width="0" height="5" rx="1" fill="#51e4cb"/></svg><span class="update-meter-indeterminate" aria-hidden="true"></span></div><span id="githubProgressNumber"></span></div><button type="button" id="githubUpdateDismiss" class="iconbutton update-dismiss" title="Dispensar aviso de atualização" aria-label="Dispensar aviso de atualização" hidden><svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18"/></svg></button></div>',null,"Fechar","ATUALIZAÇÃO");
    modal.classList.add("update-screen");document.getElementById("shell").classList.add("update-modal-open");modal.dataset.updateInstalling="0";
    display=document.getElementById("githubUpdateStage");
    const orb=display.querySelector("[data-paty-orb]");if(orb){orb.dataset.patyLookOverride="orb";orb.dataset.visualState="thinking";}
    document.getElementById("githubUpdateDismiss").addEventListener("click",modalClose);
    modalCleanup=()=>{session++;display=null;running=false;remoteId="";remoteReceipt=null;buttonBusy(false);modal.classList.remove("update-screen");document.getElementById("shell").classList.remove("update-modal-open");delete modal.dataset.updateInstalling;for(const id of ["closeModal","cancelModal"]){const control=document.getElementById(id);if(control)control.disabled=false;}};
  }
  async function poll(run,result){
    if(!active(run))return;
    try{
      const v=await api(path+"/state");if(!active(run))return;
      const st=v.status||{};
      if(st.phase==="success"&&(!result.target||st.version===result.target)&&(!result.commit||st.commit===result.commit)){finish("Sistema atualizado","Versão "+(st.version||result.target),true);return;}
      if(st.phase==="failed"&&(!result.target||st.version===result.target)&&(!result.commit||st.commit===result.commit)){finish("Atualização não concluída",st.message||"A versão anterior foi mantida.");return;}
      const pct=Number.isFinite(st.progress)&&st.progress>0?st.progress:null;
      draw(st.phase==="handoff"?"Atualizando…":st.phase==="download"?"Preparando atualização…":"Instalando…",st.message||("Versão "+result.target),pct,st.phase==="handoff"?"restarting":"working");
      modal.dataset.updateInstalling="1";
    }catch(e){
      if(!active(run))return;
      draw("Reabrindo a Paty…","Aguarde a reinicialização.",null,"restarting");
      try{
        const response=await fetch("/",{cache:"no-store"});
        if(response.ok){
          const doc=new DOMParser().parseFromString(await response.text(),"text/html");
          if(doc.querySelector('meta[name="paty-login-page"],meta[name="paty-access-page"]')){location.reload();return;}
          const token=doc.querySelector('meta[name="paty-token"]')?.content,version=doc.querySelector('meta[name="paty-version"]')?.content;
          if(version===result.target&&token&&token!==document.querySelector('meta[name="paty-token"]')?.content){location.reload();return;}
        }
      }catch(_){}
    }
    if(active(run))setTimeout(()=>poll(run,result),1000);
  }
  async function openUpdate(){
    if(running)return;
    showScreen();running=true;buttonBusy(true);const run=++session;
    try{
      const state=await api(path+"/state");if(!active(run))return;
      let result;
      if(state.active)result={target:state.status?.version||state.version,commit:state.status?.commit||""};
      else{
        result=await api(path+"/check","POST",{});if(!active(run))return;
        if(!result.available){
          if(result.release_available===false||/ainda não há/i.test(result.message||""))finish("Nenhuma versão publicada","Não foi possível confirmar a versão mais recente.");
          else finish("Sistema atualizado","Versão "+(result.version||state.version),true);
          return;
        }
        if(!state.available_on_windows){finish("Nova versão disponível","Atualize pelo instalador oficial do Windows: v"+result.target);return;}
        draw("Preparando atualização…","Versão "+result.target);
        // The header click authorizes this one pinned verified release.
        await api(path+"/install","POST",{challenge:result.challenge,commit:result.commit,version:result.target});if(!active(run))return;
      }
      modal.dataset.updateInstalling="1";poll(run,result);
    }catch(e){if(active(run))finish("Atualização não concluída",e.message||"Confira a conexão e tente novamente.");}
  }
  window.openGitHubUpdate=openUpdate;

  // The Windows UI observes owner-authorized portal requests. The observer
  // does not POST, check GitHub, or grant permission; only the relay performs
  // the scoped update and provides a durable receipt.
  const liveRemoteStates=new Set(["queued","checking","starting","installing","restarting"]);
  const terminalRemoteStates=new Set(["up_to_date","completed","failed","interrupted","cancelled"]);
  const seenRemote=new Set();
  const remoteSeenKey=id=>"patyhub-remote-update-receipt-"+id;
  const wasSeen=id=>{if(seenRemote.has(id))return true;try{return sessionStorage.getItem(remoteSeenKey(id))==="1";}catch(_){return false;}};
  function rememberRemote(id){seenRemote.add(id);try{sessionStorage.setItem(remoteSeenKey(id),"1");}catch(_){}}
  async function recoverRemoteRestart(){
    try{
      const response=await fetch("/",{cache:"no-store"});
      if(!response.ok)return;
      const doc=new DOMParser().parseFromString(await response.text(),"text/html");
      if(doc.querySelector('meta[name="paty-login-page"],meta[name="paty-access-page"]')){location.reload();return;}
      const token=doc.querySelector('meta[name="paty-token"]')?.content;
      if(token&&token!==document.querySelector('meta[name="paty-token"]')?.content)location.reload();
    }catch(_){}
  }
  async function remoteObserve(){
    if(observing||(running&&!remoteId))return;
    observing=true;
    try{
      const receipt=(await api(path+"/remote-state")).update||{},id=receipt.request_id,status=receipt.status;
      if(!id||(!liveRemoteStates.has(status)&&!terminalRemoteStates.has(status))||wasSeen(id))return;
      if(running&&remoteId!==id)return;
      if(!running){
        // Do not replace a different settings/consent dialog. The request is
        // durable and the live/terminal receipt will be displayed when free.
        if(modal.open)return;
        showScreen();running=true;remoteId=id;buttonBusy(true);++session;
      }
      remoteReceipt=receipt;
      if(terminalRemoteStates.has(status)){
        rememberRemote(id);
        if(status==="up_to_date"||status==="completed"){
          if(receipt.target&&receipt.commit){try{sessionStorage.setItem("patyhub-update-receipt-"+receipt.target+"-"+receipt.commit,"1");}catch(_){}}
          finish(status==="up_to_date"?"Sistema atualizado":"Atualização concluída",receipt.result||"Atualização confirmada.",true);
        } else finish(status==="cancelled"?"Atualização cancelada":"Atualização não concluída",receipt.error||"Confira a Central e solicite novamente.");
        return;
      }
      const match=String(receipt.progress||"").match(/\(([0-9]{1,3})%\)\s*$/);
      modal.dataset.updateInstalling=["installing","restarting"].includes(status)?"1":"0";
      const title={queued:"Atualização solicitada pelo portal",checking:"Verificando versão…",starting:"Preparando atualização…",installing:"Instalando…",restarting:"Reabrindo a Paty…"}[status];
      draw(title,receipt.progress||"Pedido recebido do portal.",match?Number(match[1]):null,status==="restarting"?"restarting":"working");
    }catch(_){
      if(running&&remoteId&&["installing","restarting"].includes(remoteReceipt?.status)){
        draw("Reabrindo a Paty…","Aguardando a Central voltar e confirmar o resultado.",null,"restarting");
        await recoverRemoteRestart();
      }
    }finally{observing=false;}
  }
  window.setInterval(remoteObserve,1200);
  window.addEventListener("focus",remoteObserve);
  // Bridge the short native process restart: the verified updater persists a
  // recent success receipt; show the same animation when the app reopens.
  window.addEventListener("DOMContentLoaded",async()=>{
    if(autoCheckDone||running)return;autoCheckDone=true;
    try{
      await remoteObserve();
      if(running||modal.open)return;
      const state=await api(path+"/state"),st=state.status||{};
      if(running||modal.open||!state.recent_completion||st.phase!=="success"||st.version!==state.version)return;
      const key="patyhub-update-receipt-"+st.version+"-"+(st.commit||"");
      try{if(sessionStorage.getItem(key))return;sessionStorage.setItem(key,"1");}catch(_){}
      showScreen();running=true;buttonBusy(true);++session;finish("Sistema atualizado","Versão "+state.version,true);
    }catch(_){}
  },{once:true});
})();
