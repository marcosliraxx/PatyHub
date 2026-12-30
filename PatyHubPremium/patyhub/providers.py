"""Provider adapters for PatyHub. No external dependencies or automatic retries."""
from __future__ import annotations

import ipaddress
import json
import re
import socket
import ssl
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit, urlunsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler


class ProviderError(RuntimeError):
    """A sanitized provider failure suitable for user-facing logs.

    retryable means another explicitly approved provider may be attempted.
    """
    def __init__(self, message: str, *, retryable: bool = False, kind: str = "configuration", status: int | None = None):
        super().__init__(message)
        self.retryable = bool(retryable)
        self.kind = kind
        self.status = status


DEFAULT_PROVIDER_URLS = {
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
}
_MAX_REQUEST = 2 * 1024 * 1024
_MAX_RESPONSE = 4 * 1024 * 1024
_MODEL_GEMINI = re.compile(r"(?:models/)?([a-zA-Z0-9][a-zA-Z0-9._-]{0,180})\Z")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _is_loopback(host: str) -> bool:
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _cancelled(cancel: threading.Event | None) -> None:
    if cancel is not None and cancel.is_set():
        raise ProviderError("Solicitação cancelada.", kind="cancelled")


def _adapter_name(value) -> str:
    if not isinstance(value, str):
        raise ProviderError("Adaptador inválido.")
    normalized = value.strip().lower().replace("_", "-")
    mapping = {
        "openai": "openai", "openai-compatible": "openai", "compatible": "openai",
        "anthropic": "anthropic", "claude": "anthropic",
        "gemini": "gemini", "google": "gemini",
    }
    if normalized not in mapping:
        raise ProviderError("Adaptador não suportado. Escolha OpenAI compatível, Anthropic ou Gemini.")
    return mapping[normalized]


def _parse_url(url: str):
    if not isinstance(url, str) or not url or len(url) > 2048 or any(c.isspace() or ord(c) < 32 for c in url) or "\\" in url:
        raise ProviderError("URL do provedor inválida.")
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        port = parts.port  # validates malformed and out-of-range port
        if not host or not re.fullmatch(r"[\w.:-]+", host, re.ASCII):
            raise ValueError
        if parts.username is not None or parts.password is not None or parts.query or parts.fragment or port == 0:
            raise ValueError
        if parts.scheme == "https":
            pass
        elif parts.scheme == "http" and _is_loopback(host):
            pass
        else:
            raise ValueError
        if any(seg in {".", ".."} for seg in parts.path.split("/")) or re.search(r"%(?:2e|2f|5c|00)", parts.path, re.I):
            raise ValueError
    except (ValueError, UnicodeError):
        raise ProviderError("Use uma URL HTTPS sem credenciais/parâmetros, ou HTTP apenas no localhost.") from None
    return parts


def _integer(value, default, minimum, maximum, label):
    if value is None or value == "":
        return default
    if isinstance(value, bool) or not (isinstance(value, int) or isinstance(value, str) and value.isascii() and value.isdecimal()):
        raise ProviderError(f"{label} inválido.")
    number = int(value)
    if not minimum <= number <= maximum:
        raise ProviderError(f"{label} deve estar entre {minimum} e {maximum}.")
    return number


