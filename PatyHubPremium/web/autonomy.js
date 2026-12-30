/* Durable local work queue. All controls use the existing loopback API token. */
(() => {
  "use strict";
  let screen, content, configPane, jobsPane, notice, timer, busy=false, currentConfig, host=null, generation=0, polling=false, objectiveInput;
  let pendingRequest=null, pendingWorkflow=null, queuePane, templatePane, templateList, templateEditor, runList, filters, metrics, activeTab="queue", latestJobs=[], deletingTemplate=null, cancellingRun=null, lastJobsKey="", lastMetricsKey="", lastWorkflowsKey="";
  const terminal=new Set(["success","failed","cancelled","blocked","review","interrupted"]);
  const label={queued:"Na fila",dispatching:"Preparando",running:"Em execução",paused:"Pausada",
    cancelling:"Cancelando",success:"Concluída",failed:"Falhou",cancelled:"Cancelada",
    blocked:"Bloqueada",review:"Requer revisão",interrupted:"Interrompida"};
  function el(tag,text,cls){const x=document.createElement(tag);if(text!=null)x.textContent=text;if(cls)x.className=cls;return x;}
  function btn(text,action,cls="secondary compact"){const x=el("button",text,cls);x.type="button";x.addEventListener("click",()=>act(action));return x;}
  function put(parent,...items){parent.append(...items);return parent;}
  function check(text,selected=false){const x=el("label",null,"workflow-check");const input=el("input");input.type="checkbox";input.checked=selected;put(x,input,el("span",text));return {box:x,input};}
  function field(title,input){return put(el("label",null,"field"),el("span",title,"small muted"),input);}
  function report(text,error=false){notice.textContent=text||"";notice.className=text?(error?"notice warn":"notice"):"";notice.hidden=!text;}
  async function call(path,data){return data===undefined?api(path):api(path,"POST",data);}
  async function act(action){if(busy)return;busy=true;try{await action();}catch(e){report(e.message||"Falha na comunicação com a Central.",true);}finally{busy=false;}}
  function mounted(){return Boolean(host&&screen?.parentNode===host&&screen.isConnected);}
  function install(){
    if(screen)return;
    if(!document.querySelector('link[href="/workflows.css"]')){
      const sheet=el("link");sheet.rel="stylesheet";sheet.href="/workflows.css";document.head.append(sheet);
    }
    screen=el("section",null,"workbench-page autonomy-page");screen.id="patyAutonomyPage";screen.setAttribute("aria-labelledby","patyAutonomyTitle");
    const head=el("div",null,"section-heading"), title=el("div");
    const h1=el("h1","Fila de trabalho");h1.id="patyAutonomyTitle";
    put(title,el("span","TRABALHO AUTÔNOMO","eyebrow"),h1,el("p","Gerencie tarefas, procedimentos e resultados da tua empresa digital.","muted"));
    put(head,title);
    content=el("div",null,"workflow-content");notice=el("div");notice.hidden=true;notice.setAttribute("role","status");
    configPane=el("section",null,"workflow-config");jobsPane=el("section",null,"workflow-job-list");
    queuePane=el("section",null,"workflow-page");templatePane=el("section",null,"workflow-page");
    templateList=el("div",null,"workflow-template-list");templateEditor=el("div",null,"workflow-editor");runList=el("div",null,"workflow-run-list");
    metrics=el("div",null,"workflow-metrics");
    const nav=el("div",null,"tabs workflow-tabs"); nav.setAttribute("role","tablist");nav.setAttribute("aria-label","Seções da fila de trabalho");
    const tabs=[["queue","Fila de trabalho",queuePane],["templates","Modelos e fluxos",templatePane],["settings","Permissões",configPane]];
    for(const [key,title,pane] of tabs){
      const tab=el("button",title,"tab workflow-tab");tab.type="button";tab.dataset.workflowTab=key;tab.setAttribute("role","tab");
      tab.id="workflow-tab-"+key;pane.id="workflow-panel-"+key;
      tab.setAttribute("aria-controls",pane.id);pane.setAttribute("aria-labelledby",tab.id);
      tab.addEventListener("click",()=>{switchTab(key);if(key==="templates")act(getWorkflows);if(key==="settings")act(getConfig);});
      nav.append(tab);pane.setAttribute("role","tabpanel");
    }
    const form=el("form");
    const objective=el("textarea"); objectiveInput=objective;objective.rows=4;objective.required=true;objective.maxLength=12000;
    objective.placeholder="O que a Paty deve fazer enquanto tu estiver fora?";
    const kind=el("select");
    for(const [value,name] of [["mission","Segundo plano · arquivos novos e agentes"],["computer","Operação visível · escopo autorizado"]]){
      const option=el("option",name);option.value=value;kind.append(option);
    }
    const when=el("input");when.type="datetime-local";
    const submit=el("button","Adicionar tarefa","primary");submit.type="submit";
    form.className="panel workflow-compose";put(form,el("h3","Nova tarefa"),field("Descreva a tarefa",objective),put(el("div",null,"workflow-row"),field("Modo de execução",kind),
      field("Iniciar depois (opcional)",when)),el("p","Em segundo plano não precisa da área de trabalho aberta. Para cliques e digitação, o Windows deve estar desbloqueado.","small muted"),submit);
    form.addEventListener("submit",e=>{e.preventDefault();act(async()=>{
      const payload={objective:objective.value.trim(),kind:kind.value,not_before:when.value?new Date(when.value).toISOString():null};
      const signature=JSON.stringify(payload);
      if(!pendingRequest||pendingRequest.signature!==signature)pendingRequest={signature,id:crypto.randomUUID()};
      const job=await call("/api/autonomy/enqueue",{...payload,request_id:pendingRequest.id});
      pendingRequest=null;objective.value="";when.value="";report("Tarefa registrada: "+job.id.slice(0,8));
      await refresh();
    });});
    const search=el("input");search.type="search";search.placeholder="Buscar tarefas ou fluxos";search.setAttribute("aria-label","Buscar tarefas");
    const filter=el("select");filter.setAttribute("aria-label","Filtrar por situação");
    for(const [v,t] of [["all","Todas as situações"],["pending","Na fila / agendadas"],["active","Em andamento"],["review","Requer atenção"],["terminal","Finalizadas"]]){
      const option=el("option",t);option.value=v;filter.append(option);
    }
    const mode=el("select");mode.setAttribute("aria-label","Filtrar tipo");
    for(const [v,t] of [["all","Todos os tipos"],["mission","Segundo plano"],["computer","Operação visível"]]){
      const option=el("option",t);option.value=v;mode.append(option);
    }
    filters={search,filter,mode};
    for(const input of [search,filter,mode])input.addEventListener(input===search?"input":"change",renderJobs);
    const listing=put(el("section",null,"panel workflow-list-panel"),put(el("div",null,"workflow-filter"),search,filter,mode),jobsPane);
    put(queuePane,metrics,put(el("div",null,"workflow-queue-grid"),form,listing));
    put(templatePane,put(el("div",null,"workflow-template-head"),el("h3","Modelos reutilizáveis"),btn("Novo modelo",async()=>editTemplate(null),"primary compact")),
      el("p","Crie procedimentos de até seis etapas. A próxima só começa após sucesso confirmado da anterior; cada missão de arquivos usa sua própria pasta isolada.","small muted"),templateEditor,templateList,
      el("h3","Execuções de fluxos"),runList);
    put(content,notice,nav,queuePane,templatePane,configPane);
    put(screen,head,content);switchTab("queue");
  }
  function switchTab(key){
    activeTab=key;
    const panes={queue:queuePane,templates:templatePane,settings:configPane};
    for(const [name,pane] of Object.entries(panes))pane.hidden=name!==key;
    for(const tab of screen.querySelectorAll("[data-workflow-tab]")){
      const selected=tab.dataset.workflowTab===key;tab.setAttribute("aria-selected",String(selected));tab.classList.toggle("active",selected);
    }
  }
  async function getConfig(){
    if(!mounted())return;
    const epoch=generation;const value=await call("/api/autonomy/configuration");if(!mounted()||generation!==epoch)return;
    currentConfig=value;renderConfig(currentConfig);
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
    const startup=check("Iniciar PatyHub ao entrar no Windows, em segundo plano",!!ws.start_at_login);
    awake.input.disabled=!ws.windows;
    startup.input.disabled=!ws.startup_available;
    configPane.append(awake.box,startup.box,el("p",ws.startup_message||"O computador precisa estar ligado e com o usuário do Windows conectado.","small muted"),el("p","Não altera o plano de energia nem desbloqueia o computador; atua apenas durante a execução da Central.","small muted"),
      btn("Salvar preferências do Windows",async()=>{
        const prefs={approve:true,keep_awake:awake.input.checked};
        if(!startup.input.disabled)prefs.start_at_login=startup.input.checked;
        await call("/api/autonomy/workstation",prefs);
        report("Preferências salvas.");await getConfig();await refresh();
      }));
  }
  function jobItem(j,expanded){
    const item=el("article",null,"workflow-job");
    const text=j.step_title||j.objective;
    const title=el("h3",text),status=el("span",j.hold&&j.status==="queued"?"Em espera":label[j.status]||j.status,"workflow-status");
    status.dataset.state=j.status;
    put(item,put(el("div",null,"workflow-job-head"),title,status));
    if(j.workflow_run_id)item.append(el("p",j.workflow_name+" · Etapa "+j.step_index+"/"+j.step_count,"workflow-tag"));
    if(j.step_title)item.append(el("p",j.objective,"small muted"));
    item.append(el("p",j.progress||(j.kind==="mission"?"Segundo plano":"Operação visível"),"small muted"));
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
    if(j.mission_id)actions.append(btn("Abrir missão",async()=>{await openMission(j.mission_id);}));
    item.append(actions);
    const details=el("details");details.dataset.job=j.id;details.open=expanded.has(j.id);
    details.append(el("summary","Progresso e evidências"));
    for(const e of [...(j.events||[]),...(j.evidence||[])].slice(-15)) details.append(el("p",(e.time?new Date(e.time).toLocaleTimeString()+" · ":"")+(e.text||""),"small muted"));
    if(j.result)details.append(el("p",j.result,"linewrap"));
    item.append(details);return item;
  }
  function renderJobs(){
    if(!jobsPane)return;
    const {search,filter,mode}=filters,s=search.value.trim().toLowerCase(),f=filter.value,k=mode.value;
    const expanded=new Set([...jobsPane.querySelectorAll("details[open]")].map(x=>x.dataset.job));
    const result=latestJobs.filter(j=>(!s||[j.objective,j.workflow_name,j.step_title].some(t=>String(t||"").toLowerCase().includes(s)))&&
      (k==="all"||k===j.kind)&&
      (f==="all"||(f==="pending"&&j.status==="queued")||(f==="active"&&["dispatching","running","paused","cancelling"].includes(j.status))||
        (f==="review"&&["review","failed","blocked","interrupted"].includes(j.status))||(f==="terminal"&&terminal.has(j.status))));
    jobsPane.replaceChildren(el("h3",result.length+" tarefa(s)"),el("p","Até 100 tarefas finalizadas recentes; os contadores incluem todo o histórico retido.","small muted"));
    if(!result.length)jobsPane.append(el("p","Nenhuma tarefa corresponde aos filtros.","muted"));
    for(const j of result)jobsPane.append(jobItem(j,expanded));
  }
  async function refresh(){
    if(!mounted())return;
    const epoch=generation;const data=await call("/api/autonomy"),p=data.policy||{},jobs=data.jobs||[],counts=data.counts||{};
    if(!mounted()||generation!==epoch)return;
    latestJobs=jobs;
    const total=(...states)=>states.reduce((n,state)=>n+(counts[state]??jobs.filter(j=>j.status===state).length),0);
    const stats=[
      ["Na fila",total("queued"),data.scheduled!=null?data.scheduled+" agendada(s)":"Aguardando execução"],
      ["Em andamento",total("dispatching","running","paused","cancelling"),"Uma execução por vez"],
      ["Requer atenção",total("review","failed","blocked","interrupted"),"Confira evidências"],
      ["Concluídas",total("success"),"Sucesso confirmado"]
    ];
    const metricsKey=JSON.stringify([stats,p.enabled,p.paused,p.can_dispatch,p.desktop_available,p.reason]);
    if(metricsKey!==lastMetricsKey){
    lastMetricsKey=metricsKey;
    metrics.replaceChildren(...stats.map(([title,value,sub])=>put(el("article",null,"workflow-metric"),
      el("span",title,"small muted"), el("strong",String(value)),el("small",sub,"muted"))));
    metrics.append(put(el("div",null,"workflow-policy"),el("div",p.enabled?(p.paused?"Fila pausada · novos trabalhos aguardam":p.can_dispatch?"Fila ativa · desktop "+(p.desktop_available?"disponível":"bloqueado"):"Bloqueio · "+(p.reason||"verifique as autorizações")):"Autonomia desativada. Configure Permissões.","small muted"),
      p.enabled?btn(p.paused?"Liberar fila":"Pausar novos trabalhos",async()=>{await call("/api/autonomy/pause_queue",{paused:!p.paused});await refresh();}):btn("Configurar",async()=>switchTab("settings"))));
    }
    const jobsKey=JSON.stringify(jobs);
    if(jobsKey!==lastJobsKey){lastJobsKey=jobsKey;renderJobs();}
  }
  function makeInput(type,value,placeholder){const x=el("input");x.type=type;x.value=value||"";if(placeholder)x.placeholder=placeholder;return x;}
  function editTemplate(template){
    templateEditor.replaceChildren();
    const form=el("form",null,"panel workflow-compose");const name=makeInput("text",template?.name,"Nome do procedimento");
    name.required=true;name.maxLength=100;
    const stepList=el("div",null,"workflow-step-list");let steps=[];
    function addStep(data={}){
      if(steps.length>=6)return;
      const item=el("article",null,"workflow-step");
      const title=makeInput("text",data.title||"Etapa "+(steps.length+1));title.maxLength=100;title.required=true;
      const kind=el("select");
      for(const [v,t] of [["mission","Segundo plano"],["computer","Operação visível"]]){const option=el("option",t);option.value=v;option.selected=v===(data.kind||"mission");kind.append(option);}
      const objective=el("textarea");objective.rows=3;objective.maxLength=12000;objective.value=data.objective||"";objective.required=true;
      const row={item,title,kind,objective};
      const remove=btn("Remover etapa",async()=>{if(steps.length<=1){report("O modelo precisa de pelo menos uma etapa.",true);return;}steps=steps.filter(x=>x!==row);item.remove();});
      put(item,put(el("div",null,"workflow-row"),field("Título",title),field("Tipo",kind)),field("Instrução",objective),remove);
      steps.push(row);stepList.append(item);
    }
    for(const data of template?.steps||[{}])addStep(data);
    const submit=el("button","Salvar modelo","primary");submit.type="submit";
    form.addEventListener("submit",event=>{event.preventDefault();act(async()=>{
      await call("/api/autonomy/template/save",{id:template?.id,revision:template?.revision,name:name.value,
        steps:steps.map(row=>({title:row.title.value,kind:row.kind.value,objective:row.objective.value}))});
      templateEditor.replaceChildren();report("Modelo salvo. Nenhuma tarefa foi iniciada.");await getWorkflows();
    });});
    put(form,el("h3",template?"Editar modelo":"Novo modelo"),field("Nome do modelo",name),stepList,put(el("div",null,"workflow-controls"),
      btn("Adicionar etapa",async()=>{if(steps.length>=6){report("Máximo de seis etapas.",true);return;}addStep();}),btn("Fechar editor",async()=>templateEditor.replaceChildren()),submit));
    templateEditor.append(form);name.focus();
  }
  function launchTemplate(template){
    templateEditor.replaceChildren();
    const form=el("form",null,"panel workflow-compose");
    const when=makeInput("datetime-local","");
    const submit=el("button","Adicionar "+template.steps.length+" etapa(s) à fila","primary");submit.type="submit";
    const list=el("ol");for(const step of template.steps)list.append(el("li",step.title+" · "+step.objective));
    form.addEventListener("submit",event=>{event.preventDefault();act(async()=>{
      const payload={id:template.id,revision:template.revision,not_before:when.value?new Date(when.value).toISOString():null,approve:true};
      const signature=JSON.stringify(payload);
      if(!pendingWorkflow||pendingWorkflow.signature!==signature)pendingWorkflow={signature,id:crypto.randomUUID()};
      const run=await call("/api/autonomy/workflow/launch",{...payload,request_id:pendingWorkflow.id});
      pendingWorkflow=null;templateEditor.replaceChildren();report("Fluxo registrado: "+run.total+" etapas. A Central respeitará a ordem.");await getWorkflows();await refresh();
    });});
    put(form,el("h3","Preparar "+template.name),list,field("Iniciar depois (opcional)",when),
      el("p","As etapas serão adicionadas juntas. Nenhuma etapa posterior começa se a anterior falhar ou exigir revisão.","small muted"),
      put(el("div",null,"workflow-controls"),btn("Cancelar",async()=>templateEditor.replaceChildren()),submit));
    templateEditor.append(form);
  }
  async function getWorkflows(){
    if(!mounted())return;
    const epoch=generation;const d=await call("/api/autonomy/workflows");
    if(!mounted()||generation!==epoch)return;
    const key=JSON.stringify([d,deletingTemplate,cancellingRun]);
    if(key===lastWorkflowsKey)return;
    lastWorkflowsKey=key;
    templateList.replaceChildren();runList.replaceChildren();
    if(!d.templates?.length)templateList.append(el("p","Crie teu primeiro modelo para reutilizar procedimentos sem redigitar.","muted"));
    for(const t of d.templates||[]){
      const card=el("article",null,"workflow-job");
      const controls=put(el("div",null,"workflow-controls"),btn("Usar modelo",async()=>launchTemplate(t),"primary compact"),btn("Editar",async()=>editTemplate(t)));
      controls.append(btn(deletingTemplate===t.id?"Confirmar remoção":"Remover",async()=>{
        if(deletingTemplate!==t.id){deletingTemplate=t.id;report("Remover apenas este modelo, sem afetar fluxos já registrados.");await getWorkflows();return;}
        await call("/api/autonomy/template/delete",{id:t.id,revision:t.revision});deletingTemplate=null;report("Modelo removido.");await getWorkflows();
      },"dangerbutton compact"));
      if(deletingTemplate===t.id)controls.append(btn("Voltar",async()=>{deletingTemplate=null;report("");await getWorkflows();}));
      put(card,el("h3",t.name),el("p",t.steps.length+" etapa(s) · "+t.steps.map(s=>s.title).join(" → "),"small muted"),controls);templateList.append(card);
    }
    if(!d.runs?.length)runList.append(el("p","Nenhum fluxo executado ainda.","muted"));
    for(const run of d.runs||[]){
      const item=el("article",null,"workflow-job");
      put(item,el("h3",run.name),el("p",run.completed+"/"+run.total+" etapas concluídas · "+(label[run.status]||run.status),"small muted"));
      const progress=el("progress");progress.max=run.total;progress.value=run.completed;progress.setAttribute("aria-label","Etapas concluídas");
      item.append(progress);
      for(const step of run.steps||[])item.append(el("p",step.title+" · "+(label[step.status]||step.status)+(step.error?" · "+step.error:""),"small muted"));
      if(["queued","running","paused"].includes(run.status)){
        item.append(btn(cancellingRun===run.id?"Confirmar parada":"Parar fluxo",async()=>{
          if(cancellingRun!==run.id){cancellingRun=run.id;report("As etapas restantes serão canceladas; os efeitos anteriores permanecem.");await getWorkflows();return;}
          await call("/api/autonomy/workflow/cancel",{approve:true,id:run.id});cancellingRun=null;report("Parada do fluxo solicitada.");await getWorkflows();await refresh();
        },"dangerbutton compact"));
        if(cancellingRun===run.id)item.append(btn("Voltar",async()=>{cancellingRun=null;report("");await getWorkflows();}));
      }
      runList.append(item);
    }
  }
  async function poll(initial=false){
    if(polling||busy||!mounted()||document.hidden)return;
    polling=true;
    try{
      await refresh();
      if(activeTab==="templates"&&!templateEditor.children.length)await getWorkflows();
      if(initial&&activeTab==="settings")await getConfig();
    }catch(e){report(e.message||"Falha na comunicação com a Central.",true);}
    finally{polling=false;}
  }
  function mount(target){
    install();
    if(host===target&&mounted())return;
    deactivate();
    host=target;generation++;
    target.replaceChildren(screen);
    // Retain drafts and filters across navigation without duplicating the panel.
    // Each mount owns exactly one polling interval.
    void poll(true);
    timer=setInterval(()=>{void poll();},3500);
  }
  function deactivate(){
    if(timer){clearInterval(timer);timer=null;}
    if(host){host=null;generation++;}
    if(screen?.isConnected)screen.remove();
  }
  function focusTask(){
    if(!mounted())navigate("autonomy");
    switchTab("queue");
    objectiveInput?.focus({preventScroll:false});objectiveInput?.scrollIntoView({block:"nearest"});
  }
  function open(){navigate("autonomy");}
  window.patyAutonomy={open,mount,deactivate,focusTask};
})();
