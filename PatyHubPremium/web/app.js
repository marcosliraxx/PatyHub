"use strict";
const $ = s => document.querySelector(s);
const esc = v => String(v ?? "").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const icons={
  dashboard:'<rect x="3" y="3" width="7" height="7" rx="1.4"/><rect x="14" y="3" width="7" height="7" rx="1.4"/><rect x="3" y="14" width="7" height="7" rx="1.4"/><rect x="14" y="14" width="7" height="7" rx="1.4"/>',
  missions:'<rect x="3" y="7" width="18" height="14" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 12h18M10 12v2h4v-2"/>',
  user:'<circle cx="12" cy="8" r="4"/><path d="M4 21v-2a8 8 0 0 1 16 0v2"/>',
  team:'<path d="M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M22 21v-2a4 4 0 0 0-3-3.9"/><circle cx="10" cy="7" r="4"/><path d="M16 3.3a4 4 0 0 1 0 7.4"/>',
  providers:'<rect x="3" y="4" width="18" height="6" rx="1.8"/><rect x="3" y="14" width="18" height="6" rx="1.8"/><path d="M6 7h.01M6 17h.01M10 7h7M10 17h7"/>',
  settings:'<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1-2 2-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5v.2h-2.9v-.2a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1-2-2 .1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H5.8v-2.9H6a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.8l-.1-.1 2-2 .1.1a1.7 1.7 0 0 0 1.8.3 1.7 1.7 0 0 0 1-1.5V5h2.9v.2a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1 2 2-.1.1a1.7 1.7 0 0 0-.3 1.8 1.7 1.7 0 0 0 1.5 1h.2v2.9h-.2a1.7 1.7 0 0 0-1.5 1Z" transform="translate(-1.3 -1.3)"/>',
  minimize:'<path d="M5 17h14"/>',maximize:'<rect x="4" y="4" width="16" height="16" rx="2"/>',
  collapse:'<path d="m15 6-6 6 6 6M4 4v16"/>',expand:'<path d="m9 6 6 6-6 6M20 4v16"/>',
  plus:'<path d="M12 5v14M5 12h14"/>',close:'<path d="m6 6 12 12M18 6 6 18"/>',menu:'<path d="M4 6h16M4 12h16M4 18h16"/>',refresh:'<path d="M20 7v5h-5M4 17v-5h5"/><path d="M6 8a7 7 0 0 1 11-2l3 6m-16 0 3 6a7 7 0 0 0 11-2"/>',
  arrow:'<path d="M5 12h14m-6-6 6 6-6 6"/>',back:'<path d="M19 12H5m6-6-6 6 6 6"/>',check:'<path d="m5 12 4 4L19 6"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',activity:'<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  robot:'<rect x="4" y="7" width="16" height="13" rx="3"/><path d="M12 3v4M8 12h.01M16 12h.01M9 16h6M2 11v5M22 11v5"/>',
  shield:'<path d="m12 3 8 4v5c0 4-3 7-8 9-5-2-8-5-8-9V7l8-4Z"/><path d="m9 12 2 2 4-4"/>',
  eye:'<path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6Z"/><circle cx="12" cy="12" r="2.5"/>',
  search:'<circle cx="10.5" cy="10.5" r="6"/><path d="m15 15 4 4"/>',edit:'<path d="m14 5 5 5M4 20l5-1L20 8l-5-5L4 14l-1 6Z"/>',
  trash:'<path d="M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7"/>',
  folder:'<path d="M3 6h7l2 3h9v11H3z"/>',file:'<path d="M6 3h8l4 4v14H6zM14 3v5h4M9 13h6M9 17h6"/>',
  play:'<path d="m8 5 12 7-12 7z"/>',pause:'<path d="M9 5v14M15 5v14"/>',stop:'<rect x="6" y="6" width="12" height="12" rx="1"/>',
  download:'<path d="M12 3v12m-5-5 5 5 5-5M4 17v4h16v-4"/>',browser:'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M6 6.5h.01M9 6.5h.01"/>',
  terminal:'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="m7 9 3 3-3 3M13 15h4"/>',
  info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',alert:'<path d="M12 3 2 20h20L12 3Z"/><path d="M12 9v4m0 3h.01"/>',
  layers:'<path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5"/>',
  key:'<circle cx="7.5" cy="13" r="4.5"/><path d="m11 10 8-8 3 3-3 3-2-2m-1 3 2 2"/>', network:'<circle cx="12" cy="6" r="3"/><circle cx="5" cy="18" r="3"/><circle cx="19" cy="18" r="3"/><path d="M12 9v3m-7 3v-3h14v3"/>',
  chat:'<path d="M20 11.5a8 8 0 0 1-8 8 9.7 9.7 0 0 1-3.2-.6L4 21l1.3-4.6A8 8 0 1 1 20 11.5Z"/><path d="M8 11.5h.01M12 11.5h.01M16 11.5h.01"/>',
  mic:'<rect x="9" y="3" width="6" height="12" rx="3"/><path d="M5 11v1a7 7 0 0 0 14 0v-1M12 19v3M9 22h6"/>',
  send:'<path d="m3 4 18 8-18 8 3-8-3-8Zm3 8h15"/>',
  speaker:'<path d="M3 9h4l5-4v14l-5-4H3zM16 8a6 6 0 0 1 0 8m2-11a10 10 0 0 1 0 14"/>',
  sparkle:'<path d="m12 2 2.7 7.3L22 12l-7.3 2.7L12 22l-2.7-7.3L2 12l7.3-2.7L12 2Z"/>'
};
function ico(name){return '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">'+(icons[name]||icons.info)+'</svg>'}
const VERSION = document.querySelector("meta[name=paty-version]")?.content||"4.0.34";
const TOKEN = $('meta[name="paty-token"]').content;
let data={providers:[],catalogue:[],agents:[],missions:[],settings:{},platform:{},chats:[],assistant_profile:{}}, mission=null, page=window.PatyHubWorkspace.initial||"chat", missionId=null, missionTab="runs";
const chatFollow=new Set(),deletedChats=new Set();
let chatId=null,chat=null,chatSelected=false,chatDrafts=new Map(),chatJobs=new Map(),chatApprovals=new Map(),chatErrors=new Map(),chatPreparing=false,chatSpeaking=false,chatRecognition=null;
let dictationAllowed=false,speechAllowed=false,voiceSession=null,voiceSequence=0,dictationState="";
let providerGrants=[],grantsLoaded=false,realtimeSession=null,realtimeSequence=0,computerConfig=null,modelFallbackConfig=null,autonomyConfig=null,operatorPrivacy=null;
let pilotMode=false,pilotChanging=false; // authorization state is read from computerConfig, not a forced execution toggle
let chatHistorySearch="",chatHistoryMatches=null,chatHistoryEpoch=0,chatHistoryTimer=null;
let searchTerm="", missionFilter="", busy=false, online=false, lastRender="", modalSubmit=null, interval=null;
let neuralTelemetryBusy=false,neuralTelemetry=null;
const pages={"account-profile":"Perfil","account-plan":"Plano",chat:"Conversas",control:"Configurações",history:"Histórico",overview:"Painel",missions:"Tarefas",agents:"Agentes",providers:"Provedores",resources:"Recursos",settings:"Permissões",autonomy:"Fila","remote-open":"Portal","security-open":"Segurança","uninstall-open":"Desinstalar",...Object.fromEntries(window.PatyHubWorkspace.quickLinks().map(x=>[x.id,x.title]))};
const statusMap={
  rascunho:["Rascunho",""],planejando:["Planejando","active"],executando:["Executando","active"],sintetizando:["Sintetizando","active"],aplicando:["Aplicando","active"],
  pausada:["Pausada","paused"],cancelando:["Cancelando","pending"],cancelada:["Cancelada","bad"],interrompida:["Interrompida","pending"],aguardando_acoes:["Aguardando ações","pending"],
  concluida:["Concluída","good"],concluido:["Concluído","good"],falhou:["Falhou","bad"],aguardando:["Aguardando",""],cancelado:["Cancelado","bad"],interrompido:["Interrompido","pending"],
  pendente:["Pendente","pending"],bloqueada:["Bloqueada","bad"],recusada:["Recusada","bad"],incerta:["Incerta","pending"],aprovada:["Aprovada","good"],erro:["Erro","bad"],completed:["Concluído","good"],enabled:["Ativo","good"],disabled:["Inativo",""]
};
const activeStatuses=new Set(["planejando","executando","sintetizando","aplicando","cancelando"]);
const actionNames={listar:"Listar arquivos",ler:"Ler arquivo",criar:"Criar arquivo",editar:"Editar arquivo",pasta:"Criar pasta",abrir:"Abrir navegador",navegar:"Navegar em página",interagir:"Interagir com página",aplicativo:"Abrir aplicativo",validar:"Validar sintaxe de arquivo"};
const actionIcons={listar:"folder",ler:"file",criar:"plus",editar:"edit",pasta:"folder",abrir:"browser",navegar:"browser",interagir:"browser",aplicativo:"terminal",validar:"check"};
const fmt = v => {if(!v)return "—";const dt=new Date(v);return isNaN(dt.getTime())?String(v):dt.toLocaleString("pt-BR",{dateStyle:"short",timeStyle:"short"})};
const str = v => typeof v==="string"?v:v==null?"":JSON.stringify(v,null,2);
const titleOf = s => statusMap[s]?.[0] || String(s||"Desconhecido").replace(/_/g," ");
function badge(s){const p=statusMap[s]||[titleOf(s),""];return '<span class="badge '+p[1]+'">'+esc(p[0])+'</span>'}
function button(label,icon,action,cl="secondary",extra="",disabled=false){return '<button type="button" class="'+cl+'" data-action="'+esc(action)+'" '+extra+(disabled?" disabled":"")+'>'+ico(icon)+esc(label)+'</button>'}
function ib(label,icon,action,extra=""){return '<button type="button" class="iconbutton" title="'+esc(label)+'" aria-label="'+esc(label)+'" data-action="'+esc(action)+'" '+extra+'>'+ico(icon)+'</button>'}
function missionIcon(label,icon,action,extra="",disabled=false){return '<button type="button" class="iconbutton mission-action" title="'+esc(label)+'" aria-label="'+esc(label)+'" data-action="'+esc(action)+'" '+extra+(disabled?" disabled":"")+'>'+ico(icon)+'</button>'}
function idAttr(id){return 'data-id="'+esc(id)+'"'}
function empty(icon,title,description,buttons=""){return '<div class="empty">'+ico(icon)+'<h3>'+esc(title)+'</h3><p>'+esc(description)+'</p>'+(buttons?'<div class="buttonset">'+buttons+'</div>':"")+'</div>'}
function note(txt,warn=false){return '<div class="notice'+(warn?" warn":"")+'">'+ico(warn?"alert":"info")+'<span>'+esc(txt)+'</span></div>'}
function panel(title,sub,inner,actions="",extra=""){return '<section class="panel '+extra+'"><header class="panel-head"><div><h2>'+esc(title)+'</h2>'+(sub?'<small>'+esc(sub)+'</small>':"")+'</div>'+actions+'</header>'+inner+'</section>'}
function heading(title,sub,actions=""){return '<div class="section-heading page-intro"><h1 class="sr-only">'+esc(title)+'</h1>'+(sub?'<p class="muted">'+esc(sub)+'</p>':"")+(actions?'<div class="buttonset">'+actions+'</div>':"")+'</div>'}
function tabFace(icon,label){return ico(icon)+'<span class="page-tab-label">'+esc(label)+'</span>';}
function lookupProvider(id){return data.providers.find(p=>String(p.id)===String(id))}
function providerName(id){return lookupProvider(id)?.name||"Provedor da tarefa"}
function safeData(a){return Array.isArray(a)?a:[]}
function findMission(id){return data.missions.find(m=>String(m.id)===String(id))}
function findAgent(id){return data.agents.find(a=>String(a.id)===String(id))}
function findAction(id){return safeData(mission?.actions).find(a=>String(a.id)===String(id))}
function toast(message,error=false){
  const d=document.createElement("div");d.className="toast"+(error?" error":"");d.innerHTML=ico(error?"alert":"check")+'<div class="grow">'+esc(message)+'</div><button type="button" class="close" aria-label="Fechar">'+ico("close")+'</button>';
  d.querySelector(".close").addEventListener("click",()=>d.remove());$("#toastStack").append(d);
  setTimeout(()=>d.remove(),error?8500:4500);
}
function lockAccountShell(){window.PatyOverlay?.close();window.PatyLocalVoice?.stop?.();window.PatyVision?.stop?.();window.stage?.stop();const shell=$("#shell");if(shell)shell.hidden=true;try{$("#modal")?.close()}catch(e){}location.replace("/access");}
function setOnline(ok){online=ok;const health=$("#health"),label=$("#connection"),description=ok?"Central local conectada":"Central local sem conexão";health.className="connection-dot "+(ok?"online":"offline");health.title=description;if(label.textContent!==description)label.textContent=description;}
async function api(path,method="GET",payload=undefined,signal=undefined){
  const opts={method,headers:{"X-Paty-Token":TOKEN,"Accept":"application/json"},cache:"no-store",signal};
  if(payload!==undefined){opts.headers["Content-Type"]="application/json";opts.body=JSON.stringify(payload)}
  let response;
  try{response=await fetch(path,opts)}catch(e){if(signal?.aborted)throw Error("Tempo de espera encerrado.");setOnline(false);throw Error("Não foi possível conectar à central local. Verifique se o PatyHub está em execução.")}
  let result;try{result=await response.json()}catch(e){throw Error("Resposta inválida da central local.")}
  if(result?.account_required===true){lockAccountShell();throw Error("Confirme tua conta PatyHub para continuar.");}
  if(response.status===401&&result?.login_required===true){location.replace("/login");throw Error("Faça login na Central.");}
  if(!response.ok||result?.ok===false){throw Error(str(result?.error)||("A central retornou o código "+response.status))}
  setOnline(true);
  return result;
}
async function post(path,body,message){const result=await api(path,"POST",body);if(message)toast(message);return result;}
async function timedPost(path,body,ms=10000){
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),ms);
  try{return await api(path,"POST",body,controller.signal)}finally{clearTimeout(timer)}
}
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const navGroups=[
  ["central","Central","dashboard",[["chat","chat"],["overview","dashboard"],["missions","missions"],["autonomy","activity"]]],
  ["work","Trabalho","team",[["agents","team"],["goals","activity"],["watches","clock"],["inbox","chat"]]],
  ["knowledge","Conhecimento","layers",[["research","search"],["spaces","folder"],["files","file"],["storage","folder"]]],
  ["security","Controle","shield",[["drafts","check"],["audit","shield"]]],
  ["config","Configurações","settings",[["control","settings"],["providers","providers"],["resources","download"],["facts","layers"],["history","clock"],["settings","shield"],["security-open","shield"],["uninstall-open","settings"]]]
];
let expandedNav=new Set(["central"]),lastNavPage=null;
try{const saved=JSON.parse(localStorage.getItem("patyhub-nav-groups")||"null");if(Array.isArray(saved))expandedNav=new Set(saved.filter(id=>navGroups.some(g=>g[0]===id)).slice(0,1))}catch(e){}
function saveNav(){try{localStorage.setItem("patyhub-nav-groups",JSON.stringify([...expandedNav]))}catch(e){}}
function toggleNavGroup(id){if(!navGroups.some(g=>g[0]===id))return;const wasOpen=expandedNav.has(id);expandedNav.clear();if(!wasOpen)expandedNav.add(id);saveNav();renderNav()}
function renderNav(){
  const count=data.missions.filter(m=>activeStatuses.has(m.status)).length;
  const selectedPage=page==="detail"?"missions":page;
  if(lastNavPage!==selectedPage){
    lastNavPage=selectedPage;
    const group=navGroups.find(g=>g[3].some(([name])=>name===selectedPage));if(group){expandedNav.clear();expandedNav.add(group[0]);saveNav()}
  }
  const focus=window.PatyCompanion?.mode?.()==="focus";
  const area=centralArea(selectedPage);
  let markup=(focus?navGroups.filter(g=>!["central","config"].includes(g[0])):navGroups).map(([id,title,groupIcon,items])=>{
    const open=expandedNav.has(id),activeGroup=items.some(([name])=>name===selectedPage);
    return '<section class="nav-section"><button class="nav-section-toggle'+(activeGroup?' selected':'')+'" data-action="nav-group" data-id="'+id+'" type="button" aria-expanded="'+open+'" aria-controls="nav-'+id+'">'+ico(groupIcon)+'<span>'+title+'</span><span class="nav-chevron" aria-hidden="true">⌄</span></button><div class="navgroup" id="nav-'+id+'"'+(open?'':' hidden')+'>'+items.map(([name,icon,label])=>{
      const active=selectedPage===name,action=label?name:"nav";
      return '<button class="navbtn '+(active?"active":"")+'" data-action="'+action+'" data-page="'+name+'" type="button"'+(active?' aria-current="page"':'')+'>'+ico(icon)+esc(label||pages[name])+(name==="missions"&&count?'<span class="navcount">'+count+'</span>':"")+'</button>'
    }).join("")+'</div></section>'
  }).join("");
  if(focus){
    markup='<div class="focus-nav-links">'+button("Nova","plus","chat-new","focus-nav-button",'aria-label="Nova conversa" title="Nova conversa"')+button("Painel","dashboard","nav","focus-nav-button"+(page==="overview"?" selected":""),'data-page="overview"')+button("Paty","chat","nav","focus-nav-button"+(page==="chat"?" selected":""),'data-page="chat"')+button("Tarefas","missions","nav","focus-nav-button"+(page==="missions"||page==="detail"?" selected":""),'data-page="missions"')+button("Fila","activity","nav","focus-nav-button"+(page==="autonomy"?" selected":""),'data-page="autonomy"')+'</div>'+chatHistory(true);
  }
  const nav=$("#navigation");
  if(nav.dataset.markup!==markup){
    const top=nav.scrollTop,focused=nav.contains(document.activeElement)?document.activeElement.dataset:null,historyScroll=nav.querySelector(".chat-history-list")?.scrollTop||0;
    const searchFocused=document.activeElement?.id==="chatHistorySearch",selection=searchFocused?[document.activeElement.selectionStart,document.activeElement.selectionEnd]:null;
    const focusedPage=focused?.page,focusedGroup=focused?.action==="nav-group"?focused.id:null;
    nav.innerHTML=markup;nav.dataset.markup=markup;nav.scrollTop=top;
    const historyList=nav.querySelector(".chat-history-list");if(historyList)historyList.scrollTop=historyScroll;
    const next=focusedPage?nav.querySelector('[data-page="'+focusedPage+'"]'):focusedGroup?nav.querySelector('[data-action="nav-group"][data-id="'+focusedGroup+'"]'):focused?.id?[...nav.querySelectorAll("[data-id]")].find(el=>el.dataset.id===focused.id&&el.dataset.action===focused.action):null;
    next?.focus({preventScroll:true});
    if(searchFocused){const input=$("#chatHistorySearch");input?.focus({preventScroll:true});try{input?.setSelectionRange(...selection)}catch(_){}}
  }
  $("#breadcrumb").textContent=page==="detail"?"Tarefas":settingsTargetPage()?"Configurações":centralArea()?.[1]||(page==="chat"?"Paty":pages[page])||"Central";
  const activeArea=settingsTargetPage()?"config":area?.[0];
  for(const item of document.querySelectorAll("#headerNavigationMenu [data-area]")){
    if(item.dataset.area===activeArea)item.setAttribute("aria-current","page");else item.removeAttribute("aria-current");
  }

}
function stat(icon,label,value,variant=""){return '<div class="stat"><div class="stat-icon '+variant+'">'+ico(icon)+'</div><div><div class="stat-value">'+esc(value)+'</div><div class="stat-label">'+esc(label)+'</div></div></div>'}
function missionRow(m){return '<div class="listrow"><div class="avatar">'+ico("missions")+'</div><div class="grow"><h3>'+esc(m.title||"Tarefa")+'</h3><div class="small muted">'+esc(m.workspace||"Sem pasta definida")+'</div></div>'+badge(m.status)+'</div>'}
function agentRow(a){return '<div class="listrow"><div class="avatar">'+ico("robot")+'</div><div class="grow"><h3>'+esc(a.name)+'</h3><div class="small muted">'+esc(a.role||"Agente")+'</div></div>'+badge(a.enabled?"enabled":"disabled")+'</div>'}
function systemMetrics(){const last=safeData(chat?.messages).filter(m=>m.role==="assistant"&&(m.provider||m.model)).at(-1);return panel("Sistema","Recursos locais confirmados pela Central",'<div class="system-metrics"><div class="neural-metric"><span>CPU</span><strong id="neuralCpu">—</strong><progress id="neuralCpuBar" max="100"></progress></div><div class="neural-metric"><span>RAM</span><strong id="neuralRam">—</strong><progress id="neuralRamBar" max="100"></progress></div><dl><dt>Provedor</dt><dd>'+esc(last?.provider||(bootstrapInfo.state==="ready"?"Ollama local":"Aguardando IA"))+'</dd><dt>Modelo</dt><dd>'+esc(last?.model||bootstrapInfo.model||"Ainda não utilizado")+'</dd></dl></div>');}
function overview(){
  const active=data.missions.filter(m=>activeStatuses.has(m.status)).length, completed=data.missions.filter(m=>m.status==="concluida").length;
  return heading("Painel","Acompanhe a Central, seus agentes e suas tarefas.")+
    '<div class="stats-grid">'+stat("missions","Tarefas registradas",data.missions.length)+stat("activity","Em execução",active,"cyan")+stat("check","Concluídas",completed,"green")+stat("team","Agentes ativos",data.agents.filter(a=>a.enabled).length,"amber")+'</div><div class="grid-2">'+panel("Tarefas recentes","Estado real das últimas tarefas",data.missions.length?'<div class="list">'+data.missions.slice(0,7).map(missionRow).join("")+'</div>':empty("missions","Nenhuma tarefa registrada","As tarefas aparecerão aqui quando forem registradas."))+panel("Equipe digital","Agentes configurados na Central",data.agents.length?'<div class="list">'+data.agents.slice(0,6).map(agentRow).join("")+'</div>':empty("team","Equipe ainda vazia","Os agentes cadastrados aparecerão aqui."))+'</div>'+systemMetrics()+'<div class="panel panel-gap"><h2>Proteção por tarefa</h2>'+note("O trabalho é executado com acesso limitado à pasta e ao destino definidos. Ações fora da autonomia configurada aguardam sua aprovação.")+'</div>';
}