def validate_provider(provider: dict) -> dict:
    """Check config and return canonical request endpoint/settings. No network."""
    if not isinstance(provider, dict):
        raise ProviderError("Configuração do provedor inválida.")
    adapter = _adapter_name(provider.get("adapter", "openai"))
    url = provider.get("url") or DEFAULT_PROVIDER_URLS[adapter]
    parts = _parse_url(url)
    model = provider.get("model")
    if not isinstance(model, str) or not model.strip() or len(model) > 220 or any(ord(c) < 32 for c in model):
        raise ProviderError("Informe um identificador de modelo válido.")
    model = model.strip()
    path = parts.path.rstrip("/")
    if adapter == "openai":
        if not path.endswith("/chat/completions"):
            path = (path or ("" if parts.hostname=="api.deepseek.com" else "/v1")) + "/chat/completions"
    elif adapter == "anthropic":
        if not path.endswith("/messages"):
            path = (path or "/v1") + "/messages"
    else:
        match = _MODEL_GEMINI.fullmatch(model)
        if not match:
            raise ProviderError("O modelo Gemini deve ser um identificador sem caminhos adicionais.")
        model = match.group(1)
        endpoint = "/models/" + quote(model, safe="-._") + ":generateContent"
        if path.endswith(":generateContent"):
            if not path.endswith(endpoint):
                raise ProviderError("O modelo Gemini deve corresponder ao modelo da URL.")
        else:
            path = (path or "/v1beta") + endpoint
    # Official OpenAI uses max_completion_tokens; compatible deployments generally use max_tokens.
    token_field = provider.get("token_field") or ("max_completion_tokens" if parts.hostname in {"api.openai.com","api.groq.com"} else "max_tokens")
    if parts.hostname=="api.groq.com" and adapter=="openai":token_field="max_completion_tokens"
    if token_field not in {"max_tokens", "max_completion_tokens"}:
        raise ProviderError("Campo de limite de tokens inválido.")
    return {
        "adapter": adapter,
        "url": urlunsplit((parts.scheme, parts.netloc, path, "", "")),
        "model": model,
        "timeout": _integer(provider.get("timeout"), 60, 5, 90, "Tempo limite"),
        "max_tokens": _integer(provider.get("max_tokens"), 4096, 1, 65536, "Limite de tokens"),
        "token_field": token_field,
        "loopback": _is_loopback(parts.hostname or ""),
        "connection_test": provider.get("_connection_test") is True,
    }


def _auth_headers(config, secret):
    if not isinstance(secret, str) or len(secret) > 16384 or any(ord(c) < 32 or ord(c) > 126 for c in secret):
        raise ProviderError("A chave do provedor contém caracteres inválidos.")
    secret = secret.strip()
    if not secret and not (config["adapter"] == "openai" and config["loopback"]):
        raise ProviderError("Informe a chave de API para este provedor.", retryable=True, kind="authentication")
    headers = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "PatyHub/1.1"}
    adapter = config["adapter"]
    if adapter == "openai" and secret:
        headers["Authorization"] = "Bearer " + secret
    elif adapter == "anthropic":
        headers["x-api-key"] = secret
        headers["anthropic-version"] = "2023-06-01"
    elif adapter == "gemini":
        headers["x-goog-api-key"] = secret
    return headers


def _request_for(config, secret, system, prompt):
    headers = _auth_headers(config, secret)
    if not isinstance(system, str) or not isinstance(prompt, str) or not prompt.strip():
        raise ProviderError("A solicitação do modelo é inválida.")
    adapter = config["adapter"]
    model = config["model"]
    tokens = config["max_tokens"]
    if adapter == "openai":
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        body = {"model": model, "messages": messages, config["token_field"]: tokens, "stream": False}
        if config.get("connection_test") and urlsplit(config["url"]).hostname=="api.groq.com":
            if model.lower() in {"openai/gpt-oss-20b","openai/gpt-oss-120b"}:
                body["reasoning_effort"]="low"
            elif model.lower() in {"qwen/qwen3-32b","qwen/qwen3.8-27b"}:
                body["reasoning_effort"]="none"
    elif adapter == "anthropic":
        body = {"model": model, "max_tokens": tokens, "messages": [{"role": "user", "content": prompt}], "stream": False}
        if system:
            body["system"] = system
    else:
        body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": {"maxOutputTokens": tokens, "candidateCount": 1}}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        if config.get("connection_test") and urlsplit(config["url"]).hostname=="generativelanguage.googleapis.com":
            # Thinking consumes output budget; reduce it only for documented
            # model families and only during the small explicit connection test.
            lower=model.lower()
            minimal=("gemini-3-flash-preview","gemini-3.1-flash-lite","gemini-3.5-flash-lite","gemini-3.6-flash","gemini-helium")
            low=("gemini-3-pro-preview","gemini-3.1-pro-preview","gemini-3.8-flash","gemini-4-carbon","gemini-4-neon","gemini-4-hydrogen")
            if lower in minimal:
                body["generationConfig"]["thinkingConfig"]={"thinkingLevel":"MINIMAL"}
            elif lower in low:
                body["generationConfig"]["thinkingConfig"]={"thinkingLevel":"LOW"}
            elif lower in {"gemini-2.5-flash","gemini-2.5-flash-lite"}:
                body["generationConfig"]["thinkingConfig"]={"thinkingBudget":0}
    try:
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
    except (UnicodeError, TypeError, ValueError):
        raise ProviderError("A solicitação contém texto inválido.") from None
    if len(payload) > _MAX_REQUEST:
        raise ProviderError("Solicitação grande demais; reduza o contexto da missão.")
    return Request(config["url"], data=payload, headers=headers, method="POST")


