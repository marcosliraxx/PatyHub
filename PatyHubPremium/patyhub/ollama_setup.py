"""Opt-in Windows installer support and post-login local model initialization.

No downloads are made until the graphical installer explicitly passes --download.
The Ollama daemon retrieves the named official model; PatyHub sends no secrets.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

BASE = "http://127.0.0.1:11434"
MODEL = "llama3.2:1b"
PREFERRED_MODEL = "qwen3.5:2b"
QUALITY_MODEL = "qwen3.5:4b"
# Prefer Qwen for a fresh installation. Keep the legacy Llama tag accepted
# when already installed; upgrades never pull another model automatically.
DOWNLOAD_MODEL = PREFERRED_MODEL
AUTO_MODELS = (PREFERRED_MODEL, QUALITY_MODEL, MODEL)
LOCAL_CONTEXT = 2048
LOCAL_MAX_REPLY = 2048
LOCAL_MAX_TEXT = 64000
LOCAL_MAX_CONTEXT_BYTES = 32000
LOCAL_KEEP_ALIVE = "5m"
LOCAL_SETTINGS_KIND = "assistant_local_model"
LOCAL_SETTINGS_ID = "chat-choice"

AUTO_MAX_SIZE = 4 * 1024 ** 3
SEED_URLS = {"http://localhost:11434/v1", BASE + "/v1"}
OPT_OUT_FILE = "ollama-auto.disabled"
MIN_MODEL_DISK = 5 * 1024 ** 3
NO_MODEL = 10
OFFLINE = 11


class SetupError(RuntimeError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise SetupError("Ollama local tentou redirecionar a solicitação.")


def _client():
    return build_opener(ProxyHandler({}), NoRedirect())


def _open(path, *, data=None, timeout=4):
    if path not in {"/api/tags", "/api/version", "/api/pull", "/api/chat"}:
        raise SetupError("Endpoint inválido.")
    body = None if data is None else json.dumps(data).encode("utf-8")
    return _client().open(
        Request(BASE + path, data=body,
                headers={"Content-Type": "application/json"} if body else {},
                method="POST" if body else "GET"),
        timeout=timeout,
    )


def _json(path):
    with _open(path) as response:
        if response.status != 200:
            raise SetupError("Servidor local indisponível.")
        body = response.read(2 * 1024 ** 2 + 1)
        if len(body) > 2 * 1024 ** 2:
            raise SetupError("Resposta local excede o limite.")
        return json.loads(body)


def installed_models():
    """Only genuinely downloaded local model entries, excluding cloud pointers."""
    version = _json("/api/version")
    if not isinstance(version, dict) or not re.fullmatch(r"\d+\.\d+\.\d+[\w.\-+]*", str(version.get("version", ""))):
        raise SetupError("A porta local não respondeu como Ollama.")
    payload = _json("/api/tags")
    if not isinstance(payload, dict) or not isinstance(payload.get("models"), list):
        raise SetupError("A lista local de modelos não está disponível.")
    from .providers import _text_model
    result = []
    for row in payload["models"][:1500]:
        if not isinstance(row, dict):
            continue
        name = row.get("name") or row.get("model")
        size = row.get("size", 0)
        details = row.get("details") or {}
        if not (isinstance(name, str) and len(name) <= 200 and
                re.fullmatch(r"[A-Za-z0-9._/:-]+", name) and
                not name.lower().endswith((":cloud", "-cloud")) and
                not any(x in name.lower() for x in ("embed-", "-embed", "embedding")) and
                isinstance(size, int) and not isinstance(size, bool) and size > 0 and
                not row.get("remote_model") and not row.get("remote_host") and
                isinstance(details, dict) and not details.get("remote_model") and not details.get("remote_host") and
                _text_model(row, name, "openai")):
            continue
        result.append({"id": name, "size": size})
    return result



def exact_local_route(provider, secret=""):
    """Literal local endpoints only, known installed-model tags, no key."""
    return (not secret and provider.get("adapter") == "openai"
            and provider.get("url", "").rstrip("/") in {
                BASE + "/v1", "http://localhost:11434/v1",
                BASE + "/v1/chat/completions", "http://localhost:11434/v1/chat/completions"}
            and provider.get("model") in AUTO_MODELS)


def tested_local_route(provider, secret=""):
    return (exact_local_route(provider, secret)
            and bool(provider.get("connection_tested_at"))
            and provider.get("connection_tested_model") == provider.get("model")
            and provider.get("generation_pending") is not True)


def local_choice(store):
    from .store import StoreError
    try:
        model=store.get(LOCAL_SETTINGS_KIND,LOCAL_SETTINGS_ID).get("model")
    except StoreError:
        return None
    return model if model in AUTO_MODELS else None


def set_local_choice(store, model):
    from .store import StoreError
    if model not in AUTO_MODELS:
        raise SetupError("Escolha um modelo local compatível e instalado.")
    try:store.modify(LOCAL_SETTINGS_KIND,LOCAL_SETTINGS_ID,lambda r:r.update(model=model))
    except StoreError:store.create(LOCAL_SETTINGS_KIND,{"id":LOCAL_SETTINGS_ID,"model":model})


def native_chat(model,messages,cancel,deadline,*,test=False,gate=lambda:None,voice=False,on_partial=None):
    """Receive a complete reply when possible; continue local length-limited turns.
    Never silently label a model's token exhaustion as a complete answer."""
    from .providers import ProviderError
    parts=[]
    original=messages[-1] if isinstance(messages,list) and messages else None
    for n in range(4):
        def emit(content):
            if callable(on_partial):on_partial(content)
        result,reason=_native_chat_segment(model,messages,cancel,deadline,test=test,gate=gate,voice=voice,on_partial=emit)
        parts.append(result)
        full="".join(parts)
        if reason!="length":return full.strip()
        if test or n==3 or len(full)>=LOCAL_MAX_TEXT or deadline-time.monotonic()<15:
            raise ProviderError("O modelo atingiu seu limite. O texto recebido foi preservado; peça para continuar.",kind="tokens")
        # Preserve the exact current question; include only the prior response
        # tail needed for continuation. No cloud fallback or extra user message.
        initial=messages[0] if messages and messages[0]["role"]=="system" else None
        continuation="Continue exatamente de onde parou a resposta anterior, sem repetir o que já escreveu. Conclua o pedido original."
        current=[initial] if initial else []
        current.append(original)
        remaining=max(0,LOCAL_MAX_CONTEXT_BYTES-sum(len(m["content"].encode("utf-8")) for m in current)-len(continuation.encode("utf-8"))-100)
        tail=full.encode("utf-8")[-min(remaining,8000):].decode("utf-8","ignore") if remaining else ""
        if not tail.strip():raise ProviderError("O contexto do modelo está cheio. O conteúdo recebido foi preservado; peça para continuar.",kind="tokens")
        current.extend([{"role":"assistant","content":tail},{"role":"user","content":continuation}])
        messages=current
        if full and not full[-1].isspace():
            parts.append("\n")
            if callable(on_partial):on_partial("\n")