function missionList(){
  const states=[["","Todos os estados"],["active","Em execução"],["pausada","Pausadas"],["aguardando_acoes","Aguardando ações"],["concluida","Concluídas"],["falhou","Falhas"],["interrompida","Interrompidas"],["cancelada","Canceladas"],["rascunho","Rascunhos"]];
  const options=states.map(([value,label])=>'<option value="'+esc(value)+'"'+(missionFilter===value?" selected":"")+'>'+esc(label)+'</option>').join("");
  return heading("Tarefas","Organize os trabalhos e acompanhe as equipes em tempo real.",button("Nova tarefa","plus","mission-new","primary"))+
    '<div class="toolbar"><div class="search">'+ico("search")+'<input type="search" id="missionSearch" placeholder="Buscar por título ou pasta" value="'+esc(searchTerm)+'" aria-label="Buscar tarefa"></div><select id="missionFilter" aria-label="Filtrar tarefas">'+options+'</select></div><div id="missionResults">'+missionResults()+'</div>';
}
function missionResults(){
  const q=searchTerm.toLowerCase().trim(), rows=data.missions.filter(m=>(!q||(String(m.title)+" "+String(m.workspace)).toLowerCase().includes(q))&&(!missionFilter||(missionFilter==="active"?activeStatuses.has(m.status):m.status===missionFilter)));
  if(!rows.length){
    const filtered=Boolean(q||missionFilter);
    return '<section class="panel">'+empty("missions",filtered?"Nenhuma tarefa encontrada":"Nenhuma tarefa registrada",filtered?"Altere a busca ou limpe os filtros.":"Use Nova tarefa para começar.",filtered?button("Limpar filtros","close","mission-filter-clear","secondary"):"")+'</section>';
  }
  return '<div class="cardgrid">'+rows.map(m=>'<article class="card"><div class="cardtitle"><div class="avatar">'+ico("missions")+'</div><div><h3>'+esc(m.title)+'</h3>'+badge(m.status)+'</div></div><div class="details"><div class="detailrow"><span>Pasta</span><span class="mono">'+esc(m.workspace||"—")+'</span></div><div class="detailrow"><span>Atualizada</span><span>'+esc(fmt(m.updated_at||m.created_at))+'</span></div></div><div class="bottomline"><span class="small soft">'+esc(fmt(m.created_at))+'</span>'+button("Abrir","arrow","mission-open","secondary compact",idAttr(m.id))+'</div></article>').join("")+'</div>';
}
function agentsPage(){
  return heading("Agentes","Defina especialistas, departamentos e provedores para cada agente.",button("Novo agente","plus","agent-new","primary"))+
  '<div class="hero hero-small"><div class="hero-mark">'+ico("network")+'</div><span class="eyebrow">COORDENAÇÃO MULTIAGENTE</span><h2>Gerente de tarefa</h2><p>Planeja o trabalho, distribui tarefas aos especialistas habilitados e reúne seus resultados. O limite atual é de '+esc(data.settings.max_agents||"—")+' agentes.</p></div>'+
    (data.agents.length?'<div class="cardgrid agents-grid">'+data.agents.map(a=>'<article class="card"><div class="cardtitle"><div class="avatar">'+ico("robot")+'</div><div><h3>'+esc(a.name)+'</h3>'+badge(a.enabled?"enabled":"disabled")+'</div></div><div class="details"><div class="muted linewrap">'+esc(a.role||"Função não informada")+'</div><div class="detailrow"><span>Provedor</span><span>'+esc(providerName(a.provider_id))+'</span></div></div><div class="bottomline">'+button("Editar","edit","agent-edit","secondary compact",idAttr(a.id))+ib("Excluir agente","trash","agent-delete",idAttr(a.id))+'</div></article>').join("")+'</div>':empty("team","Nenhum especialista configurado","Adicione agentes com nomes, funções e provedores distintos.",button("Novo agente","plus","agent-new","primary")));
}
function isLocalProvider(p){try{const u=new URL(p?.url);return p?.adapter==="openai"&&["http:","https:"].includes(u.protocol)&&["localhost","127.0.0.1","[::1]"].includes(u.hostname)}catch(e){return false}}
function providerPreset(p){return data.catalogue.find(c=>String(c.id)===String(p?.catalogue_id))||data.catalogue.find(c=>String(c.url||"").replace(/\/$/,"")===String(p?.url||"").replace(/\/$/,"")&&c.adapter===p?.adapter)}
function modelMode(p){return p?.model_mode==="manual"?"manual":p?.model_mode==="auto"?"auto":p?.model?"manual":"auto"}
function modelCostLabel(cost){return cost==="free"?"Gratuito na tabela de preços do provedor":cost==="paid"?"Pode consumir créditos":"Custo não confirmado"}
function modelLabel(p){return (modelMode(p)==="auto"?"Automático"+(p?.model?" · "+p.model:" · a definir"):(p?.model||"Não definido"))}
function providerPending(p){return p?.generation_pending===true||p?.connection_status==="pending";}
function providerStatus(p){return providerPending(p)?"Inativa · teste pendente":providerReady(p)?(p?.connection_status==="tested"?"Teste aprovado":"Configurada"):"Não configurada";}
function providerHealthPanel(p){
 const health=p?.health;
 const row=(label,value)=>'<div class="detailrow"><span>'+esc(label)+'</span><span>'+esc(value)+'</span></div>';
 if(!health||!Number.isFinite(health.attempts)||health.attempts===0)
   return row("Uso observado","Nenhuma tentativa registrada");
 const last=health.last_attempt;
 const names={success:"Resposta recebida",failure:"Falha",cancelled:"Cancelada"};
 const errors={authentication:"credencial",certificate:"certificado",configuration:"configuração",model_response:"resposta inválida",provider:"serviço",quota:"cota/saldo",rate_limit:"limite de chamadas",request:"requisição",timeout:"tempo excedido",tokens:"limite de tokens",transport:"conexão",unexpected:"falha inesperada"};
 const lastLabel=last?(names[last.outcome]||"Sem classificação")+(last.error_kind?" · "+(errors[last.error_kind]||"falha"):""):"–";
 const latency=Number.isFinite(health.median_success_latency_ms)?(health.median_success_latency_ms/1000).toLocaleString("pt-BR",{maximumFractionDigits:2})+" s":"Sem resposta medida";
 const rate=Number.isFinite(health.recent_success_rate_pct)?health.recent_success_rate_pct.toLocaleString("pt-BR",{maximumFractionDigits:1})+"%":"–";
 return row("Tentativas reais",health.attempts+" · "+health.failures+" falha(s) · "+health.cancelled+" cancelada(s)")+
        row("Sucesso recente",rate+" · "+health.recent_attempts+" registros")+
        row("Latência mediana",latency)+row("Última tentativa",lastLabel)+
        (last?.ended_at?row("Registrada em",fmt(last.ended_at)):"");
}
function providersPage(){
 const rows=data.providers.map(p=>{
   const preset=providerPreset(p),ready=providerReady(p),status=providerStatus(p);
   return '<details class="provider-compact" data-provider="'+esc(p.id)+'"><summary><div class="permission-copy"><strong>'+esc(p.name)+'</strong><small>'+esc(modelLabel(p))+'</small></div><span class="badge '+(ready&&p.connection_status==="tested"?"good":"pending")+'">'+esc(status)+'</span></summary><div class="provider-compact-body"><div class="detailrow"><span>Serviço</span><span>'+esc(preset?.name||p.adapter)+'</span></div><div class="detailrow"><span>Preço do modelo</span><span>'+esc(modelCostLabel(p.model_cost))+'</span></div><div class="detailrow"><span>Endpoint</span><span class="mono">'+esc(p.url)+'</span></div><div class="detailrow"><span>Credencial</span><span>'+(p.has_secret?"Configurada":(isLocalProvider(p)||preset?.requires_key===false)?"Não exigida":"Não configurada")+'</span></div><div class="detailrow"><span>Tempo limite</span><span>'+esc(p.timeout??"—")+' s</span></div>'+providerHealthPanel(p)+button(providerPending(p)?"Testar / configurar":"Configurar","edit","provider-edit","secondary compact",idAttr(p.id))+'</div></details>';
 }).join("");
 return heading("Provedores","",button("Adicionar","plus","provider-new","primary"))+panel("Contas","",rows||'<p class="small muted">Nenhum provedor configurado.</p>')+'<details class="panel panel-gap provider-setup"><summary>IA local · preparação</summary>'+ollamaSetupPanel()+'</details>';
}
function grantFor(p){return providerGrants.find(g=>String(g.id)===String(p.id)&&g.url===p.url&&g.model===p.model&&g.adapter===p.adapter);}
function permissionToggle(enabled,action,attrs="",disabled=false,label=""){
 return '<button type="button" class="permission-switch" role="switch" aria-checked="'+String(Boolean(enabled))+'" aria-label="'+esc(label||"Permissão")+'" data-action="'+action+'" '+attrs+(disabled?' disabled':'')+'><span class="permission-track" aria-hidden="true"></span><span>'+ (enabled?"Ativo":"Desativado")+'</span></button>';
}
function permissionRow(name,scope,controls){return '<div class="permission-row"><div class="permission-copy"><strong>'+esc(name)+'</strong>'+(scope?'<small>'+esc(scope)+'</small>':"")+'</div><div class="permission-actions">'+controls+'</div></div>';}
function consentManagement(){
 const ready=data.providers.filter(providerReady);
 const rows=ready.map(p=>{
   const g=grantFor(p),enabled=g?.enabled===true,localRoute=p.connection_status==="tested"&&["llama3.2:1b","qwen3.5:2b","qwen3.5:4b"].includes(p.model)&&["http://127.0.0.1:11434/v1","http://localhost:11434/v1"].includes(p.url)&&!p.has_secret;
   return permissionRow(p.name+" · "+(p.model||"Modelo"),localRoute?"IA local · sem envio externo":"Autoriza mensagens e missões de texto",localRoute?'<span class="permission-state">Local</span>':permissionToggle(enabled,enabled?"consent-revoke":"consent-enable",idAttr(p.id),!g,p.name+" "+p.model));
 }).join("");
 return panel("Provedores","",!grantsLoaded?'<p class="small muted">Consultando autorizações…</p>':rows||'<p class="small muted">Nenhuma conta pronta.</p>',"","panel-gap permission-panel");
}
function fallbackAccounts(){return safeData(modelFallbackConfig?.providers).filter(p=>p?.id!=null&&p.consent_token&&p.model&&providerReady(lookupProvider(p.id)));}
function modelFallbackPanel(){
 const accounts=fallbackAccounts();
 const content=!modelFallbackConfig?'<p class="small muted">Consultando contas disponíveis…</p>':!accounts.length?'<p class="small muted">Nenhuma alternativa disponível.</p>':accounts.map(p=>permissionRow(p.name+" · "+p.model,p.enabled?safeData(p.model_ids).length+" alternativas gratuitas autorizadas":"Alternativas gratuitas na mesma conta",permissionToggle(p.enabled,p.enabled?"model-fallback-revoke":"model-fallback-open",idAttr(p.id),false,"Alternativas "+p.name)+(p.enabled?ib("Rever alternativas","edit","model-fallback-open",idAttr(p.id)):""))).join("");
 return panel("Alternativas","",content,"","panel-gap permission-panel");
}
function fallbackFailure(o){
 const msg=str(o?.error).toLowerCase();
 return /tempo limite do provedor|nenhum provedor autorizado respondeu|rate.limit|limite de requisi|429|modelo.*indispon|indispon.*modelo|provedor.modelo.*disponível/.test(msg);
}
async function showModelFallback(id=null){
 const config=await api("/api/operator/model-fallback");modelFallbackConfig=config;
 const accounts=fallbackAccounts();
 const account=accounts.find(p=>String(p.id)===String(id));
 if(id!=null&&!account)throw Error("Conta indisponível. Confira a chave e o modelo nas configurações de provedores.");
 if(account||accounts.length===1){await discoverModelFallback(account||accounts[0]);return;}
 if(!accounts.length){modalOpen("Alternativas gratuitas",note("Nenhuma conta configurada está pronta para alternativas. Configure e teste um provedor primeiro.",true),null,"Fechar","OPERADOR");return;}
 const opts=accounts.map(p=>'<option value="'+esc(p.id)+'">'+esc(p.name+" · "+p.model)+'</option>').join("");
 modalOpen("Alternativas gratuitas",select("Em qual conta?","id",opts,"required","A descoberta consulta somente o catálogo da conta escolhida.",true),async fd=>{const selected=accounts.find(p=>String(p.id)===String(fd.get("id")));if(!selected)throw Error("Selecione uma conta.");await discoverModelFallback(selected)},"Consultar alternativas","OPERADOR");
}
async function discoverModelFallback(account){
 modalOpen("Alternativas gratuitas",'<div class="loading"><span class="spinner"></span> Consultando o catálogo da conta '+esc(account.name)+'…</div>',null,"Fechar","OPERADOR");
 const epoch=modalEpoch;
 try{
   const r=await timedPost("/api/operator/model-fallback/discover",{provider_id:account.id},15000);
   if(epoch!==modalEpoch||!modal.open)return;
   if(String(r.provider_id)!==String(account.id)||!r.receipt||!r.consent_token||r.consent_token!==account.consent_token||r.policy!=="free_only")throw Error("A configuração da conta mudou. Atualize os dados e tente novamente.");
   const seen=new Set(), models=safeData(r.models).filter(m=>m?.cost==="free"&&typeof m.id==="string"&&m.id&&m.id!==account.model&&!["openrouter/free","openrouter/auto"].includes(m.id.toLowerCase())&&!seen.has(m.id)&&seen.add(m.id)).slice(0,2);
   if(!models.length){modalOpen("Alternativas gratuitas",note("Não encontramos outra opção com custo zero confirmado nesta conta. Nenhum modelo pago será autorizado.",true),null,"Fechar","OPERADOR");return;}
   const timeout=Number.isInteger(account.timeout)&&account.timeout>=5&&account.timeout<=20?account.timeout:15;
   modalOpen("Alternativas gratuitas",'<div class="computer-consent"><p><strong>'+esc(account.name)+'</strong> · serão autorizados '+models.length+' modelo(s) alternativo(s) escolhidos do catálogo da própria conta, sem precisar selecioná-los manualmente.</p><p class="small muted">A Paty tenta o modelo principal. Se houver demora ou falha temporária, tenta as alternativas autorizadas (até 3 tentativas no total). Cada tentativa usa o mesmo objetivo e observações permitidas da operação.</p><details class="wizard-advanced consent-details"><summary>'+ico("info")+' Modelos, destino e limites</summary><div class="consent-list"><div class="consent-provider">'+ico("providers")+'<div><strong>Principal: '+esc(account.model)+'</strong><span class="small muted">'+esc(modelCostLabel(account.model_cost))+'</span></div></div>'+models.map(m=>'<div class="consent-provider">'+ico("check")+'<div><strong>'+esc(m.name||m.id)+'</strong><span class="small mono">'+esc(m.id)+'</span><span class="small muted">Custo zero confirmado no catálogo</span></div></div>').join("")+'</div><p class="small mono muted">'+esc(account.url)+'</p>'+field("Tempo por modelo (segundos)","timeout",timeout,"number","min=5 max=20 step=1 required","Padrão: 15 s por tentativa.",true)+'</details>'+note("Esta autorização é permanente apenas para estes modelos na mesma conta, enquanto o custo zero for confirmado. O modelo principal conserva seu custo atual; tentativas podem usar cotas ou créditos do principal. Você pode revogar nas permissões. Não autoriza novas ações nem refaz ações já executadas.",true)+'</div>',async fd=>{
     const value=Number(fd.get("timeout"));if(!Number.isInteger(value)||value<5||value>20)throw Error("Informe um tempo de 5 a 20 segundos.");
     modelFallbackConfig=await timedPost("/api/operator/model-fallback",{provider_id:account.id,enabled:true,policy:"free_only",model_ids:models.map(m=>m.id),receipt:r.receipt,consent_token:r.consent_token,timeout:value},10000);
     const saved=safeData(modelFallbackConfig.providers).find(p=>String(p.id)===String(account.id));
     if(!saved?.enabled)throw Error("Não foi possível confirmar a autorização. Atualize a configuração.");
     toast("Alternativas gratuitas autorizadas. Inicie uma nova tentativa quando quiser.");
   },"Autorizar alternativas gratuitas","OPERADOR");
 }catch(e){if(epoch!==modalEpoch||!modal.open)return;modalOpen("Alternativas gratuitas",note(e.message,true),async()=>{await showModelFallback(account.id)},"Tentar consultar novamente","OPERADOR")}
}
function revokeModelFallback(id){
 const p=fallbackAccounts().find(x=>String(x.id)===String(id));
 confirm("Revogar alternativas gratuitas?","Os modelos alternativos deixarão de ser usados nesta conta. O modelo principal mantém suas autorizações atuais.",async()=>{
   modelFallbackConfig=await timedPost("/api/operator/model-fallback",{provider_id:p?.id??id,enabled:false},10000);toast("Alternativas revogadas.");
 },"Revogar");
}
const standingToggle=()=>toggle("Autorizar sempre estes provedores","standing_approval",false,"Dispensa novas confirmações para estas contas e modelos; você pode revogar em Configurações > Permissões. Mudanças de destino, modelo ou credencial exigem nova autorização.");
async function saveProviderGrants(providers,enabled){
 const routes=providers.map(p=>({...exactProviders([p])[0],...(enabled?{consent_token:p.consent_token}:{})}));
 if(enabled&&routes.some(r=>!r.consent_token))throw Error("A autorização da conta mudou. Atualize as informações e tente novamente.");
 const r=await post("/api/consent/providers",{approved_providers:routes,enabled});
 providerGrants=safeData(r.providers);grantsLoaded=true;chatApprovals.clear();
}
function providerGrantModal(id,enabled){
 const p=lookupProvider(id),grant=p&&grantFor(p);if(!p||!grant)throw Error("Provedor indisponível. Atualize as informações.");
 if(enabled&&(!grant.consent_token||!providerReady(p)))throw Error("Teste e configure a conta primeiro.");
 const body='<p><strong>'+esc(p.name)+'</strong></p><p class="small mono">'+esc(p.url+' · '+p.model+' · '+modelCostLabel(grant.model_cost))+'</p>'+note(enabled?"A conta e o modelo acima poderão receber suas mensagens, histórico pertinente, instruções e solicitações de tarefa, sem nova confirmação. Podem ocorrer custos. Contextos de arquivos, operação do computador e ações externas continuam com autorização separada.":"A conta voltará a exigir autorização nas próximas conversas e tarefas.",true);
 modalOpen(enabled?"Autorizar sempre esta conta?":"Revogar autorização?",body,async()=>{await saveProviderGrants([grant],enabled);toast(enabled?"Autorização salva.":"Autorização revogada.");},enabled?"Autorizar sempre":"Revogar","PRIVACIDADE");
}
function autonomyPermissionPanel(){
 const c=autonomyConfig,p=c?.policy||{},ws=c?.workstation||{},computer=c?.computer||{};
 if(!c)return panel("Autonomia","",'<p class="small muted">Consultando permissões…</p>');
 return panel("Autonomia","",permissionRow("Trabalho autônomo","Executa tarefas em segundo plano com contas autorizadas",permissionToggle(p.enabled,"autonomy-permission-toggle","",false,"Trabalho autônomo"))+
 permissionRow("Operação autônoma","Usa somente o escopo de computador autorizado",permissionToggle(p.allow_computer,"autonomy-computer-toggle","",!p.enabled||(!p.allow_computer&&!computer.standing_approval),"Operação autônoma"))+
 permissionRow("Manter computador acordado","Somente enquanto houver tarefas",permissionToggle(ws.keep_awake,"autonomy-awake-toggle","",!ws.windows,"Manter computador acordado")),"","panel-gap permission-panel");
}
function settingsPage(){
 const tasks=data.missions.length?data.missions.map(m=>permissionRow(m.title,"Permissões exclusivas da tarefa",ib("Configurar permissões","edit","mission-permissions",idAttr(m.id)+(activeStatuses.has(m.status)||m.status==="pausada"?" disabled":"")))).join(""):'<p class="small muted">Nenhuma tarefa configurada.</p>';
 return heading("Permissões","")+computerPermissionPanel()+panel("Privacidade","",operatorPrivacy===null?'<p class="small muted">Consultando…</p>':permissionRow("Visão do operador","Pausa imediata da visão, sem conceder novas capturas",permissionToggle(!operatorPrivacy,"operator-privacy-toggle","",false,"Visão do operador")),"","panel-gap permission-panel")+panel("Portal","",'<div id="portalPermissionMount" role="status">Consultando permissões…</div>',"","panel-gap permission-panel")+autonomyPermissionPanel()+consentManagement()+modelFallbackPanel()+panel("Tarefas","",tasks,"","panel-gap permission-panel");
}
async function toggleAutonomyPermission(action){
 const fresh=await api("/api/autonomy/configuration"),p=fresh.policy||{},ws=fresh.workstation||{};
 if(action==="autonomy-awake-toggle"){
   if(!ws.windows)throw Error("Disponível apenas no Windows.");
   await post("/api/autonomy/workstation",{approve:true,keep_awake:!ws.keep_awake},"Preferência salva.");await refresh(true);return;
 }
 const disabling=action==="autonomy-permission-toggle"&&p.enabled,allowComputer=action==="autonomy-computer-toggle"?!p.allow_computer:!!p.allow_computer;
 if(action==="autonomy-computer-toggle"&&(!p.enabled||allowComputer&&!fresh.computer?.standing_approval))throw Error("Autorize primeiro o piloto.");
 confirm(disabling?"Revogar autonomia?":"Autorizar trabalho autônomo?",disabling?"Pede a parada do trabalho ativo. Os efeitos realizados permanecem.":"Autoriza somente tarefas em segundo plano com contas e pastas já aprovadas. Operações no computador só ocorrem no escopo permitido. Os trabalhos registrados podem ser bloqueados se a autorização mudar.",async()=>{
   if(disabling)await post("/api/autonomy/configure",{approve:true,enabled:false},"Autonomia revogada.");
   else await post("/api/autonomy/configure",{approve:true,enabled:true,allow_computer:allowComputer,approved_providers:fresh.route_confirmation,computer_revision:fresh.computer_revision},"Autorização salva.");
   await refresh(true);
 },disabling?"Revogar":"Autorizar");
}
function tabs(m){
const defs=[["runs","team","Equipe",safeData(m.runs).length],["actions","terminal","Ações",safeData(m.actions).length],["events","activity","Atividade",safeData(m.events).length],["files","file","Arquivos",safeData(m.changed).length],["context","layers","Contexto",safeData(m.context).length]];
return '<div class="tabs page-tabs" role="tablist" aria-label="Detalhes da tarefa">'+defs.map(([id,icon,label,count])=>'<button type="button" class="tab '+(missionTab===id?"active":"")+'" role="tab" aria-selected="'+(missionTab===id)+'" data-action="tab" data-tab="'+id+'">'+tabFace(icon,label)+'<span class="tabcount">'+count+'</span></button>').join("")+'</div>';
}
function detailPage(){
  if(!mission)return '<div class="loading"><span class="spinner"></span> Carregando tarefa...</div>';
  const m=mission, runs=safeData(m.runs), actions=safeData(m.actions), p=m.permissions||{};
  const controls=[];
  if(["rascunho","falhou","concluida","cancelada","interrompida"].includes(m.status))controls.push(missionIcon("Executar","play","mission-start"));
  if(m.status==="aguardando_acoes")controls.push(missionIcon("Revisar ações","check","tab",'data-tab="actions"'));
  const locked=activeStatuses.has(m.status)||m.status==="pausada";
  controls.push(missionIcon("Abrir pasta","folder","mission-folder","",!data.platform.windows||!m.workspace),missionIcon("Baixar evidências","download","mission-evidence"));
  if(["planejando","executando","sintetizando","aplicando"].includes(m.status))controls.push(missionIcon("Pausar","pause","mission-pause"));
  if(["pausada"].includes(m.status))controls.push(missionIcon("Retomar","play","mission-resume"));
  if((activeStatuses.has(m.status)&&m.status!=="cancelando")||m.status==="pausada")controls.push(missionIcon("Cancelar","stop","mission-cancel"));
  controls.push(missionIcon("Configurações","settings","mission-settings","",locked));
  const lastError=[...missionRoundEvents(m)].reverse().find(e=>e.kind==="error");
  const failed=["falhou","interrompida","cancelada"].includes(m.status)?'<section class="failure-summary" role="alert"><div class="avatar">'+ico("alert")+'</div><div><strong>'+esc(m.status==="cancelada"?"A tarefa foi cancelada.":m.status==="interrompida"?"A execução foi interrompida.":"A tarefa não foi concluída.")+'</strong><p>'+esc(lastError?.text||(m.status==="cancelada"?"Ações executadas antes do cancelamento não são desfeitas.":"Nenhum erro detalhado foi registrado. Consulte a atividade."))+'</p><small>Consulte o motivo acima e a atividade antes de repetir. Arquivos já produzidos permanecem disponíveis.</small></div></section>':"";

  const incomplete=m.delivery_incomplete===true?note("A entrega registrada está incompleta. Confira os arquivos e a atividade antes de considerar a tarefa resolvida.",true):"";
  const review=m.status==="aguardando_acoes"?note("Há ações aguardando revisão. Confira as propostas na aba Ações; não é necessário iniciar outra execução.",true):"";
  return tabs(m)+'<div id="missionTabMount"><div class="mission-header"><div class="mission-title"><span class="eyebrow">TAREFA · '+esc(fmt(m.created_at))+'</span><h1>'+esc(m.title)+'</h1><p class="subtitle muted">'+badge(m.status)+' &nbsp; '+esc(providerName(m.provider_id))+(safeData(m.fallback_provider_ids).length?' &nbsp; · &nbsp; <span class="badge good">'+safeData(m.fallback_provider_ids).length+' alternativa(s)</span>':"")+' &nbsp; · &nbsp; <span class="mono">'+esc(m.workspace||"Nenhuma pasta")+'</span></p></div><div class="mission-controls" role="toolbar" aria-label="Ações da tarefa">'+controls.join("")+'</div></div>'+failed+review+incomplete+note("Tarefas coordenam agentes e executam ações autorizadas. Confira os arquivos entregues na aba Arquivos.")+'<div class="mission-overview">'+panel("Objetivo","Instrução que você definiu",m.objective?'<div class="mission-summary">'+esc(m.objective)+'</div>':'<p class="muted">Nenhum objetivo definido.</p>',missionIcon("Editar dados da tarefa","edit","mission-settings","",locked))+panel("Produção","Contagem real dos registros",'<div class="mini-grid"><div class="mini-stat"><strong>'+runs.filter(r=>r.status==="concluido").length+'/'+runs.length+'</strong><span>Agentes concluídos</span></div><div class="mini-stat"><strong>'+actions.filter(a=>a.status==="pendente").length+'</strong><span>Ações pendentes</span></div><div class="mini-stat"><strong>'+safeData(m.changed).length+'</strong><span>Arquivos alterados</span></div><div class="mini-stat"><strong>'+[p.auto_read,p.auto_create].filter(Boolean).length+'/2</strong><span>Permissões ativas</span></div></div>')+'</div>'+missionTabBody(m)+'</div>';
}
function missionRoundEvents(m){
 const events=safeData(m.events);let i=events.length-1;for(;i>=0;i--)if(events[i].kind==="user")break;
 return events.slice(Math.max(0,i));
}
function runBody(m){
 const runs=safeData(m.runs);
 const answer=[...missionRoundEvents(m)].reverse().find(e=>e.kind==="answer");
 const result=answer?panel("Resultado do gerente","Síntese registrada nesta execução",'<div class="manager-result">'+esc(str(answer.text))+'</div>',"","result-panel"):"";
 if(!runs.length)return result+panel("Equipe desta tarefa","Acompanhe os especialistas convocados pelo gerente",empty("robot","Nenhum agente convocado",["planejando","executando"].includes(m.status)?"Aguardando o registro da equipe; algumas tarefas usam recursos locais diretamente.":"Nenhuma equipe foi registrada nesta execução. Consulte Atividade e Arquivos."));
 return result+panel("Equipe desta tarefa","Relatórios dos especialistas",runs.map(r=>'<div class="agent-run"><div class="cardtitle"><div class="run-title"><div class="avatar">'+ico("robot")+'</div><div><h3>'+esc(r.name||"Agente")+'</h3><span class="small muted">'+esc(r.effective_provider||r.provider||"Provedor")+(r.effective_model?' · '+esc(r.effective_model):"")+'</span></div></div>'+badge(r.status)+'</div>'+(r.report?'<div class="report">'+esc(str(r.report))+'</div>':'<p class="small muted mt10">Nenhum relatório disponível neste momento.</p>')+'</div>').join(""));
}
function actionBody(m){
 const locked=activeStatuses.has(m.status)||m.status==="pausada";
 const actions=safeData(m.actions), list=actions.map(a=>{
   const pending=a.status==="pendente", hasResult=a.resultado!=null&&str(a.resultado)!=="";
   const fields=[a.caminho,a.url,a.app,a.seletor].filter(Boolean).join(" · ");
   return '<div class="action-card"><div class="action-main"><div class="cardtitle"><div class="avatar">'+ico(actionIcons[a.tipo]||"terminal")+'</div><div><h3>'+esc(actionNames[a.tipo]||a.tipo||"Ação")+'</h3><span class="tiny muted">Ação '+esc(a.id)+'</span></div></div>'+badge(a.status)+'</div>'+(fields?'<div class="path mono">'+esc(fields)+'</div>':"")+(hasResult?'<pre>'+esc(str(a.resultado))+'</pre>':"")+'<div class="buttonset">'+(pending?button("Revisar", "file","action-preview","secondary compact",idAttr(a.id),activeStatuses.has(m.status)||m.status==="pausada"):"")+(pending?button("Recusar","close","action-reject","dangerbutton compact",idAttr(a.id),activeStatuses.has(m.status)||m.status==="pausada"):"")+(hasResult&&a.status==="concluida"&&["ler","listar","navegar","validar"].includes(a.tipo)?button("Incluir contexto","layers","action-context","secondary compact",idAttr(a.id),locked):"")+'</div></div>';
 }).join("");
 return panel("Ações locais","Revise propostas, aprove ou recuse de forma explícita.",actions.length?list:empty("terminal","Nenhuma ação nesta tarefa","Ações propostas pelos agentes ou adicionadas manualmente aparecem aqui."),button("Nova ação","plus","action-manual","secondary compact","",activeStatuses.has(m.status)||m.status==="pausada"))+note("A aprovação não concede acesso permanente. O conteúdo da prévia precisa corresponder à ação executada.");
}
function eventBody(m){const list=safeData(m.events);return panel("Atividade registrada","Eventos registrados pelo sistema",list.length?'<div class="timeline">'+[...list].reverse().map(e=>'<div class="event"><div class="dot"></div><div class="event-copy"><strong>'+esc(str(e.text))+'</strong><time>'+esc(fmt(e.time))+' · '+esc(e.kind||"evento")+'</time></div></div>').join("")+'</div>':empty("activity","Nenhum evento registrado","Eventos reais serão exibidos conforme o trabalho avançar."))}
function fileEvidence(m,path){
 const action=[...safeData(m.actions)].reverse().find(a=>a.caminho===path&&(a.evidence||["criar","editar"].includes(a.tipo))&&["concluida","incerta","executando"].includes(a.status));
 if(action?.status!=="concluida")return "";
 const e=action?.evidence;
 if(!e||e.validated!==true||e.path!==path||!Number.isSafeInteger(e.bytes)||e.bytes<=0||!(/^[a-f0-9]{64}$/i.test(e.sha256||"")))return "";
 return '<div class="small muted">'+esc(String(e.format||"Arquivo").toUpperCase())+' · '+esc((e.bytes/1024).toLocaleString("pt-BR",{maximumFractionDigits:1}))+' KB · Validação registrada</div><div class="tiny soft mono linewrap" title="SHA-256 na entrega">'+esc(e.sha256)+'</div>';
}
function filesBody(m){const list=safeData(m.changed);return panel("Arquivos registrados","Validação registrada na entrega não garante o estado atual de um arquivo.",list.length?list.map(f=>'<div class="file-row">'+ico("file")+'<div class="flexgrow linewrap"><span class="mono">'+esc(str(f))+'</span>'+(fileEvidence(m,f)||'<div class="small muted">Alteração registrada · validação não confirmada</div>')+'</div></div>').join(""):empty("folder","Nenhum arquivo registrado","Nenhum arquivo de saída foi registrado nesta tarefa. Acompanhe Atividade para verificar o que ocorreu."),button("Exportar ZIP","download","mission-export","secondary compact","",!list.length||["planejando","executando","sintetizando","aplicando","pausada","cancelando"].includes(m.status)))}
function contextBody(m){const list=safeData(m.context);return panel("Contexto aprovado","Informação autorizada para o trabalho das IAs.",list.length?list.map(c=>'<div class="file-row">'+ico("layers")+'<span class="linewrap flexgrow">'+esc(c.label||c.id)+'</span><span class="small muted">'+esc(c.length??"—")+' caracteres</span></div>').join(""):empty("layers","Sem contexto aprovado","Inclua o resultado de uma ação quando desejar autorizá-lo como contexto."),button("Limpar","trash","context-clear","dangerbutton compact","",!list.length||activeStatuses.has(m.status)||m.status==="pausada"))+note("O contexto incluído pode ser enviado ao provedor de IA configurado quando uma tarefa for executada.",true)}
function missionTabBody(m){switch(missionTab){case"actions":return actionBody(m);case"events":return eventBody(m);case"files":return filesBody(m);case"context":return contextBody(m);default:return runBody(m)}}
// Update a conversation in place: preserve the actual input element, selection, focus
// and the first visible timeline item while status polling updates other entries.
function captureChatAnchor(log){
  const top=log.getBoundingClientRect().top;
  const entry=[...log.children].find(el=>el.dataset.entry&&el.getBoundingClientRect().bottom>top);
  return {entry:entry?.dataset.entry,offset:entry?entry.getBoundingClientRect().top-top:0,top:log.scrollTop,bottom:log.scrollHeight-log.scrollTop-log.clientHeight<70};
}
function restoreChatAnchor(log,anchor,follow){
  if(follow||anchor.bottom){log.scrollTop=log.scrollHeight;return;}
  const el=[...log.children].find(n=>n.dataset.entry===anchor.entry);
  if(el){log.scrollTop+=el.getBoundingClientRect().top-log.getBoundingClientRect().top-anchor.offset;}
  else log.scrollTop=anchor.top;
}
function patchChatLog(log,next,anchor=captureChatAnchor(log)){
  const nodes=new Map([...log.children].map(e=>[e.dataset.entry,e]));
  let cursor=log.firstElementChild;
  for(const fresh of [...next.children]){
    let node=nodes.get(fresh.dataset.entry);
    if(node&&node.outerHTML!==fresh.outerHTML){node.replaceWith(fresh);if(cursor===node)cursor=fresh;node=fresh;}
    if(!node)node=fresh;
    if(node!==cursor)log.insertBefore(node,cursor);
    nodes.delete(fresh.dataset.entry);
    cursor=node.nextElementSibling;
  }
  for(const stale of nodes.values())stale.remove();
  restoreChatAnchor(log,anchor,chatFollow.delete(chatKey()));
}
function patchChatShell(target,html){
  const oldLog=target.querySelector("#chatLog");if(!oldLog||oldLog.dataset.chat!==chatKey())return false;
  const template=document.createElement("template");template.innerHTML=html;
  const next=template.content.querySelector("#chatLog");if(!next)return false;
  const anchor=captureChatAnchor(oldLog);
  // Keep the composer intact; only patch controls and the recent-conversation list.
  for(const selector of [".chat-history-list",".chat-head",".chat-compose-actions"]){
    const old=target.querySelector(selector),fresh=template.content.querySelector(selector);
    if(old&&fresh&&old.outerHTML!==fresh.outerHTML){
      const focused=old.contains(document.activeElement)?document.activeElement:null;
      const action=focused?.dataset.action,id=focused?.dataset.id;
      const scroll=old.scrollTop,left=old.scrollLeft;
      const canvas=old.querySelector?.(".presence-particles"),freshCanvas=fresh.querySelector?.(".presence-particles");
      if(canvas&&freshCanvas)freshCanvas.replaceWith(canvas);
      old.replaceWith(fresh);fresh.scrollTop=scroll;fresh.scrollLeft=left;
      if(action){[...fresh.querySelectorAll("[data-action]")].find(e=>e.dataset.action===action&&e.dataset.id===id)?.focus({preventScroll:true});}
    }
  }
  const input=target.querySelector("#chatInput");if(input&&input.value!==chatDraft())input.value=chatDraft();
  syncChatComposer();patchChatLog(oldLog,next,anchor);return true;
}
function settingsTargetPage(p=page){return ["control","providers","resources","facts","history","settings","remote-open","security-open","uninstall-open"].includes(p);}
let accountPane={loading:false,loaded:false,error:"",identity:null,plan:null,name:"",saving:false};
async function loadAccountPane(){
 if(accountPane.loading||accountPane.saving)return;
 accountPane={loading:true,loaded:false,error:"",identity:null,plan:null,name:"",saving:false};render(true);
 try{
  const result=await timedPost("/api/hosted-mobile/settings",{action:"account_profile"},12000);
  if(result.licensed!==true||!result.account||typeof result.account.name!=="string")throw Error("O portal não confirmou a conta licenciada.");
  accountPane={loading:false,loaded:true,error:"",identity:result.account,plan:result.plan_details,name:result.account.name,saving:false};
 }catch(e){accountPane.loading=false;accountPane.error=e.message;}
 if(["account-profile","account-plan"].includes(page))render(true);
}
function accountPanePage(){
 const d=accountPane,profile=page==="account-profile";
 if(!d.loaded)return heading(profile?"Perfil":"Plano","Informações confirmadas pelo portal.")+panel("Conta","",'<p role="status">'+esc(d.loading?"Consultando conta…":d.error||"Conta ainda não verificada.")+'</p>'+(!d.loading?button("Recarregar","refresh","account-load","secondary"):""));
 if(!profile){
   const p=d.plan,hasPrice=p&&Number.isInteger(p.price_cents);
   return heading("Plano","Licença vinculada a esta conta.")+'<section class="account-plan-card"><div class="account-plan-top"><div><span class="eyebrow">TEU PLANO</span><h2>'+esc(p?.name||d.identity.plan||"Plano ativo")+'</h2></div><span class="account-license-status">'+ico("check")+'Licença ativa</span></div>'+(p?.description?'<p class="account-plan-desc">'+esc(p.description)+'</p>':"")+(hasPrice?'<div class="account-plan-price"><span>Valor informado</span><strong>'+esc(new Intl.NumberFormat("pt-BR",{style:"currency",currency:"BRL"}).format(p.price_cents/100))+'</strong></div>':"")+'<div class="account-plan-foot"><span>'+ico("shield")+'Licença confirmada pelo portal</span>'+button("Recarregar","refresh","account-load","secondary compact")+'</div></section>'+note("Alterações de plano e cobranças exigem confirmação no portal oficial.");
 }
 const hasAvatar=typeof d.identity.avatar==="string"&&/^data:image\/jpeg;base64,[A-Za-z0-9+/=]+$/.test(d.identity.avatar);
 const avatar='<div class="account-avatar-control"><button type="button" class="account-avatar-square" data-action="account-avatar-pick" aria-label="'+(hasAvatar?"Alterar foto":"Adicionar foto")+'" title="'+(hasAvatar?"Alterar foto":"Adicionar foto")+'"'+(d.saving?" disabled":"")+'>'+(hasAvatar?'<img class="account-profile-avatar" src="'+esc(d.identity.avatar)+'" alt="Foto do perfil">':ico("user")+'<span>Foto</span>')+'</button><input type="file" id="accountAvatarFile" accept="image/*,.jpg,.jpeg,.png,.webp,.gif,.bmp,.avif,.heic,.heif,.tif,.tiff,.ico" hidden aria-label="Selecionar foto">'+(hasAvatar?'<button type="button" data-action="account-avatar-remove" aria-label="Remover foto" title="Remover foto" class="account-avatar-trash"'+(d.saving?" disabled":"")+'>'+ico("trash")+'</button>':"")+'</div>';
 return heading("Perfil","A conta do PatyHub sincroniza com o portal.")+panel("Dados da conta","",avatar+field("Nome","name",d.name,"text",'id="accountProfileName" required maxlength="120"',null,true)+field("E-mail","email",d.identity.email,"email","readonly",null,true)+note("Nome e foto sincronizam com o portal. E-mail e senha são gerenciados no portal oficial.")+(d.error?'<p class="form-error" role="alert">'+esc(d.error)+'</p>':"")+'<div class="buttonset">'+button(d.saving?"Salvando…":"Salvar","check","account-save","primary","",d.saving)+button("Recarregar","refresh","account-load","secondary","",d.saving)+'</div>');
}
async function accountPhotoType(file){
 if(!file||!Number.isSafeInteger(file.size)||file.size<12||file.size>10000000)throw Error("Escolha uma imagem de até 10 MB.");
 const h=new Uint8Array(await file.slice(0,64).arrayBuffer());
 if(h[0]===255&&h[1]===216&&h[2]===255)return "image/jpeg";
 if([137,80,78,71,13,10,26,10].every((c,i)=>h[i]===c))return "image/png";
 if(String.fromCharCode(...h.slice(0,4))==="RIFF"&&String.fromCharCode(...h.slice(8,12))==="WEBP")return "image/webp";
 if(["GIF87a","GIF89a"].includes(String.fromCharCode(...h.slice(0,6))))return "image/gif";
 if(h[0]===66&&h[1]===77)return "image/bmp";
 if([0,0,1,0].every((c,i)=>h[i]===c))return "image/x-icon";
 if([73,73,42,0].every((c,i)=>h[i]===c)||[77,77,0,42].every((c,i)=>h[i]===c))return "image/tiff";
 if(String.fromCharCode(...h.slice(4,8))==="ftyp"){
   const brands=[];for(let i=8;i+4<=h.length;i+=4)if(i!==12)brands.push(String.fromCharCode(...h.slice(i,i+4)));
   if(brands.some(x=>["avif","avis"].includes(x)))return "image/avif";
   if(brands.some(x=>["heic","heix","hevc","hevx","mif1","msf1"].includes(x)))return "image/heic";
 }
 throw Error("Formato de imagem não reconhecido. Tente JPEG, PNG ou WebP; SVG e arquivos que não são fotos não são aceitos.");
}
async function accountPhotoImage(blob){
 // data: is deliberately allowed by our CSP. Object URLs are not.
 // FileReader + onload works on WebView2 even where Image.decode rejects.
 const src=await new Promise((resolve,reject)=>{
   const reader=new FileReader();reader.onload=()=>resolve(reader.result);
   reader.onerror=reader.onabort=()=>reject(Error("Não foi possível ler a foto."));
   reader.readAsDataURL(blob);
 });
 return new Promise((resolve,reject)=>{
   const img=new Image();img.onload=()=>resolve(img);img.onerror=()=>reject(Error("Não foi possível abrir essa imagem neste computador. Se for HEIC, TIFF ou outro formato, converta para JPEG ou PNG."));
   img.src=src;
 });
}
async function encodeAccountAvatar(file){
 const mime=await accountPhotoType(file);
 const blob=file.slice(0,file.size,mime);
 let image=null;
 try{
   if(typeof createImageBitmap==="function"){try{image=await createImageBitmap(blob)}catch(_){}}
   if(!image)image=await accountPhotoImage(blob);
   const w=image.naturalWidth||image.width,h=image.naturalHeight||image.height;
   if(!w||!h||w*h>40000000)throw Error("Imagem inválida ou muito grande (limite de 40 megapixels).");
   const canvas=document.createElement("canvas");canvas.width=canvas.height=256;
   const ctx=canvas.getContext("2d");if(!ctx)throw Error("A preparação de fotos está indisponível.");
   ctx.fillStyle="#102b36";ctx.fillRect(0,0,256,256);
   const side=Math.min(w,h);
   ctx.drawImage(image,(w-side)/2,(h-side)/2,side,side,0,0,256,256);
   for(const quality of [.86,.7,.5,.35]){const encoded=canvas.toDataURL("image/jpeg",quality);if(encoded.startsWith("data:image/jpeg;base64,")&&encoded.length<=175000)return encoded;}
   throw Error("Não foi possível reduzir a foto.");
 }catch(e){throw Error(e instanceof Error&&/^(Imagem inválida|A preparação de fotos|Não foi possível)/.test(e.message)?e.message:"Não foi possível abrir a foto. O arquivo pode estar danificado ou o formato indisponível neste computador. Tente JPEG ou PNG.")}
 finally{image?.close?.()}
}