def _read_response(req: Request, timeout: int, cancel: threading.Event | None):
    _cancelled(cancel)
    import os
    path=os.getenv("PATY_EGRESS_SOCKET")
    if path:
        from .sentinel_security.egress_proxy import forward
        return forward(path,req,timeout)
    # Disable redirects and implicit proxy credential forwarding. HTTPS certificate and hostname
    # checks are Python defaults; plain HTTP is limited by _parse_url.
    opener = build_opener(ProxyHandler({}), _NoRedirect())
    deadline = time.monotonic() + timeout
    try:
        with opener.open(req, timeout=timeout) as response:
            length = response.headers.get("Content-Length")
            if length is not None:
                try:
                    if int(length) > _MAX_RESPONSE:
                        raise ProviderError("Resposta grande demais do provedor.")
                except ValueError:
                    raise ProviderError("Resposta HTTP inválida do provedor.") from None
            out = bytearray()
            reader = getattr(response, "read1", response.read)
            while True:
                _cancelled(cancel)
                if time.monotonic() >= deadline:
                    raise ProviderError("Tempo limite do provedor excedido.", retryable=True, kind="timeout")
                chunk = reader(min(65536, _MAX_RESPONSE + 1 - len(out)))
                if not chunk:
                    break
                out.extend(chunk)
                if len(out) > _MAX_RESPONSE:
                    raise ProviderError("Resposta grande demais do provedor.")
            _cancelled(cancel)
            if time.monotonic() >= deadline:
                raise ProviderError("Tempo limite do provedor excedido.", retryable=True, kind="timeout")
    except HTTPError as exc:
        status = int(exc.code)
        confirmed_quota=False
        model_unavailable=False
        no_credit=False
        if status in {400,403,429}:
            try:
                payload=json.loads(exc.read(32768).decode("utf-8"))
                error=payload.get("error",{}) if isinstance(payload,dict) else {}
                values=[error.get("code"),error.get("type")] if isinstance(error,dict) else []
                no_credit=status==400 and "credit balance" in str(error.get("message","")).lower()
                confirmed_quota=status==429 and any(isinstance(v,str) and v.lower() in {"insufficient_quota","billing_hard_limit_reached","payment_required","quota_exceeded","daily_quota_exceeded"} for v in values)
                # These exact documented Groq codes mean this model cannot
                # be used; generic HTTP400 is NOT a reason to retry.
                model_unavailable=(urlsplit(req.full_url).hostname=="api.groq.com"
                    and any(isinstance(v,str) and ((status==400 and v.lower() in {"model_not_found","model_decommissioned"}) or (status==403 and v.lower() in {"model_permission_blocked_org","model_permission_blocked_project"})) for v in values))
            except Exception:
                pass
        try:exc.close()
        except OSError:pass
        _cancelled(cancel)
        if 300 <= status < 400:
            raise ProviderError("Redirecionamento do provedor bloqueado. Confira a URL cadastrada.") from None
        if no_credit:
            raise ProviderError("Conta Anthropic sem créditos de API (HTTP 400). Adicione créditos no portal; a assinatura do app Claude não inclui a API.",status=status) from None
        if model_unavailable:
            raise ProviderError(f"Modelo Groq indisponível ou sem permissão específica (HTTP {status}).",kind="model_response",status=status) from None
        if confirmed_quota:
            raise ProviderError("Cota/créditos da conta esgotados (HTTP 429).",retryable=True,kind="quota",status=429) from None
        raise _status_failure(status) from None
    except (TimeoutError, socket.timeout):
        _cancelled(cancel)
        raise ProviderError("Tempo limite do provedor excedido.", retryable=True, kind="timeout") from None
    except (URLError, OSError, ssl.SSLError, ValueError) as exc:
        _cancelled(cancel)
        reason = exc.reason if isinstance(exc, URLError) else exc
        if isinstance(reason, (ssl.SSLCertVerificationError, ssl.CertificateError)):
            raise ProviderError("Certificado do provedor inválido. Confira a URL e o certificado.", kind="certificate") from None
        raise ProviderError("Não foi possível conectar ao provedor. Confira a URL, a rede e o certificado.", retryable=True, kind="transport") from None
    except Exception as exc:
        if isinstance(exc, ProviderError):
            raise
        _cancelled(cancel)
        raise ProviderError("Falha ao receber a resposta do provedor.", retryable=True, kind="provider") from None
    try:
        parsed = json.loads(out.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError):
        raise ProviderError("O provedor retornou uma resposta que não é JSON válido.", retryable=True, kind="provider") from None
    if not isinstance(parsed, (dict, list)):
        raise ProviderError("Formato de resposta do provedor inválido.")
    return parsed


