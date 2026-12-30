"use strict";
(() => {
  const id="patyRemoteSettingsButton";
  window.PatyRemoteSettings={
    open:openHosted,
    panel:()=>'<div class="panel panel-gap"><h2>Acesso pelo celular</h2><p class="small muted">Acompanhe missões, resultados e envie novas tarefas por uma conexão privada, mesmo fora de casa. Controle revogável, sem expor a Central na Internet.</p><br><button class="secondary" type="button" id="'+id+'">Configurar painel móvel</button></div>'
  };
  document.addEventListener("click",e=>{
    if(e.target.closest("#"+id)){
      e.preventDefault();openHosted();
    }
  });
  async function openHosted(){
    modalOpen("Acesso pelo celular",
      '<div class="fieldgrid single"><p>Use teu próprio servidor HTTPS para enviar tarefas e acompanhar resultados de qualquer lugar. O computador precisa estar ligado e com a Central aberta.</p>'+
      '<label for="patyHostedOrigin">Servidor próprio</label><input id="patyHostedOrigin" type="url" value="https://patyhub.digital.log.br" autocomplete="off">'+
      '<label for="patyHostedSetup">Chave privada de instalação (somente na primeira conexão)</label><input id="patyHostedSetup" type="password" autocomplete="off">'+
      '<div id="patyHostedBody" role="status">Conferindo configuração...</div>'+
      '<p class="small muted">O servidor recebe as tarefas enviadas pelo celular e seus resultados. As permissões locais continuam valendo. Não envia a tela, senhas, conversas anteriores ou arquivos pessoais.</p>'+
      '<button type="button" class="secondary" id="patyLegacyMobile">Outra opção: conexão Tailscale</button></div>',null,"","SERVIDOR PRÓPRIO");
    const target=document.getElementById("patyHostedBody"), origin=document.getElementById("patyHostedOrigin"), key=document.getElementById("patyHostedSetup");
    if(!target)return;
    document.getElementById("patyLegacyMobile").onclick=()=>openRemote();
    let busy=false;
    function render(d){
      if(!target.isConnected)return;target.replaceChildren();
      const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text)n.textContent=text;if(cls)n.className=cls;return n};
      target.append(el("p",d.message||"Não configurado",d.connected?"small muted":"small"));
      if(d.origin)origin.value=d.origin;
      if(d.enabled){const link=el("a","Abrir painel móvel no servidor","small");link.href=d.origin;link.target="_blank";link.rel="noreferrer noopener";target.append(link)}
      if(d.pairing_code){target.append(el("p","Código para digitar no celular (10 minutos; uso único):","small"));const c=el("input");c.value=d.pairing_code;c.readOnly=true;c.setAttribute("aria-label","Código de pareamento");target.append(c)}
      const group=el("div",null,"buttonset");target.append(group);
      const add=(label,action,confirmation,cls="secondary")=>{
        const b=el("button",label,cls+" compact");b.type="button";group.append(b);
        const run=async()=>{
          if(busy)return;busy=true;b.disabled=true;target.querySelectorAll(".form-error").forEach(x=>x.remove());
          try{const payload={action};if(action==="enable"){payload.origin=origin.value;payload.setup_key=key.value;payload.confirmed=true}
            const state=await timedPost("/api/hosted-mobile/settings",payload,30000);key.value="";render(state)}
          catch(err){target.append(el("div",err.message,"form-error"));b.disabled=false}
          finally{busy=false}
        };
        b.onclick=()=>{if(!confirmation){run();return}target.querySelector(".remote-confirm")?.remove();
          const box=el("div",null,"remote-confirm");box.append(el("p",confirmation,"small"));
          const yes=el("button","Confirmar","primary compact"),no=el("button","Voltar","secondary compact");yes.type=no.type="button";
          yes.onclick=()=>{box.remove();run()};no.onclick=()=>box.remove();box.append(yes,no);target.append(box)};
      };
      add("Conferir","refresh");if(!d.enabled)add("Conectar servidor","enable","Autorizar o envio de tarefas e resultados ao servidor HTTPS indicado, sujeito às permissões locais?","primary");
      else{add("Gerar código","pair",null,"primary");add("Revogar celular","revoke","Encerrar a sessão e descartar tarefas ainda não entregues?");add("Desativar","disable","Desativar agora o acesso pelo servidor próprio?","dangerbutton")}
    }
    try{render(await api("/api/hosted-mobile/settings"))}catch(err){target.textContent=err.message}
  }
  async function openRemote(){
    modalOpen("Acesso pelo celular",
      '<div class="fieldgrid single"><p>O painel usa Tailscale Serve privado com HTTPS. Instale o Tailscale no computador e no celular e entre nos dois com a mesma conta. Depois, configure e pareie uma vez.</p>'+
      '<div class="buttonset"><a class="secondary" href="https://tailscale.com/download" target="_blank" rel="noreferrer noopener">Baixar Tailscale</a><a class="secondary" href="https://login.tailscale.com/admin/dns" target="_blank" rel="noreferrer noopener">Ativar HTTPS (DNS)</a></div>'+
      '<div id="patyRemoteBody" role="status">Conferindo conexão privada...</div>'+
      '<p class="small muted">Não abra portas do roteador, não use Funnel e não compartilhe o código. O computador e o PatyHub precisam estar em execução; imagens da área de trabalho não são transmitidas; você pode optar por ver prévias somente de páginas públicas do navegador isolado. O controle de missões respeita a autonomia configurada no próprio computador.</p>'+
      '</div>',null,"","CONEXÃO PRIVADA");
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
        else add("Autorizar prévia do navegador","preview_on","secondary","Compartilhar com o celular pareado imagens temporárias só de páginas públicas abertas pelo navegador isolado durante tarefas do operador? Campos, mídias e páginas potencialmente sensíveis são omitidos; não é transmissão da tela do Windows.");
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
