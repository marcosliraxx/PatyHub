"""Optional local-user password. Never used by the separately paired mobile API."""
from __future__ import annotations

import base64
from contextlib import contextmanager
import hashlib
import hmac
from http.cookies import CookieError, SimpleCookie
import secrets
import threading
import time
import unicodedata

from .store import StoreError

RECORD_KIND = "local_security"
RECORD_ID = "owner-login-v1"
COOKIE = "PatyHubLocalSession"
ITERATIONS = 600_000
SESSION_TTL = 12 * 60 * 60
MAX_SESSIONS = 16
ATTEMPT_LIMIT = 5
ATTEMPT_WINDOW = 60

class LocalAuthError(ValueError):
    pass

class LoginRateLimited(LocalAuthError):
    pass


def _digest(token):
    return hashlib.sha256(token.encode("ascii")).digest()


def _derive(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS, dklen=32)


def _encode(value):
    return base64.b64encode(value).decode("ascii")


def _valid_password(value):
    # Accept exactly what the owner entered, without trimming, composition
    # requirements or an artificial character limit. The HTTP JSON body is
    # bounded by the server's general request limit; malformed UTF-8 fails.
    if not isinstance(value,str) or not value:
        return False
    try:
        value.encode("utf-8")
    except UnicodeError:
        return False
    return True


def _valid_username(value):
    return isinstance(value,str) and value==value.strip() and 2<=len(value)<=80 and len(value.encode("utf-8"))<=320 and all(
        not unicodedata.category(c).startswith("C") for c in value)


def _cookie(token):
    # The Central is intentionally HTTP loopback; Secure is not supported by
    # all HTTP loopback browsers. This cookie is host-only (no Domain), scoped
    # to this host, HttpOnly and Strict. Do not expose this server remotely.
    return f"{COOKIE}={token}; Path=/; Max-Age={SESSION_TTL}; HttpOnly; SameSite=Strict"


def expired_cookie():
    return f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict"


