"""Optional DOM fixture for explicit browser-local voice turn controls.

Node + Linkedom only for tests, no runtime dependency and no real microphone.
"""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SCRIPT='const assert=require("assert"),fs=require("fs"),vm=require("vm"),crypto=require("crypto").webcrypto;\nconst {parseHTML}=require("linkedom");\nconst {window,document}=parseHTML(\'<main id="content"><div class="chat-composer"><div id="voiceStatus"></div><textarea id="chatInput"></textarea><div class="chat-compose-actions"><div class="buttonset"><button id="chatSend" data-action="chat-send">Enviar</button></div></div></div></main>\');\nlet stopped=0,opened=0,processor=null,spoken=null,calls=[],draft="",local=true;\nconst stream={getTracks:()=>[{stop:()=>stopped++}]};\nclass MockContext {\n constructor(){this.sampleRate=16000;this.destination={}}\n async resume(){}\n createMediaStreamSource(){return {connect(){},disconnect(){}}}\n createScriptProcessor(){processor={connect(){},disconnect(){},onaudioprocess:null};return processor}\n createGain(){return {gain:{value:1},connect(){},disconnect(){}}}\n async close(){}\n async decodeAudioData(bytes){assert(bytes.byteLength>0);return {bytes}}\n createBufferSource(){let x={connect(){},disconnect(){},start(){spoken=x},stop(){spoken=null}};return x}\n}\nwindow.AudioContext=MockContext;\nwindow.speechSynthesis={speak(){throw Error("browser speech forbidden")}};\nconst ctx=vm.createContext({window,document,navigator:{mediaDevices:{getUserMedia:async()=>{opened++;return stream}}},console,crypto,btoa,atob,Float32Array,ArrayBuffer,Uint8Array,DataView,AbortController,\n setTimeout:()=>0,clearTimeout:()=>{},setInterval:()=>0,SpeechSynthesisUtterance:class{constructor(text){this.text=text}},\n page:"chat",chatKey:()=>"one",chat:{messages:[{role:"assistant",text:"Resposta local."}]},safeData:a=>Array.isArray(a)?a:[],chatNaturalText:t=>t,\n voiceSession:null,realtimeSession:null,chatRecognition:null,chatSpeaking:false,chatPreparing:false,chatJobs:new Map(),\n chatDraft:()=>draft,setChatDraft:value=>{draft=value;document.getElementById("chatInput").value=value},syncChatComposer:()=>{document.getElementById("chatSend").disabled=!draft},\n api:async(path,method,body)=>{\n  calls.push([path,body]);\n  if(path.endsWith("/status"))return {ready:true,speech_ready:local};\n  if(path.endsWith("/transcribe")){\n   assert(stopped>0,"mic must be stopped before transcribe");\n   const wav=Buffer.from(body.audio,"base64");\n   assert.equal(wav.subarray(0,4).toString(),"RIFF");assert.equal(wav.readUInt32LE(24),16000);\n   assert.equal(wav.readUInt16LE(22),1);assert.equal(wav.readUInt16LE(34),16);\n   return {text:"Olá, mundo"};\n  }\n  if(path.endsWith("/synthesize")){assert(stopped===opened,"mic released before neural speech");assert.equal(typeof body.text,"string");return {audio:btoa("fake PCM fixture"),local:true,mime:"audio/wav"}}\n  return {cancelled:true};\n }\n});\nvm.runInContext(fs.readFileSync("web/local-voice.js","utf8"),ctx);\nconst delay=()=>new Promise(r=>setImmediate(r));\nconst click=async id=>{const b=document.getElementById(id);assert(b,"missing button");b.dispatchEvent(new window.Event("click",{bubbles:true,cancelable:true}));await delay();await delay()};\n(async()=>{\n assert.equal(opened,0);assert.equal(calls.length,0);\n await click("localVoiceRecord");\n assert.equal(opened,1);assert(processor.onaudioprocess);\n assert(document.getElementById("chatSend").disabled);\n processor.onaudioprocess({inputBuffer:{getChannelData:()=>new Float32Array(1600).fill(.1)}});\n await click("localVoiceRecord");\n assert.equal(stopped,1);\n assert.equal(draft,"Olá, mundo");assert(calls.some(([p])=>p.endsWith("/transcribe")));\n assert(!calls.some(([p])=>p.includes("/chat/send")));\n await click("localVoiceSpeak");assert(spoken);assert(calls.some(([p,b])=>p.endsWith("/synthesize")&&b.text==="Resposta local."));\n assert(document.getElementById("localVoiceRecord").disabled);\n spoken.onended();await delay();\n assert.equal(opened,1,"no automatic next turn");\n await click("localVoiceRecord");assert.equal(opened,2);\n await click("localVoiceCancel");assert.equal(stopped,2);\n local=false;spoken=null;\n await click("localVoiceSpeak");assert.equal(spoken,null,"no local resource, no remote fallback");\n assert(!document.getElementById("localVoiceResource").hidden);\n console.log("DOM: mic start/stop, WAV, explicit text, local speech and cancel all passed");\n})().catch(e=>{console.error(e);process.exitCode=1});\n'

class LocalVoiceUITests(unittest.TestCase):
    def test_privacy_contract(self):
        src=(ROOT/"web/local-voice.js").read_text()
        self.assertIn('navigator.mediaDevices.getUserMedia',src)
        self.assertIn('/api/local-voice/synthesize',src)
        self.assertNotIn('speechSynthesis',src)
        self.assertNotIn('SpeechSynthesisUtterance',src)
        self.assertIn('cleanup(v);setStatus("Microfone desligado.',src)
        self.assertNotIn('new SpeechRecognition',src)
        self.assertNotIn('submitChat(',src)

    def test_dom_explicit_voice_turns(self):
        node=shutil.which("node")
        if not node:self.skipTest("Node is needed for the DOM fixture")
        probe=subprocess.run([node,"-e","require.resolve('linkedom')"],capture_output=True)
        if probe.returncode:self.skipTest("Optional Linkedom test dependency not installed")
        result=subprocess.run([node,"-e",SCRIPT],cwd=ROOT,capture_output=True,text=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
