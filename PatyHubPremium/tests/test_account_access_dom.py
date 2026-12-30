"""Recovery screen interaction and credential separation, with a real DOM."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=r"""
const assert=require('assert'),fs=require('fs'),vm=require('vm');
const {parseHTML}=require('linkedom');
const {window,document}=parseHTML(fs.readFileSync('web/access.html','utf8'));
const $=id=>document.getElementById(id);
$('accessForm').reportValidity=()=>true;
let connected=false,pending=false,badURL=false,calls=[],redirects=[],timers=[];
const url='https://patyhub.digital.log.br/?view=native_authorize&request='+'a'.repeat(32);
const delay=()=>new Promise(resolve=>setImmediate(resolve));
const context=vm.createContext({window,document,console,Date,URL,
 location:{replace:url=>redirects.push(url),reload:()=>redirects.push('reload')},
 setInterval:(fn,ms)=>timers.push([fn,ms]),clearInterval:()=>{},
 setTimeout:()=>{},clearTimeout:()=>{},
 fetch:async(path,opts)=>{
   const body=opts.body?JSON.parse(opts.body):null;calls.push([path,body,opts.headers]);
   let data={ok:true};
   if(path==='/api/access/status')data={ok:true,verified:connected,configured:false,pending,verification_url:pending?url:'',message:'Acesso necessário'};
   if(path==='/api/access/connect'){pending=true;data={ok:true,pending:true,verification_url:badURL?'https://patyhub.digital.log.br/redirect?to=https://evil.test':url,interval:5}}
   if(path==='/api/access/poll'){connected=true;pending=false;data={ok:true,pending:false,account_verified:true}}
   if(path==='/api/access/update/state')data={ok:true,version:'4.0.3',available_on_windows:true,active:false};
   if(path==='/api/access/update/check')data={ok:true,available:true,target:'4.0.4',commit:'commit',challenge:'single-use'};
   if(path==='/api/access/update/install')data={ok:true,started:true};
   return {ok:true,status:200,json:async()=>data};
 }});
vm.runInContext(fs.readFileSync('web/access.js','utf8'),context);
const click=async id=>{$(id).dispatchEvent(new window.Event('click',{bubbles:true,cancelable:true}));await delay();await delay()};
const connect=async()=>{
 $('accessEmail').value='client@example.test';$('accessName').value='Computador A';
 $('accessForm').dispatchEvent(new window.Event('submit',{bubbles:true,cancelable:true}));
 await delay();await delay();
};
(async()=>{
 await delay();await delay();
 assert(!$('accessForm').hidden);
 assert(!document.querySelector('input[type=password]'));
 assert(!document.querySelector('script[src="/app.js"]'));
 assert(!$('accessInstall').hidden===false);
 await click('accessUpdate');
 assert(!$('accessInstall').hidden);assert($('accessUpdateStatus').textContent.includes('4.0.4'));
 assert(!calls.some(([path])=>path==='/api/access/update/install'));
 await click('accessInstall');
 assert(calls.some(([path,body])=>path==='/api/access/update/install'&&body.challenge==='single-use'&&body.version==='4.0.4'));
 badURL=true;await connect();
 assert($('accessOpen').hidden);assert(!$('accessOpen').hasAttribute('href'));
 assert($('accessStatus').textContent.includes('não foi reconhecido'));
 badURL=false;await connect();
 const req=calls.filter(([path])=>path==='/api/access/connect').at(-1);
 assert.deepEqual(req[1],{email:'client@example.test',device_name:'Computador A',confirmed:true});
 assert(Object.hasOwn(req[2],'X-Paty-Access'));assert(!Object.hasOwn(req[2],'X-Paty-Token'));
 assert($('accessForm').hidden);assert(!$('accessPending').hidden);
 assert.equal($('accessOpen').getAttribute('href'),url);
 assert(redirects.length===0);
 await click('accessPoll');
 assert.deepEqual(redirects,['/']);
})().catch(e=>{console.error(e);process.exitCode=1})
"""


class AccountAccessDOMTests(unittest.TestCase):
    def test_locked_browser_authorization_and_update_confirmation(self):
        node=shutil.which("node")
        if not node:self.skipTest("Node unavailable")
        if subprocess.run([node,"-e","require.resolve('linkedom')"],capture_output=True).returncode:
            self.skipTest("Optional Linkedom unavailable")
        result=subprocess.run([node,"-e",SCRIPT],cwd=ROOT,capture_output=True,text=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr+result.stdout)
