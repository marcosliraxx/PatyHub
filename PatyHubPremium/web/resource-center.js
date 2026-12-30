"use strict";
(() => {
  // Installation is always local and opt-in. Never infer permission from a chat.
  let root=null, context=null,timer=null,loading=false,generation=0,latest=null,sending=false;
  const h=x=>String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const gib=n=>Number.isFinite(n)?(n/1073741824).toLocaleString("pt-BR",{maximumFractionDigits:1})+" GB":"Não identificado";
  const size=n=>Number.isFinite(n)&&n>0?n.toLocaleString("pt-BR")+" MB estimados":"Tamanho variável";
  const states={ready:"Preparado",not_prepared:"Disponível",unsupported:"Não compatível",insufficient_resources:"Recursos insuficientes",offline:"Serviço offline",not_installed:"Não instalado",needs_model:"Falta o modelo",unavailable:"Indisponível",needs_configuration:"Falta configurar a conta",verification_failed:"Verificação falhou"};
  const icons={"ollama":"IA","faster-whisper":"MIC","kokoro":"VOZ","vision":"VISÃO"};
  const phase={running:"Preparando",success:"Concluído",failed:"Falhou",cancelled:"Cancelado"};
  function active(){return latest?.job?.status==="running";}
  function card(r){
    let ready=r.state==="ready",install=r.can_install===true&&!active()&&!sending;
    let extra=r.id==="vision"?"Biblioteca opcional de imagens. A interpretação de tela pede confirmação separada e um modelo visual compatível.":r.id==="faster-whisper"?"Reconhece a fala em português no próprio computador.":r.id==="kokoro"?"Converte as respostas em voz neural brasileira feminina, sem leitor do navegador e sem serviços externos.":(Array.isArray(r.models)&&r.models.length?"Modelos detectados: "+r.models.map(m=>typeof m==="string"?m:m?.name||"modelo").slice(0,5).join(", "):"Usa o Ollama para manter a IA no computador.");
    return '<article class="resource-card"><div class="resource-card-head"><span class="resource-icon">'+h(icons[r.id]||"MÓDULO")+'</span><span class="badge '+(ready?'good':r.can_install?'':'warn')+'">'+h(states[r.state]||r.state||"Verificando")+'</span></div><h2>'+h(r.title)+'</h2><p>'+h(r.description)+'</p><p class="resource-detail">'+h(extra)+'</p><div class="resource-meta">'+h(size(r.approx_mb))+' · '+h(gib(r.min_disk_bytes))+' livres</div><div class="resource-actions">'+(r.can_install?'<button type="button" class="primary compact" data-resource-start="'+h(r.id)+'"'+(install?'':' disabled')+'>'+(ready?'Verificar / reparar':'Preparar recurso')+'</button>':'')+(r.id==="ollama"?'<button type="button" class="secondary compact" data-resource-nav="providers">Provedores</button>':'')+(ready&&r.id!=="ollama"?'<button type="button" class="secondary compact" data-resource-nav="chat">Usar na conversa</button>':'')+'</div></article>';
  }
  function draw(){
    if(!root||!latest)return;
    let m=latest.hardware||{}, job=latest.job, focused=document.activeElement?.getAttribute("data-resource-start");
    root.querySelector(".resource-hardware").innerHTML=['<div><small>Processador</small><strong>'+h(m.cpu||m.architecture||"Não identificado")+'</strong><span>'+h(m.cpu_count||"—")+' núcleos lógicos</span></div>','<div><small>Memória</small><strong>'+h(gib(m.ram_available_bytes))+' livres</strong><span>'+h(gib(m.ram_bytes))+' total</span></div>','<div><small>Armazenamento</small><strong>'+h(gib(m.disk_free_bytes))+' livres</strong><span>Para recursos locais</span></div>'].join("");
    root.querySelector(".resource-grid").innerHTML=(latest.resources||[]).map(card).join("");
    root.querySelector(".resource-job").innerHTML=job?'<section class="resource-job-box" role="status"><div><strong>'+h(phase[job.status]||job.status)+'</strong><p>'+h(job.message||job.phase||"")+'</p>'+(job.error?'<p class="resource-error">'+h(job.error)+'</p>':'')+'</div>'+(Number.isFinite(job.progress)?'<progress max="100" value="'+Math.min(100,Math.max(0,job.progress))+'"></progress>':job.status==="running"?'<progress max="100"></progress>':'')+(job.status==="running"?'<button type="button" class="secondary compact" data-resource-cancel="'+h(job.id)+'">Cancelar</button>':'')+'</section>':"";
    if(focused){for(const el of root.querySelectorAll("[data-resource-start]"))if(el.dataset.resourceStart===focused&&!el.disabled){el.focus({preventScroll:true});break;}}
  }
  async function poll(){
    if(!root||loading)return;
    const g=generation;loading=true;
    try{const state=await context.api("/api/resources/status");if(g!==generation||!root)return;latest=state;root.querySelector(".resource-error-slot").textContent="";draw();}
    catch(e){if(g===generation&&root)root.querySelector(".resource-error-slot").textContent=e.message;}
    finally{loading=false;}
  }
  function confirmInstall(r){
    const dlg=document.createElement("dialog");dlg.className="resource-confirm";dlg.innerHTML='<div class="resource-dialog-inner"><h2>Preparar '+h(r.title)+'?</h2><p>'+h(r.description)+'</p><p>O download usa a internet e espaço em disco. A preparação é feita neste computador, sem enviar arquivos pessoais.</p>'+(r.id==="ollama"?'<p>Se o Ollama estiver ausente, será baixado o instalador oficial. O download do modelo pode consumir mais de 1 GB.</p>':'<p>As dependências são instaladas separadamente. Nada será ativado sem tua decisão.</p>')+'<div class="resource-actions"><button type="button" class="secondary" data-no>Cancelar</button><button type="button" class="primary" data-yes>Confirmar e baixar</button></div></div>';
    document.body.append(dlg);
    const finish=()=>{dlg.close();dlg.remove();};
    dlg.querySelector("[data-no]").onclick=finish;dlg.addEventListener("cancel",e=>{e.preventDefault();finish();});dlg.querySelector("[data-yes]").onclick=async()=>{finish();sending=true;draw();try{await context.api("/api/resources/start","POST",{id:r.id,approve:true,approve_install:r.id==="ollama"});context.toast("Preparação iniciada.");}catch(e){context.toast(e.message,true);}finally{sending=false;await poll();draw();}};dlg.showModal();
  }
  function mount(el,ctx){
    if(root===el&&el.querySelector(".resources-page"))return;
    deactivate();root=el;context=ctx;
    el.innerHTML='<div class="resources-page"><header class="resource-header"><div><span class="eyebrow">PATYHUB · EXPANSÃO</span><h1>Central de Recursos</h1><p class="muted">Expande a Paty no teu ritmo. Instala somente o que precisa, sem perder a Central que já funciona.</p></div><button type="button" data-resource-refresh class="secondary compact">Verificar</button></header><section class="resource-hardware" aria-label="Compatibilidade do computador"><p>Verificando o computador…</p></section><p class="resource-error resource-error-slot" role="alert"></p><div class="resource-job" aria-live="polite"></div><section class="resource-grid" aria-label="Recursos instaláveis"><p>Carregando recursos…</p></section><section class="panel resource-builtins"><h2>Já disponíveis na Central</h2><p>Conversa online, memória, missões, ferramentas e modo operador autorizado não precisam de um novo download.</p><button type="button" class="secondary compact" data-resource-nav="chat">Abrir conversa</button></section></div>';
    el.addEventListener("click", click);poll();timer=setInterval(poll,2500);
  }
  async function click(e){
    const b=e.target.closest("button");if(!b||!root?.contains(b))return;
    if(b.hasAttribute("data-resource-refresh")){await poll();return;}
    if(b.dataset.resourceNav){context.navigate(b.dataset.resourceNav);return;}
    if(b.dataset.resourceStart){const r=latest?.resources?.find(x=>x.id===b.dataset.resourceStart);if(r?.can_install&&!active()&&!sending)confirmInstall(r);return;}
    if(b.dataset.resourceCancel){b.disabled=true;try{await context.api("/api/resources/cancel","POST",{job_id:b.dataset.resourceCancel});context.toast("Cancelamento solicitado.");}catch(e){context.toast(e.message,true);}finally{await poll();}}
  }
  function deactivate(){generation++;clearInterval(timer);timer=null;root?.removeEventListener("click",click);root=null;latest=null;}
  window.PatyResources={mount,deactivate};
})();
