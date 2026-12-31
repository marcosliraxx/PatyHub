"""Regression: the queue is a native shell page with a single mounted panel."""
from pathlib import Path
import shutil
import subprocess
import unittest

WEB=Path(__file__).resolve().parents[1]/"web"

class AutonomyShellTest(unittest.TestCase):
    def test_page_route_css_and_no_dialog(self):
        app=(WEB/"app.js").read_text(encoding="utf-8")
        queue=(WEB/"autonomy.js").read_text(encoding="utf-8")
        css=(WEB/"workflows.css").read_text(encoding="utf-8")
        index=(WEB/"index.html").read_text(encoding="utf-8")
        self.assertIn('autonomy:"Fila"',app)
        self.assertIn('["autonomy","activity"]',app)
        self.assertIn('autonomy.mount(drawerTarget())',app)
        self.assertIn('autonomy?.deactivate()',app)
        self.assertIn('case "autonomy-open":navigate("autonomy")',app)
        self.assertIn('case "autonomy-new":window.patyAutonomy.focusTask()',app)
        self.assertNotIn('showModal()',queue)
        self.assertNotIn('document.body.append',queue)
        self.assertNotIn('patyAutonomyDialog',css)
        self.assertNotIn('100dvh',css)
        self.assertIn('background:var(--panel)',css)
        self.assertIn('minmax(0,1fr)',css)
        self.assertIn('href="/workflows.css"',index)
        self.assertEqual(index,(WEB/"memory.html").read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("node"),"Node not installed")
    def test_real_mount_navigation_poll_and_controls(self):
        # Execute the actual render/navigate functions and queue module together.
        # DOM double tests mounting/unmounting and request lifecycle; no claim
        # about browser pixel geometry or user's installed Windows profile.
        code=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const app=fs.readFileSync(process.argv[1],"utf8"), queue=fs.readFileSync(process.argv[2],"utf8");
let focused=null;
class Node {
 constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.dataset={};this.attributes={};this.listeners={};this.parentNode=null;this.value='';this.textContent='';this.hidden=false;this.className='';this.scrollTop=0;this.classList={toggle:()=>{},remove:()=>{}};}
 get isConnected(){return this===root||Boolean(this.parentNode?.isConnected)}
 append(...nodes){for(const n of nodes){n.remove();this.children.push(n);n.parentNode=this}}
 replaceChildren(...nodes){for(const n of this.children)n.parentNode=null;this.children=[];this.append(...nodes)}
 remove(){if(this.parentNode){this.parentNode.children=this.parentNode.children.filter(x=>x!==this);this.parentNode=null}}
 setAttribute(k,v){this.attributes[k]=String(v)}
 addEventListener(k,f){this.listeners[k]=f}
 querySelectorAll(s){let all=[];for(const n of this.children){if(s==='[data-workflow-tab]'&&n.dataset.workflowTab)all.push(n);if(s==='details[open]'&&n.tagName==='DETAILS'&&n.open)all.push(n);if(s==='link[href="/workflows.css"]'&&n.tagName==='LINK'&&n.href==='/workflows.css')all.push(n);all.push(...n.querySelectorAll(s))}return all}
 querySelector(s){return this.querySelectorAll(s)[0]||null}
 focus(){focused=this}
 scrollIntoView(){}
 set innerHTML(v){this.replaceChildren();this.html=v}
 get innerHTML(){return this.html||''}
}
const root=new Node('html'),head=new Node('head'),body=new Node('body'),shell=new Node('div'),target=new Node('main'),drawer=new Node('section'),drawerContent=new Node('div');
root.append(head,body);body.append(shell);shell.append(target,drawer);drawer.append(drawerContent);
const document={head,body,hidden:false,createElement:t=>new Node(t),querySelector:s=>root.querySelector(s),activeElement:null};
let ids=new Set(),seq=0,requests=[],navPages=[],deactivated=0,mounts=0;
const api=async(path,method,payload)=>{
 requests.push(path);
 if(path==='/api/autonomy')return {policy:{enabled:true,can_dispatch:true,desktop_available:true},jobs:[],counts:{queued:0},scheduled:0};
 if(path==='/api/autonomy/workflows')return {templates:[],runs:[]};
 if(path==='/api/autonomy/configuration')return {policy:{enabled:true},providers:[],workstation:{},computer:{}};
 throw Error(path);
};
let c={document,window:{PatyHubWorkspace:{isPage:()=>false,mount(){mounts++},deactivate(){deactivated++}}},
 api,console, setInterval:()=>{ids.add(++seq);return seq},clearInterval:id=>ids.delete(id),
 $:s=>s==='#content'?target:s==='#shell'?shell:s==='#assistantDrawer'?drawer:s==='#drawerContent'?drawerContent:null,
 page:'overview',pages:{autonomy:'Fila de trabalho',overview:'Visão geral'},navGroups:[],lastRender:'',renderNav:()=>navPages.push(c.page),
 setHeaderNavigation(){},stopVoiceConversation(){},stopDictation(){},realtimeSession:null,searchTerm:'',missionFilter:'',mission:null,missionId:null,
 overview:()=>'<h1>Overview</h1>',chatPage:()=>'',missionList:()=>'',agentsPage:()=>'',providersPage:()=>'',settingsPage:()=>'',detailPage:()=>'',patchChatShell:()=>false,chatKey:()=>'',chatFollow:new Set(),syncChatComposer:()=>{},
 openMission:async()=>{},updateNeuralTelemetry:async()=>{},syncSidebar:()=>{},setTimeout,crypto:{randomUUID:()=> 'fixture-request'}};