def mission_chat(model, messages, cancel, deadline, *, stage, gate=lambda:None):
    """Mission turns use one bounded response, never concatenate partial JSON."""
    from .providers import ProviderError
    if stage not in {"plan","report","synthesis"}:
        raise ProviderError("Etapa local inválida.",kind="configuration")
    text,reason=_native_chat_segment(model,messages,cancel,deadline,gate=gate,mission_stage=stage)
    if reason=="length":
        raise ProviderError("A IA local não concluiu esta etapa dentro do limite. Divida o pedido em tarefas menores; nenhuma saída incompleta será executada.",kind="tokens")
    return text.strip()


def _native_chat_segment(model, messages, cancel, deadline, *, test=False, gate=lambda:None, voice=False, on_partial=None, mission_stage=None):
    """Bounded native Ollama conversation, only on the fixed IPv4 loopback.
    
    No compatibility proxy, token, external fallback, model pull, arbitrary
    tool payload or cloud alias. Recheck the installed model immediately
    before inference. Native /api/chat honors num_ctx and the documented
    boolean thinking toggle for Qwen. See https://docs.ollama.com/api/chat .
    """
    from .providers import ProviderError
    last_gate=0.0
    def checked(force=True):
        nonlocal last_gate
        if cancel is not None and cancel.is_set():
            raise ProviderError("Solicitação cancelada.",kind="cancelled")
        stamp=time.monotonic()
        if stamp >= deadline:
            raise ProviderError("Tempo limite da IA local.",retryable=True,kind="timeout")
        if force or stamp-last_gate>=0.25:
            gate();last_gate=stamp
    if os.getenv("PATY_EGRESS_SOCKET"):
        raise ProviderError("Roteamento personalizado ativo; a conversa local não será enviada.",kind="configuration")
    if model not in AUTO_MODELS or not isinstance(messages,list) or not messages or len(messages)>10 or any(
        not isinstance(m,dict) or set(m)!={"role","content"} or m["role"] not in {"system","user","assistant"} or
        not isinstance(m["content"],str) or not m["content"].strip() for m in messages
    ) or messages[-1]["role"]!="user" or sum(len(m["content"].encode("utf-8")) for m in messages)>LOCAL_MAX_CONTEXT_BYTES:
        raise ProviderError("Contexto local inválido. Diminua o texto ou inicie outra conversa.")
    checked()
    try:available={row["id"] for row in auto_candidates(installed_models())}
    except Exception:
        checked()
        raise ProviderError("Não foi possível verificar os modelos instalados no Ollama local.",kind="transport") from None
    if model not in available:
        raise ProviderError("O modelo local selecionado não está mais instalado ou não é compatível.",kind="configuration")
    checked()
    size=len(messages[-1]["content"].encode("utf-8"))
    total=sum(len(m["content"].encode("utf-8")) for m in messages)
    # Small turns retain a small context cache; larger prompts expand the
    # context. Text generation may stop naturally before the output ceiling.
    ctx=2048 if test else (4096 if total<=5200 else 8192 if total<=12000 else 16384 if total<=24000 else 32768)
    # Use enough tokens to finish ordinary turns; native_chat automatically
    # continues a length-limited segment rather than discarding the answer.
    special=bool(re.search(r"(?i)\b(?:detalhe|detalhad[oa]|complet[oa]|explique|passo a passo|relat[oó]rio|documento|projeto|continue)\b",messages[-1]["content"]))
    tokens=24 if test else (LOCAL_MAX_REPLY if special or size>1500 else 1024 if size>280 else 768)
    # Ordinary conversation benefits from a little variation. Keep technical,
    # factual and test prompts conservative; no hidden reasoning in the reply.
    technical=bool(re.search(r"(?i)\b(?:calcule|calcular|c[oó]digo|programa(?:ção|r)?|diagn[oó]stico|fato|documento|relat[oó]rio|pesquis[ae]|sql|python|javascript|php|matem[aá]tica|precis[aã]o)\b|\d+\s*[+*/=-]\s*\d+",messages[-1]["content"]))
    temperature=0.2 if test else 0.35 if technical or special else 0.63
    body={"model":model,"messages":messages,"stream":True,"keep_alive":LOCAL_KEEP_ALIVE,
          "options":{"num_ctx":ctx,"num_predict":tokens,"temperature":temperature,"top_p":0.9 if temperature>0.5 else 0.85,"repeat_penalty":1.08}}
    if mission_stage:
        # Conservative stage budgets keep small CPU models responsive. No
        # continuation of a structured action list that may be incomplete.
        body["options"]["num_predict"]={"plan":384,"report":900,"synthesis":2048}[mission_stage]
        body["options"]["temperature"]=0.2
        if mission_stage in {"plan","synthesis"}:body["format"]="json"
    if model in {PREFERRED_MODEL,QUALITY_MODEL}:
        # Only the exact known thinking-capable model receives this field.
        body["think"]=False
    import socket
    from urllib.error import URLError,HTTPError
    text=[];received=0;finished=False;characters=0;reason=None
    try:
        timeout=max(1,min(75,deadline-time.monotonic()))
        with _open("/api/chat",data=body,timeout=timeout) as response:
            while True:
                checked(False)
                line=response.readline(65537)
                if not line:break
                received+=len(line)
                if len(line)>65536 or received>8*1024*1024:
                    raise ProviderError("Resposta local excedeu o limite.",kind="model_response")
                try:row=json.loads(line)
                except (ValueError,TypeError):
                    raise ProviderError("Resposta local inválida.",kind="model_response") from None
                if not isinstance(row,dict) or row.get("error") or row.get("model")!=model:
                    raise ProviderError("Ollama não confirmou o modelo da resposta.",kind="model_response")
                message=row.get("message",{})
                if not isinstance(message,dict) or message.get("tool_calls"):
                    raise ProviderError("O modelo retornou um formato não permitido.",kind="model_response")
                content=message.get("content","")
                if not isinstance(content,str):
                    raise ProviderError("Resposta local inválida.",kind="model_response")
                # Do not expose reasoning traces as the answer.
                characters+=len(content)
                if characters>LOCAL_MAX_TEXT:raise ProviderError("Resposta local excedeu o limite.",kind="model_response")
                text.append(content)
                checked(False)
                if content and callable(on_partial):on_partial(content)
                if row.get("done") is True:
                    finished=True;reason=row.get("done_reason");break
    except HTTPError as e:
        checked()
        raise ProviderError(f"Ollama local não aceitou a solicitação (HTTP {e.code}).",kind="request") from None
    except (TimeoutError,socket.timeout):
        checked()
        raise ProviderError("Tempo limite da IA local. Aguarde o modelo carregar ou feche outros programas.",kind="timeout") from None
    except (URLError,OSError,SetupError):
        checked()
        raise ProviderError("Ollama local indisponível. Confira se está aberto.",kind="transport") from None
    checked()
    result="".join(text)
    if not finished or not result.strip():
        raise ProviderError("O modelo local não entregou uma resposta de texto. Tente novamente.",kind="model_response")
    return result,reason


