"use strict";
(() => {
 const shell = document.getElementById("portal-shell");
 if (!shell) return;
 document.documentElement.classList.add("js-sidebar");
 const desktop = shell.querySelector(".desktop-toggle"), mobile = shell.querySelector(".mobile-toggle");
 const groups = [...shell.querySelectorAll(".sidebar-group")];
 function singleOpen(group) {
   if (!group.open) return;
   for (const other of groups) if (other !== group && other.open) other.open = false;
 }
 const initial = groups.find(g => g.open);
 if (initial) singleOpen(initial);
 for (const group of groups) group.addEventListener("toggle", () => singleOpen(group));
 let collapsed = false;
 try { collapsed = localStorage.getItem("patyhub.sidebar.collapsed") === "1"; } catch {}
 function desktopState() {
   shell.classList.toggle("sidebar-collapsed", collapsed);
   if (!desktop) return;
   desktop.setAttribute("aria-expanded", String(!collapsed));
   desktop.setAttribute("aria-label", collapsed ? "Expandir menu" : "Recolher menu");
   desktop.title = collapsed ? "Expandir menu" : "Recolher menu";
 }
 desktopState();
 desktop?.addEventListener("click", () => {
   collapsed = !collapsed;
   desktopState();
   try { localStorage.setItem("patyhub.sidebar.collapsed", collapsed ? "1" : "0"); } catch {}
 });
 mobile?.addEventListener("click", () => {
   const open = shell.classList.toggle("mobile-menu-open");
   mobile.setAttribute("aria-expanded", String(open));
 });
 const select = shell.querySelector("#active-computer");
 if (select && select.form) select.addEventListener("change", () => select.form.requestSubmit());
})();
document.querySelectorAll(".account-dropdown").forEach(menu => {
 document.addEventListener("click", event => { if (menu.open && !menu.contains(event.target)) menu.open = false; });
 document.addEventListener("keydown", event => {
   if (event.key === "Escape" && menu.open) {
     menu.open = false;
     menu.querySelector("summary")?.focus();
   }
 });
});
document.querySelectorAll(".photo-picker input[type=file]").forEach(input => {
 input.addEventListener("change", () => {
   if (!input.files?.length) return;
   input.form.requestSubmit();
 });
});
