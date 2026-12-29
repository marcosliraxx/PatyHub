const key=location.hash.slice(1),q=s=>document.querySelector(s);
history.replaceState(null,"","/");
async function send(op="view",args={}){
 try{
  const res=await fetch("/space",{method:"POST",headers:{Authorization:"Bearer "+key,"Content-Type":"application/json"},body:JSON.stringify({op,...args})});
  if(!res.ok)throw Error();
  const data=await res.json();
  q("h1").textContent=data.title;q("p").textContent=data.role==="editor"?"Pode editar":"Somente leitura";
  q("form").hidden=data.role!=="editor";q("div").replaceChildren();
  for(const i of data.items){
   let a=document.createElement(i.task&&data.role==="editor"?"button":"article");
   a.textContent=(i.task?(i.done?"✓ ":"○ "):"")+i.text;
   if(a.tagName==="BUTTON")a.onclick=()=>send("toggle",{item:i.id});
   q("div").append(a)
  }
  return true
 }catch{q("form").hidden=true;q("div").replaceChildren();q("p").textContent="Acesso indisponível. Confira seu convite."}
}
q("form").onsubmit=async e=>{e.preventDefault();if(await send("note",{text:q("input").value,task:q("input[type=checkbox]").checked}))q("form").reset()};
send();setInterval(()=>{if(!document.hidden)send()},15000);