def _text_parts(parts, *, filter_thought=False):
    if not isinstance(parts, list):
        return ""
    return "\n".join(p["text"] for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str) and p.get("type", "text") == "text" and not (filter_thought and p.get("thought")))


def _extract_text(adapter, data):
    if not isinstance(data, dict):
        raise ProviderError("Formato de resposta do provedor inválido.", retryable=True, kind="provider")
    if data.get("error"):
        raise _error_failure(data["error"])
    try:
        if adapter == "openai":
            choice = data["choices"][0]
            content = choice["message"]["content"]
            result = content if isinstance(content, str) else _text_parts(content)
            if choice.get("finish_reason") == "length":
                exc=ProviderError("Limite de tokens do modelo atingido; resposta incompleta.", retryable=True, kind="tokens")
                exc.partial_text=result;raise exc
        elif adapter == "anthropic":
            result = _text_parts(data["content"])
            if data.get("stop_reason") == "max_tokens":
                exc=ProviderError("Limite de tokens do modelo atingido; resposta incompleta.", retryable=True, kind="tokens")
                exc.partial_text=result;raise exc
        else:
            candidate = data["candidates"][0]
            result = _text_parts(candidate["content"]["parts"], filter_thought=True)
            if candidate.get("finishReason") == "MAX_TOKENS":
                exc=ProviderError("Limite de tokens do modelo atingido; resposta incompleta.", retryable=True, kind="tokens")
                exc.partial_text=result;raise exc
    except (IndexError, KeyError, AttributeError, TypeError):
        raise ProviderError("Resposta sem conteúdo de texto utilizável. Confira a configuração do modelo.",kind="model_response") from None
    if not isinstance(result, str) or not result.strip():
        raise ProviderError("Resposta sem conteúdo de texto utilizável. Confira a configuração do modelo.",kind="model_response")
    return result.strip()


def call_provider(provider: dict, secret: str, system: str, prompt: str, cancel: threading.Event | None = None) -> str:
    """Execute one non-streaming request. Cancellation is cooperative, including after I/O.

    The request already on the wire may consume provider quota even if locally cancelled.
    Secrets are only placed in HTTP authentication headers; errors never include raw bodies.
    """
    _cancelled(cancel)
    cfg = validate_provider(provider)
    if is_ollama_local(provider):
        if cfg["model"].lower().endswith((":cloud","-cloud")):
            raise ProviderError("Escolha um modelo baixado localmente, não um modelo cloud do Ollama.")
        secret=""
    req = _request_for(cfg, secret, system, prompt)
    data = _read_response(req, cfg["timeout"], cancel)
    _cancelled(cancel)
    result = _extract_text(cfg["adapter"], data)
    if secret and secret.strip():
        result = result.replace(secret.strip(), "[CHAVE PROTEGIDA]")
    return result


def _status_failure(status: int) -> ProviderError:
    messages = {
        400: "Requisição rejeitada; confira o modelo e a configuração.",
        401: "Chave de API rejeitada.", 402: "Saldo/créditos insuficientes.",
        403: "Acesso negado ao modelo ou provedor.", 404: "Modelo ou endpoint não encontrado.",
        408: "Tempo limite do provedor excedido.", 429: "Limite de requisições/cota atingido.",
    }
    kind = {401: "authentication", 402: "quota", 403: "authentication",
            408: "timeout", 429: "rate_limit"}.get(status, "provider" if status >= 500 else "request")
    return ProviderError(f"Falha HTTP {status}: {messages.get(status, 'O provedor não conseguiu processar a solicitação.')}",
                         retryable=status in {401,402,403,408,429} or 500 <= status < 600,
                         kind=kind, status=status)


