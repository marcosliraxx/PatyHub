"use strict";
(() => {
 const shell = document.getElementById("portal-shell");
 if (!shell) return;
 document.documentElement.classList.add("js-sidebar");
 // The neural console has no old sidebar, but its selector still uses
 // this delegated listener so replacements during polling work normally.
 shell.addEventListener("change", event => {
   const select = event.target;
   if (select?.id === "active-computer" && select.form) select.form.requestSubmit();
 });
 const desktop = shell.querySelector(".desktop-toggle"), mobile = shell.querySelector(".mobile-toggle");
 if (!desktop && !mobile) return;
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

(() => {
 const search = document.querySelector("#device-search");
 const filter = document.querySelector("#device-filter");
 if (!search || !filter) return;
 const form = search.closest("form");
 const norm = value => String(value ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase("pt-BR").trim();
 function applyFilter() {
   const list = document.querySelector("[data-computer-list]");
   if (!list) return;
   const cards = [...list.querySelectorAll("[data-device-card]")];
   const term = norm(search.value);
   const selected = filter.value;
   let visible = 0;
   for (const card of cards) {
     const online = card.dataset.online === "1", paused = card.dataset.paused === "1", authorized = card.dataset.authorized === "1";
     const matches = selected === "online" ? online : selected === "offline" ? !online :
                     selected === "paused" ? paused : selected === "authorized" ? authorized :
                     selected === "unauthorized" ? !authorized : true;
     card.hidden = !matches || (term !== "" && !norm(card.dataset.deviceName).includes(term));
     if (!card.hidden) visible++;
   }
   const count = list.querySelector("[data-device-result-count]");
   if (count) count.textContent = visible + " de " + cards.length + " computadores";
   const empty = list.querySelector("[data-empty-device-filter]");
   if (empty) empty.hidden = visible > 0;
 }
 search.addEventListener("input", applyFilter);
 filter.addEventListener("change", applyFilter);
 form?.addEventListener("submit", event => { event.preventDefault(); applyFilter(); });
 document.addEventListener("portal:live-updated", applyFilter);
 applyFilter();
})();
