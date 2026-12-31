"""Regression coverage for native conversation routing and non-destructive polling."""
from pathlib import Path
import shutil
import subprocess
import unittest

WEB = Path(__file__).resolve().parents[1] / "web"
APP = WEB / "app.js"

class SingleComposerUITest(unittest.TestCase):
    def test_single_composer_and_version(self):
        js = APP.read_text(encoding="utf-8")
        page = js.split("function chatPage(){", 1)[1].split("async function openChat", 1)[0]
        self.assertEqual(page.count('id="chatInput"'),1)
        self.assertNotIn("operator-new",js)
        self.assertNotIn("operatorModal",js)
        self.assertNotIn("O que devo fazer?",js)
        self.assertIn('decision.route==="computer"',js)
        self.assertIn('standing:true,approve_egress:false',js)
        self.assertIn('computerSettingsModal(cfg,',js)
        self.assertIn('patchChatShell(target,html)',js)
        self.assertIn('restoreChatAnchor(log,anchor,chatFollow.delete(chatKey()))',js)
        self.assertIn('input.value!==chatDraft()',js)
        self.assertIn('PatyHub Premium "+VERSION',js)
        for file in ("index.html","memory.html"):
            from patyhub import __version__
            self.assertIn('name="paty-version" content="__PATY_VERSION__"',(WEB/file).read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("node"), "Node not installed")
    def test_routing_and_scroll_anchor_execution(self):
        # Run the actual functions with controlled state/DOM doubles without
        # making AI requests or touching a user's installed Windows profile.
        code = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const js=fs.readFileSync(process.argv[1],'utf8');
const chunk=js.slice(js.indexOf('function captureChatAnchor('),js.indexOf('function patchChatShell('));
const route=js.slice(js.indexOf('async function submitChat('),js.indexOf('async function sendChatWithApproval('));
let scrolled=false;
let c={chatKey:()=>'1',chatFollow:new Set()};vm.createContext(c);vm.runInContext(chunk,c);
let log={scrollTop:100,scrollHeight:1000,clientHeight:300,getBoundingClientRect:()=>({top:50})};
let item={dataset:{entry:'a'},getBoundingClientRect:()=>({top:20,bottom:120})};
log.children=[item];
let anchor=c.captureChatAnchor(log);
assert.equal(anchor.entry,'a');assert.equal(anchor.offset,-30);assert.equal(anchor.bottom,false);
item.getBoundingClientRect=()=>({top:80,bottom:180});
c.restoreChatAnchor(log,anchor,false);assert.equal(log.scrollTop,160);
c.restoreChatAnchor(log,anchor,true);assert.equal(log.scrollTop,1000);
let calls=[],decision={route:'computer'},draft='Abra a calculadora';
let p={brainMode:'local',window:{PatyResources:{status:async id=>{assert.equal(id,'ollama');calls.push('resource status');return {state:'needs_configuration'}}},PatyLocalVoice:{prepareLocalAI:()=>calls.push('chat path')}},pilotMode:false,
  chatDraft:()=>draft,chatPreparing:false,chatJobs:new Map(),chatKey:()=>1,chat:{},chatErrors:new Map(),
  page:'chat',voiceSession:null,timedPost:async(path,body)=>{calls.push(path);return decision;},
  syncChatComposer:()=>{},syncVoiceUi:()=>{},stopDictation:()=>{},stopVoiceConversation:()=>{},
  startComputerOperation:async(...args)=>calls.push(args),render:()=>{},toast:()=>{},
  bootstrapInfo:{state:"needs_prepare"},data:{providers:[]},providerReady:()=>false,modalOpen:()=>calls.push('chat path'),note:x=>x,navigate:()=>{},
  modalCleanup:null
};
vm.createContext(p);vm.runInContext(route,p);
(async()=>{
 await p.submitChat();
 assert.deepEqual(calls,['/api/command/check',['Abra a calculadora',false,true,false]]);
 calls=[];decision={route:'chat',local:true};draft='Como abrir a calculadora?';
 await p.submitChat();
 assert.deepEqual(calls,['/api/command/check','resource status','chat path']);
 calls=[];p.pilotMode=true;decision={route:'chat'};draft='Abra meu editor';
 await p.submitChat();
 assert.deepEqual(calls,['/api/command/check','resource status','chat path']);
 calls=[];decision={route:'chat',conversation_only:true};draft='Como abrir o editor?';
 await p.submitChat();
 assert.deepEqual(calls,['/api/command/check','resource status','chat path']);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        result=subprocess.run(["node","-e",code,str(APP)],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

if __name__ == "__main__":
    unittest.main()