async function changeAccountAvatar(file=null){
 const d=accountPane;if(!d.loaded||d.saving)return;d.saving=true;d.error="";render(true);
 try{
   const payload=file?{action:"account_avatar_upload",avatar:await encodeAccountAvatar(file)}:{action:"account_avatar_remove"};
   const result=await timedPost("/api/hosted-mobile/settings",payload,18000);
   if(result.licensed!==true||result.account?.id!==d.identity.id)throw Error("A conta não foi confirmada.");
   d.identity=result.account;d.plan=result.plan_details;
   toast(file?"Foto atualizada.":"Foto removida.");
   void window.PatyRemoteSettings?.refreshAccount?.();
 }catch(e){d.error=e.message;}finally{d.saving=false;if(page==="account-profile"&&accountPane===d)render(true);}
}
async function saveAccountPane(){
 const d=accountPane;if(!d.loaded||d.saving)return;const name=d.name.trim();if(!name||name.length>120){toast("Informe um nome válido.",true);return;}
 d.saving=true;d.error="";render(true);
 try{const result=await timedPost("/api/hosted-mobile/settings",{action:"account_profile_save",name},15000);if(result.licensed!==true||result.account?.id!==d.identity.id)throw Error("A conta não foi confirmada.");d.identity=result.account;d.name=result.account.name;d.plan=result.plan_details;toast("Perfil salvo no portal.");void window.PatyRemoteSettings?.refreshAccount?.();}
 catch(e){d.error=e.message;}
 finally{d.saving=false;if(page==="account-profile")render(true);}
}
function centralArea(p=page){return navGroups.find(g=>["work","knowledge","security"].includes(g[0])&&g[3].some(([key])=>key===p));}
const areaLabels={agents:"Agentes",goals:"Metas",watches:"Monitoramento",inbox:"Entrada",research:"Pesquisa",spaces:"Espaços",files:"Estúdio",storage:"Armazenamento",drafts:"Aprovações",audit:"Auditoria"};
function areaTabs(area){return '<nav class="settings-tabs area-tabs page-tabs" aria-label="Categorias de '+esc(area[1])+'">'+area[3].map(([key,icon])=>'<button type="button" data-action="nav" data-page="'+key+'" aria-current="'+(key===page?"page":"false")+'">'+tabFace(icon,areaLabels[key])+'</button>').join("")+'</nav>';}
function drawerTarget(){return settingsTargetPage()||centralArea()?($("#centralConfigMount")||$("#content")):$("#content");}
function prepareSettingsSurface(){
 const host=$("#content");
 const area=centralArea();
 if(!settingsTargetPage()&&!area)return;
 const tab=area?area[0]+":"+page:"config:"+selectedSettingsTab();
 if(host.dataset.settingsSurface!==tab||!host.querySelector("#centralConfigMount")){
   host.innerHTML=(area?areaTabs(area):settingsTabs())+'<div id="centralConfigMount" class="central-settings"></div>';
   host.dataset.settingsSurface=tab;
   const current=host.querySelector(".page-tabs [aria-current=page]");
   current?.scrollIntoView?.({block:"nearest",inline:"nearest"});
 }
}

