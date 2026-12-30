"""DOM test for explicit install/cancel and visible machine status."""
from pathlib import Path
import subprocess,shutil,unittest
ROOT=Path(__file__).resolve().parents[1]
SCRIPT=r"""
const assert=require('assert'),fs=require('fs'),vm=require('vm');
const {parseHTML}=require('linkedom');const {window,document}=parseHTML('<html><body><main id="root"></main></body></html>');
window.HTMLElement.prototype.showModal=function(){this.open=true};
window.HTMLElement.prototype.close=function(){this.open=false};
let calls=[],job=null,nav=[];
const delay=()=>new Promise(r=>setImmediate(r));
const state=()=>({hardware:{cpu:"Fixture CPU",cpu_count:4,ram_bytes:16*1073741824,ram_available_bytes:8*1073741824,disk_free_bytes:90*1073741824},
resources:[{id:'faster-whisper',title:'Voz local',state:'not_prepared',description:'Somente local',approx_mb:800,min_disk_bytes:2*1073741824,can_install:true}],job});
const ctx=vm.createContext({window,document,console,setInterval:()=>1,clearInterval:()=>{}});
vm.runInContext(fs.readFileSync('web/resource-center.js','utf8'),ctx);
const api=async(path,method,body)=>{calls.push([path,method,body]);if(path.endsWith('/start'))job={id:'j',status:'running',resource_id:'faster-whisper',progress:50,message:'Baixando'};if(path.endsWith('/cancel'))job={...job,status:'cancelled',message:'Cancelado'};return state();};
const root=document.getElementById('root');window.PatyResources.mount(root,{api,toast:()=>{},navigate:p=>nav.push(p)});
const click=async(sel)=>{const b=document.querySelector(sel);assert(b,sel);b.dispatchEvent(new window.Event('click',{bubbles:true}));await delay();await delay();};
(async()=>{await delay();await delay();assert(root.textContent.includes('Fixture CPU'));assert(root.textContent.includes('Voz local'));assert(!calls.some(x=>x[0].endsWith('/start')));
await click('[data-resource-start]');assert(!calls.some(x=>x[0].endsWith('/start')));assert(document.querySelector('dialog'));await click('[data-no]');assert(!document.querySelector('dialog'));assert(!calls.some(x=>x[0].endsWith('/start')));
await click('[data-resource-start]');await click('[data-yes]');assert(calls.some(x=>x[0].endsWith('/start')&&x[2].approve===true&&x[2].approve_install===false));assert(root.querySelector('progress'));await click('[data-resource-cancel]');assert(calls.some(x=>x[0].endsWith('/cancel')&&x[2].job_id==='j'));assert(root.textContent.includes('Cancelado'));window.PatyResources.deactivate();console.log('OK');})().catch(e=>{console.error(e);process.exitCode=1;});
"""
class ResourceDOMTest(unittest.TestCase):
    def test_resource_install_and_cancel(self):
        node=shutil.which("node")
        if not node or subprocess.run([node,"-e","require.resolve('linkedom')"],capture_output=True).returncode:self.skipTest("Linkedom unavailable")
        r=subprocess.run([node,"-e",SCRIPT],cwd=ROOT,capture_output=True,text=True,timeout=15)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
