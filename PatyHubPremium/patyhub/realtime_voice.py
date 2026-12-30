"""Real speech-to-speech calls using the documented OpenAI Realtime GA API.

The local server mints a short-lived browser credential only for a configured
direct OpenAI account after explicit per-call consent. No chat history,
profile, documents, actions, or task contents are sent by this component.
Reference: https://developers.openai.com/api/docs/guides/voice-webrtc?voice-api=realtime
"""
from __future__ import annotations

import hashlib
from .voice_catalog import REALTIME_DEFAULT,REALTIME_VOICES,STYLE,MATURITY
import hmac
import json
import re
import secrets
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler


class RealtimeError(ValueError):
    """Sanitized error; do not include API responses, tokens, or raw exceptions."""


MODEL = "gpt-realtime-2.1"
VOICE = REALTIME_DEFAULT
MODEL_URL = "https://api.openai.com/v1"
TOKEN_URL = MODEL_URL + "/realtime/client_secrets"
MAX_SESSION_SECONDS = 900
CONSENT_SECONDS = 120
TOKEN_TTL = 60
NOTICE = (
    "A ligação usa áudio em tempo real da OpenAI e pode consumir créditos da API. "
    "O microfone será enviado à OpenAI apenas enquanto a ligação estiver aberta. As preferências de voz selecionadas também serão enviadas. "
    "Esta função não envia o histórico, instruções pessoais, arquivos ou tarefas, "
    "nem executa ações no computador. Encerre a ligação quando terminar."
)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _direct(p):
    return (
        isinstance(p, dict)
        and p.get("adapter") == "openai"
        and isinstance(p.get("url"), str)
        and p["url"].rstrip("/") == MODEL_URL
    )


