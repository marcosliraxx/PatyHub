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
    return '<span class="paty-presence'+cls+'" data-paty-orb data-state="'+state+'" aria-hidden="true">'+(size==="hero"?'<canvas class="presence-particles" width="240" height="240" aria-hidden="true"></canvas>':"")+'<span class="presence-halo"></span><span class="presence-ring ring-a"></span><span class="presence-ring ring-b"></span><span class="presence-ring ring-c"></span><span class="presence-core"><i></i><i></i><i></i><i></i></span><span class="presence-beacon"></span></span>';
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
  },orb,indicators,headline,snapshot,sync,activate,nativeSuspend(){if(!adapter)return false;adapter.stopCapture?.();return true},nativeSelect:target=>activate(target,false),mode:()=>mode,nativeAvailable,exit(){if(nativeAvailable()){try{window.open("/?paty_companion=exit","_blank","noopener")}catch(e){}}else activate("normal")}};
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

// Procedural spherical particle cloud. No camera, audio or network data.
(() => {
 if(!window.requestAnimationFrame)return;
 const points=Array.from({length:960},(_,i)=>{const y=1-2*(i+.5)/960,r=Math.sqrt(Math.max(0,1-y*y)),a=i*2.3999632297;return {x:Math.cos(a)*r,y,z:Math.sin(a)*r,phase:i*1.789,weight:.6+(i%9)/20};});
 const palette={teal:[74,232,221],blue:[88,161,255],violet:[187,128,255],amber:[255,203,106],rose:[255,124,178]};
 let last=0;
 function paint(canvas,stamp){
   const parent=canvas.parentElement;if(!parent||!canvas.isConnected||!canvas.clientWidth||!canvas.clientHeight)return;
   const color=palette[document.getElementById("shell")?.dataset.patyTheme]||palette.teal;
   const state=parent.dataset.state||"idle",energy=({listening:1.5,thinking:1.8,speaking:2.4,pilot:1.6,vision:1.4,connecting:1.2}[state]||.65);
   const scale=Math.min(1.5,window.devicePixelRatio||1),w=Math.min(480,Math.max(100,Math.round(canvas.clientWidth*scale))),h=Math.min(480,Math.max(100,Math.round(canvas.clientHeight*scale)));
   if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
   const ctx=canvas.getContext("2d");if(!ctx)return;
   parent.classList.add("particles-rendered");
   const time=stamp/1000,rotation=time*.21*(1+energy),sin=Math.sin(rotation),cos=Math.cos(rotation),s2=Math.sin(time*.13),c2=Math.cos(time*.13),cx=w/2,cy=h/2,R=Math.min(w,h)*.39;
   ctx.clearRect(0,0,w,h);const glow=ctx.createRadialGradient(cx*.88,cy*.85,2,cx,cy,R*1.2);
   glow.addColorStop(0,"rgba("+color.join(",")+",.18)");glow.addColorStop(.58,"rgba("+color.join(",")+",.08)");glow.addColorStop(1,"rgba("+color.join(",")+",0)");
   ctx.fillStyle=glow;ctx.fillRect(0,0,w,h);
   for(const p of points){
     const shape=1+.075*Math.sin(p.x*6+p.y*4+time*.9)+.05*Math.cos(p.z*7+time*energy*.9+p.phase*.025),x=(p.x*cos-p.z*sin)*shape,z=(p.x*sin+p.z*cos)*shape,y=(p.y*c2-z*s2)*shape,z2=(p.y*s2+z*c2)*shape;
     const perspective=1+z2*.12,px=cx+x*R*perspective,py=cy+y*R*perspective,front=(z2+1)/2;
     const alpha=Math.min(.97,Math.max(.12,(.17+.75*front)*(0.66+.34*Math.sin(time*(.8+energy)+p.phase))));
     const radius=Math.max(.45,(.50+1.28*front)*p.weight*scale);
     ctx.fillStyle="rgba("+color.join(",")+","+alpha.toFixed(2)+")";ctx.beginPath();ctx.arc(px,py,radius,0,Math.PI*2);ctx.fill();
   }
 }
 function frame(stamp){
   window.requestAnimationFrame(frame);
   if(document.hidden||stamp-last<30)return;
   last=stamp;
   for(const canvas of document.querySelectorAll(".presence-particles")){
     try{paint(canvas,stamp)}catch(e){canvas.parentElement?.classList.remove("particles-rendered");}
   }
 }
 if(!window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches)window.requestAnimationFrame(frame);
})();
