"use strict";
(() => {
 const shell = document.getElementById("portal-shell");
 if (!shell) return;
 document.documentElement.classList.add("js-sidebar");
 const desktop = shell.querySelector(".desktop-toggle"), mobile = shell.querySelector(".mobile-toggle");
 let collapsed=false;
 try { collapsed = localStorage.getItem("patyhub.sidebar.collapsed")==="1"; } catch {}
 function desktopState() {
   shell.classList.toggle("sidebar-collapsed",collapsed);
   desktop.setAttribute("aria-expanded",String(!collapsed));
   desktop.setAttribute("aria-label",collapsed?"Expandir menu":"Recolher menu");
   desktop.title=collapsed?"Expandir menu":"Recolher menu";
 }
 desktopState();
 desktop.addEventListener("click",()=>{
   collapsed=!collapsed;
   if(collapsed) shell.querySelectorAll(".sidebar-group").forEach(g=>g.open=true);
   desktopState();
   try { localStorage.setItem("patyhub.sidebar.collapsed",collapsed?"1":"0"); } catch {}
 });
 mobile.addEventListener("click",()=>{
   const open=shell.classList.toggle("mobile-menu-open");
   mobile.setAttribute("aria-expanded",String(open));
 });
})();
document.querySelectorAll(".photo-picker input[type=file]").forEach(input=>{
 input.addEventListener("change",()=>{
   if(!input.files?.length) return;
   input.form.requestSubmit();
 });
});
