"use strict";
/* Explicit local-only microphone turns. No SpeechRecognition or cloud audio.
 * Audio is recorded as canonical PCM WAVE and sent only to the loopback API.
 * The mic is released before transcription, text send or local speech output.
 */
(() => {
  const MAX_SECONDS=30,TARGET_RATE=16000,SESSION_MS=10*60*1000,MAX_TURNS=20;
  let op=null,conversation=null,pendingConsent=null,needsResource=false,notice="",observer=null;
  const el=id=>document.getElementById(id);
  const selected=()=>page==="chat"?chatKey():null;
  const blocked=()=>Boolean(voiceSession||realtimeSession||chatRecognition||chatSpeaking);
  const available=()=>Boolean(navigator.mediaDevices?.getUserMedia&&(window.AudioContext||window.webkitAudioContext));
  const localVoice=()=>("speechSynthesis" in window)?
    (window.PatyVoicePrefs?.voice?.()||window.speechSynthesis.getVoices().find(v=>v.localService===true&&/^pt(?:[-_]|$)/i.test(v.lang||""))):null;
  const reply=()=>safeData(chat?.messages).filter(m=>m.role==="assistant"&&m.text).at(-1);
  function companionSync(){try{window.PatyCompanion?.sync?.()}catch(e){}}
  function setStatus(text){notice=text;sync();companionSync()}
  function button(id,text,action){
    const b=document.createElement("button");b.type="button";b.id=id;b.className="secondary compact voice-button";
    b.textContent=text;b.dataset.localVoice=action;return b;
  }
  function mount(){
    const actions=document.querySelector(".chat-compose-actions .buttonset"), composer=document.querySelector(".chat-composer");
    if(!actions||!composer||selected()===null)return;
    if(!el("localVoiceRecord")){
      const record=button("localVoiceRecord","Voz local","record");
      const cancel=button("localVoiceCancel","Cancelar","cancel");cancel.hidden=true;
      const speak=button("localVoiceSpeak","Ouvir local","speak");
      const talk=button("localVoiceTalk","Conversa local","talk");
      const resource=button("localVoiceResource","Preparar voz local","resource");resource.hidden=true;
      const send=el("chatSend");
      actions.insertBefore(record,send?.parentNode===actions?send:null);
      actions.insertBefore(cancel,send?.parentNode===actions?send:null);
      actions.insertBefore(speak,send?.parentNode===actions?send:null);
      actions.insertBefore(talk,send?.parentNode===actions?send:null);
      actions.insertBefore(resource,send?.parentNode===actions?send:null);
    }
    if(!el("localVoiceStatus")){
      const s=document.createElement("div");s.id="localVoiceStatus";s.className="small muted";s.setAttribute("role","status");
      s.setAttribute("aria-live","polite");composer.insertBefore(s,el("chatInput")||null);
    }
    if(!el("localVoiceConsent")){
      const c=document.createElement("div");c.id="localVoiceConsent";c.className="small muted";c.hidden=true;
      c.append(document.createTextNode("A conversa local alterna gravação, transcrição e leitura. Somente o texto reconhecido será enviado às IAs autorizadas, sem executar ações no computador. Até 10 minutos; encerre a qualquer momento."));
      c.append(button("localVoiceConfirm","Iniciar conversa local","confirm-talk"),button("localVoiceDecline","Cancelar","decline-talk"));
      composer.insertBefore(c,el("chatInput")||null);
    }
    sync();
  }
  function label(node,text){if(node&&node.textContent!==text)node.textContent=text}
  function sync(){
    if((op&&(selected()!==op.key||document.hidden))||(conversation&&!alive(conversation))){cancel(true);return}
    if((op||conversation)&&blocked()){cancel(true);setStatus("Outra sessão de voz foi iniciada. A voz local foi encerrada.");return}
    if(pendingConsent&&(pendingConsent!==selected()||document.hidden))pendingConsent=null;
    const record=el("localVoiceRecord"),stop=el("localVoiceCancel"),speak=el("localVoiceSpeak"),status=el("localVoiceStatus"),talk=el("localVoiceTalk"),resource=el("localVoiceResource"),consent=el("localVoiceConsent");
    const state=op?.state||conversation?.state;
    if(consent)consent.hidden=!pendingConsent;
    if(talk){label(talk,conversation?"Encerrar conversa local":"Conversa local");talk.disabled=Boolean(op&&!conversation);talk.setAttribute("aria-pressed",conversation?"true":"false")}
    if(resource)resource.hidden=!needsResource;
    if(record){
      label(record,state==="recording"?"Parar e transcrever":state==="transcribing"?"Transcrevendo localmente…":state==="checking"?"Abrindo microfone…":"Voz local");
      record.disabled=Boolean(conversation||(state&&state!=="recording")||(!state&&(!available()||blocked()||chatPreparing||chatJobs.has(chatKey()))));
      record.classList.toggle("recording",state==="recording");
      record.setAttribute("aria-pressed",state==="recording"?"true":"false");
      record.title="Gravar até 30 segundos; o áudio fica neste computador.";
    }
    if(stop)stop.hidden=!(op||conversation);
    if(speak){
      label(speak,state==="speaking"?"Parar leitura":"Ouvir local");
      speak.disabled=Boolean(conversation||(state&&state!=="speaking")||(!state&&(!reply()||blocked()||!localVoice())));
      speak.title=localVoice()?"Ler a última resposta com voz portuguesa instalada no sistema.":"Nenhuma voz portuguesa local disponível.";
    }
    if(status){
      label(status,notice||(available()?"Voz local: grave, confira o texto e envie quando quiser.":"Microfone local indisponível neste navegador."));
    }
    const send=el("chatSend");if(send&&(op||conversation))send.disabled=true;
    const input=el("chatInput");if(input&&conversation)input.readOnly=true;
  }
  function alive(session){
    return conversation===session&&!document.hidden&&!el("shell")?.hidden&&selected()===session.key&&Date.now()<session.deadline;
  }
  function clearConversation(s){
    clearTimeout(s.limitTimer);clearTimeout(s.nextTimer);s.abort?.abort();
    if(s.job){const {id,job_id}=s.job;s.job=null;api("/api/chat/cancel","POST",{id,job_id}).catch(()=>{})}
  }
  function stopConversation(message="Conversa local encerrada."){
    const session=conversation;conversation=null;pendingConsent=null;
    if(session)clearConversation(session);
    cancelTurn(true);
    const input=el("chatInput");if(input&&!voiceSession)input.readOnly=false;
    notice=message;
    if(typeof syncChatComposer==="function")syncChatComposer();
    sync();companionSync();
  }
  function startConversation(){
    if(conversation){stopConversation();return}
    if(op){setStatus("Encerre o turno local atual primeiro.");return}
    if(page!=="chat")navigate("chat");
    mount();
    if(blocked()||!available()){setStatus("Microfone local indisponível ou outra chamada está ativa.");return}
    if(!localVoice()){setStatus("Nenhuma voz portuguesa local instalada. Ative uma voz portuguesa do Windows para conversar.");return}
    if(typeof window.PatyLocalVoiceTransport?.send!=="function"){setStatus("Conversa local indisponível nesta versão.");return}
    if(chatDraft().trim()){setStatus("Envie ou limpe o texto atual antes de iniciar a conversa local.");return}
    pendingConsent=selected();setStatus("Confirme uma conversa local de até 10 minutos.");
  }
  function confirmConversation(){
    if(!pendingConsent||pendingConsent!==selected()||op||conversation)return;
    if(blocked()||!available()||!localVoice()||chatDraft().trim()){pendingConsent=null;setStatus("Conversa local indisponível. Confira o microfone, a voz e o campo de texto.");return}
    pendingConsent=null;needsResource=false;
    const s={key:selected(),deadline:Date.now()+SESSION_MS,turns:0,state:"checking",abort:new AbortController(),job:null};
    conversation=s;
    s.limitTimer=setTimeout(()=>{if(conversation===s)stopConversation("Limite de 10 minutos atingido. Inicie outra conversa quando quiser.")},SESSION_MS);
    beginRecord(s);
  }
  function finishOp(v,text){
    if(op!==v)return;
    if(v.session){stopConversation(text);return}
    op=null;notice=text;
    if(typeof syncChatComposer==="function")syncChatComposer();
    sync();companionSync();
  }
  function cleanup(v){
    if(!v)return;
    clearTimeout(v.timer);
    if(v.processor){v.processor.onaudioprocess=null;try{v.processor.disconnect()}catch(e){}}
    for(const item of [v.source,v.mute])try{item?.disconnect()}catch(e){}
    for(const track of v.stream?.getTracks()||[])try{track.stop()}catch(e){}
    try{const done=v.context?.close();done?.catch(()=>{})}catch(e){}
    v.stream=null;v.context=null;v.processor=null;v.source=null;v.mute=null;
  }
  function cancel(silent=false){
    if(conversation){stopConversation(silent?"":"Conversa local encerrada.");return}
    pendingConsent=null;
    cancelTurn(silent);sync();
  }
  function cancelTurn(silent=false){
    const v=op;if(!v)return;
    op=null;cleanup(v);v.abort?.abort();
    if(v.state==="transcribing"){
      // Cancel the owned worker even if the audio POST is still being parsed.
      api("/api/local-voice/cancel","POST",{job_id:v.id}).catch(()=>{});
    }
    if(v.state==="speaking"){try{window.speechSynthesis.cancel()}catch(e){}}
    v.samples=[];v.total=0;
    notice=silent?"":"Turno local encerrado.";
    if(typeof syncChatComposer==="function")syncChatComposer();
    sync();companionSync();
  }
  function newId(){
    return Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,"0")).join("");
  }
  // Bounded average resampling to the fixed service format (16 kHz mono PCM16).
  function makeWav(blocks,total,rate){
    if(!Number.isFinite(rate)||rate<8000||rate>192000||total<1)throw Error("Gravação inválida.");
    const input=new Float32Array(total);
    let offset=0;for(const block of blocks){input.set(block.subarray(0,total-offset),offset);offset+=Math.min(block.length,total-offset)}
    const count=Math.min(TARGET_RATE*MAX_SECONDS,Math.floor(total*TARGET_RATE/rate));
    const result=new ArrayBuffer(44+2*count),view=new DataView(result);
    const tag=(at,value)=>{for(let i=0;i<value.length;i++)view.setUint8(at+i,value.charCodeAt(i))};
    tag(0,"RIFF");view.setUint32(4,36+2*count,true);tag(8,"WAVE");tag(12,"fmt ");
    view.setUint32(16,16,true);view.setUint16(20,1,true);view.setUint16(22,1,true);
    view.setUint32(24,TARGET_RATE,true);view.setUint32(28,TARGET_RATE*2,true);
    view.setUint16(32,2,true);view.setUint16(34,16,true);tag(36,"data");view.setUint32(40,2*count,true);
    const scale=rate/TARGET_RATE;
    for(let i=0;i<count;i++){
      const a=Math.floor(i*scale),b=Math.min(total,Math.max(a+1,Math.floor((i+1)*scale)));
      let value=0;for(let k=a;k<b;k++)value+=input[k];
      value=Math.max(-1,Math.min(1,value/Math.max(1,b-a)))||0;
      view.setInt16(44+i*2,Math.round(value<0?value*32768:value*32767),true);
    }
    const bytes=new Uint8Array(result);let binary="";
    for(let i=0;i<bytes.length;i+=16384)binary+=String.fromCharCode(...bytes.subarray(i,i+16384));
    return btoa(binary);
  }
  async function transcribe(v){
    if(op!==v||v.state!=="recording")return;
    v.state="transcribing";cleanup(v);setStatus("Microfone desligado. Transcrevendo somente neste computador…");
    let audio;
    try{
      audio=makeWav(v.samples,v.total,v.rate);v.samples=[];v.total=0;
      v.abort=new AbortController();v.timer=setTimeout(()=>{if(op===v){cancel(true);setStatus("A transcrição local excedeu o tempo de espera.")}},135000);
      const result=await api("/api/local-voice/transcribe","POST",{job_id:v.id,audio},v.abort.signal);
      if(op!==v||selected()!==v.key)return;
      clearTimeout(v.timer);
      const text=String(result.text||"").trim();
      if(!text){finishOp(v,"Nenhuma fala reconhecida. Grave outra vez.");return}
      if(v.session){await sendTurn(v,text);return}
      const draft=chatDraft(),combined=(draft?draft+" ":"")+text;
      setChatDraft(combined.slice(0,12000),false);
      finishOp(v,combined.length>12000?"Texto inserido até o limite do campo. Confira antes de enviar.":"Transcrição local pronta. Confira o texto e envie quando quiser.");
    }catch(error){if(op===v){clearTimeout(v.timer);finishOp(v,error.message||"Não foi possível transcrever.")}}
    finally{audio=null;v.samples=[];v.total=0}
  }
  async function record(){
    if(conversation)return;
    if(op?.state==="recording"){await transcribe(op);return}
    if(op||blocked()||!available()||selected()===null)return;
    return beginRecord();
  }
  async function beginRecord(session=null){
    if(op||blocked()||!available()||selected()===null||(session&&!alive(session)))return;
    if(session&&window.speechSynthesis.speaking){stopConversation("A voz do sistema ainda está falando. Inicie outro turno.");return}
    if(session&&session.turns>=MAX_TURNS){stopConversation("Limite de 20 turnos atingido. Inicie outra conversa quando quiser.");return}
    const v={id:newId(),key:selected(),state:"checking",samples:[],total:0,rate:0,session,voiceMs:0,silenceMs:0,elapsedMs:0,noise:.003};
    needsResource=false;
    op=v;setStatus("Conferindo a instalação do motor local…");
    try{
      const state=await api("/api/local-voice/status");
      if(op!==v)return;
      if(!state.ready){needsResource=true;finishOp(v,state.message||"Prepare o recurso Voz local.");return}
      setStatus("Aguardando autorização do microfone do sistema…");
      const stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true},video:false});
      if(op!==v){for(const t of stream.getTracks())t.stop();return}
      v.stream=stream;
      const Ctx=window.AudioContext||window.webkitAudioContext,ctx=new Ctx();
      v.context=ctx;await ctx.resume();
      if(op!==v){cleanup(v);return}
      v.rate=ctx.sampleRate;
      v.source=ctx.createMediaStreamSource(stream);v.processor=ctx.createScriptProcessor(4096,1,1);
      // A muted output keeps the graph processing without feeding the mic.
      v.mute=ctx.createGain();v.mute.gain.value=0;
      v.processor.onaudioprocess=event=>{
        if(op!==v||v.state!=="recording")return;
        const chunk=event.inputBuffer.getChannelData(0),remaining=Math.floor(v.rate*MAX_SECONDS)-v.total;
        if(remaining>0){const copy=new Float32Array(chunk.subarray(0,remaining));v.samples.push(copy);v.total+=copy.length}
        if(session){
          // Sustained voice plus silence ends the turn. No-speech timeout
          // ends the session rather than repeatedly sending noise.
          let energy=0;for(const sample of chunk)energy+=sample*sample;
          const rms=Math.sqrt(energy/Math.max(1,chunk.length)),ms=1000*chunk.length/v.rate;
          v.elapsedMs+=ms;
          const threshold=Math.max(.012,Math.min(.045,v.noise*3));
          if(rms>=threshold){v.voiceMs+=ms;v.silenceMs=0}
          else{v.silenceMs+=ms;if(v.voiceMs<120)v.noise=.94*v.noise+.06*rms}
          if(v.voiceMs>=120&&v.silenceMs>=1250){transcribe(v);return}
          if(v.voiceMs<120&&v.elapsedMs>=12000){stopConversation("Nenhuma fala detectada. Inicie outra conversa quando quiser.");return}
        }
        if(v.total>=Math.floor(v.rate*MAX_SECONDS)){
          if(session&&v.voiceMs<120)stopConversation("Nenhuma fala detectada.");
          else transcribe(v);
        }
      };
      v.source.connect(v.processor);v.processor.connect(v.mute);v.mute.connect(ctx.destination);
      v.state="recording";setStatus(session?"Ouvindo localmente… faça uma pausa para concluir o turno.":"Gravando localmente… clique em Parar e transcrever.");
      v.timer=setTimeout(()=>{if(op===v&&v.state==="recording"){if(session&&v.voiceMs<120)stopConversation("Nenhuma fala detectada.");else transcribe(v)}},MAX_SECONDS*1000);
    }catch(error){if(op===v){cleanup(v);finishOp(v,error.name==="NotAllowedError"?"O sistema não autorizou o microfone.":"Não foi possível abrir o microfone local.")}}
  }
  async function sendTurn(v,text){
    const s=v.session;
    if(!alive(s)||op!==v){if(conversation===s)stopConversation();return}
    v.state="processing";s.state="processing";s.turns++;
    // Only the exact recognized text is passed to the text-only transport.
    // No command router, computer actions or audio leave the local service.
    setChatDraft(text.slice(0,12000),false);setStatus("Microfone desligado. Preparando a resposta…");
    try{
      const response=await window.PatyLocalVoiceTransport.send(text,{
        active:()=>alive(s)&&op===v,
        signal:s.abort.signal,
        onChat:key=>{if(conversation===s){s.key=key;v.key=key}},
        onJob:(id,job_id)=>{
          if(alive(s)&&op===v)s.job={id,job_id};
          else api("/api/chat/cancel","POST",{id,job_id}).catch(()=>{});
        }
      });
      if(!alive(s)||op!==v){if(conversation===s)stopConversation();return}
      s.job=null; speakReply(v,response);
    }catch(error){if(conversation===s){stopConversation(error.message||"Não foi possível concluir a conversa.");}}
  }
  function speakReply(v,text){
    const s=v.session,voice=localVoice();
    if(!alive(s)||op!==v)return;
    if(!voice||typeof text!=="string"||!text.trim()){stopConversation("Não foi possível ler a resposta com uma voz local.");return}
    v.state="speaking";s.state="speaking";
    setStatus("Paty está falando com uma voz local. Microfone desligado.");
    try{
      const u=new SpeechSynthesisUtterance(chatNaturalText(text).slice(0,12000));
      u.voice=voice;u.lang=voice.lang||"pt-BR";u.rate=window.PatyVoicePrefs?.rate?.()||1;
      u.onend=()=>{
        if(!alive(s)||op!==v)return;
        clearTimeout(v.timer);op=null;s.state="checking";
        setStatus("Preparando o próximo turno de voz…");
        s.nextTimer=setTimeout(()=>{if(alive(s))beginRecord(s)},400);
      };
      u.onerror=()=>{if(conversation===s)stopConversation("A voz local não conseguiu reproduzir a resposta.")};
      window.speechSynthesis.speak(u);
      v.timer=setTimeout(()=>{if(conversation===s&&op===v)stopConversation("A leitura local excedeu o tempo de espera.")},120000);
    }catch(error){stopConversation("A voz local está indisponível.")}
  }
  function speakLast(){
    if(conversation)return;
    if(op?.state==="speaking"){cancel();return}
    const voice=localVoice(),message=reply();
    if(op||blocked()||selected()===null||!voice||!message||window.speechSynthesis.speaking)return;
    const v={id:newId(),key:selected(),state:"speaking",samples:[],total:0};
    op=v;setStatus("Lendo a resposta com voz portuguesa local. O microfone está desligado.");
    try{
      const u=new SpeechSynthesisUtterance(chatNaturalText(message.text).slice(0,12000));
      u.voice=voice;u.lang=voice.lang||"pt-BR";u.rate=window.PatyVoicePrefs?.rate?.()||1;
      u.onend=()=>{if(op===v){clearTimeout(v.timer);finishOp(v,"Leitura concluída. Grave o próximo turno quando quiser.")}};
      u.onerror=()=>{if(op===v){clearTimeout(v.timer);finishOp(v,"A voz local não conseguiu reproduzir a resposta.")}};
      window.speechSynthesis.speak(u);v.timer=setTimeout(()=>{if(op===v){cancel(true);setStatus("Leitura local encerrada por tempo limite.")}},120000);
    }catch(error){finishOp(v,"A voz local está indisponível.")}
  }
  // Capture phase blocks concurrent cloud/browser microphone use or sending
  // while the local mic/transcriber is active. No automatic fallback to cloud.
  document.addEventListener("click",event=>{
    const b=event.target.closest?.("button");if(!b)return;
    if(b.dataset.localVoice){
      event.preventDefault();event.stopPropagation();
      if(b.dataset.localVoice==="record")record();
      else if(b.dataset.localVoice==="cancel")cancel();
      else if(b.dataset.localVoice==="speak")speakLast();
      else if(b.dataset.localVoice==="talk")startConversation();
      else if(b.dataset.localVoice==="confirm-talk")confirmConversation();
      else if(b.dataset.localVoice==="decline-talk"){pendingConsent=null;setStatus("Conversa local cancelada.")}
      else if(b.dataset.localVoice==="resource"){cancel(true);navigate("resources")}
      return;
    }
    if((op||conversation)&&["chat-send","chat-dictate","chat-voice","realtime-toggle","chat-speak"].includes(b.dataset.action)){
      event.preventDefault();event.stopImmediatePropagation();setStatus("Encerre o turno local antes de usar outra ação de voz ou enviar.");
    }
  },true);
  document.addEventListener("keydown",event=>{
    if((op||conversation)&&event.target.id==="chatInput"&&event.key==="Enter"&&!event.shiftKey){event.preventDefault();event.stopImmediatePropagation()}
  },true);
  document.addEventListener("visibilitychange",()=>{if(document.hidden)cancel(true);else mount()});
  window.addEventListener("pagehide",()=>cancel(true));
  window.speechSynthesis?.addEventListener?.("voiceschanged",sync);
  window.PatyLocalVoice={mount,sync,record,cancel,speakLast,startConversation,open:()=>{if(page!=="chat")navigate("chat");mount();return record()},stop:()=>cancel(true),busy:()=>Boolean(op||conversation),state:()=>op?.state||conversation?.state||null,makeWav};
  const host=el("content");
  if(host&&window.MutationObserver){
    observer=new window.MutationObserver(()=>{
      if((op&&selected()!==op.key)||(conversation&&!alive(conversation)))cancel(true);
      if(selected()!==null&&!el("localVoiceRecord"))mount();
    });observer.observe(host,{childList:true,subtree:true});
  }
  mount();
  // The Central can update individual composer controls during normal refresh.
  // Refresh only small local status properties, never restart the microphone.
  setInterval(()=>{if(!document.hidden){mount();sync()}},500);
})();
