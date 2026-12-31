/* Same attributed native PatyHub neural renderer and visual states.
   Portal binding only: no microphone, camera, local device calls or fabricated activity. */
(()=>{"use strict";
const live=new Map(),reduced=matchMedia("(prefers-reduced-motion: reduce)");
const colors={teal:"#23d8ce",blue:"#58a1ff",violet:"#bb80ff",amber:"#ffcb6a",rose:"#ff7cb2"};
let last=0,humanPromise=null,humanUnavailable=false;
function loadHuman(){
  if(window.PatyHumanoid)return Promise.resolve();
  if(!humanPromise)humanPromise=new Promise((resolve,reject)=>{const script=document.createElement("script");script.src="/neural-humanoid.js?v=431";script.onload=resolve;script.onerror=reject;document.head.append(script);});
  return humanPromise;
}
function cleanup(canvas,entry){try{entry.engine?.dispose?.();if(entry.engine&&entry.look==="orb")canvas.getContext("webgl2")?.getExtension("WEBGL_lose_context")?.loseContext();}catch{}live.delete(canvas);}
function recreate(canvas,entry){cleanup(canvas,entry);const next=canvas.cloneNode(false);next.classList.remove("humanoid-ready");canvas.replaceWith(next);return next;}
function fallback(canvas,entry,stamp,theme,state){
  const ctx=canvas.getContext("2d");if(!ctx)return;
  const w=canvas.width,h=canvas.height,t=stamp*.001,cx=w/2,cy=h/2,r=Math.min(w,h)*.26,color=theme||colors.teal,eng=state==="idle"?.35:1;
  ctx.clearRect(0,0,w,h);ctx.globalCompositeOperation="lighter";
  let points=entry.points;if(!points){let seed=317;const rnd=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);points=entry.points=Array.from({length:8100},()=>{const y=rnd()*2-1,a=rnd()*Math.PI*2,rad=Math.sqrt(1-y*y),d=1-Math.pow(rnd(),4)*.65;return[Math.cos(a)*rad*d,y*d,Math.sin(a)*rad*d,rnd()];});}
  ctx.fillStyle=color;const yaw=t*.11,sn=Math.sin(yaw),cs=Math.cos(yaw);
  for(const [x,y,z,q] of points){let b=1+.15*Math.sin(3*x+2*y+t*.8)+.1*Math.cos(4*z-2*y+t*.6)+.09*eng*Math.sin(5*y+t);let xx=(x*cs+z*sn)*b,zz=(-x*sn+z*cs)*b,yy=y*b+.08*Math.sin(t+y*4)*x,s=3.4/(3.4-zz);ctx.globalAlpha=.04+q*.12+(zz+1)*.08;ctx.fillRect(cx+xx*r*s,cy+yy*r*s,q>.85?1.45:.75,q>.85?1.45:.75);}
  ctx.globalAlpha=1;ctx.globalCompositeOperation="source-over";
}
function initialize(canvas,look,stamp){
  const entry={look,start:stamp,last:stamp,state:"idle",since:stamp,engine:null};live.set(canvas,entry);
  if(look==="humanoid"){loadHuman().then(()=>{if(live.get(canvas)!==entry||!canvas.isConnected)return;try{entry.engine=window.PatyHumanoid.create(canvas);entry.engine.ready?.catch(()=>entry.failed=true);}catch{entry.failed=true;}}).catch(()=>entry.failed=true);}
  else if(window.PatyNeuralOrb&&!canvas.dataset.forceCpu){entry.engine=window.PatyNeuralOrb.NeuralOrb.create(canvas,60000);entry.params=new window.PatyNeuralOrb.OrbParams();}
  return entry;
}
function frame(stamp){
  requestAnimationFrame(frame);
  const active=document.querySelector(".neural-orb[data-state=queued]");if(document.hidden||stamp-last<(active?95:55))return;last=stamp;
  for(const [canvas,entry] of live)if(!canvas.isConnected)cleanup(canvas,entry);
  for(let canvas of document.querySelectorAll(".neural-orb .presence-particles")){
    if(!canvas.getClientRects().length||!canvas.clientWidth||!canvas.clientHeight)continue;
    const parent=canvas.parentElement;let look=parent.dataset.patyLook==="humanoid"&&!humanUnavailable?"humanoid":"orb",state=parent.dataset.state==="queued"?"thinking":"idle";
    let entry=live.get(canvas);if(entry&&(entry.look!==look||entry.failed)){const failed=entry.failed;canvas=recreate(canvas,entry);entry=null;if(failed){humanUnavailable=true;look="orb";}}
    if(!entry)entry=initialize(canvas,look,stamp);
    parent.classList.add("particles-rendered");parent.dataset.renderLook=entry.look;
    const color=colors[parent.dataset.patyTheme]||colors.teal;
    if(entry.look==="humanoid"){entry.engine?.setState?.(state==="thinking"?"thinking":"idle");continue;}
    const px=Math.min(active?460:620,Math.max(100,Math.round(canvas.clientWidth*Math.min(active?1.1:1.4,devicePixelRatio||1))));if(canvas.width!==px||canvas.height!==px)canvas.width=canvas.height=px;
    if(entry.state!==state){entry.state=state;entry.since=stamp;}
    let elapsed=(stamp-entry.start)/1000,dt=Math.min(.1,Math.max(.001,(stamp-entry.last)/1000));entry.last=stamp;
    if(reduced.matches){elapsed=.2;dt=.01;}
    try{if(entry.engine&&!entry.engine.contextLost){entry.engine.render({t:elapsed,dt,params:entry.params.step(state==="thinking"?"normal":"idle",dt),stateAge:(stamp-entry.since)/1000,amp:0,listen:0,sinceWake:Infinity,sinceDone:Infinity,accent:color});}
      else if(entry.engine){canvas=recreate(canvas,entry);canvas.dataset.forceCpu="1";}
      else fallback(canvas,entry,elapsed*1000,color,state);
    }catch{canvas=recreate(canvas,entry);canvas.dataset.forceCpu="1";}
  }
}
requestAnimationFrame(frame);
})();