function render(force=false){
  const shell=$("#shell"),drawer=$("#assistantDrawer"),background=$("#content");
  shell.classList.toggle("chat-view",page==="chat");
  shell.classList.toggle("central-page",page!=="chat");
  if(drawer){drawer.hidden=true;shell.classList.remove("drawer-open");background.inert=Boolean(window.PatyOverlay?.isOpen());const backdrop=$("#drawerBackdrop");if(backdrop)backdrop.hidden=true;}
  if(settingsTargetPage()||centralArea())prepareSettingsSurface();else delete background.dataset.settingsSurface;
  if(page==="detail")background.dataset.detailSurface="active";else delete background.dataset.detailSurface;
  renderNav();
  const workspace=window.PatyHubWorkspace;
  const autonomy=window.patyAutonomy;
  const resources=window.PatyResources;
  if(page==="resources"&&resources){window.PatyRemoteSettings?.deactivate();autonomy?.deactivate();workspace.deactivate();resources.mount(drawerTarget(),{api,toast,navigate});lastRender="resources";return;}
  resources?.deactivate();
  if(page==="autonomy"&&autonomy){window.PatyRemoteSettings?.deactivate();workspace.deactivate();autonomy.mount(drawerTarget());lastRender="autonomy";return;}
  autonomy?.deactivate();
  const config=window.PatyRemoteSettings;
  if(config?.isPage(page)){workspace.deactivate();config.mount(drawerTarget(),page);lastRender="config:"+page;return;}
  if(page!=="settings")config?.deactivate();
  if(workspace.isPage(page)){workspace.mount(drawerTarget(),page,{api,toast,navigate,icon:ico,confirm,modal:modalOpen,escape:esc,openMission});lastRender="workspace:"+page;return;}
  workspace.deactivate();
  let html=["account-profile","account-plan"].includes(page)?accountPanePage():page==="chat"?chatPage():page==="control"?controlPage():page==="history"?chatHistory():page==="missions"?missionList():page==="agents"?agentsPage():page==="providers"?providersPage():page==="settings"?settingsPage():page==="detail"?detailPage():overview();
  if(!force&&html===lastRender){syncPresence();return;}
  const target=drawerTarget();
  if(page==="chat"&&patchChatShell(target,html)){lastRender=html;syncPresence();return;}
  const priorFocus=document.activeElement, editableFocus=["missionSearch","chatInput","instructionsInput","accountProfileName"].includes(priorFocus?.id)?priorFocus.id:null;
  const selection=editableFocus?[priorFocus.selectionStart,priorFocus.selectionEnd]:null;
  const openProviders=[...target.querySelectorAll("details.provider-compact[open]")].map(e=>e.dataset.provider);
  const ollamaOpen=target.querySelector("details.provider-setup[open]")!=null;
  const oldLog=$("#chatLog"),oldId=oldLog?.dataset.chat,oldTop=oldLog?.scrollTop||0;
  const stick=!oldLog||oldLog.scrollHeight-oldLog.scrollTop-oldLog.clientHeight<100;
  // Keep the live portal-permission mount across local state refreshes.
  // A pending confirmation references its actual row; remounting a fresh
  // empty panel here could discard the user's confirmed request.
  const portalMount=page==="settings"?target.querySelector("#portalPermissionMount"):null;
  target.innerHTML=html;lastRender=html;
  const nextPortalMount=page==="settings"?target.querySelector("#portalPermissionMount"):null;
  if(portalMount&&nextPortalMount)nextPortalMount.replaceWith(portalMount);
  for(const el of target.querySelectorAll("details.provider-compact"))if(openProviders.includes(el.dataset.provider))el.open=true;
  if(ollamaOpen){const el=target.querySelector("details.provider-setup");if(el)el.open=true;}
  if(page==="settings"&&!portalMount)window.PatyRemoteSettings?.mountPermissions?.($("#portalPermissionMount"));
  if(editableFocus){const el=$("#"+editableFocus);if(el){el.focus({preventScroll:true});try{el.setSelectionRange(selection[0],selection[1])}catch(e){}}}
  const log=$("#chatLog");if(page==="chat"&&log){if(chatFollow.delete(chatKey())||stick||oldId!==log.dataset.chat)log.scrollTop=log.scrollHeight;else log.scrollTop=oldTop;}if(page==="chat")syncChatComposer();syncPresence();
}
async function refresh(force=false,showError=false){
  if(busy)return;busy=true;
  try{const state=await api("/api/state");bootstrapInfo=state.local_bootstrap||bootstrapInfo;data={providers:safeData(state.providers),catalogue:safeData(state.catalogue),agents:safeData(state.agents),missions:safeData(state.missions),settings:state.settings||{},platform:state.platform||{},chats:safeData(state.chats).filter(c=>!deletedChats.has(String(c.id))),assistant_profile:state.assistant_profile||{}};if(page==="providers"||page==="settings"){try{const grants=await api("/api/consent/providers");providerGrants=safeData(grants.providers);grantsLoaded=true;}catch(e){grantsLoaded=false;}try{modelFallbackConfig=await api("/api/operator/model-fallback");}catch(e){modelFallbackConfig=null;}if(page==="settings"){try{computerConfig=await api("/api/operator/computer/settings");}catch(e){computerConfig=null;}try{autonomyConfig=await api("/api/autonomy/configuration");}catch(e){autonomyConfig=null;}try{const privacy=await api("/api/v3/privacy");operatorPrivacy=typeof privacy.blind==="boolean"?privacy.blind:null;}catch(e){operatorPrivacy=null;}}}if(page==="detail"&&missionId!=null){mission=await api("/api/missions/"+encodeURIComponent(missionId));}if(page==="chat"){if(!chatSelected&&chatId==null&&data.chats.length)chatId=data.chats[0].id;chatSelected=true;}if(chatId!=null){const id=chatId;const next=await api("/api/chat/"+encodeURIComponent(id));if(String(chatId)===String(id)&&!deletedChats.has(String(id))){chat=next;recoverChatJob(next);}}render(force)}catch(e){if(showError)toast(e.message,true);if(!lastRender)drawerTarget().innerHTML='<div class="screen-error"><h2>Não foi possível conectar</h2><p>'+esc(e.message)+'</p><br>'+button("Tentar novamente","refresh","refresh","secondary")+'</div>'}finally{busy=false}
}
async function openMission(id,tab=null){
  const m=await api("/api/missions/"+encodeURIComponent(id));mission=m;missionId=id;missionTab=tab||(m.status==="aguardando_acoes"?"actions":["falhou","cancelada","interrompida"].includes(m.status)?"events":"runs");page="detail";render(true);drawerTarget().scrollTop=0;$("#shell").classList.remove("menu-open");
}
function navigate(p){setHeaderNavigation(false);if(p==="remote-open")p="settings";if(window.PatyOverlay?.isOpen())window.PatyOverlay.close();if(p!=="chat"){window.PatyLocalVoice?.stop?.();window.PatyVision?.stop?.();stopVoiceConversation();stopDictation();if(realtimeSession)realtimeStop();}page=Object.hasOwn(pages,p)?p:"chat";if(p!=="missions"){searchTerm="";missionFilter=""}mission=null;missionId=null;lastRender="";$("#shell").classList.remove("menu-open");syncSidebar();render(true);if(["account-profile","account-plan"].includes(page))void loadAccountPane();if(page==="control"&&settingsTab==="instructions")void loadInstructions();if(page==="overview")void updateNeuralTelemetry();if(["chat","providers","settings"].includes(page))refresh(true,true);$("#content").scrollTop=0;}
function providerOptions(selected=null,inherit=false){return (inherit?'<option value="">Escolha automática</option>':'<option value="" disabled'+(selected==null?" selected":"")+'>Selecione o provedor</option>')+data.providers.map(p=>'<option value="'+esc(p.id)+'"'+(String(p.id)===String(selected)?" selected":"")+(!providerReady(p)&&String(p.id)!==String(selected)?" disabled":"")+'>'+esc(p.name)+' · '+esc(modelLabel(p))+(providerReady(p)?"":" · pendente")+'</option>').join("")}
function field(label,name,value="",type="text",attrs="",hint="",full=false){return '<label class="field'+(full?" full":"")+'"><span>'+esc(label)+'</span><input type="'+esc(type)+'" name="'+esc(name)+'" value="'+esc(value)+'" '+attrs+'>'+(hint?'<span class="hint">'+esc(hint)+'</span>':"")+'</label>'}
function select(label,name,options,attrs="",hint="",full=false){return '<label class="field'+(full?" full":"")+'"><span>'+esc(label)+'</span><select name="'+esc(name)+'" '+attrs+'>'+options+'</select>'+(hint?'<span class="hint">'+esc(hint)+'</span>':"")+'</label>'}
function area(label,name,value="",attrs="",hint="",full=true){return '<label class="field'+(full?" full":"")+'"><span>'+esc(label)+'</span><textarea name="'+esc(name)+'" '+attrs+'>'+esc(value)+'</textarea>'+(hint?'<span class="hint">'+esc(hint)+'</span>':"")+'</label>'}
function toggle(label,name,checked,description){return '<label class="toggle-row"><div><strong>'+esc(label)+'</strong><small>'+esc(description)+'</small></div><input type="checkbox" name="'+esc(name)+'" class="switch" '+(checked?" checked":"")+' role="switch"></label>'}
function toId(v){if(v==null||v==="")return null;const obj=[...data.providers,...data.agents].find(x=>String(x.id)===String(v));return obj?.id??v}
const modal=$("#modal"), modalForm=$("#modalForm");
let auxOverlay=null;
const overlayPanel=$("#patyOverlay"),overlayBackdrop=$("#patyOverlayBackdrop"),overlayBody=$("#patyOverlayBody");
function toggleOverlaySurface(open){
  const shell=$("#shell"),background=$("#content"),drawer=$("#assistantDrawer"),top=$("#shell .topbar");
  overlayPanel.hidden=!open;overlayBackdrop.hidden=!open;shell.classList.toggle("aux-open",open);
  background.inert=open;if(drawer)drawer.inert=open;if(top)top.inert=open;
}
window.PatyOverlay={
  open({id,title,body,onClose}={}){
    this.close();const origin=document.activeElement;auxOverlay={id:String(id||"panel"),onClose,origin};
    $("#patyOverlayTitle").textContent=String(title||"Paty");overlayBody.replaceChildren();
    if(typeof body==="string")overlayBody.innerHTML=body;else if(body)overlayBody.append(body);
    toggleOverlaySurface(true);overlayBody.scrollTop=0;overlayBody.focus({preventScroll:true});return overlayBody;
  },
  close(id){if(!auxOverlay||(id!=null&&String(id)!==auxOverlay.id))return false;
    const old=auxOverlay;auxOverlay=null;toggleOverlaySurface(false);overlayBody.replaceChildren();
    try{old.onClose?.();}catch(e){}
    if(old.origin?.isConnected&&!old.origin.closest?.("[inert]"))try{old.origin.focus({preventScroll:true})}catch(e){}
    return true;},
  isOpen(id){return !!auxOverlay&&(id==null||String(id)===auxOverlay.id);}
};
$("#drawerBackdrop").addEventListener("click",()=>{if(!window.PatyOverlay.isOpen())navigate("chat")});
$("#patyOverlayClose").addEventListener("click",()=>window.PatyOverlay.close());
overlayBackdrop.addEventListener("click",()=>window.PatyOverlay.close());
document.addEventListener("keydown",e=>{
  if(e.key==="Escape"&&window.PatyOverlay.isOpen()&&!modal.open){e.preventDefault();e.stopImmediatePropagation();window.PatyOverlay.close();return;}
  if(e.key==="Tab"&&window.PatyOverlay.isOpen()&&!modal.open){
    const items=[...overlayPanel.querySelectorAll('button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),a[href],[tabindex="0"]')].filter(el=>el.getClientRects().length);
    if(items.length&&((e.shiftKey&&document.activeElement===items[0])||(!e.shiftKey&&document.activeElement===items.at(-1))||!overlayPanel.contains(document.activeElement))){e.preventDefault();(e.shiftKey?items.at(-1):items[0]).focus();}
  }
},true);
let modalEpoch=0,modalCleanup=null;
function closeModalLifecycle(){const cleanup=modalCleanup;modalCleanup=null;modalEpoch++;if(cleanup)cleanup();}
function modalOpen(title,body,submit=null,confirm="Salvar",kicker="CENTRAL"){
  if(modal.open)modal.close();closeModalLifecycle();modalSubmit=submit;
  $("#modalTitle").textContent=title;$("#modalKicker").textContent=kicker;$("#modalBody").innerHTML=body;$("#confirmModal").textContent=confirm;$("#confirmModal").hidden=!submit;$("#cancelModal").textContent=submit?"Cancelar":"Fechar";$("#confirmModal").disabled=false;
  modal.showModal();
}
function modalClose(){if(modal.open)modal.close();closeModalLifecycle();modalSubmit=null;}
function modalError(message){$("#modalBody").querySelector(".form-error")?.remove();const d=document.createElement("div");d.className="form-error";d.setAttribute("role","alert");d.textContent=message;$("#modalBody").append(d);d.scrollIntoView({block:"nearest"});}
modalForm.addEventListener("submit",async e=>{
  e.preventDefault();if(!modalSubmit)return;
  const submit=modalSubmit, epoch=modalEpoch, fd=new FormData(modalForm);$("#confirmModal").disabled=true;
  try{await submit(fd);if(epoch===modalEpoch)modalClose();await refresh(true)}catch(err){if(epoch===modalEpoch&&modal.open)modalError(err.message);else toast(err.message,true)}finally{if(epoch===modalEpoch)$("#confirmModal").disabled=false}
});
$("#closeModal").addEventListener("click",modalClose);$("#cancelModal").addEventListener("click",modalClose);
modal.addEventListener("cancel",e=>{if(modal.dataset.updateInstalling==="1"){e.preventDefault();return;}closeModalLifecycle();modalSubmit=null});
modal.addEventListener("click",e=>{if(e.target===modal&&modal.dataset.updateInstalling!=="1")modalClose()});
function confirm(title,message,submit,confirmLabel="Confirmar",warn=true){modalOpen(title,note(message,warn),submit,confirmLabel,"CONFIRMAÇÃO")}
function providerModal(p={}){
  const initial=providerPreset(p)||(p.id==null?data.catalogue.find(c=>c.id&&c.url):null);
  const ad=p.adapter||initial?.adapter||"openai", initialMode=modelMode(p), initialPolicy=p.model_policy||"free_first";
  const catalogueOptions='<option value=""'+(!initial?" selected":"")+'>Personalizado / compatível</option>'+data.catalogue.filter(c=>c.id&&c.url).map(c=>'<option value="'+esc(c.id)+'"'+(String(initial?.id)===String(c.id)?" selected":"")+'>'+esc(c.name)+'</option>').join("");
  const adapterOptions=[["openai","OpenAI / compatível"],["anthropic","Anthropic"],["gemini","Google Gemini"]].map(([k,v])=>'<option value="'+k+'"'+(ad===k?" selected":"")+'>'+v+'</option>').join("");
  modalOpen(p.id!=null?"Editar provedor":"Conectar provedor",'<div class="provider-compact">'+
    select("Serviço de IA","catalogue_id",catalogueOptions,"","",true)+
    '<div id="keyLink"></div>'+field("Chave da API","secret","","password",'autocomplete="new-password" placeholder="'+(p.has_secret?"Chave já cadastrada — cole outra para substituir":"Cole a chave aqui")+'"',"",true)+
    '<div class="provider-test-row"><button type="button" class="secondary compact" id="discoverModels">'+ico("refresh")+'Consultar modelos</button><button type="button" class="secondary" id="testProvider">'+ico("check")+'Testar conexão</button><button type="button" class="textbutton" id="cancelProviderTest" hidden>Cancelar teste</button><span class="small muted" id="providerTestHint">Consultar modelos não gera texto. O teste pode consumir créditos.</span></div><div id="testStatus" class="wizard-state" role="status" aria-live="polite" hidden></div><div id="pendingSaveHint" class="wizard-state warn" aria-live="polite" hidden></div>'+
    '<details id="providerAdvanced" class="wizard-advanced"'+(!initial?" open":"")+'><summary>'+ico("settings")+' Configuração avançada</summary><div class="fieldgrid">'+
      field("Nome da conta (opcional)","name",p.name||"","text","maxlength=100 placeholder='Gerado automaticamente'","",true)+
      select("Adaptador","adapter",adapterOptions,"","",true)+field("Endpoint da API","url",p.url||initial?.url||"https://api.openai.com/v1","url","required","",true)+
      select("Modo de seleção","model_mode",'<option value="auto"'+(initialMode==="auto"?" selected":"")+'>Automático (recomendado)</option><option value="manual"'+(initialMode==="manual"?" selected":"")+'>Manual</option>',"","",true)+
      select("Preferência de custo","model_policy",'<option value="free_first"'+(initialPolicy==="free_first"?" selected":"")+'>Priorizar gratuitos</option><option value="free_only"'+(initialPolicy==="free_only"?" selected":"")+'>Somente gratuitos confirmados</option><option value="value"'+(initialPolicy==="value"?" selected":"")+'>Equilíbrio entre custo e capacidade</option>',"","Priorizar gratuitos pode selecionar um modelo pago se não houver gratuito confirmado.",true)+
      '<div id="autoModelSummary" class="field full small muted" role="status">'+esc(p.model?p.model+" · "+modelCostLabel(p.model_cost):"O modelo é escolhido automaticamente.")+'</div>'+
      '<div id="manualModelFields" class="field full"'+(initialMode==="auto"?" hidden":"")+'><div id="modelPicker" hidden></div>'+field("Identificador do modelo","model",p.model||"","text","placeholder='Modelo retornado pelo provedor'","",true)+'</div>'+
      '<div id="discoveryStatus" hidden></div>'+
      field("Tempo limite (segundos)","timeout",p.timeout??90,"number","min=5 max=90 required")+field("Limite de tokens","max_tokens",p.max_tokens??2048,"number","min=1 max=65536 required")+
      (p.has_secret?'<div class="field full">'+toggle("Remover credencial salva","clear_secret",false,"Apaga a chave existente ao salvar.")+'</div>':"")+
    '</div></details></div>',
    async fd=>{clearTimeout(timer);const payload=providerPayload(fd,true);if(!payload.clear_secret&&!testToken&&!usable())throw Error("Cole a chave da API ou configure um serviço local.");if(testToken)payload.test_token=testToken;else if(!payload.clear_secret){payload.save_pending=true;}await post("/api/provider/save",payload,payload.save_pending?"Configuração salva como pendente. Teste e salve novamente para ativar.":payload.clear_secret?"Credencial removida.":"Provedor ativado: teste aprovado.")},
    "Salvar provedor","PROVEDORES DE IA");
  const f=modalForm.elements,status=$("#discoveryStatus"),testStatus=$("#testStatus"),discoverBtn=$("#discoverModels"),testBtn=$("#testProvider"),picker=$("#modelPicker"),keyLink=$("#keyLink"),summary=$("#autoModelSummary"),manualFields=$("#manualModelFields"),saveBtn=$("#confirmModal");
  const cancelTestBtn=$("#cancelProviderTest"),pendingSaveHint=$("#pendingSaveHint");
  let sequence=0,pending=false,testing=false,timer=null,modelResults=[],testToken=null,testJob=null;
  function cancelRemote(job){if(job)timedPost("/api/provider/test/cancel",{job_id:job},5000).catch(()=>{});}
  function abandonTest(){const job=testJob;testJob=null;cancelRemote(job);}
  modalCleanup=()=>{sequence++;clearTimeout(timer);abandonTest();};
  const autoMode=()=>f.model_mode.value==="auto";
  const normalized=v=>String(v||"").trim().replace(/\/$/,"");
  const identity=()=>String(p.adapter||ad)===f.adapter.value&&normalized(p.url)===normalized(f.url.value);
  const currentPreset=()=>data.catalogue.find(c=>String(c.id)===f.catalogue_id.value);
  const ollamaLocal=()=>currentPreset()?.id==="ollama";
  const showStatus=(elem,value,kind="")=>{elem.textContent=value;elem.className="wizard-state "+kind;elem.hidden=!value};
  function usable(){return !f.clear_secret?.checked&&Boolean(f.secret.value.trim()||(p.id!=null&&p.has_secret&&identity())||isLocalProvider({url:f.url.value,adapter:f.adapter.value})||currentPreset()?.requires_key===false)}
  function buttons(){
    const cleared=Boolean(f.clear_secret?.checked),canSavePending=usable()&&!testToken;
    testBtn.disabled=pending||testing||!usable()||(!autoMode()&&!f.model.value.trim());discoverBtn.disabled=pending||testing||!usable();
    saveBtn.disabled=pending||testing||!Boolean(testToken||cleared||canSavePending);
    saveBtn.textContent=cleared?"Remover credencial":testToken?"Salvar provedor":canSavePending?"Salvar pendente":"Salvar provedor";
    showStatus(pendingSaveHint,canSavePending?(providerReady(p)?"Sem um novo teste aprovado, salvar deixa esta conta inativa.":"Você pode guardar a configuração agora. A conta ficará inativa até um teste responder com sucesso."):"","warn");
    cancelTestBtn.hidden=!testing;testBtn.innerHTML=ico(testing?"clock":"check")+(testing?"Testando…":"Testar conexão");
  }
  function syncMode(){manualFields.hidden=autoMode();f.model.required=false;f.model_policy.disabled=!autoMode();summary.hidden=!autoMode();}
  function providerPayload(fd,save=false){
    const secret=String(fd.get("secret")||"").trim(),catalogue_id=String(fd.get("catalogue_id")||""),url=String(fd.get("url")||"").trim(),adapter=String(fd.get("adapter")||""),name=String(fd.get("name")||"").trim(),clear=fd.has("clear_secret"),model=String(fd.get("model")||"").trim();
    if(!url)throw Error("Informe o endereço da API.");
    let u;try{u=new URL(url)}catch(e){throw Error("Informe um endereço de API válido.")}
    if(u.username||u.password||u.hash||u.search||!(u.protocol==="https:"||(u.protocol==="http:"&&["localhost","127.0.0.1","[::1]"].includes(u.hostname))))throw Error("O endereço deve usar HTTPS ou HTTP local, sem credenciais, parâmetros ou fragmentos.");
    const c=currentPreset(),same=identity();
    const loop=v=>normalized(v).replace("//127.0.0.1:11434","//localhost:11434");
    if(c&&loop(c.url)!==loop(url))throw Error("Para usar outro endpoint, selecione Personalizado.");
    if(c&&c.adapter!==adapter)throw Error("O adaptador não corresponde ao serviço selecionado.");
    if(clear&&secret)throw Error("Desative a remoção da credencial para fornecer uma nova chave.");
    const existing=p.id!=null&&same&&p.has_secret&&!clear;
    if(!save&&!secret&&!existing&&!isLocalProvider({url,adapter})&&c?.requires_key!==false)throw Error("Cole a chave da API para consultar este provedor.");
    if(save&&p.id!=null&&p.has_secret&&!same&&!secret&&!clear)throw Error("Ao trocar o serviço, informe uma chave nova ou remova a chave anterior.");
    const result={adapter,url,timeout:Number(fd.get("timeout")),catalogue_id,model_mode:String(fd.get("model_mode")||"auto"),model_policy:String(fd.get("model_policy")||f.model_policy.value||"free_first")};
    if(name)result.name=name;
    if(p.id!=null)result.id=p.id;
    if(secret)result.secret=secret;
    if(clear)result.clear_secret=true;
    if(!autoMode()){if(model)result.model=model;}
    else if(save)result.model=testToken?"":model;
    if(save)result.max_tokens=Number(fd.get("max_tokens"));
    return result;
  }
  function updateLinks(){
    const c=currentPreset();keyLink.replaceChildren();
    const local=ollamaLocal(),secretField=f.secret.closest("label"),hint=$("#providerTestHint");
    if(secretField)secretField.hidden=local;
    f.secret.disabled=local;
    if(local){
      f.secret.value="";
      keyLink.innerHTML='<div class="ollama-setup"><p>Prepare o modelo local sem terminal.</p>'+button("Preparar Ollama","download","ollama-open","primary compact")+'</div>';
      if(hint)hint.textContent="Sem chave de API. Usa modelos locais já baixados.";
    }else{
      if(hint)hint.textContent="Consultar modelos não gera texto. O teste pode consumir créditos.";
      if(c?.key_url){try{const u=new URL(c.key_url);if(u.protocol==="https:"&&!u.username&&!u.password){const a=document.createElement("a");a.href=u.href;a.target="_blank";a.rel="noopener noreferrer";a.className="wizard-key-link";a.innerHTML=ico("key")+'<span>Obter chave da API no portal oficial</span>'+ico("arrow");keyLink.append(a)}}catch(e){}}
    }
  }
  function invalidate(resetModel=false){
    sequence++;clearTimeout(timer);abandonTest();pending=false;testing=false;testToken=null;modelResults=[];picker.hidden=true;picker.replaceChildren();
    if(resetModel||autoMode())f.model.value="";
    if(autoMode())summary.textContent="O modelo será escolhido automaticamente.";
    showStatus(status,"");showStatus(testStatus,"");buttons();
  }
  function setModelResults(results,recommended,cost){
    modelResults=Array.from(new Set(safeData(results).map(x=>typeof x==="string"?x:x?.id).filter(x=>typeof x==="string"&&x.length)));
    const models=new Map(safeData(results).map(x=>typeof x==="string"?[x,x]:[x?.id,x?.name||x?.id]));
    if(!modelResults.length||!modelResults.includes(recommended)){picker.hidden=true;picker.replaceChildren();if(autoMode()){f.model.value="";summary.textContent="Nenhum modelo elegível confirmado."}showStatus(status,"Nenhum modelo elegível confirmado.","warn");return;}
    const current=f.model.value.trim(),val=autoMode()?recommended:modelResults.includes(current)?current:recommended;
    picker.innerHTML=select("Modelos disponíveis","model_pick",modelResults.map(id=>'<option value="'+esc(id)+'"'+(id===val?" selected":"")+'>'+esc(models.get(id)||id)+(id===recommended?" · recomendado":"")+'</option>').join(""),"",modelResults.length+" disponíveis",true);
    picker.hidden=autoMode();f.model.value=val;
    f.model_pick.addEventListener("change",()=>{if(!autoMode()){f.model.value=f.model_pick.value;sequence++;abandonTest();pending=false;testing=false;testToken=null;showStatus(testStatus,"");buttons()}});
    if(autoMode())summary.textContent="Modelo escolhido: "+recommended+" · "+modelCostLabel(cost||"unknown");
    showStatus(status,modelResults.length+" modelos encontrados. O teste de geração ainda é necessário.");
  }
  async function discover(){
    clearTimeout(timer);if(pending||testing||!modal.open||!discoverBtn.isConnected||!usable())return;
    let payload;try{payload=providerPayload(new FormData(modalForm));}catch(e){showStatus(status,e.message,"warn");return;}
    const attempt=++sequence;pending=true;testToken=null;buttons();showStatus(status,"Consultando modelos…","working");showStatus(testStatus,"Verificando modelos disponíveis… aguarde até 45 segundos.","working");
    try{const r=await timedPost("/api/provider/discover",payload,48000);if(attempt!==sequence||!discoverBtn.isConnected)return;setModelResults(r.models,r.recommended,r.recommended_cost);showStatus(testStatus,modelResults.length?"Modelos disponíveis consultados. Teste a geração para ativar a conta.":"Nenhum modelo elegível. Salve como pendente ou ajuste a configuração.",modelResults.length?"":"warn");}
    catch(e){if(attempt===sequence&&discoverBtn.isConnected){showStatus(status,e.message,"warn");showStatus(testStatus,e.message+" Você pode tentar novamente ou salvar pendente.","warn")}}
    finally{if(attempt===sequence&&discoverBtn.isConnected){pending=false;buttons()}}
  }
  const scheduleDiscovery=()=>{clearTimeout(timer);if(usable())timer=setTimeout(discover,350)};
  async function runTest(){
    if(testBtn.disabled||testing||pending)return;
    clearTimeout(timer);let payload;try{payload=providerPayload(new FormData(modalForm));payload.approve_test=true;}catch(e){showStatus(testStatus,e.message,"warn");return;}
    const attempt=++sequence, deadline=Date.now()+68000;testing=true;testToken=null;buttons();showStatus(testStatus,"Testando conexão… aguarde até 1 minuto.","working");
    let job=null;
    try{
      const started=await timedPost("/api/provider/test/start",payload,8000);job=started.job_id;
      if(!job)throw Error("Não foi possível iniciar o teste. Tente novamente.");
      if(attempt!==sequence||!testBtn.isConnected){cancelRemote(job);return;}
      testJob=job;
      while(attempt===sequence&&testBtn.isConnected){
        if(Date.now()>=deadline){cancelRemote(job);throw Error("O teste atingiu o limite de espera. Tente novamente ou use outro provedor.");}
        const state=await timedPost("/api/provider/test/status",{job_id:job},Math.min(10000,Math.max(1,deadline-Date.now())));
        if(attempt!==sequence||!testBtn.isConnected)return;
        if(state.status==="running"){await sleep(650);continue;}
        if(state.status!=="success")throw Error(str(state.error)||({cancelled:"Teste cancelado.",timeout:"Tempo limite atingido. Tente novamente."}[state.status]||"O provedor não confirmou a conexão."));
        const result=state.result||{};
        if(!result.test_token||!result.model)throw Error("O provedor não confirmou o teste. Tente novamente.");
        testToken=result.test_token;f.model.value=result.model;
        if(autoMode())summary.textContent="Modelo confirmado: "+result.model+" · "+modelCostLabel(result.model_cost||"unknown");
        showStatus(testStatus,"Conexão OK. Você já pode salvar.","good");return;
      }
    }catch(e){if(attempt===sequence&&testBtn.isConnected){if(job)cancelRemote(job);showStatus(testStatus,e.message+" Você pode tentar novamente ou salvar pendente.","warn")}}
    finally{if(attempt===sequence&&testBtn.isConnected){testJob=null;testing=false;buttons()}}
  }
  cancelTestBtn.addEventListener("click",()=>{sequence++;abandonTest();testing=false;testToken=null;showStatus(testStatus,"Teste cancelado. Você pode tentar novamente.","warn");buttons()});
  f.catalogue_id.addEventListener("change",()=>{
    const c=currentPreset();if(c){f.adapter.value=c.adapter;f.url.value=c.url;$("#providerAdvanced").open=false;}else{$("#providerAdvanced").open=true;}
    f.secret.value="";if(f.clear_secret)f.clear_secret.checked=false;f.model_mode.value="auto";f.model_policy.value="free_first";syncMode();invalidate(true);updateLinks();if(usable())scheduleDiscovery();
  });
  f.adapter.addEventListener("change",()=>{if(!currentPreset()){const defaults={openai:"https://api.openai.com/v1",anthropic:"https://api.anthropic.com/v1",gemini:"https://generativelanguage.googleapis.com/v1beta"};if(!p.id||Object.values(defaults).includes(f.url.value))f.url.value=defaults[f.adapter.value];}invalidate(true);scheduleDiscovery()});
  f.url.addEventListener("input",()=>{invalidate(true);scheduleDiscovery()});
  f.secret.addEventListener("input",()=>{invalidate(false);scheduleDiscovery()});
  f.secret.addEventListener("change",()=>{if(!modelResults.length&&!pending&&!testing&&!testToken)scheduleDiscovery()});
  f.clear_secret?.addEventListener("change",()=>{invalidate(false);if(!f.clear_secret.checked)scheduleDiscovery()});
  f.model_mode.addEventListener("change",()=>{syncMode();invalidate(autoMode());if(autoMode())scheduleDiscovery()});
  f.model_policy.addEventListener("change",()=>{invalidate(true);if(autoMode())scheduleDiscovery()});
  f.model.addEventListener("input",()=>{sequence++;abandonTest();pending=false;testing=false;testToken=null;showStatus(testStatus,"");buttons()});
  f.timeout.addEventListener("change",()=>{sequence++;abandonTest();pending=false;testing=false;testToken=null;showStatus(testStatus,"");buttons()});
  discoverBtn.addEventListener("click",discover);testBtn.addEventListener("click",runTest);updateLinks();syncMode();buttons();
  if(providerPending(p))showStatus(testStatus,"Configuração guardada. Teste usando a chave já cadastrada para ativar a conta.","warn");
  else if(autoMode()&&usable()&&!p.model)scheduleDiscovery();
}

