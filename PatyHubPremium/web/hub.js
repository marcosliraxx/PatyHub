"use strict";
const q=s=>document.querySelector(s),token=q('meta[name=paty-token]').content;
const pages={
  facts:["Memórias","Escolha quais fatos enviar aos provedores de texto nas próximas mensagens do chat. Desativar ou excluir não apaga conversas anteriores."],
  goals:["Metas","Ative a autonomia na Central. Cada verificação gera uma missão e pode ter custo. A primeira inicia em até 5 segundos. Excluir interrompe os próximos agendamentos."],
  watches:["Monitoramento","A Central consulta a página pública no navegador dedicado e mostra mudanças no início do texto visível na Entrada. Requer Playwright. As leituras continuam enquanto a Central estiver aberta."],
  research:["Pesquisa e dados","Informe até 20 endereços HTTPS públicos, um por linha. Cada página abre no navegador dedicado. A tabela é analisada localmente. Revise os resultados na Entrada antes de usar IA."],
  spaces:["Espaços","Organize tarefas e notas por projeto neste computador."],
  files:["Estúdio","Use a primeira linha de cada seção como título. Separe as seções com --- em uma linha. O PNG usa a primeira seção. O vídeo sem áudio mostra até 12 seções de 4 segundos, com texto curto. No Excel, separe colunas com ponto e vírgula. Exemplo de fórmula permitida: =SUM(B2:B6)."],
  inbox:["Entrada","Revise o texto antes de enviar à fila de autonomia. As contas autorizadas receberão o conteúdo."],
  drafts:["Aprovações","O gateway configurado envia o caminho e o conteúdo integral ao WhatsApp do proprietário. Válido por 10 minutos. A Central permite revisar diretamente todos os tipos de ação."],
  audit:["Auditoria","Registro local de eventos e decisões. Os corpos dos documentos e as chaves ficam fora deste registro."]
};
const shared=new URLSearchParams(location.search);
let page=shared.size?"inbox":"facts",state,timer,seq=0;
if(shared.size)history.replaceState(null,"","/memory.html");
function say(msg){let out=q("output");out.textContent=msg;out.hidden=false;clearTimeout(timer);timer=setTimeout(()=>out.hidden=true,5000)}
async function request(body){
 const r=await fetch("/api/v3",{method:body?"POST":"GET",headers:{"X-Paty-Token":token,"Content-Type":"application/json"},body:body?JSON.stringify(body):undefined});
 const d=await r.json();if(!r.ok)throw Error(d.error||"Falha na Central");return d
}
function el(parent,tag,text){const n=document.createElement(tag);n.textContent=text??"";parent.append(n);return n}
function button(parent,label,fn){let b=el(parent,"button",label);b.type="button";b.onclick=async()=>{b.disabled=true;try{await fn()}catch(e){say(e.message)}finally{b.disabled=false}};return b}
function download(blob,name){const a=document.createElement("a");a.href=URL.createObjectURL(blob);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)}
async function act(d){await request(d);await refresh();say("Atualizado")}
function form(parent,op,label,html,extra={}){
 const f=el(parent,"form");f.innerHTML=html;
 el(f,"button",label).type="submit";
 f.onsubmit=async e=>{
  e.preventDefault();const data=Object.fromEntries(new FormData(f));
  for(const n of f.querySelectorAll("[type=checkbox]"))data[n.name]=n.checked;
  if(data.minutes)data.minutes=Number(data.minutes);
  if(op==="enqueue")data.request_id=crypto.randomUUID();
  const b=f.querySelector("button");b.disabled=true;
  try{await act({op,...data,...extra});if(["research","parser"].includes(op)){navigate("inbox");return}f.reset();if(f===q("#editor form"))showEditor()}
  catch(e){say(e.message)}finally{b.disabled=false}
 };return f
}
function showEditor(r={}){
 const root=q("#editor");root.replaceChildren();
 if(page==="facts"){
  const f=form(root,"fact",r.id?"Salvar edição":"Adicionar",'<textarea name="text" maxlength="500" placeholder="O que a Paty deve lembrar?" required></textarea><label><input name="enabled" type="checkbox"> Usar no chat</label><label><input name="pinned" type="checkbox"> Fixar</label>',{id:r.id});
  f.elements.text.value=r.text||"";f.elements.enabled.checked=!!r.enabled;f.elements.pinned.checked=!!r.pinned;
  if(r.id)button(f,"Cancelar",()=>showEditor());
  const search=el(root,"form");
  search.innerHTML='<input name="text" placeholder="Buscar nas memórias" required><button type="submit">Buscar</button>';
  button(search,"Todas",()=>{search.reset();showList()});
  search.onsubmit=async e=>{
   e.preventDefault();
   try{const {matches}=await request({op:"search",text:search.elements.text.value});if(page==="facts")showList(matches)}
   catch(err){say(err.message)}
  }
 }
 if(page==="goals")form(root,"goal","Agendar",'<textarea required maxlength="4000" name="text" placeholder="Objetivo recorrente"></textarea><label>A cada <input required type="number" min="5" max="525600" value="1440" name="minutes"> min</label><input name="term" placeholder="Alertar se o resultado contiver…" maxlength="100">');
 if(page==="watches")form(root,"watch","Monitorar",'<input type="url" required name="text" placeholder="https://…"><label>A cada <input type="number" name="minutes" required value="60" min="15" max="525600"> min</label>');
 if(page==="research"){
  form(root,"research","Pesquisar e analisar",'<input name="text" required placeholder="Pergunta ou tema"><textarea name="urls" placeholder="https://…"></textarea><textarea name="table" placeholder="Tabela opcional com cabeçalho e colunas separadas por ponto e vírgula"></textarea>');
  el(root,"h2","Criar ou reutilizar um extrator");
  el(root,"p","Um nome novo gera e testa um parser de CSV local. Um nome existente reutiliza a coluna já registrada.");
  form(root,"parser","Extrair coluna",'<input name="name" pattern="[a-z][a-z0-9_]{0,39}" required placeholder="nome_do_extrator"><label>Coluna <input type="number" name="column" value="1" min="1" max="100"></label><textarea name="text" required placeholder="CSV separado por ponto e vírgula"></textarea>');
 }
 if(page==="spaces")form(root,"space","Criar espaço",'<input name="text" required placeholder="Nome do projeto" maxlength="100">');
 if(page==="files"){
  const f=form(root,"studio","Gerar versão",'<input name="title" required placeholder="Título" maxlength="100"><select name="fmt"><option>pdf</option><option>xlsx</option><option>pptx</option><option>docx</option><option>html</option><option>png</option><option>mp4</option></select><textarea maxlength="100000" name="text" required placeholder="Título da seção e conteúdo"></textarea>');
  if(r.body){f.elements.title.value=r.title;f.elements.fmt.value=r.fmt;f.elements.text.value=r.body}
 }
 if(page==="inbox"){
  const f=form(root,"enqueue","Enviar à fila",'<textarea required maxlength="12000" name="text" placeholder="Descreva a tarefa"></textarea>');
  f.elements.text.value=r.text||["title","text","url"].map(k=>shared.get(k)).filter(Boolean).join("\n");
  for(const k of ["title","text","url"])shared.delete(k)
 }
 if(page==="audit")button(root,"Exportar registro JSON",async()=>download(new Blob([JSON.stringify((await request({op:"export"})).audit,null,2)]),"auditoria.json"))
}
function showList(matches){
 const root=q("#list");root.replaceChildren();
 if(page==="research")return;
 const rows=matches?matches.map(id=>state.facts.find(f=>f.id===id)).filter(Boolean).reverse():state[page].slice();
 if(page!=="audit")rows.reverse();
 if(page==="facts")rows.sort((a,b)=>Number(b.pinned)-Number(a.pinned));
 if(!rows.length)el(root,"article","Nenhum registro nesta seção.");
 for(const r of rows){
  const a=el(root,"article");
  if(page==="audit"){
   el(a,"small",new Date(r.stamp).toLocaleString()+" · "+r.actor);
   el(a,"p",r.tool+" · "+r.decision+(r.details==="{}"?"":"  "+r.details));continue
  }
  el(a,"small",new Date(r.created_at).toLocaleString());
  el(a,"p",r.title||r.text);
  const edit=rec=>{showEditor(rec);scrollTo(0,0)};
  if(page==="facts"){
   el(a,"p",(r.pinned?"Fixada · ":"")+r.source+" · "+(r.enabled?"Em uso no chat":"Somente local"));button(a,"Editar",()=>edit(r))
  }
  if(page==="watches")el(a,"p",r.status+" · A cada "+r.interval/60+" min");
  if(page==="goals"){
   el(a,"p",r.status+" · "+(r.enabled?"Próxima verificação prevista em "+new Date(r.due*1000).toLocaleString():"Suspensa"));
   if(r.alert)el(a,"strong",r.alert)
  }
  if(page==="drafts"){
   el(a,"p",r.text+" · "+(r.state||"Pendente"));
   button(a,"Solicitar pelo WhatsApp",async()=>{if(confirm("Enviar o caminho e o conteúdo integral deste arquivo ao WhatsApp configurado?"))await act({op:"whatsapp",mid:r.mid,id:r.id})});continue
  }
  if(r.draft)el(a,"p",r.draft);
  if(page==="inbox")button(a,"Revisar",()=>edit(r));
  if(page==="spaces"){
   for(const role of ["viewer","editor"])button(a,role==="editor"?"Convidar para editar":"Convidar para ler",async()=>{
     const d=await request({op:"invite",id:r.id,role});
     prompt("Quem tiver este link poderá acessar o projeto. Copie e envie somente ao convidado.",d.url)
   });
   button(a,"Revogar convites",()=>act({op:"revoke",id:r.id}));
   for(const i of r.items){
    if(i.task)button(a,(i.done?"✓ ":"○ ")+i.text,()=>act({op:"toggle",id:r.id,item:i.id}));
    else el(a,"p",i.text)
   }
   form(a,"note","Adicionar",'<input required name="text" placeholder="Nota ou tarefa"><label><input name="task" type="checkbox"> Tarefa</label>',{id:r.id})
  }
  if(page==="files"){
   button(a,"Baixar "+r.fmt.toUpperCase()+" · v"+r.version,async()=>{
    const d=await request({op:"download",id:r.id});
    download(new Blob([Uint8Array.from(atob(d.content),c=>c.charCodeAt(0))]),r.title+"-v"+r.version+"."+r.fmt)
   });
   button(a,"Ver e editar conteúdo",async()=>edit({...r,...await request({op:"download",id:r.id})}));continue
  }
  button(a,"Excluir",async()=>{if(confirm("Excluir este registro?"))await act({op:"delete",kind:page==="watches"?"watch":page==="inbox"?"inbox":page.slice(0,-1),id:r.id})}).className="danger"
 }
}
async function refresh(){
 const index=++seq, data=await request();if(index!==seq)return;state=data;
 q("#brief").textContent=state.goals.filter(g=>g.enabled).length+" metas ativas   ·   "+state.goals.filter(g=>g.alert).length+" alertas   ·   "+state.pending+" ações aguardando revisão";
 q("#blind").textContent=state.blind?"Visão pausada · Retomar":"Pausar visão do operador";q("#blind").classList.toggle("active",state.blind);
 showList()
}
q("#blind").onclick=async()=>{try{await act({op:"privacy",blind:!state.blind})}catch(e){say(e.message)}};
function navigate(key){
 page=key;const nav=q("nav");nav.replaceChildren();
 for(const [k,[name]] of Object.entries(pages))button(nav,name,()=>navigate(k)).classList.toggle("active",k===page);
 q("h1").textContent=pages[page][0];q("#hint").textContent=pages[page][1];showEditor();if(state)showList()
}
navigate(page);refresh().catch(e=>say(e.message));
setInterval(()=>{if(!document.hidden&&["audit","goals"].includes(page))refresh().catch(e=>say(e.message))},4000);