def check_disk():
    target = Path(os.environ.get("OLLAMA_MODELS") or (Path.home() / ".ollama" / "models")).expanduser()
    if not target.is_absolute():
        raise SetupError("Pasta de modelos personalizada relativa. Configure o Ollama manualmente.")
    while not target.exists() and target.parent != target:
        target = target.parent
    if shutil.disk_usage(target).free < MIN_MODEL_DISK:
        raise SetupError("Espaço insuficiente. Reserve pelo menos 5 GB para o modelo local.")


def pull_model(progress=print, cancel=None, *, compatible_only=False, quality=False):
    """Pull one fixed official tiny model after opt-in, with bounded stream."""
    if cancel is not None and cancel.is_set():
        raise SetupError("Preparação cancelada.")
    models=installed_models()
    target=QUALITY_MODEL if quality is True else DOWNLOAD_MODEL
    if (any(row["id"]==target for row in auto_candidates(models)) if quality is True else (auto_candidates(models) if compatible_only else models)):
        return  # Never re-download when the required local model is present.
    check_disk()
    deadline = time.monotonic() + 30 * 60
    success = False
    percent = -1
    with _open("/api/pull", data={"model": target, "stream": True}, timeout=30) as response:
        if response.status != 200:
            raise SetupError("Download do modelo não iniciado.")
        while time.monotonic() < deadline:
            if cancel is not None and cancel.is_set():
                raise SetupError("Preparação cancelada.")
            line = response.readline(65537)
            if cancel is not None and cancel.is_set():
                raise SetupError("Preparação cancelada.")
            if not line:
                break
            if len(line) > 65536:
                raise SetupError("Resposta de download excede o limite.")
            row = json.loads(line)
            if not isinstance(row, dict) or row.get("error"):
                raise SetupError("Ollama informou falha no download.")
            total, done = row.get("total"), row.get("completed")
            if isinstance(total, int) and isinstance(done, int) and total > 0 and done >= 0:
                pct = min(100, done * 100 // total)
                if pct >= percent + 5 or pct == 100 and percent != 100:
                    percent = pct
                    progress(f"Ollama: camada do modelo {pct}% ({done // 1048576}/{total // 1048576} MiB)")
            if row.get("status") == "success":
                success = True
                break
    if cancel is not None and cancel.is_set():
        raise SetupError("Preparação cancelada.")
    if not success or not any(row["id"] == target for row in installed_models()):
        raise SetupError("Download não confirmado. Abra o guia do Ollama na Central para tentar novamente.")


def configure(store, engine, models, cancel=None, force_test=False):
    """Reuse an existing local record; persist only after a real receipt."""
    from .providers import is_ollama_local
    from .access_gate import account_allowed
    def check_cancel():
        if not account_allowed(engine) or (cancel is not None and cancel.is_set()):
            raise SetupError("Preparação cancelada.")
    check_cancel()
    candidates = {m["id"]: m for m in models}
    if not candidates:
        raise SetupError("Nenhum modelo local de texto disponível.")
    records = [p for p in store.all("provider") if is_ollama_local(p)]
    # Do not modify or replace an explicitly configured model on updates.
    configured = next((p for p in records if p.get("model") in candidates), None)
    if not force_test and configured and not configured.get("generation_pending") and configured.get("connection_tested_at") and configured.get("connection_tested_model") == configured["model"]:
        return configured["model"]
    if configured:
        # Existing setup is kept intact, even when a fresh local ping is necessary.
        p = {key: configured[key] for key in ("id","name","url","adapter","model","timeout","max_tokens") if key in configured}
        p.update(model_mode="manual", model_policy="free_first", approve_test=True)
        test = engine.provider_test(p, cancel=cancel, deadline=time.monotonic()+90) if cancel is not None else engine.provider_test(p)
        check_cancel()
        if test.get("model") != configured["model"] or not test.get("test_token"):
            raise SetupError("Resposta local não confirmada.")
        # Mark only the exact existing model tested, preserving its manual/auto mode.
        from .store import now, uid
        with engine.lock:
            check_cancel()
            if store.get("provider",configured["id"])!=configured:
                raise SetupError("A configuração local mudou durante o teste. Tente novamente.")
            store.modify("provider", configured["id"],
                         lambda record: record.update(connection_tested_at=now(),
                                                      connection_tested_model=configured["model"], generation_pending=False, consent_revision=uid()))
        return configured["model"]
    # A one-click default may not choose arbitrary user aliases, which could
    # be a remote shortcut. Explicit existing configured models are handled above.
    allowed=auto_candidates(models)
    if not allowed:raise SetupError("Nenhum modelo leve compatível. Prepare o modelo local oficial.")
    model=allowed[0]["id"]
    existing = next((p for p in records if not p.get("model") and not p.get("secret_enc")), None)
    # Force tested local ID so a cloud shortcut cannot be selected from compatibility discovery.
    payload = dict(name=existing["name"] if existing else "",
                   url=BASE + "/v1", adapter="openai", catalogue_id="ollama", model=model,
                   model_mode="manual", model_policy="free_first", timeout=60, max_tokens=4096,
                   approve_test=True)
    if existing:
        payload["id"] = existing["id"]
    result = engine.provider_test(payload, cancel=cancel, deadline=time.monotonic()+90) if cancel is not None else engine.provider_test(payload)
    check_cancel()
    if result.get("model") != model or not result.get("test_token"):
        raise SetupError("Modelo local não respondeu ao teste.")
    payload["test_token"] = result["test_token"]
    check_cancel()
    engine.provider_save(payload)
    return model


def auto_candidates(models):
    """Only exact, lightweight, locally materialized official tags for bootstrap."""
    by_id={row.get("id"):row for row in models if isinstance(row,dict)
           and row.get("id") in AUTO_MODELS and isinstance(row.get("size"),int)
           and not isinstance(row.get("size"),bool) and 0<row["size"]<=AUTO_MAX_SIZE}
    return [by_id[name] for name in AUTO_MODELS if name in by_id]


def auto_enabled(directory):
    """A present opt-out marker disables auto bootstrap, even if unreadable."""
    try:
        p=Path(directory)/OPT_OUT_FILE
        p.lstat()
        return False
    except FileNotFoundError:return True
    except OSError:return False


def set_auto_enabled(directory,enabled):
    if not isinstance(enabled,bool):raise SetupError("Informe a preferência de IA local.")
    import stat
    base=Path(directory).absolute()
    for p in reversed([base,*base.parents]):
        info=p.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info,"st_file_attributes",0)&0x400 or not stat.S_ISDIR(info.st_mode):
            raise SetupError("A pasta de dados não é local e segura.")
    target=base/OPT_OUT_FILE
    try:
        info=target.lstat()
        if not stat.S_ISREG(info.st_mode) or getattr(info,"st_file_attributes",0)&0x400 or info.st_nlink>1:
            raise SetupError("Preferência inválida; não foi alterada.")
    except FileNotFoundError:info=None
    if enabled:
        if info is not None:
            if info.st_size>128 or target.read_text(encoding="utf-8").strip()!="PatyHub: auto Ollama disabled":
                raise SetupError("Preferência não reconhecida; o arquivo foi preservado.")
            target.unlink()
    elif info is None:
        with target.open("xb") as f:f.write(b"PatyHub: auto Ollama disabled\n")


