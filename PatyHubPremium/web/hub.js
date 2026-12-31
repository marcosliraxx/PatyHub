"use strict";
/* The workbench lives inside the central shell. No global page or rendering state. */
window.PatyHubWorkspace=(()=>{
 const sections={
  facts:{title:"Memórias",icon:"layers",group:"CONHECIMENTO",description:"Inspecione e edite o que a Paty lembra. Escolha quais fatos podem ser enviados aos provedores de texto nas próximas conversas."},
  goals:{title:"Metas",icon:"activity",group:"TRABALHO AUTÔNOMO",description:"Cadastre objetivos recorrentes. Cada verificação pode consumir créditos; a Central deve permanecer em execução."},
  watches:{title:"Monitoramento",icon:"clock",group:"TRABALHO AUTÔNOMO",description:"Acompanhe alterações em páginas públicas pelo navegador dedicado; as notificações chegam à Entrada. Requer Playwright."},
  research:{title:"Pesquisa e dados",icon:"search",group:"CONHECIMENTO",description:"Compare páginas HTTPS públicas e analise tabelas separadas por ponto e vírgula. Revise as descobertas na Entrada."},
  spaces:{title:"Espaços",icon:"folder",group:"PROJETOS E CRIAÇÃO",description:"Organize notas e tarefas por projeto. O compartilhamento exige configuração de um serviço HTTPS."},
  storage:{title:"Armazenamento",icon:"folder",group:"PROJETOS E CRIAÇÃO",description:"Veja espaço utilizado e possíveis duplicados na pasta autorizada de uma missão, sem alterar arquivos."},
  files:{title:"Estúdio",icon:"file",group:"PROJETOS E CRIAÇÃO",description:"Gere documentos, apresentações, planilhas e outros artefatos locais com versões editáveis."},
  inbox:{title:"Entrada",icon:"chat",group:"TRABALHO AUTÔNOMO",description:"Acompanhe resumos, descobertas e mensagens. Revise o texto antes de o enviar aos provedores autorizados."},
  drafts:{title:"Aprovações",icon:"shield",group:"SEGURANÇA",description:"Revise as ações da Central por missão. O gateway de WhatsApp, quando configurado, pode solicitar aprovação de criações de arquivos."},
  audit:{title:"Auditoria",icon:"check",group:"SEGURANÇA",description:"Consulte e exporte eventos e decisões locais registrados; corpos dos documentos e chaves não são exibidos."}
 };
 const emptyMessages={facts:"Nenhuma memória registrada.",goals:"Nenhuma meta cadastrada.",watches:"Nenhuma página monitorada.",research:"",spaces:"Nenhum espaço criado.",files:"Nenhum artefato criado.",inbox:"Nenhum item na entrada.",drafts:"Nenhuma criação de arquivo aguardando revisão.",audit:"Nenhum evento registrado."};
 const formats={pdf:"PDF",xlsx:"Planilha Excel",pptx:"Apresentação PowerPoint",docx:"Documento Word",html:"Página HTML",png:"Imagem PNG",mp4:"Vídeo MP4"};
 let shared=new URLSearchParams(location.search), sharedText=["title","text","url"].map(k=>shared.get(k)).filter(Boolean).join("\n").slice(0,12000);
 const legacy=location.pathname==="/memory.html";
 const initial=shared.has("title")||shared.has("text")||shared.has("url")?"inbox":legacy?"facts":null;
 if(legacy||initial){try{history.replaceState(null,"","/")}catch(_){}}
 let key=null,root=null,ctx=null,state=null,seq=0,epoch=0,signature="",searchMatches=null,listPending=false,requestCount=0,editRecord=null;
 let storageResult=null;
 const drafts=new Map();
 const el=(parent,tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=String(text);if(cls)n.className=cls;parent.append(n);return n};
 const local=s=>root?.querySelector(s);
 const rowsFor=k=>Array.isArray(state?.[k])?state[k]:[];
 const current=stamp=>stamp===epoch&&root?.isConnected;
 const listIsEditing=()=>Boolean(local(".workbench-list")?.querySelector("form:focus-within,form[data-dirty='true']"));
 const date=v=>{const d=new Date(v);return v&&!isNaN(d.getTime())?d.toLocaleString("pt-BR"):"—"};
 function say(msg,error=false){ctx?.toast(msg,error)}
 function request(body){return ctx.api("/api/v3",body?"POST":"GET",body)}
 function btn(parent,label,fn,variant="secondary",icon=null){
  const b=el(parent,"button",null,variant+" compact");b.type="button";
  if(icon)b.innerHTML=ctx.icon(icon);b.append(document.createTextNode(label));
  b.onclick=async()=>{if(b.disabled)return;b.disabled=true;try{await fn()}catch(e){say(e.message,true)}finally{b.disabled=false}};return b
 }
 function navButton(parent,label,dest,icon="arrow",variant="secondary"){
  return btn(parent,label,()=>ctx.navigate(dest),variant,icon);
 }
 function ask(title,message,fn,label="Confirmar"){ctx.confirm(title,message,fn,label)}
 function download(blob,name){
  const a=document.createElement("a"),url=URL.createObjectURL(blob);a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),5000)
 }
 async function act(data){
  requestCount++;
  try{await request(data);if(root?.isConnected)await refresh(true);say("Atualizado.")}
  finally{requestCount--}
 }
 function form(parent,op,label,html,extra={},onDone=null){
  const f=el(parent,"form",null,"workbench-form");f.innerHTML=html;
  const b=el(f,"button",label,"primary");b.type="submit";
  f.addEventListener("input",()=>{f.dataset.dirty="true"});
  f.onsubmit=async e=>{
   e.preventDefault();if(b.disabled)return;
   const stamp=epoch, origin=key, data=Object.fromEntries(new FormData(f));
   for(const n of f.querySelectorAll("[type=checkbox]"))data[n.name]=n.checked;
   if(data.minutes)data.minutes=Number(data.minutes);
   if(data.column)data.column=Number(data.column);
   if(op==="enqueue")data.request_id=crypto.randomUUID?crypto.randomUUID():Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,"0")).join("");
   b.disabled=true;const labelBefore=b.textContent;b.textContent="Processando…";
   try{
    await act({op,...data,...extra});
    if(!current(stamp)||key!==origin)return;
    f.reset();delete f.dataset.dirty;
    if(onDone)await onDone();
   }catch(err){say(err.message,true)}
   finally{b.disabled=false;b.textContent=labelBefore}
  };return f
 }
 const field=(title,input)=>'<label class="field"><span>'+title+'</span>'+input+'</label>';
 function rememberDraft(){
  if(!root?.isConnected||!key)return;
  const editor=local(".workbench-editor");if(!editor)return;
  const forms=[...editor.querySelectorAll("form[data-dirty='true']")];
  if(forms.length){
   drafts.set(key,{editRecord,values:[...editor.querySelectorAll("form")].map(f=>[...f.elements].filter(n=>n.name).map(n=>[n.name,n.type==="checkbox"?n.checked:n.value])),dirty:[...editor.querySelectorAll("form")].map(f=>f.dataset.dirty==="true")});
  }else drafts.delete(key);
 }
 function restoreDraft(){
  const draft=drafts.get(key);if(!draft)return false;
  showEditor(draft.editRecord||{});
  const forms=[...local(".workbench-editor").querySelectorAll("form")];
  forms.forEach((f,i)=>{for(const [name,value] of draft.values[i]||[]){const n=f.elements[name];if(!n)continue;if(n.type==="checkbox")n.checked=value;else n.value=value}if(draft.dirty[i])f.dataset.dirty="true"});
  return true
 }
 function closeFactEditor(){const editor=local(".workbench-editor");if(!editor)return;editor.replaceChildren();editor.hidden=true;editor.closest(".workbench-layout").classList.add("list-only");editRecord=null;drafts.delete(key);}
 function showEditor(r={}){
  if(!root?.isConnected)return;
  editRecord=r?.id?r:null;
  const editor=local(".workbench-editor"), host=editor.closest(".workbench-layout");editor.replaceChildren();
  host.classList.toggle("list-only",key==="drafts"||key==="audit");
  editor.hidden=key==="drafts"||key==="audit";
  const title=key==="facts"?(r.id?"Editar memória":"Adicionar memória"):key==="goals"?"Nova meta":key==="watches"?"Nova página":key==="research"?"Pesquisar e analisar":key==="spaces"?"Novo espaço":key==="files"?(r.id?"Editar e gerar nova versão":"Gerar artefato"):key==="inbox"?"Enviar à fila":"";
  if(title)el(editor,"h2",title);
  if(key==="facts"){
   const f=form(editor,"fact",r.id?"Salvar":"Adicionar",field("Memória",'<textarea name="text" maxlength="500" placeholder="O que a Paty deve lembrar?" required></textarea>')+'<label class="workbench-check"><input name="enabled" type="checkbox"> Usar nas próximas conversas (pode enviar a provedores autorizados)</label><label class="workbench-check"><input name="pinned" type="checkbox"> Fixar no topo</label>',{id:r.id},()=>closeFactEditor());
   f.elements.text.value=r.text||"";f.elements.enabled.checked=!!r.enabled;f.elements.pinned.checked=!!r.pinned;
   btn(f,"Cancelar",()=>closeFactEditor());
   if(r.id)f.dataset.dirty="true";
  }
  if(key==="goals"){
   form(editor,"goal","Agendar meta",field("Objetivo recorrente",'<textarea required maxlength="4000" name="text" placeholder="Ex.: acompanhar notícias de um tema"></textarea>')+field("Intervalo (minutos)",'<input required type="number" min="5" max="525600" value="1440" name="minutes">')+field("Alerta se o resultado contiver (opcional)",'<input name="term" placeholder="Palavra ou frase" maxlength="100">'),{},()=>{drafts.delete(key);showEditor()});
   const a=el(editor,"div",null,"buttonset");btn(a,"Permissões",()=>ctx.navigate("settings"),"secondary","activity");
   el(editor,"p","Excluir uma meta não cancela tarefas que ela já colocou na fila.","small muted");
  }
  if(key==="watches"){
   form(editor,"watch","Monitorar página",field("Endereço público HTTPS",'<input type="url" required name="text" placeholder="https://…">')+field("Intervalo (minutos)",'<input type="number" name="minutes" required value="60" min="15" max="525600">'),{},()=>{drafts.delete(key);showEditor()});
  }
  if(key==="research"){
   form(editor,"research","Pesquisar e analisar",field("Pergunta ou tema",'<input name="text" required placeholder="O que deseja descobrir?">')+field("Endereços HTTPS (um por linha)",'<textarea name="urls" placeholder="https://…"></textarea>')+field("Tabela opcional",'<textarea name="table" placeholder="Cabeçalho;Coluna 2"></textarea>'),{},()=>{drafts.delete(key);ctx.navigate("inbox")});
   el(editor,"h2","Extrator local de coluna");
   el(editor,"p","Registre ou reutilize um extrator de CSV. O resultado será salvo na Entrada.","small muted");
   form(editor,"parser","Extrair coluna",field("Nome",'<input name="name" pattern="[a-z][a-z0-9_]{0,39}" required placeholder="nome_do_extrator">')+field("Coluna",'<input type="number" name="column" value="1" min="1" max="100" required>')+field("CSV separado por ponto e vírgula",'<textarea name="text" required></textarea>'),{},()=>{drafts.delete(key);ctx.navigate("inbox")});
  }
  if(key==="spaces")form(editor,"space","Criar espaço",field("Nome do projeto",'<input name="text" required maxlength="100" placeholder="Ex.: Lançamento do produto">'),{},()=>{drafts.delete(key);showEditor()});
  if(key==="storage"){
   el(editor,"h2","Análise local");
   el(editor,"p","Escolha uma missão com leitura autorizada. Os metadados e a comparação SHA-256 ficam somente nesta Central, sem envio a provedores ou ao painel móvel.","muted");
   const f=el(editor,"form",null,"workbench-form");
   f.innerHTML=field("Missão autorizada",'<select name="mission" required><option value="">Carregando…</option></select>')+'<label class="workbench-check"><input name="duplicates" type="checkbox" checked> Comparar duplicados por conteúdo (até 64 MB)</label>';
   el(f,"p","Somente leitura. Até 2.500 arquivos, 6.000 itens ou 8 segundos, com indicação de análise parcial. Arquivos sensíveis, links e pastas do sistema são ignorados.","small muted");
   const b=el(f,"button","Analisar pasta autorizada","primary");b.type="submit";
   f.onsubmit=async e=>{e.preventDefault();if(b.disabled||!f.elements.mission.value)return;
    const stamp=epoch;b.disabled=true;b.textContent="Analisando localmente…";requestCount++;
    const select=f.elements.mission, selected=select.value, label=select.options[select.selectedIndex]?.textContent;
    storageResult=null;select.disabled=true;showList(true);
    try{const result=await request({op:"inspect_storage",id:selected,duplicates:f.elements.duplicates.checked});if(current(stamp)&&key==="storage"){storageResult={...result.storage,projectLabel:label};showList(true)}}catch(err){if(current(stamp))say(err.message,true)}finally{requestCount--;select.disabled=false;b.disabled=false;b.textContent="Analisar pasta autorizada";if(current(stamp)&&key==="storage")showList(true)}
   };
   f.elements.mission.addEventListener("change",()=>{storageResult=null;showList(true)});
   updateStorageProjects();
  }
  if(key==="files"){
   el(editor,"p","Uma primeira linha por seção como título; separe as seções por --- em uma linha. PNG usa a primeira seção; MP4 sem áudio exibe até 12 seções. No Excel use ponto e vírgula entre colunas e fórmulas simples permitidas.","small muted");
   const opts=Object.entries(formats).map(([v,t])=>'<option value="'+v+'">'+t+'</option>').join("");
   const f=form(editor,"studio","Gerar nova versão",field("Título",'<input name="title" required maxlength="100" placeholder="Nome do arquivo">')+field("Formato",'<select name="fmt">'+opts+'</select>')+field("Conteúdo",'<textarea maxlength="100000" name="text" required placeholder="Título da seção e conteúdo" rows="8"></textarea>'),{},()=>{drafts.delete(key);showEditor()});
   if(r.body!=null){f.elements.title.value=r.title||"";f.elements.fmt.value=r.fmt||"pdf";f.elements.text.value=r.body;f.dataset.dirty="true";btn(f,"Cancelar edição",()=>{drafts.delete(key);showEditor()})}
  }
  if(key==="inbox"){
   const f=form(editor,"enqueue","Enviar à fila",field("Tarefa revisada",'<textarea required maxlength="12000" name="text" placeholder="Descreva a tarefa ou revise o texto compartilhado"></textarea>'),{},()=>{drafts.delete(key);showEditor()});
   f.elements.text.value=r.text||sharedText;
   if(f.elements.text.value)f.dataset.dirty="true";
   sharedText="";
   if(r.text)btn(f,"Limpar revisão",()=>{drafts.delete(key);showEditor()});
   el(editor,"p","Ao enviar, os provedores configurados poderão receber este texto. Evite senhas, códigos e dados desnecessários.","small muted");
  }
 }
 function edit(r){showEditor(r);local(".workbench-editor")?.scrollIntoView({block:"start",behavior:"instant"});local(".workbench-editor input:not([type=checkbox]), .workbench-editor textarea")?.focus({preventScroll:true})}
 const mime={pdf:"application/pdf",xlsx:"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",pptx:"application/vnd.openxmlformats-officedocument.presentationml.presentation",docx:"application/vnd.openxmlformats-officedocument.wordprocessingml.document",html:"text/html;charset=utf-8",png:"image/png",mp4:"video/mp4"};
 function bytes(data){return Uint8Array.from(atob(data.content),c=>c.charCodeAt(0))}
 async function shareInvite(r,role){
  const result=await request({op:"invite",id:r.id,role});
  // Only expose the link after generating it with explicit click; no automatic sending.
  ctx.modal("Convite de espaço",'<p class="muted">Quem possuir este link poderá acessar o espaço. Copie e compartilhe somente com o convidado.</p><label class="field"><span>Link do convite</span><textarea id="workbenchInvite" readonly rows="3">'+ctx.escape(result.url)+'</textarea></label>',null,"Fechar","ESPAÇOS");
  const t=document.getElementById("workbenchInvite");t?.focus();t?.select();
 }
 function updateStorageProjects(){
  const select=local('.workbench-editor select[name="mission"]');if(!select)return;
  const selected=select.value;select.replaceChildren();
  const options=Array.isArray(state?.storage_projects)?state.storage_projects:[];
  const first=el(select,"option",state?(options.length?"Selecione uma missão":"Nenhuma missão com leitura autorizada"):"Carregando…");first.value="";
  for(const p of options){const item=el(select,"option",p.title+" · "+p.workspace);item.value=p.id;}
  if(options.some(p=>p.id===selected))select.value=selected;
 }
 function storageSize(n){let value=Number(n)||0;const units=["B","KB","MB","GB","TB"];let i=0;while(value>=1024&&i<4){value/=1024;i++}return value.toLocaleString("pt-BR",{maximumFractionDigits:i?1:0})+" "+units[i]}
 function showStorage(list){
  updateStorageProjects();list.replaceChildren();el(list,"h2","Resultado da análise");
  if(!storageResult){el(list,"p",requestCount?"Analisando pasta…":"Selecione uma missão e inicie a análise.","muted");return}
  const r=storageResult;
  el(list,"p",r.projectLabel||"Missão selecionada","small muted linewrap");
  el(list,"p",r.partial?"Análise parcial: "+r.limits.join(", "):"Análise concluída dentro dos limites.",r.partial?"notice warn":"notice");
  el(list,"p",r.files+" arquivos · "+storageSize(r.bytes)+" · "+r.excluded+" item(ns) protegido(s)/excluído(s) · "+r.unavailable+" indisponível(is)","linewrap");
  const block=(title,rows,describe)=>{el(list,"h3",title);const ul=el(list,"ul",null,"workbench-records");if(!rows.length){el(ul,"li","Nenhum item confirmado.","muted");return}for(const row of rows)el(ul,"li",describe(row),"linewrap")};
  block("Tipos por espaço",r.extensions,x=>x.extension+" · "+x.files+" arquivos · "+storageSize(x.bytes));
  block("Maiores arquivos",r.largest,x=>x.path+" · "+storageSize(x.bytes));
  if(r.duplicates_requested){el(list,"h3","Duplicados confirmados por SHA-256");el(list,"p",r.duplicate_groups_detected+" grupo(s) · "+storageSize(r.potential_bytes)+" de cópias adicionais potenciais · "+storageSize(r.bytes_compared)+" comparados. Nada foi apagado.","muted");
   if(!r.duplicates.length)el(list,"p","Nenhum grupo confirmado dentro dos limites.","muted");
   for(const group of r.duplicates){const card=el(list,"article",null,"workbench-record");el(card,"strong",group.copies_detected+" cópias · "+storageSize(group.bytes)+" por arquivo");const ul=el(card,"ul");for(const path of group.paths)el(ul,"li",path,"linewrap")}
  }
 }
 function showList(force=false){
  const list=local(".workbench-list");if(!list)return;
  if(key==="research"){
   list.replaceChildren();el(list,"h2","Onde ficam os resultados?");el(list,"p","Pesquisa e extração criam registros na Entrada. Consulte, revise e encaminhe o conteúdo que desejar.","muted");navButton(list,"Abrir Entrada","inbox","chat");return;
  }
  const all=rowsFor(key), matches=key==="facts"&&searchMatches;
  const filtered=matches?all.filter(r=>matches.some(id=>String(id)===String(r.id))):all;
  let next=filtered.slice();if(key!=="audit")next.reverse();if(key==="facts")next.sort((a,b)=>Number(b.pinned)-Number(a.pinned));
  const sig=JSON.stringify([key,Boolean(state),next,searchMatches]);
  if(!force&&signature===sig&&!listPending)return;
  if(!force&&listIsEditing()){listPending=true;return}
  signature=sig;listPending=false;list.replaceChildren();
  const head=el(list,"div",null,"panel-head");el(head,"h2",key==="audit"?"Linha do tempo":key==="drafts"?"Criações para aprovação":key==="inbox"?"Itens recebidos":key==="files"?"Artefatos gerados":"Registros");
  const tools=el(head,"div",null,"buttonset");el(tools,"span",String(next.length)+" registro(s)","badge");
  if(key==="audit")btn(tools,"Exportar JSON",async()=>{const d=await request({op:"export"});download(new Blob([JSON.stringify(d.audit,null,2)],{type:"application/json"}),"patyhub-auditoria.json")},"secondary","download");
  if(key==="drafts")navButton(tools,"Todas as missões","missions","missions");
  if(!state){el(list,"p","Carregando registros…","muted");return}
  if(!next.length){const empty=el(list,"div",null,"empty");empty.innerHTML=ctx.icon(sections[key].icon);el(empty,"h3",matches?"Nenhuma memória corresponde à busca.":emptyMessages[key]);return}
  const cards=el(list,"div",null,key==="audit"?"workbench-records workbench-audit":"workbench-records");
  for(const r of next){
   const a=el(cards,"article",null,"workbench-record");
   const info=el(a,"div",null,"workbench-record-meta");
   el(info,"small",date(key==="audit"?r.stamp:r.created_at),"muted");
   if(key==="audit"){
    el(info,"span",r.decision||"Evento","badge");el(a,"h3",(r.actor||"Sistema")+" · "+(r.tool||"Ação"));if(r.details&&r.details!=="{}")el(a,"p",typeof r.details==="string"?r.details:JSON.stringify(r.details),"linewrap");continue
   }
   el(a,"h3",r.title||r.text||"Registro","linewrap");
   const controls=el(a,"div",null,"buttonset");
   if(key==="facts"){el(info,"span",r.enabled?"Em uso no chat":"Somente local",r.enabled?"badge good":"badge");if(r.pinned)el(info,"span","Fixada","badge active");if(r.source)info.title=String(r.source);btn(controls,"Editar",()=>edit(r),"secondary","edit")}
   if(key==="watches"){el(info,"span",r.status||"Monitorando","badge");el(a,"p","A cada "+(r.interval/60)+" min","small muted")}
   if(key==="goals"){el(info,"span",r.status||(r.enabled?"Ativa":"Suspensa"),r.enabled?"badge active":"badge");el(a,"p",r.enabled&&r.due?"Próxima verificação prevista: "+date(r.due*1000):"Suspensa ou sem previsão","small muted");if(r.alert)el(a,"strong",r.alert,"linewrap")}
   if(key==="drafts"){
    el(info,"span",r.state||"Pendente","badge pending");if(r.text&&r.text!==r.title)el(a,"p",r.text,"linewrap");
    btn(controls,"Abrir missão",()=>ctx.openMission(r.mid,"actions"),"primary","missions");
    btn(controls,"Solicitar pelo WhatsApp",()=>ask("Solicitar aprovação","Enviar o caminho e o conteúdo integral deste arquivo ao WhatsApp configurado? O acesso expira em 10 minutos.",()=>act({op:"whatsapp",mid:r.mid,id:r.id}),"Solicitar"),"secondary","send");continue
   }
   if(r.draft)el(a,"p",r.draft,"linewrap");
   if(key==="inbox"){if(r.channel)el(info,"span",r.channel,"badge");if(r.text&&r.text!==r.title)el(a,"p",r.text,"linewrap");btn(controls,"Revisar e encaminhar",()=>edit(r),"primary","edit")}
   if(key==="spaces"){
    btn(controls,"Convidar para ler",()=>shareInvite(r,"viewer"),"secondary","team");btn(controls,"Convidar para editar",()=>shareInvite(r,"editor"),"secondary","edit");
    btn(controls,"Revogar convites",()=>ask("Revogar convites","As pessoas convidadas perderão o acesso a este espaço.",()=>act({op:"revoke",id:r.id}),"Revogar"),"secondary","shield");
    const items=el(a,"div",null,"workbench-space-items");
    for(const i of (Array.isArray(r.items)?r.items:[])){if(i.task)btn(items,(i.done?"✓ ":"○ ")+i.text,()=>act({op:"toggle",id:r.id,item:i.id}),"secondary");else el(items,"p",i.text,"linewrap")}
    form(a,"note","Adicionar nota ou tarefa",field("Texto",'<input required name="text" placeholder="Nota ou tarefa">')+'<label class="workbench-check"><input name="task" type="checkbox"> Tarefa</label>',{id:r.id});
   }
   if(key==="files"){
    el(info,"span",(formats[r.fmt]||r.fmt)+" · v"+r.version,"badge active");
    btn(controls,"Baixar",async()=>{const d=await request({op:"download",id:r.id});download(new Blob([bytes(d)],{type:mime[r.fmt]||"application/octet-stream"}),r.title+"-v"+r.version+"."+r.fmt)},"primary","download");
    btn(controls,"Ver e editar conteúdo",async()=>{const stamp=epoch,d=await request({op:"download",id:r.id});if(current(stamp))edit({...r,...d})},"secondary","edit");
    // Text/source preview stays in the editor; generated HTML is never evaluated.
    continue
   }
   const kind={facts:"fact",goals:"goal",watches:"watch",spaces:"space",inbox:"inbox"}[key];
   if(kind)btn(controls,"Excluir",()=>ask("Excluir registro","Excluir este registro local? A exclusão não altera cópias anteriores nem tarefas já iniciadas.",()=>act({op:"delete",kind,id:r.id}),"Excluir"),"dangerbutton","trash")
  }
 }
 function refreshMetrics(){
  const target=local(".workbench-metrics");if(!target)return;
  const values=[["Metas ativas",rowsFor("goals").filter(r=>r.enabled).length,"activity"],["Alertas de metas",rowsFor("goals").filter(r=>r.alert).length,"alert"],["Ações pendentes",state?.pending??0,"shield"]];
  target.replaceChildren();for(const [title,value,icon] of values){const item=el(target,"div",null,"workbench-metric");const art=el(item,"span",null,"avatar");art.innerHTML=ctx.icon(icon);const copy=el(item,"div");el(copy,"strong",state?value:"—");el(copy,"small",title,"muted")}
 }
 async function refresh(force=false){
  if(!root?.isConnected)return;
  // GesTIX PageDataLoad: old reads cannot publish either data or failure.
  const index=++seq,stamp=epoch;
  try{
   const data=await request();if(index!==seq||!current(stamp))return;state=data;const error=local(".workbench-error");if(error){error.hidden=true;error.textContent=""}
   refreshMetrics();showList(force);
  }catch(e){if(index===seq&&current(stamp)){const error=local(".workbench-error");if(error){error.hidden=false;error.textContent=e.message||"Não foi possível carregar registros."}}}
 }
 function mount(target,page,context){
  if(!sections[page])return;
  if(root?.isConnected&&key===page&&root.parentNode===target)return;
  deactivate();key=page;ctx=context;epoch++;signature="";searchMatches=null;listPending=false;editRecord=null;
  target.replaceChildren();root=el(target,"section",null,"workbench-page");root.dataset.workspacePage=key;
  if(key==="facts"){
   const toolbar=el(root,"div",null,"memory-toolbar");
   const search=el(toolbar,"form",null,"memory-search");search.innerHTML='<input type="search" name="text" placeholder="Buscar memórias" aria-label="Buscar memórias"><button type="submit" class="secondary compact">Buscar</button>';
   search.onsubmit=async e=>{e.preventDefault();const stamp=epoch;try{const text=search.elements.text.value.trim();if(!text){searchMatches=null;showList(true);return}const result=await request({op:"search",text});if(current(stamp)&&key==="facts"){searchMatches=Array.isArray(result.matches)?result.matches:[];showList(true)}}catch(err){say(err.message,true)}};
   search.elements.text.addEventListener("input",()=>{if(!search.elements.text.value.trim()){searchMatches=null;showList(true)}});
   btn(toolbar,"Adicionar",()=>edit({}),"primary","plus");
  }else{
   const title=el(root,"div",null,"section-heading page-intro"), copy=el(title,"div");
   el(copy,"h1",sections[key].title,"sr-only");el(copy,"p",sections[key].description,"muted");
   const tools=el(title,"div",null,"buttonset");btn(tools,"Atualizar",()=>refresh(true),"secondary","refresh");

   el(root,"div",null,"workbench-metrics");
  }
  el(root,"div",null,"notice warn workbench-error").hidden=true;
  const layout=el(root,"div",null,"workbench-layout");
  el(layout,"div",null,"panel workbench-editor");el(layout,"div",null,"panel workbench-list");
  if(!restoreDraft()){if(key==="facts")closeFactEditor();else showEditor();}
  refreshMetrics();showList(true);void refresh(false);
 }
 function deactivate(){if(root?.isConnected)rememberDraft();if(key==="storage")storageResult=null;root=null;key=null;epoch++;seq++}
 function quickLinks(){return Object.entries(sections).map(([id,s])=>({id,title:s.title,icon:s.icon,group:s.group}))}
 setInterval(()=>{if(!document.hidden&&root?.isConnected&&!requestCount&&["facts","goals","watches","inbox","drafts","audit","spaces","files"].includes(key))void refresh(false)},6000);
 return {sections,initial,isPage:p=>Object.hasOwn(sections,p),mount,deactivate,quickLinks,refresh};
})();
