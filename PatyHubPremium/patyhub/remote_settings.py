"""Explicit account-scoped configuration mirror and typed settings operations.

The PC is authoritative; the portal never gets credentials, arbitrary RPC,
consent tokens, screen/audio, file contents, or the ability to grant itself new
access. Profiles are paged by UTF-8 byte offset and changes use CAS revisions.
"""
from __future__ import annotations
import hashlib,json,re,threading,time
from .store import StoreError,uid
from .chat import ChatError,MAX_PROFILE

HEX64=re.compile(r"[a-f0-9]{64}\Z")
ID=re.compile(r"[a-f0-9]{32}\Z")
PAGE=100_000
MAX_PAYLOAD=12_100_000
SECTIONS={"appearance","instructions","startup","bootstrap","local_model","pilot_rules",
          "provider_options","provider_test","resource_download","queue_pause","memory_save","memory_delete","agent_save","agent_delete"}
ACTIVE={"queued","checking","applying","running"}
RESOURCE_PHASES={"checking","creating","resolving","downloading","installing","model","testing","verifying","starting","running","done"}
RESOURCE_SCOPES={"arquivo atual","arquivos da voz","camada do modelo","instalador"}
RESOURCE_STATES={"running","pending","success","failed","cancelled"}

def resource_download_available(r):
    return r.get("can_install") is True and r.get("state") not in {"ready","needs_attention","verification_failed"}

def resource_progress(out):
    # A measured percentage is only for the actual download scope, never a
    # fabricated total for the complete preparation. No arbitrary messages,
    # paths, resource handles or subprocess data are exported.
    scope=out.get("progress_scope");progress=out.get("progress")
    if not isinstance(scope,str) or scope not in RESOURCE_SCOPES or type(progress) not in (int,float) or not 0<=progress<=100:
        return {"progress":None,"scope":None,"downloaded_bytes":None,"total_bytes":None}
    downloaded,total=out.get("downloaded_bytes"),out.get("total_bytes")
    if type(downloaded) is not int or type(total) is not int or not 0<=downloaded<=total<=10**13 or total==0:
        downloaded=total=None
    return {"progress":progress,"scope":scope,"downloaded_bytes":downloaded,"total_bytes":total}


def raw_json(v):
    return json.dumps(v,ensure_ascii=False,separators=(",",":"),sort_keys=True,allow_nan=False).encode("utf-8")
def sha(v):return hashlib.sha256(v).hexdigest()
def chunk(raw,offset,max_bytes=PAGE):
    """Strict UTF-8 page ending on a codepoint boundary."""
    piece=raw[offset:offset+max_bytes]
    return piece.decode("utf-8","ignore")
def exact(data,keys,optional=()):
    if not isinstance(data,dict) or not set(keys)<=set(data) or set(data)-set(keys)-set(optional):
        raise StoreError("Configuração inválida.")
def b(v):
    if type(v) is not bool:raise StoreError("Informe uma opção válida.")
    return v
def string(v,limit,empty=True):
    if not isinstance(v,str) or len(v)>limit or (not empty and not v.strip()):
        raise StoreError("Texto de configuração inválido.")
    return v
def ident(v):
    if not isinstance(v,str) or not ID.fullmatch(v):raise StoreError("Identificador inválido.")
    return v
def safe(v,limit=120):
    return str(v or "")[:limit]