def _untouched_seed(store,engine):
    """Avoid restoring a deleted provider or overwriting a user-edited record."""
    if engine._ready_auto_providers(include_chat_only=True):return None
    seeds=[]
    for row in store.all("provider"):
        if (row.get("name")=="Ollama local" and row.get("adapter")=="openai"
            and row.get("url") in SEED_URLS and not row.get("model")
            and not row.get("secret_enc") and not row.get("surrogate")
            and not row.get("generation_pending") and not row.get("consent_revision")
            and not row.get("catalogue_id") and not row.get("connection_tested_at")
            and not store.secret(row)):
            seeds.append(row)
    return seeds[0] if len(seeds)==1 else None



def upgrade_source(store,engine):
    """Offer Qwen alongside the sole legacy Llama route, never replace it.
    
    The old version didn't record whether Llama came from bootstrap or user
    setup. Do not infer authorship. Preserve it verbatim and keep the new
    route scoped to conversation. If there is online or custom configured
    inference, only an explicit model choice may register a new route.
    """
    if local_choice(store) is not None:
        return None
    ready=engine._ready_auto_providers(include_chat_only=True)
    if len(ready)!=1 or ready[0].get("model")!=MODEL:
        return None
    p,secret=engine._provider_snapshot(ready[0]["id"])
    return p if tested_local_route(p,secret) else None


