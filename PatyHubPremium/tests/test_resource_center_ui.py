"""DOM test: real resource elements, explicit opt-in, persistent footer receipts."""
from pathlib import Path
import subprocess,shutil,unittest
ROOT=Path(__file__).resolve().parents[1]
SCRIPT=r"""
const assert=require('assert'),fs=require('fs'),vm=require('vm');
const {parseHTML}=require('linkedom');const {window,document}=parseHTML('<html><body><main id="root"></main><div id="patyResourceProgress" hidden></div></body></html>');
let calls=[],job={id:'old',resource_id:'ollama',source:'ollama',status:'failed',message:'Falhou'},nav=[],toasts=[],tick=null;
const delay=()=>new Promise(r=>setImmediate(r));
const rows=[{id:'faster-whisper',title:'Microfone local',state:'not_prepared',description:'Somente local',approx_mb:800,min_disk_bytes:2*1073741824,can_install:true},
{id:'kokoro',title:'Voz local',state:'verification_failed',description:'Somente local',approx_mb:450,min_disk_bytes:2*1073741824,can_repair:true},
{id:'vision',title:'Visão local',state:'ready',can_install:true},
{id:'broken',title:'Incompleto',state:'needs_attention',can_install:false}];
const state=()=>({hardware:{cpu:"Fixture CPU",cpu_count:4,ram_bytes:16*1073741824,ram_available_bytes:8*1073741824,disk_free_bytes:90*1073741824},resources:rows,job,busy:job?.status==='running'});
const ctx=vm.createContext({window,document,console,setInterval:f=>(tick=f,1),clearInterval:()=>{}});
vm.runInContext(fs.readFileSync('web/resource-center.js','utf8'),ctx);
const api=async(path,method,body)=>{
 calls.push([path,method,body]);
 if(path.endsWith('/start')){job={id:'j',status:'running',source:'resources',resource_id:body.id,phase:'downloading',progress:50,progress_scope:'arquivo atual',downloaded_bytes:10,total_bytes:20,message:'Baixando'};return {...job,job_id:job.id};}
 if(path.endsWith('/cancel')){job={...job,status:'cancelled',message:'Cancelado',progress:null};return job;}
 return state();
};
const root=document.getElementById('root'),footer=document.getElementById('patyResourceProgress'),context={api,toast:v=>toasts.push(v),navigate:p=>nav.push(p)};
window.PatyResources.mount(root,context);
const click=async(sel)=>{const b=document.querySelector(sel);assert(b,sel);b.dispatchEvent(new window.Event('click',{bubbles:true}));await delay();await delay();};
(async()=>{
 await delay();await delay();assert(root.textContent.includes('Fixture CPU'));assert(root.textContent.includes('Voz local'));assert(footer.hidden,'old failed job stays hidden');assert(!calls.some(x=>x[0].endsWith('/start')));
 await click('[data-resource-refresh]');assert(root.querySelector('.resource-check-result').getAttribute('title').includes('Nenhum download foi iniciado pela verificação.'));assert(toasts.some(t=>t.includes('Verificação concluída')));assert(!calls.some(x=>x[0].endsWith('/start')));
 assert(!root.querySelector('[data-resource-start="vision"]'),'ready has no ambiguous repair/download action');assert(!root.querySelector('[data-resource-start="broken"]'));
 assert(root.querySelector('[data-resource-start="faster-whisper"]').textContent.includes("Baixar · ~800 MB"));assert(root.querySelectorAll(".resource-info-button").length===4);assert(root.querySelector("[aria-describedby]").getAttribute("aria-describedby"));
 await click('[data-resource-start="faster-whisper"]');assert(!document.querySelector(".resource-confirm-inline"));assert(calls.some(x=>x[0].endsWith('/start')&&x[2].approve===true&&x[2].approve_install===false&&x[2].action==='prepare'));assert(root.querySelector('progress'));assert(!footer.hidden);assert(footer.querySelector('progress').getAttribute('value')==='50');assert(footer.textContent.includes('arquivo atual'));
 window.PatyResources.deactivate();root.innerHTML='outro painel';job={...job,phase:'installing',progress:null,progress_scope:null,message:'Instalando'};await tick();await delay();assert(!footer.hidden);assert(!footer.querySelector('progress').hasAttribute('value'));assert(!footer.textContent.includes('%'));assert(!calls.some(x=>x[0].endsWith('/cancel')),'closing does not cancel');
 await click('[data-resource-footer-open]');assert(nav.includes('resources'));window.PatyResources.mount(root,context);await delay();await click('[data-resource-cancel]');assert(calls.some(x=>x[0].endsWith('/cancel')&&x[2].job_id==='j'));assert(root.textContent.includes('Cancelado'));assert(footer.textContent.includes('Cancelado'));
 await click('[data-resource-start="kokoro"]');assert(calls.some(x=>x[0].endsWith('/start')&&x[2].id==='kokoro'&&x[2].action==='repair'&&x[2].approve_install===false));
 job={...job,status:'success'};await tick();await delay();
 const ready=await window.PatyResources.download('vision');assert(ready.already_ready);assert(!calls.some(x=>x[0].endsWith('/start')&&x[2].id==='vision'));
 const direct=await window.PatyResources.download('faster-whisper');assert(direct.id==='j'&&direct.resource_id==='faster-whisper');
 const row=await window.PatyResources.status('faster-whisper');assert(row.approx_mb===800&&row.job.id==='j'&&row.busy);
 assert((await window.PatyResources.getProgress()).job.resource_id==='faster-whisper');
 window.PatyResources.deactivate();console.log('OK');
})().catch(e=>{console.error(e);process.exitCode=1;});
"""
class ResourceDOMTest(unittest.TestCase):
    def test_resource_install_and_cancel(self):
        node=shutil.which("node")
        if not node or subprocess.run([node,"-e","require.resolve('linkedom')"],capture_output=True).returncode:self.skipTest("Linkedom unavailable")
        r=subprocess.run([node,"-e",SCRIPT],cwd=ROOT,capture_output=True,text=True,timeout=15)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
