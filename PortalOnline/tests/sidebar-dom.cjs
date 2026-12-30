"use strict";
// DOM-level checks for navigation and live status against rendered PHP pages.
// Run with NODE_PATH pointed to a linkedom installation and PHP_BIN if needed.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { parseHTML } = require("linkedom");
const dir = path.resolve(__dirname, "../public");
const render = name => execFileSync(process.env.PHP_BIN || "php", ["-n",path.join(__dirname,"device-selection-fixture.php"), name, "page"], {encoding:"utf8"});
const { document, window, DOMParser, Event } = parseHTML(render("owned"));
Object.defineProperty(document,"hidden",{value:false});
Object.defineProperty(document,"activeElement",{value:document.body,writable:true});
function detail(el) {
  Object.defineProperty(el,"open",{get(){return this.hasAttribute("open")},set(value){if(value)this.setAttribute("open","");else this.removeAttribute("open");}});
  return el;
}
const groups = [...document.querySelectorAll(".sidebar-group")].map(detail);
const menu = detail(document.querySelector(".account-dropdown"));
const select = document.querySelector("#active-computer");
let submitted = 0;
const form = select.closest("form");
Object.defineProperty(select,"form",{value:form});
form.requestSubmit = () => submitted++;
let refresh;
window.setInterval = fn => { refresh = fn; };
let response = render("owned"), fetched;
const sandbox = {
  document,window,DOMParser,Date,console,
  location:{pathname:"/",search:"?view=operation&device=101"},
  localStorage:{getItem:()=>null,setItem:()=>{}},
  fetch:async url => {fetched=url;return {ok:true,text:async()=>response};}
};
vm.runInNewContext(fs.readFileSync(path.join(dir,"sidebar.js"),"utf8"),sandbox);
assert(groups[0].open && !groups[1].open);
groups[1].open=true; groups[1].dispatchEvent(new Event("toggle"));
assert(!groups[0].open && groups[1].open);
groups[0].open=true; groups[0].dispatchEvent(new Event("toggle"));
assert(groups[0].open && !groups[1].open);
document.querySelector(".desktop-toggle").dispatchEvent(new Event("click"));
assert(groups[0].open && !groups[1].open);
document.querySelector(".mobile-toggle").dispatchEvent(new Event("click"));
assert(document.getElementById("portal-shell").classList.contains("mobile-menu-open"));
select.dispatchEvent(new Event("change",{bubbles:true}));
assert.equal(submitted,1);
menu.open=true;
document.body.dispatchEvent(new Event("click",{bubbles:true}));
assert(!menu.open);
vm.runInNewContext(fs.readFileSync(path.join(dir,"portal-live.js"),"utf8"),sandbox);
const draft=document.querySelector('textarea[name="objective"]');
document.querySelector('[name="kind"] option').setAttribute("selected","");
draft.value="Rascunho";
draft.dispatchEvent(new Event("input",{bubbles:true}));
assert.equal(draft.closest("[data-live-panel]").dataset.dirty,"1");
(async()=>{
  await refresh();
  assert.equal(fetched,"/?view=operation&device=101");
  assert.equal(document.querySelector('textarea[name="objective"]').value,"Rascunho");
  assert.match(document.querySelector("[data-live-status]").textContent,/Atualizado/);
  response=render("foreign");
  await refresh();
  assert.equal(document.querySelector('textarea[name="objective"]').value,"Rascunho");
  assert(document.querySelector('[data-live-panel="composer"] button[type="submit"]').disabled);
  assert.equal(document.querySelector(".connection-dot").getAttribute("aria-label"),"Nenhum computador selecionado");
  assert.match(document.querySelector("[data-live-status]").textContent,/não está mais disponível/);
  console.log("PASS: accordion, selector, avatar, polling, draft preservation and stale destination");
})().catch(e=>{console.error(e);process.exitCode=1});
