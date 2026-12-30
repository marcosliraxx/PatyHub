"use strict";
/* Original animated Paty presence. Every indicator is driven by existing
   application state; no microphone, screen, camera or operator starts here. */
window.PatyCompanion=(()=>{
  const modes=new Set(["normal","focus","dock","widget"]);
  const stateLabels={idle:"Pronta para conversar",listening:"Ouvindo",speaking:"Falando",thinking:"Preparando resposta",
    vision:"Compartilhamento autorizado",pilot:"Piloto em execução",waiting:"Aguardando confirmação",connecting:"Conectando voz"};
  let mode="normal",adapter=null;
  const clean=(v,d="")=>typeof v==="string"?v.slice(0,100):d;
  function snapshot(){
    const raw=adapter?.state?.()||{};
    return {state:Object.hasOwn(stateLabels,raw.state)?raw.state:"idle",
      text:clean(raw.text,"Disponível"),voice:clean(raw.voice,"Desligada"),vision:clean(raw.vision,"Desligada"),
      pilot:clean(raw.pilot,"Inativo"),shareAvailable:raw.shareAvailable===true,sharing:raw.sharing===true};
  }
  function orb(size="small",state=snapshot().state){
    const cls=size==="hero"?" hero-orb":size==="dock"?" dock-orb":"";
    return '<span class="paty-presence'+cls+'" data-paty-orb data-state="'+state+'" aria-hidden="true"><span class="presence-halo"></span><span class="presence-ring ring-a"></span><span class="presence-ring ring-b"></span><span class="presence-ring ring-c"></span><span class="presence-core"><i></i><i></i><i></i><i></i></span><span class="presence-beacon"></span></span>';
  }
  const escape=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  function indicators(s=snapshot()){
    return '<div class="presence-indicators" aria-label="Estado da assistente">'+
      [["text","Texto"],["voice","Voz"],["vision","Visão"],["pilot","Piloto"]].map(([key,label])=>
        '<span class="presence-chip'+(!["Disponível","Desligada","Inativo","Indisponível"].includes(s[key])?" is-active":"")+'" data-presence-chip="'+key+'"><i aria-hidden="true"></i><span><b>'+label+'</b><small data-presence-value="'+key+'">'+escape(s[key])+'</small></span></span>').join("")+'</div>';
  }
  function headline(s=snapshot()){return '<p class="presence-headline" data-presence-headline role="status" aria-live="polite">'+stateLabels[s.state]+'</p>';}
  function sync(){
    const s=snapshot();
    for(const node of document.querySelectorAll("[data-paty-orb]"))if(node.dataset.state!==s.state)node.dataset.state=s.state;
    for(const node of document.querySelectorAll("[data-presence-headline]"))if(node.textContent!==stateLabels[s.state])node.textContent=stateLabels[s.state];
    for(const node of document.querySelectorAll("[data-presence-value]")){
      const value=s[node.dataset.presenceValue];if(typeof value==="string"&&node.textContent!==value)node.textContent=value;
      const chip=node.closest(".presence-chip");if(chip)chip.classList.toggle("is-active",!["Disponível","Desligada","Inativo","Indisponível"].includes(value));
    }
    for(const b of document.querySelectorAll('[data-action="companion-share"]')){
      const label=s.sharing?"Parar visão":"Compartilhar janela";
      b.disabled=!s.shareAvailable&&!s.sharing;
      b.title=s.sharing?label:s.shareAvailable?label:"Inicie uma ligação compatível para compartilhar uma janela";
      b.setAttribute("aria-label",label);b.setAttribute("aria-pressed",String(s.sharing));
      const t=b.querySelector("[data-vision-label]");if(t)t.textContent=label;
    }
  }
  function nativeAvailable(){return Boolean(window.pywebview||window.__patyNativeWindow===true)}
  function requestGeometry(target){
    if(!nativeAvailable())return;
    const route=target==="dock"?"dock":target==="widget"?"widget":"full";
    // The native shell intercepts only this exact same-origin user gesture.
    // There is no general JavaScript/Python bridge or arbitrary command.
    try{window.open("/?paty_companion="+route,"_blank","noopener")}catch(e){}
  }
  function activate(target,resize=true){
    if(!modes.has(target)||!adapter)return;
    const previous=mode;
    if(resize&&(target==="dock"||target==="widget")&&!nativeAvailable()){
      target="focus";adapter.notice?.("O widget flutuante está disponível na janela própria do Windows. Modo companheira aberto aqui.");
    }
    if(target!=="normal")adapter.ensureChat?.();
    if(target==="dock")adapter.stopCapture?.();
    mode=target;
    const shell=document.getElementById("shell"), dock=document.getElementById("companionDock");
    if(shell)shell.dataset.companionMode=mode;
    if(dock)dock.hidden=mode!=="dock";
    adapter.refresh?.();sync();
    if(resize&&nativeAvailable()&&(["dock","widget"].includes(target)||["dock","widget"].includes(previous)))requestGeometry(target);
  }
  return {bind(value){
    adapter=value;const dock=document.getElementById("companionDockVisual");
    if(dock)dock.innerHTML=orb("dock");
    sync();
  },orb,indicators,headline,snapshot,sync,activate,nativeSelect:target=>activate(target,false),mode:()=>mode,nativeAvailable,exit(){if(nativeAvailable()){try{window.open("/?paty_companion=exit","_blank","noopener")}catch(e){}}else activate("normal")}};
})();

