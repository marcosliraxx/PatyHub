"""Opt-in Windows installer support; only fixed loopback Ollama API traffic.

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
MIN_MODEL_DISK = 3 * 1024 ** 3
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
    if path not in {"/api/tags", "/api/version", "/api/pull"}:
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


def check_disk():
    target = Path(os.environ.get("OLLAMA_MODELS") or (Path.home() / ".ollama" / "models")).expanduser()
    if not target.is_absolute():
        raise SetupError("Pasta de modelos personalizada relativa. Configure o Ollama manualmente.")
    while not target.exists() and target.parent != target:
        target = target.parent
    if shutil.disk_usage(target).free < MIN_MODEL_DISK:
        raise SetupError("Espaço insuficiente. Reserve pelo menos 3 GB para o modelo local.")


def pull_model(progress=print, cancel=None):
    """Pull one fixed official tiny model after opt-in, with bounded stream."""
    if cancel is not None and cancel.is_set():
        raise SetupError("Preparação cancelada.")
    if installed_models():
        return  # Never re-download if a usable local model is already present.
    check_disk()
    deadline = time.monotonic() + 30 * 60
    success = False
    percent = -1
    with _open("/api/pull", data={"model": MODEL, "stream": True}, timeout=30) as response:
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
    if not success or not any(row["id"] == MODEL for row in installed_models()):
        raise SetupError("Download não confirmado. Abra o guia do Ollama na Central para tentar novamente.")


def configure(store, engine, models, cancel=None, force_test=False):
    """Reuse an existing local record; persist only after a real receipt."""
    from .providers import is_ollama_local
    def check_cancel():
        if cancel is not None and cancel.is_set():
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
    # Select installed tiny model preferentially; otherwise use smallest installed text model.
    model = MODEL if MODEL in candidates else min(candidates, key=lambda k: (candidates[k]["size"], k))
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
    if args.probe:
        if models:
            emit("Ollama: modelo local encontrado.")
            return 0
        emit("Ollama: nenhum modelo local de texto instalado.")
        return NO_MODEL
    try:
        if not models and args.download:
            emit("Ollama: baixando llama3.2:1b (~1,3 GB).")
            pull_model(emit)
            models = installed_models()
        if not models:
            return NO_MODEL
        from .engine import Engine
        from .store import Store, InstanceLock, default_dir
        directory = args.data_dir or default_dir()
        lock = InstanceLock(directory)
        try:
            store = Store(directory)
            configure(store, Engine(store), models)
        finally:
            lock.close()
        emit("Ollama: modelo local detectado e configuração pronta.")
        return 0
    except Exception:
        # No raw URL, paths, model responses or credentials in installer logs.
        emit("Ollama: preparação opcional não concluída. Use o guia na Central.")
        return 12


if __name__ == "__main__":
    sys.exit(main())
