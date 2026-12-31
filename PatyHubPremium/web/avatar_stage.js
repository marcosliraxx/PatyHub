"use strict";
/* Original animated Paty presence. Every indicator is driven by existing
   application state; no microphone, screen, camera or operator starts here. */
window.PatyCompanion=(()=>{
  const modes=new Set(["normal","focus","dock","widget"]);
  const stateLabels={idle:"Pronta para conversar",listening:"Ouvindo",speaking:"Falando",thinking:"Preparando resposta",
    vision:"Compartilhamento autorizado",pilot:"Piloto em execução",waiting:"Aguardando confirmação",connecting:"Conectando voz"};
  let mode="normal",adapter=null,windowState="normal";
  const clean=(v,d="")=>typeof v==="string"?v.slice(0,100):d;
  function snapshot(){
    const raw=adapter?.state?.()||{};
    return {state:Object.hasOwn(stateLabels,raw.state)?raw.state:"idle",
      text:clean(raw.text,"Disponível"),voice:clean(raw.voice,"Desligada"),vision:clean(raw.vision,"Desligada"),
      pilot:clean(raw.pilot,"Inativo"),shareAvailable:raw.shareAvailable===true,sharing:raw.sharing===true};
  }
  function orb(size="small",state=snapshot().state){
    const cls=size==="hero"?" hero-orb":size==="dock"?" dock-orb":"";
    return '<span class="paty-presence'+cls+'" data-paty-orb data-state="'+state+'" aria-hidden="true">'+(["hero","dock"].includes(size)?'<canvas class="presence-particles" width="240" height="240" aria-hidden="true"></canvas>':"")+'<span class="presence-halo"></span><span class="presence-ring ring-a"></span><span class="presence-ring ring-b"></span><span class="presence-ring ring-c"></span><span class="presence-core"><i></i><i></i><i></i><i></i></span><span class="presence-beacon"></span></span>';
  }
  const escape=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const chipActive=value=>!["Disponível","Desligada","Inativo","Indisponível"].includes(value);
  const chipActions={text:"companion-text",voice:"companion-local-conversation",vision:"companion-vision",pilot:"companion-pilot"};
  function indicators(s=snapshot()){
    return '<div class="presence-indicators" aria-label="Atividade e ações da assistente">'+
      [["text","Texto"],["voice","Voz"],["vision","Visão"],["pilot","Piloto"]].map(([key,label])=>
        '<button type="button" class="presence-chip'+(chipActive(s[key])?" is-active":"")+'" data-action="'+chipActions[key]+'" data-presence-chip="'+key+'" aria-label="'+label+' · '+escape(s[key])+'"'+(key==="voice"||key==="pilot"?' aria-pressed="'+String(chipActive(s[key]))+'"':'')+'><i aria-hidden="true"></i><span><b>'+label+'</b><small data-presence-value="'+key+'">'+escape(s[key])+'</small></span></button>').join("")+'</div>';
  }
  function headline(s=snapshot()){return '<p class="presence-headline" data-presence-headline role="status" aria-live="polite">'+stateLabels[s.state]+'</p>';}
  function nativeWindowState(state){
    if(!["normal","maximized","minimized"].includes(state))return;
    windowState=state;
    const b=document.querySelector('[data-window="maximize"]');
    if(!b)return;
    if(b.dataset.windowState===state)return;
    const expanded=state==="maximized",label=expanded?"Restaurar tamanho da janela":"Maximizar janela";
    b.dataset.windowState=state;
    b.setAttribute("aria-label",label);b.title=label;
    b.innerHTML='<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">'+(expanded?'<path d="M8 4h12v12M4 8h12v12H4z"/>':'<rect x="4" y="4" width="16" height="16" rx="1"/>')+'</svg>';
  }
  function sync(){
    const nativeMenu=document.getElementById("nativeWindowMenu");if(nativeMenu)nativeMenu.hidden=!nativeAvailable();
    if(nativeAvailable())nativeWindowState(windowState);
    const s=snapshot();
    for(const node of document.querySelectorAll("[data-paty-orb]"))if(node.dataset.state!==s.state)node.dataset.state=s.state;
    for(const node of document.querySelectorAll("[data-presence-headline]"))if(node.textContent!==stateLabels[s.state])node.textContent=stateLabels[s.state];
    for(const node of document.querySelectorAll("[data-presence-value]")){
      const value=s[node.dataset.presenceValue];if(typeof value==="string"&&node.textContent!==value)node.textContent=value;
      const chip=node.closest(".presence-chip");if(chip){const active=chipActive(value);chip.classList.toggle("is-active",active);const label=chip.querySelector("b")?.textContent||"";chip.setAttribute("aria-label",label+" · "+value);if(["voice","pilot"].includes(node.dataset.presenceValue))chip.setAttribute("aria-pressed",String(active));}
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
  },orb,indicators,headline,snapshot,sync,activate,nativeWindowState,nativeSuspend(){if(!adapter)return false;adapter.stopCapture?.();return true},nativeSelect:target=>activate(target,false),mode:()=>mode,nativeAvailable,exit(){if(nativeAvailable()){try{window.open("/?paty_companion=exit","_blank","noopener")}catch(e){}}else activate("normal")}};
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

// OpenUltron's Apache-2.0 neural renderer, vendored offline and attributed in neural-orb.js.
// A single canvas follows real application state. The humanoid is loaded only when selected.
(() => {
 if(!window.requestAnimationFrame)return;
 const colors={teal:"#23d8ce",blue:"#58a1ff",violet:"#bb80ff",amber:"#ffcb6a",rose:"#ff7cb2"};
 const states={idle:"idle",listening:"listen",thinking:"normal",speaking:"speak",pilot:"tool",vision:"tool",connecting:"wake",waiting:"idle"};
 const live=new Map();
 let scriptPromise=null,last=0,humanUnavailable=false;
 const reduced=window.matchMedia?.("(prefers-reduced-motion: reduce)");
 function loadHuman(){if(window.PatyHumanoid)return Promise.resolve();if(!scriptPromise)scriptPromise=new Promise((resolve,reject)=>{const script=document.createElement("script");script.src="/neural-humanoid.js";script.onload=resolve;script.onerror=reject;document.head.append(script);});return scriptPromise;}
 function cleanup(canvas,entry){try{entry.engine?.dispose?.();if(entry.engine&&entry.look==="orb")canvas.getContext("webgl2")?.getExtension("WEBGL_lose_context")?.loseContext();}catch{}live.delete(canvas);}
 function recreate(canvas,entry){
   cleanup(canvas,entry);const next=canvas.cloneNode(false);next.classList.remove("humanoid-ready");
   canvas.replaceWith(next);return next;
 }
 function fallback(canvas,entry,stamp,theme,state){
   let ctx=canvas.getContext("2d");if(!ctx)return;
   const w=canvas.width,h=canvas.height,t=stamp*.001,cx=w/2,cy=h/2,r=Math.min(w,h)*.26;
   const color=theme||colors.teal,eng=state==="idle"?0.35:1;
   ctx.clearRect(0,0,w,h);ctx.globalCompositeOperation="lighter";
   let points=entry.points;if(!points){let seed=317;const rnd=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);points=entry.points=Array.from({length:8100},()=>{const y=rnd()*2-1,a=rnd()*Math.PI*2,rad=Math.sqrt(1-y*y),d=1-Math.pow(rnd(),4)*.65;return [Math.cos(a)*rad*d,y*d,Math.sin(a)*rad*d,rnd()];});}
   ctx.fillStyle=color;
   const yaw=t*.11,sn=Math.sin(yaw),cs=Math.cos(yaw);
   for(const [x,y,z,q] of points){let b=1+.15*Math.sin(3*x+2*y+t*.8)+.1*Math.cos(4*z-2*y+t*.6)+.09*eng*Math.sin(5*y+t);let xx=(x*cs+z*sn)*b,zz=(-x*sn+z*cs)*b,yy=y*b+.08*Math.sin(t+y*4)*x;let s=3.4/(3.4-zz);ctx.globalAlpha=.04+q*.12+(zz+1)*.08;ctx.fillRect(cx+xx*r*s,cy+yy*r*s,q>.85?1.45:.75,q>.85?1.45:.75);}
   ctx.globalAlpha=1;ctx.globalCompositeOperation="source-over";
 }
 function initialize(canvas,look,stamp){const entry={look,start:stamp,last:stamp,state:"idle",since:stamp,engine:null};live.set(canvas,entry);
   if(look==="humanoid"){loadHuman().then(()=>{if(live.get(canvas)!==entry||!canvas.isConnected)return;try{entry.engine=window.PatyHumanoid.create(canvas);entry.engine.ready?.catch(()=>{entry.failed=true;});}catch{entry.failed=true;}}).catch(()=>entry.failed=true);}
   else if(window.PatyNeuralOrb&&!canvas.dataset.forceCpu){entry.engine=window.PatyNeuralOrb.NeuralOrb.create(canvas,canvas.closest(".dock-orb")?28000:60000);entry.params=new window.PatyNeuralOrb.OrbParams();}
   return entry;
 }
 function frame(stamp){
   requestAnimationFrame(frame);
   // Speech synthesis and the local model have priority over the decoration.
   // Lower the render load while the session is active, retaining the same
   // shader and visual state instead of muting or changing the voice.
   const voiceBusy=window.PatyLocalVoice?.busy?.()===true||["listening","speaking","thinking","connecting"].includes(document.querySelector("[data-paty-orb]")?.dataset.state);
   if(document.hidden||stamp-last<(voiceBusy?95:55))return;
   last=stamp;
   for(const [canvas,entry] of live)if(!canvas.isConnected)cleanup(canvas,entry);
   for(let canvas of document.querySelectorAll(".presence-particles")){
     if(!canvas.getClientRects().length||!canvas.clientWidth||!canvas.clientHeight)continue;
     if(document.querySelector("#modal.update-screen[open]")&&!canvas.closest("#modal"))continue;
     let parent=canvas.parentElement,shell=document.getElementById("shell");
     let look=parent.dataset.patyLookOverride==="orb"?"orb":shell?.dataset.patyLook==="humanoid"&&!humanUnavailable?"humanoid":"orb",state=parent.dataset.visualState||parent.dataset.state||"idle";
     let entry=live.get(canvas);
     if(entry&&(entry.look!==look||entry.failed)){const failed=entry.failed;canvas=recreate(canvas,entry);entry=null;if(failed){humanUnavailable=true;look="orb";}}
     if(!entry){entry=initialize(canvas,look,stamp);}
     parent.classList.add("particles-rendered");parent.dataset.renderLook=entry.look;
     const color=colors[shell?.dataset.patyTheme]||colors.teal;
     if(entry.look==="humanoid"){entry.engine?.setState?.(state==="listening"||state==="thinking"||state==="speaking"?state:["pilot","vision"].includes(state)?"thinking":"idle");continue;}
     const px=Math.min(voiceBusy?460:620,Math.max(100,Math.round(canvas.clientWidth*Math.min(voiceBusy?1.1:1.4,window.devicePixelRatio||1))));
     if(canvas.width!==px||canvas.height!==px){canvas.width=px;canvas.height=px;}
     if(entry.state!==state){entry.state=state;entry.since=stamp;}
     let elapsed=(stamp-entry.start)/1000,dt=Math.min(.1,Math.max(.001,(stamp-entry.last)/1000));entry.last=stamp;
     // No synthetic microphone amplitudes: genuine state drives the visual only.
     if(reduced?.matches){elapsed=.2;dt=.01;}
     try{
       if(entry.engine&&!entry.engine.contextLost){entry.engine.render({t:elapsed,dt,params:entry.params.step(states[state]||"idle",dt),stateAge:(stamp-entry.since)/1000,amp:0,listen:0,sinceWake:Infinity,sinceDone:Infinity,accent:color});}
       else if(entry.engine){canvas=recreate(canvas,entry);canvas.dataset.forceCpu="1";}
       else fallback(canvas,entry,elapsed*1000,color,state);
     }catch{canvas=recreate(canvas,entry);canvas.dataset.forceCpu="1";}
   }
 }
 requestAnimationFrame(frame);
})();
