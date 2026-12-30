"""Capture/review control flow exercised with the actual script and DOM doubles."""
from pathlib import Path
import shutil
import subprocess
import unittest

WEB=Path(__file__).resolve().parents[1]/"web"

@unittest.skipUnless(shutil.which("node"),"Node not installed")
class VisionUITest(unittest.TestCase):
    def test_single_capture_track_stop_preview_redaction_and_approval(self):
        code=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const src=fs.readFileSync(process.argv[1],"utf8");
const {webcrypto,createHash}=require('crypto');
let captureCalls=0,stopCalls=0,videoFramesRead=0,redactions=0,redactedBounds=null,apiCalls=[],streamLive=false,active=false;
class Node{
 constructor(tag){this.tag=tag;this.children=[];this.listeners={};this.attrs={};this.value='';this.checked=false;this.hidden=false;this.open=false;this.disabled=false;this.width=1;this.height=1;this.textContent='';}
 append(...items){for(const n of items){this.children.push(n);if(this.tag==='select'&&!this.value&&n.tag==='option')this.value=n.value;}}
 replaceChildren(...items){this.children=[];if(this.tag==='select')this.value='';this.append(...items);}
 setAttribute(k,v){this.attrs[k]=v;}
 addEventListener(k,f){this.listeners[k]=f;}
 showModal(){this.open=true;}
 close(){this.open=false;if(this.listeners.close)this.listeners.close();}
 getBoundingClientRect(){return {left:0,top:0,width:this.width,height:this.height};}
 setPointerCapture(){}
 getContext(){let that=this;return {fillStyle:'',fillRect(x,y,w,h){if(that.width>1&&w<that.width){redactions++;redactedBounds=[x,y,w,h];}},drawImage(src){if(src.tag==='video'){assert(streamLive);videoFramesRead++;}}};}
 toBlob(cb){assert.equal(streamLive,false,'PNG generated only after media stopped');cb(new Blob([redactions?'redacted-frame':'sample-frame']));}
 async play(){}
 requestVideoFrameCallback(cb){setTimeout(cb,0);}
 get videoWidth(){return 100}
 get videoHeight(){return 80}
}
const head=new Node('head'),body=new Node('body');
const document={head,body,createElement:t=>new Node(t),querySelector:s=>null};
function all(node,predicate){return [node,...node.children.flatMap(x=>all(x,predicate))].filter(predicate)}
function byText(node,text){return all(node,x=>x.tag==='button'&&x.textContent===text)[0]}
const navigator={mediaDevices:{async getDisplayMedia(opts){captureCalls++;assert.equal(opts.audio,false);streamLive=true;
 const track={stop(){if(streamLive){stopCalls++;streamLive=false;}},getSettings:()=>({displaySurface:'window'})};
 return {getTracks:()=>[track],getVideoTracks:()=>[track]};}}};
let overlay=null;
const window={PatyCompanion:{sync(){active=Boolean(window.PatyVision?.status().active)}},PatyOverlay:{open(o){this.close();overlay=o;body.replaceChildren(o.body);return body},isOpen(id){return !!overlay&&(!id||overlay.id===id)},close(id){if(!overlay||id&&overlay.id!==id)return false;const prev=overlay;overlay=null;body.replaceChildren();prev.onClose?.();return true}}};
let digest='';
const api=async(path,method,data)=>{
 apiCalls.push({path,data});
 if(path==='/api/vision/routes')return {providers:[{id:'cloud',name:'Fixture',model:'visual',destination:'https://example.invalid/v1/chat/completions',local:false,route_token:'token'}],max_bytes:1000000,max_edge:1600,max_pixels:2000000};
 if(path==='/api/vision/prepare'){assert.equal(data.approve_capture,true);assert.equal(data.approve_cloud,true);assert(!('image'in data));digest=data.image_sha256;return {nonce:'nonce'};}
 if(path==='/api/vision/analyze'){assert.equal(data.nonce,'nonce');assert.equal(createHash('sha256').update(Buffer.from(data.image,'base64')).digest('hex'),digest);assert.equal(Buffer.from(data.image,'base64').toString(),'redacted-frame');return {answer:'Resposta',model:'visual',local:false};}
 if(path==='/api/vision/cancel')return {cancelled:true};
 throw Error(path);
};
const ctx={document,navigator,window,api,crypto:webcrypto,btoa,Blob,Uint8Array,AbortController,Math,Promise,Error,console,setTimeout,clearTimeout,requestAnimationFrame:fn=>setTimeout(fn,0)};
vm.createContext(ctx);vm.runInContext(src,ctx);
(async()=>{
 await window.PatyVision.open();let d=body.children[0];
 assert.equal(d.tag,'section');assert.equal(d.id,'patyVisionDialog');assert.equal(window.PatyVision.status().active,false);
 const capture=byText(d,'Escolher tela ou janela'), analyze=byText(d,'Analisar captura revisada'), cancel=byText(d,'Descartar captura');
 assert(analyze.disabled);
 await capture.listeners.click();
 assert.equal(captureCalls,1);assert.equal(videoFramesRead,1);assert.equal(stopCalls,1);assert.equal(active,true);
 assert.equal(apiCalls.length,1,'picker and preview never transmit the image');
 const checks=all(d,x=>x.tag==='input'&&x.type==='checkbox');assert.equal(checks.length,2);
 checks[0].checked=true;checks[0].listeners.change();assert(analyze.disabled,'external approval required');
 checks[1].checked=true;checks[1].listeners.change();assert(!analyze.disabled);
 const canvas=all(d,x=>x.tag==='canvas')[0];
 canvas.listeners.pointerdown({clientX:10.9,clientY:10.9,pointerId:1,preventDefault(){}});
 canvas.listeners.pointerup({clientX:20.1,clientY:18.1,pointerId:1});assert.equal(redactions,1);assert.deepEqual(redactedBounds,[10,10,11,9]);
 assert(analyze.disabled,'redaction invalidates approval');assert(!checks[0].checked&&!checks[1].checked);
 checks[0].checked=true;checks[0].listeners.change();checks[1].checked=true;checks[1].listeners.change();
 await analyze.listeners.click();
 assert.deepEqual(apiCalls.map(x=>x.path),['/api/vision/routes','/api/vision/prepare','/api/vision/analyze']);
 assert(analyze.disabled,'a second request requires new approval');
 await cancel.listeners.click();assert.equal(canvas.width,1);assert.equal(canvas.height,1);
 assert.equal(window.PatyVision.status().active,false);
 assert.equal(apiCalls.length,3);
 await capture.listeners.click();assert.equal(captureCalls,2);assert.equal(stopCalls,2);window.PatyOverlay.close('vision');assert.equal(canvas.width,1);assert.equal(window.PatyVision.status().active,false);assert.equal(apiCalls.filter(x=>x.path==='/api/vision/analyze').length,1);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        result=subprocess.run(["node","-e",code,str(WEB/"vision.js")],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

if __name__=="__main__":unittest.main()