def select_installed(store,engine,models,model,cancel,*,explicit=False):
    """Verify before adding a chat-scoped model. Never edit old providers."""
    from .access_gate import account_allowed
    def checked():
        if not account_allowed(engine) or engine.closing or cancel.is_set():
            raise SetupError("Preparação cancelada.")
        if os.getenv("PATY_EGRESS_SOCKET"):
            raise SetupError("Roteamento personalizado ativo; a IA local não será enviada.")
        if not explicit and (not getattr(engine,"account_access_required",False) or not auto_enabled(store.directory)):
            raise SetupError("Preparação automática desativada.")
    checked()
    if model not in {x["id"] for x in auto_candidates(models)}:
        raise SetupError("Modelo local compatível não encontrado. Nenhum download foi iniciado.")
    with engine.lock:
        old=upgrade_source(store,engine) if not explicit else None
        if not explicit and (model!=PREFERRED_MODEL or old is None):
            raise SetupError("Configuração de IA existente preservada.")
        existing=next((p for p in store.all("provider") if p.get("model")==model and
                       tested_local_route(p,store.secret(p))),None)
    if existing:
        # An explicit selection still verifies the native endpoint against an
        # installed model. Existing account/route is not modified.
        from .providers import ProviderError
        try:reply=native_chat(model,[{"role":"user","content":"Responda apenas: OK"}],cancel,
                              time.monotonic()+80,test=True,gate=checked)
        except ProviderError as exc:raise SetupError(str(exc)) from None
        if reply.casefold().strip(" .!?\n")!="ok":
            raise SetupError("O modelo local não confirmou o teste curto em português.")
        with engine.lock,store.lock:
            checked()
            if store.get("provider",existing["id"])!=existing:
                raise SetupError("A configuração local mudou durante o teste. Tente novamente.")
            if explicit:set_local_choice(store,model)
            return existing["id"],model
    # New record with a distinct name (auto naming avoids colliding with a
    # manually configured account). The existing Llama and other routes are
    # not overwritten, revoked or deleted.
    payload=dict(name="",url=BASE+"/v1",adapter="openai",catalogue_id="ollama",model=model,
                 model_mode="manual",model_policy="free_first",timeout=75,max_tokens=4096,approve_test=True)
    result=engine.provider_test(payload,cancel=cancel,deadline=time.monotonic()+80,local_native=True)
    checked()
    if result.get("model")!=model or not result.get("test_token"):
        raise SetupError("Modelo local não respondeu ao teste.")
    payload["test_token"]=result["test_token"]
    if model not in {x["id"] for x in auto_candidates(installed_models())}:
        raise SetupError("O modelo local mudou durante o teste.")
    with engine.lock,store.lock:
        checked()
        if not explicit and upgrade_source(store,engine)!=old:
            raise SetupError("A configuração de IA mudou durante o teste; não foi alterada.")
        # Avoid duplicate creation if concurrently configured manually.
        if any(p.get("model")==model and tested_local_route(p,store.secret(p)) for p in store.all("provider")):
            raise SetupError("O modelo foi configurado durante o teste. Tente novamente.")
        pid=engine.provider_save(payload,local_chat_only=True)
        if explicit:set_local_choice(store,model)
        return pid,model


