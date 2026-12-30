"use strict";
(() => {
  const $=id=>document.getElementById(id),nonce=document.querySelector('meta[name="paty-login-nonce"]').content;
  let busy=false;
  $("loginForm").addEventListener("submit",async event=>{
    event.preventDefault();if(busy)return;busy=true;
    const button=$("submit"),msg=$("message"),password=$("password"),username=$("username");
    button.disabled=true;msg.classList.remove("error");msg.textContent="Verificando…";
    try{
      const response=await fetch("/api/security/login",{method:"POST",headers:{"Accept":"application/json","Content-Type":"application/json","X-Paty-Login":nonce},credentials:"same-origin",cache:"no-store",body:JSON.stringify({username:username.value.trim(),password:password.value})});
      const data=await response.json();
      if(data.account_required===true){password.value="";location.replace("/access");return;}
      if(!response.ok||data.ok!==true)throw Error(data.error||"Não foi possível entrar.");
      password.value="";
      location.replace("/");
    }catch(err){
      password.value="";msg.textContent=err.message||"Falha de conexão com a Central.";msg.classList.add("error");password.focus();
    }finally{button.disabled=false;busy=false;}
  });
})();
