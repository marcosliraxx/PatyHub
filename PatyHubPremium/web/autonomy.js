/* Durable local work queue. All controls use the existing loopback API token. */
(() => {
  "use strict";
  let dialog, content, configPane, jobsPane, notice, timer, busy=false, currentConfig;
  let pendingRequest=null;
  const label={queued:"Na fila",dispatching:"Preparando",running:"Em execução",paused:"Pausada",
    cancelling:"Cancelando",success:"Concluída",failed:"Falhou",cancelled:"Cancelada",
    blocked:"Bloqueada",review:"Requer revisão",interrupted:"Interrompida"};
  function el(tag,text,cls){const x=document.createElement(tag);if(text!=null)x.textContent=text;if(cls)x.className=cls;return x;}
  function btn(text,action,cls="secondary compact"){const x=el("button",text,cls);x.type="button";x.addEventListener("click",()=>act(action));return x;}
  function put(parent,...items){parent.append(...items);return parent;}
  function check(text,selected=false){const x=el("label",null,"field");const input=el("input");input.type="checkbox";input.checked=selected;put(x,input,el("span",text));return {box:x,input};}
  function field(title,input){return put(el("label",null,"field"),el("span",title,"small muted"),input);}
  function report(text,error=false){notice.textContent=text||"";notice.className=text?(error?"notice warn":"notice"):"";notice.hidden=!text;}
  async function call(path,data){return data===undefined?api(path):api(path,"POST",data);}
  async function act(action){if(busy)return;busy=true;try{await action();}catch(e){report(e.message||"Falha na comunicação com a Central.",true);}finally{busy=false;}}
  function install(){
    if(dialog)return;
    dialog=el("dialog");dialog.id="patyAutonomyDialog";dialog.setAttribute("aria-labelledby","patyAutonomyTitle");
    const inner=el("div",null,"modal-inner"),head=el("header",null,"modal-head"), title=el("div");
    const h2=el("h2","Trabalhar sozinho");h2.id="patyAutonomyTitle";
    put(title,el("span","AUTONOMIA · FILA DE TRABALHO","eyebrow"),h2);put(head,title,btn("Fechar",()=>dialog.close()));
    content=el("div",null,"modal-body");notice=el("div");notice.hidden=true;notice.setAttribute("role","status");
    configPane=el("section");jobsPane=el("section",null,"panel panel-gap");
    const setup=el("details",null,"wizard-advanced");setup.append(el("summary","Configurar autorização e computador"),configPane);
    const form=el("form");
    const objective=el("textarea"); objective.rows=3;objective.required=true;objective.maxLength=12000;
    objective.placeholder="O que a Paty deve fazer enquanto tu estiver fora?";
    const kind=el("select");
    for(const [value,name] of [["mission","Segundo plano · arquivos novos e agentes"],["computer","Operação visível · escopo autorizado"]]){
      const option=el("option",name);option.value=value;kind.append(option);
    }
    const when=el("input");when.type="datetime-local";
    const submit=el("button","Adicionar tarefa","primary");submit.type="submit";
    form.className="fieldgrid single";put(form,field("Descreva a tarefa",objective),field("Modo de execução",kind),
      field("Iniciar depois (opcional)",when),el("p","Em segundo plano não precisa da área de trabalho aberta. Para cliques e digitação, o Windows deve estar desbloqueado.","small muted"),submit);
    form.addEventListener("submit",e=>{e.preventDefault();act(async()=>{
      const payload={objective:objective.value.trim(),kind:kind.value,not_before:when.value?new Date(when.value).toISOString():null};
      const signature=JSON.stringify(payload);
      if(!pendingRequest||pendingRequest.signature!==signature)pendingRequest={signature,id:crypto.randomUUID()};
      const job=await call("/api/autonomy/enqueue",{...payload,request_id:pendingRequest.id});
      pendingRequest=null;objective.value="";when.value="";report("Tarefa registrada: "+job.id.slice(0,8));
      await refresh();
    });});
    put(content,notice,el("p","Uma tarefa de cada vez, sem confirmações repetidas para ações rotineiras dentro do escopo. Sem apagar arquivos, pagar ou publicar automaticamente.","muted"),
      setup,form,jobsPane);
    put(inner,head,content);dialog.append(inner);document.body.append(dialog);
    dialog.addEventListener("close",()=>{clearInterval(timer);timer=null;});
    // Native Esc closes the dialog; it never cancels the queue.
  }
  async function getConfig(){
    currentConfig=await call("/api/autonomy/configuration");renderConfig(currentConfig);
  }
  function renderConfig(c){
    const p=c.policy||{},ws=c.workstation||{},providers=Array.isArray(c.providers)?c.providers:[];
    configPane.replaceChildren(el("p",p.enabled?"Autorização autônoma ativa.":"Autorização autônoma desativada.","small muted"));
    const list=el("ul");providers.forEach(v=>list.append(el("li",(v.name||"Conta")+" · "+v.model+
      " ("+(v.model_cost==="free"?"gratuito":v.model_cost==="paid"?"pode consumir créditos":"custo desconhecido")+") · "+(v.standing?"autorizado":"pendente"))));
    configPane.append(list);
    if(providers.some(v=>!v.standing)){
      configPane.append(btn("Autorizar sempre estas contas para texto",async()=>{
        if(!window.confirm("Autorizar estas contas exatas para conversas e missões de texto, inclusive em modo autônomo? As APIs podem consumir créditos; nenhuma ação no computador será liberada."))return;
        await call("/api/consent/providers",{enabled:true,approved_providers:c.route_confirmation});
        report("Contas autorizadas.");await getConfig();await refresh();
      }));
    }
    const computer=c.computer||{},pc=check("Incluir operação no computador (respeita a autorização atual)",!!p.allow_computer);
    pc.input.disabled=!computer.standing_approval;
    configPane.append(pc.box);
    if(computer.standing_approval){
      const scope=computer.scope||{};
      configPane.append(el("p","Pastas: "+(scope.roots||[]).join(" · ")+". Aplicativos: "+(scope.allow_apps?"sim":"não")+". Navegador: "+(scope.allow_browser?"sim":"não")+".","small muted"));
    }else configPane.append(el("p","Para incluir operações visíveis, configure primeiro o Modo Computador em Permissões.","small muted"));
    put(configPane,btn(p.enabled?"Atualizar autorização":"Ativar modo autônomo",async()=>{
      if(!window.confirm("Habilitar trabalho em segundo plano usando somente estas contas e pastas de missão novas; inclui o escopo de computador apenas se marcado. Os trabalhos anteriormente registrados serão bloqueados se a autorização mudar. Continuar?"))return;
      await call("/api/autonomy/configure",{approve:true,enabled:true,allow_computer:pc.input.checked,
        approved_providers:c.route_confirmation,computer_revision:c.computer_revision});
      report("Autorização salva. Envie as tarefas sem repetir a confirmação.");await getConfig();await refresh();
    },"primary compact"));
    if(p.enabled){
      configPane.append(btn("Revogar e parar",async()=>{
        if(!window.confirm("Revogar a autonomia e pedir a parada do trabalho ativo? Os efeitos já realizados permanecem."))return;
        await call("/api/autonomy/configure",{approve:true,enabled:false});report("Autonomia revogada.");await getConfig();await refresh();
      },"dangerbutton compact"));
    }
    configPane.append(el("hr"),el("h3","Enquanto estiver fora"),el("p","A Central precisa estar rodando; desligar o computador para toda execução. O Windows bloqueado ainda permite missões de arquivos, mas não cliques/digitação.","small muted"));
    const awake=check("Manter Windows acordado enquanto há tarefas na fila",!!ws.keep_awake);
    const startup=check("Iniciar PatyHub ao entrar no Windows, sem abrir navegador",!!ws.start_at_login);
    awake.input.disabled=startup.input.disabled=!ws.windows;
    configPane.append(awake.box,startup.box,el("p","Não altera o plano de energia nem desbloqueia o computador; atua apenas durante a execução da Central.","small muted"),
      btn("Salvar preferências do Windows",async()=>{
        await call("/api/autonomy/workstation",{approve:true,keep_awake:awake.input.checked,start_at_login:startup.input.checked});
        report("Preferências salvas.");await getConfig();await refresh();
      }));
  }
  function jobItem(j,expanded){
    const item=el("article",null,"panel panel-gap");
    const title=el("h3",j.objective),status=el("span",label[j.status]||j.status,"badge");
    put(item,put(el("div",null,"buttonset"),title,status),el("p",j.progress||j.kind,"small muted"));
    if(j.not_before && j.not_before>Date.now()/1000) item.append(el("p","Após "+new Date(j.not_before*1000).toLocaleString(),"small muted"));
    if(j.error)item.append(el("p",j.error,"notice warn"));
    const actions=el("div",null,"buttonset");
    for(const command of (j.status==="queued"?(j.hold?["resume","cancel"]:["pause","cancel"]):j.status==="running"?(j.kind==="mission"?["pause","cancel"]:["cancel"]):j.status==="paused"?["resume","cancel"]:[])){
      actions.append(btn(({pause:"Pausar",resume:"Continuar",cancel:"Cancelar"})[command],async()=>{
        if(command==="cancel"&&!window.confirm("Pedir a parada desta tarefa? Efeitos já realizados não serão desfeitos."))return;
        await call("/api/autonomy/control",{id:j.id,action:command});
        report("Comando registrado.");await refresh();
      },command==="cancel"?"dangerbutton compact":"secondary compact"));
    }
    if(j.mission_id)actions.append(btn("Abrir missão",async()=>{dialog.close();await openMission(j.mission_id);}));
    item.append(actions);
    const details=el("details");details.dataset.job=j.id;details.open=expanded.has(j.id);
    details.append(el("summary","Progresso e evidências"));
    for(const e of [...(j.events||[]),...(j.evidence||[])].slice(-15)) details.append(el("p",(e.time?new Date(e.time).toLocaleTimeString()+" · ":"")+(e.text||""),"small muted"));
    if(j.result)details.append(el("p",j.result,"linewrap"));
    item.append(details);return item;
  }
  async function refresh(){
    if(!dialog?.open)return;
    const data=await call("/api/autonomy"),p=data.policy||{},jobs=data.jobs||[];
    if(!dialog.open)return;
    const expanded=new Set([...jobsPane.querySelectorAll("details[open]")].map(x=>x.dataset.job));
    jobsPane.replaceChildren(el("h3","Fila e resultados"),
      el("p",p.enabled?(p.paused?"Fila pausada: nenhum novo trabalho começará.":p.can_dispatch?"Fila ativa · 1 execução simultânea":"Bloqueio: "+(p.reason||"verifique as autorizações")):"Ative uma autorização para começar.","small muted"),
      el("p","Desktop interativo: "+(p.desktop_available?"disponível":"bloqueado ou não disponível"),"small muted"));
    if(p.enabled)jobsPane.append(btn(p.paused?"Liberar fila":"Pausar novos trabalhos",async()=>{
      await call("/api/autonomy/pause_queue",{paused:!p.paused});await refresh();
    }));
    if(!jobs.length)jobsPane.append(el("p","Nenhuma tarefa registrada.","muted"));
    for(const j of jobs)jobsPane.append(jobItem(j,expanded));
  }
  async function open(){
    install();if(!dialog.open)dialog.showModal();
    await act(async()=>{await getConfig();await refresh();});
    clearInterval(timer);
    timer=setInterval(()=>{if(!busy&&dialog.open)refresh().catch(()=>{});},3500);
  }
  window.patyAutonomy={open};
})();