vm.createContext(c);vm.runInContext(app.slice(app.indexOf('function syncPresence()'),app.indexOf('function companionHead()')),c);
vm.runInContext(app.slice(app.indexOf('function settingsTargetPage('),app.indexOf('async function refresh(')),c);
vm.runInContext(app.slice(app.indexOf('function navigate(p)'),app.indexOf('function providerOptions(')),c);
vm.runInContext(queue,c);
const settle=()=>new Promise(resolve=>setTimeout(resolve,5));
(async()=>{
 c.navigate('autonomy');await settle();
 assert.equal(c.page,'autonomy');assert.equal(target.children.length,1);
 const screen=target.children[0];assert.equal(screen.id,'patyAutonomyPage');
 assert.equal(screen.tagName,'SECTION');assert.equal(body.children.length,1);assert.equal(ids.size,1);
 assert.equal(head.children.length,1);assert(requests.includes('/api/autonomy'));
 c.render(true);c.render();assert.equal(target.children[0],screen);assert.equal(ids.size,1);
 c.window.patyAutonomy.focusTask();assert.equal(focused.tagName,'TEXTAREA');
 const tabs=screen.querySelectorAll('[data-workflow-tab]');assert.equal(tabs.length,2);
 tabs.find(x=>x.dataset.workflowTab==='templates').listeners.click();await settle();
 assert(requests.includes('/api/autonomy/workflows'));
 assert.equal(tabs.find(x=>x.dataset.workflowTab==='templates').attributes['aria-selected'],'true');
 c.navigate('overview');assert.equal(ids.size,0);assert.equal(screen.isConnected,false);assert.equal(target.children.length,0);
 c.navigate('autonomy');await settle();
 assert.equal(target.children.length,1);assert.strictEqual(target.children[0],screen);
 assert.equal(ids.size,1);assert.equal(head.children.length,1);
 c.navigate('overview');assert.equal(ids.size,0);
 assert(navPages.includes('autonomy'));assert.equal(mounts,0);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        result=subprocess.run(["node","-e",code,str(WEB/"app.js"),str(WEB/"autonomy.js")],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

if __name__=="__main__":unittest.main()