def _error_failure(error) -> ProviderError:
    # Inspect only known structured codes, never expose the returned message.
    if isinstance(error, dict):
        code = error.get("code")
        if not isinstance(code, (str,int)) or isinstance(code,bool):
            code = error.get("type")
        if isinstance(code,int) and 400 <= code < 600:
            return _status_failure(code)
        if isinstance(code,str):
            known = {
                "insufficient_quota":402, "billing_hard_limit_reached":402,
                "payment_required":402,"rate_limit_exceeded":429,
                "rate_limit_error":429,"resource_exhausted":429,
                "invalid_api_key":401,"authentication_error":401,
                "permission_error":403,"overloaded_error":503,
                "server_error":500,"api_error":500,"internal_error":500,
                "timeout":408,"invalid_request_error":400,
                "context_length_exceeded":400,"content_policy_violation":400,
            }
            if code.lower() in known:
                return _status_failure(known[code.lower()])
    return ProviderError("O provedor informou um erro na resposta.", kind="provider")


# Presets provide official registration and endpoint URLs. They never include keys or static
# model identifiers: the available models are obtained from each configured API dynamically.
# Provider discovery reference URLs are recorded for audit and help.
CATALOGUE = [
    dict(id="openai",name="OpenAI",adapter="openai",url="https://api.openai.com/v1",key_url="https://platform.openai.com/api-keys",docs_url="https://developers.openai.com/api/reference/resources/models/methods/list"),
    dict(id="openrouter",name="OpenRouter",adapter="openai",url="https://openrouter.ai/api/v1",key_url="https://openrouter.ai/settings/keys",docs_url="https://openrouter.ai/docs/api_reference/models"),
    dict(id="anthropic",name="Anthropic (Claude)",adapter="anthropic",url="https://api.anthropic.com/v1",key_url="https://platform.claude.com/settings/keys",docs_url="https://platform.claude.com/docs/en/api/models/list"),
    dict(id="gemini",name="Google Gemini",adapter="gemini",url="https://generativelanguage.googleapis.com/v1beta",key_url="https://aistudio.google.com/apikey",docs_url="https://ai.google.dev/api/models"),
    dict(id="groq",name="Groq",adapter="openai",url="https://api.groq.com/openai/v1",key_url="https://console.groq.com/keys",docs_url="https://console.groq.com/docs/models"),
    dict(id="mistral",name="Mistral AI",adapter="openai",url="https://api.mistral.ai/v1",key_url="https://console.mistral.ai/api-keys",docs_url="https://docs.mistral.ai/api/endpoint/models"),
    dict(id="deepseek",name="DeepSeek",adapter="openai",url="https://api.deepseek.com",key_url="https://platform.deepseek.com/api_keys",docs_url="https://api-docs.deepseek.com/api/list-models/"),
    dict(id="xai",name="xAI (Grok)",adapter="openai",url="https://api.x.ai/v1",key_url="https://console.x.ai/team/default/api-keys",docs_url="https://api.x.ai/docs/"),
    dict(id="together",name="Together AI",adapter="openai",url="https://api.together.ai/v1",key_url="https://api.together.ai/settings/projects/~current/api-keys",docs_url="https://docs.together.ai/docs/administration/api-keys"),
    dict(id="cerebras",name="Cerebras",adapter="openai",url="https://api.cerebras.ai/v1",key_url="https://cloud.cerebras.ai",docs_url="https://inference-docs.cerebras.ai/api-reference/models/list-models"),
    dict(id="fireworks",name="Fireworks AI",adapter="openai",url="https://api.fireworks.ai/inference/v1",key_url="https://app.fireworks.ai/api-keys",docs_url="https://docs.fireworks.ai/api-reference/list-models"),
    dict(id="ollama",name="Ollama (local)",adapter="openai",url="http://localhost:11434/v1",key_url="",docs_url="https://docs.ollama.com/quickstart",download_url="https://ollama.com/download/windows",requires_key=False),
    dict(id="custom",name="Personalizado (compatível)",adapter="openai",url="",key_url="",docs_url="",requires_key=True),
]


def get_provider_catalog() -> list[dict]:
    return [{**item, "requires_key": item.get("requires_key", True)} for item in CATALOGUE]


def canonical_provider_url(provider: dict) -> str:
    """Canonical configured endpoint identity, including adapter and full path.

    Changing a host, port, protocol or path must not silently reuse a saved secret.
    Only trailing slash, default port and case normalization of hostname are ignored.
    """
    adapter = _adapter_name(provider.get("adapter", "openai"))
    parts = _parse_url(provider.get("url") or DEFAULT_PROVIDER_URLS[adapter])
    host = parts.hostname.lower()
    host = "["+host+"]" if ":" in host else host
    port = parts.port
    if port and port != {"https":443,"http":80}[parts.scheme]:
        host += ":" + str(port)
    return adapter + "|" + urlunsplit((parts.scheme,host,parts.path.rstrip("/"),"",""))