class LocalAuth:
    def __init__(self,store,clock=time.monotonic):
        self.store=store
        self.clock=clock
        self.lock=threading.RLock()
        self.sessions={}
        self.failures=[]
        # Public nonce for the login form only. Never the Central API token.
        self.login_nonce=secrets.token_urlsafe(32)
        self._dummy_salt=secrets.token_bytes(16)

    def _record(self):
        try:
            return self.store.get(RECORD_KIND,RECORD_ID)
        except StoreError:
            return {"enabled":False}

    def enabled(self):
        with self.lock:
            row=self._record()
            # Unknown/malformed existing configurations fail closed.
            return row.get("enabled") is not False

    def settings(self):
        with self.lock:
            row=self._record()
            return {"enabled":row.get("enabled") is not False,
                    "username":row.get("username","") if row.get("enabled") is not False else "",
                    "min_password_length":1}

    def _save(self,values):
        try:
            self.store.modify(RECORD_KIND,RECORD_ID,lambda r:r.update(values))
        except StoreError:
            self.store.create(RECORD_KIND,{"id":RECORD_ID,**values})

    def _attempt(self):
        current=self.clock()
        self.failures=[t for t in self.failures if t>current-ATTEMPT_WINDOW]
        if len(self.failures)>=ATTEMPT_LIMIT:
            raise LoginRateLimited("Muitas tentativas. Aguarde um minuto e tente novamente.")

    def _verify(self,username,password,row):
        self._attempt()
        # A nonmatching username still takes a normal KDF. Inputs are bounded.
        try:
            salt=base64.b64decode(row["salt"],validate=True)
            expected=base64.b64decode(row["digest"],validate=True)
            if len(salt)!=16 or len(expected)!=32 or row.get("iterations")!=ITERATIONS or row.get("algorithm")!="pbkdf2-sha256":
                raise ValueError()
            user_match=_valid_username(username) and isinstance(row.get("username"),str) and hmac.compare_digest(username.casefold().encode("utf-8"),row["username"].casefold().encode("utf-8"))
            candidate=_valid_password(password)
            digest=_derive(password if candidate else "invalid candidate",salt)
            password_match=hmac.compare_digest(digest,expected)
            ok=bool(user_match and candidate and password_match)
        except (KeyError,ValueError,TypeError,UnicodeError):
            _derive("invalid candidate",self._dummy_salt)
            ok=False
        if ok:
            self.failures=[]
        else:
            self.failures.append(self.clock())
        return ok

    def _clean(self):
        current=self.clock()
        self.sessions={k:t for k,t in self.sessions.items() if t>current}

    def _issue(self):
        self._clean()
        while len(self.sessions)>=MAX_SESSIONS:
            self.sessions.pop(next(iter(self.sessions)))
        token=secrets.token_urlsafe(32)
        self.sessions[_digest(token)]=self.clock()+SESSION_TTL
        return token

    @staticmethod
    def _token(headers):
        values=headers.get_all("Cookie") or []
        if len(values)!=1 or len(values[0])>8192:
            return None
        try:
            parts=SimpleCookie()
            parts.load(values[0])
            token=parts[COOKIE].value
        except (CookieError,KeyError,ValueError):
            return None
        if len(token)!=43 or not token.isascii() or any(ch not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_" for ch in token):
            return None
        return token

    def authenticated(self,headers):
        with self.lock:
            if not self.enabled():
                return True
            self._clean()
            token=self._token(headers)
            return bool(token and _digest(token) in self.sessions)

    def login(self,username,password,nonce):
        with self.lock:
            row=self._record()
            if row.get("enabled") is False:
                raise LocalAuthError("O login local está desativado.")
            if not isinstance(nonce,str) or not hmac.compare_digest(nonce.encode("utf-8"),self.login_nonce.encode("utf-8")):
                raise LocalAuthError("Página de entrada inválida. Recarregue e tente de novo.")
            if not self._verify(username,password,row):
                raise LocalAuthError("Usuário ou senha incorretos.")
            return _cookie(self._issue())

    def configure(self,data):
        with self.lock:
            row=self._record()
            enabled=row.get("enabled") is not False
            action=data.get("action")
            if action not in {"setup","change","disable"}:
                raise LocalAuthError("Configuração de entrada inválida.")
            if not enabled and action!="setup" or enabled and action=="setup":
                raise LocalAuthError("A configuração mudou. Recarregue a página.")
            if enabled and not self._verify(row.get("username"),data.get("current_password"),row):
                raise LocalAuthError("A senha atual está incorreta.")
            if action=="disable":
                # Keep no usable credentials after the owner explicitly disables login.
                self._save({"enabled":False,"username":"","algorithm":"","salt":"","digest":"","iterations":0})
                self.sessions.clear()
                self.failures=[]
                return self.settings(),expired_cookie()
            username,password=data.get("username"),data.get("new_password")
            if not _valid_username(username):
                raise LocalAuthError("Informe um nome de usuário válido, com 2 a 80 caracteres.")
            try:
                valid=_valid_password(password) and password==data.get("confirm_password")
            except UnicodeError:
                valid=False
            if not valid:
                raise LocalAuthError("Informe uma senha não vazia e repita-a exatamente.")
            salt=secrets.token_bytes(16)
            digest=_derive(password,salt)
            self._save({"enabled":True,"username":username,"algorithm":"pbkdf2-sha256","salt":_encode(salt),
                        "digest":_encode(digest),"iterations":ITERATIONS})
            self.sessions.clear()
            self.failures=[]
            return self.settings(),_cookie(self._issue())

    def logout(self,headers):
        with self.lock:
            token=self._token(headers)
            if token:
                self.sessions.pop(_digest(token),None)
            return expired_cookie()

    @contextmanager
    def readiness_cookie(self):
        """Python-only trusted startup probe using an ordinary authenticated
        session. No special HTTP header, route, or bypass. Never persist token."""
        with self.lock:
            token=self._issue() if self.enabled() else None
        try:
            yield f"{COOKIE}={token}" if token else ""
        finally:
            if token:
                with self.lock:
                    self.sessions.pop(_digest(token),None)
