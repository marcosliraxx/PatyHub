"""UI integration: real DOM parsing/events using optional Linkedom, no live Windows claims.

For development: install linkedom into a temporary npm prefix and set NODE_PATH
to its node_modules. The deployed Windows application needs no npm dependency.
"""
import os
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=r"""
const fs=require("fs"),vm=require("vm"),assert=require("assert");
const {parseHTML}=require("linkedom");
const {window,document}=parseHTML(fs.readFileSync("web/index.html","utf8"));
// Linkedom implements the select.value getter, but not the standard browser
// setter. Install only this missing DOM operation for the browser-equivalent test.
const selectProto=Object.getPrototypeOf(document.createElement("select"));
const selectValue=Object.getOwnPropertyDescriptor(selectProto,"value");
if(!selectValue.set)Object.defineProperty(selectProto,"value",{configurable:true,get:selectValue.get,set(value){const chosen=[...this.querySelectorAll("option")].find(o=>o.value===value);if(chosen)chosen.selected=true}});

let calls=[],security={enabled:false,username:""},hosted={mode:"account",enabled:false,connected:false,account_verified:false,message:"Computador não conectado."},uninstalled=0;
const savedGroups=[];const intervals=[];
const storage={getItem:()=>JSON.stringify(["central","work","projects"]),setItem:(key,val)=>savedGroups.push(JSON.parse(val))};
window.PatyHubWorkspace={initial:"overview",quickLinks:()=>[],isPage:()=>false,deactivate:()=>{}};
window.patyAutonomy={deactivate:()=>{}};
const delay=()=>new Promise(r=>setImmediate(r));
class DomFormData {
 constructor(form){this.values=new Map([...form.querySelectorAll("[name]")].map(n=>[n.getAttribute("name"),n.value]));}
 get(n){return this.values.get(n)}
}
const context=vm.createContext({window,document,console,localStorage:storage,navigator:{},location:{search:"",pathname:"/",replace:x=>calls.push(["redirect",x])},history:{},AbortController,FormData:DomFormData,URLSearchParams,
 setTimeout:()=>0,clearTimeout:()=>{},setInterval:(fn,ms)=>intervals.push([fn,ms]),clearInterval:()=>{},fetch:async(path,opts)=>{
 const body=opts.body?JSON.parse(opts.body):null;calls.push([path,body]);
 let data={ok:true};
 if(path==="/api/hosted-mobile/settings"){
   if(body?.action==="enable")hosted={mode:"account",enabled:true,connected:true,account_verified:true,account:{name:"Cliente Teste",email:"teste@example.org",avatar:"data:image/jpeg;base64,/9j/2Q=="}};
   if(body?.action==="remote_update"){hosted.remote_update_saved=body.enabled;hosted.remote_update=body.enabled;hosted.portal_permissions={confirmed:false,update:null,settings:null};}
   if(body?.action==="remote_settings"){hosted.remote_settings_saved=body.enabled;hosted.remote_settings=body.enabled;hosted.portal_permissions={confirmed:false,update:null,settings:null,config_state:"waiting"};}
   data={ok:true,...hosted};
 }
 if(path==="/api/security/settings")data={ok:true,...security};
 if(path==="/api/security/configure"){security={enabled:body.action!=="disable",username:body.username||security.username};data={ok:true,...security}}
 if(path==="/api/system/uninstall"){uninstalled++;data={ok:true,message:"Desinstalador aberto."}}
 if(path==="/api/branding")data={ok:true,name:"PatyHub",version:"default"};
 if(path==="/api/state")data={ok:true,agents:[],providers:[],catalogue:[],missions:[],chats:[],settings:{},platform:{},assistant_profile:{}};
 return {ok:true,status:200,json:async()=>data};
}});
for(const file of ["web/app.js","web/remote-settings.js"])vm.runInContext(fs.readFileSync(file,"utf8"),context,{filename:file});
const click=async el=>{assert(el,"missing click target");el.dispatchEvent(new window.Event("click",{bubbles:true,cancelable:true}));await delay();await delay()};
const select=s=>document.querySelector(s);
(async()=>{
 await delay();await delay();
 const groups=()=>[...document.querySelectorAll('.nav-section-toggle[aria-expanded="true"]')].map(el=>el.dataset.id);
 assert.deepEqual(groups(),["central"]);
 const quick=select("#quickMission");
 assert.equal(quick.textContent,"");assert.equal(quick.getAttribute("aria-label"),"Nova missão");assert.equal(quick.dataset.action,"mission-new");
 vm.runInContext('page="chat";renderNav()',context);
 assert.equal(quick.textContent,"");assert.equal(quick.getAttribute("aria-label"),"Nova conversa");assert.equal(quick.dataset.action,"chat-new");
 vm.runInContext('page="overview";renderNav()',context);
 assert(!select(".topbar #health"));assert(select("footer #health"));assert.equal(select("#connection").textContent,"Central local conectada");
 vm.runInContext("setOnline(false)",context);assert(select("#health").classList.contains("offline"));assert.equal(select("#connection").textContent,"Central local sem conexão");
 vm.runInContext("setOnline(true)",context);
 await click(select('[data-action="nav-group"][data-id="config"]'));
 assert.deepEqual(groups(),["config"]);
 await click(select('[data-action="nav-group"][data-id="work"]'));assert.deepEqual(groups(),["work"]);
 await click(select('[data-action="nav-group"][data-id="work"]'));assert.deepEqual(groups(),[]);
 assert(savedGroups.every(ids=>ids.length<=1));
 assert(!select("#navigation").textContent.includes("Conta PatyHub"));
 assert(select("#accountMenu").hidden);
 await click(select("#accountChip"));assert(!select("#accountMenu").hidden);assert.equal(select("#accountChip").getAttribute("aria-expanded"),"true");
 assert.equal(select("#accountMenu").querySelectorAll("a").length,0);assert.equal(select("#accountMenu").querySelectorAll("#assistantSettings").length,1);assert(select("#nativeWindowMenu").hidden);assert(select("#assistantSettings"));
 await click(select("#breadcrumb"));assert(select("#accountMenu").hidden);
 await click(select("#accountChip"));await click(select('#accountMenu [data-page="control"]'));
 assert(select("#accountMenu").hidden);assert.equal(select("#drawerTitle").textContent,"Configurações");assert(!select("#drawerBackdrop").hidden);
 await click(select("#drawerBackdrop"));assert(select("#assistantDrawer").hidden);
 vm.runInContext('navigate("remote-open")',context);await delay();await delay();
 assert.equal(select("#patyConfigPage h1").textContent,"Celular e computadores");
 assert(!select("#patyHostedCode"));assert(!select("#patyHostedSetup"));assert(!select("#modal").hasAttribute("open"));
 assert(select("#patyCopyMobile"));
 hosted={mode:"account",enabled:true,connected:true,licensed:true,remote_update_supported:true,account_verified:true,device_name:"Mesa",account:{name:"Cliente Teste",email:"teste@example.org",avatar:"data:image/jpeg;base64,/9j/2Q=="}};
 const verify=[...select("#patyHostedBody").querySelectorAll("button")].find(x=>x.textContent==="Conferir conexão");
 assert(verify);await click(verify);
 assert(calls.some(([p,b])=>p==="/api/hosted-mobile/settings"&&b?.action==="refresh"));
 assert(!calls.some(([p,b])=>p==="/api/hosted-mobile/settings"&&b?.action==="enable"));
 assert(select("#patyHostedBody").textContent.includes("teste@example.org"));
 const byText=text=>[...select("#patyHostedBody").querySelectorAll("button")].find(x=>x.textContent===text);
 await click(byText("Permitir atualização pelo portal"));
 assert(calls.some(([p,b])=>p==="/api/hosted-mobile/settings"&&b?.action==="remote_update"&&b.enabled===true&&b.confirmed===true));
 assert(select("#patyHostedBody").textContent.includes("Aguardando confirmação do portal."));
 await click(byText("Sincronizar configurações com o portal"));
 assert(calls.some(([p,b])=>p==="/api/hosted-mobile/settings"&&b?.action==="remote_settings"&&b.enabled===true&&b.confirmed===true));
 hosted.portal_permissions={confirmed:true,update:true,settings:true,config_state:"confirmed"};
 // Invoke the actual page polling callback alongside other 3s intervals.
 for(const [fn,ms] of intervals.filter(([,ms])=>ms===3000)){await fn();await delay()}
 assert(select("#patyHostedBody").textContent.includes("Portal confirmou a disponibilidade."));
 assert(select("#patyHostedBody").textContent.includes("Configurações sincronizadas."));
 hosted.remote_update=false;hosted.portal_permissions={confirmed:false,update:null,settings:null,config_state:"unavailable"};
 for(const [fn,ms] of intervals.filter(([,ms])=>ms===3000)){await fn();await delay()}
 assert(byText("Desativar atualização remota"),"local saved grant remains revocable even if current portal availability is false");

 assert.equal(select("#accountAvatar").getAttribute("src"),"data:image/jpeg;base64,/9j/2Q==");
 assert(!select("#accountAvatar").hidden);assert(select("#accountInitials").hidden);
 assert.equal(select("#accountChipName").textContent,"Cliente Teste");
 const refreshChip=intervals.find(([,ms])=>ms===5000)[0];
 hosted.account.avatar="https://evil.example/pixel.jpg";
 await refreshChip();assert(select("#accountAvatar").hidden);assert(!select("#accountAvatar").hasAttribute("src"));
 assert.equal(select("#accountInitials").textContent,"CT");
 hosted.account.avatar="data:image/svg+xml;base64,AAAA";
 await refreshChip();assert(!select("#accountAvatar").hasAttribute("src"));
 hosted.account.avatar="data:image/jpeg;base64,"+"AAAA".repeat(50000);
 await refreshChip();assert(!select("#accountAvatar").hasAttribute("src"));
 hosted.account.avatar="data:image/jpeg;base64,/9j/2Q==";hosted.account_verified=false;
 await refreshChip();assert(!select("#accountAvatar").hasAttribute("src"));assert.equal(select("#accountChipName").textContent,"Minha conta");
 assert(!select("#accountChipStatus").textContent.includes("teste@example.org"));
 await click(select('[data-action="security-open"]'));
 assert.equal(select("#patyConfigPage h1").textContent,"Login local opcional");
 const form=select("#patyLocalForm");
 assert(form);form.querySelector('[name="username"]').value="test";
 form.querySelector('[name="new_password"]').value="abc";form.querySelector('[name="confirm_password"]').value="abc";
 form.dispatchEvent(new window.Event("submit",{bubbles:true,cancelable:true}));await delay();await delay();
 assert(calls.some(([path,body])=>path==="/api/security/configure"&&body.action==="setup"));
 assert(select("#patyLocalDisable"));
 await click(select("#patyLocalDisable"));
 assert(select("#patyDisableForm"));select("#patyDisableForm input").value="abc";
 select("#patyDisableForm").dispatchEvent(new window.Event("submit",{bubbles:true,cancelable:true}));await delay();await delay();
 assert(calls.some(([path,body])=>path==="/api/security/configure"&&body.action==="disable"));
 await click(select('[data-action="uninstall-open"]'));
 assert.equal(select("#patyConfigPage h1").textContent,"Desinstalar");assert.equal(uninstalled,0);
 await click(select("#patyUninstallPrepare"));assert.equal(uninstalled,0);
 await click(select("#patyUninstallCancel"));assert.equal(uninstalled,0);
 await click(select("#patyUninstallPrepare"));await click(select("#patyUninstallExecute"));assert.equal(uninstalled,1);
 assert(calls.some(([path,body])=>path==="/api/system/uninstall"&&body.confirmed===true));
 assert(select("#patyConfigPage").textContent.includes("Desinstalador aberto."));
 console.log("Actual DOM navigation, account draft, local login enable/disable, uninstall confirmation passed.");
})().catch(e=>{console.error(e);process.exitCode=1});
"""

class ConfigPageDOMTests(unittest.TestCase):
    def test_native_page_contract(self):
        app=(ROOT/"web/app.js").read_text()
        config=(ROOT/"web/remote-settings.js").read_text()
        css=(ROOT/"web/style.css").read_text()
        self.assertIn('config.mount(drawerTarget(),page)',app)
        self.assertIn('data-action="security-open"',config)
        self.assertIn('const configPages=new Set(["remote-open","security-open","uninstall-open"])',config)
        self.assertNotIn("modalOpen(",config)
        self.assertIn("dialog::backdrop{background:rgba(21,54,79,.28)",css)
        self.assertIn("a{color:var(--accent2);text-decoration:none}",css)

    def test_actual_dom_clicks(self):
        node=shutil.which("node")
        if not node:self.skipTest("DOM integration needs Node")
        probe=subprocess.run([node,"-e","require.resolve('linkedom')"],capture_output=True)
        if probe.returncode:self.skipTest("Optional Linkedom test dependency not installed")
        result=subprocess.run([node,"-e",SCRIPT],cwd=ROOT,capture_output=True,text=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