def _models_endpoint(provider):
    adapter = _adapter_name(provider.get("adapter","openai"))
    parts = _parse_url(provider.get("url") or DEFAULT_PROVIDER_URLS[adapter])
    path = parts.path.rstrip("/")
    if adapter == "openai":
        if path.endswith("/chat/completions"):
            path = path[:-len("/chat/completions")]
    elif adapter == "anthropic":
        if path.endswith("/messages"):
            path = path[:-len("/messages")]
    else:
        if path.endswith(":generateContent"):
            path = path.rsplit("/models/",1)[0]
    path = (path or ("/v1beta" if adapter == "gemini" else "/v1")) + "/models"
    hostname = parts.hostname.lower()
    # Provider-specific model listing routes are fixed only on their official
    # host and HTTPS, never on a user-configured third-party endpoint.
    if adapter == "openai" and parts.scheme == "https" and parts.port in (None,443):
        if hostname == "api.fireworks.ai" and path == "/inference/v1/models":
            path = "/v1/accounts/fireworks/models"
        elif hostname == "api.deepseek.com" and path == "/v1/models":
            path = "/models"
    return adapter,urlunsplit((parts.scheme,parts.netloc,path,"","")),_is_loopback(hostname)


def is_ollama_local(provider):
    try:
        parts=_parse_url(provider.get("url") or "")
        return (_adapter_name(provider.get("adapter","openai"))=="openai"
                and _is_loopback(parts.hostname or "") and parts.port==11434
                and parts.path.rstrip("/") in {"/v1","/v1/chat/completions"})
    except (ProviderError,ValueError,TypeError):
        return False

def _text_model(row, identifier, adapter):
    if row.get("active") is False or row.get("status") in ("retired","disabled","shutdown"):
        return False
    if adapter == "gemini":
        if "generateContent" not in (row.get("supportedGenerationMethods") or []):
            return False
        # generateContent also serves image and speech generation models.
        lower=identifier.lower()
        if lower=="gemini-4-argon" or any(x in lower for x in ("-image","imagen","nano-banana","-tts","native-audio","-live","lyria","veo","robotics")):
            return False
        return True
    model_type = str(row.get("type","")).lower()
    if model_type in {"embedding","embeddings","rerank","audio","asr","tts","image","video","moderation"}:
        return False
    architecture = row.get("architecture")
    if isinstance(architecture, dict):
        outputs = architecture.get("output_modalities")
        if isinstance(outputs,list) and "text" not in outputs:
            return False
    caps = row.get("capabilities")
    if isinstance(caps,dict) and caps.get("completion_chat") is False:
        return False
    lower = identifier.lower()
    return not any(word in lower for word in ("embedding","whisper","transcri","text-to-speech","moderation","realtime","rerank","image-generation","video-generation","grok-imagine","audio-","image-","tts-","dall-e","sora-","gpt-image","imagen-","veo-","safeguard","groq/compound","guard-","prompt-guard","orpheus","playai-tts"))