class RealtimeVoice:
    """In-memory one-shot consent and local call reservation.

    The browser must close the actual RTCPeerConnection and all media tracks
    on stop and after MAX_SESSION_SECONDS. Server stop releases its reservation;
    it cannot remotely revoke a previously issued OpenAI client secret.
    """

    def __init__(self, store, opener=None):
        self.store = store
        self.opener = opener or build_opener(ProxyHandler({}), _NoRedirect())
        self.lock = threading.RLock()
        self._hmac_key = secrets.token_bytes(32)
        self._prepared = None
        self._active = None

    def available(self):
        accounts = []
        for p in self.store.all("provider"):
            if not _direct(p):
                continue
            try:
                key = self.store.secret(p)
            except Exception:
                continue
            if not isinstance(key, str) or not key or len(key)>4096 or any(ord(x)<33 for x in key):
                continue
            accounts.append({"id": p["id"], "name": str(p.get("name") or "OpenAI")[:200],
                             "url": MODEL_URL, "model": MODEL, "voice": VOICE})
        return accounts

    def _snapshot(self, provider_id, prefs=None):
        if not isinstance(provider_id, str) or not provider_id or len(provider_id) > 200:
            raise RealtimeError("Selecione uma conta OpenAI direta.")
        try:
            p = self.store.get("provider", provider_id)
            if not _direct(p):
                raise RealtimeError("Voz em tempo real exige conta OpenAI direta, não OpenRouter ou outro adaptador.")
            key = self.store.secret(p)
        except RealtimeError:
            raise
        except Exception:
            raise RealtimeError("Não foi possível abrir a credencial da conta OpenAI.") from None
        if not isinstance(key, str) or not key or len(key) > 4096 or any(ord(x) < 33 for x in key):
            raise RealtimeError("Configure a chave da conta OpenAI em Provedores.")
        safe = {"id": provider_id, "name": str(p.get("name") or "OpenAI")[:200], "url": MODEL_URL}
        raw = json.dumps({"provider": safe, "key": key, "model": MODEL, "voice_prefs": prefs or self._preferences(None)},
                         sort_keys=True, ensure_ascii=False).encode("utf-8")
        fingerprint = hmac.new(self._hmac_key, raw, hashlib.sha256).hexdigest()
        return safe, key, fingerprint

    def _release_expired(self):
        if self._active is not None and time.monotonic() >= self._active["deadline"]:
            self._active = None

    @staticmethod
    def _preferences(value):
        if value is None:value={}
        if not isinstance(value,dict) or set(value)-{"voice","rate","style","maturity","preview"}:
            raise RealtimeError("Preferências de voz inválidas.")
        voice=value.get("voice",VOICE);rate=value.get("rate",1.0);style=value.get("style","natural");maturity=value.get("maturity","neutral");preview=value.get("preview",False)
        if voice not in REALTIME_VOICES or type(rate) not in (int,float) or not .75<=rate<=1.5 or not isinstance(style,str) or style not in STYLE or not isinstance(maturity,str) or maturity not in MATURITY or type(preview) is not bool:
            raise RealtimeError("Selecione uma voz e preferências disponíveis.")
        return {"voice":voice,"rate":float(rate),"style":style,"maturity":maturity,**({"preview":True} if preview else {})}

    def prepare(self, provider_id, preferences=None):
        prefs=self._preferences(preferences)
        provider, _, fingerprint = self._snapshot(provider_id,prefs)
        with self.lock:
            self._release_expired()
            if self._active is not None:
                raise RealtimeError("Encerre a ligação atual antes de iniciar outra.")
            consent_key = secrets.token_urlsafe(32)
            self._prepared = {"key": consent_key, "fingerprint": fingerprint,
                              "until": time.monotonic() + CONSENT_SECONDS,"prefs":prefs}
        return {"provider": provider, "model": MODEL, "voice": prefs["voice"],"preferences":prefs,
                "consent_key": consent_key, "max_session_seconds": MAX_SESSION_SECONDS,
                "expires_in_seconds": CONSENT_SECONDS,
                "notice": "A amostra usa a voz OpenAI selecionada e pode consumir créditos. O microfone permanece desligado; apenas as preferências de voz são enviadas." if prefs.get("preview") else NOTICE}

    def start(self, provider_id, consent_key, approve):
        if approve is not True:
            raise RealtimeError("Autorize os custos e o envio do áudio desta ligação.")
        if not isinstance(consent_key, str) or len(consent_key) > 200:
            raise RealtimeError("A autorização desta ligação é inválida.")
        sid = secrets.token_urlsafe(24)
        with self.lock:
            self._release_expired()
            if self._active is not None:
                raise RealtimeError("Já existe uma ligação ativa.")
            saved = self._prepared
            self._prepared = None
            if (not saved or time.monotonic() > saved["until"]
                    or not hmac.compare_digest(consent_key, saved["key"])):
                raise RealtimeError("A autorização expirou ou a conta mudou. Prepare a ligação de novo.")
            prefs=saved["prefs"]
            _, key, fingerprint=self._snapshot(provider_id,prefs)
            if not hmac.compare_digest(fingerprint,saved["fingerprint"]):
                raise RealtimeError("A autorização expirou ou a conta mudou. Prepare a ligação de novo.")
            self._active = {"id": sid, "deadline": time.monotonic() + MAX_SESSION_SECONDS + TOKEN_TTL + 30}

        try:
            token, expires_at = self._mint(key,prefs)
            _, _, latest = self._snapshot(provider_id,prefs)
            if not hmac.compare_digest(fingerprint, latest):
                raise RealtimeError("A conta mudou enquanto a ligação era preparada. Tente novamente.")
            with self.lock:
                if not self._active or self._active["id"] != sid:
                    raise RealtimeError("Ligação cancelada.")
                self._active["deadline"]=time.monotonic()+MAX_SESSION_SECONDS+TOKEN_TTL
            return {"client_secret": token, "expires_at": expires_at, "model": MODEL,
                    "voice": prefs["voice"], "session_id": sid, "max_session_seconds": MAX_SESSION_SECONDS}
        except Exception:
            self.stop(sid)
            raise

    def stop(self, session_id):
        if not isinstance(session_id, str) or len(session_id) > 200:
            raise RealtimeError("Identificador da ligação inválido.")
        with self.lock:
            if self._active and hmac.compare_digest(self._active["id"], session_id):
                self._active = None
        return {"ok": True}

    def _mint(self, key, prefs=None):
        prefs=self._preferences(prefs)
        body = {
            "expires_after": {"anchor": "created_at", "seconds": TOKEN_TTL},
            "session": {
                "type": "realtime", "model": MODEL, "output_modalities": ["audio"],
                "instructions": (
                    "Você é Paty, assistente conversacional do PatyHub. Fale em português "
                    "brasileiro, de forma espontânea, calorosa e conversável. Use entonação expressiva, frases curtas, ritmo natural e reaja ao que a pessoa acabou de dizer; evite tom de locução, frases genéricas e jargão. Paty é seu nome, "
                    "não é o nome do usuário. Não repita saudações. Nessa ligação você apenas "
                    "conversa: não tem acesso aos arquivos, histórico ou ferramentas de "
                    "tarefas. Nunca afirme que executou ações. Sugira à pessoa usar a "
                    "conversa de texto da Central para preparar missões ou executar ações. "
                    +STYLE[prefs["style"]]+" "+MATURITY[prefs["maturity"]]
                ),
                "tools": [], "tool_choice": "none",
                "audio": {"input": {"turn_detection": None if prefs.get("preview") else {"type": "server_vad",
                           "create_response": True, "interrupt_response": True}},
                          "output": {"voice": prefs["voice"],"speed":prefs["rate"]}},
            },
        }
        req = Request(TOKEN_URL,
                      data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                      headers={"Authorization": "Bearer " + key,
                               "Content-Type": "application/json",
                               "Accept": "application/json"},
                      method="POST")
        try:
            with self.opener.open(req, timeout=20) as response:
                raw = response.read(256 * 1024 + 1)
                if len(raw) > 256 * 1024:
                    raise RealtimeError("A OpenAI retornou uma resposta inesperada para a ligação.")
                result = json.loads(raw)
        except HTTPError as error:
            if error.code in (401,403):
                message = "A conta OpenAI não autorizou o Realtime. Confira a chave e as permissões."
            elif error.code == 429:
                message = "A OpenAI limitou a ligação. Confira saldo ou limites e tente novamente."
            else:
                message = f"A OpenAI não iniciou a ligação (HTTP {error.code})."
            raise RealtimeError(message) from None
        except RealtimeError:
            raise
        except (URLError, TimeoutError, OSError):
            raise RealtimeError("Não foi possível conectar ao Realtime da OpenAI.") from None
        except Exception:
            raise RealtimeError("A OpenAI retornou uma resposta inválida para a ligação.") from None
        if not isinstance(result, dict):
            raise RealtimeError("Resposta inesperada da OpenAI ao iniciar a ligação.")
        ephemeral = result.get("value")
        expiry = result.get("expires_at")
        # The GA API returns a top-level value with the ek_ prefix. Fail closed;
        # do not allow an arbitrary API response to echo the long-lived key.
        if (not isinstance(ephemeral, str) or ephemeral == key
                or not re.fullmatch(r"ek_[A-Za-z0-9_-]{1,2048}", ephemeral)
                or not isinstance(expiry, int) or isinstance(expiry, bool)
                or not time.time() + 3 < expiry <= time.time() + 180):
            raise RealtimeError("Token temporário da OpenAI inválido ou expirado.")
        return ephemeral, expiry