// Explicitly authorized window sharing uses the already active provider call.
window.stage=(()=>{
  let box,share,streamVideo,interval,session,sharingPending=false;
  function updateVisual(){window.PatyCompanion?.sync()}
  function end(){
    clearInterval(interval);interval=null;
    const previous=share;share=null;
    if(previous)previous.getTracks().forEach(t=>{t.onended=null;t.stop()});
    if(streamVideo){streamVideo.srcObject=null;streamVideo=null}
    updateVisual();
  }
  function canShare(){
    return Boolean(session&&session.dc?.readyState==="open"&&navigator.mediaDevices?.getDisplayMedia);
  }
  async function toggle(approved=false){
    if(share){end();return}
    if(approved!==true||!canShare()||sharingPending)return;
    const owner=session;sharingPending=true;
    try{
      const stream=await navigator.mediaDevices.getDisplayMedia({video:true,audio:false});
      if(!owner||owner!==session||owner.dc?.readyState!=="open"){stream.getTracks().forEach(t=>t.stop());return}
      share=stream;share.getVideoTracks()[0].onended=end;
      const video=document.createElement("video");video.muted=true;video.srcObject=share;streamVideo=video;
      await video.play();if(share!==stream)return;updateVisual();
      const canvas=document.createElement("canvas");
      interval=setInterval(async()=>{
        try{
          const dc=owner.dc;
          if(dc.readyState!=="open"||share!==stream||session!==owner)return end();
          if(dc.bufferedAmount>0||!video.videoWidth||!video.videoHeight)return;
          const res=await fetch("/api/v3/privacy",{headers:{"X-Paty-Token":document.querySelector('meta[name=paty-token]').content},cache:"no-store"});
          if(!res.ok||(await res.json()).blind||share!==stream||session!==owner)return end();
          canvas.width=Math.min(800,video.videoWidth);canvas.height=Math.round(canvas.width*video.videoHeight/video.videoWidth);
          canvas.getContext("2d").drawImage(video,0,0,canvas.width,canvas.height);
          const msg=JSON.stringify({type:"conversation.item.create",item:{type:"message",role:"user",content:[{type:"input_image",image_url:canvas.toDataURL("image/jpeg",.48)}]}});
          if(msg.length>60000)return end();
          dc.send(msg);
        }catch(e){end()}
      },5000)
    }catch(e){end()}
    finally{sharingPending=false;updateVisual()}
  }
  return {stop(){session=null;end();box?.remove();box=null},stopSharing:end,toggle,canShare,isSharing:()=>!!share,update(v){
    session=v;
    if(!box){
      box=document.createElement("div");box.id="patyStage";
      box.innerHTML=window.PatyCompanion.orb("small")+'<span class="tiny muted" data-presence-headline role="status">Ligação ativa</span><button type="button" data-action="companion-share"><span data-vision-label>Compartilhar janela</span></button>';
      document.body.append(box);
    }
    updateVisual();
  }};
})();
