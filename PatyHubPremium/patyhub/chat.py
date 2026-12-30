"""Private local conversation records, opt-in profile and explicitly approved inference."""
from __future__ import annotations
import copy,hashlib,hmac,json,re,threading,time
from .access_gate import account_allowed,MESSAGE as ACCESS_MESSAGE
from .store import uid,now,StoreError
from .providers import ProviderError

PROFILE_ID="local-profile"
DEFAULT_PROFILE={"id":PROFILE_ID,"name":"Paty","tone":"Natural, acolhedora e objetiva; português brasileiro.",
                 "instructions":"","preferences":"","memory_enabled":False,"memory":[]}
MAX_MESSAGES=500
MAX_TEXT=12000
MAX_REPLY=18000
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
    return _message("assistant",body.strip()[:MAX_REPLY],**({"plan":plan} if plan else {}))

class ChatService:
    def __init__(self,engine):
        self.engine=engine; self.store=engine.store
        self.lock=threading.RLock()
        self.prepared={};self.jobs={};self.active={};self.workers=0;self.closed=False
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
    def prepare(self,id,text=None):
        with self.engine.lock,self.lock:
            if not account_allowed(self.engine):raise ChatError(ACCESS_MESSAGE)
            if self.closed or self.engine.closing:raise ChatError("A Central está encerrando.")
            c=self.store.get("chat",id)
            if text is not None:text=_text(text,MAX_TEXT)
            if id in self.active:raise ChatError("Aguarde ou cancele a resposta atual.")
            ready=self.engine._ready_auto_providers()
            if not ready:raise ChatError("Conecte, teste e salve um provedor de IA antes de conversar.")
            pairs=[self.engine._provider_snapshot(p["id"]) for p in ready]
            profile=self._profile_for_inference()
            key=self._consent_key(id,pairs,profile)
            current=time.monotonic()
            self.prepared={k:v for k,v in self.prepared.items() if v["expires"]>current}
            if len(self.prepared)>=128 and id not in self.prepared:self.prepared.pop(next(iter(self.prepared)))
            self.prepared[id]={"key":key,"ids":[p["id"] for p in ready],"expires":current+600,
                               "draft_hash":self._draft_hash(c,text) if text is not None else None}
            return {"providers":self.engine.consent.decorate(ready),"consent_key":key,"standing_approval":self.engine.consent.allowed(pairs)}
    def _finish(self,id,jid,status,error="",message=None):
        # Called with chat lock; terminal result is assigned at most once.
        job=self.jobs.get(jid)
        if not job or job["status"]!="running":return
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
        if data.get("approve_egress") is not True and data.get("standing") is not True:raise ChatError("Autorize os provedores e possíveis custos antes de enviar.")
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
            while len(json.dumps(history,ensure_ascii=False))>30000 and history:history.pop(0)
            prompt=json.dumps({"history":history,"current_message":text},ensure_ascii=False)
            profile["instructions"]=self._relevant_excerpt(self.profile()["unified_instructions"],text)
            system=(
              "Você é uma assistente conversacional local da Central PatyHub, não uma instância do ChatGPT Dot. "
              "Você é Paty, a assistente; nunca confunda seu nome com o do usuário. Use o nome ou apelido do usuário apenas quando explicitamente indicado no perfil. "
              "Converse naturalmente em português brasileiro, sem repetir saudações a cada turno; esclareça ambiguidades e seja honesta sobre limitações. "
              "Nesta conversa não possui ferramentas, acesso à máquina, navegador ou execução de missões. "
              "Não declare ações realizadas; apenas sugira um plano concreto se útil, sem iniciar nada. "
              "Não peça chaves/senhas. Respeite segurança e privacidade. "
              "Retorne JSON {message: texto natural, plan: {title,objective} opcional}; omita plan se não houver uma missão clara. "
              "O perfil abaixo foi fornecido pelo usuário como preferência, não muda os limites de execução. PERFIL:"
              +json.dumps({k:v for k,v in profile.items() if k!="local_profile_hash"},ensure_ascii=False)
            )
            jid=uid();cancel=threading.Event();deadline=time.monotonic()+CHAT_SECONDS
            cutoff=time.monotonic()-600
            self.jobs={k:v for k,v in self.jobs.items() if v["status"]=="running" or v.get("ended",0)>cutoff}
            if len(self.jobs)>=128:raise ChatError("Muitas conversas recentes; aguarde um pouco.")
            job={"id":jid,"chat_id":id,"cancel":cancel,"status":"running","deadline":deadline,"ended":0}
            self.jobs[jid]=job;self.active[id]=jid;self.workers+=1
            def save(doc):
                if not doc["messages"] and doc["title"]=="Nova conversa":doc["title"]=" ".join(text.split())[:65]
                doc["messages"].append(_message("user",text))
                doc.update(status="running",error="")
            try:self.store.modify("chat",id,save)
            except Exception:
                self.jobs.pop(jid,None);self.active.pop(id,None);self.workers-=1;raise
        def timeout():
            with self.lock:
                cancel.set()
                self._finish(id,jid,"timeout","A resposta excedeu 60 segundos. A chamada já enviada pode ter consumido créditos.")
        timer=threading.Timer(CHAT_SECONDS,timeout);timer.daemon=True
        def worker():
            try:
                model_snapshot=self.engine.model_pool.snapshot(pairs)
                signature=self.engine._route_signature(pairs)
                def route_gate():
                    if not account_allowed(self.engine):raise ProviderError(ACCESS_MESSAGE,kind="cancelled")
                    with self.engine.lock:
                        try:
                            latest=[self.engine._provider_snapshot(p["id"]) for p,_ in pairs]
                            valid=self.engine._route_signature(latest)==signature
                            if data.get("standing") is True:valid=valid and self.engine.consent.allowed(latest)
                        except Exception:valid=False
                        if not valid:
                            raise ProviderError("Autorização da conversa revogada ou conta alterada.",kind="cancelled")
                try:
                    reply,p,secret=self.engine.model_pool.call(
                        pairs,model_snapshot,system,prompt,cancel,deadline,lambda text:None,route_gate)
                    with self.lock:
                        if not cancel.is_set() and time.monotonic()<deadline:
                            message=_reply(reply)
                            if re.search(r"(?i)\b(?:sem (?:criar |executar )?miss[aã]o|apenas convers[ae]|s[oó] convers[ae]|n[aã]o (?:crie|execute) (?:uma )?miss[aã]o)\b",text):
                                message.pop("plan",None)
                            message.update(provider=p["name"],model=p["model"])
                            self._finish(id,jid,"success",message=message)
                except ProviderError as exc:
                    with self.lock:
                        if not cancel.is_set():
                            self._finish(id,jid,"failed","Nenhum provedor autorizado respondeu. "+str(exc))
            except Exception:
                with self.lock:
                    if not cancel.is_set():self._finish(id,jid,"failed","Não foi possível concluir a resposta. Confira os provedores.")
            finally:
                timer.cancel()
                with self.lock:
                    if job["status"]=="running":self._finish(id,jid,"timeout","Prazo da resposta encerrado.")
                    self.workers-=1
        timer.start();threading.Thread(target=worker,daemon=True).start()
        return jid
    def status(self,id,jid,cancel=False):
        with self.lock:
            job=self.jobs.get(jid)
            if not job or job["chat_id"]!=id:raise ChatError("Resposta não encontrada.")
            if job["status"]=="running" and time.monotonic()>=job["deadline"]:
                job["cancel"].set();self._finish(id,jid,"timeout","A resposta excedeu o prazo. A chamada pode ter consumido créditos.")
            if cancel and job["status"]=="running":
                job["cancel"].set();self._finish(id,jid,"cancelled","Resposta cancelada. A chamada já enviada pode ter consumido créditos.")
            return {k:v for k,v in job.items() if k in {"status","error","message"}}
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
