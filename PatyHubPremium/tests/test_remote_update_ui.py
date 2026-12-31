"""Actual Windows update script against a deterministic DOM/relay receipt harness."""
import shutil
import subprocess
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCRIPT=r"""
const fs=require("fs"),vm=require("vm"),assert=require("assert");
const make=()=>({textContent:"",hidden:false,disabled:false,dataset:{},classList:{add(){},remove(){},toggle(){}},setAttribute(n,v){this[n]=v},removeAttribute(n){delete this[n]},querySelector(){return null},addEventListener(){},isConnected:true});
const nodes=new Map(),node=id=>{if(!nodes.has(id))nodes.set(id,make());return nodes.get(id);};
const modal=node("modal"); modal.open=false;
let interval,receipt={},calls=[],timers=[],store=new Map();
const window={setInterval(fn){interval=fn},addEventListener(){},PatyCompanion:{orb(){return ""}}};
const ctx=vm.createContext({window,document:{getElementById:node,querySelector:()=>null},sessionStorage:{getItem:k=>store.get(k),setItem:(k,v)=>store.set(k,v)},setTimeout:fn=>timers.push(fn),modalCleanup:null,
 modalOpen(){modal.open=true;node("githubUpdateStage").isConnected=true},
 modalClose(){modal.open=false;node("githubUpdateStage").isConnected=false;if(ctx.modalCleanup){const c=ctx.modalCleanup;ctx.modalCleanup=null;c()}},
 api:async(path,method)=>{calls.push([path,method||"GET"]);return {ok:true,update:receipt}},
 console});
vm.runInContext(fs.readFileSync("web/update.js","utf8"),ctx);
(async()=>{
 const rid="a".repeat(32);
 receipt={request_id:rid,status:"queued",progress:"Aguardando a Central"};
 await interval();assert(modal.open);assert.equal(node("githubUpdateStatus").textContent,"Atualização solicitada pelo portal");
 receipt={...receipt,status:"checking",progress:"Verificando a versão oficial…"};
 await interval();assert.equal(node("githubUpdateStatus").textContent,"Verificando versão…");
 receipt={...receipt,status:"installing",progress:"Conferindo arquivos (40%)"};
 await interval();assert.equal(node("githubProgressNumber").textContent,"40%");assert.equal(modal.dataset.updateInstalling,"1");
 receipt={...receipt,status:"restarting",progress:"Reabrindo (96%)"};
 await interval();assert.equal(node("githubUpdateStatus").textContent,"Reabrindo a Paty…");
 receipt={...receipt,status:"completed",result:"Atualização concluída: 4.0.22.",target:"4.0.22",commit:"c".repeat(40)};
 await interval();assert.equal(node("githubUpdateStatus").textContent,"Atualização concluída");assert.equal(node("githubProgressNumber").textContent,"100%");assert(node("githubUpdateDismiss").hidden);
 timers.pop()();assert(!modal.open);await interval();assert(!modal.open,"same successful receipt must not reopen");
 receipt={request_id:"b".repeat(32),status:"up_to_date",result:"Sistema atualizado (4.0.22)."};
 await interval();assert.equal(node("githubUpdateStatus").textContent,"Sistema atualizado");assert(node("githubUpdateDismiss").hidden);timers.pop()();
 receipt={request_id:"d".repeat(32),status:"failed",error:"Canal indisponível"};
 await interval();assert.equal(node("githubUpdateDetail").textContent,"Canal indisponível");assert(!node("githubUpdateDismiss").hidden);
 assert(calls.every(([p,m])=>p==="/api/github-update/remote-state"&&m==="GET"),"observer must not initiate or authorize updates");
 console.log("remote update observer: queued → checking → installing → restart → receipt; no-op and failure OK");
})().catch(e=>{console.error(e);process.exitCode=1});
"""
class RemoteUpdateUiTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"),"Node.js unavailable")
    def test_remote_observer_is_read_only_and_displays_progress_and_receipts(self):
        run=subprocess.run(["node","-e",SCRIPT],cwd=ROOT,capture_output=True,text=True,timeout=15)
        self.assertEqual(run.returncode,0,run.stdout+run.stderr)
if __name__=="__main__":unittest.main()