/* Chat is a local workspace feature, distinct from any external ChatGPT account. */
function chatKey(id=chatId){return id==null?"new":String(id)}
function assistantName(){return String(data.assistant_profile?.name||"Paty")}
function chatDraft(){return chatDrafts.get(chatKey())||""}
function setChatDraft(value,focus=true){chatDrafts.set(chatKey(),value);const el=$("#chatInput");if(el){el.value=value;if(focus)el.focus()}syncChatComposer();}
function voiceStatusMarkup(){if(voiceSession)return '<span class="voice-status '+(voiceSession.state==="listening"?"listening":"")+'" role="status" aria-live="polite">'+ico(voiceSession.state==="speaking"?"speaker":voiceSession.state==="listening"?"mic":"activity")+'<span class="voice-wave" aria-hidden="true"><i></i><i></i><i></i><i></i></span>'+esc({starting:"Abrindo microfone…",listening:"Ouvindo você…",processing:"Preparando resposta…",speaking:assistantName()+" está falando…",consenting:"Aguardando sua autorização…"}[voiceSession.state]||"Conversa por voz ativa")+'</span>';if(chatRecognition)return '<span class="voice-status listening" role="status" aria-live="polite">'+ico("mic")+'<span class="voice-wave" aria-hidden="true"><i></i><i></i><i></i><i></i></span>Gravando ditado…</span>';return "";}
function syncVoiceUi(){const status=$("#voiceStatus");if(status)status.innerHTML=voiceStatusMarkup();const voice=$("#chatVoice");if(voice){voice.innerHTML=ico(voiceSession?"stop":"speaker")+esc(voiceSession?"Encerrar voz":"Voz por turnos");voice.classList.toggle("recording",Boolean(voiceSession));voice.setAttribute("aria-pressed",String(Boolean(voiceSession)));}const input=$("#chatInput");if(input)input.readOnly=false;syncPresence();}
function chatNaturalText(value){let raw=String(value??"");const trimmed=raw.trim().replace(/^```(?:json)?\s*/i,"").replace(/\s*```$/,"").trim();if(trimmed.startsWith("{")&&/["\']message["\']\s*:/.test(trimmed)){try{const obj=JSON.parse(trimmed);if(typeof obj.message==="string")raw=obj.message;}catch(e){const m=trimmed.match(/"message"\s*:\s*("(?:[^"\\]|\\.)*")/s);if(m){try{const text=JSON.parse(m[1]);if(typeof text==="string")raw=text;}catch(e){}}if(raw===String(value??""))return "A resposta recebida estava em formato incompatível. Tente novamente.";}}return raw;}
function chatTextMarkup(value){return esc(chatNaturalText(value)).replace(/\*\*([^*\n]+)\*\*/g,"<strong>$1</strong>").replace(/__([^_\n]+)__/g,"<strong>$1</strong>").replace(/(^|\n)#{1,6}\s+([^\n]+)/g,"$1<strong>$2</strong>").replace(/`([^`\n]+)`/g,"<code>$1</code>");}
function syncLocalVoiceControl(){
 const mic=$("#content .chat-compose-actions [data-action=companion-local-conversation]");
 if(!mic)return;
 const active=Boolean(window.PatyLocalVoice?.busy?.()||realtimeSession),label=active?"Encerrar conversa":appearance.voiceMode==="realtime"?"Conversar em tempo real":"Conversar por voz";
 if(mic.getAttribute("aria-label")!==label||mic.dataset.voiceActive!==String(active)){
   mic.innerHTML=ico(active?"stop":"mic");mic.title=label;mic.setAttribute("aria-label",label);mic.setAttribute("aria-pressed",String(active));mic.dataset.voiceActive=String(active);mic.classList.toggle("recording",active);
 }
 const stop=$("#content .chat-compose-actions [data-action=chat-cancel]");if(stop)stop.hidden=active;
}
function syncChatComposer(){syncLocalVoiceControl();const input=$("#chatInput");if(input)input.placeholder="Fale comigo";const send=$("#chatSend");if(send)send.disabled=!chatDraft().trim()||(!window.PatyLocalVoice?.canSendTyped?.()&&(Boolean(voiceSession||realtimeSession||window.PatyLocalVoice?.busy?.())||chatPreparing||chatJobs.has(chatKey())||chat?.status==="running"));const mic=$("#chatMic");if(mic){mic.innerHTML=ico(chatRecognition?"stop":"mic");mic.title=chatRecognition?"Parar ditado":"Ditar mensagem";mic.setAttribute("aria-label",mic.title);mic.classList.toggle("recording",Boolean(chatRecognition));mic.disabled=Boolean(voiceSession);}syncVoiceUi();}
function chatHistory(inSidebar=false){
  const fold=x=>String(x||"").normalize("NFKD").replace(/\p{M}/gu,"").toLocaleLowerCase();
  const q=fold(chatHistorySearch.trim());
  const rows=q?data.chats.filter(c=>fold(c.title).includes(q)||chatHistoryMatches?.has(String(c.id))):data.chats;
  const list=rows.length?rows.map(c=>{
    const selected=String(c.id)===String(chatId),locked=chatJobs.has(chatKey(c.id))||(selected&&(chatPreparing||voiceSession||realtimeSession||chat?.status==="running"||safeData(chat?.operators).some(o=>o.status==="running")));
    const title=c.title||"Nova conversa";
    return '<div class="chat-history-row'+(selected?' selected':'')+'"><button type="button" class="chat-history-item '+(selected?"active":"")+'" data-action="chat-open" '+idAttr(c.id)+(selected?' aria-current="true"':'')+' title="'+esc(title)+'">'+ico("chat")+'<span><strong>'+esc(title)+'</strong><small>'+esc(fmt(c.updated_at))+'</small></span></button><button type="button" class="chat-history-delete" data-action="chat-delete" '+idAttr(c.id)+' title="'+esc(locked?"Aguarde a conversa terminar":"Excluir conversa")+'" aria-label="'+esc("Excluir conversa: "+title)+'"'+(locked?" disabled":"")+'>'+ico("trash")+'</button></div>';
  }).join(""):'<p class="small muted">'+(q?(chatHistoryMatches===null?"Buscando…":"Nenhuma conversa encontrada."):"Suas conversas aparecem aqui.")+'</p>';
  return '<aside class="chat-history'+(inSidebar?' chat-history-sidebar':'')+'">'+(inSidebar?'':button("Nova conversa","plus","chat-new","secondary chat-new-button"))+'<h3>Recentes</h3><div class="chat-history-search">'+ico("search")+'<input id="chatHistorySearch" type="search" maxlength="120" aria-label="Buscar conversas" placeholder="Buscar conversas" value="'+esc(chatHistorySearch)+'"></div><div class="chat-history-list">'+list+'</div><p class="chat-history-note">'+ico("shield")+' Histórico salvo no perfil Windows, sem criptografia.</p></aside>';
}
function updateChatHistorySearch(value){
 chatHistorySearch=value;chatHistoryMatches=null;const epoch=++chatHistoryEpoch;
 clearTimeout(chatHistoryTimer);renderNav();
 if(!value.trim())return;
 chatHistoryTimer=setTimeout(async()=>{try{const answer=await post("/api/chat/search",{query:value.trim()});if(epoch!==chatHistoryEpoch)return;chatHistoryMatches=new Set(safeData(answer.ids).map(String));renderNav()}catch(_){if(epoch===chatHistoryEpoch){chatHistoryMatches=new Set();renderNav()}}},300);
}
function missionCard(message){
  const linked=message.mission||findMission(message.mission_id);
  if(linked||message.mission_id!=null){
    const id=linked?.id??message.mission_id;
    return '<section class="chat-plan linked-plan"><div class="plan-heading">'+ico("missions")+'<div><small>TAREFA</small><strong>'+esc(linked?.title||message.plan?.title||"Tarefa preparada")+'</strong></div>'+(linked?.status?badge(linked.status):"")+'</div>'+(linked?.answer?'<p class="plan-result">'+esc(str(linked.answer))+'</p>':"")+'<div class="buttonset">'+button("Acompanhar tarefa","arrow","mission-open","secondary compact",idAttr(id))+'</div></section>';
  }
  const plan=message.plan;if(!plan||typeof plan!=="object"||!String(plan.objective||"").trim())return "";
  return '<section class="chat-plan"><div class="plan-heading">'+ico("missions")+'<div><small>PROPOSTA DE TAREFA</small><strong>'+esc(plan.title||"Tarefa preparada")+'</strong></div></div><p>'+esc(plan.objective)+'</p><small class="muted">Executar com agentes coordena tarefas e arquivos. Para ações no computador, descreva o pedido na conversa. Nada é executado só pela proposta.</small><div class="buttonset">'+button("Executar com agentes","play","chat-proposal","secondary compact",idAttr(message.id))+button("Outra pasta","folder","chat-proposal-folder","textbutton",idAttr(message.id))+'</div></section>';
}
function chatMessage(m){
  const isUser=m.role==="user",role=isUser?"user":m.role==="assistant"?"assistant":"system";
  return '<article data-entry="message-'+esc(m.id)+'" class="chat-message '+role+'"><div class="chat-avatar">'+(isUser?'<span>EU</span>':ico(role==="assistant"?"sparkle":"info"))+'</div><div class="chat-message-main"><div class="chat-message-meta"><strong>'+esc(isUser?"Você":role==="assistant"?assistantName():"Sistema")+'</strong><time>'+esc(fmt(m.time))+'</time></div><div class="chat-bubble">'+ (role==="assistant"?chatTextMarkup(m.text):esc(m.text??""))+(m.incomplete?'<p class="small chat-incomplete">Resposta parcial. O conteúdo recebido foi preservado; peça para continuar.</p>':"")+(role==="assistant"?missionCard(m):"")+'</div>'+(role==="assistant"&&(m.provider||m.model||m.text)?'<div class="chat-message-tools">'+(m.provider||m.model?'<span class="small muted">'+esc([m.provider,m.model].filter(Boolean).join(" · "))+'</span>':"")+'</div>':"")+'</div></article>';
}
const operatorStatuses={prepared:"Preparado",running:"Em execução",success:"Concluído",partial:"Parcial",failed:"Falhou",cancelled:"Cancelado",interrompida:"Interrompido",timeout:"Tempo encerrado"};
async function copyOperatorDiagnostic(id){
 const o=safeData(chat?.operators).find(x=>String(x.id)===String(id));if(!o)throw Error("Operação não encontrada.");
 const lines=["PatyHub Premium "+VERSION,"Status: "+String(o.status||""),"Modo: "+String(o.scope?.mode||""),"Erro: "+String(o.error||"Sem erro registrado"),"Eventos:"];
 for(const e of safeData(o.events).slice(-16))lines.push(String(e.time||"")+" | "+String(e.text||"").slice(0,1000));
 const diagnostic=lines.join("\n");
 try{await navigator.clipboard.writeText(diagnostic);toast("Diagnóstico copiado. Você pode colar e enviar.");}
 catch(err){modalOpen("Diagnóstico da operação",note("Copie o texto abaixo. O objetivo e o resultado não são incluídos.")+area("Diagnóstico","diagnostic",diagnostic,"rows=12 readonly"),null,"","DIAGNÓSTICO");}
}
function searchResultLink(o){
 if(o.result_source!=="local_search"||!["success","partial"].includes(o.status))return "";
 const found=String(o.result||"").match(/https:\/\/[^\s<>"']+/g)||[];
 const seen=new Set(),links=[];
 for(const raw of found){
  try{
   const url=new URL(raw),host=url.hostname.toLowerCase();
   if(url.protocol!=="https:"||url.username||url.password||url.port||!/[a-z]\.[a-z]{2,}$/i.test(host)||/\.(?:local|localhost|internal|test|invalid)$/i.test(host)||seen.has(url.href))continue;
   seen.add(url.href);
   const label=host==="www.google.com"&&url.pathname==="/search"?"Abrir a pesquisa no Google":(host==="olx.com.br"||host.endsWith(".olx.com.br"))&&url.pathname.startsWith("/autos-e-pecas")&&!/-[0-9]{6,}$/.test(url.pathname)?"Abrir pesquisa na OLX":"Abrir resultado "+(links.length+1)+" · "+host;
   links.push('<a class="secondary compact" href="'+esc(url.href)+'" target="_blank" rel="noopener noreferrer">'+esc(label)+'</a>');
   if(links.length>=8)break;
  }catch(_){}
 }
 return links.length?'<div class="buttonset">'+links.join("")+'</div>':"";
}
function operatorCard(o){
 const scope=o.scope||{},status=String(o.status||"prepared"),active=["prepared","running"].includes(status),ev=safeData(o.events),providerFailure=fallbackFailure(o),localResult=o.result_source==="local_calculator";
 const target=scope.mode==="computer"?"Computador · aplicativos, navegador e pastas autorizadas":scope.mode==="window"?"Janela autorizada: "+(scope.app||"Windows"):scope.mode==="notepad"||scope.kind==="desktop"?"Bloco de Notas":scope.start_url||scope.url||"Navegador dedicado";
 return '<section class="operator-card" data-entry="operator-'+esc(o.id)+'"><div class="plan-heading">'+ico("activity")+'<div><small>OPERADOR · AÇÃO REAL</small><strong>'+esc(o.objective||"Operação")+'</strong></div><span class="badge '+(status==="success"?"good":status==="running"?"active":status==="failed"||status==="timeout"?"bad":"pending")+'">'+esc(operatorStatuses[status]||status)+'</span></div><p class="operator-target">'+esc(target)+'</p>'+(o.error?'<div class="chat-error" role="alert">'+esc(str(o.error))+(providerFailure?'<p class="small">O provedor não conseguiu responder. Isso não confirma falha na automação da janela. Confira os eventos antes de tentar novamente.</p>':'')+'</div>':"")+(status==="running"?'<div class="operator-running"><span class="spinner"></span> Executando a tarefa autorizada. Acompanhe o progresso abaixo.</div>':"")+(ev.length?'<div class="operator-events" role="log" aria-label="Eventos do operador">'+ev.slice(-12).map(e=>'<div class="operator-event"><time>'+esc(fmt(e.time))+'</time><span>'+esc(e.text||"")+'</span></div>').join("")+'</div>':"")+(o.result?'<div class="operator-result"><small class="muted">'+(localResult?'Resultado confirmado pela interface':(/^local_/.test(o.result_source)?'Ação local, sem IA':'Relato da IA sobre a execução'))+'</small><div>'+chatTextMarkup(str(o.result))+'</div>'+searchResultLink(o)+'</div>':"")+(active?'<div class="buttonset">'+button("Parar operador","stop","operator-stop","dangerbutton compact",idAttr(o.id))+'</div>':scope.mode==="computer"&&["partial","failed","timeout","interrompida","cancelled"].includes(status)?'<div class="buttonset">'+button("Revisar e tentar novamente","refresh","operator-retry","secondary compact",idAttr(o.id))+button("Copiar diagnóstico","info","operator-diagnostic","secondary compact",idAttr(o.id))+(providerFailure?button("Ativar alternativas gratuitas","network","model-fallback-open","primary compact")+button("Testar Calculadora local","activity","operator-local-test","secondary compact"):"")+'</div>':"")+'</section>';
}
function computerScopeChips(scope){
 const chips=[];
 if(scope?.allow_apps)chips.push(["browser","Apps compatíveis"]);
 if(scope?.allow_browser)chips.push(["network","Sites públicos (HTTPS)"]);
 if(safeData(scope?.roots).length)chips.push(["folder",safeData(scope?.roots).length+" pastas de trabalho"]);
 return '<div class="computer-scope-chips">'+(chips.length?chips.map(([icon,label])=>'<span>'+ico(icon)+esc(label)+'</span>').join(""):'<span>'+ico("shield")+'Nenhuma área permitida</span>')+'</div>';
}
function computerBaseScope(cfg){
 // Authorize the supported default areas as a group, preserving any
 // previously selected concrete work paths; no picker on every task.
 const previous=cfg.base_scope||cfg.scope||{};
 const roots=[...new Set([...safeData(cfg.default_roots),...safeData(previous.roots)])].slice(0,16);
 return {mode:"computer",roots,allow_browser:true,allow_apps:true};
}
function computerEffectiveScope(base,rules={}){
 const excludes=safeData(rules.excluded_roots);
 const normal=x=>String(x).replace(/\\/g,"/").replace(/\/$/,"").toLocaleLowerCase();
 const roots=safeData(base.roots).filter(path=>!excludes.some(item=>normal(path)===normal(item)||normal(path).startsWith(normal(item)+"/")));
 return {...base,roots,allow_apps:base.allow_apps&&!rules.block_apps,allow_browser:base.allow_browser&&!rules.block_browser};
}
function computerPermissionPanel(){
 const cfg=computerConfig,ready=cfg?.enabled&&cfg?.local_approval;
 return panel("Computador","",cfg?permissionRow("Comandos básicos","Calculadora, Bloco de Notas e Paint · sem arquivos ou internet",permissionToggle(cfg.basic_enabled,"basic-toggle","",false,"Comandos básicos"))+
 permissionRow("Piloto",ready?"Escopo autorizado":cfg.enabled?"Autorização precisa ser revista":"Aplicativos, navegador e pastas selecionadas",permissionToggle(ready,ready?"computer-revoke":"computer-settings","",false,"Piloto")+ib("Regras do piloto","edit","computer-rules")+(cfg.enabled&&!ready?ib("Revogar e parar","stop","computer-revoke"):"")): '<p class="small muted">Consultando permissões…</p>',"","permission-panel");
}
function computerRoutes(providers){
 const routes=safeData(providers).map(p=>({id:p.id,url:p.url,adapter:p.adapter,model:p.model,consent_token:p.consent_token}));
 if(routes.some(p=>p.id==null||!p.url||!p.adapter||!p.model||!p.consent_token))throw Error("As contas de IA mudaram. Confira novamente.");
 return routes;
}
function computerSettingsModal(cfg,onward=null,objective=""){
 const base=computerBaseScope(cfg),rules=cfg.rules||{},scope=computerEffectiveScope(base,rules),providers=safeData(cfg.providers);
 const names=providers.map(p=>p.name||p.model).join(", ");
 const cost=providers.length?" Em tarefas que exigem IA, objetivo e observações limitadas podem ser enviados às contas "+names+". Podem consumir cotas/créditos.":" Sem IA conectada: somente comandos locais compatíveis.";
 const details='<details class="wizard-advanced consent-details"><summary>'+ico("info")+' Alcance, contas e custos</summary><p class="small"><strong>Pastas de trabalho</strong></p><div class="computer-scope-chips">'+safeData(scope.roots).map(x=>'<span>'+ico("folder")+esc(x)+'</span>').join("")+'</div>'+(safeData(rules.excluded_roots).length?'<p class="small"><strong>Pastas excluídas nas Regras</strong></p>'+safeData(rules.excluded_roots).map(x=>'<p class="small muted">'+esc(x)+'</p>').join(""):"")+(providers.length?'<div class="consent-list">'+providers.map(p=>'<div class="consent-provider">'+ico("providers")+'<div><strong>'+esc(p.name||"Provedor")+'</strong><span class="small mono muted">'+esc(p.model)+' · '+esc(p.url)+'</span><span class="small muted">'+esc(modelCostLabel(p.model_cost))+'</span></div></div>').join("")+'</div>':"")+'</details>';
 modalOpen("Autorizar modo piloto",'<div class="computer-consent"><p>Autorize uma vez: a Paty usa aplicativos compatíveis, sites públicos e as pastas de trabalho deste perfil conforme suas Regras.</p>'+computerScopeChips(scope)+(objective?'<p class="small"><strong>Pedido atual:</strong> '+esc(objective)+'</p>':"")+note("Até 30 decisões em 5 minutos (tarefas de documento podem demorar mais)."+cost+" Não permite acessar credenciais, pagar, excluir, publicar ou operar áreas protegidas. Pare ou revogue quando quiser.",true)+details+'</div>',async()=>{
   const saved=await timedPost("/api/operator/computer/settings",{enabled:true,scope:base,rules_revision:rules.revision||"",approved_providers:computerRoutes(providers)},15000);computerConfig=saved;
   if(saved.local_approval!==true)throw Error("A autorização não foi salva. Confira as Regras.");
   if(onward){modalClose();await onward();}
   else toast("Modo piloto autorizado.");
 },"Autorizar","PILOTO");
}
async function showComputerSettings(){const cfg=await api("/api/operator/computer/settings");computerConfig=cfg;computerSettingsModal(cfg);}
async function showComputerRules(){
 const cfg=await api("/api/operator/computer/settings");computerConfig=cfg;
 const rules=cfg.rules||{};
 modalOpen("Regras do piloto",'<p>Exclua da atuação da Paty as pastas que não quer que ela acesse. Deixe vazio se não houver restrições pessoais. As áreas protegidas pelo sistema permanecem bloqueadas.</p>'+area("Pastas excluídas (uma por linha)","excluded_roots",safeData(rules.excluded_roots).join("\n"),"rows=4","Caminho absoluto, por exemplo C:\\Users\\Nome\\Documents\\Privado.")+toggle("Bloquear aplicativos","block_apps",rules.block_apps===true,"Não abre nem controla aplicativos do Windows.")+toggle("Bloquear navegador","block_browser",rules.block_browser===true,"Não navega em sites públicos.")+note("As alterações são aplicadas também aos comandos locais. Ao mudar Regras, o piloto é interrompido e precisa de nova autorização.",true),async fd=>{
   computerConfig=await timedPost("/api/operator/computer/settings",{rules:{excluded_roots:String(fd.get("excluded_roots")||"").split(/\r?\n/).map(x=>x.trim()).filter(Boolean),block_apps:fd.has("block_apps"),block_browser:fd.has("block_browser")}},15000);
   if(!computerConfig.local_approval)pilotMode=false;
   toast("Regras salvas.");render(true);
 },"Salvar regras","PILOTO");
}
async function revokeComputer(){
 computerConfig=await timedPost("/api/operator/computer/settings",{enabled:false},10000);
 pilotMode=false;toast("Piloto revogado e parada solicitada.");render(true);
}
function focusPilotComposer(){render(true);$("#chatInput")?.focus();}
async function activatePilot(){
 if(pilotChanging)return;pilotChanging=true;
 try{
   const cfg=await api("/api/operator/computer/settings");computerConfig=cfg;
   const operations=safeData(chat?.operators).filter(o=>["running","prepared"].includes(o.status));
   if(operations.length){
     confirm("Parar o piloto?","A operação atual será interrompida. A autorização salva permanece válida; pode ser revogada em Configurações.",async()=>{for(const item of operations)await stopOperator(item.id);},"Parar",false);return;
   }
   if(!cfg.local_approval){computerSettingsModal(cfg);return;}
   modalOpen("Piloto automático",'<p>Pedidos claros para executar ações são encaminhados automaticamente dentro do seu alcance autorizado. Conversas e perguntas continuam em texto.</p>'+computerScopeChips(cfg.scope)+note("Você pode rever, restringir ou revogar a autorização em Configurações > Assistente > Permissões e piloto.",true),async()=>navigate("settings"),"Ver permissões","PILOTO");
 }finally{pilotChanging=false;}
}

async function openOperatorChat(){
 if(chatId==null){const r=await post("/api/chat/create",{});if(r.id==null)throw Error("Não foi possível criar a conversa.");if(page!=="chat"||chatId!=null)throw Error("A conversa mudou.");const old=chatDraft();chatId=r.id;chatSelected=true;chatDrafts.set(chatKey(),old);chatDrafts.delete("new");chat={id:r.id,title:"Nova conversa",messages:[],operators:[]};}
 return chatId;
}
async function startComputerOperation(objective,alreadyConfigured=false,fromInput=false,basicRequest=false){
 const originKey=chatKey();
 const cfg=await api("/api/operator/computer/settings");computerConfig=cfg;
 if(page!=="chat"||chatKey()!==originKey)throw Error("A conversa mudou. Envie novamente.");
 const basic=basicRequest&&cfg.basic_enabled===true;
 if(!basic&&(!cfg.enabled||!cfg.local_approval)){
   if(alreadyConfigured)throw Error("As configurações ou as contas mudaram. Atualize a autorização do Computador.");
   computerSettingsModal(cfg,()=>{if(page!=="chat"||chatKey()!==originKey)throw Error("A conversa mudou. Envie novamente.");return startComputerOperation(objective,true,fromInput)},objective);return;
 }
 if(page!=="chat"||chatKey()!==originKey)throw Error("A conversa mudou. Envie novamente.");
 const id=await openOperatorChat();
 const result=await timedPost("/api/operator/prepare",{chat_id:id,objective,scope:{kind:basic?"basic":"computer"}},65000);
 if(result.id==null)throw Error("Não foi possível preparar o operador.");
 if(!result.standing_approval){
   try{await timedPost("/api/operator/cancel",{id:result.id},5000)}catch(e){}
   if(alreadyConfigured)throw Error("As contas mudaram durante a preparação. Renove a autorização.");
   const updated=await api("/api/operator/computer/settings");computerConfig=updated;computerSettingsModal(updated,()=>{if(page!=="chat"||String(chatId)!==String(id))throw Error("A conversa mudou. Envie novamente.");return startComputerOperation(objective,true,fromInput)},objective);return;
 }
 const providers=safeData(result.providers);
 try{
   if(page!=="chat"||String(chatId)!==String(id))throw Error("A conversa mudou. A operação não foi iniciada.");
   if(!result.consent_key||(!result.local_only&&!providers.length)||providers.some(p=>p.id==null||!p.url||!p.model||!p.adapter))throw Error("O operador não recebeu uma autorização válida.");
   await timedPost("/api/operator/start",{id:result.id,consent_key:result.consent_key,standing:true,approve_egress:false,approved_providers:exactProviders(providers)},15000);
 }catch(err){
   // Cancel only a still-prepared record; a timeout may have started an operation.
   try{const latest=await api("/api/chat/"+encodeURIComponent(id));const item=safeData(latest.operators).find(o=>String(o.id)===String(result.id));if(item?.status==="prepared")await timedPost("/api/operator/cancel",{id:result.id},5000);}catch(e){}
   throw err;
 }
 toast("A Paty começou a trabalhar. Acompanhe o progresso ou pare pelo cartão da operação.");
 if(fromInput&&chatDrafts.get(chatKey(id))?.trim()===objective)chatDrafts.set(chatKey(id),"");
 chatFollow.add(chatKey(id));
 const updatedChat=await api("/api/chat/"+encodeURIComponent(id));
 if(page==="chat"&&String(chatId)===String(id)){chat=updatedChat;render(true);}
 await refresh(false);
}
// Retry is explicit and reuses the original objective, never a second input.
function retryOperator(objective){
 confirm("Tentar novamente","A tarefa anterior pode ter realizado ações. Confirme que deseja repetir: "+objective,async()=>{await startComputerOperation(objective);},"Tentar novamente");
}
async function stopOperator(id){await timedPost("/api/operator/cancel",{id},10000);toast("Parada solicitada ao operador.");await refresh(true);}
function chatWelcome(){
  return '<div data-entry="welcome" class="chat-welcome"><p>Fala comigo ou escreve uma mensagem.</p></div>';
}
function chatTimeline(messages,operators){
  const items=messages.map((m,i)=>({time:String(m.time||""),index:i,html:chatMessage(m)}));
  for(const o of operators){
    const time=String(o.created_at||o.events?.[0]?.time||"");
    items.push({time,index:items.length,html:chatMessage({id:"operator-user-"+o.id,role:"user",text:o.objective,time})});
    items.push({time,index:items.length,html:operatorCard(o)});
  }
  items.sort((a,b)=>a.time.localeCompare(b.time)||a.index-b.index);
  return items.length?items.map(x=>x.html).join(""):chatWelcome();
}
function companionState(){
  const sending=chatPreparing||chat?.status==="running"||(chatJobs.has(chatKey())&&chat?.status!=="success");
  const operations=safeData(chat?.operators);
  const pilotRunning=operations.some(o=>o.status==="running"),pilotWaiting=operations.some(o=>o.status==="prepared");
  const liveVoice=realtimeSession?.state||voiceSession?.state||(chatRecognition?"listening":chatSpeaking?"speaking":"");
  const sharing=window.stage?.isSharing?.()===true;
  const vision=window.PatyVision?.status?.();
  const localVoice=window.PatyLocalVoice?.state?.();
  const localState=typeof localVoice==="string"?localVoice:localVoice?.state;
  const voiceState=liveVoice||({recording:"listening",listening:"listening",transcribing:"processing",processing:"processing",speaking:"speaking",starting:"connecting",checking:"connecting"}[localState]||"");
  const state=voiceState==="listening"?"listening":voiceState==="speaking"?"speaking":voiceState==="connecting"||voiceState==="starting"?"connecting":pilotRunning?"pilot":sharing||vision?.active===true?"vision":voiceState==="processing"||sending?"thinking":pilotWaiting||voiceState==="consenting"?"waiting":"idle";
  return {state,text:sending?"Processando":"Disponível",voice:({listening:"Ouvindo",speaking:"Falando",processing:"Processando",connecting:"Conectando",starting:"Conectando",consenting:"Autorização",connected:"Ativa"}[voiceState]||"Desligada"),
    vision:sharing?"Janela autorizada":vision?.analyzing?"Em análise":vision?.reviewing?"Prévia":vision?.capturing?"Capturando":"Desligada",pilot:pilotRunning?"Executando":pilotWaiting?"Autorização":computerConfig?.local_approval?"Autorizado":"Inativo",
    shareAvailable:window.stage?.canShare?.()===true,sharing};
}
function syncPresence(){window.PatyCompanion?.sync?.();if(typeof paintNeuralTelemetry==="function")paintNeuralTelemetry()}
let brainMode="local";try{const saved=localStorage.getItem("patyhub-brain-mode");if(["auto","local","online"].includes(saved))brainMode=saved}catch(e){}
let bootstrapInfo={};
const localVoiceOptions=[["pf_dora","Dora · feminina"],["pm_alex","Alex · masculina"],["pm_santa","Santa · masculina"]];
const realtimeVoiceOptions=["marin","cedar","alloy","ash","ballad","coral","echo","sage","shimmer","verse"].map(v=>[v,v[0].toUpperCase()+v.slice(1)]);
const voiceStyleOptions=[["natural","Natural"],["warm","Acolhedora"],["calm","Calma"],["direct","Direta"],["energetic","Animada"]];
const voiceMaturityOptions=[["neutral","Neutra"],["young_adult","Adulto jovem"],["mature_adult","Adulto maduro"]];
let appearance={theme:"teal",look:"orb",voice:"",voiceMode:"local",rate:1.0,localVoice:"pf_dora",realtimeVoice:"marin",voiceStyle:"natural",voiceMaturity:"neutral"};
try{
  const v=JSON.parse(localStorage.getItem("patyhub-appearance")||"{}");
  if(["teal","blue","violet","amber","rose"].includes(v.theme))appearance.theme=v.theme;
  if(["orb","humanoid"].includes(v.look))appearance.look=v.look;
  if(["local","realtime"].includes(v.voiceMode))appearance.voiceMode=v.voiceMode;
  if(Number.isFinite(v.rate)&&v.rate>=.75&&v.rate<=1.5)appearance.rate=v.rate;
  for(const [key,choices] of [["localVoice",localVoiceOptions],["realtimeVoice",realtimeVoiceOptions],["voiceStyle",voiceStyleOptions],["voiceMaturity",voiceMaturityOptions]])if(choices.some(([id])=>id===v[key]))appearance[key]=v[key];
}catch(e){}
function applyAppearance(){const shell=$("#shell");if(shell){shell.dataset.patyTheme=appearance.theme;shell.dataset.patyLook=appearance.look;}}
// The Central stores authoritative exact preferences. Browser-only legacy values
// are offered once, and only when the Central reports revision zero.
const appearanceKeys=["theme","look","voiceMode","localVoice","realtimeVoice","voiceStyle","voiceMaturity","rate","brainMode"];
const appearanceChoices={theme:["teal","blue","violet","amber","rose"],look:["orb","humanoid"],voiceMode:["local","realtime"],localVoice:localVoiceOptions.map(([id])=>id),realtimeVoice:realtimeVoiceOptions.map(([id])=>id),voiceStyle:voiceStyleOptions.map(([id])=>id),voiceMaturity:voiceMaturityOptions.map(([id])=>id),brainMode:["local","auto","online"]};
const legacyAppearance=Object.fromEntries(appearanceKeys.map(k=>[k,k==="brainMode"?brainMode:appearance[k]]));
let appearanceRemote=null,appearanceSyncBusy=false,appearanceWriteBusy=false,appearanceEpoch=0;
function validAppearance(values){
  return values&&Object.keys(values).length===appearanceKeys.length&&appearanceKeys.every(k=>Object.hasOwn(values,k)&&(k==="rate"?Number.isFinite(values[k])&&values[k]>=.75&&values[k]<=1.5:appearanceChoices[k].includes(values[k])));
}
function validAppearanceReceipt(r){
  return r&&Number.isSafeInteger(r.revision)&&r.revision>=0&&r.initialized===(r.revision>0)&&validAppearance(r.values);
}
function activeAppearanceVoice(){return Boolean(window.PatyLocalVoice?.busy?.()||realtimeSession||voiceSession||chatRecognition||chatSpeaking);}
function paintAppearanceReceipt(r){
  if(!validAppearanceReceipt(r))return false;
  if(appearanceRemote&&r.revision<appearanceRemote.revision)return false;
  appearanceRemote=r;
  let changed=false;
  for(const key of appearanceKeys){
    // New voice/brain choices become effective when the active voice session ends.
    if(key!=="theme"&&key!=="look"&&activeAppearanceVoice())continue;
    if(key==="brainMode"){if(brainMode!==r.values[key]){brainMode=r.values[key];changed=true;}}
    else if(appearance[key]!==r.values[key]){appearance[key]=r.values[key];changed=true;}
  }
  if(changed){
    applyAppearance();
    // Patch the existing chat (keeps draft, selection and canvas). Never replace
    // an open modal, unrelated settings page or active capture.
    if(!modal.open&&(page==="chat"||page==="control"))render(false);
    syncLocalVoiceControl();syncPresence();
  }
  return true;
}
async function syncAppearance(){
  if(appearanceSyncBusy||appearanceWriteBusy)return;
  appearanceSyncBusy=true;const epoch=appearanceEpoch;
  try{
    let r=await api("/api/appearance-settings");
    if(!validAppearanceReceipt(r)||epoch!==appearanceEpoch)return;
    if(!r.initialized){
      try{r=await post("/api/appearance-settings",{values:legacyAppearance,expected_revision:0});}
      catch(e){r=await api("/api/appearance-settings");}
    }
    if(epoch===appearanceEpoch)paintAppearanceReceipt(r);
  }catch(e){}finally{appearanceSyncBusy=false;}
}
async function saveAppearance(key,value){
  if(appearanceWriteBusy){toast("Aguarde o ajuste anterior.",true);return;}
  if(!appearanceRemote||!appearanceRemote.initialized){
    await syncAppearance();
    if(!appearanceRemote?.initialized){toast("Não foi possível carregar as preferências da Central.",true);return;}
  }
  const values={...appearanceRemote.values,[key]:value};
  if(!validAppearance(values))return;
  appearanceWriteBusy=true;++appearanceEpoch;
  try{
    const r=await post("/api/appearance-settings",{values,expected_revision:appearanceRemote.revision});
    if(!paintAppearanceReceipt(r))throw Error("Preferências não confirmadas pela Central.");
  }catch(e){
    toast(e.message,true);
    try{paintAppearanceReceipt(await api("/api/appearance-settings"));}catch(_){}
    if(page==="control"&&!modal.open)render(true);
  }finally{appearanceWriteBusy=false;}
}
window.PatyVoicePrefs={rate:()=>appearance.rate,localVoice:()=>appearance.localVoice,realtimeVoice:()=>appearance.realtimeVoice,style:()=>appearance.voiceStyle,maturity:()=>appearance.voiceMaturity};
function voiceChoices(id,label,options,value){return '<label class="field"><span>'+esc(label)+'</span><select id="'+esc(id)+'">'+options.map(([k,t])=>'<option value="'+esc(k)+'"'+(k===value?' selected':'')+'>'+esc(t)+'</option>').join("")+'</select></label>';}
function appearancePanel(part="all"){
 const local=appearance.voiceMode==="local",selected=local?appearance.localVoice:appearance.realtimeVoice;
 const markup='<section class="drawer-section"><h2>APARÊNCIA E VOZ</h2><div class="drawer-choice-list look-picks">'+[["orb","Nuvem neural"],["humanoid","Humanoide holográfico"]].map(([k,t])=>'<button type="button" class="drawer-choice '+(appearance.look===k?"active":"")+'" data-action="paty-look" data-look="'+k+'" aria-pressed="'+(appearance.look===k)+'"><strong>'+t+'</strong></button>').join("")+'</div><div class="theme-picks" aria-label="Cor da Paty">'+[["teal","Turquesa"],["blue","Azul"],["violet","Violeta"],["amber","Âmbar"],["rose","Rosa"]].map(([k,t])=>'<button type="button" class="theme-pick theme-'+k+'" title="'+t+'" aria-label="'+t+'" aria-pressed="'+(appearance.theme===k)+'"></button>'.replace(' aria-pressed',' data-action="paty-theme" data-theme="'+k+'" aria-pressed')).join("")+'</div><h3>Modo de voz</h3><div class="drawer-choice-list">'+[["local","Voz local","Funciona offline; três vozes brasileiras."],["realtime","Conversar em tempo real","Voz OpenAI; exige conta API direta e autorização."]].map(([k,t,d])=>'<button type="button" class="drawer-choice '+(appearance.voiceMode===k?"active":"")+'" data-action="paty-voice-mode" data-mode="'+k+'" aria-pressed="'+String(appearance.voiceMode===k)+'"><strong>'+t+'</strong><small>'+d+'</small></button>').join("")+'</div>'+voiceChoices("patyVoiceChoice","Voz",local?localVoiceOptions:realtimeVoiceOptions,selected)+voiceChoices("patyVoiceStyle","Tom de conversa",voiceStyleOptions,appearance.voiceStyle)+voiceChoices("patyVoiceMaturity","Estilo adulto (linguagem)",voiceMaturityOptions,appearance.voiceMaturity)+'<p class="small muted">O estilo ajusta a conversa; não simula idade real nem altera o timbre escolhido.</p><label class="field"><span>Velocidade da voz <strong id="voiceRateValue">'+appearance.rate.toFixed(2)+'×</strong></span><input type="range" id="patyVoiceRate" min="0.75" max="1.5" step="0.05" value="'+appearance.rate+'"></label><button type="button" class="secondary compact" data-action="voice-preview">'+(local?"Ouvir amostra local":"Ouvir amostra OpenAI")+'</button></section>';
 const marker="<h3>Modo de voz</h3>",offset=markup.indexOf(marker);
 if(part==="appearance")return markup.slice(0,offset).replace("APARÊNCIA E VOZ","Aparência")+"</section>";
 if(part==="voice")return '<section class="drawer-section"><h2>Voz</h2>'+markup.slice(offset);
 return markup;

}

function getBrainMode(){return brainMode;}
let settingsTab="assistant";
const configTabs=[["assistant","Assistente","control"],["appearance","Aparência","control"],["voice","Voz","control"],["instructions","Instruções","control"],["providers","Provedores","providers"],["resources","Recursos","resources"],["memory","Memória","facts"],["permissions","Permissões","settings"],["security","Segurança","security-open"],["uninstall","Desinstalar","uninstall-open"]];
function selectedSettingsTab(){return page==="control"?settingsTab:configTabs.find(([, ,p])=>p===page)?.[0]||"assistant";}
const configIcons={assistant:"sparkle",appearance:"eye",voice:"mic",instructions:"edit",remote:"network",providers:"providers",resources:"download",memory:"layers",conversations:"chat",permissions:"shield",windows:"browser",security:"key",uninstall:"trash"};
function settingsTabs(){return '<div class="settings-tabs page-tabs" role="navigation" aria-label="Categorias das configurações">'+configTabs.map(([id,label])=>'<button type="button" data-action="settings-tab" data-id="'+id+'" aria-current="'+(selectedSettingsTab()===id?"page":"false")+'">'+tabFace(configIcons[id],label)+'</button>').join("")+'</div>';}
let instructionState={loaded:false,loading:false,saving:false,original:"",draft:"",error:""};
function instructionsPanel(){
 const d=instructionState;
 if(!d.loaded)return '<section class="drawer-section"><h2>Instruções da Paty</h2><p role="status">'+esc(d.loading?"Carregando…":d.error||"Carregar as instruções salvas.")+'</p>'+(!d.loading?button("Carregar","refresh","instructions-load","secondary"):"")+'</section>';
 return '<section class="drawer-section"><h2>Instruções da Paty</h2>'+area("Escreva do seu jeito","instructions",d.draft,'id="instructionsInput" rows=14',"Salvas nesta Central; trechos relevantes podem ser enviados às IAs autorizadas.")+note("Não inclua senhas ou segredos. O texto é local, sem criptografia.")+(d.error?'<p role="alert" class="form-error">'+esc(d.error)+'</p>':"")+'<div class="buttonset">'+button(d.saving?"Salvando…":"Salvar","check","instructions-save","primary","",d.saving)+button("Recarregar","refresh","instructions-load","secondary","",d.saving)+'</div></section>';
}
async function loadInstructions(force=false){
 if(instructionState.loading||(!force&&instructionState.loaded))return;
 if(force&&instructionState.loaded&&instructionState.draft!==instructionState.original){confirm("Recarregar instruções?","As alterações ainda não salvas serão descartadas.",()=>loadInstructionsConfirmed(),"Recarregar");return;}
 return loadInstructionsConfirmed();
}
async function loadInstructionsConfirmed(){
 instructionState.loading=true;instructionState.error="";render(true);
 try{const p=await api("/api/chat/profile");const text=str(p.unified_instructions??p.instructions);instructionState={loaded:true,loading:false,saving:false,original:text,draft:text,error:""};}
 catch(e){instructionState.loading=false;instructionState.error=e.message;}
 if(page==="control"&&settingsTab==="instructions")render(true);
}
async function saveInstructions(){
 const d=instructionState;if(!d.loaded||d.saving)return;d.saving=true;d.error="";render(true);
 try{const p=await api("/api/chat/profile");if(str(p.unified_instructions??p.instructions)!==d.original)throw Error("As instruções mudaram em outro dispositivo. Recarregue antes de salvar.");const text=d.draft;await post("/api/chat/profile",{instructions:text},"Instruções da Paty salvas.");d.original=text;chatApprovals.clear();}
 catch(e){d.error=e.message;}
 finally{d.saving=false;if(page==="control"&&settingsTab==="instructions")render(true);}
}
function controlPage(){
  const brains=[["auto","Automático","IA local primeiro; online só com autorização"],["local","Somente local","Usa modelos preparados no computador"],["online","Online","Usa as contas que tu conectou"]];
  const brain=brains.map(([v,label,desc])=>'<button type="button" class="drawer-choice '+(brainMode===v?'active':'')+'" data-action="brain-mode" data-mode="'+v+'" aria-pressed="'+(brainMode===v)+'"><strong>'+label+'</strong><small>'+desc+'</small></button>').join("");
  const assistant='<section class="drawer-section"><h2>Assistente</h2><p class="muted">Escolhe como a Paty conversa contigo.</p><div class="drawer-choice-list">'+brain+'</div><div class="local-bootstrap" role="status"><strong>IA local</strong><span id="bootstrapMessage">'+esc(bootstrapInfo.message||"Verificando o Ollama…")+'</span><button type="button" class="secondary compact" data-action="bootstrap-toggle">'+(bootstrapInfo.enabled===false?"Ativar preparação automática":"Desativar preparação automática")+'</button></div></section>';
  return '<div class="drawer-settings central-settings">'+(settingsTab==="appearance"?appearancePanel("appearance"):settingsTab==="voice"?appearancePanel("voice"):settingsTab==="instructions"?instructionsPanel():assistant)+'</div>';
}

function companionHead(){
  const companion=window.PatyCompanion,mode=companion?.mode?.()||"normal",presence=companionState();
  const orb=companion?.orb?.(mode==="normal"?"small":"hero")||'<span class="avatar paty-avatar">'+ico("sparkle")+'</span>';
  let controls="";
  if(companion?.nativeAvailable?.()&&mode!=="dock"){
    controls+=ib("Orb no canto","network","companion-dock");
    if(mode!=="widget")controls+=ib("Conversa compacta","browser","companion-widget");
  }
  if(mode!=="focus"&&window.PatyVision?.open)controls+=button("Visão","search","companion-vision","secondary compact");

  if(realtimeSession){
    const shareLabel=presence.sharing?"Parar visão":"Compartilhar janela";
    const shareTitle=presence.sharing||presence.shareAvailable?shareLabel:"Inicie uma ligação compatível para compartilhar uma janela";
    controls+='<button type="button" class="secondary compact" data-action="companion-share" title="'+esc(shareTitle)+'" aria-label="'+esc(shareLabel)+'" aria-pressed="'+presence.sharing+'"'+(!presence.shareAvailable&&!presence.sharing?' disabled':'')+'><span data-vision-label>'+esc(shareLabel)+'</span></button>'+button("Encerrar ligação","stop","realtime-stop","dangerbutton compact");
  }
  if(mode!=="focus")controls+=ib("Personalizar assistente","settings","chat-profile");
  if(mode==="focus"){
    return '<header class="chat-head neural-head"><div class="companion-identity neural-center"><div class="neural-orb-wrap"><div class="neural-scan" aria-hidden="true"></div>'+orb+'</div><div class="sr-only">'+(companion?.headline?.()||"")+'</div></div><div class="neural-secondary">'+controls+'</div></header>';

  }
  return '<header class="chat-head"><div class="companion-identity"><div class="chat-identity">'+orb+'<div><h2>'+esc(assistantName())+'</h2>'+ (companion?.headline?.()||'<p>Assistente da tua empresa digital</p>')+'</div></div>'+(companion?.indicators?.()||"")+'</div><div class="buttonset presence-actions">'+controls+'</div></header>';
}
function chatPage(){
  const messages=safeData(chat?.messages),running=chat?.status==="running"||(chatJobs.has(chatKey())&&chat?.status!=="success");
  const error=chatErrors.get(chatKey())||chat?.error||"";
  return '<div class="chat-layout">'+(window.PatyCompanion?.mode?.()==='focus'?'':chatHistory())+'<section class="chat-board">'+companionHead()+'<div class="chat-log" id="chatLog" data-chat="'+esc(chatKey())+'" role="log" aria-live="polite" aria-label="Conversa">'+chatTimeline(messages,safeData(chat?.operators))+(running||chatPreparing?'<div data-entry="working" class="chat-working"><span class="spinner"></span><span>'+esc(chatJobs.get(chatKey())?.voicePartial|| (chatPreparing?"Preparando a conversa…":assistantName()+" está pensando…"))+'</span></div>':"")+(error?'<div data-entry="error" class="chat-error" role="alert">'+ico("alert")+'<span>'+esc(error)+'</span></div>':"")+'</div><div class="chat-compose-shell"><div class="chat-composer"><div id="voiceStatus" class="voice-status-slot">'+voiceStatusMarkup()+'</div><textarea id="chatInput" aria-label="Mensagem para a assistente" rows="2" maxlength="64000" placeholder="'+("Fale comigo")+'"'+""+'>'+esc(chatDraft())+'</textarea><div class="chat-compose-actions"><span class="sr-only">Enter envia · Shift+Enter quebra linha</span><div class="buttonset">'+ib(window.PatyLocalVoice?.busy?.()?"Encerrar conversa":"Conversar por voz",window.PatyLocalVoice?.busy?.()?"stop":"mic","companion-local-conversation")+ib("Compartilhar tela","eye","companion-vision")+'<button class="iconbutton'+(computerConfig?.local_approval?" active":"")+'" type="button" data-action="companion-pilot" aria-label="Piloto" title="Piloto: executar ações autorizadas no computador" aria-pressed="'+String(Boolean(computerConfig?.local_approval))+'">'+ico("terminal")+'</button>'+(running&&!window.PatyLocalVoice?.busy?.()?button("Parar resposta","stop","chat-cancel","secondary compact"):'<button id="chatSend" class="primary compact" type="button" data-action="chat-send"'+(!chatDraft().trim()?' disabled':'')+' title="Enviar" aria-label="Enviar">'+ico("send")+'</button>')+'</div></div></div><p class="chat-privacy sr-only">'+ico("shield")+' Não envie senhas. A conversa usa apenas IA autorizada.'+'</p></div></section></div>';
}
async function openChat(id){
  if(deletedChats.has(String(id)))return;
  stopVoiceConversation();stopDictation();chatSelected=true;chatId=id;chat=null;page="chat";const m=await api("/api/chat/"+encodeURIComponent(id));
  if(String(chatId)!==String(id))return;chat=m;recoverChatJob(m);render(true);$("#shell").classList.remove("menu-open");syncSidebar();$("#content").scrollTop=0;
}
async function newChat(){
  stopVoiceConversation();stopDictation();if(chatPreparing)throw Error("Aguarde a preparação da mensagem atual.");
  const r=await post("/api/chat/create",{});if(r.id==null)throw Error("A central não retornou a conversa.");
  await openChat(r.id);await refresh(true);
}
function deleteChat(id){
  const entry=data.chats.find(c=>String(c.id)===String(id));if(!entry)return;
  if(chatJobs.has(chatKey(id))||(String(chatId)===String(id)&&(chatPreparing||voiceSession||realtimeSession||chat?.status==="running"||safeData(chat?.operators).some(o=>o.status==="running"))))throw Error("Aguarde ou pare a conversa antes de excluir.");
  confirm("Excluir conversa?","Excluir definitivamente “"+(entry.title||"Nova conversa")+"” e o histórico dela? Tarefas, arquivos e outras conversas serão preservados.",async()=>{
    await api("/api/chat/delete","POST",{id});
    const key=String(id);deletedChats.add(key);chatDrafts.delete(key);chatJobs.delete(key);chatErrors.delete(key);chatApprovals.delete(key);chatFollow.delete(key);
    data.chats=data.chats.filter(c=>String(c.id)!==key);
    if(String(chatId)===key){
      stopVoiceConversation();stopDictation();chatId=null;chat=null;chatSelected=true;render(true);
      if(data.chats.length)await openChat(data.chats[0].id);
    }else render(true);
    toast("Conversa excluída.");
  },"Excluir conversa");
}
async function profileModal(){settingsTab="instructions";navigate("control");}

function exactProviders(providers){return providers.map(p=>({id:p.id,url:p.url,model:p.model,adapter:p.adapter}))}
function chatConsent(id,text,providers,key,session=null){
  const names=providers.map(p=>String(p.name||"Provedor")).join(", ");
  modalOpen("Pode conversar com essas IAs?",'<div class="mission-confirm"><p class="mission-consent-destinations"><strong>Serviços autorizados:</strong> '+esc(names)+'</p><p class="small muted">Autorize esta conversa ou marque a opção para não precisar confirmar novamente. Novas contas e modelos, credenciais ou custos alterados continuam exigindo confirmação.</p><details class="wizard-advanced consent-details"><summary>'+ico("info")+' Ver modelos, destinos e custos</summary><div class="consent-list">'+providers.map(p=>'<div class="consent-provider"><div class="avatar">'+ico("providers")+'</div><div><strong>'+esc(p.name||"Provedor")+'</strong><span class="small mono muted">'+esc(p.model)+' · '+esc(p.url)+'</span><span class="small muted">'+esc(modelCostLabel(p.model_cost))+'</span></div></div>').join("")+'</div></details>'+note("O histórico fica neste perfil Windows, sem criptografia. A mensagem, o histórico relevante, o perfil e a memória habilitada podem ser enviados a essas IAs. Chamadas podem consumir créditos. A autorização da conversa não executa ações locais nem tarefas.",true)+standingToggle()+'</div>',
    async fd=>{if(session&&voiceSession!==session)throw Error("A conversa por voz foi encerrada.");const always=fd.has("standing_approval");if(always)await saveProviderGrants(providers,true);await sendChatWithApproval(id,text,providers,key,session,always);},"Autorizar conversa","PATY · PRIVACIDADE");
  if(session){session.state="consenting";syncVoiceUi();modalCleanup=()=>{if(voiceSession===session&&session.state==="consenting")stopVoiceConversation();};}
}
async function sendComposer(){if(window.PatyLocalVoice?.canSendTyped?.()){
 const text=chatDraft().trim(),origin=chatKey();if(!text)return;
 const decision=await timedPost("/api/command/check",{text},8000);
 if(page!=="chat"||chatKey()!==origin||chatDraft().trim()!==text)return;
 if(decision.route==="computer"){window.PatyLocalVoice.stop();return startComputerOperation(decision.objective||text,false,true,decision.basic===true);}
 return window.PatyLocalVoice.sendTyped(text);
 }if(realtimeSession||voiceSession||window.PatyLocalVoice?.busy?.()){toast("Texto preservado. Aguarde o próximo turno disponível.",false);return;}return submitChat();}
async function submitChat(session=null){
  if(!session&&window.PatyLocalVoice?.busy?.())return;
  const text=chatDraft().trim();if(!text||chatPreparing||chatJobs.has(chatKey())||chat?.status==="running")return;
  const origin=chatKey();
  chatPreparing=true;chatErrors.delete(origin);syncChatComposer();
  try{
    const decision=await timedPost("/api/command/check",{text},8000);
    if(page!=="chat"||chatKey()!==origin||(session&&voiceSession!==session))return;
    if(decision.route==="instant"){
      const id=await openOperatorChat();const r=await timedPost("/api/chat/instant",{id,text},8000);
      if(!r.handled)throw Error("Comando informativo não reconhecido.");
      chatDrafts.set(chatKey(id),"");chatFollow.add(chatKey(id));await refresh(true);return;
    }
    if(decision.route==="computer"&&!session){
      stopDictation();
      if(session&&voiceSession===session)stopVoiceConversation();
      await startComputerOperation(typeof decision.objective==="string"&&decision.objective?decision.objective:text,false,true,decision.basic===true);return;
    }
  }catch(err){chatErrors.set(origin,err.message);toast(err.message,true);return;}
  finally{chatPreparing=false;syncChatComposer();render(false);}
  if(page!=="chat"||chatKey()!==origin||(session&&voiceSession!==session))return;
  if(brainMode==="local"){
    let localReady=false;chatPreparing=true;syncChatComposer();
    try{localReady=(await window.PatyResources.status("ollama")).state==="ready";}
    catch(e){toast(e.message||"Não foi possível verificar a IA local.",true);return;}
    finally{chatPreparing=false;syncChatComposer();}
    if(page!=="chat"||chatKey()!==origin||chatDraft().trim()!==text||(session&&voiceSession!==session))return;
    if(!localReady){if(session&&voiceSession===session)stopVoiceConversation();window.PatyLocalVoice?.prepareLocalAI?.();return;}
  }else if(!data.providers.some(providerReady)){if(session&&voiceSession===session)stopVoiceConversation();if(brainMode!=="online"&&window.PatyLocalVoice?.prepareLocalAI){window.PatyLocalVoice.prepareLocalAI();return;}toast("Nenhuma IA online conectada. Escolha um provedor nas configurações.",true);return;}
  if(session&&session!==voiceSession)return;stopDictation();if(session){session.state="processing";syncVoiceUi();}chatPreparing=true;chatErrors.delete(chatKey());render(true);
  try{
    if(chatId==null){const idBefore=chatId,r=await post("/api/chat/create",{});if(r.id==null)throw Error("Não foi possível criar a conversa.");if(chatId!==idBefore)throw Error("A conversa mudou durante a preparação. Envie sua mensagem novamente.");chatId=r.id;chatSelected=true;chatDrafts.set(chatKey(),text);chatDrafts.delete("new");chat={id:r.id,title:"Nova conversa",messages:[]};}
    if(session&&voiceSession!==session)return;const id=chatId,prepared=await timedPost("/api/chat/prepare",{id,text,brain:brainMode},65000);if(String(chatId)!==String(id)||page!=="chat"||(session&&voiceSession!==session))return;
    const providers=safeData(prepared.providers);if(!providers.length||providers.some(p=>!p.id||!p.url||!p.model||!p.adapter))throw Error("Nenhuma IA disponível. Confira os provedores.");
    const key=String(prepared.consent_key||"");if(!key)throw Error("A autorização da conversa não foi preparada.");
    if(prepared.local_only===true)await sendChatWithApproval(id,text,providers,key,session,false,true);
    else if(prepared.standing_approval===true)await sendChatWithApproval(id,text,providers,key,session,true);
    else if(chatApprovals.get(chatKey(id))===key)await sendChatWithApproval(id,text,providers,key,session);
    else chatConsent(id,text,providers,key,session);
  }catch(err){chatErrors.set(chatKey(),err.message);toast(err.message,true);if(session&&voiceSession===session)stopVoiceConversation();}
  finally{chatPreparing=false;render(true);}
}
async function sendChatWithApproval(id,text,providers,key,session=null,standing=false,localOnly=false){
  if(String(chatId)!==String(id)||page!=="chat"||(session&&voiceSession!==session))throw Error("A conversa mudou ou foi encerrada. Envie a mensagem novamente.");
  if(chatJobs.has(chatKey(id)))throw Error("Aguarde a resposta atual.");
  const result=await timedPost("/api/chat/send",{id,text,approve_egress:!standing&&!localOnly,standing,local_only:localOnly,approved_providers:exactProviders(providers),consent_key:key},15000);
  if(result.job_id==null)throw Error("A central não retornou o trabalho da resposta.");
  if(!standing)chatApprovals.set(chatKey(id),key);if(chatDrafts.get(chatKey(id))?.trim()===text)chatDrafts.set(chatKey(id),"");chatErrors.delete(chatKey(id));
  if(String(chatId)===String(id)){const input=$("#chatInput");if(input&&input.value!==chatDraft())input.value=chatDraft();}
  if(session&&voiceSession!==session){try{await timedPost("/api/chat/cancel",{id,job_id:result.job_id},8000)}catch(e){}}
  if(session&&voiceSession===session){session.chatId=id;session.jobId=result.job_id;session.state="processing";syncVoiceUi();}chatFollow.add(chatKey(id));trackChatJob(id,result.job_id,session);await refresh(true);
}
function recoverChatJob(c){
  const jobId=c?.job_id??c?.active_job_id;if(c?.status==="running"&&jobId!=null&&!chatJobs.has(chatKey(c.id)))trackChatJob(c.id,jobId);
}
function trackChatJob(id,jobId,session=null){
  const key=chatKey(id),job={id:jobId};chatJobs.set(key,job);
  if(page==="chat"&&String(chatId)===String(id))render(true);
  (async()=>{
    let terminal=false,resultStatus="",reply=null;const deadline=Date.now()+330000;
    try{
      while(chatJobs.get(key)===job&&Date.now()<deadline){
        await sleep(1100);if(chatJobs.get(key)!==job)return;
        const r=await timedPost("/api/chat/status",{id,job_id:jobId},12000);
        if(r.status==="running"){if(typeof r.partial==="string"&&r.partial!==job.voicePartial){job.voicePartial=r.partial;if(page==="chat"&&String(chatId)===String(id))render(false);}if(page==="chat"&&String(chatId)===String(id))await refresh(false);continue;}
        terminal=true;resultStatus=r.status;reply=r.message;if(r.status!=="success"&&r.status!=="cancelled")chatErrors.set(key,r.error||r.message||"A resposta não foi concluída.");
        break;
      }
      if(!terminal&&chatJobs.get(key)===job){chatErrors.set(key,"A resposta excedeu o tempo de espera. Foi solicitado o cancelamento.");try{await timedPost("/api/chat/cancel",{id,job_id:jobId},8000)}catch(e){}}
    }catch(err){if(chatJobs.get(key)===job)chatErrors.set(key,err.message+" Atualize a conversa para conferir o estado.");}
    finally{if(chatJobs.get(key)===job){chatJobs.delete(key);if(page==="chat"&&String(chatId)===String(id))await refresh(true);if(session&&voiceSession===session){if(resultStatus==="success"&&page==="chat"&&String(chatId)===String(id)){const latest=safeData(chat?.messages).filter(m=>m.role==="assistant").at(-1);const text=typeof reply?.text==="string"?reply.text:typeof reply==="string"?reply:latest?.id!==session.lastAssistantId?latest?.text:null;if(text){session.lastAssistantId=latest?.id;await speakVoiceReply(session,text);}else {toast("Não foi possível ler esta resposta. A conversa por voz foi encerrada.",true);stopVoiceConversation();}}else stopVoiceConversation();}}}
  })().catch(err=>{chatErrors.set(key,err.message);if(page==="chat")render(true)});
}
async function cancelChat(){
  stopVoiceConversation(false);const key=chatKey(),job=chatJobs.get(key),id=chatId,jobId=job?.id??chat?.job_id??chat?.active_job_id;
  if(jobId==null){toast("Não foi possível identificar a resposta em andamento. Atualize a conversa.",true);return;}
  await timedPost("/api/chat/cancel",{id,job_id:jobId},10000);chatJobs.delete(key);chatErrors.delete(key);await refresh(true);
}
async function prepareChatMission(messageId,custom=false){
  const m=safeData(chat?.messages).find(x=>String(x.id)===String(messageId));if(!m?.plan?.objective)throw Error("Proposta de tarefa indisponível.");
  if(m.mission_id!=null){await openMission(m.mission_id);return;}
  const id=chatId;
  const prepare=async workspace=>{
    const epoch=modalEpoch,payload={id,message_id:m.id};if(workspace)payload.workspace=workspace;
    const result=await timedPost("/api/chat/mission/prepare",payload,65000);
    if(page!=="chat"||String(chatId)!==String(id)||epoch!==modalEpoch)return;
    if(result.id==null||!result.mission)throw Error("Não foi possível preparar a tarefa.");
    await refresh(true);if(epoch!==modalEpoch)return;
    await missionConsent(result.mission,result.providers,result.mission.objective||m.plan.objective,false,result.standing_approval===true);
  };
  if(custom){modalOpen("Escolher pasta de trabalho",field("Caminho da pasta","workspace","","text","required placeholder='C:\\Projetos\\MeuSistema'","A pasta padrão é criada automaticamente. Use esta opção somente para mudar o destino.",true),
      async fd=>{const workspace=String(fd.get("workspace")||"").trim();if(!workspace)throw Error("Informe a pasta desejada.");await prepare(workspace);},"Continuar","PATY · PREPARAÇÃO");return;}
  await prepare("");
}
function stopDictation(){const rec=chatRecognition;chatRecognition=null;dictationState="";if(rec){try{rec.abort()}catch(e){}}syncChatComposer();}
// Legacy entry points delegate to the same local neural voice controls.
function dictateChat(){return window.PatyLocalVoice?.record?.();}
function stopVoiceConversation(cancelPending=true){const v=voiceSession;voiceSession=null;if(!v)return;clearTimeout(v.timer);stopDictation();if(cancelPending&&v.jobId!=null&&v.chatId!=null&&chatJobs.get(chatKey(v.chatId))?.id===v.jobId){timedPost("/api/chat/cancel",{id:v.chatId,job_id:v.jobId},8000).catch(()=>{});}chatSpeaking=false;syncVoiceUi();}
function toggleVoiceConversation(){return window.PatyLocalVoice?.startConversation?.();}
function speakVoiceReply(v,text){if(voiceSession!==v)return;stopVoiceConversation(false);return window.PatyLocalVoice?.speakText?.(text);}
function realtimeCapable(){return Boolean(window.RTCPeerConnection&&navigator.mediaDevices?.getUserMedia);}
function realtimeUpdate(v,state){if(realtimeSession!==v)return;v.state=state;syncRealtimeUi();window.stage?.update(v);syncPresence();}
function syncRealtimeUi(){
 const host=$("#realtimeStatus");if(!host)return;const v=realtimeSession;
 host.hidden=!v;host.innerHTML=v?'<span class="voice-status listening" role="status">'+ico(v.state==="speaking"?"speaker":v.state==="connecting"?"activity":"mic")+'<span class="voice-wave" aria-hidden="true"><i></i><i></i><i></i><i></i></span>'+esc({connecting:"Conectando a ligação…",listening:"Ligação · ouvindo",speaking:"Ligação · Paty falando",processing:"Ligação · preparando resposta",connected:"Ligação ativa",error:"Ligação interrompida"}[v.state]||"Ligação ativa")+'</span>'+button("Encerrar","stop","realtime-stop","dangerbutton compact")+(v.audioBlocked?button("Ativar áudio","speaker","realtime-audio","secondary compact"):""):"";
}
async function realtimeStop(message="",error=false){
 const v=realtimeSession;realtimeSession=null;window.stage?.stop();if(!v)return;
 clearTimeout(v.timer);clearTimeout(v.connectTimer);v.abort?.abort();try{v.dc?.close()}catch(e){}try{v.peer?.close()}catch(e){}for(const t of v.stream?.getTracks?.()||[])try{t.stop()}catch(e){}
 const audio=$("#realtimeAudio");if(audio){try{audio.pause();audio.srcObject=null;}catch(e){}}
 syncRealtimeUi();syncPresence();if(page==="chat")render(true);
 if(v.sessionId)timedPost("/api/realtime/stop",{session_id:v.sessionId},8000).catch(()=>{});
 if(message)toast(message,error);
}
async function realtimePlay(v){
 const audio=$("#realtimeAudio");if(!audio||realtimeSession!==v)return;
 try{await audio.play();if(realtimeSession===v){v.audioBlocked=false;syncRealtimeUi();}}catch(e){if(realtimeSession===v){v.audioBlocked=true;syncRealtimeUi();toast("Clique em Ativar áudio para ouvir a Paty.",true);}}
}
async function realtimeToggle(previewOnly=false){
 if(realtimeSession){await realtimeStop("Ligação encerrada.");return;}
 if((!previewOnly&&!realtimeCapable())||(previewOnly&&!window.RTCPeerConnection)){modalOpen("Ligação indisponível",note("Este navegador não oferece microfone/WebRTC. Use texto ou voz por turnos, se disponível.",true),null,"","VOZ");return;}
 let cfg=await api("/api/realtime/accounts"),accounts=safeData(cfg.accounts);
 if(!accounts.length){modalOpen("Ligação em tempo real",note("A ligação usa uma conta OpenAI direta com Realtime. A chave do OpenRouter não oferece essa integração. Continue usando a voz local sem chave. Para voz em tempo real, configure a conta OpenAI.",true),async()=>navigate("providers"),"Configurar OpenAI","VOZ");return;}
 const prefs={voice:appearance.realtimeVoice,rate:appearance.rate,style:appearance.voiceStyle,maturity:appearance.voiceMaturity,...(previewOnly?{preview:true}:{})};
 modalOpen(previewOnly?"Ouvir amostra OpenAI":"Ligar para a Paty",select("Conta de voz","provider_id",accounts.map(p=>'<option value="'+esc(p.id)+'">'+esc(p.name)+'</option>').join(""),"",null,true)+note((previewOnly?"A amostra usa a voz selecionada e pode gerar custos da API OpenAI. O microfone permanece desligado.":"A ligação transmite o microfone diretamente à OpenAI e pode gerar custos. Duração máxima de 15 minutos.")+" As preferências de voz selecionadas serão enviadas; histórico e arquivos não serão enviados e nenhuma ação será executada.",true),async fd=>{
  const selected=accounts.find(x=>String(x.id)===String(fd.get("provider_id")));if(!selected)throw Error("Escolha a conta de voz.");
  const epoch=modalEpoch,preview=await timedPost("/api/realtime/prepare",{provider_id:selected.id,preferences:prefs},10000);if(epoch!==modalEpoch||!modal.open)return;
  if(!preview.consent_key||String(preview.provider?.id)!==String(selected.id)||Boolean(preview.preferences?.preview)!==previewOnly)throw Error("Não foi possível preparar a ligação.");
  stopVoiceConversation();stopDictation();modalClose();await realtimeStart(selected.id,preview,previewOnly);
 },previewOnly?"Ouvir amostra":"Iniciar ligação","VOZ EM TEMPO REAL");
}
async function realtimeStart(providerId,preview,previewOnly=false){
 const v={id:++realtimeSequence,state:"connecting",abort:new AbortController(),sessionId:null,stream:null,peer:null,dc:null,timer:null,connectTimer:null,audioBlocked:false};realtimeSession=v;syncRealtimeUi();syncPresence();if(page==="chat")render(true);
 // Limit both setup and call. The stop button is visible outside the chat.
 v.connectTimer=setTimeout(()=>{if(realtimeSession===v)realtimeStop("A ligação não conectou no tempo esperado.",true);},45000);
 try{
   if(!previewOnly){const stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true},video:false});
   if(realtimeSession!==v){stream.getTracks().forEach(t=>t.stop());return;}v.stream=stream;}
   const setup=await timedPost("/api/realtime/start",{provider_id:providerId,consent_key:preview.consent_key,approve:true},20000);
   if(realtimeSession!==v){if(setup.session_id)timedPost("/api/realtime/stop",{session_id:setup.session_id},8000).catch(()=>{});return;}
   v.sessionId=setup.session_id;if(!setup.client_secret||!v.sessionId)throw Error("O serviço de voz não retornou a sessão.");
   const peer=new RTCPeerConnection();v.peer=peer;if(previewOnly)peer.addTransceiver("audio",{direction:"recvonly"});else v.stream.getAudioTracks().forEach(t=>peer.addTrack(t,v.stream));
   peer.ontrack=e=>{if(realtimeSession!==v)return;const audio=$("#realtimeAudio");if(audio){audio.srcObject=e.streams?.[0]||new MediaStream([e.track]);realtimePlay(v);}};
   peer.onconnectionstatechange=()=>{if(realtimeSession!==v)return;const state=peer.connectionState;if(state==="connected"){clearTimeout(v.connectTimer);realtimeUpdate(v,previewOnly?"processing":"listening");}else if(["failed","closed"].includes(state)){realtimeStop("A ligação foi interrompida. Tente novamente.",true);}};
   const dc=peer.createDataChannel("oai-events");v.dc=dc;dc.onopen=()=>{clearTimeout(v.connectTimer);if(previewOnly){realtimeUpdate(v,"processing");dc.send(JSON.stringify({type:"response.create",response:{instructions:"Diga somente: Olá! Eu sou a Paty. Esta é uma amostra da minha voz em português brasileiro.",output_modalities:["audio"]}}));}else realtimeUpdate(v,"listening");};
   dc.onmessage=e=>{if(realtimeSession!==v)return;let x;try{x=JSON.parse(e.data);}catch(err){return;}switch(x.type){case "input_audio_buffer.speech_started":realtimeUpdate(v,"listening");break;case "input_audio_buffer.speech_stopped":case "response.created":realtimeUpdate(v,"processing");break;case "response.output_audio.delta":case "output_audio_buffer.started":case "response.output_audio_transcript.delta":realtimeUpdate(v,"speaking");break;case "output_audio_buffer.stopped":if(previewOnly)realtimeStop(v.audioBlocked?"O navegador não reproduziu a amostra. Autorize o áudio e tente novamente.":"Amostra reproduzida.",v.audioBlocked);break;case "response.done":if(x.response?.status==="failed"){realtimeStop("A resposta de áudio falhou. Confira a conta e os créditos.",true);}else if(!previewOnly)realtimeUpdate(v,"listening");break;case "error":realtimeStop("O serviço Realtime retornou um erro. Confira a conta e tente novamente.",true);break;}};
   dc.onerror=()=>{if(realtimeSession===v)realtimeStop("A comunicação de voz falhou.",true);};
   const offer=await peer.createOffer();if(realtimeSession!==v)return;await peer.setLocalDescription(offer);
   const response=await fetch("https://api.openai.com/v1/realtime/calls",{method:"POST",headers:{Authorization:"Bearer "+setup.client_secret,"Content-Type":"application/sdp"},body:offer.sdp,signal:v.abort.signal,cache:"no-store",redirect:"error"}); // ephemeral credential only
   if(realtimeSession!==v)return;if(!response.ok)throw Error("A OpenAI não estabeleceu a chamada (código "+response.status+").");
   const answer=await response.text();if(realtimeSession!==v)return;if(!answer||answer.length>500000)throw Error("Resposta de áudio inválida.");
   await peer.setRemoteDescription({type:"answer",sdp:answer});
   if(realtimeSession!==v)return;
   v.timer=setTimeout(()=>{if(realtimeSession===v)realtimeStop("A ligação atingiu seu limite de duração.");},Math.min(previewOnly?30:900,Math.max(1,Number(setup.max_session_seconds)||900))*1000);
 }catch(e){if(realtimeSession===v){await realtimeStop(e?.name==="NotAllowedError"?"O microfone não foi autorizado.":"Não foi possível iniciar a ligação em tempo real.",true);throw Error("Ligação não iniciada. Confira microfone, rede e a conta OpenAI.");}}
}

function agentModal(a={}){
  modalOpen(a.id!=null?"Editar agente":"Novo agente",'<div class="fieldgrid">'+field("Nome do agente","name",a.name,"text","required maxlength=100",null,true)+area("Função / departamento","role",a.role,"required maxlength=4000 placeholder='Ex.: Desenvolvedor responsável por código, testes e correções'")+select("Provedor","provider_id",providerOptions(a.provider_id,true),"","Normalmente a Central escolhe o provedor. Altere somente se necessário.",true)+'</div>'+toggle("Agente habilitado","enabled",a.enabled!==false,"O gerente pode convocá-lo para executar tarefas."),
    async fd=>{const payload={name:fd.get("name").trim(),role:fd.get("role").trim(),provider_id:toId(fd.get("provider_id")),enabled:fd.has("enabled")};if(a.id!=null)payload.id=a.id;await post("/api/agent/save",payload,"Agente salvo.")},"Salvar","EQUIPE");
}
function providerReady(p){return Boolean(p&&!providerPending(p)&&String(p.model||"").trim()&&(p.has_secret||isLocalProvider(p)||providerPreset(p)?.requires_key===false))}
const MAX_FALLBACKS=7;
function fallbackFields(primary,ids=[]){
  const selected=safeData(ids);
  return '<section class="setting-block fallback-section"><div class="wizard-step-head"><span>'+ico("network")+'</span><div><h3>Contingência automática</h3><small>Escolha até sete contas alternativas por tarefa (oito no total com a principal). Você pode cadastrar quantas contas quiser na central.</small></div></div><p class="muted small">Se o provedor principal falhar ou ficar indisponível, a central tenta a próxima conta autorizada nesta ordem. A troca aparece no histórico.</p><div class="fieldgrid">'+Array.from({length:MAX_FALLBACKS},(_,i)=>select("Prioridade "+(i+1),"fallback_"+i,'<option value="">Sem alternativa</option>'+data.providers.map(p=>'<option value="'+esc(p.id)+'"'+(String(p.id)===String(selected[i])?" selected":"")+((String(p.id)===String(primary)||!providerReady(p))&&String(p.id)!==String(selected[i])?" disabled":"")+'>'+esc(p.name)+" · "+esc(modelLabel(p))+(providerReady(p)?"":" · pendente")+'</option>').join(""),"",null,true)).join("")+'</div></section>';
}
function wireFallbackFields(){
  const f=modalForm.elements,fields=Array.from({length:MAX_FALLBACKS},(_,i)=>f["fallback_"+i]).filter(Boolean);
  function sync(){
    const primary=f.provider_id.value;
    for(const field of fields){if(field.value===primary)field.value=""}
    for(const field of fields){const others=fields.filter(x=>x!==field).map(x=>x.value).filter(Boolean);for(const option of field.options){if(!option.value)continue;const p=lookupProvider(option.value);option.disabled=option.value===primary||others.includes(option.value)||(!providerReady(p)&&option.value!==field.value);}}
  }
  f.provider_id.addEventListener("change",sync);for(const field of fields)field.addEventListener("change",sync);sync();
}
function fallbackIds(fd){
  const primary=String(fd.get("provider_id")||""),ids=Array.from({length:MAX_FALLBACKS},(_,i)=>String(fd.get("fallback_"+i)||"")).filter(Boolean);
  if(ids.includes(primary)||new Set(ids).size!==ids.length)throw Error("Escolha contas diferentes para cada prioridade da contingência.");
  if(ids.some(id=>!providerReady(lookupProvider(id))))throw Error("Conecte, teste e salve cada conta alternativa antes de usar na tarefa.");
  return ids.map(toId);
}
const EXAMPLE_MISSION="Crie um plano com três ideias para organizar meus projetos digitais, sem mexer nos arquivos.";
function missionNew(){
  if(!data.providers.some(providerReady)){modalOpen("Conecte uma IA",note("Adicione e teste um provedor de IA para começar."),async()=>{navigate("providers")},"Abrir provedores");return;}
  modalOpen("Nova tarefa",'<div class="quick-mission">'+area("O que você quer que a Central faça?","objective","","required autofocus rows=5 maxlength=20000 placeholder='Ex.: Organize meus projetos digitais e sugira melhorias.'")+
    '<button type="button" class="textbutton example-mission" id="missionExample">'+ico("sparkle")+'Usar exemplo de teste</button><div class="quick-info">'+ico("sparkle")+'<span>A Central cria a pasta de trabalho, escolhe as IAs e organiza a equipe automaticamente.</span></div><p class="small muted">Não inclua senhas ou dados confidenciais na instrução.</p></div>',
    async fd=>{
      const objective=String(fd.get("objective")||"").trim();if(!objective)throw Error("Descreva o que deseja fazer.");
      const epoch=modalEpoch,r=await post("/api/mission/quick_prepare",{objective});
      if(r.id==null)throw Error("A central não retornou o identificador da tarefa.");
      if(epoch!==modalEpoch||!modal.open)return;
      await openMission(r.id);
      if(epoch!==modalEpoch||!modal.open)return;
      const m=r.mission||mission;if(!m)throw Error("Não foi possível preparar a tarefa.");
      await missionConsent(m,r.providers,objective,false,r.standing_approval===true);
    },"Iniciar tarefa","GESTÃO DIGITAL");
  $("#missionExample").addEventListener("click",()=>{modalForm.elements.objective.value=EXAMPLE_MISSION;modalForm.elements.objective.focus()});
}
function permissionFields(p){
  return '<div class="permission-options">'+toggle("Consultar arquivos","auto_read",p.auto_read,"Ler e listar somente os arquivos da pasta de trabalho.")+
    toggle("Criar arquivos e pastas novos","auto_create",p.auto_create,"Criar sem substituir o que já existe.")+
    '<div class="permission-lock">'+ico("shield")+'<span>Editar arquivos existentes, abrir sites e enviar conteúdo de arquivos às IAs sempre pede autorização separada.</span></div></div>';
}
function missionSettings(m){
  const p=m.permissions||{},auto=m.auto_routing===true;
  modalOpen("Configurações da tarefa",'<div class="quick-info">'+ico("shield")+'<span>Escolha o que a tarefa pode fazer sozinha. O acesso continua limitado à pasta de trabalho.</span></div>'+
    permissionFields(p)+
    '<details class="wizard-advanced mission-advanced" id="missionAdvanced"><summary>'+ico("settings")+' Configuração avançada</summary><div class="advanced-content"><div class="fieldgrid">'+
    field("Título da tarefa","title",m.title,"text","required maxlength=120",null,true)+field("Pasta de trabalho","workspace",m.workspace,"text","required","Trocar a pasta desativa as permissões automáticas.",true)+
    toggle("Escolher IAs automaticamente","auto_routing",auto,"A Central escolhe o provedor e as alternativas para esta tarefa.")+
    '</div><div id="manualRouting"'+(auto?" hidden":"")+'><div class="fieldgrid">'+select("Provedor principal","provider_id",providerOptions(m.provider_id),"",null,true)+'</div>'+fallbackFields(m.provider_id,m.fallback_provider_ids)+'</div></div></details>',
    async fd=>{
      const workspace=String(fd.get("workspace")||m.workspace).trim(),sameWorkspace=workspace===String(m.workspace||""),payload={id:m.id,title:String(fd.get("title")||m.title).trim(),workspace,auto_routing:fd.has("auto_routing"),permissions:{auto_read:sameWorkspace&&fd.has("auto_read"),auto_create:sameWorkspace&&fd.has("auto_create"),auto_browser:false,browser_domains:[]}};
      if(!payload.auto_routing){payload.provider_id=toId(fd.get("provider_id"));if(!payload.provider_id)throw Error("Selecione um provedor principal ou ative a escolha automática.");payload.fallback_provider_ids=fallbackIds(fd)}
      await post("/api/mission/settings",payload,"Configurações salvas.");if(page==="detail")mission=await api("/api/missions/"+encodeURIComponent(m.id))
    },"Salvar","GESTÃO DIGITAL");
  wireFallbackFields();
  const f=modalForm.elements, routing=$("#manualRouting");
  f.auto_routing.addEventListener("change",()=>{routing.hidden=f.auto_routing.checked});
  f.workspace.addEventListener("input",()=>{const unchanged=f.workspace.value.trim()===String(m.workspace||"");if(!unchanged){f.auto_read.checked=false;f.auto_create.checked=false}f.auto_read.disabled=!unchanged;f.auto_create.disabled=!unchanged});
}
async function missionConsent(m,preparedProviders,objective=m.objective||"",editable=false,standing=false){
  const providers=safeData(preparedProviders);
  if(!providers.length||providers.some(p=>!providerReady(p)||!p.model)){modalOpen("Conecte uma IA",note("Uma conta não tem um modelo ou credencial confirmada. Confira a conexão antes de iniciar.",true),async()=>{navigate("providers")},"Abrir provedores","GERENTE DE IA");return;}
  const approvedProviders=exactProviders(providers);
  const start=async(goal,always=false)=>{await post("/api/mission/start",{id:m.id,objective:goal,approve_egress:!always,standing:always,approved_providers:approvedProviders},"Tarefa iniciada.");missionTab="runs";await openMission(m.id,"runs");};
  if(standing&&objective.trim()){await start(objective,true);return;}
  const providerNames=providers.map(p=>p.name||"Provedor").join(", ");
  const p=m.permissions||{}, allowed=[p.auto_read?"consultar arquivos":"",p.auto_create?"criar arquivos e pastas novos":""].filter(Boolean);
  const permissionSummary=allowed.length?"A Central pode "+allowed.join(" e ")+" na "+(m.workspace_isolated?"pasta exclusiva":"pasta de trabalho")+" desta tarefa.":"As permissões locais estão desativadas; ações locais aguardam sua aprovação.";
  modalOpen("Pronto para começar?",'<div class="mission-confirm"><div class="quick-info">'+ico("shield")+'<span>'+esc(permissionSummary)+' Alterações de arquivos existentes, sites e envio de conteúdo de arquivos exigem autorização separada.</span></div>'+
    (objective&&!editable?'<div class="mission-review-objective"><strong>Seu pedido</strong><p>'+esc(objective)+'</p></div>':area("O que você quer que a Central faça?","objective",objective,"required rows=5 maxlength=20000"))+
    '<p class="mission-consent-destinations"><strong>IAs autorizadas:</strong> '+esc(providerNames)+'</p>'+
    '<details class="wizard-advanced consent-details"><summary>'+ico("info")+' Ver modelos, serviços e custos</summary><div class="consent-list">'+providers.map(p=>'<div class="consent-provider"><div class="avatar">'+ico("providers")+'</div><div><strong>'+esc(p.name)+'</strong><span class="small mono muted">'+esc(p.model)+' · '+esc(p.url)+'</span><span class="small muted">'+esc(modelCostLabel(p.model_cost))+' · '+esc(p.connection_status==="tested"?"Conexão testada":"Configuração existente")+'</span></div></div>').join("")+'</div></details>'+
    note("Seu pedido, contexto autorizado e resultados dos agentes podem ser enviados a essas IAs. A Central pode trocar entre elas e consumir créditos.",true)+standingToggle()+'</div>',
    async fd=>{const goal=(!editable&&objective)||String(fd.get("objective")||"").trim();if(!goal)throw Error("Descreva o que deseja fazer.");if(fd.has("standing_approval"))await saveProviderGrants(providers,true);await start(goal,false);},"Autorizar e iniciar","GERENTE DE IA");
}
async function missionStart(m){
  let prepared;
  try{prepared=await post("/api/mission/prepare",{id:m.id});}
  catch(e){modalOpen("Confira os provedores",note("Não foi possível preparar os modelos: "+e.message,true),async()=>{navigate("providers")},"Abrir provedores","GERENTE DE IA");return;}
  await missionConsent(m,prepared.providers,m.objective||"",true,prepared.standing_approval===true);
}
function manualAction(m){
  const options=Object.entries(actionNames).map(([k,v])=>'<option value="'+esc(k)+'">'+esc(v)+'</option>').join("");
  modalOpen("Adicionar ação local",'<div class="fieldgrid">'+select("Operação","tipo",options,"required",null,true)+'<div id="manualFields" class="field full"></div></div>'+note("A ação será registrada como proposta. Revise e confirme separadamente antes da execução."),
    async fd=>{const tipo=fd.get("tipo"),p={mission_id:m.id,tipo};for(const name of ["caminho","conteudo","url","seletor","app"]){const v=fd.get(name);if(v!=null&&(v!==""||name==="conteudo"))p[name]=v;}const steps=fd.get("passos");if(steps?.trim()){try{p.passos=JSON.parse(steps)}catch(e){throw Error("O campo passos deve conter JSON válido.")}}await post("/api/action/manual",p,"Proposta registrada.");missionTab="actions"},"Adicionar proposta","FERRAMENTAS");
  const setFields=()=>{const tipo=modalForm.elements.tipo.value;let html="";
    if(["listar","ler","criar","editar","validar","pasta"].includes(tipo))html=field("Caminho relativo à pasta","caminho",tipo==="listar"?".":"","text","required","Ex.: src/arquivo.txt");
    if(["criar","editar"].includes(tipo))html+=area("Conteúdo completo","conteudo","","rows=7");
    if(["abrir","navegar","interagir"].includes(tipo))html=field("Endereço HTTPS","url","","url","required placeholder='https://exemplo.com'");
    if(tipo==="navegar")html+=field("Seletor CSS (opcional)","seletor","","text","placeholder='Ex.: #menu'");
    if(tipo==="interagir")html+=area("Passos (JSON)","passos",'[{"tipo":"clicar","seletor":"#menu"}]',"rows=5","De 1 a 8 passos. Tipos: clicar (seletor) ou preencher (seletor e texto). Revise os passos antes de executar.");
    if(tipo==="aplicativo")html=select("Aplicativo permitido","app",'<option value="bloco_de_notas">Bloco de notas</option><option value="calculadora">Calculadora</option><option value="paint">Paint</option><option value="explorador">Explorador</option>',"required")+field("Caminho relativo (opcional)","caminho","","text","placeholder='Ex.: arquivo.txt'","Informe arquivo para Bloco de notas/Paint ou pasta para Explorador; Calculadora não aceita caminho.");
    $("#manualFields").innerHTML='<div class="fieldgrid single">'+html+'</div>';
  };modalForm.elements.tipo.addEventListener("change",setFields);setFields();
}
async function previewAction(a){
  const r=await post("/api/action/preview",{mission_id:mission.id,action_id:a.id}), p=r.preview??r;
  const hash=p.hash||p.expected_hash||r.hash;
  const body='<div class="cardtitle"><div class="avatar">'+ico(actionIcons[a.tipo]||"terminal")+'</div><div><h3>'+esc(actionNames[a.tipo]||a.tipo)+'</h3>'+badge(a.status)+'</div></div>'+note("Confira o caminho, o destino e os efeitos. A aprovação corresponde a esta prévia específica.",true)+'<pre>'+esc(str(p))+'</pre>';
  const m=mission;
  const canApprove=a.status==="pendente"&&hash;
  modalOpen("Revisar ação",body+(a.status==="pendente"&&!hash?note("A prévia não trouxe uma impressão digital verificável. A aprovação foi bloqueada.",true):""),canApprove?async()=>{await post("/api/action/execute",{mission_id:m.id,action_id:a.id,approved:true,expected_hash:hash},"Ação encaminhada após aprovação.")}:null,"Aprovar e executar","REVISÃO");
}
function missionExport(m){modalOpen("Exportar arquivos alterados",field("Destino relativo do ZIP","output","","text","required placeholder='PatyHub_atualizacao.zip'","Informe um caminho dentro da pasta da tarefa. O ZIP não pode sobrescrever arquivo existente.",true)+note("Será gerado um pacote apenas com os arquivos registrados como modificados na tarefa. Confirme o destino."),
  async fd=>{const r=await post("/api/mission/export",{id:m.id,output:fd.get("output").trim(),approved:true});toast("ZIP exportado: "+(r.path||fd.get("output")))},"Gerar ZIP","EXPORTAÇÃO")}
async function handle(btn){
  const action=btn.dataset.action,id=btn.dataset.id;
  switch(action){
   case "operator-privacy-toggle":{const state=await api("/api/v3/privacy");if(typeof state.blind!=="boolean")throw Error("Estado de privacidade indisponível.");const apply=async()=>{await post("/api/v3",{op:"privacy",blind:!state.blind});await refresh(true);};if(state.blind)confirm("Retomar visão autorizada?","Não concede novas permissões de captura, só retoma o acesso já autorizado.",apply,"Retomar");else await apply();break;}
   case "autonomy-permission-toggle":case "autonomy-computer-toggle":case "autonomy-awake-toggle":await toggleAutonomyPermission(action);break;
   case "basic-toggle":{const cfg=await api("/api/operator/computer/settings");computerConfig=await timedPost("/api/operator/computer/settings",{basic_enabled:!cfg.basic_enabled},10000);toast("Comandos básicos atualizados.");render(true);break;}
   case "account-logout":confirm("Sair desta conta?","O acesso à Paty ficará bloqueado neste computador até autorizar novamente. Os demais computadores e dados são preservados.",async()=>{await timedPost("/api/hosted-mobile/settings",{action:"disable"},30000);lockAccountShell()},"Sair");break;
   case "native-window":if(["minimize","maximize","close"].includes(btn.dataset.window)&&window.PatyCompanion?.nativeAvailable?.())window.open("/?paty_companion="+btn.dataset.window,"_blank","noopener");break;
   case "companion-focus":window.PatyCompanion?.activate("focus");break;
   case "companion-dock":window.PatyCompanion?.activate("dock");break;
   case "companion-widget":window.PatyCompanion?.activate("widget");break;
   case "companion-full":navigate("control");break;
   case "paty-look":if(["orb","humanoid"].includes(btn.dataset.look)){await saveAppearance("look",btn.dataset.look)}break;
   case "paty-theme":if(["teal","blue","violet","amber","rose"].includes(btn.dataset.theme)){await saveAppearance("theme",btn.dataset.theme)}break;
   case "paty-voice-mode":
     if(["local","realtime"].includes(btn.dataset.mode)){
       if(window.PatyLocalVoice?.busy?.()||realtimeSession){toast("Encerre a conversa antes de trocar o modo de voz.",true);break;}
       await saveAppearance("voiceMode",btn.dataset.mode);
     }break;
   case "voice-preview":if(window.PatyLocalVoice?.busy?.()||realtimeSession){toast("Encerre a conversa antes de ouvir outra voz.",true);break;}if(appearance.voiceMode==="realtime"){await realtimeToggle(true);break;}if(window.PatyLocalVoice?.preview)await window.PatyLocalVoice.preview();else navigate("resources");break;

   case "bootstrap-toggle":bootstrapInfo=await api("/api/ollama/bootstrap","POST",{enabled:bootstrapInfo.enabled===false});render(true);break;
   case "brain-mode":if(["auto","local","online"].includes(btn.dataset.mode)){await saveAppearance("brainMode",btn.dataset.mode)}break;
   case "companion-realtime":if(page!=="chat")navigate("chat");window.PatyLocalVoice?.stop?.();await realtimeToggle();break;
   case "companion-local-conversation":{
     if(page!=="chat")navigate("chat");
     if(window.PatyLocalVoice?.busy?.()){window.PatyLocalVoice.stop();break;}
     if(realtimeSession){await realtimeStop("Ligação encerrada.");break;}
     if(pilotChanging){toast("Aguarde a alteração do piloto.",true);break;}
     stopVoiceConversation();stopDictation();
     if(appearance.voiceMode==="realtime"){await realtimeToggle();break;}
     if(window.PatyLocalVoice?.startConversation)window.PatyLocalVoice.startConversation();else navigate("resources");
     break;
   }
   case "companion-expand":window.PatyCompanion?.activate("focus");break;
   case "companion-exit":window.PatyCompanion?.exit?.();break;
   case "companion-text":if(page!=="chat")navigate("chat");$("#chatInput")?.focus();break;
   case "companion-vision":window.PatyVision?.open?.();break;
   case "companion-local-voice":window.PatyLocalVoice?.open?.();break;
   case "companion-pilot":await activatePilot();break;
   case "companion-share":if(window.stage?.isSharing?.())window.stage.stopSharing();else if(window.stage?.canShare?.())confirm("Compartilhar uma janela?","Uma imagem da janela escolhida poderá ser enviada para a OpenAI a cada cinco segundos durante a ligação ativa. Não compartilhe senhas nem dados privados. Você pode parar a visão a qualquer momento.",()=>window.stage.toggle(true),"Escolher janela");break;
   case "chat-new":await newChat();break;
   case "chat-open":await openChat(id);break;
   case "chat-delete":deleteChat(id);break;
   case "nav-group":toggleNavGroup(id);break;
   case "security-open":await window.PatyRemoteSettings.localSecurity();break;
   case "chat-send":await sendComposer();break;
   case "chat-cancel":await cancelChat();break;
   case "settings-tab":{const tab=configTabs.find(([key])=>key===id);if(tab){if(tab[2]==="control")settingsTab=id;navigate(tab[2]);}break;}
   case "account-load":await loadAccountPane();break;
   case "account-save":await saveAccountPane();break;
   case "account-avatar-pick":$("#accountAvatarFile")?.click();break;
   case "account-avatar-remove":confirm("Remover foto?","A foto do perfil será removida também do portal.",()=>changeAccountAvatar(),"Remover");break;
   case "instructions-load":await loadInstructions(true);break;
   case "instructions-save":await saveInstructions();break;
   case "chat-profile":await profileModal();break;
   case "chat-dictate":window.PatyLocalVoice?.startConversation?.();break;
   case "chat-voice":window.PatyLocalVoice?.startConversation?.();break;
   case "realtime-toggle":window.PatyLocalVoice?.stop?.();await realtimeToggle();break;
   case "realtime-stop":await realtimeStop("Ligação encerrada.");break;
   case "realtime-audio":if(realtimeSession)await realtimePlay(realtimeSession);break;
   case "computer-settings":await showComputerSettings();break;
   case "computer-rules":await showComputerRules();break;
   case "computer-revoke":await revokeComputer();break;
   case "model-fallback-open":await showModelFallback(id||null);break;
   case "model-fallback-revoke":revokeModelFallback(id);break;
   case "operator-local-test":setChatDraft("Abra a Calculadora, calcule 12 + 8 e diga o resultado.");await submitChat();break;
   case "consent-enable":providerGrantModal(id,true);break;
   case "consent-revoke":providerGrantModal(id,false);break;
   case "operator-stop":await stopOperator(id);break;
   case "operator-diagnostic":await copyOperatorDiagnostic(id);break;
   case "operator-retry":{const o=safeData(chat?.operators).find(x=>String(x.id)===String(id));if(o?.scope?.mode==="computer"&&["partial","failed","timeout","interrompida","cancelled"].includes(o.status))retryOperator(o.objective);break;}
   case "chat-proposal":btn.disabled=true;try{await prepareChatMission(id)}finally{btn.disabled=false};break;
   case "chat-proposal-folder":await prepareChatMission(id,true);break;
   case "chat-example":setChatDraft("Me ajude a organizar meus projetos digitais. Podemos começar com três ideias práticas?");break;
   case "header-nav":if(btn.dataset.area==="config")settingsTab="assistant";navigate(btn.dataset.page);$("#content")?.focus({preventScroll:true});break;
   case "nav":navigate(btn.dataset.page);break;
   case "refresh":await refresh(true,true);break;
   case "mission-new":missionNew();break;
   case "mission-filter-clear":searchTerm="";missionFilter="";render(true);break;
   case "mission-open":await openMission(id);break;
   case "agent-new":agentModal();break;
   case "agent-edit":{const a=findAgent(id);if(a)agentModal(a);break}
   case "agent-delete":{const a=findAgent(id);if(a)confirm("Excluir agente","Remover "+a.name+" da equipe de agentes configurados?",async()=>post("/api/agent/delete",{id:a.id},"Agente excluído."),"Excluir");break}
   case "remote-open":await window.PatyRemoteSettings.open();break;
   case "uninstall-open":window.PatyRemoteSettings.uninstall();break;
   case "autonomy-open":navigate("autonomy");break;
   case "autonomy-new":window.patyAutonomy.focusTask();break;
   case "ollama-open":await showOllamaPreparation();break;
   case "ollama-start":await startOllamaPreparation();break;
   case "ollama-cancel":await cancelOllamaPreparation();break;
   case "provider-new":providerModal();break;
   case "provider-edit":{const p=lookupProvider(id);if(p)providerModal(p);break}
   case "mission-permissions":missionSettings(await api("/api/missions/"+encodeURIComponent(id)));break;
   case "mission-settings":if(mission)missionSettings(mission);break;
   case "mission-start":if(mission){btn.disabled=true;try{await missionStart(mission)}finally{btn.disabled=false}}break;
   case "mission-folder":if(mission)await post("/api/mission/open_folder",{id:mission.id},"Abertura da pasta solicitada ao Windows.");break;
   case "mission-evidence":if(mission){const list=v=>(v||[]).map(x=>"- "+(typeof x==="string"?x:JSON.stringify(x))).join("\n")||"- nenhum registro";const text=["PatyHub - evidências da tarefa","Título: "+mission.title,"Status: "+mission.status,"Pasta: "+mission.workspace,"","EVENTOS",...(mission.events||[]).map(e=>e.time+" ["+e.kind+"] "+e.text),"","ARQUIVOS ALTERADOS",list(mission.changed),"","AÇÕES",list(mission.actions)].join("\n");const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([text],{type:"text/plain;charset=utf-8"}));a.download="evidencias-"+mission.id+".txt";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);}break;
   case "mission-pause":if(mission){await post("/api/mission/pause",{id:mission.id},"Pausa solicitada.");await refresh(true)}break;
   case "mission-resume":if(mission){await post("/api/mission/resume",{id:mission.id},"Retomada solicitada.");await refresh(true)}break;
   case "mission-cancel":if(mission){const m=mission;confirm("Cancelar tarefa","A execução será interrompida na medida permitida pelo executor. Ações que já ocorreram não serão desfeitas.",async()=>post("/api/mission/cancel",{id:m.id},"Cancelamento solicitado."),"Cancelar tarefa");}break;
   case "tab":missionTab=btn.dataset.tab;render(true);break;
   case "action-manual":if(mission)manualAction(mission);break;
   case "action-preview":{const a=findAction(id);if(a)await previewAction(a);break}
   case "action-reject":{const a=findAction(id),m=mission;if(a&&m)confirm("Recusar ação","Esta proposta não será executada.",async()=>post("/api/action/reject",{mission_id:m.id,action_id:a.id,approved:true},"Proposta recusada."),"Recusar");break}
   case "action-context":{const m=mission,a=findAction(id);if(m&&a)confirm("Autorizar contexto","O resultado desta ação poderá ser incluído em futuras solicitações aos provedores autorizados da tarefa, incluindo as alternativas. Confirme que ele não tem segredos nem dados cuja divulgação não foi autorizada.",async()=>post("/api/action/context",{mission_id:m.id,action_id:a.id,approved:true},"Contexto incluído."),"Autorizar inclusão");break}
   case "context-clear":{const m=mission;if(m)confirm("Limpar contexto","Remover os resultados autorizados do contexto da tarefa? Isso não remove os registros de ações.",async()=>post("/api/context/clear",{mission_id:m.id},"Contexto removido."),"Limpar");break}
   case "mission-export":if(mission)missionExport(mission);break;
  }
}
document.addEventListener("click",e=>{
  const b=e.target.closest("button[data-action]");if(!b||b.disabled)return;e.preventDefault();
  Promise.resolve(handle(b)).catch(err=>toast(err.message,true));
});
document.addEventListener("input",e=>{if(e.target.id==="chatHistorySearch"){updateChatHistorySearch(e.target.value);return;}if(e.target.id==="instructionsInput")instructionState.draft=e.target.value;if(e.target.id==="accountProfileName")accountPane.name=e.target.value;if(e.target.id==="missionSearch"){searchTerm=e.target.value;$("#missionResults").innerHTML=missionResults()}if(e.target.id==="chatInput"){if(chatRecognition&&!voiceSession)stopDictation();chatDrafts.set(chatKey(),e.target.value);syncChatComposer()}});
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&isHeaderNavigationOpen()){e.preventDefault();setHeaderNavigation(false,true);return;}if(e.key==="Escape"&&page!=="chat"&&!modal.open){e.preventDefault();navigate("chat");return;}if(e.target.id==="chatInput"&&e.key==="Enter"&&!e.shiftKey&&!e.isComposing){e.preventDefault();sendComposer().catch(err=>toast(err.message,true));}});
document.addEventListener("change",e=>{
 const id=e.target.id;
 if(id==="accountAvatarFile"){const file=e.target.files?.[0];if(file)void changeAccountAvatar(file);return;}
 if(["patyVoiceChoice","patyVoiceStyle","patyVoiceMaturity","patyVoiceRate"].includes(id)){
   if(activeAppearanceVoice()){toast("Encerre a conversa antes de alterar a voz.",true);render(true);return;}
   const key=id==="patyVoiceChoice"?(appearance.voiceMode==="local"?"localVoice":"realtimeVoice"):id==="patyVoiceStyle"?"voiceStyle":id==="patyVoiceMaturity"?"voiceMaturity":"rate";
   void saveAppearance(key,key==="rate"?Number(e.target.value):e.target.value);
 }
 if(id==="missionFilter"){missionFilter=e.target.value;$("#missionResults").innerHTML=missionResults()}
});
function syncSidebar(){
 const shell=$("#shell"),b=$("#menuToggle");if(!shell||!b)return;
 const narrow=typeof matchMedia==="function"&&matchMedia("(max-width:850px)").matches;
 const expanded=narrow?shell.classList.contains("menu-open"):!shell.classList.contains("focus-sidebar-hidden");
 const label=expanded?"Recolher menu":"Expandir menu";
 b.innerHTML=ico(expanded?"collapse":"expand");b.title=label;b.setAttribute("aria-label",label);b.setAttribute("aria-expanded",String(expanded));
}
function isHeaderNavigationOpen(){const m=$("#headerNavigationMenu");return Boolean(m&&!m.hidden);}
function setHeaderNavigation(open,focusTrigger=false,focusLast=false){
 const menu=$("#headerNavigationMenu"),trigger=$("#assistantSettings");if(!menu||!trigger)return;
 menu.hidden=!open;trigger.setAttribute("aria-expanded",String(open));
 if(open){const items=[...menu.querySelectorAll('[role="menuitem"]')];(focusLast?items.at(-1):items[0])?.focus({preventScroll:true});}
 else if(focusTrigger)trigger.focus({preventScroll:true});
}
function initHeaderNavigation(){
 const root=$("#headerNavigation"),menu=$("#headerNavigationMenu"),trigger=$("#assistantSettings");if(!root||!menu||!trigger)return;
 const items=[...menu.querySelectorAll('[role="menuitem"]')];
 for(const item of items){const label=item.textContent.trim();item.innerHTML=ico(item.dataset.icon)+'<span>'+esc(label)+'</span>';}
 trigger.addEventListener("click",()=>setHeaderNavigation(!isHeaderNavigationOpen(),isHeaderNavigationOpen()));
 trigger.addEventListener("keydown",e=>{if(e.key==="ArrowDown"||e.key==="ArrowUp"){e.preventDefault();setHeaderNavigation(true,false,e.key==="ArrowUp");}});
 menu.addEventListener("keydown",e=>{
   const i=items.indexOf(document.activeElement);
   let next=null;
   if(e.key==="ArrowDown")next=items[(i+1)%items.length];
   if(e.key==="ArrowUp")next=items[(i<=0?items.length:i)-1];
   if(e.key==="Home")next=items[0];if(e.key==="End")next=items.at(-1);
   if(next){e.preventDefault();next.focus({preventScroll:true});}
   if(e.key==="Tab")setHeaderNavigation(false,true);
 });
 document.addEventListener("click",e=>{if(isHeaderNavigationOpen()&&!root.contains(e.target))setHeaderNavigation(false);});
 document.addEventListener("focusin",e=>{if(isHeaderNavigationOpen()&&!root.contains(e.target))setHeaderNavigation(false);});
}
syncSidebar();$("#refreshButton").innerHTML=ico("refresh");$("#closeModal").innerHTML=ico("close");$("#assistantSettings").innerHTML=ico("settings");initHeaderNavigation();for(const b of document.querySelectorAll(".native-window-icon"))b.innerHTML=ico(b.dataset.window);
$("#menuToggle").addEventListener("click",()=>{const shell=$("#shell");if(window.PatyCompanion?.mode?.()==="focus"){if(matchMedia("(max-width:850px)").matches)shell.classList.toggle("menu-open");else shell.classList.toggle("focus-sidebar-hidden");syncSidebar();}else navigate(page==="chat"?"control":"chat")});
$("#scrim").addEventListener("click",()=>{$("#shell").classList.remove("menu-open");syncSidebar()});
window.addEventListener("resize",syncSidebar);

