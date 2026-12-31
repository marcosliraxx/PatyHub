"use strict";
(() => {
  const id="patyRemoteSettingsButton";
  let configRoot=null,configPage="",hostedRefresh=null;
  const configPages=new Set(["remote-open","security-open","uninstall-open"]);
  const configHeading=(title,subtitle)=>'<div class="section-heading"><div><h1>'+esc(title)+'</h1><p>'+esc(subtitle)+'</p></div></div>';
  function pageLayout(root,title,subtitle,body){
    root.innerHTML=configHeading(title,subtitle)+'<section class="panel config-panel">'+body+'</section>';
  }
  function mount(target,page){
    if(configRoot?.parentNode===target&&configPage===page)return;
    hostedRefresh=null;configRoot=document.createElement("section");configRoot.id="patyConfigPage";
    configPage=page;target.replaceChildren(configRoot);
    const root=configRoot;
    if(page==="remote-open")renderHosted(root);
    else if(page==="security-open")renderLocalSecurity(root);
    else renderUninstall(root);
  }
  function deactivate(){configRoot=null;configPage="";hostedRefresh=null}
  window.PatyRemoteSettings={
    open:()=>navigate("remote-open"),
    localSecurity:()=>navigate("security-open"),
    uninstall:()=>navigate("uninstall-open"),
    isPage:page=>configPages.has(page),mount,deactivate,refreshAccount:()=>refreshAccountChip(),
    panel:()=>'<div class="panel panel-gap"><h2>Computadores</h2><p class="small muted">Conecte este computador à tua conta e acesse tarefas e resultados pelo celular. Controle revogável, sem expor a Central na Internet.</p><br><button class="secondary" type="button" id="'+id+'">Conectar computador</button></div>'
  };
  document.addEventListener("click",e=>{
    if(e.target.closest("#"+id)){
      e.preventDefault();navigate("remote-open");
    }
  });
  const chip=document.getElementById("accountChip"), menu=document.getElementById("accountMenu");
  const avatar=document.getElementById("accountAvatar"), initials=document.getElementById("accountInitials");
  const accountWrap=document.getElementById("accountWrap");
  function toggleAccountMenu(open,restoreFocus=false){
    if(!chip||!menu)return;
    menu.hidden=!open;chip.setAttribute("aria-expanded",String(open));
    if(restoreFocus)chip.focus();
  }
  if(chip&&menu&&accountWrap){
    chip.onclick=()=>toggleAccountMenu(menu.hidden);
    initials.innerHTML=ico("user");
    menu.querySelectorAll("[data-account-icon]").forEach(n=>{n.innerHTML=ico(n.dataset.accountIcon)});
    document.addEventListener("click",e=>{
      if(!accountWrap.contains(e.target)||e.target.closest(".account-menu-link"))toggleAccountMenu(false);
    });
    document.addEventListener("focusin",e=>{if(!accountWrap.contains(e.target))toggleAccountMenu(false)});
    document.addEventListener("keydown",e=>{
      if(e.key==="Escape"&&!menu.hidden){e.preventDefault();toggleAccountMenu(false,true)}
    });
    avatar.addEventListener("error",()=>{avatar.hidden=true;initials.hidden=false});
  }
  function accountAvatarURL(value){
    // Only the backend's bounded JPEG data may enter the image element. No
    // arbitrary URLs, tracking requests, SVGs or HTML execute in the shell.
    if(typeof value!=="string"||value.length>200000)return "";
    const prefix="data:image/jpeg;base64,";
    const raw=value.slice(prefix.length);
    return value.startsWith(prefix)&&raw.length>0&&raw.length%4===0&&/^[A-Za-z0-9+/]+={0,2}$/.test(raw)?value:"";
  }
  function accountInitials(name){return name.trim().split(/\s+/).filter(Boolean).slice(0,2).map(part=>Array.from(part)[0]||"").join("").toUpperCase();}
  function renderAccountChip(state){
    const device=document.getElementById("sidebarDeviceName");
    if(device){const name=String(state?.device_name||"Computador PatyHub").slice(0,80);device.textContent=name;device.title=name;}
    const name=document.getElementById("accountChipName"), status=document.getElementById("accountChipStatus");
    if(!chip||!name||!status||!avatar||!initials)return;
    const identity=state?.mode==="account"?state.account:null, verified=!!(state?.account_verified===true&&identity&&typeof identity.name==="string"&&typeof identity.email==="string");
    const displayName=verified&&identity.name.trim()?identity.name.trim():"Minha conta";
    name.textContent=displayName;
    const sidebarName=document.getElementById("sidebarAccountName"),sidebarPlan=document.getElementById("sidebarAccountPlan"),grant=document.getElementById("remoteGrant");
    if(sidebarName)sidebarName.textContent=displayName;
    if(sidebarPlan)sidebarPlan.textContent=verified?(typeof identity.plan==="string"&&identity.plan.trim()?identity.plan:"Conta licenciada"):"Conta não confirmada";
    if(grant){
      const flags=state?.portal_permissions||{},authorized=verified&&state?.connected===true&&flags.confirmed===true&&[flags.chat,flags.history,flags.update,flags.settings].some(v=>v===true);
      const label=authorized?"Acesso remoto autorizado":"Acesso remoto não confirmado";
      grant.setAttribute("aria-label",label);grant.title=label;grant.classList.toggle("enabled",authorized);grant.innerHTML=ico("shield");
    }
    status.textContent=verified?identity.email:state?.mode==="legacy"&&state.enabled?"Servidor legado":state?.enabled?"Conta não confirmada nesta sessão":"Conecte este computador";
    const label="Menu do usuário"+(verified?" · "+displayName:"");
    chip.title=label;chip.setAttribute("aria-label",label);
    const letters=verified?accountInitials(displayName):"";
    if(letters)initials.textContent=letters;
    else initials.innerHTML=ico("user");
    const src=verified?accountAvatarURL(identity.avatar):"";
    if(src){
      if(avatar.getAttribute("src")!==src){avatar.setAttribute("src",src);avatar.hidden=false;initials.hidden=true}
    }else{
      avatar.removeAttribute("src");avatar.hidden=true;initials.hidden=false;
    }
  }
  let chipBusy=false;
  async function refreshAccountChip(){
    if(chipBusy||document.hidden)return;
    chipBusy=true;let timer;
    try{const ctl=new AbortController();timer=setTimeout(()=>ctl.abort(),8000);renderAccountChip(await api("/api/hosted-mobile/settings","GET",undefined,ctl.signal))}
    catch(e){renderAccountChip({enabled:true,mode:"account",account_verified:false})}
    finally{clearTimeout(timer);chipBusy=false}
  }
  refreshAccountChip();setInterval(refreshAccountChip,5000);setInterval(()=>{if(!document.hidden)void hostedRefresh?.()},3000);
  let brandVersion="",brandBusy=false;
  async function refreshBranding(){
    if(brandBusy||document.hidden)return;brandBusy=true;
    try{
      const state=await api("/api/branding");
      if(!state?.name||typeof state.version!=="string"||state.version===brandVersion)return;
      brandVersion=state.version;
      const name=document.getElementById("brandName"),logo=document.getElementById("brandLogo"),icon=document.getElementById("brandFavicon"),footer=document.getElementById("brandFooter");
      if(name)name.textContent=state.name;
      if(footer)footer.textContent=state.name;
      if(logo)logo.src="/brand/logo.png?v="+encodeURIComponent(brandVersion);
      if(icon)icon.href="/brand/icon.ico?v="+encodeURIComponent(brandVersion);
      document.title=state.name+" · Empresa Digital";
    }catch(e){}finally{brandBusy=false}
  }
  refreshBranding();setInterval(refreshBranding,30000);
  async function renderHosted(root,manage=false){
    const accountUrl="https://patyhub.digital.log.br/?view=devices";
    const markup='<div class="fieldgrid single"><div id="patyHostedBody" role="status">Conferindo este computador…</div>'+(manage?"":'<div class="config-status"><strong>Acessar pelo celular</strong><p>Entre na mesma conta no portal e selecione este computador.</p><button class="secondary compact" type="button" id="patyCopyMobile">Copiar endereço do portal</button></div>')+'</div>';
    if(manage)root.innerHTML='<h2>Acessos do portal</h2>'+markup;
    else pageLayout(root,"Portal","",markup);
    const target=root.querySelector("#patyHostedBody"),copy=root.querySelector("#patyCopyMobile");
    if(!target)return;
    if(copy)copy.onclick=async()=>{try{await navigator.clipboard.writeText("https://patyhub.digital.log.br/");toast("Endereço copiado.")}catch(e){toast("Abra patyhub.digital.log.br no celular.")}};
    let busy=false,lastRenderKey="";
    const stateKey=d=>JSON.stringify([d.enabled,d.mode,d.licensed,d.account_verified,d.connected,d.device_name,d.message,d.account,d.sync_history,d.remote_update,d.remote_update_supported,d.remote_settings,d.remote_update_saved,d.remote_settings_saved,d.portal_permissions]);
    async function refreshHosted(){
      if(busy||!target.isConnected)return;
      busy=true;
      try{const ctl=new AbortController(),timer=setTimeout(()=>ctl.abort(),8000);try{render(await api("/api/hosted-mobile/settings","GET",undefined,ctl.signal))}finally{clearTimeout(timer)}}
      catch(e){if(target.isConnected)addPageError(root,e)}
      finally{busy=false}
    }
    async function grantChange(action,wanted,button,key,extra={}){
      if(busy||button.disabled)return;busy=true;button.disabled=true;
      try{
        const result=await timedPost("/api/hosted-mobile/settings",{action,enabled:wanted,confirmed:true,...extra},30000);
        render(result);
        // The response can reflect an unavailable relay or a lost local grant.
        // Never imply a successful portal authorization from a successful HTTP status alone.
        const granted=result[key+"_saved"]??result[key];
        if(granted!==wanted)throw Error("A Central não confirmou a alteração. Confira a conexão e tente novamente.");
        root.querySelector(".form-error")?.remove();
      }catch(e){
        if(target.isConnected)addPageError(root,e);
        try{render(await api("/api/hosted-mobile/settings"))}catch(_){}
      }finally{busy=false;if(button.isConnected)button.disabled=false}
    }
    function render(d){
      if(!target.isConnected)return;const key=stateKey(d);if(key===lastRenderKey)return;lastRenderKey=key;target.replaceChildren();renderAccountChip(d);
      const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text)n.textContent=text;if(cls)n.className=cls;return n};
      const card=el("div",null,"config-status");
      card.append(el("strong",d.device_name||"Computador PatyHub"),el("p",d.account_verified?"Conta confirmada":d.licensed?"Licença confirmada · verificando conexão":"Conta aguardando confirmação","small"));
      if(d.account){card.append(el("p",d.account.name||"Cliente","small"),el("p",d.account.email||"","small muted"));}
      card.append(el("p",d.connected?"Conectado · disponível no portal":d.message||"Verificando conexão…","small muted"));
      target.append(card);
      if(d.enabled&&d.mode==="account"){
        const all=!!(d.sync_history&&(d.remote_update_saved??d.remote_update)&&(d.remote_settings_saved??d.remote_settings));
        if(manage&&!all&&d.licensed){
          const setup=el("div",null,"config-status");setup.append(el("strong","Integração com o portal"),el("p","Uma autorização reúne conversas e histórico, configurações e atualizações oficiais. Não permite executar ações, acessar arquivos protegidos, tela, câmera ou microfone.","small muted"));
          const grantAll=el("button","Ativar integração","primary compact");grantAll.type="button";grantAll.onclick=()=>confirm("Ativar integração?","Sincroniza conversas e instruções com tua conta privada e permite atualizações oficiais. Podes revogar cada acesso abaixo. Não concede controle de computador ou captura.",async()=>{const result=await timedPost("/api/hosted-mobile/settings",{action:"remote_defaults",confirmed:true},30000);render(result);},"Autorizar",false);
          setup.append(grantAll);target.append(setup);
        }
        if(!manage){
          const summary=el("div",null,"config-status portal-status-list");
          const indicators=[["Conversas e histórico",d.sync_history,d.portal_permissions?.history],["Atualizações",d.remote_update_saved??d.remote_update,d.portal_permissions?.update],["Configurações",d.remote_settings_saved??d.remote_settings,d.portal_permissions?.settings]];
          for(const [label,saved,confirmed] of indicators){const row=el("div",null,"portal-status-row");row.append(el("strong",label),el("span",!saved?"Desativado":d.portal_permissions?.confirmed===true&&confirmed===true?"Ativo":"Aguardando confirmação",saved&&confirmed===true?"portal-status-ok":"small muted"));summary.append(row);}
          target.append(summary);
        }else{
        const share=el("div",null,"config-status");
        share.append(el("strong","Conversas e histórico no portal"),el("p",d.sync_history?"Sincronização autorizada neste computador":"Sincronização desativada","small"),el("p","As conversas de texto deste computador, inclusive o histórico anterior, serão copiadas ao portal privado da tua conta. A IA local continua respondendo neste computador. Arquivos, chaves e imagens da tela não são sincronizados.","small muted"));
        const grant=el("button",d.sync_history?"Desativar sincronização":"Sincronizar conversas com o portal",d.sync_history?"secondary compact":"primary compact");
        grant.type="button";grant.disabled=!d.sync_history&&!d.licensed;
        grant.onclick=()=>grantChange("remote_chat",!d.sync_history,grant,"sync_history",{sync_history:!d.sync_history});
        share.append(grant);target.append(share);
        const update=el("div",null,"config-status"),updateGranted=d.remote_update_saved??d.remote_update;
        update.append(el("strong","Atualizar pelo portal"),el("p",updateGranted?"Atualização remota autorizada neste computador":"Atualização remota desativada","small"),el("p","Permite que tua conta solicite a instalação da versão oficial pelo portal quando a Central estiver livre. O computador precisa ficar ligado; a Central será reiniciada e teus dados preservados.","small muted"));
        const permit=el("button",updateGranted?"Desativar atualização remota":"Permitir atualização pelo portal",updateGranted?"secondary compact":"primary compact");
        permit.type="button";permit.disabled=!updateGranted&&(!d.licensed||!d.remote_update_supported);
        permit.onclick=()=>grantChange("remote_update",!updateGranted,permit,"remote_update");
        if(updateGranted)update.append(el("p",d.portal_permissions?.confirmed===true&&d.portal_permissions.update===true?"Portal confirmou a disponibilidade.":d.portal_permissions?.confirmed===true&&d.portal_permissions.update===false?"Portal recebeu o estado, mas a atualização não está disponível.":"Aguardando confirmação do portal.","small muted"));
        update.append(permit);target.append(update);
        const config=el("div",null,"config-status"),configGranted=d.remote_settings_saved??d.remote_settings;
        config.append(el("strong","Configurações pelo portal"),el("p",configGranted?"Configuração remota autorizada neste computador":"Configuração remota desativada","small"),el("p","Sincroniza as instruções, preferências, memória, agentes e ajustes deste computador com tua conta privada. Não transfere chaves de API, senhas, arquivos nem capturas. Autorizações novas de acesso e segurança permanecem locais.","small muted"));
        const remoteConfig=el("button",configGranted?"Desativar configurações remotas":"Sincronizar configurações com o portal",configGranted?"secondary compact":"primary compact");
        remoteConfig.type="button";remoteConfig.disabled=!configGranted&&!d.licensed;
        remoteConfig.onclick=()=>grantChange("remote_settings",!configGranted,remoteConfig,"remote_settings");
        if(configGranted)config.append(el("p",d.portal_permissions?.confirmed===true&&d.portal_permissions.settings===true?"Portal confirmou a disponibilidade.":d.portal_permissions?.confirmed===true&&d.portal_permissions.settings===false?"Portal recebeu o estado, mas as configurações não estão disponíveis.":"Aguardando confirmação do portal.","small muted"));
        if(configGranted&&d.portal_permissions){
          const p=d.portal_permissions;
          const message={waiting:"Aguardando envio das configurações.",sending:"Enviando configurações ao portal…",confirmed:"Configurações sincronizadas.",rejected:"Portal recusou as configurações. Confira a conexão.",too_large:"Configurações ultrapassam o tamanho permitido.",unavailable:"Sincronização indisponível."}[p.config_state];
          if(message)config.append(el("p",message,"small muted"));
          if(p.config_state==="sending"&&Number.isSafeInteger(p.config_sent_bytes)&&Number.isSafeInteger(p.config_total_bytes)&&p.config_total_bytes>0){
            const progress=el("progress");progress.max=p.config_total_bytes;progress.value=Math.max(0,Math.min(p.config_sent_bytes,p.config_total_bytes));progress.setAttribute("aria-label","Envio das configurações");config.append(progress);
          }
        }
        config.append(remoteConfig);target.append(config);
        }
      }
      const group=el("div",null,"buttonset"),refresh=el("button","Conferir conexão","secondary compact");
      refresh.type="button";group.append(refresh);target.append(group);
      refresh.onclick=async()=>{if(busy)return;busy=true;refresh.disabled=true;try{render(await timedPost("/api/hosted-mobile/settings",{action:"refresh"},30000))}catch(e){addPageError(root,e)}finally{busy=false;refresh.disabled=false}};
      if(manage&&d.enabled){const logout=el("button","Sair desta conta","dangerbutton compact");logout.type="button";group.append(logout);logout.onclick=()=>confirm("Sair desta conta?","O acesso à Paty será bloqueado neste computador até autorizar novamente pelo portal. Os demais computadores e os teus dados são preservados.",async()=>{await timedPost("/api/hosted-mobile/settings",{action:"disable"},30000);lockAccountShell()},"Sair");}
      else if(!d.enabled) {const enter=el("button","Autorizar conta","primary compact");enter.type="button";group.append(enter);enter.onclick=()=>lockAccountShell();}
    }
    hostedRefresh=refreshHosted;await refreshHosted();
  }
  function addPageError(root,error){
    root.querySelector(".form-error")?.remove();
    const el=document.createElement("div");el.className="form-error";el.role="alert";el.textContent=error.message||String(error);
    (root.querySelector(".config-panel")||root).append(el);
  }
  async function renderLocalSecurity(root){
    pageLayout(root,"Login local opcional","Escolhe como abrir a Central neste computador.",'<p role="status">Consultando proteção local...</p>');
    try{
      const state=await api("/api/security/settings");
      if(!root.isConnected)return;
      showLocalSecurity(root,state);
    }catch(error){if(root.isConnected)addPageError(root,error)}
  }
  function showLocalSecurity(root,state){
    const enabled=state.enabled===true, badge=enabled?"Login local ativo":"Aplicativo sem senha";
    const current=enabled?field("Senha atual","current_password","","password",'autocomplete="current-password" required'):"";
    const body='<div class="config-status"><strong>'+badge+'</strong><p>Escolhe se quer exigir um login ao abrir o aplicativo. A conta online ativa continua obrigatória. Esta senha oferece proteção adicional neste computador.</p></div>'+
      '<form id="patyLocalForm"><div class="fieldgrid single">'+current+
      field("Nome de usuário local","username",state.username||"","text",'autocomplete="username" required maxlength="80" minlength="2"')+
      field("Nova senha local","new_password","","password",'autocomplete="new-password" required')+
      field("Repita a senha","confirm_password","","password",'autocomplete="new-password" required')+'</div>'+
      '<div class="buttonset"><button class="primary" type="submit">'+(enabled?"Salvar alteração":"Ativar login local")+'</button>'+
      (enabled?'<button class="secondary" type="button" id="patyLocalLogout">Sair da Central</button><button class="dangerbutton" type="button" id="patyLocalDisable">Desativar login local</button>':"")+'</div></form>'+
      '<p class="small muted mt10">Não existe senha padrão. A senha local não será enviada ao portal.</p><div id="patyLocalConfirm"></div>';
    pageLayout(root,"Login local opcional","Proteção local adicional à conta PatyHub obrigatória.",body);
    const grants=document.createElement("section");grants.className="panel panel-gap";root.append(grants);void renderHosted(grants,true);
    const form=root.querySelector("#patyLocalForm"),confirmBox=root.querySelector("#patyLocalConfirm");
    form.onsubmit=async e=>{
      e.preventDefault();const submit=form.querySelector('button[type="submit"]');if(submit.disabled)return;submit.disabled=true;
      try{
        const fd=new FormData(form),payload={action:enabled?"change":"setup",username:String(fd.get("username")||"").trim(),new_password:String(fd.get("new_password")||""),confirm_password:String(fd.get("confirm_password")||"")};
        if(enabled)payload.current_password=String(fd.get("current_password")||"");
        await post("/api/security/configure",payload,"Login local configurado.");
        if(root.isConnected)await renderLocalSecurity(root);
      }catch(error){if(root.isConnected)addPageError(root,error)}
      finally{submit.disabled=false;for(const input of form.querySelectorAll('input[type="password"]'))input.value=""}
    };
    const disable=root.querySelector("#patyLocalDisable"),logout=root.querySelector("#patyLocalLogout");
    if(disable)disable.onclick=()=>{
      confirmBox.className="config-confirm";
      confirmBox.innerHTML='<h3>Desativar login local</h3><p>A proteção por senha local adicional será desativada. A conta online ativa continua obrigatória. Informe tua senha local para confirmar.</p><form id="patyDisableForm">'+field("Senha atual","current_password","","password",'autocomplete="current-password" required')+'<div class="buttonset"><button class="dangerbutton" type="submit">Confirmar desativação</button><button class="secondary" type="button" id="patyCancelDisable">Voltar</button></div></form>';
      const f=confirmBox.querySelector("form");
      confirmBox.querySelector("#patyCancelDisable").onclick=()=>{confirmBox.replaceChildren();confirmBox.className=""};
      f.onsubmit=async e=>{
        e.preventDefault();const b=f.querySelector('button[type="submit"]');if(b.disabled)return;b.disabled=true;
        try{await post("/api/security/configure",{action:"disable",current_password:String(new FormData(f).get("current_password")||"")},"Login local desativado.");if(root.isConnected)await renderLocalSecurity(root)}
        catch(error){if(root.isConnected)addPageError(root,error)}
        finally{b.disabled=false;const pw=f.querySelector('input[type="password"]');if(pw)pw.value=""}
      };
    };
    if(logout)logout.onclick=()=>{
      confirmBox.className="config-confirm";confirmBox.innerHTML='<h3>Sair da Central</h3><p>Encerrar somente a sessão local? A conta online e as tarefas não serão desconectadas.</p><div class="buttonset"><button class="primary" type="button" id="patyConfirmLogout">Sair</button><button class="secondary" type="button" id="patyCancelLogout">Voltar</button></div>';
      confirmBox.querySelector("#patyCancelLogout").onclick=()=>{confirmBox.replaceChildren();confirmBox.className=""};
      confirmBox.querySelector("#patyConfirmLogout").onclick=async e=>{const b=e.currentTarget;b.disabled=true;try{await post("/api/security/logout",{});location.replace("/login")}catch(error){if(root.isConnected)addPageError(root,error);b.disabled=false}};
    };
  }
  function renderUninstall(root){
    pageLayout(root,"Desinstalar","Gerencie a instalação do PatyHub neste computador.",
      '<div class="config-status"><strong>Remover o aplicativo do Windows</strong><p>Por padrão, conversas, chaves, projetos e dados serão mantidos. No desinstalador, podes escolher iniciar do zero apagando apenas o perfil local. Projetos, arquivos pessoais e backups serão preservados.</p></div>'+
      '<button type="button" class="dangerbutton" id="patyUninstallPrepare">Desinstalar PatyHub</button><div id="patyUninstallConfirm" hidden></div>');
    const button=root.querySelector("#patyUninstallPrepare"),area=root.querySelector("#patyUninstallConfirm");
    button.onclick=()=>{
      area.hidden=false;area.className="config-confirm";button.disabled=true;
      area.innerHTML='<h3>Confirmar abertura do desinstalador</h3><p>O Windows abrirá o desinstalador registrado para tua instalação. Nenhuma remoção ocorre até confirmares na janela do Windows.</p><div class="buttonset"><button class="dangerbutton" type="button" id="patyUninstallExecute">Abrir desinstalador</button><button class="secondary" type="button" id="patyUninstallCancel">Cancelar</button></div>';
      area.querySelector("#patyUninstallCancel").onclick=()=>{area.hidden=true;area.replaceChildren();button.disabled=false};
      area.querySelector("#patyUninstallExecute").onclick=async e=>{
        const b=e.currentTarget;if(b.disabled)return;b.disabled=true;
        try{const result=await post("/api/system/uninstall",{confirmed:true});toast(result.message);if(root.isConnected){area.replaceChildren();area.textContent=result.message;button.disabled=false}}
        catch(error){if(root.isConnected)addPageError(root,error);b.disabled=false}
      };
    };
  }
  async function renderRemote(root){
    pageLayout(root,"Acesso pelo celular","Conexão privada alternativa via Tailscale.",
      '<div class="fieldgrid single"><p>O painel usa Tailscale Serve privado com HTTPS. Instale o Tailscale no computador e no celular e entre nos dois com a mesma conta. Depois, configure e pareie uma vez.</p>'+
      '<div class="buttonset"><a class="secondary" href="https://tailscale.com/download" target="_blank" rel="noreferrer noopener">Baixar Tailscale</a><a class="secondary" href="https://login.tailscale.com/admin/dns" target="_blank" rel="noreferrer noopener">Ativar HTTPS (DNS)</a></div>'+
      '<div id="patyRemoteBody" role="status">Conferindo conexão privada...</div>'+
      '<p class="small muted">Não abra portas do roteador, não use Funnel e não compartilhe o código. O computador e o PatyHub precisam estar em execução; imagens da área de trabalho não são transmitidas; você pode optar por ver prévias somente de páginas públicas do navegador isolado. O controle de tarefas respeita a autonomia configurada no próprio computador.</p>'+
      '<button class="secondary" type="button" id="patyBackAccount">Voltar aos computadores</button></div>');
    root.querySelector("#patyBackAccount").onclick=()=>renderHosted(root);
    const target=document.getElementById("patyRemoteBody");let busy=false;
    const element=(tag,text,cls)=>{const node=document.createElement(tag);if(text)node.textContent=text;if(cls)node.className=cls;return node};
    function render(state){
      if(!target.isConnected)return;target.replaceChildren();
      target.append(element("div",state.ready?"Conexão privada configurada · teste no celular":state.message||"Não configurado","small "+(state.ready?"muted":"")));
      if(state.ready&&state.url){
        const label=element("p","Abra este endereço no celular conectado ao Tailscale.","small muted"),link=element("a",state.url,"small mono");link.href=state.url;link.target="_blank";link.rel="noreferrer noopener";target.append(label,link);
        target.append(element("p","Aparelhos pareados: "+Number(state.paired_devices||0),"small"));
      }else if(state.enabled){target.append(element("p","Pareamento bloqueado até a conexão privada ser confirmada.","small"))}
      if(state.pairing_code){
        target.append(element("p","Código de pareamento (10 minutos, uso único):","small muted"));
        const code=element("input");code.readOnly=true;code.value=state.pairing_code;code.setAttribute("aria-label","Código de pareamento");target.append(code)
      }
      const group=element("div",null,"buttonset"),buttons=[];
      function add(label,action,cls="secondary",confirmText=""){
        const b=element("button",label,cls+" compact");b.type="button";group.append(b);buttons.push(b);
        const run=async()=>{
          if(busy)return;busy=true;buttons.forEach(x=>x.disabled=true);
          try{
            const state=await timedPost("/api/remote/settings",{action,...(["enable","preview_on"].includes(action)?{confirmed:true}:{})},60000);
            if(target.isConnected)render(state);
          }catch(err){if(target.isConnected){target.append(element("div",err.message,"form-error"));buttons.forEach(x=>x.disabled=false)}}
          finally{busy=false}
        };
        b.addEventListener("click",()=>{
          if(busy)return;
          target.querySelector(".remote-confirm")?.remove();
          if(!confirmText){run();return}
          // The local application defines its own 'confirm' modal function;
          // do not replace an open remote-settings modal with a native prompt.
          const box=element("div",null,"remote-confirm");
          box.append(element("p",confirmText,"small"));
          const yes=element("button","Confirmar","primary compact"),no=element("button","Voltar","secondary compact");
          yes.type=no.type="button";
          yes.addEventListener("click",()=>{box.remove();run()});
          no.addEventListener("click",()=>box.remove());
          box.append(yes,no);target.append(box);
        })
      }
      add("Conferir conexão","refresh");
      if(!state.ready&&state.service_available)add("Configurar conexão privada","enable","primary","Permitir que o PatyHub configure o Tailscale Serve privado e mostre um código para o celular? A tela do computador e suas credenciais não serão compartilhadas.");
      if(state.ready){
        add("Gerar novo código","pair","primary");
        if(state.browser_preview_enabled)add("Desativar prévia do navegador","preview_off","secondary");
        else add("Autorizar prévia do navegador","preview_on","secondary","Compartilhar com o celular pareado imagens temporárias só de páginas públicas abertas pelo navegador isolado durante tarefas do operador? Campos, mídias e páginas potencialmente sensíveis são omitidos; não é transtarefa da tela do Windows.");
      }
      if(state.paired_devices)add("Revogar aparelhos","revoke","dangerbutton","Revogar todos os aparelhos pareados?");
      if(state.enabled)add("Desativar acesso","disable","dangerbutton","Desativar o acesso do celular e revogar todas as sessões?");
      target.append(group);
      if(!state.ready&&state.connected&&state.serve_command){
        target.append(element("p","Se o Windows exigir permissões de administrador, habilite HTTPS no Tailscale e execute apenas este comando no Terminal de Administrador. Depois, confira a conexão e configure novamente.","small muted"),element("code",state.serve_command,"small mono"));
      }
    }
    try{const state=await api("/api/remote/settings");if(target.isConnected)render(state)}catch(err){if(target.isConnected)target.textContent=err.message}
  }
})();
