/* One-shot screen interpretation. The browser/OS picker is always user initiated.
 * Media tracks stop before review; no image leaves the browser until approved. */
(() => {
  "use strict";
  let dialog, canvas, preview, banner, routeSelect, routeInfo, question, approved, cloudApproved, cloudRow, reviewSteps, routeMissing, captureSection, reviewApproval, routeCard, refreshRoutes;
  let captureBtn, analyzeBtn, cancelBtn, result, captureLabel;
  let routes=[],routesReady=false,routesLoading=false,routeGeneration=0,limits={max_bytes:1000000,max_edge:1600,max_pixels:2000000};
  let selectedImage=false, stream=null, capturing=false, running=false, nonce=null, generation=0, controller=null;
  let dragStart=null;
  const el=(tag,text,cls)=>{const node=document.createElement(tag);if(text!=null)node.textContent=text;if(cls)node.className=cls;return node;};
  const put=(parent,...children)=>{parent.append(...children);return parent;};
  const isOpen=()=>Boolean(window.PatyOverlay?.isOpen?.("vision"));
  function button(text,fn,cls="secondary"){const b=el("button",text,cls);b.type="button";b.addEventListener("click",()=>Promise.resolve(fn()).catch(error=>{report(error.message||"Não foi possível concluir.",true);}));return b;}
  function check(text){const input=el("input");input.type="checkbox";return {input,row:put(el("label",null,"vision-check"),input,el("span",text))};}
  function report(text,error=false){banner.textContent=text||"";banner.className=text?(error?"neural-tool-status warn":"neural-tool-status"):"";banner.hidden=!text;}
  function stopTracks(media){if(media){for(const track of media.getTracks())track.stop();}if(stream===media)stream=null;}
  function wipe(){
    canvas.width=1;canvas.height=1;preview.hidden=true;captureLabel.textContent="";
    selectedImage=false;dragStart=null;resetApproval();result.replaceChildren();result.hidden=true;
  }
  function route(){return routes.find(p=>p.id===routeSelect.value);}
  function compatible(p){return !!p&&(!p.local||p.capability==="verified_vision")}
  function resetApproval(){approved.checked=false;cloudApproved.checked=false;sync();}
  function sync(){
    const p=route();cloudRow.hidden=!p||p.local;reviewApproval.hidden=!p||p.local;
    routeCard.hidden=routesReady&&routes.length===1&&compatible(p)&&p.local;refreshRoutes.hidden=routesReady&&compatible(p);
    const locked=running||capturing;refreshRoutes.disabled=routesLoading||locked;
    routeSelect.disabled=locked||routesLoading;question.disabled=locked;approved.disabled=locked||!selectedImage;
    cloudApproved.disabled=locked||!selectedImage;
    captureBtn.disabled=locked||!routesReady||!compatible(p)||!navigator.mediaDevices?.getDisplayMedia;
    captureSection.hidden=!routesReady||!compatible(p);routeMissing.hidden=!routesReady||compatible(p);reviewSteps.hidden=!selectedImage;
    analyzeBtn.disabled=locked||!routesReady||!selectedImage||!compatible(p)||!question.value.trim()||(!p.local&&(!approved.checked||!cloudApproved.checked));
    cancelBtn.disabled=!locked&&!selectedImage;
    window.PatyCompanion?.sync?.();
  }
  function describeRoute(){
    const p=route();routeInfo.replaceChildren();
    if(p){
      routeInfo.append(el("strong",p.local?(compatible(p)?"Ollama local · visão confirmada":"Ollama local · visão não confirmada"):"Destino não verificado como local"));
      if(!p.local)routeInfo.append(el("p",p.destination,"vision-destination"));
      routeInfo.append(el("p",p.local?(compatible(p)?"Modelo visual pronto.":p.capability_reason||"Escolha uma IA visual disponível."):"Esta imagem será enviada ao destino indicado, mediante autorização.","small muted"));
    }else routeInfo.append(el("p","Configure um provedor de IA na Central; escolher um modelo de texto não garante visão.","small muted"));
    resetApproval();
  }
  async function loadRoutes(){
    if(!isOpen()||capturing||running||routesLoading)return;
    const epoch=generation,query=++routeGeneration;routesLoading=true;routesReady=false;report("Verificando os destinos de interpretação…");resetApproval();
    try{
      const data=await api("/api/vision/routes");
      if(epoch!==generation||!isOpen())return;
      limits.max_bytes=data.max_bytes||limits.max_bytes;limits.max_edge=data.max_edge||limits.max_edge;limits.max_pixels=data.max_pixels||limits.max_pixels;
      const previous=routeSelect.value;
      routes=Array.isArray(data.providers)?data.providers:[];routesReady=true;
      routeSelect.replaceChildren();
      if(!routes.length){const option=el("option","Nenhum provedor configurado");option.value="";routeSelect.append(option);}
      for(const p of routes){
        const option=el("option",(p.local?"Local: ":"Externo: ")+p.name+" · "+p.model);
        option.value=p.id;routeSelect.append(option);
      }
      if(routes.some(p=>p.id===previous))routeSelect.value=previous;
      // There is no default cloud approval, even when a remote route is selected.
      describeRoute();if(!routes.length)report("Ainda não há um destino de IA configurado para interpretar imagens.",true);else if(!navigator.mediaDevices?.getDisplayMedia)report("Seleção de tela indisponível neste navegador. Use Edge ou Chrome atualizado.",true);else report("");
    }catch(e){if(epoch===generation&&isOpen()){routes=[];routesReady=false;routeSelect.replaceChildren(el("option","Provedores indisponíveis"));describeRoute();report(e.message,true);}}
    finally{if(query===routeGeneration){routesLoading=false;sync();}}
  }
  function create(){
    if(dialog)return;
    if(!document.querySelector('link[href="/vision.css"]')){const css=el("link");css.rel="stylesheet";css.href="/vision.css";document.head.append(css);}
    dialog=el("section",null,"vision-body neural-tool-body");dialog.id="patyVisionDialog";
    const body=dialog;
    banner=el("div");banner.hidden=true;banner.setAttribute("role","status");
    captureBtn=button("Escolher tela ou janela",capture,"primary");
    captureLabel=el("span",null,"small muted");
    preview=el("section",null,"vision-preview");preview.hidden=true;
    canvas=el("canvas");canvas.width=1;canvas.height=1;canvas.setAttribute("aria-label","Prévia da captura; arraste uma área para ocultá-la");
    canvas.addEventListener("pointerdown",event=>{
      if(!selectedImage||running||capturing)return;
      event.preventDefault();dragStart=point(event);canvas.setPointerCapture?.(event.pointerId);
    });
    canvas.addEventListener("pointerup",event=>{
      if(!dragStart||!selectedImage)return;
      const end=point(event),start=dragStart;dragStart=null;
      const x=Math.floor(Math.min(start.x,end.x)),y=Math.floor(Math.min(start.y,end.y));
      const w=Math.ceil(Math.max(start.x,end.x))-x,h=Math.ceil(Math.max(start.y,end.y))-y;
      if(w<2||h<2)return;
      const ctx=canvas.getContext("2d");ctx.fillStyle="#000000";ctx.fillRect(x,y,w,h);
      resetApproval();report("Área ocultada. Confere a prévia de novo antes de enviar.");
    });
    canvas.addEventListener("pointercancel",()=>{dragStart=null;});
    put(preview,el("h3","2. Revise a captura"),el("p","Arrasta sobre informações sensíveis para ocultá-las com uma máscara preta. Para desfazer, capture novamente.","small muted"),canvas);
    routeSelect=el("select");routeSelect.setAttribute("aria-label","Provedor para interpretar a imagem");
    routeSelect.addEventListener("change",describeRoute);
    routeInfo=el("div",null,"vision-route");
    question=el("textarea");question.rows=3;question.maxLength=4000;question.placeholder="O que você vê nesta janela? Resuma apenas os elementos visíveis.";
    question.value="Descreva o que está realmente visível nesta captura.";
    question.addEventListener("input",resetApproval);
    const review=check("Revisei a captura e autorizo esta análise única.");approved=review.input;reviewApproval=review.row;
    const external=check("Autorizo enviar esta imagem revisada ao destino indicado, que pode armazená-la e cobrar pela chamada.");cloudApproved=external.input;cloudRow=external.row;
    approved.addEventListener("change",sync);cloudApproved.addEventListener("change",sync);
    analyzeBtn=button("Analisar captura revisada",analyze,"primary");
    cancelBtn=button("Descartar captura",cancelAndWipe,"secondary");
    result=el("section",null,"panel vision-result");result.hidden=true;
    routeMissing=put(el("div",null,"neural-tool-card vision-route-missing"),el("p","Escolha uma IA visual já configurada acima. A biblioteca de imagens é opcional e não transforma um modelo de texto em modelo visual.","muted"));routeMissing.hidden=true;
    captureSection=put(el("div",null,"neural-tool-card vision-capture"),el("p","Escolha uma tela, janela ou aba. Só uma imagem será capturada.","muted"),captureBtn,captureLabel);captureSection.hidden=true;
    reviewSteps=put(el("div",null,"vision-review-fields"),put(el("label",null,"field"),el("span","Pergunta sobre a imagem"),question),review.row,cloudRow,put(el("div",null,"buttonset vision-actions"),analyzeBtn,cancelBtn));reviewSteps.hidden=true;
    refreshRoutes=button("Atualizar destinos",loadRoutes,"secondary compact");
    routeCard=put(el("section",null,"neural-tool-card"),put(el("label",null,"field"),el("span","IA escolhida"),routeSelect),routeInfo,refreshRoutes);
    put(body,banner,routeCard,routeMissing,captureSection,preview,reviewSteps,result);
    sync();
  }
  function point(event){
    const rect=canvas.getBoundingClientRect();
    return {x:Math.max(0,Math.min(canvas.width,(event.clientX-rect.left)*canvas.width/Math.max(1,rect.width))),
      y:Math.max(0,Math.min(canvas.height,(event.clientY-rect.top)*canvas.height/Math.max(1,rect.height)))};
  }
  function png(){return new Promise((resolve,reject)=>canvas.toBlob(blob=>blob?resolve(blob):reject(Error("Não foi possível preparar a imagem.")),"image/png"));}
  function frame(video){
    return new Promise((resolve,reject)=>{
      let timer=setTimeout(()=>reject(Error("A janela escolhida não forneceu uma imagem.")),7000);
      const ready=()=>{clearTimeout(timer);resolve();};
      if(video.requestVideoFrameCallback)video.requestVideoFrameCallback(ready);
      else if(video.readyState>=2)requestAnimationFrame(ready);
      else video.addEventListener("loadeddata",ready,{once:true});
    });
  }
  function captureFrame(video){
    const w=video.videoWidth,h=video.videoHeight;
    if(!(w>0&&h>0))throw Error("Não foi possível ler a janela escolhida.");
    const scale=Math.min(1,limits.max_edge/Math.max(w,h),Math.sqrt(limits.max_pixels/(w*h)));
    canvas.width=Math.max(1,Math.floor(w*scale));canvas.height=Math.max(1,Math.floor(h*scale));
    const ctx=canvas.getContext("2d",{alpha:false});ctx.fillStyle="#ffffff";ctx.fillRect(0,0,canvas.width,canvas.height);
    ctx.drawImage(video,0,0,canvas.width,canvas.height); // single media-frame read
  }
  async function fitSnapshot(epoch){
    // No live stream remains. If necessary resize this same frame in RAM.
    for(let attempt=0;attempt<8;attempt++){
      if(epoch!==generation||!isOpen())return false;
      const blob=await png();
      if(epoch!==generation||!isOpen())return false;
      if(blob.size<=limits.max_bytes)return true;
      const smaller=el("canvas");
      smaller.width=Math.max(1,Math.floor(canvas.width*.78));smaller.height=Math.max(1,Math.floor(canvas.height*.78));
      smaller.getContext("2d",{alpha:false}).drawImage(canvas,0,0,smaller.width,smaller.height);
      canvas.width=smaller.width;canvas.height=smaller.height;
      canvas.getContext("2d",{alpha:false}).drawImage(smaller,0,0);
      smaller.width=1;smaller.height=1;
    }
    throw Error("A captura excede o limite de 1 MB. Escolha uma janela menor.");
  }
  async function capture(){
    if(capturing||running||!isOpen()||!routesReady||!compatible(route()))return;
    if(!navigator.mediaDevices?.getDisplayMedia){report("Este navegador não oferece seleção segura de tela/janela. Use Edge ou Chrome atualizado no computador.",true);return;}
    generation++;const epoch=generation;wipe();capturing=true;sync();report("Escolha uma janela, tela ou aba no seletor do navegador. Apenas uma imagem será capturada.");
    let media=null,video=null;
    try{
      // Must be invoked directly from a user click. No audio and no bypass.
      media=await navigator.mediaDevices.getDisplayMedia({video:{frameRate:{ideal:1,max:5}},audio:false});
      if(epoch!==generation||!isOpen())return;
      stream=media;video=el("video");video.muted=true;video.playsInline=true;video.srcObject=media;
      // Start playback, wait for one actual frame, then capture a bounded PNG.
      await video.play();await frame(video);
      if(epoch!==generation||!isOpen())return;
      const surface=media.getVideoTracks()[0]?.getSettings()?.displaySurface;
      captureFrame(video);
      // Stop all tracks immediately after the one draw; compression and
      // review use only the held frame, not the current desktop.
      stopTracks(media);video.srcObject=null;
      const fitted=await fitSnapshot(epoch);
      if(!fitted||epoch!==generation||!isOpen())return;
      selectedImage=true;preview.hidden=false;
      captureLabel.textContent=(surface==="monitor"?"Tela":surface==="window"?"Janela":surface==="browser"?"Aba":"Superfície escolhida")+" · "+canvas.width+" × "+canvas.height+" · gravação encerrada";
      report("Captura pronta. Revise e oculte as áreas sensíveis antes de aprovar.");
    }catch(e){
      if(epoch===generation&&isOpen()){wipe();report("Nenhuma captura disponível. "+(e.name==="NotAllowedError"?"A seleção foi cancelada ou não autorizada.":e.message||"Confira a permissão do navegador."),true);}
    }finally{
      stopTracks(media);if(video)video.srcObject=null;
      if(epoch===generation){capturing=false;sync();}
    }
  }
  function toBase64(bytes){
    let binary="";for(let i=0;i<bytes.length;i+=16384)binary+=String.fromCharCode(...bytes.subarray(i,i+16384));
    return btoa(binary);
  }
  async function analyze(){
    if(analyzeBtn.disabled||running||!selectedImage||!route())return;
    const p=route(),epoch=++generation;
    running=true;sync();report(p.local?"Verificando modelo de visão local.":"Preparando autorização de envio para o destino revisado.");
    let privateNonce=null,completed=false;
    try{
      const blob=await png();
      if(!blob||blob.size>limits.max_bytes)throw Error("A imagem revisada excede o limite. Recapture antes de autorizar.");
      const bytes=new Uint8Array(await blob.arrayBuffer());
      const hash=new Uint8Array(await crypto.subtle.digest("SHA-256",bytes));
      if(epoch!==generation||!isOpen())return;
      const digest=[...hash].map(b=>b.toString(16).padStart(2,"0")).join("");
      // Prepare only receives the digest and question, never screenshot bytes.
      const setup=await api("/api/vision/prepare","POST",{provider_id:p.id,route_token:p.route_token,question:question.value,
        image_sha256:digest,approve_capture:p.local||approved.checked,approve_cloud:!p.local&&cloudApproved.checked});
      privateNonce=setup.nonce;
      if(epoch!==generation||!isOpen()){void cancelNonce(privateNonce);return;}
      nonce=privateNonce;controller=new AbortController();
      report("Interpretando uma imagem no modelo escolhido. Nenhuma ação será executada.");
      const answer=await api("/api/vision/analyze","POST",{nonce:privateNonce,image:toBase64(bytes)},controller.signal);
      if(epoch!==generation||!isOpen())return;
      completed=true;result.replaceChildren(el("h3","Interpretação da captura"),el("small",answer.model+" · "+(answer.local?"Ollama local":"Provedor externo"),"muted"),
        el("p",answer.answer,"vision-answer"),el("small","Resultado de IA; verifique a imagem e não trate a resposta como execução de uma tarefa.","muted"));
      result.hidden=false;report("Interpretação recebida. A imagem não foi adicionada à conversa ou à memória.");
    }catch(e){
      if(epoch===generation&&isOpen())report(e.message||"A interpretação não foi concluída.",true);
    }finally{
      if(privateNonce&&!completed&&epoch===generation){void cancelNonce(privateNonce);}
      if(privateNonce&&epoch===generation&&nonce===privateNonce)nonce=null;
      if(epoch===generation){controller=null;running=false;resetApproval();sync();}
    }
  }
  async function cancelNonce(current){
    const cancelController=new AbortController(),timeout=setTimeout(()=>cancelController.abort(),3500);
    try{await api("/api/vision/cancel","POST",{nonce:current},cancelController.signal);}catch(e){}finally{clearTimeout(timeout);}
  }
  async function cancelAndWipe(){
    if(!dialog)return;
    generation++;routeGeneration++;routesLoading=false;const current=nonce;nonce=null;const ctl=controller;controller=null;
    stopTracks(stream);if(ctl)ctl.abort();
    running=false;capturing=false;wipe();
    // Clear local data immediately; cooperative server cancellation follows.
    if(isOpen())report("Captura descartada. Se já autorizaste o envio, uma chamada em andamento poderá ter sido processada.");
    if(current)await cancelNonce(current);
  }
  async function open(){
    create();if(!window.PatyOverlay){if(typeof toast==="function")toast("O painel de visão não está disponível nesta versão.",true);return}
    if(!isOpen()){
      generation++;routesReady=false;
      window.PatyOverlay.open({id:"vision",title:"Compartilhar tela",body:dialog,onClose:()=>{void cancelAndWipe();}});
      wipe();question.value="Descreva o que está realmente visível nesta captura.";
    }
    if(!navigator.mediaDevices?.getDisplayMedia)report("Seleção de tela indisponível neste navegador. Use Edge ou Chrome atualizado.",true);
    await loadRoutes();sync();
  }
  function status(){return {active:Boolean(isOpen()&&(capturing||selectedImage||running)),capturing:Boolean(isOpen()&&capturing),reviewing:Boolean(isOpen()&&selectedImage&&!running),analyzing:Boolean(isOpen()&&running)};}
  function stop(){
    if(!dialog)return;
    if(isOpen())window.PatyOverlay.close("vision");else void cancelAndWipe();
  }
  window.PatyVision={open,status,stop};
  window.addEventListener?.("pagehide",stop);
})();