$("#refreshButton").addEventListener("click",()=>window.openGitHubUpdate());
window.PatyCompanion?.bind({state:companionState,ensureChat:()=>{if(page!=="chat")navigate("chat")},refresh:()=>render(true),notice:toast,
 stopCapture:()=>{window.PatyOverlay?.close();window.PatyVision?.stop?.();if($("#modal")?.open)modalClose();stopVoiceConversation();stopDictation();if(realtimeSession)realtimeStop();window.stage?.stopSharing?.();window.PatyLocalVoice?.stop?.();}});
applyAppearance();if(window.PatyCompanion){const firstPage=page;window.PatyCompanion.activate("focus",false);if(firstPage!=="chat")navigate(firstPage)}
else render(true);
void syncAppearance();void api("/api/operator/computer/settings").then(cfg=>{computerConfig=cfg;render(false)}).catch(()=>{});setInterval(syncAppearance,2500);refresh(true,true);interval=setInterval(()=>{if(!document.hidden&&!modal.open)refresh(false,false)},2500);
// Do not leave previously visible work on screen after entitlement loss just
// because a dialog is open or the usual app refresh is temporarily paused.
let accountLeaseBusy=false;
async function checkAccountLease(){
  if(accountLeaseBusy)return;accountLeaseBusy=true;
  const ctl=new AbortController(),timer=setTimeout(()=>ctl.abort(),4000);
  try{await api("/api/session/status","GET",undefined,ctl.signal);void syncAppearance();}
  catch(e){lockAccountShell()}
  finally{clearTimeout(timer);accountLeaseBusy=false}
}
setInterval(checkAccountLease,3000);
document.addEventListener("visibilitychange",()=>{if(document.hidden){stopVoiceConversation();stopDictation();}else{checkAccountLease();if(!modal.open)refresh(false,false)}});window.addEventListener("pagehide",()=>{stopVoiceConversation();stopDictation();realtimeStop();});


