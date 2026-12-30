"""Private installer entry point for browser-mediated native consent.

The form sends only the expected e-mail and nickname over an anonymous local
pipe. The user's portal password is entered at the official browser login, not
by this native application. Device grant credentials stay DPAPI-sealed.
"""
from __future__ import annotations

import json
import sys
from types import SimpleNamespace
from .hosted_mobile import HostedMobile, RemoteError
from .store import InstanceLock, Store, StoreError, default_dir

MAX_INPUT = 8192

def handle(mode, stream, *, store_factory=Store, lock_factory=InstanceLock,
           directory=None, mobile_factory=HostedMobile):
    lock=mobile=None
    directory=directory or default_dir()
    try:
        lock=lock_factory(directory)
        store=store_factory(directory)
        mobile=mobile_factory(SimpleNamespace(store=store,account_access_required=True),start=False)
        existing=mobile.settings()
        if mode=="status":
            state=mobile.verify_entitlement() if existing.get("configured") else existing
            return {"ok":True,"existing":bool(existing.get("configured") or existing.get("enabled")),
                    "verified":bool(state.get("licensed") and state.get("account_verified")),
                    "message":state.get("message","")}
        if mode=="poll":return mobile.poll_browser_enrollment()
        if mode!="start":return {"ok":False,"message":"Operação inválida."}
        raw=stream.read(MAX_INPUT+1)
        if len(raw)>MAX_INPUT:return {"ok":False,"message":"Confira os campos informados."}
        try:data=json.loads(raw)
        except (ValueError,UnicodeError):return {"ok":False,"message":"Confira os campos informados."}
        if not isinstance(data,dict) or set(data)!={"email","device_name","confirmed"} or data["confirmed"] is not True:
            return {"ok":False,"message":"Confirme a conexão deste computador."}
        return mobile.start_browser_enrollment(data["email"],data["device_name"],confirmed=True)
    except RemoteError as exc:
        # Error messages from validators or fixed-origin HTTP allowlists only.
        return {"ok":False,"message":str(exc)}
    except (StoreError, OSError):
        return {"ok":False,"message":"Não foi possível acessar o perfil local. Feche a Central e tente novamente."}
    except Exception:
        return {"ok":False,"message":"A autorização não pôde ser confirmada. Confira o portal e tente novamente."}
    finally:
        if mobile:mobile.close()
        if lock:lock.close()

def main():
    import os
    if os.getenv("PATY_PG_SERVICE"):
        result={"ok":False,"message":"Conexão no instalador indisponível neste perfil PostgreSQL."}
    elif len(sys.argv)!=2 or sys.argv[1] not in ("status","start","poll"):
        result={"ok":False,"message":"Operação inválida."}
    else:
        result=handle(sys.argv[1],sys.stdin.buffer)
    print(json.dumps(result,ensure_ascii=True))
    return 0 if result.get("ok") else 1

if __name__=="__main__":
    raise SystemExit(main())
