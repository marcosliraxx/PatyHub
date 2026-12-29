"use strict";
(() => {
  const $=id=>document.getElementById(id),token=document.querySelector('meta[name="paty-token"]').content;
  let enabled=false,busy=false;
  function message(text,error=false){const msg=$("message");msg.textContent=text;msg.classList.toggle("error",error)}
  async function api(path,body){
    const options={method:body===undefined?"GET":"POST",headers:{"Accept":"application/json","X-Paty-Token":token},credentials:"same-origin",cache:"no-store"};
    if(body!==undefined){options.headers["Content-Type"]="application/json";options.body=JSON.stringify(body)}
    const response=await fetch(path,options),data=await response.json();
    if(response.status===401&&data.login_required){location.replace("/login");throw Error("Entre novamente na Central.")}
    if(!response.ok||data.ok!==true)throw Error(data.error||"Solicitação não concluída.");
    return data;
  }
  function clear(){for(const id of ["current","newPassword","repeatPassword","disablePassword"])$(id).value="";}
  function render(data){
    enabled=data.enabled===true;
    $("badge").textContent=enabled?"Login ativo":"Login desativado";
    $("heading").textContent=enabled?"Alterar usuário ou senha":"Ativar login opcional";
    $("securityForm").hidden=false;$("currentWrap").hidden=!enabled;$("current").required=enabled;
    $("username").value=data.username||"";
    $("save").textContent=enabled?"Salvar alteração":"Ativar login";
    $("enabledControls").hidden=!enabled;$("disablePanel").hidden=true;clear();
  }
  function setBusy(value){
    busy=value;for(const id of ["save","logout","disable","confirmDisable","cancelDisable"])$(id).disabled=value;
  }
  $("securityForm").addEventListener("submit",async event=>{
    event.preventDefault();if(busy)return;setBusy(true);
    const data={action:enabled?"change":"setup",username:$("username").value.trim(),new_password:$("newPassword").value,confirm_password:$("repeatPassword").value};
    if(enabled)data.current_password=$("current").value;
    try{
      const result=await api("/api/security/configure",data);render(result);
      message("Configuração salva. A sessão neste aparelho permanece autenticada.");
    }catch(err){clear();message(err.message,true)}
    finally{setBusy(false)}
  });
  $("disable").addEventListener("click",()=>{$("disablePanel").hidden=false;$("disablePassword").focus()});
  $("cancelDisable").addEventListener("click",()=>{$("disablePanel").hidden=true;$("disablePassword").value="";});
  $("confirmDisable").addEventListener("click",async()=>{
    if(busy)return;setBusy(true);
    try{render(await api("/api/security/configure",{action:"disable",current_password:$("disablePassword").value}));message("Login desativado.")}
    catch(err){$("disablePassword").value="";message(err.message,true)}
    finally{setBusy(false)}
  });
  $("logout").addEventListener("click",async()=>{
    if(busy)return;setBusy(true);
    try{await api("/api/security/logout",{});location.replace("/login")}
    catch(err){message(err.message,true);setBusy(false)}
  });
  api("/api/security/settings").then(render).catch(err=>message(err.message,true));
})();
