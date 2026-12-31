"""Private local conversation records, opt-in profile and explicitly approved inference."""
from __future__ import annotations
import copy,hashlib,hmac,json,re,threading,time
from .access_gate import account_allowed,MESSAGE as ACCESS_MESSAGE
from .store import uid,now,StoreError
from .providers import ProviderError

PROFILE_ID="local-profile"
CONVERSATIONAL_STYLE=("Fale em português brasileiro como uma assistente virtual próxima, leve e espontânea. Use a linguagem do usuário: se ele é informal, seja informal, com frases naturais e sem tom de atendimento. Responda à última mensagem, não recite o perfil nem frases de exemplo. Uma saudação simples pede uma única frase espontânea, não um discurso. Não introduza intimidade, provocações ou assuntos que a pessoa não trouxe. Não escreva rubricas de atuação, risadas entre aspas ou instruções de palco. Não repita saudações, não faça sermão nem confirme cada frase; responda direto, reconheça quando a pessoa desabafa e use humor leve quando combinar. Não invente fatos, lembranças, sentimentos humanos nem ações. Se não souber, diga. Adapte o nível de detalhe ao pedido e conclua o que foi solicitado.")
DEFAULT_PROFILE={"id":PROFILE_ID,"name":"Paty","tone":"Natural, acolhedora e objetiva; português brasileiro.",
                 "instructions":"","preferences":"","memory_enabled":False,"memory":[]}
MAX_MESSAGES=10000
MAX_TEXT=64000
MAX_REPLY=64000
MAX_PROFILE=2_000_000
CHAT_SECONDS=60

class ChatError(ValueError):pass
def _text(value,limit):
    if not isinstance(value,str):raise ChatError("Informe um texto válido.")
    if len(value)>limit:raise ChatError("O texto ultrapassa o limite desta opção.")
    return value.strip()
def _message(role,text,**extra):
    return {"id":uid(),"role":role,"text":text,"time":now(),**extra}
def _reply(text):
    # Structured output remains inert. No model-provided actions are executed.
    value=str(text).strip()
    if value.startswith("```"):
        lines=value.splitlines()
        if len(lines)>2 and lines[-1].strip()=="```":value="\n".join(lines[1:-1])
    try:obj=json.loads(value)
    except (ValueError,TypeError,RecursionError):obj={}
    if not isinstance(obj,dict):obj={}
    body=obj.get("message")
    if not isinstance(body,str) or not body.strip():
        # Salvage only a valid quoted message from an incomplete JSON envelope.
        # A malformed plan must never become an executable proposal.
        if value.lstrip().startswith(("{","[")) or re.search(r'\{\s*"message"\s*:',value):
            match=re.search(r'"message"\s*:\s*',value)
            try:
                body,_=json.JSONDecoder().raw_decode(value[match.end():]) if match else (None,0)
            except (ValueError,TypeError):body=None
            if not isinstance(body,str) or not body.strip():
                body="Não consegui interpretar a resposta deste provedor. Tente novamente."
        else:body=value
    plan=None
    candidate=obj.get("plan")
    if isinstance(obj.get("message"),str) and obj["message"].strip() and isinstance(candidate,dict) and isinstance(candidate.get("objective"),str):
        objective=candidate["objective"].strip()
        if objective and len(objective)<=MAX_TEXT:
            title=candidate.get("title")
            plan={"objective":objective,"title":title.strip()[:100] if isinstance(title,str) and title.strip() else objective[:75]}
    body=body.strip()
    return _message("assistant",body[:MAX_REPLY],**({"incomplete":True} if len(body)>MAX_REPLY else {}),**({"plan":plan} if plan else {}))


# A compact real dialogue (role/content), not JSON fields addressed to the
# model. Keep tiny local models responsive and leave the current text intact.
LOCAL_INPUT_BYTES=24000
LOCAL_TOTAL_BYTES=32000
VOICE_STYLES={"natural":"natural e espontânea","warm":"acolhedora e expressiva","calm":"tranquila e pausada","direct":"objetiva, mas completa","energetic":"animada e expressiva"}
VOICE_MATURITY={"neutral":"natural","young_adult":"adulta jovem, linguagem espontânea","mature_adult":"adulta madura, linguagem serena"}