function paintNeuralTelemetry(){
 if(!neuralTelemetry||window.PatyCompanion?.mode?.()!=="focus")return;
 const metric=(label,bar,value,txt)=>{const n=document.getElementById(label),p=document.getElementById(bar);if(n)n.textContent=txt;if(p){if(Number.isFinite(value))p.value=Math.max(0,Math.min(100,value));else p.removeAttribute("value");}};
 const t=neuralTelemetry,g=n=>(n/1073741824).toFixed(1).replace(".",",");
 metric("neuralCpu","neuralCpuBar",t.cpu_percent,Number.isFinite(t.cpu_percent)?Math.round(t.cpu_percent)+"%":"—");
 let used=Number.isFinite(t.ram_bytes)&&Number.isFinite(t.ram_available_bytes)?t.ram_bytes-t.ram_available_bytes:null;
 metric("neuralRam","neuralRamBar",used!==null&&t.ram_bytes>0?used/t.ram_bytes*100:null,used!==null?g(used)+" / "+g(t.ram_bytes)+" GB":"—");
}
async function updateNeuralTelemetry(){
 if(neuralTelemetryBusy||document.hidden||page!=="overview"||window.PatyCompanion?.mode?.()!=="focus")return;
 neuralTelemetryBusy=true;
 try{neuralTelemetry=await api("/api/assistant/telemetry");paintNeuralTelemetry();}
 catch(e){neuralTelemetry=null;}finally{neuralTelemetryBusy=false;}
}
setInterval(updateNeuralTelemetry,3000);
setTimeout(updateNeuralTelemetry,400);

