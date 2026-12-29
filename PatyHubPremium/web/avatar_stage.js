window.stage=(()=>{
 let box,share,interval,session,button;
 function end(){
  clearInterval(interval);share?.getTracks().forEach(t=>t.stop());share=null;
  if(button)button.textContent="Compartilhar tela"
 }
 async function toggle(){
  if(share)return end();
  if(!confirm("Enviar uma imagem da janela selecionada à OpenAI a cada 5 segundos durante esta chamada? Evite senhas e informações privadas."))return;
  const owner=session;
  try{
   const stream=await navigator.mediaDevices.getDisplayMedia({video:true,audio:false});
   if(!owner||owner!==session){stream.getTracks().forEach(t=>t.stop());return}
   share=stream;share.getVideoTracks()[0].onended=end;
   const video=document.createElement("video");video.muted=true;video.srcObject=share;await video.play();
   if(share!==stream)return;
   button.textContent="Parar envio de tela";
   const canvas=document.createElement("canvas");
   interval=setInterval(async()=>{
    try{
     const dc=owner.dc;
     if(dc.readyState!=="open"||share!==stream)return end();
     if(dc.bufferedAmount>0)return;
     const res=await fetch("/api/v3/privacy",{headers:{"X-Paty-Token":document.querySelector('meta[name=paty-token]').content}});
     if(!res.ok||(await res.json()).blind||share!==stream)return end();
     canvas.width=Math.min(800,video.videoWidth);canvas.height=canvas.width*video.videoHeight/video.videoWidth;
     canvas.getContext("2d").drawImage(video,0,0,canvas.width,canvas.height);
     const msg=JSON.stringify({type:"conversation.item.create",item:{type:"message",role:"user",content:[{type:"input_image",image_url:canvas.toDataURL("image/jpeg",.48)}]}});
     if(msg.length>60000)return end();
     dc.send(msg)
    }catch{end()}
   },5000)
  }catch{end()}
 }
 return {stop(){session=null;end();box?.remove();box=null},update(v){
  session=v;
  if(!box){
   box=document.createElement("div");box.id="patyStage";
   box.innerHTML='<svg viewBox="0 0 100 100" aria-label="Paty"><circle cx="50" cy="50" r="48" fill="#74e5cd"/><rect x="11" y="24" width="78" height="60" rx="26" fill="#112135"/><path d="M30 46v6m40-6v6" stroke="#85ffe0" stroke-width="9" stroke-linecap="round"/><ellipse cx="50" cy="69" rx="10" ry="6" fill="#8deedc"/></svg>';
   button=document.createElement("button");button.textContent="Compartilhar tela";button.onclick=toggle;
   if(navigator.mediaDevices.getDisplayMedia)box.append(button);document.body.append(box)
  }
  box.className=v.state
 }}
})();
