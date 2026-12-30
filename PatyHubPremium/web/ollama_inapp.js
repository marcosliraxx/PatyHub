"use strict";
// Preparação local, isolada dos provedores externos.
let ollamaJobId=null,ollamaStarting=false,ollamaPollGeneration=0,ollamaAllowInstall=false;
function ollamaSetupPanel(){
  return panel("Ollama local","Modelos no próprio computador, sem chave de API.",
    '<p class="small muted">A Central aproveita os modelos já instalados. Se não houver modelo de texto compatível, pode baixar qwen3.5:2b (até cerca de 3,1 GB), com sua autorização.</p>',
    button(ollamaJobId?"Acompanhar preparação":"Preparar Ollama","download","ollama-open","primary compact"),"panel-gap");
}
function ollamaStatusText(state){
  const map={
    ready:state.configured?"Modelo local encontrado. A configuração existente será verificada.":"Modelo local encontrado; falta confirmar a conexão e registrar o provedor.",
    needs_model:"Ollama está respondendo, mas não encontrou um modelo de texto compatível.",
    offline:"Ollama não está respondendo no endereço local. A preparação poderá tentar iniciar o aplicativo já instalado.",
    not_installed:"Ollama não foi encontrado neste computador."
  };return map[state.state]||"Não foi possível confirmar o estado do serviço local.";
}
function ollamaSetView(html,epoch){
  const box=$("#ollamaPreparation");if(!modal.open||modalEpoch!==epoch||!box)return false;
  box.innerHTML=html;return true;
}
function ollamaJobView(job,epoch){
  const running=job.status==="running",success=job.status==="success",cancelled=job.status==="cancelled";
  const phase=String(job.message||job.phase||""),cancelling=running&&/^cancelando/i.test(phase);
  const progress=typeof job.progress==="number"&&Number.isFinite(job.progress)?Math.max(0,Math.min(100,job.progress)):null;
  const title=running?"Preparação em andamento":success?"Modelo local testado e registrado":cancelled?"Preparação cancelada":"Preparação não concluída";
  let html='<div class="wizard-state '+(success?"good":running?"working":"warn")+'" role="status" aria-live="polite"><strong>'+esc(title)+'</strong><p>'+esc(phase)+'</p>'+
    (running?(progress!==null?'<progress max="100" value="'+esc(progress)+'" aria-label="Progresso da preparação">'+esc(Math.floor(progress))+'%</progress><span class="small"> '+esc(Math.floor(progress))+'%</span>':'<progress aria-label="Preparação sem percentual informado"></progress>'):'')+
    (job.model?'<p class="small">Modelo: '+esc(job.model)+'</p>':'')+(job.error?'<p>'+esc(job.error)+'</p>':'')+'</div>';
  if(running)html+='<div class="buttonset">'+button(cancelling?"Cancelando…":"Cancelar preparação","stop","ollama-cancel","secondary compact","",cancelling)+'</div><p class="small muted">Você pode fechar esta tela e acompanhar a preparação em Provedores; o cancelamento é separado.</p>';
  else if(!success)html+='<div class="buttonset">'+button("Consultar novamente","refresh","ollama-open","secondary compact")+'</div>';
  return ollamaSetView(html,epoch);
}
async function ollamaPoll(jobId,epoch){
  const generation=++ollamaPollGeneration;
  let errors=0;
  while(ollamaJobId===jobId&&modal.open&&modalEpoch===epoch&&generation===ollamaPollGeneration){
    let job;
    try{job=await timedPost("/api/ollama/job",{job_id:jobId},10000);if(job.id!==jobId||!["running","success","failed","cancelled"].includes(job.status))throw Error("Estado de preparação não confirmado.");errors=0;}
    catch(e){if(!modal.open||modalEpoch!==epoch||generation!==ollamaPollGeneration)return;
      if(++errors<3){await sleep(1000);continue;}
      ollamaSetView(note("Não foi possível acompanhar a preparação. Ela pode ainda estar em andamento; consulte novamente antes de iniciar outra.",true)+'<div class="buttonset">'+button("Retomar acompanhamento","refresh","ollama-open","secondary compact")+button("Solicitar cancelamento","stop","ollama-cancel","secondary compact")+'</div>',epoch);return;
    }
    if(!modal.open||modalEpoch!==epoch||generation!==ollamaPollGeneration)return;
    ollamaJobView(job,epoch);
    if(job.status!=="running"){
      ollamaJobId=null;
      if(job.status==="success")await refresh(true);
      return;
    }
    await sleep(900);
  }
}
async function showOllamaPreparation(){
  ollamaAllowInstall=false;
  modalOpen("Preparar Ollama local",'<div id="ollamaPreparation"><p class="small muted">Consultando o serviço local…</p></div>',null,"","MODELOS LOCAIS");
  const epoch=modalEpoch;
  modalCleanup=()=>{ollamaPollGeneration++;};
  if(ollamaJobId){ollamaPoll(ollamaJobId,epoch);return;}
  try{
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),12000);
    let state;try{state=await api("/api/ollama/status","GET",undefined,controller.signal);}finally{clearTimeout(timer);}
    if(!modal.open||modalEpoch!==epoch)return;
    if(state.active_job_id){ollamaJobId=state.active_job_id;ollamaPoll(ollamaJobId,epoch);return;}
    const notInstalled=state.state==="not_installed",available=["ready","needs_model","offline"].includes(state.state);
    const models=safeData(state.models);
    const model=String(state.model||"qwen3.5:2b");
    let html=note(ollamaStatusText(state),state.state!=="ready");
    if(models.length)html+='<div class="small muted">Modelos locais encontrados: '+models.slice(0,12).map(m=>esc(m.id)).join(", ")+'</div>';
    if(notInstalled){
      if(state.can_install===true){
        ollamaAllowInstall=true;
        html+='<p class="small muted">O PatyHub baixará e verificará a assinatura do instalador oficial (até '+esc(state.install_max_gb||4)+' GB) e preparará somente o modelo leve <strong>'+esc(model)+'</strong> (cerca de '+esc(state.approx_gb||3.1)+' GB), caso necessário. Reserve pelo menos '+esc(state.install_min_free_gb||10)+' GB. A instalação é no teu perfil Windows, sem chave de API.</p><div class="buttonset">'+button("Autorizar, instalar e preparar","download","ollama-start","primary compact","",ollamaStarting)+'</div>';
      }
      html+='<a class="wizard-key-link" href="https://ollama.com/download/windows" target="_blank" rel="noopener noreferrer">'+ico("download")+'<span>Instalador oficial (alternativa manual)</span>'+ico("arrow")+'</a><div class="buttonset">'+button("Já instalei, consultar","refresh","ollama-open","secondary compact")+'</div>';
    }
    else if(available){
      html+='<p class="small muted">Ao clicar em Preparar, você autoriza iniciar o Ollama instalado, reutilizar modelo local disponível ou baixar somente <strong>'+esc(model)+'</strong> (cerca de '+esc(state.approx_gb||3.1)+' GB) se não houver modelo compatível. O download pode levar até 30 minutos. A Central testa a resposta local antes de registrar o provedor.</p><div class="buttonset">'+button("Preparar e testar","download","ollama-start","primary compact","",ollamaStarting)+button("Consultar novamente","refresh","ollama-open","secondary compact")+'</div>';
    }else html+='<div class="buttonset">'+button("Consultar novamente","refresh","ollama-open","secondary compact")+'</div>';
    if(Array.isArray(state.compatible_models)&&state.compatible_models.length){
      html+='<section class="drawer-section"><h3>Modelo da conversa</h3><label class="field"><span>Escolher um modelo instalado</span><select id="ollamaModelChoice"><option value="">Automático (recomendado)</option>'+state.compatible_models.map(m=>'<option value="'+esc(m.id)+'"'+(m.id===state.preferred_model?" selected":"")+'>'+esc(m.id===state.quality_model?m.id+" · mais qualidade":m.id)+'</option>').join("")+((state.state==="ready"&&state.quality_model&&!state.compatible_models.some(m=>m.id===state.quality_model))?'<option value="'+esc(state.quality_model)+'" data-download="1">Qwen 4B · baixar '+esc(state.quality_gb||4)+' GB</option>':'')+'</select></label><p class="small muted">Modelo atual: '+esc(state.selected_model||"Aguardando preparação")+'. O Qwen 4B oferece uma opção de maior capacidade, mas pode consumir mais memória e demorar mais. Seleciona e aperta Preparar e testar para baixar; podes voltar ao 2B a qualquer momento.</p></section>';
    } 
    ollamaSetView(html,epoch);
  }catch(e){
    ollamaSetView(note("Não foi possível consultar o Ollama: "+e.message,true)+button("Consultar novamente","refresh","ollama-open","secondary compact"),epoch);
  }
}
async function startOllamaPreparation(){
  if(ollamaStarting||ollamaJobId)return;
  const epoch=modalEpoch;const choice=$("#ollamaModelChoice"),model=choice?.value||"",quality=choice?.selectedOptions?.[0]?.dataset.download==="1";ollamaStarting=true;
  ollamaSetView(note("Iniciando preparação autorizada…"),epoch);
  try{
    const result=await timedPost("/api/ollama/start",{approve:true,approve_install:ollamaAllowInstall,...(model?{model}: {}),...(quality?{approve_quality:true}:{})},10000);
    if(!result.job_id)throw Error("A Central não retornou um trabalho de preparação.");
    ollamaJobId=result.job_id;
    if(modal.open&&modalEpoch===epoch)ollamaPoll(ollamaJobId,epoch);
  }catch(e){
    ollamaSetView(note("Não foi possível iniciar: "+e.message+" Consulte o estado antes de tentar novamente.",true)+button("Consultar novamente","refresh","ollama-open","secondary compact"),epoch);
  }finally{ollamaStarting=false;}
}
async function cancelOllamaPreparation(){
  const id=ollamaJobId;if(!id)return;
  const epoch=modalEpoch;++ollamaPollGeneration;
  ollamaSetView(note("Solicitando cancelamento…"),epoch);
  try{
    const result=await timedPost("/api/ollama/cancel",{job_id:id},10000);
    if(result.id!==id||!["running","success","failed","cancelled"].includes(result.status))throw Error("Estado de preparação não confirmado.");
    if(result.status!=="running"){ollamaJobId=null;if(result.status==="success")await refresh(true);}
    if(modal.open&&modalEpoch===epoch){ollamaJobView(result,epoch);if(result.status==="running")ollamaPoll(id,epoch);}
  }catch(e){
    ollamaSetView(note("Não foi possível confirmar o cancelamento: "+e.message,true)+button("Retomar acompanhamento","refresh","ollama-open","secondary compact"),epoch);
  }
}
