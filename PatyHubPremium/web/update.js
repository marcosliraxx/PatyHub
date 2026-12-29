"use strict";
/* Uses the existing same-origin protected JSON API and never retains a PAT. */
(function(){
  let updateEpoch=0, running=false;
  const path="/api/github-update";
  const tokenLink="https://github.com/settings/personal-access-tokens/new";
  function show(el,msg,cls=""){el.textContent=msg;el.className="wizard-state "+cls;el.hidden=false;}
  function renderState(el,s){
    if(!s||!s.phase)return;
    const pct=Number.isFinite(s.progress)?Math.max(0,Math.min(100,s.progress)):0;
    show(el,(s.message||"Atualização em curso")+" ("+pct+"%)",s.phase==="failed"?"warn":"");
  }
  async function openUpdate(){
    if(running)return;
    const epoch=++updateEpoch;
    let state;
    try{state=await api(path+"/state");}catch(e){toast(e.message,true);return;}
    if(epoch!==updateEpoch)return;
    // Use the app's modal; no form submit or hidden token store.
    modalOpen("Atualizar o PatyHub",
      '<div class="fieldgrid single"><p>Instalado: <strong>'+esc(state.version)+'</strong> · Canal privado <strong>GitHub</strong></p>'+
      '<p class="small muted">A atualização verifica uma publicação específica e preserva tuas conversas, chaves e preferências. Tarefas ativas impedem a instalação.</p>'+
      '<div id="githubUpdateStatus" class="wizard-state" role="status" aria-live="polite" hidden></div>'+
      '<div id="githubUpdateConfig">'+(state.configured?
        '<p>GitHub conectado.</p><button type="button" class="secondary compact" id="githubUpdateRemove">Desconectar</button>':
        '<p>Primeira configuração: cria um <a href="'+tokenLink+'" target="_blank" rel="noopener noreferrer">token GitHub</a> fine-grained. Seleciona somente o repositório PatyHub e a permissão Contents: Read-only. Define uma validade.</p>'+
        '<label for="githubUpdateToken">Token de leitura (protegido no Windows)</label><input type="password" id="githubUpdateToken" autocomplete="off" spellcheck="false"><button type="button" class="secondary" id="githubUpdateSave">Conectar GitHub</button>')+
      '</div><div id="githubReleaseInfo"></div><div class="buttonset"><button class="secondary" type="button" id="githubUpdateCheck">Verificar nova versão</button><button class="primary" type="button" id="githubUpdateInstall" hidden>Instalar versão</button></div>'+
      (!state.available_on_windows?note("A atualização automática exige a versão instalada pelo instalador oficial no Windows.",true):"")+
      '</div>',null,"Fechar","ATUALIZAÇÕES");
    const status=document.getElementById("githubUpdateStatus"), check=document.getElementById("githubUpdateCheck"),
      install=document.getElementById("githubUpdateInstall"), info=document.getElementById("githubReleaseInfo"),
      save=document.getElementById("githubUpdateSave"), remove=document.getElementById("githubUpdateRemove");
    let pending=null;
    const current=()=>epoch===updateEpoch&&status.isConnected&&document.getElementById("modal")?.open;
    const finish=()=>{if(current())check.disabled=!state.configured;};
    renderState(status,state.status);
    check.disabled=!state.configured;
    if(save)save.addEventListener("click",async()=>{
      const field=document.getElementById("githubUpdateToken"), token=field.value.trim();field.value="";
      if(!token){show(status,"Cole o token de leitura.","warn");return;}
      save.disabled=true;show(status,"Verificando acesso ao repositório privado...");
      try{await api(path+"/configure","POST",{token});if(current()){toast("GitHub conectado");openUpdate();}}
      catch(e){if(current())show(status,e.message,"warn");}
      finally{save.disabled=false;}
    });
    if(remove)remove.addEventListener("click",async()=>{
      remove.disabled=true;
      try{await api(path+"/configure","POST",{remove:true});if(current())openUpdate();}
      catch(e){if(current())show(status,e.message,"warn");}
      finally{remove.disabled=false;}
    });
    check.addEventListener("click",async()=>{
      check.disabled=true;install.hidden=true;pending=null;info.textContent="";show(status,"Consultando versão publicada...");
      try{
        const r=await api(path+"/check","POST",{});if(!current())return;
        if(!r.available){show(status,r.message||"Não há atualização disponível.");return;}
        pending=r;
        const p=document.createElement("p");p.textContent="Nova versão: "+r.target+" · "+r.files+" arquivos.";
        const a=document.createElement("a");
        // Fixed repository, pinned hex commit; no untrusted URLs.
        if(/^[a-f0-9]{40}$/.test(r.commit)){a.href="https://github.com/marcosliraxx/PatyHub/commit/"+r.commit;a.target="_blank";a.rel="noopener noreferrer";a.textContent="Ver publicação "+r.commit.slice(0,12);info.append(p,a);}
        else{info.append(p);}
        show(status,"Confirma a instalação desta versão? A Central será reiniciada.");
        install.hidden=false;install.disabled=!state.available_on_windows;
      }catch(e){if(current())show(status,e.message,"warn");}
      finally{finish();}
    });
    async function poll(){
      if(!current()){running=false;return;}
      try{
        const v=await api(path+"/state");renderState(status,v.status);
        if(v.status?.phase==="failed"||v.status?.phase==="success"){
          running=false;check.disabled=!state.configured;return;
        }
        if(v.status?.phase==="handoff"||v.status?.phase==="preflight"||v.status?.phase==="restarting")show(status,(v.status.message||"Reiniciando")+" A nova janela será aberta automaticamente.");
      }catch(e){
        // A disconnect is expected when the old server ends. Do not assert success.
        show(status,"Central reiniciando. Aguarda a abertura automática; se não abrir, inicia novamente pelo atalho do PatyHub.");
      }
      if(current())setTimeout(poll,1200);else running=false;
    }
    install.addEventListener("click",async()=>{
      if(!pending||running)return;
      running=true;install.hidden=true;check.disabled=true;show(status,"Preparando a atualização...");
      try{await api(path+"/install","POST",{challenge:pending.challenge,commit:pending.commit,version:pending.target});poll();}
      catch(e){running=false;if(current()){show(status,e.message,"warn");check.disabled=false;install.hidden=false;}}
    });
    if(state.active){running=true;check.disabled=true;poll();}
  }
  window.openGitHubUpdate=openUpdate;
})();