function updatePatyClock(){
 const n=document.getElementById("patyClock");
 if(n)n.textContent=new Intl.DateTimeFormat("pt-BR",{timeZone:"America/Belem",hour:"2-digit",minute:"2-digit",hour12:false}).format(new Date());
}
updatePatyClock();setInterval(updatePatyClock,1000);
window.PatyLocalVoiceTransport={async send(text,{active,onChat,onJob,onPartial,signal,clearDraft=false}={}){
 const check=()=>{if(typeof active!=="function"||!active()||signal?.aborted||page!=="chat")throw Error("Conversa por voz encerrada.");};
 check();text=String(text||"").trim();if(!text)throw Error("Não ouvi a mensagem.");
 if(chatPreparing||chatJobs.has(chatKey())||chat?.status==="running")throw Error("Aguarde a resposta atual.");
 chatPreparing=true;let id,job;
 const clearAccepted=()=>{if(clearDraft&&id!=null&&chatDrafts.get(chatKey(id))?.trim()===text){chatDrafts.set(chatKey(id),"");if(String(chatId)===String(id)){const input=$("#chatInput");if(input)input.value="";syncChatComposer();}}};
 try{
  id=await openOperatorChat();onChat?.(chatKey(id));check();
  const instant=await timedPost("/api/chat/instant",{id,text},8000);check();
  if(instant.handled){clearAccepted();chatFollow.add(chatKey(id));await refresh(true);return String(instant.message?.text||"");}
  const voiceBrain=brainMode==="online"?"online":"local";
  const prepared=await timedPost("/api/chat/prepare",{id,text,brain:voiceBrain,voice:true,voice_style:appearance.voiceStyle,voice_maturity:appearance.voiceMaturity},65000);check();
  if(voiceBrain==="local"&&prepared.local_only!==true)throw Error("Nenhuma IA local pronta. Prepare o recurso IA local ou escolha o modo online.");
  const providers=safeData(prepared.providers),key=String(prepared.consent_key||"");
  if(!providers.length||!key)throw Error("A Paty ainda não tem uma IA pronta.");
  let standing=prepared.standing_approval===true,localOnly=prepared.local_only===true,approved=false;
  if(!standing&&!localOnly){
    await new Promise((resolve,reject)=>{
      let accepted=false;
      const abort=()=>{if(epoch===modalEpoch)modalClose();};
      modalOpen("Autorizar conversa por voz",'<p>O áudio fica no computador. Apenas o texto falado ou digitado explicitamente e o contexto autorizado poderão ser enviados para:</p>'+providers.map(p=>'<p><strong>'+esc(p.name)+'</strong><br><small>'+esc(p.model)+' · '+esc(p.url)+'</small></p>').join("")+standingToggle()+note("Chamadas online podem consumir créditos. Nenhuma ação do computador será executada.",true),
      async fd=>{check();standing=fd.has("standing_approval");if(standing)await saveProviderGrants(providers,true);check();accepted=true;approved=true;resolve();},"Autorizar","VOZ");
      const epoch=modalEpoch;
      modalCleanup=()=>{signal?.removeEventListener("abort",abort);if(!accepted)reject(Error("Autorização cancelada."));};
      signal?.addEventListener("abort",abort,{once:true});
      if(signal?.aborted)abort();
    });check();
  }
  const result=await timedPost("/api/chat/send",{id,text,standing,local_only:localOnly,approve_egress:approved,approved_providers:exactProviders(providers),consent_key:key},15000);
  if(result.job_id==null)throw Error("A resposta não foi iniciada.");
  job={id:result.job_id};chatJobs.set(chatKey(id),job);onJob?.(id,result.job_id);clearAccepted();chatFollow.add(chatKey(id));
  check();await refresh(true);
  const deadline=Date.now()+330000;
  while(Date.now()<deadline){
    check();const r=await timedPost("/api/chat/status",{id,job_id:result.job_id},12000);check();
    if(r.status==="running"&&localOnly&&typeof r.partial==="string"&&r.partial.length<=128000&&r.partial!==job.voicePartial){job.voicePartial=r.partial;onPartial?.(r.partial);render(false);}
    if(r.status==="success"||r.status==="partial"&&r.message?.text){
      if(r.status==="partial")chatErrors.set(chatKey(id),r.error||"Resposta parcial; o conteúdo foi preservado.");
      delete job.voicePartial;
      let reply=typeof r.message==="string"?r.message:r.message?.text;
      if(!reply)throw Error("Resposta vazia.");
      await refresh(true);return String(reply);
    }
    if(r.status!=="running")throw Error(r.error||"A resposta não foi concluída.");
    await sleep(localOnly?220:800);
  }
  throw Error("A resposta demorou demais.");
 }catch(e){if(id!=null&&job)try{await timedPost("/api/chat/cancel",{id,job_id:job.id},5000)}catch(_){}throw e;}
 finally{if(id!=null&&job&&chatJobs.get(chatKey(id))===job)chatJobs.delete(chatKey(id));chatPreparing=false;await refresh(true);}
}};

window.addEventListener("DOMContentLoaded",()=>window.PatyResources?.monitor?.({api,toast,navigate}),{once:true});