def list_models(provider: dict, secret: str, cancel=None, deadline=None) -> list[dict]:
    """Discover chat model IDs without sending user prompts or consuming inference credits.

    Models are candidates, not proof of inference permission or available credit.
    Follow bounded pagination only through the same derived API path and authority.
    """
    _cancelled(cancel)
    adapter,url,loopback = _models_endpoint(provider)
    ollama=is_ollama_local(provider)
    if ollama:secret="" # Local Ollama needs no API credential.
    headers = _auth_headers({"adapter":adapter,"loopback":loopback},secret)
    timeout = min(_integer(provider.get("timeout"),60,5,90,"Tempo limite"),20)
    deadline = min(time.monotonic()+45,deadline) if deadline is not None else time.monotonic()+45
    if deadline-time.monotonic()<1:raise ProviderError("Tempo limite da descoberta de modelos excedido.",retryable=True,kind="timeout")
    # OpenRouter public catalogue alone does not prove the pasted key is valid.
    # Verify the current key on its authenticated endpoint, without inference.
    if url == "https://openrouter.ai/api/v1/models":
        key_data = _read_response(Request("https://openrouter.ai/api/v1/key",headers=headers,method="GET"),max(1,min(timeout,int(deadline-time.monotonic()))),cancel)
        if isinstance(key_data, dict) and key_data.get("error"):
            raise _error_failure(key_data["error"])
        if not isinstance(key_data,dict) or not isinstance(key_data.get("data"),dict):
            raise ProviderError("Não foi possível validar a chave do OpenRouter.",kind="authentication")
        if key_data["data"].get("is_management_key") or key_data["data"].get("is_provisioning_key"):
            raise ProviderError("Informe uma chave OpenRouter de inferência, não uma chave de gerenciamento.",kind="authentication")
        # The key metadata is neither returned nor logged.
        _cancelled(cancel)
    result = {}
    next_params = {}
    seen_tokens = set()
    for _ in range(8):
        _cancelled(cancel)
        if deadline-time.monotonic()<1: 
            raise ProviderError("Tempo limite da descoberta de modelos excedido.", retryable=True,kind="timeout")
        request_url = url + ("?" + urlencode(next_params) if next_params else "")
        try:
            payload = _read_response(Request(request_url, headers=headers, method="GET"),max(1,min(timeout,int(deadline-time.monotonic()))),cancel)
        except ProviderError as exc:
            if ollama and exc.kind in {"transport","timeout"}:
                raise ProviderError("Ollama local não respondeu. Instale pelo site oficial, abra o Ollama no Windows e clique Testar conexão novamente.",retryable=True,kind=exc.kind) from None
            raise
        _cancelled(cancel)
        if isinstance(payload,dict) and payload.get("error"):
            raise _error_failure(payload["error"])
        if isinstance(payload,list):
            rows=payload
        elif isinstance(payload,dict):
            rows=payload.get("models" if adapter=="gemini" else "data",payload.get("models"))
        else:
            rows=None
        if not isinstance(rows,list):
            raise ProviderError("O provedor não retornou uma lista de modelos válida.",kind="provider")
        for row in rows:
            if not isinstance(row,dict):
                continue
            identifier = row.get("id") or row.get("name")
            if not isinstance(identifier,str) or not identifier or len(identifier)>220 or any(ord(c)<32 for c in identifier):
                continue
            if secret.strip() and secret.strip() in identifier:
                continue
            if adapter=="gemini":
                match = _MODEL_GEMINI.fullmatch(identifier)
                if not match: continue
                identifier=match.group(1)
            if not _text_model(row,identifier,adapter):
                continue
            # A local Ollama server may list cloud shortcuts. Do not select
            # those identified as remote; never automatically pull models.
            if ollama and (identifier.lower().endswith((":cloud","-cloud")) or row.get("remote_model") or row.get("remote_host")):
                continue
            name=row.get("display_name") or row.get("displayName") or row.get("name") or identifier
            if not isinstance(name,str) or len(name)>220 or any(ord(c)<32 for c in name):
                name=identifier
            if secret.strip():
                name=name.replace(secret.strip(),"[CHAVE PROTEGIDA]")
            entry={"id":identifier,"name":name}
            pricing=row.get("pricing")
            if isinstance(pricing,dict):
                # Keep only numerical text-token prices returned by the provider.
                from decimal import Decimal,InvalidOperation
                prices={}
                invalid=False
                known={"prompt","completion","request","image","web_search","internal_reasoning","input_cache_read","input_cache_write"}
                for key,value in pricing.items():
                    try:
                        amount=Decimal(str(value))
                        if not amount.is_finite() or amount<0:invalid=True;continue
                        if key in known:prices[key]=str(amount)
                        elif amount!=0:invalid=True
                    except (InvalidOperation,ValueError,TypeError):invalid=True
                # A malformed or unfamiliar nonzero price must never turn a
                # partially valid zero quote into a verified-free candidate.
                if invalid:prices["_unverified"]="unknown"
                if prices:
                    entry["pricing"]=prices
            supported=row.get("supported_parameters")
            if isinstance(supported,list):
                entry["tools"]=("tools" in supported or "tool_choice" in supported)
            output=row.get("outputTokenLimit",row.get("max_completion_tokens"))
            if isinstance(output,int) and not isinstance(output,bool) and output>0:entry["output_token_limit"]=output
            context=row.get("context_length",row.get("inputTokenLimit",row.get("context_window")))
            if isinstance(context,int) and not isinstance(context,bool) and context>0:
                entry["context_length"]=context
            result[identifier]=entry
            if len(result)>=1500:
                return list(result.values())
        next_params = {}
        if isinstance(payload,dict):
            token=payload.get("nextPageToken")
            if isinstance(token,str) and token:
                next_params={"pageToken":token}
            elif payload.get("has_more") and isinstance(payload.get("last_id"),str):
                field="after_id" if adapter=="anthropic" else "after"
                next_params={field:payload["last_id"]}
        if not next_params:
            break
        value=next(iter(next_params.values()))
        if len(value)>2048 or value in seen_tokens or (secret.strip() and secret.strip() in value):
            break
        seen_tokens.add(value)
    return list(result.values())