class RemoteSettings:
    def __init__(self,relay):
        self.relay=relay;self.engine=relay.engine;self.store=relay.store
        self.worker=None;self.worker_id=None
        self.gen=None;self.profile_revision=None;self.offset=0;self.pending=None
        self.inventory_at=0;self.inventory=None;self.last_values_hash=None;self.last_sync_at=0

    def granted(self,rec):
        from .hosted_mobile import account_mode
        return bool(account_mode(rec) and rec.get("enabled") and self.relay.access_verified()
                    and rec.get("generation") and rec.get("settings_generation")==rec["generation"]
                    and rec.get("remote_settings_enabled") is True)

    def allowed(self,rec):
        return self.granted(rec) and not getattr(self.engine,"closing",False)

    def reset(self):
        self.gen=None;self.profile_revision=None;self.offset=0;self.pending=None;self.last_values_hash=None;self.last_sync_at=0

    def configure(self,rec,data):
        from .hosted_mobile import account_mode
        enabled=b(data.get("enabled"))
        if enabled:
            if data.get("confirmed") is not True or not account_mode(rec) or not rec.get("enabled") or not self.relay.access_verified():
                raise StoreError("Autorize as configurações na Central conectada à tua conta.")
            if rec.get("settings_generation")!=rec.get("generation"):rec["remote_settings_jobs"]={}
            rec.update(remote_settings_enabled=True,settings_generation=rec["generation"])
            self.reset()
        else:self.revoke(rec)
        self.relay._write(rec);self.relay.wake.set()

    def revoke(self,rec):
        rec["remote_settings_enabled"]=False
        self.reset()
        for entry in rec.get("remote_settings_jobs",{}).values():
            if not isinstance(entry,dict):continue
            if entry.get("status") in ACTIVE:
                entry.update(status="cancelled",error="Configuração remota desativada.",progress="")
            if entry.get("job_kind")=="resource":
                # Revocation drops the display binding, not the underlying
                # local preparation. Re-enabling settings cannot resurrect it.
                entry.pop("resource_id",None);entry.pop("local_job",None)

    def _inventory(self):
        now=time.monotonic()
        if self.inventory is not None and now-self.inventory_at<20:return self.inventory
        e=self.engine;models=[];resources=[];selected=""
        try:
            o=e.ollama.status()
            models=[m["id"] for m in o.get("compatible_models",[]) if isinstance(m,dict) and isinstance(m.get("id"),str)]
            selected=o.get("selected_model") or ""
            
        except Exception:pass
        try:
            z=e.resources.status()
            for r in z.get("resources",[]):
                if isinstance(r,dict):
                    resources.append({"id":safe(r.get("id"),80),"title":safe(r.get("title"),160),"state":safe(r.get("state"),50),"approx_mb":r.get("approx_mb") if type(r.get("approx_mb")) in (int,float) else 0,"can_install":resource_download_available(r),
                                      "installed":r.get("installed") if type(r.get("installed")) is bool else None,
                                      "can_repair":r.get("state")=="verification_failed" and r.get("can_repair") is True})
        except Exception:pass
        self.inventory=(models,resources,selected);self.inventory_at=now
        return self.inventory

    def _resource_activity(self,rec):
        # Only work originated through this exact granted portal/device
        # generation. A local job, direct Ollama job or abandoned handle is
        # never substituted for the portal's resource job.
        if not self.allowed(rec):return None
        for rid,j in reversed(list(rec.get("remote_settings_jobs",{}).items())):
            if not isinstance(j,dict) or j.get("generation")!=rec.get("generation") or j.get("job_kind")!="resource":continue
            resource=j.get("resource_id");handle=j.get("local_job")
            if not isinstance(rid,str) or not ID.fullmatch(rid) or not isinstance(handle,str) or not ID.fullmatch(handle) or not isinstance(resource,str) or not resource:return None
            try:out=self.engine.resources.job_status(handle)
            except Exception:return None
            if not isinstance(out,dict) or out.get("id")!=handle or out.get("resource_id")!=resource or not isinstance(out.get("status"),str) or out["status"] not in RESOURCE_STATES:return None
            expected={"running":"running","pending":"running","success":"completed","failed":"failed","cancelled":"cancelled"}[out["status"]]
            if j.get("status") not in {"running",expected}:return None
            phase=out.get("phase")
            return {"request_id":rid,"id":resource,"status":out["status"],"phase":phase if isinstance(phase,str) and phase in RESOURCE_PHASES else "running",**resource_progress(out)}
        return None

    def capture(self):
        from . import appearance_settings as appearance
        from .ollama_setup import local_choice,auto_enabled
        from .local_auth import RECORD_KIND,RECORD_ID
        e=self.engine;s=self.store
        prefs=appearance.get(s)["values"]
        try:w=e.autonomy._workstation_summary()
        except Exception:w={}
        models,resources,selected_model=self._inventory()
        try:pilot=e.computer_consent.record();rules=e.computer_consent.rules()
        except Exception:pilot={};rules={}
        try:queue=e.autonomy._policy()
        except Exception:queue={}
        try:security=s.get(RECORD_KIND,RECORD_ID).get("enabled") is not False
        except StoreError:security=False
        providers=[]
        for p in s.all("provider")[:100]:
            q=s.public_provider(p)
            providers.append({"id":p["id"],"name":safe(p.get("name")),"adapter":safe(p.get("adapter"),40),
                              "model":safe(p.get("model"),200),"model_mode":q.get("model_mode","manual"),
                              "model_policy":q.get("model_policy","free_first"),"max_tokens":int(p.get("max_tokens",4096)),
                              "timeout":int(p.get("timeout",60)),"has_secret":q.get("has_secret") is True,"connection_status":safe(q.get("connection_status"),30)})
        memory=[{"id":m["id"],"text":safe(m.get("text"),4000),"enabled":m.get("enabled") is True,"pinned":m.get("pinned") is True} for m in s.all("fact")[:500]]
        agents=[{"id":a["id"],"name":safe(a.get("name"),100),"role":safe(a.get("role"),10000),"provider_id":a.get("provider_id") or None,"enabled":a.get("enabled") is True} for a in s.all("agent")[:200]]
        rec=self.relay._record()
        values={"appearance":prefs,"startup":{"enabled":w.get("start_at_login") is True,"available":w.get("startup_available") is True,"status":safe(w.get("startup_message"),300)},
                "local":{"auto_prepare":auto_enabled(s.directory),"model":local_choice(s) or selected_model,"models":models},
                "pilot":{"enabled":pilot.get("enabled") is True,"block_apps":rules.get("block_apps") is True,"block_browser":rules.get("block_browser") is True,"excluded_roots":rules.get("excluded_roots",[])},
                "providers":providers,"resources":resources,"resource_activity":self._resource_activity(rec),"memory":memory,"agents":agents,
                "queue":{"enabled":queue.get("enabled") is True,"paused":queue.get("paused") is True,"allow_computer":queue.get("allow_computer") is True},
                "security":{"enabled":security},"update":{"enabled":self.relay.remote_updates.granted(rec)}}
        # CAS covers editable values only; hardware/resource progress and
        # connection indicators changing don't cause unrelated edit conflicts.
        immutable={**values,"startup":{"enabled":values["startup"]["enabled"]},
                   "local":{"auto_prepare":values["local"]["auto_prepare"],"model":values["local"]["model"]},
                   "providers":[{k:v for k,v in p.items() if k!="connection_status"} for p in providers]}
        immutable.pop("resources",None);immutable.pop("resource_activity",None)
        return values,sha(raw_json(immutable))

    def instructions(self):
        # Full user-authored instructions only, never model/system directives or
        # disabled legacy memory/secret fields from other records.
        p=self.engine.chat.profile()
        return p["unified_instructions"].encode("utf-8")

    def build(self,rec):
        gen=rec["generation"]
        if self.gen!=gen:self.reset();self.gen=gen
        values,revision=self.capture()
        raw=self.instructions();rev=sha(raw);value_hash=sha(raw_json(values))
        changed=rev!=self.profile_revision
        if changed:self.profile_revision=rev;self.offset=0
        if not changed and self.offset>=len(raw) and value_hash==self.last_values_hash and time.monotonic()-self.last_sync_at<45:
            return None
        # Avoid excess escaping expanding a control-character-heavy page.
        encoded_values=len(raw_json(values))
        page=min(PAGE,max(1000,(600000-encoded_values)//6))
        text=chunk(raw,self.offset,page)
        self.pending=(gen,rev,self.offset+len(text.encode("utf-8")),value_hash)
        return {"revision":revision,"values":values,"instructions":{"revision":rev,"total":len(raw),"offset":self.offset,"text":text}}

    def ack(self,gen):
        if self.pending and self.pending[0]==gen and self.pending[1]==self.profile_revision:
            self.offset=self.pending[2];self.last_values_hash=self.pending[3];self.last_sync_at=time.monotonic();self.pending=None

    def accept(self,rec,rid,obj):
        if obj!="settings" or not self.allowed(rec):
            return {"id":rid,"accepted":False,"message":"Autorize configurações remotas no computador."}
        jobs=rec.setdefault("remote_settings_jobs",{})
        if rid in jobs:return {"id":rid,"accepted":True,"message":"Configuração já registrada."}
        if any(isinstance(x,dict) and x.get("status") in ACTIVE for x in jobs.values()):
            return {"id":rid,"accepted":False,"message":"Aguarde a configuração anterior."}
        jobs[rid]={"generation":rec["generation"],"status":"queued","progress":"Configuração recebida…","result":"","error":""}
        rec["remote_settings_jobs"]=dict(list(jobs.items())[-30:]);self.relay._write(rec)
        return {"id":rid,"accepted":True,"message":"Configuração registrada na Central."}

    def _current(self,rid,gen):
        rec=self.relay._record()
        return rec,rec.get("remote_settings_jobs",{}).get(rid) if rec.get("generation")==gen else None

    def _gate(self,rid,gen):
        rec,j=self._current(rid,gen)
        if not j or j.get("status") not in ACTIVE or not self.allowed(rec):
            raise StoreError("A autorização da configuração remota foi revogada.")
        return rec

    def _mutate(self,rid,gen,**values):
        with self.relay.lock:
            rec,j=self._current(rid,gen)
            if not j or j.get("status") not in ACTIVE:return False
            j.update(values);self.relay._write(rec);return True

    def fetch(self,rid,gen):
        data=bytearray();descriptor=None
        while True:
            rec=self._gate(rid,gen)
            # Fixed authenticated endpoint; no arbitrary destination, command
            # execution or model inference while downloading configuration data.
            answer=self.relay._call(rec,"settings_fetch",generation=gen,request_id=rid,offset=len(data))
            key=(answer.get("section"),answer.get("expected_revision"),answer.get("total"),answer.get("sha256"))
            sec,revision,total,digest=key
            if sec not in SECTIONS or not isinstance(revision,str) or not HEX64.fullmatch(revision) or type(total) is not int or not 0<total<=MAX_PAYLOAD or not isinstance(digest,str) or not HEX64.fullmatch(digest) or (descriptor and key!=descriptor):
                raise StoreError("Pacote de configuração inválido.")
            if answer.get("offset")!=len(data) or not isinstance(answer.get("text"),str):raise StoreError("Página de configuração inválida.")
            part=answer["text"].encode("utf-8")
            if not part or len(part)>PAGE or len(data)+len(part)>total:raise StoreError("Página de configuração inválida.")
            data.extend(part);descriptor=key
            if len(data)==total:break
        if sha(data)!=digest:raise StoreError("O pacote de configuração mudou. Solicite novamente.")
        try:payload=json.loads(data)
        except (ValueError,UnicodeError):raise StoreError("Pacote de configuração inválido.") from None
        if not isinstance(payload,dict):raise StoreError("Pacote de configuração inválido.")
        return sec,revision,payload

    def apply(self,rid,gen,section,revision,d):
        # Serialize acceptance/revocation with the short local mutation; the
        # possibly slow fetch and async resource jobs are outside this lock.
        with self.relay.lock:
            return self._apply_locked(rid,gen,section,revision,d)

    def _apply_locked(self,rid,gen,section,revision,d):
        self._gate(rid,gen)
        e=self.engine;s=self.store
        from . import appearance_settings as appearance
        from .storage import memory_dashboard
        # Stale forms never overwrite a newer local or portal revision.
        if section=="instructions":
            exact(d,{"text"});text=string(d["text"],MAX_PROFILE)
            with e.chat.lock:
                self._gate(rid,gen)
                if sha(self.instructions())!=revision:raise StoreError("As instruções mudaram. Recarregue o portal antes de salvar.")
                e.chat.profile_save({"instructions":text})
            self.profile_revision=None;self.offset=0
            return None
        # Take the numeric appearance revision *before* checking the global
        # hash. Reading a new revision after the check would overwrite a
        # concurrent desktop edit with an older portal form.
        appearance_revision=appearance.get(s)["revision"] if section=="appearance" else None
        if section=="resource_download":self.inventory_at=0 # fresh authoritative resource availability
        current,current_rev=self.capture()
        if current_rev!=revision:raise StoreError("A configuração do computador mudou. Recarregue o portal antes de salvar.")
        self._gate(rid,gen)
        if section=="appearance":
            appearance.save(s,d,expected_revision=appearance_revision)
        elif section=="startup":
            exact(d,{"enabled"});e.autonomy.workstation({"approve":True,"start_at_login":b(d["enabled"])})
        elif section=="bootstrap":
            exact(d,{"auto_prepare"});e.ollama.set_auto_enabled(b(d["auto_prepare"]))
        elif section=="local_model":
            exact(d,{"model"});model=string(d["model"],200,False)
            if model not in current["local"]["models"]:raise StoreError("Escolha um modelo local já disponível neste computador.")
            if e.resources.busy():raise StoreError("Aguarde a preparação de recursos atual.")
            job=e.ollama.start(approve=True,approve_install=False,model=model)
            self.inventory_at=0
            return ("ollama",job)
        elif section=="pilot_rules":
            exact(d,{"enabled","block_apps","block_browser","excluded_roots"})
            enabled=b(d["enabled"])
            if enabled and not current["pilot"]["enabled"]:raise StoreError("A autorização do piloto deve ser dada na própria Central.")
            if not isinstance(d["excluded_roots"],list):raise StoreError("Informe as pastas excluídas.")
            for p in d["excluded_roots"]:string(p,4096,False)
            e.computer_consent.save_rules({"block_apps":b(d["block_apps"]),"block_browser":b(d["block_browser"]),"excluded_roots":d["excluded_roots"]})
            if not enabled and e.computer_consent.record().get("enabled"):e.computer_consent.save({"enabled":False})
        elif section=="provider_options":
            exact(d,{"id","model","model_mode","model_policy","max_tokens","timeout"})
            p=s.get("provider",ident(d["id"]))
            old={k:p[k] for k in ("id","name","adapter","url","catalogue_id","token_field") if k in p}
            model=string(d["model"],200)
            if d["model_mode"] not in ("auto","manual") or d["model_policy"] not in ("free_only","free_first","value") or type(d["max_tokens"]) is not int or not 1<=d["max_tokens"]<=65536 or type(d["timeout"]) is not int or not 5<=d["timeout"]<=90:
                raise StoreError("Opções do provedor inválidas.")
            # Existing endpoint and credential are retained locally; a model
            # configuration change invalidates existing route approvals.
            if bool(p.get("local_chat_only")):raise StoreError("Escolha modelos locais em IA local.")
            e.provider_save({**old,**{k:d[k] for k in ("model","model_mode","model_policy","max_tokens","timeout")}})
            if d["max_tokens"]!=p.get("max_tokens",4096) or d["timeout"]!=p.get("timeout",60):
                s.modify("provider",p["id"],lambda x:x.update(consent_revision=uid()))
        elif section=="provider_test":
            exact(d,{"id","confirmed"})
            if d["confirmed"] is not True:raise StoreError("Confirme o teste do provedor e eventual consumo de créditos.")
            p=s.get("provider",ident(d["id"]))
            if p.get("local_chat_only"):raise StoreError("Teste o modelo em IA local.")
            job=e.provider_test_start({k:p[k] for k in ("id","name","url","adapter","model","model_mode","model_policy","max_tokens","timeout","catalogue_id","token_field") if k in p}|{"approve_test":True})
            return ("provider_test",job)
        elif section=="resource_download":
            exact(d,{"id"});resource=string(d["id"],80,False)
            if not any(r["id"]==resource and resource_download_available(r) for r in current["resources"]):raise StoreError("Recurso indisponível neste computador.")
            job=e.resources.start({"id":resource,"approve":True,"approve_install":True})
            return ("resource",job["job_id"])
        elif section=="queue_pause":
            exact(d,{"paused"});e.autonomy.pause_queue({"paused":b(d["paused"])})
        elif section=="memory_save":
            exact(d,{"text","enabled","pinned"},{"id"})
            data={"enabled":b(d["enabled"]),"pinned":b(d["pinned"])}
            if d.get("id"):data["id"]=ident(d["id"])
            memory_dashboard.save(s,data,string(d["text"],500,False).strip())
        elif section=="memory_delete":
            exact(d,{"id","confirmed"})
            if d["confirmed"] is not True:raise StoreError("Confirme a exclusão da memória.")
            s.delete("fact",ident(d["id"]))
        elif section=="agent_save":
            exact(d,{"name","role","provider_id","enabled"},{"id"})
            args={"name":string(d["name"],100,False),"role":string(d["role"],10000,False),"enabled":b(d["enabled"]),"provider_id":ident(d["provider_id"]) if d["provider_id"] is not None else None}
            if d.get("id"):args["id"]=ident(d["id"])
            e.agent_save(args)
        elif section=="agent_delete":
            exact(d,{"id","confirmed"})
            if d["confirmed"] is not True:raise StoreError("Confirme a exclusão do agente.")
            if getattr(e,"active",None):raise StoreError("Aguarde as missões em andamento.")
            e.agent_delete(ident(d["id"]))
        else:raise StoreError("Configuração remota indisponível.")
        self.inventory_at=0
        return None

    def _run(self,rid,gen):
        try:
            sec,revision,payload=self.fetch(rid,gen)
            if not self._mutate(rid,gen,status="applying",progress="Aplicando configuração na Central…"):return
            job=self.apply(rid,gen,sec,revision,payload)
            if job:self._mutate(rid,gen,status="running",job_kind=job[0],local_job=job[1],provider_id=payload.get("id") if sec=="provider_test" else None,resource_id=payload.get("id") if sec=="resource_download" else None,progress="Executando na Central…")
            else:self._mutate(rid,gen,status="completed",progress="",result="Configuração aplicada.")
        except (StoreError,ChatError,ValueError) as exc:
            self._mutate(rid,gen,status="failed",progress="",error=str(exc)[:500])
        except Exception:
            self._mutate(rid,gen,status="failed",progress="",error="Não foi possível aplicar a configuração na Central.")
        finally:
            with self.relay.lock:self.worker_id=None;self.worker=None
            self.relay.wake.set()

    def advance(self,rec):
        if self.worker or not self.allowed(rec):return
        for rid,j in rec.get("remote_settings_jobs",{}).items():
            if j.get("status")!="queued":continue
            j.update(status="checking",progress="Recebendo configuração…");self.relay._write(rec);self.worker_id=rid
            self.worker=threading.Thread(target=self._run,args=(rid,rec["generation"]),daemon=True,name="PatyHubRemoteSettings")
            try:self.worker.start()
            except RuntimeError:
                j.update(status="failed",error="Não foi possível iniciar a configuração.");self.relay._write(rec);self.worker=None;self.worker_id=None
            return

    def snapshot(self,rec):
        if not rec.get("enabled") or not self.relay.access_verified() or rec.get("settings_generation")!=rec.get("generation"):return []
        rows=[];changed=False
        for rid,j in list(rec.get("remote_settings_jobs",{}).items())[-10:]:
            if j.get("generation")!=rec.get("generation"):continue
            status=j.get("status")
            if status in {"checking","applying"} and rid!=self.worker_id:
                j.update(status="interrupted",progress="",error="Configuração interrompida. Verifique o estado atual.");changed=True
            elif status=="running":
                try:
                    kind=j["job_kind"]
                    if kind=="ollama":out=self.engine.ollama.job_status(j["local_job"])
                    elif kind=="resource":out=self.engine.resources.job_status(j["local_job"])
                    else:out=self.engine.provider_test_status(j["local_job"])
                    if kind=="resource" and (out.get("id")!=j["local_job"] or j.get("resource_id") and out.get("resource_id")!=j["resource_id"]):raise StoreError("Preparação não encontrada.")
                    state=out.get("status")
                    if state=="success":
                        if kind=="provider_test":
                            # Save only the locally approved test receipt; the
                            # engine binds it to the exact model/account and
                            # rejects any concurrent credential/route change.
                            self._gate(rid,rec["generation"])
                            p=self.store.get("provider",ident(j["provider_id"]))
                            token=(out.get("result") or {}).get("test_token")
                            if not isinstance(token,str):raise StoreError("Teste não confirmado.")
                            attrs={k:p[k] for k in ("id","name","url","adapter","model","model_mode","model_policy","max_tokens","timeout","catalogue_id","token_field") if k in p}
                            self.engine.provider_save({**attrs,"test_token":token})
                            j.update(status="completed",progress="",result="Conexão testada com sucesso e registrada.")
                        else:j.update(status="completed",progress="",result="Configuração concluída.")
                        self.inventory_at=0
                    elif state in {"running","pending"}:
                        if kind=="resource":
                            # Resource jobs may expose local diagnostics to the
                            # native UI; only typed phases and measurements
                            # are sent via the portal.
                            labels={"checking":"Verificando","creating":"Preparando ambiente","resolving":"Consultando dependências","downloading":"Baixando","installing":"Instalando","model":"Baixando modelo","testing":"Testando","verifying":"Testando","starting":"Iniciando","running":"Preparando"}
                            receipt=resource_progress(out)
                            j["progress"]=labels.get(out.get("phase"),"Preparando")+(" · "+receipt["scope"]+" · "+str(receipt["progress"])+"%" if receipt["progress"] is not None else "")
                        else:
                            msg=safe(out.get("message"),240) or "Executando…"
                            j["progress"]=msg+(f" ({out['progress']}%)" if type(out.get("progress")) is int else "")
                    elif state=="cancelled" and kind=="resource":j.update(status="cancelled",progress="",result="Preparação cancelada na Central.");self.inventory_at=0
                    else:
                        j.update(status="failed",progress="",error="Operação não concluída. Verifique a Central.")
                        if kind=="resource":self.inventory_at=0
                    changed=True
                except Exception:
                    j.update(status="interrupted",progress="",error="A operação foi interrompida.");changed=True
                    if j.get("job_kind")=="resource":self.inventory_at=0
            rows.append({"request_id":rid,"kind":"settings","status":j.get("status","failed"),"progress":safe(j.get("progress"),300),"result":safe(j.get("result"),300),"error":safe(j.get("error"),500)})
        if changed:self.relay._write(rec)
        return rows