def auto_configure(store,engine,models,cancel):
    """Verified automatic bootstrap after genuine entitlement. No cloud, downloads,
    arbitrary aliases, or substitute provider. Persist a receipt for the seed only.
    """
    from .access_gate import account_allowed
    def checked():
        if not getattr(engine,"account_access_required",False) or not account_allowed(engine) or engine.closing or cancel.is_set():
            raise SetupError("Entre na conta PatyHub para preparar a IA local.")
        if not auto_enabled(store.directory):raise SetupError("Preparação automática desativada.")
        # The automatic path must not send even a fixed test prompt through an
        # optional external/custom egress daemon. Manual configuration remains.
        if os.getenv("PATY_EGRESS_SOCKET"):raise SetupError("Roteamento personalizado ativo; prepare o Ollama explicitamente.")
    checked()
    with engine.lock:
        seed=_untouched_seed(store,engine)
        if not seed:raise SetupError("A configuração de IA já existe ou foi alterada; não será substituída.")
    choices=auto_candidates(models)
    if not choices:raise SetupError("Nenhum dos modelos leves locais compatíveis foi encontrado. Prepare o Ollama sem chave de API.")
    for row in choices:
        checked();model=row["id"]
        # No credential, HTTP only to literal IPv4 loopback, manual fixed exact tag.
        payload=dict(id=seed["id"],name=seed["name"],url=BASE+"/v1",adapter="openai",catalogue_id="ollama",
                     model=model,model_mode="manual",model_policy="free_first",timeout=75,max_tokens=4096,approve_test=True)
        try:
            result=engine.provider_test(payload,cancel=cancel,deadline=time.monotonic()+80,local_native=True)
        except Exception:
            checked();continue
        checked()
        if result.get("model")!=model or not result.get("test_token"):continue
        payload["test_token"]=result["test_token"]
        # Revalidate all local model evidence before saving. No stale receipt
        # may authorize a user-edited/deleted/replaced provider.
        if model not in {x["id"] for x in auto_candidates(installed_models())}:continue
        with engine.lock,store.lock:
            checked()
            if _untouched_seed(store,engine)!=seed:raise SetupError("A configuração de IA mudou durante o teste; não foi substituída.")
            pid=engine.provider_save(payload)
            return pid,model
    raise SetupError("O Ollama está instalado, mas nenhum modelo leve respondeu ao teste. Tente preparar a IA local novamente.")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Preparação local opcional do Ollama")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--probe", action="store_true")
    action.add_argument("--configure", action="store_true")
    action.add_argument("--download", action="store_true")
    parser.add_argument("--data-dir", type=Path)
    args = parser.parse_args(argv)
    emit = lambda s: print(s, flush=True)
    try:
        models = installed_models()
    except Exception:
        emit("Ollama: servidor local não respondeu.")
        return OFFLINE
    models=auto_candidates(models)
    if args.probe:
        if models:
            emit("Ollama: modelo local encontrado.")
            return 0
        emit("Ollama: nenhum modelo local de texto instalado.")
        return NO_MODEL
    try:
        if not models and args.download:
            emit("Ollama: baixando qwen3.5:2b (~3,1 GB).")
            pull_model(emit, compatible_only=True)
            models = auto_candidates(installed_models())
        if not models:
            return NO_MODEL
        # Installer never opens the provider store or bypasses real entitlement.
        # --configure is retained as an installation helper compatibility alias.
        # Only the authenticated Central performs inference tests and provider save.
        emit("Ollama: modelo local disponível. Após entrar na tua conta, a Central verifica e ativa automaticamente.")
        return 0
    except Exception:
        # No raw URL, paths, model responses or credentials in installer logs.
        emit("Ollama: preparação opcional não concluída. Use o guia na Central.")
        return 12


if __name__ == "__main__":
    sys.exit(main())