def model_cost(model):
    """Pricing classification from returned numeric prices only, never name/alias."""
    from decimal import Decimal, InvalidOperation
    prices=model.get("pricing",{}) if isinstance(model,dict) else {}
    try:
        if not all(k in prices for k in ("prompt","completion")):return "unknown"
        values=[Decimal(str(x)) for x in prices.values()]
        if any(not x.is_finite() or x<0 for x in values):return "unknown"
        return "free" if all(x==0 for x in values) else "paid"
    except (InvalidOperation,ValueError,TypeError):return "unknown"

def recommend_model(models: list[dict], current: str = "", policy: str = "free_first") -> str:
    """Select only a returned text model; prefer verifiably zero prices by default."""
    if policy not in {"free_first","free_only","value"}:
        raise ProviderError("Política de modelos inválida.")
    from decimal import Decimal
    rows=[m if isinstance(m,dict) else {"id":m} for m in models]
    rows=[m for m in rows if isinstance(m.get("id"),str) and m["id"]]
    if policy=="free_only":rows=[m for m in rows if model_cost(m)=="free"]
    if not rows:return ""
    def ranking(row):
        value=row["id"];text=value.lower();cost=model_cost(row)
        # General coding/chat rather than embeddings/audio (already filtered).
        unstable=bool(re.search(r"(preview|experimental|exp-|beta|alpha|deprecated|router)",text))
        # Google's current legacy 2.x models may be visible in the catalog
        # but not accessible to newly created projects. Prefer current stable
        # text models only if actually returned; never fabricate model IDs.
        legacy=int(text.startswith(("gemini-1.","gemini-2.")))
        practical=not bool(re.search(r"(flash|mini|haiku|small|instant|lite|chat|instruct|medium|coder|gemini-helium)",text))
        capabilities=0 if row.get("tools") is True else (1 if row.get("tools") is None else 2)
        price=Decimal("Infinity")
        if cost!="unknown":price=Decimal(row["pricing"]["prompt"])+Decimal(row["pricing"]["completion"])
        # Cost policy controls the cost partition. Free is never inferred from an ID.
        tier={"free":0,"paid":1,"unknown":2}[cost] if policy!="value" else (0 if cost!="unknown" else 1)
        if policy=="value":return (tier,unstable,legacy,capabilities,practical,price,-min(row.get("context_length",0),128000),value)
        return (tier,unstable,legacy,capabilities,practical,price,-min(row.get("context_length",0),128000),len(value),value)
    # Preserve explicit caller preference only where it meets the selected cost partition.
    selected=min(rows,key=ranking)
    if current:
        match=next((m for m in rows if m["id"]==current),None)
        if match and (model_cost(match)==model_cost(selected) or policy=="value"):
            return current
    return selected["id"]


def test_connection(provider: dict, secret:str, cancel=None) -> dict:
    """Explicit, small inference test for one chosen model; may incur a small charge."""
    cfg=dict(provider)
    cfg["_connection_test"]=True
    # Simple reasoning requests can consume hidden output tokens before text.
    # Keep this explicit test bounded at the configured cap and 1024 tokens.
    limit=1024 if _adapter_name(cfg.get("adapter","openai"))=="gemini" or urlsplit(cfg.get("url") or "").hostname=="api.groq.com" else 256
    cfg["max_tokens"]=min(_integer(cfg.get("max_tokens"),4096,1,65536,"Limite de tokens"),limit)
    cfg["timeout"]=min(_integer(cfg.get("timeout"),60,5,90,"Tempo limite"),30)
    reply=call_provider(cfg,secret,"Responda em uma palavra.","Responda apenas OK.",cancel)
    return {"ok":True,"model":cfg["model"],"reply":reply[:100]}
