"use strict";
/* One-click public release check, pinned verification and installation. */
(function(){
  let running=false;
  const path="/api/github-update";
  function show(el,msg,cls=""){el.textContent=msg;el.className="wizard-state "+cls;el.hidden=false;}
  function renderState(el,s){
    if(!s||!s.phase)return;
    const pct=Number.isFinite(s.progress)?Math.max(0,Math.min(100,s.progress)):0;
    show(el,(s.message||"Atualização em curso")+" ("+pct+"%)",s.phase==="failed"?"warn":"");
  }
  function buttonBusy(on){
    const button=document.getElementById("refreshButton");
    if(button)button.disabled=on;
  }
  async function openUpdate(){
    if(running)return;
    running=true;buttonBusy(true);
    let state, result, status;
    try{
      toast("Verificando atualizações do PatyHub...");
      state=await api(path+"/state");
      if(state.active){
        result={target:state.status?.version||state.version,commit:state.status?.commit||""};
      }else{
        result=await api(path+"/check","POST",{});
        if(!result.available){
          toast(result.message||"O PatyHub já está atualizado.");return;
        }
        if(!state.available_on_windows){
          toast("Nova versão disponível: "+result.target+". A atualização automática exige a instalação oficial no Windows.",true);
          return;
        }
      }
      // The header action explicitly asks to update, not merely to refresh the page.
      // Show the specific release and progress, without asking for tokens, login or ZIP.
      modalOpen("Atualizando o PatyHub",
        '<div class="fieldgrid single"><p>Instalado: <strong>'+esc(state.version)+'</strong> · Nova versão: <strong>'+esc(result.target)+'</strong></p>'+
        '<p class="small muted">A Central verifica os arquivos antes de instalar e preserva as tuas conversas, chaves e preferências. Aguarda a reabertura automática.</p>'+
        '<div id="githubUpdateStatus" class="wizard-state" role="status" aria-live="polite">Preparando...</div>'+
        '<div id="githubReleaseInfo"></div></div>',null,"Fechar","ATUALIZAÇÕES");
      status=document.getElementById("githubUpdateStatus");
      const info=document.getElementById("githubReleaseInfo");
      if(/^[a-f0-9]{40}$/.test(result.commit)){
        const a=document.createElement("a");
        a.href="https://github.com/marcosliraxx/PatyHub/commit/"+result.commit;
        a.target="_blank";a.rel="noopener noreferrer";a.textContent="Ver publicação "+result.commit.slice(0,12);info.append(a);
      }
      if(!state.active){
        await api(path+"/install","POST",{challenge:result.challenge,commit:result.commit,version:result.target});
      }
      async function poll(){
        if(!status.isConnected||!document.getElementById("modal")?.open){running=false;buttonBusy(false);return;}
        try{
          const v=await api(path+"/state");renderState(status,v.status);
          if(v.status?.phase==="failed"||v.status?.phase==="success"){
            running=false;buttonBusy(false);return;
          }
        }catch(e){
          show(status,"Central reiniciando. Aguarda a abertura automática; se não abrir, inicia novamente pelo atalho do PatyHub.");
          // The fixed address can return after restart with a fresh per-process
          // session token. Verify the actual new app shell before refreshing.
          try{
            const response=await fetch("/",{cache:"no-store"});
            if(response.ok){
              const doc=new DOMParser().parseFromString(await response.text(),"text/html");
              const token=doc.querySelector('meta[name="paty-token"]')?.content;
              const version=doc.querySelector('meta[name="paty-version"]')?.content;
              if(version===result.target&&token&&token!==document.querySelector('meta[name="paty-token"]')?.content){
                location.reload();return;
              }
            }
          }catch(_){}
        }
        setTimeout(poll,1200);
      }
      poll();
      return;
    }catch(e){
      if(status?.isConnected)show(status,e.message,"warn");
      toast(e.message,true);
    }finally{
      // Installation progress owns the button until completed or modal closed.
      if(!status||!status.isConnected||!document.getElementById("modal")?.open){
        running=false;buttonBusy(false);
      }else if(!state?.active){
        // If install rejected, the error ends this attempt; if accepted, poll owns the button.
        if(status.className.includes("warn")){running=false;buttonBusy(false);}
      }
    }
  }
  window.openGitHubUpdate=openUpdate;
})();
