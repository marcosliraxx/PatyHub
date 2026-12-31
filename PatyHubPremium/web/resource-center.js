"use strict";
(() => {
  // Preparation is always opt-in. Closing a drawer only hides it; the jobs
  // live in the local server and their status remains visible in the footer.
  let root=null,context=null,timer=null,loading=false,checking=false,latest=null,current=null,sending=false,verifiedAt=null;
  let terminalKey="",terminalUntil=0,footerSignature="",bodySignature="",connectionLost=false,progressSerial=0,refreshAfterCheck=false;
  const observed=new Set();
  const h=x=>String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const gib=n=>Number.isFinite(n)?(n/1073741824).toLocaleString("pt-BR",{maximumFractionDigits:1})+" GB":"Não identificado";
  const size=n=>Number.isFinite(n)&&n>0?"~"+n.toLocaleString("pt-BR")+" MB":"tamanho variável";
  const mb=n=>(n/1048576).toLocaleString("pt-BR",{maximumFractionDigits:1})+" MiB";
  const states={ready:"Pronto",not_prepared:"Não instalado",unsupported:"Não compatível",insufficient_resources:"Recursos insuficientes",offline:"Serviço offline",not_installed:"Não instalado",needs_model:"Falta o modelo",unavailable:"Indisponível",needs_configuration:"Falta configurar",verification_failed:"Falha no teste",needs_attention:"Requer revisão"};
  const titles={"ollama":"IA local","faster-whisper":"Microfone local","kokoro":"Voz neural","vision":"Visão local"};
  const icons={"ollama":"IA","faster-whisper":"MIC","kokoro":"VOZ","vision":"VISÃO"};
  const phases={checking:"Verificando",creating:"Preparando ambiente",resolving:"Consultando dependências",downloading:"Baixando",installing:"Instalando",model:"Baixando modelo",testing:"Testando",verifying:"Testando",starting:"Iniciando",running:"Preparando"};
  const outcomes={success:"Concluído",failed:"Falhou",cancelled:"Cancelado"};
  const isRunning=job=>["running","pending"].includes(job?.status);
  const busy=()=>sending||Boolean(current?.busy||isRunning(current?.job));
  const measured=job=>typeof job?.progress==="number"&&Number.isFinite(job.progress)&&job.progress>=0&&job.progress<=100;
  const progressScope=job=>job?.progress_scope||(job?.resource_id==="ollama"&&/camada/i.test(job?.message||"")?"camada do modelo":job?.resource_id==="ollama"&&/instalador/i.test(job?.message||"")?"instalador":null);
  function progressDetail(job){
    if(!measured(job))return "";
    const scope=progressScope(job),pct=Math.floor(job.progress)+"%";
    return (scope?scope+" · ":"")+pct+(Number.isFinite(job.downloaded_bytes)&&Number.isFinite(job.total_bytes)&&job.total_bytes>0?" · "+mb(job.downloaded_bytes)+" / "+mb(job.total_bytes):"");
  }
  function jobTitle(job){return titles[job?.resource_id]||"Recurso local";}
  const jobKey=j=>(j?.source||"resources")+":"+j?.id;
  function observe(j){if(!j?.id)return;observed.add(jobKey(j));if(observed.size>24)observed.delete(observed.values().next().value);}
  function progressBar(job){return '<progress max="100"'+(measured(job)?' value="'+h(job.progress)+'"':'')+' aria-label="'+h(measured(job)?"Progresso: "+progressDetail(job):"Etapa em andamento, duração não mensurada")+'"></progress>';}
  function jobMarkup(){
    const job=current?.job;if(!job&&!current?.installer_wait)return "";
    if(current?.installer_wait&&!isRunning(job))return '<section class="resource-job-box" role="status"><div><strong>IA local · instalação do Windows</strong><p>Aguarde o instalador terminar. Não inicie outra preparação.</p></div>'+progressBar(null)+'</section>';
    const running=isRunning(job),label=running?(phases[job.phase]||"Preparando"):(outcomes[job.status]||job.status);
    return '<section class="resource-job-box '+(job.status==="failed"?"resource-job-failed":"")+'"><div role="status"><strong>'+h(jobTitle(job))+' · '+h(label)+'</strong><p>'+h(job.message||label)+'</p>'+(job.error&&job.error!==job.message?'<p class="resource-error">'+h(job.error)+'</p>':'')+(running&&measured(job)?'<p class="resource-prog-detail">'+h(progressDetail(job))+'</p>':'')+'</div>'+(running?progressBar(job)+'<button type="button" class="secondary compact" data-resource-cancel="'+h(job.id)+'" data-resource-source="'+h(job.source||"resources")+'"'+(sending?' disabled':'')+'>Cancelar</button>':'')+'</section>';
  }
  function card(r){
    const ready=r.state==="ready",disabled=busy()?" disabled":"",repair=r.state==="verification_failed"&&r.can_repair===true;
    const extra=r.id==="vision"?"Prepara imagens no computador. Analisar uma janela ainda exige tua confirmação e uma IA compatível.":r.id==="faster-whisper"?"Transforma tua fala em texto, sem enviar áudio à internet.":r.id==="kokoro"?"Gera respostas faladas com vozes brasileiras Dora, Alex e Santa, sem leitor do navegador.":(Array.isArray(r.models)&&r.models.length?"Modelo disponível: "+r.models.map(m=>typeof m==="string"?m:m?.id||m?.name||"modelo").slice(0,5).join(", "):"Mantém a IA de conversa no teu computador.");
    let action="";
    if(ready)action='';
    else if(repair)action='<button type="button" class="primary compact" data-resource-start="'+h(r.id)+'" data-resource-mode="repair"'+disabled+' title="Repete o teste local. Não baixa nem remove arquivos.">Reparar</button>';
    else if(r.can_install===true&&r.state!=="needs_attention"&&r.state!=="verification_failed"){
      const label=["needs_configuration","offline"].includes(r.state)?"Ativar · "+size(r.approx_mb):"Baixar · "+size(r.approx_mb);
      action='<button type="button" class="primary compact" data-resource-start="'+h(r.id)+'" data-resource-mode="prepare"'+disabled+'>'+h(label)+'</button>';
    }
    const tipID="resource-info-"+r.id;
    const info=extra+(r.state==="needs_attention"?" Há arquivos parciais ou inválidos. Nenhum arquivo será removido automaticamente.":"")+(!ready&&Number.isFinite(r.min_disk_bytes)?" Espaço livre necessário: "+gib(r.min_disk_bytes)+".":"")+(repair?" Reparo: repete o teste local sem baixar nem remover arquivos.":r.id==="ollama"&&!ready?" A instalação oficial será baixada somente se necessária; o tamanho estimado refere-se ao modelo.":"");
    const installed=typeof r.installed==="boolean"?r.installed?"Instalado":r.state==="verification_failed"||r.state==="needs_attention"?"Verificação pendente":"Não instalado":ready?"Instalação verificada":"Instalação não confirmada";
    const model=r.id==="ollama"&&r.selected_model?String(r.selected_model):"";
    return '<article class="resource-card"><div class="resource-identity"><span class="resource-icon" aria-hidden="true">'+h(icons[r.id]||"MÓDULO")+'</span><div class="resource-name"><div class="resource-card-name"><h2>'+h(r.id==="faster-whisper"?"Microfone local":r.title)+'</h2><span class="resource-info"><button type="button" class="resource-info-button" aria-label="Sobre '+h(r.title)+'" aria-describedby="'+h(tipID)+'">i</button><span class="resource-tip" role="tooltip" id="'+h(tipID)+'">'+h(info)+'</span></span></div><small class="resource-meta">'+h(model?installed+" · "+model:installed)+'</small></div></div><span class="resource-state '+(ready?'good':repair||r.state==="needs_attention"?'warn':'')+'">'+h(states[r.state]||r.state||"Verificando")+'</span><div class="resource-actions">'+(action||'<span class="resource-no-action" aria-label="Nenhuma ação necessária">—</span>')+'</div></article>';
  }
  function paintFooter(){
    const footer=document.getElementById("patyResourceProgress");if(!footer)return;
    const j=current?.job, running=isRunning(j),waiting=current?.installer_wait&&!running;
    if(running)observe(j);
    if(j&&!running&&outcomes[j.status]){
      const key=jobKey(j)+":"+j.status;
      if(key!==terminalKey){terminalKey=key;terminalUntil=observed.has(jobKey(j))?Date.now()+(j.status==="failed"?16000:9000):0;}
    }
    let html="";
    if(running||waiting||(j&&Date.now()<terminalUntil&&outcomes[j.status])){
      const label=waiting?"IA local · instalação do Windows":jobTitle(j)+" · "+(running?(phases[j.phase]||"Preparando"):outcomes[j.status]);
      const full=connectionLost?"Conexão perdida; último estado conhecido. "+(j?.message||label):j?.message||label;
      const pct=running?progressDetail(j):"";
      html='<button type="button" class="resource-footer-button '+(j?.status==="failed"?"is-failed":"")+'" data-resource-footer-open title="'+h(full+(pct?" — "+pct:""))+'" aria-label="'+h(label+(pct?" — "+pct:"")+'. Abrir recursos')+'"><span class="resource-footer-text" role="status">'+h(connectionLost?"Último estado · "+label:label)+(pct?' <span class="resource-footer-pct">'+h((progressScope(j)?progressScope(j)+" · ":"")+Math.floor(j.progress)+"%")+'</span>':'')+'</span>'+(running||waiting?progressBar(j):'')+'</button>';
    }
    if(footerSignature!==html||(!footer.firstElementChild&&html)){footer.innerHTML=html;footerSignature=html;}
    footer.hidden=!html;
  }
  function draw(){
    paintFooter();if(!root)return;
    const jobSlot=root.querySelector(".resource-job"),jobHtml=jobMarkup();
    if(jobSlot&&jobSlot.dataset.html!==jobHtml){jobSlot.innerHTML=jobHtml;jobSlot.dataset.html=jobHtml;}
    const verify=root.querySelector("[data-resource-refresh]");if(verify){verify.disabled=checking;verify.textContent=checking?"Verificando…":"Verificar";}
    if(!latest)return;
    const m=latest.hardware||{},html=(latest.resources||[]).map(card).join(""),hardwareHtml=['<div><small>Processador</small><strong>'+h(m.cpu||m.architecture||"Não identificado")+'</strong><span>'+h(m.cpu_count||"—")+' núcleos</span></div>','<div><small>Memória</small><strong>'+h(gib(m.ram_available_bytes))+' livres</strong></div>','<div><small>Armazenamento</small><strong>'+h(gib(m.disk_free_bytes))+' livres</strong></div>'].join("");
    const hw=root.querySelector(".resource-hardware");if(hw&&hw.dataset.html!==hardwareHtml){hw.innerHTML=hardwareHtml;hw.dataset.html=hardwareHtml;}
    const grid=root.querySelector(".resource-grid");
    if(grid&&bodySignature!==html){
      const focused=document.activeElement?.getAttribute("data-resource-start");grid.innerHTML=html;bodySignature=html;
      if(focused){for(const el of grid.querySelectorAll("[data-resource-start]"))if(el.dataset.resourceStart===focused&&!el.disabled){el.focus({preventScroll:true});break;}}
    }
    const summary=root.querySelector(".resource-check-result");if(summary&&verifiedAt){const count=(latest.resources||[]).filter(r=>r.state==="ready").length,total=(latest.resources||[]).length;
      summary.textContent=count+"/"+total+" prontos · "+verifiedAt;summary.title="Nenhum download foi iniciado pela verificação.";
    }
  }
  async function checkResources(manual=false){
    if(!context)return;if(checking){refreshAfterCheck=true;return;}checking=true;const before=progressSerial;draw();
    try{const state=await context.api("/api/resources/status");latest=state;if(before===progressSerial&&!sending){current=mergeProgress(state);progressSerial++;}connectionLost=false;verifiedAt=new Date().toLocaleTimeString("pt-BR",{hour:"2-digit",minute:"2-digit",second:"2-digit"});if(root)root.querySelector(".resource-error-slot").textContent="";if(manual)context.toast("Verificação concluída. Nenhum download foi iniciado.");}
    catch(e){if(root)root.querySelector(".resource-error-slot").textContent=e.message;if(manual)context.toast(e.message,true);}
    finally{checking=false;draw();if(refreshAfterCheck){refreshAfterCheck=false;if(root)void checkResources();}}
  }
  function mergeProgress(state){
    const prior=current?.job;
    // A direct Ollama operation can finish after an earlier Resource Center
    // operation. Keep the actual Ollama receipt instead of the stale prior job.
    if(!isRunning(state?.job)&&prior?.source==="ollama"&&state?.ollama_job?.id===prior.id)return {...state,job:state.ollama_job};
    return state;
  }
  async function pollProgress(){
    if(!context||loading)return;loading=true;
    try{
      const prior=current?.job, serial=progressSerial;
      const state=mergeProgress(await context.api("/api/resources/progress"));
      if(serial!==progressSerial)return;
      const ended=prior&&isRunning(prior)&&(!isRunning(state?.job)||prior.id!==state.job.id);
      current=state;progressSerial++;connectionLost=false;
      draw();if(ended){const j=current?.job;if(j&&j.id===prior.id&&outcomes[j.status])context.toast(jobTitle(j)+" · "+outcomes[j.status]+(j.status==="failed"?": "+(j.error||j.message||""):""),j.status==="failed");if(root)await checkResources();}
    }catch(e){connectionLost=true;paintFooter();}
    finally{loading=false;}
  }
  async function getProgress(){
    if(!context)throw new Error("Recursos locais indisponíveis.");
    return context.api("/api/resources/progress");
  }
  async function status(id){
    if(!context)throw new Error("Recursos locais indisponíveis.");
    const state=await context.api("/api/resources/status"),row=state.resources?.find(r=>r.id===id);
    if(!row)throw new Error("Recurso desconhecido.");
    return {...row,job:state.job?.resource_id===id?state.job:null,busy:Boolean(state.busy)};
  }
  // Only call from a deliberate, labeled user action. No hidden setup, no
  // automatic resource download from mount/status/monitor.
  async function startResource(id,mode="prepare"){
    if(!context)throw new Error("Recursos locais indisponíveis.");
    if(sending)throw new Error("Já existe uma preparação em andamento.");
    sending=true;draw();
    try{
      const row=await status(id);
      if(row.state==="ready"&&mode==="prepare"){if(root)await checkResources();return {resource_id:id,status:"success",already_ready:true};}
      if(row.job&&isRunning(row.job)&&mode==="prepare"){current={job:row.job,busy:true};progressSerial++;observe(current.job);return row.job;}
      if(row.busy)throw new Error("Já existe uma preparação em andamento.");
      if(mode==="repair"?row.can_repair!==true:row.can_install!==true||["needs_attention","verification_failed"].includes(row.state))throw new Error("Este recurso não está disponível para "+(mode==="repair"?"reparo":"download")+".");
      const job=await context.api("/api/resources/start","POST",{id,action:mode,approve:true,approve_install:mode==="prepare"&&id==="ollama"});
      if(job?.job_id||job?.id){current={job:{...job,id:job.id||job.job_id,resource_id:id,source:"resources"},busy:isRunning(job)};progressSerial++;observe(current.job);}
      context.toast(mode==="repair"?"Reparo iniciado.":"Download iniciado. Acompanha no rodapé.");
      if(!isRunning(job)&&root)await checkResources();
      return job;
    }finally{sending=false;draw();void pollProgress();}
  }
  function download(id){return startResource(id,"prepare");}
  function monitor(ctx){
    if(ctx?.api)context=ctx;if(!context)return;
    const footer=document.getElementById("patyResourceProgress");
    if(footer&&!footer.dataset.resourceBound){footer.dataset.resourceBound="1";footer.addEventListener("click",e=>{if(e.target.closest("[data-resource-footer-open]"))context?.navigate?.("resources");});}
    if(timer)return;
    pollProgress();timer=setInterval(pollProgress,2200);
  }
  function mount(el,ctx){
    monitor(ctx);if(root===el&&el.querySelector(".resources-page"))return;
    deactivate();root=el;bodySignature="";
    el.innerHTML='<div class="resources-page"><header class="resource-header"><h1 class="sr-only">Recursos locais</h1><div class="resource-check-result" role="status"></div><button type="button" data-resource-refresh class="secondary compact" title="Verifica os recursos instalados, sem iniciar downloads.">Verificar</button></header><p class="resource-error resource-error-slot" role="alert"></p><div class="resource-job"></div><section class="resource-grid" aria-label="Recursos instaláveis"><p>Consultando recursos…</p></section><details class="resource-diagnostics"><summary>Diagnóstico do computador</summary><section class="resource-hardware" aria-label="Compatibilidade do computador"><p>Consultando o computador…</p></section></details></div>';
    el.addEventListener("click",click);draw();checkResources();
  }
  async function click(e){
    const b=e.target.closest("button");if(!b||!root?.contains(b))return;
    if(b.hasAttribute("data-resource-refresh")){await checkResources(true);return;}
    if(b.dataset.resourceStart&&!busy()){
      try{await startResource(b.dataset.resourceStart,b.dataset.resourceMode||"prepare");}
      catch(e){context.toast(e.message,true);if(root)root.querySelector(".resource-error-slot").textContent=e.message;}
      return;
    }
    if(b.dataset.resourceCancel&&!sending){sending=true;draw();try{const source=b.dataset.resourceSource;await context.api(source==="ollama"?"/api/ollama/cancel":"/api/resources/cancel","POST",{job_id:b.dataset.resourceCancel});context.toast("Cancelamento solicitado.");}catch(e){context.toast(e.message,true);}finally{sending=false;await pollProgress();draw();}}
  }
  function deactivate(){root?.removeEventListener("click",click);root=null;bodySignature="";}
  window.PatyResources={mount,deactivate,monitor,download,repair:id=>startResource(id,"repair"),status,getProgress};
  // The host's deferred app.js exposes these authenticated functions; if the
  // host also initializes monitor() explicitly, it is idempotent.
  if(typeof api==="function"&&typeof toast==="function"&&typeof navigate==="function")monitor({api,toast,navigate});
  window.addEventListener?.("pagehide",()=>{clearInterval(timer);timer=null;});
})();