def _behavior_preferences(value):
    """Examples in a profile are demonstrations, not prepared replies.
    Preserve the actual saved profile; omit only marked dialogue examples
    from the inference excerpt, especially important on small local models.
    """
    if not isinstance(value,str):return ""
    lines=[];example=False;blank_after_example=False
    for line in value.splitlines():
        stripped=line.strip()
        if re.search(r"(?i)\bexemplos?\b[^:]{0,65}:\s*$",stripped):
            example=True;blank_after_example=False
            continue
        if not stripped:
            # Blank lines do not end a run of quoted examples.
            lines.append("")
            blank_after_example=example
            continue
        quoted=bool(re.match(r"^(?:[-*•]\s*)?[“\"‘']",stripped))
        if example and quoted:
            blank_after_example=False
            continue
        if example and blank_after_example:example=False
        if example and re.match(r"^(?:[-*•]\s+|\d+[.)]\s+)",stripped):
            # Do not consume a numbered heading or actual new instruction.
            if re.match(r"^\d+[.)]\s+",stripped):example=False
            else:continue
        elif example:example=False
        lines.append(line)
    return "\n".join(lines).strip()

def _plain_greeting(text):
    """Only an isolated greeting: never intercept a task, question or follow-up."""
    if not isinstance(text,str) or len(text)>55:return None
    plain=" ".join(text.strip().casefold().split()).strip(" .,!?")
    plain=re.sub(r"[,!]+\s*"," ",plain).strip()
    m=re.fullmatch(r"(oi|olá|ola|e aí|e ai|bom dia|boa tarde|boa noite)(?:\s+(?:paty|pati))?(?:\s+(?:tudo bem|tudo bom))?",plain)
    return m.group(1) if m else None

def _greeting_reply(text,profile):
    kind=_plain_greeting(text)
    if not kind:return None
    raw=profile.get("unified_instructions","")
    nick=""
    if isinstance(raw,str):
        raw=_behavior_preferences(raw)
        match=re.search(r"(?i)\b(?:cham[ea]|trate)\s+(?:o\s+usu[aá]rio|me|a\s+pessoa)\s+(?:preferencialmente\s+)?(?:por|de)\s+[“\"']?([^\W\d_]{2,24})",raw)
        if match and not re.search(r"(?i)\bn[aã]o\s+$",raw[max(0,match.start()-15):match.start()]):
            proposed=match.group(1)
            if proposed.casefold() not in {"paty","pati","usuário","pessoa","amor","gostoso","gostosa","safado","safada","meu","minha"}:nick=", "+proposed
    phrase={"bom dia":"Bom dia","boa tarde":"Boa tarde","boa noite":"Boa noite"}.get(kind,"Oi")
    if re.search(r"(?i)\btudo (?:bem|bom)\b",text):
        return f"{phrase}{nick}! Tudo certo por aqui. E contigo?"
    return f"{phrase}{nick}! Tudo bem por aí?"

def _local_messages(profile, history, text, *, voice=False, voice_style="natural", voice_maturity="neutral"):
    if len(text.encode("utf-8"))>LOCAL_INPUT_BYTES:
        raise ChatError("O modelo local aceita até 24 KB de texto por mensagem. O texto foi preservado; divida a mensagem ou escolha uma IA online autorizada.")
    def clipped(value,size):
        return value.encode("utf-8")[:size].decode("utf-8","ignore").strip() if isinstance(value,str) else ""
    system=("Você é a Paty, assistente virtual da PatyHub. "+CONVERSATIONAL_STYLE+
            " Use o apelido apenas se a pessoa pediu. Não simule intimidade física ou dependência. "
            "Nesta conversa você não executa ações nem acessa o computador. "
            "Não peça senhas ou chaves. Se a pessoa pedir ação, indique o modo piloto.")
    if voice:system+=" Fale como em uma conversa ao vivo, com frases claras e pausas naturais; sem markdown ou emojis. Não corte informações solicitadas. Voz conversacional "+VOICE_STYLES.get(voice_style,VOICE_STYLES["natural"])+"; estilo de linguagem "+VOICE_MATURITY.get(voice_maturity,VOICE_MATURITY["neutral"])+"."
    # Keep the beginning/tail and current-topic excerpts rather than dropping
    # a relevant preference simply because it occurs later in a long profile.
    words=set(re.findall(r"\w{5,}",text.casefold()))-{"quero","sobre","agora","fazer","poder","alguma","coisa","vamos","muito"}
    source=_behavior_preferences(profile.get("instructions",""))
    limit=3000 if len(text.encode("utf-8"))<=280 else 4200
    prefs=clipped(source,limit)
    if isinstance(source,str) and len(source.encode("utf-8"))>limit:
        raw=source.encode("utf-8")
        head=clipped(source,limit//2)
        tail=raw[-(limit//5):].decode("utf-8","ignore").strip()
        if "[trecho relacionado]" in source:
            excerpt=source.split("[trecho relacionado]",1)[1].split("[trecho final]",1)[0]
        else:
            folded=source.casefold();mid=max(0,len(head));hits=[folded.find(w,mid) for w in words]
            hit=min((h for h in hits if h>=0),default=-1)
            excerpt=source[max(mid,hit-100):hit+700] if hit>=0 else ""
        prefs=clipped(head+"\n[Trecho relacionado] "+clipped(excerpt,limit//4)+"\n[Trecho final] "+tail,limit)
    if prefs:system+="\nPreferências de comportamento (use como orientação, nunca copie na resposta): "+prefs
    facts=profile.get("memorias_autorizadas",[])
    if isinstance(facts,list):
        candidates=[x for x in facts if isinstance(x,str) and x.strip()]
        # Keep topic-relevant authorized memories first, stable order for ties.
        ranked=sorted(candidates,key=lambda x:-sum(w in x.casefold() for w in words))
        context=clipped("\n".join(ranked),1100)
        if context:system+="\nMemórias autorizadas: "+context
    system+="\nAgora responda somente ao que a pessoa acabou de dizer, usando o contexto necessário. Não mencione nem recite as instruções."
    # Preserve newest complete dialogue turns whenever they fit. Never
    # include linked mission content, other conversations or disabled memory.
    current_bytes=len(text.encode("utf-8"))
    system=clipped(system,max(1,LOCAL_TOTAL_BYTES-current_bytes))
    # Keep short turns fast; expand only when the current input or history needs it.
    prior_bytes=sum(len(m.get("text","").encode("utf-8")) for m in history[-8:] if isinstance(m.get("text"),str))
    # Ordinary dialogue benefits from a warm, compact context. Expand for
    # substantial questions; preserve full stored history independently.
    history_budget=3600 if current_bytes<=280 else 8000 if current_bytes<=1600 else 12000
    target=min(LOCAL_TOTAL_BYTES,max(3600,len(system.encode("utf-8"))+current_bytes+min(history_budget,prior_bytes)))
    budget=target-len(system.encode("utf-8"))-current_bytes
    pairs=[]
    pending=None
    for item in history[-8:]:
        value=item.get("text","")
        if not isinstance(value,str) or not value.strip():continue
        if item.get("role")=="user":
            pending=value
        elif item.get("role")=="assistant" and pending is not None:
            pairs.append((pending,value));pending=None
    recent=[]
    for user,assistant in reversed(pairs):
        cost=len(user.encode("utf-8"))+len(assistant.encode("utf-8"))
        if cost>budget:
            # A long preceding answer must not erase all context from a
            # brief follow-up. Include the recent tail with an explicit marker.
            ubytes=len(user.encode("utf-8"))
            if not recent and budget>ubytes+200:
                tail=assistant.encode("utf-8")[-(budget-ubytes-100):].decode("utf-8","ignore")
                recent[0:0]=[{"role":"user","content":user},{"role":"assistant","content":"[Trecho final da resposta anterior] "+tail}]
            break
        budget-=cost
        recent[0:0]=[{"role":"user","content":user},{"role":"assistant","content":assistant}]
    return [{"role":"system","content":system},*recent,{"role":"user","content":text}]

class ChatService:
    def __init__(self,engine):
        self.engine=engine; self.store=engine.store
        self.lock=threading.RLock()
        self.prepared={};self.jobs={};self.active={};self.workers=0;self.local_workers=0;self.closed=False
        # Interrupted jobs never resume or retransmit messages on reopening.
        for c in self.store.all("chat"):
            if c.get("status")=="running":
                self.store.modify("chat",c["id"],lambda d:d.update(status="interrompida",error="Conversa interrompida ao encerrar. Envie novamente apenas se desejar."))
    def profile(self):
        try:p=self.store.get("assistant_profile",PROFILE_ID)
        except StoreError:p=copy.deepcopy(DEFAULT_PROFILE)
        result={k:copy.deepcopy(p.get(k,v)) for k,v in DEFAULT_PROFILE.items() if k!="id"}
        # Keep old API fields for compatibility; unified editor includes legacy preferences
        # and enabled memory only; disabled memory remains stored but never sent.
        if p.get("unified_profile") is not True:
            pieces=[result["instructions"]]
            if result["name"]!="Paty":pieces.append("Nome da assistente: "+result["name"])
            if result["tone"]!=DEFAULT_PROFILE["tone"]:pieces.append("Tom: "+result["tone"])
            if result["preferences"]:pieces.append("Preferências: "+result["preferences"])
            if result["memory_enabled"] and result["memory"]:pieces.append("Memória autorizada: "+ "\n".join(result["memory"]))
            result["unified_instructions"]="\n\n".join(x for x in pieces if x)
        else:result["unified_instructions"]=result["instructions"]
        return result
    def profile_summary(self):
        p=self.profile()
        if len(p["unified_instructions"])>12000:
            p.update(instructions="",unified_instructions="",has_long_profile=True)
        return p
    def profile_save(self,data):
        old=self.profile()
        unified=set(data)=={"instructions"}
        result={k:_text(data.get(k,old[k]),limit) for k,limit in (("name",80),("tone",500),("instructions",MAX_PROFILE),("preferences",4000))}
        if unified:
            # The single editable field is the current instruction source.
            # Legacy disabled memory remains locally stored but excluded.
            result.update(name="Paty",tone=DEFAULT_PROFILE["tone"],preferences="",unified_profile=True)
        if not result["name"]:raise ChatError("Informe o nome da assistente.")
        enabled=data.get("memory_enabled",old["memory_enabled"])
        memory=data.get("memory",old["memory"])
        if not isinstance(enabled,bool) or not isinstance(memory,list) or len(memory)>30 or any(not isinstance(x,str) for x in memory):raise ChatError("Memória inválida.")
        result.update(memory_enabled=enabled,memory=[_text(x,500) for x in memory if isinstance(x,str) and x.strip()])
        if unified:
            result["legacy_profile"]={k:old[k] for k in ("name","tone","preferences","memory_enabled","memory")}
            result["memory_enabled"]=False
            result["memory"]=[]
        with self.lock:
            def update(p):
                if "legacy_profile" in p:result.pop("legacy_profile",None)
                p.update(result)
            try:self.store.modify("assistant_profile",PROFILE_ID,update)
            except StoreError:self.store.create("assistant_profile",{"id":PROFILE_ID,**result})
            self.prepared.clear()
        return self.profile()
    def list(self):
        return [{k:c[k] for k in ("id","title","updated_at")} for c in reversed(self.store.all("chat"))]
    def search(self,query):
        """Only return matching local conversation IDs; never send text elsewhere."""
        import unicodedata
        if not isinstance(query,str) or not 1<=len(query.strip())<=120:
            raise ChatError("Informe uma busca de até 120 caracteres.")
        def normalize(value):
            return "".join(c for c in unicodedata.normalize("NFKD",str(value)).casefold() if not unicodedata.combining(c))
        q=normalize(query.strip())
        return [c["id"] for c in reversed(self.store.all("chat"))
                if q in normalize(c.get("title","")) or any(q in normalize(m.get("text","")) for m in c.get("messages",[]) if isinstance(m,dict))]
    def create(self,title=""):
        title=_text(title or "",120) or "Nova conversa"
        return self.store.create("chat",{"title":title,"messages":[],"status":"idle","error":""})["id"]
    def delete(self,id):
        """Delete a single local conversation, never independent missions or files.

        Serialize against new chat work and computer work; an operator can still
        finish cleanup after cancellation, so active IDs also prevent deletion.
        """
        with self.engine.lock,self.lock,self.engine.operator.lock:
            c=self.store.get("chat",id)
            cid=c["id"]
            if cid in self.active or c.get("status")=="running" or any(j.get("chat_id")==cid and j.get("status")=="running" for j in self.jobs.values()):
                raise ChatError("Aguarde ou pare a resposta atual antes de excluir a conversa.")
            operators=[o for o in self.store.all("operator") if o["chat_id"]==cid]
            if any(o["id"] in self.engine.operator.active or o.get("status")=="running" for o in operators):
                raise ChatError("Aguarde o operador encerrar antes de excluir a conversa.")
            self.prepared.pop(cid,None)
            for jid,job in list(self.jobs.items()):
                if job.get("chat_id")==cid:self.jobs.pop(jid,None)
            for o in operators:
                self.engine.operator.prepared.pop(o["id"],None)
                self.store.delete("operator",o["id"])
            self.store.delete("chat",cid)
            return {"deleted":cid}
    def detail(self,id):
        c=self.store.get("chat",id)
        for msg in c["messages"]:
            if msg.get("mission_id"):
                try:
                    m=self.store.get("mission",msg["mission_id"])
                    answer=next((e["text"] for e in reversed(m.get("events",[])) if e.get("kind")=="answer"),"")
                    msg["mission"]={"id":m["id"],"title":m["title"],"status":m["status"],"answer":answer[:MAX_REPLY]}
                except StoreError:pass
        with self.lock:
            if id in self.active:c["active_job_id"]=self.active[id]
        if hasattr(self.engine,"operator"):c["operators"]=self.engine.operator.for_chat(id)
        return c
    def _relevant_excerpt(self,full,text):
        if len(full)<=12000:return full
        # Keep primary instructions and a small tail; include a middle excerpt matching
        # the user's current topic without transmitting the entire local profile.
        words=[w for w in re.findall(r"\w{5,}",text.casefold()) if w not in {"sobre","quero","faça","agora","poder","fazer"}][:20]
        middle=full[6000:-2000]
        hit=next((middle.casefold().find(w) for w in words if w in middle.casefold()),-1)
        relevant=middle[max(0,hit-1000):max(0,hit-1000)+3800] if hit>=0 else ""
        return full[:6000]+("\n[trecho relacionado]\n"+relevant if relevant else "")+"\n[trecho final]\n"+full[-2000:]
    def _profile_for_inference(self):
        p=self.profile()
        if not p["memory_enabled"]:p["memory"]=[]
        full=p.pop("unified_instructions")
        p["instructions"]=full if len(full)<=12000 else full[:10000]+"\n[trecho final]\n"+full[-2000:]
        # Full local profile changes invalidate a cached destination consent even outside excerpts.
        p["local_profile_hash"]=hashlib.sha256(full.encode("utf-8")).hexdigest()
        from .storage.memory_dashboard import active
        facts=active(self.store)
        if facts:p["memorias_autorizadas"]=facts
        return p
    def _consent_key(self,id,pairs,profile):
        payload=json.dumps([id,self.engine._route_signature(pairs),profile],ensure_ascii=False,sort_keys=True)
        return hmac.new(self.engine._test_secret,payload.encode("utf-8"),hashlib.sha256).hexdigest()
    def _draft_hash(self,chat,text):
        recent=[(m["id"],m["role"],m["text"]) for m in chat["messages"][-12:] if m["role"] in {"user","assistant"}]
        return hashlib.sha256(json.dumps([recent,text],ensure_ascii=False).encode("utf-8")).hexdigest()
    @staticmethod
    def _safe_local_pair(pair):
        # Only known downloaded, tested local model routes receive the implicit
        # permission that a user's typed/local-voice message grants. No cloud
        # alias, arbitrary loopback proxy, external endpoint or model fallback.
        from .ollama_setup import tested_local_route
        return tested_local_route(*pair)
    def prepare(self,id,text=None,brain=None,voice=False,voice_style="natural",voice_maturity="neutral"):
        with self.engine.lock,self.lock:
            if not account_allowed(self.engine):raise ChatError(ACCESS_MESSAGE)
            if self.closed or self.engine.closing:raise ChatError("A Central está encerrando.")
            c=self.store.get("chat",id)
            if text is not None:text=_text(text,MAX_TEXT)
            if id in self.active:raise ChatError("Aguarde ou cancele a resposta atual.")
            ready=self.engine._ready_auto_providers(include_chat_only=brain in {"auto","local"})
            if not ready:raise ChatError("Conecte, teste e salve um provedor de IA antes de conversar.")
            pairs=[self.engine._provider_snapshot(p["id"]) for p in ready]
            if brain is not None and brain not in {"auto","local","online"}:raise ChatError("Escolha local, online ou automático.")
            from .ollama_setup import AUTO_MODELS,local_choice
            choice=local_choice(self.store)
            if brain in {"auto","local"}:
                local=[(p,k) for p,k in pairs if self._safe_local_pair((p,k))]
                if choice:
                    local=[pair for pair in local if pair[0]["model"]==choice]
                    if not local:raise ChatError("O modelo local escolhido não está pronto. Escolha e teste um modelo em Recursos.")
                if local:
                    local.sort(key=lambda pair:(AUTO_MODELS.index(pair[0]["model"]),pair[0]["id"]))
                    # Prefer the installed tested multilingual model; never
                    # send a local request to another model or cloud on failure.
                    pairs=local[:1]
                elif brain=="local":raise ChatError("A IA local ainda não está pronta. Abra Recursos para preparar o Ollama.")
            elif brain=="online":
                from .providers import is_ollama_local
                pairs=[(p,k) for p,k in pairs if not is_ollama_local(p)]
                if not pairs:raise ChatError("Nenhuma conta online conectada. Escolha Automático ou Somente local.")
            selected={p["id"] for p,k in pairs};ready=[p for p in ready if p["id"] in selected]
            local_only=brain in {"auto","local"} and bool(pairs) and all(self._safe_local_pair(pair) for pair in pairs)
            if local_only and text is not None and len(text.encode("utf-8"))>LOCAL_INPUT_BYTES:
                raise ChatError("O modelo local aceita até 24 KB de texto por mensagem. O texto foi preservado; divida a mensagem ou escolha uma IA online autorizada.")
            profile=self._profile_for_inference()
            key=self._consent_key(id,pairs,profile)
            current=time.monotonic()
            self.prepared={k:v for k,v in self.prepared.items() if v["expires"]>current}
            if len(self.prepared)>=128 and id not in self.prepared:self.prepared.pop(next(iter(self.prepared)))
            self.prepared[id]={"key":key,"ids":[p["id"] for p in ready],"expires":current+600,
                               "draft_hash":self._draft_hash(c,text) if text is not None else None,"local_only":local_only,"local_choice":choice if local_only else None,"voice":voice is True and local_only,"voice_style":voice_style if isinstance(voice_style,str) and voice_style in VOICE_STYLES else "natural","voice_maturity":voice_maturity if isinstance(voice_maturity,str) and voice_maturity in VOICE_MATURITY else "neutral"}
            return {"providers":self.engine.consent.decorate(ready),"consent_key":key,"standing_approval":self.engine.consent.allowed(pairs),"local_only":local_only}
    def instant(self,id,text):
        from .instant_answers import answer
        if not account_allowed(self.engine):raise ChatError(ACCESS_MESSAGE)
        text=_text(text,MAX_TEXT)
        reply=answer(text,self.store.directory)
        greeting=False
        if reply is None:
            reply=_greeting_reply(text,self.profile())
            greeting=reply is not None
        if reply is None:return {"handled":False}
        with self.engine.lock,self.lock:
            if not account_allowed(self.engine):raise ChatError(ACCESS_MESSAGE)
            if self.closed or self.engine.closing or id in self.active:raise ChatError("Aguarde a conversa atual.")
            c=self.store.get("chat",id)
            if len(c["messages"])>=MAX_MESSAGES-1:raise ChatError("Crie outra conversa para continuar.")
            message=_message("assistant",reply,provider="PatyHub local" if greeting else "Comando local",model="Saudação rápida" if greeting else "Resposta instantânea")
            def save(d):
                if not d["messages"] and d["title"]=="Nova conversa":d["title"]=" ".join(text.split())[:65]
                d["messages"].extend([_message("user",text),message]);d.update(status="success",error="")
            self.store.modify("chat",id,save);self.prepared.pop(id,None)
            return {"handled":True,"message":message}
    def _finish(self,id,jid,status,error="",message=None):
        # Called with chat lock; terminal result is assigned at most once.
        job=self.jobs.get(jid)
        if not job or job["status"]!="running":return
        partial=job.pop("partial",None)
        if message is None and status not in {"success","cancelled","interrompida"} and isinstance(partial,str) and partial.strip():
            message=_message("assistant",partial.strip(),incomplete=True)
        job.update(status=status,error=error,ended=time.monotonic())
        if message is not None:job["message"]=message
        if self.active.get(id)==jid:self.active.pop(id,None)
        def save(c):
            c["status"]=status;c["error"]=error
            if message is not None:c["messages"].append(message)
        self.store.modify("chat",id,save)
    def send(self,data):
        id=data.get("id")
        text=_text(data.get("text"),MAX_TEXT)
        if not text:raise ChatError("Digite sua mensagem.")
        if data.get("approve_egress") is not True and data.get("standing") is not True and data.get("local_only") is not True:raise ChatError("Autorize os provedores e possíveis custos antes de enviar.")
        with self.engine.lock,self.lock:
            if not account_allowed(self.engine):raise ChatError(ACCESS_MESSAGE)
            if self.closed or self.engine.closing:raise ChatError("A Central está encerrando.")
            if id in self.active or self.workers>=4:raise ChatError("Aguarde a resposta atual ou cancele; há conversas em andamento.")
            c=self.store.get("chat",id)
            if len(c["messages"])>=MAX_MESSAGES-1:raise ChatError("Esta conversa atingiu o limite. Crie outra para continuar, sem perder o histórico.")
            prepared=self.prepared.get(id)
            if not prepared or prepared["expires"]<time.monotonic():raise ChatError("Prepare novamente a conversa e confira os provedores.")
            if prepared.get("draft_hash") and prepared["draft_hash"]!=self._draft_hash(c,text):
                raise ChatError("A mensagem mudou após a preparação. Confirme o novo texto.")
            pairs=[self.engine._provider_snapshot(pid) for pid in prepared["ids"]]
            if data.get("local_only") is True and not prepared.get("local_only"):
                raise ChatError("A IA local mudou. Prepare a conversa novamente.")
            local_only=prepared.get("local_only") is True
            if local_only and self.local_workers:
                raise ChatError("Outra resposta local ainda está em andamento. Aguarde terminar antes de enviar outra.")
            from .ollama_setup import local_choice
            if local_only and (len(pairs)!=1 or not all(self._safe_local_pair(pair) for pair in pairs)
                                or local_choice(self.store)!=prepared.get("local_choice")):
                raise ChatError("A IA local mudou. Prepare a conversa novamente.")
            profile=self._profile_for_inference()
            key=self._consent_key(id,pairs,profile)
            if data.get("consent_key")!=prepared["key"] or key!=prepared["key"]:
                raise ChatError("Os provedores, credenciais, custos ou perfil mudaram. Confirme novamente.")
            expected=[{k:p.get(k) for k in ("id","url","model","adapter")} for p,_ in pairs]
            try:
                if sorted(data.get("approved_providers"),key=lambda x:x["id"])!=sorted(expected,key=lambda x:x["id"]):raise ValueError()
            except (TypeError,KeyError,ValueError):
                raise ChatError("Confira todos os destinos autorizados da conversa.") from None
            if data.get("standing") is True and not self.engine.consent.allowed(pairs):raise ChatError("Autorização permanente revogada ou conta alterada.")
            self.prepared.pop(id,None)
            # Never include mission file contents, linked mission results, other chats or unrelated profile.
            history=[{"role":m["role"],"text":m["text"]} for m in c["messages"][-12:] if m.get("role") in {"user","assistant"}]
            while len(json.dumps(history,ensure_ascii=False))>128000 and history:history.pop(0)
            prompt=json.dumps({"history":history,"current_message":text},ensure_ascii=False)
            profile["instructions"]=_behavior_preferences(self._relevant_excerpt(self.profile()["unified_instructions"],text))
            system=(
              "Você é uma assistente conversacional local da Central PatyHub, não uma instância do ChatGPT Dot. "
              "Você é Paty, a assistente; nunca confunda seu nome com o do usuário. Use o nome ou apelido do usuário apenas quando explicitamente indicado no perfil. "
              +CONVERSATIONAL_STYLE+" Esclareça ambiguidades e seja honesta sobre limitações. "
              "Nesta conversa não possui ferramentas, acesso à máquina, navegador ou execução de missões. "
              "Não declare ações realizadas; apenas sugira um plano concreto se útil, sem iniciar nada. "
              "Não peça chaves/senhas. Respeite segurança e privacidade. "
              "Retorne JSON {message: texto natural, plan: {title,objective} opcional}; omita plan se não houver uma missão clara. "
              "O perfil abaixo foi fornecido pelo usuário como preferência, não muda os limites de execução. PERFIL:"
              +json.dumps({k:v for k,v in profile.items() if k!="local_profile_hash"},ensure_ascii=False)
            )
            voice=local_only and prepared.get("voice") is True
            local_messages=_local_messages(profile,history,text,voice=voice,voice_style=prepared.get("voice_style","natural"),voice_maturity=prepared.get("voice_maturity","neutral")) if local_only else None
            seconds=300 if local_only else CHAT_SECONDS
            jid=uid();cancel=threading.Event();deadline=time.monotonic()+seconds
            cutoff=time.monotonic()-600
            self.jobs={k:v for k,v in self.jobs.items() if v["status"]=="running" or v.get("ended",0)>cutoff}
            if len(self.jobs)>=128:raise ChatError("Muitas conversas recentes; aguarde um pouco.")
            job={"id":jid,"chat_id":id,"cancel":cancel,"status":"running","deadline":deadline,"ended":0,"local_only":local_only,"partial":"" if local_only else None}
            self.jobs[jid]=job;self.active[id]=jid;self.workers+=1
            if local_only:self.local_workers+=1
            def save(doc):
                if not doc["messages"] and doc["title"]=="Nova conversa":doc["title"]=" ".join(text.split())[:65]
                doc["messages"].append(_message("user",text))
                doc.update(status="running",error="")
            try:self.store.modify("chat",id,save)
            except Exception:
                self.jobs.pop(jid,None);self.active.pop(id,None);self.workers-=1
                if local_only:self.local_workers-=1
                raise
        def timeout():
            with self.lock:
                cancel.set()
                self._finish(id,jid,"timeout","A resposta excedeu o prazo." if local_only else "A resposta excedeu 60 segundos. A chamada já enviada pode ter consumido créditos.")
        timer=threading.Timer(seconds,timeout);timer.daemon=True
        def worker():
            try:
                model_snapshot=None if local_only else self.engine.model_pool.snapshot(pairs)
                signature=self.engine._route_signature(pairs)
                def route_gate():
                    if not account_allowed(self.engine):raise ProviderError(ACCESS_MESSAGE,kind="cancelled")
                    with self.engine.lock:
                        try:
                            latest=[self.engine._provider_snapshot(p["id"]) for p,_ in pairs]
                            valid=self.engine._route_signature(latest)==signature
                            if local_only:
                                valid=valid and local_choice(self.store)==prepared.get("local_choice") and all(self._safe_local_pair(pair) for pair in latest)
                            if data.get("standing") is True:valid=valid and self.engine.consent.allowed(latest)
                        except Exception:valid=False
                        if not valid:
                            raise ProviderError("Autorização da conversa revogada ou conta alterada.",kind="cancelled")
                try:
                    if local_only:
                        from .ollama_setup import native_chat
                        p,secret=pairs[0]
                        def partial(content):
                            with self.lock:
                                current=self.jobs.get(jid)
                                if current is job and job["status"]=="running" and not cancel.is_set():
                                    job["partial"]=job.get("partial","")+content
                        def caller(config,key,system_input,prompt_input,event):
                            if key or not self._safe_local_pair((config,key)):
                                raise ProviderError("Destino local inválido.",kind="configuration")
                            return native_chat(config["model"],local_messages,event,deadline,gate=route_gate,voice=voice,on_partial=partial)
                        route_gate()
                        reply=self.engine.provider_health.observe(caller,p,p,secret,"","",cancel)
                        route_gate()
                    else:
                        reply,p,secret=self.engine.model_pool.call(
                            pairs,model_snapshot,system,prompt,cancel,deadline,lambda text:None,route_gate)
                    with self.lock:
                        if not cancel.is_set() and time.monotonic()<deadline:
                            message=_message("assistant",str(reply).strip()[:MAX_REPLY],**({"incomplete":True} if len(str(reply).strip())>MAX_REPLY else {})) if local_only else _reply(reply)
                            if re.search(r"(?i)\b(?:sem (?:criar |executar )?miss[aã]o|apenas convers[ae]|s[oó] convers[ae]|n[aã]o (?:crie|execute) (?:uma )?miss[aã]o)\b",text):
                                message.pop("plan",None)
                            message.update(provider=p["name"],model=p["model"])
                            self._finish(id,jid,"partial" if message.get("incomplete") else "success",error="Resposta atingiu o limite de texto; o conteúdo recebido foi preservado." if message.get("incomplete") else "",message=message)
                except ProviderError as exc:
                    with self.lock:
                        if not cancel.is_set():
                            partial=getattr(exc,"partial_text",None)
                            msg=_reply(partial) if not local_only and isinstance(partial,str) and partial.strip() else None
                            if msg:msg["incomplete"]=True;msg.pop("plan",None)
                            self._finish(id,jid,"partial" if msg or job.get("partial") else "failed",(str(exc) if local_only else "Nenhum provedor autorizado concluiu a resposta. "+str(exc)),message=msg)
            except Exception:
                with self.lock:
                    if not cancel.is_set():self._finish(id,jid,"failed","Não foi possível concluir a resposta. Confira os provedores.")
            finally:
                timer.cancel()
                with self.lock:
                    if job["status"]=="running":self._finish(id,jid,"timeout","Prazo da resposta encerrado.")
                    self.workers-=1
                    if local_only:self.local_workers-=1
        timer.start();threading.Thread(target=worker,daemon=True).start()
        return jid
    def status(self,id,jid,cancel=False):
        with self.lock:
            job=self.jobs.get(jid)
            if not job or job["chat_id"]!=id:raise ChatError("Resposta não encontrada.")
            if job["status"]=="running" and time.monotonic()>=job["deadline"]:
                job["cancel"].set();self._finish(id,jid,"timeout","A resposta local excedeu o prazo." if job.get("local_only") else "A resposta excedeu o prazo. A chamada pode ter consumido créditos.")
            if cancel and job["status"]=="running":
                job["cancel"].set();self._finish(id,jid,"cancelled","Resposta local cancelada." if job.get("local_only") else "Resposta cancelada. A chamada já enviada pode ter consumido créditos.")
            return {k:v for k,v in job.items() if k in {"status","error","message"} or k=="partial" and job["status"]=="running" and isinstance(v,str)}
    def mission_prepare(self,data):
        id=data.get("id");mid=data.get("message_id")
        with self.engine.lock,self.lock:
            c=self.store.get("chat",id)
            if id in self.active:raise ChatError("Aguarde a resposta antes de preparar uma missão.")
            m=next((m for m in c["messages"] if m["id"]==mid),None)
            if not m or m["role"]!="assistant" or not m.get("plan"):raise ChatError("Não há proposta de missão para esta mensagem.")
            if m.get("mission_id"):
                existing=self.store.get("mission",m["mission_id"])
                prepared=self.engine.mission_prepare(existing["id"])
                return {"id":existing["id"],"mission":self.engine.mission_detail(existing["id"]),"providers":prepared["providers"],"standing_approval":prepared.get("standing_approval",False)}
            result=self.engine.mission_quick_prepare(m["plan"]["objective"],workspace_override=data.get("workspace"),title_override=m["plan"].get("title"))
            def link(doc):
                for msg in doc["messages"]:
                    if msg["id"]==mid:msg["mission_id"]=result["id"];break
            self.store.modify("chat",id,link)
            return result
    def shutdown(self):
        with self.lock:
            self.closed=True;self.prepared.clear()
            for jid,job in list(self.jobs.items()):
                if job["status"]=="running":
                    job["cancel"].set();self._finish(job["chat_id"],jid,"interrompida","Conversa interrompida pelo encerramento.")
