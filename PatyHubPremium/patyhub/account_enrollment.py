"""Private installer entry point for a first-party account.

The Windows form invokes this module with only a fixed mode on argv; the
login arrives over an anonymous stdin pipe. stdout is a bounded JSON receipt,
not the submitted credentials. No requests are queued or executed here.
"""
from __future__ import annotations

import json
import sys
from types import SimpleNamespace
from .hosted_mobile import HostedMobile, RemoteError
from .store import InstanceLock, Store, StoreError, default_dir

# Payload accommodates the portal's existing 28KB UTF-8 password limit,
# including JSON escaping; no arbitrary local file or API is exposed.
MAX_INPUT = 180000

def handle(mode, stream, *, store_factory=Store, lock_factory=InstanceLock,
           directory=None, mobile_factory=HostedMobile):
    lock=mobile=None
    directory=directory or default_dir()
    try:
        lock=lock_factory(directory)
        store=store_factory(directory)
        mobile=mobile_factory(SimpleNamespace(store=store),start=False)
        existing=mobile.settings()
        if mode=="status":
            return {"ok":True,"existing":bool(existing.get("configured") or existing.get("enabled"))}
        if mode!="link":return {"ok":False,"message":"Operação inválida."}
        if existing.get("configured") or existing.get("enabled"):
            return {"ok":False,"message":"Já existe uma associação. Desconecte pela Central antes de trocar de conta."}
        raw=stream.read(MAX_INPUT+1)
        if len(raw)>MAX_INPUT:
            return {"ok":False,"message":"Confira os campos informados."}
        try:data=json.loads(raw)
        except (ValueError,UnicodeError):
            return {"ok":False,"message":"Confira os campos informados."}
        finally:raw=b""
        if not isinstance(data,dict) or set(data)!={"email","password","device_name","confirmed"} or data["confirmed"] is not True:
            return {"ok":False,"message":"Confirme a conexão deste computador."}
        try:
            state=mobile.enroll_account(data["email"],data.pop("password"),data["device_name"])
        finally:data.pop("password",None)
        return {"ok":bool(state.get("connected") and state.get("account_verified")),
                "message":"Computador associado à conta." if state.get("connected") and state.get("account_verified")
                          else "A conexão não foi confirmada. Use a Central local e tente novamente depois."}
    except RemoteError as exc:
        # RemoteError in this entrypoint originates in local validators or the
        # fixed-origin HTTP client's allowlisted/generic messages.
        return {"ok":False,"message":str(exc)}
    except (StoreError, OSError):
        return {"ok":False,"message":"Não foi possível acessar o perfil local. Feche a Central e tente novamente."}
    except Exception:
        return {"ok":False,"message":"A conexão não pôde ser confirmada. A Central local continua disponível."}
    finally:
        if mobile:mobile.close()
        if lock:lock.close()

def main():
    # Optional PostgreSQL migration is not managed by the Windows installer.
    # Do not unexpectedly bind the installation into a different database.
    import os
    if os.getenv("PATY_PG_SERVICE"):
        result={"ok":False,"message":"Conexão no instalador indisponível neste perfil PostgreSQL."}
    elif len(sys.argv)!=2 or sys.argv[1] not in ("status","link"):
        result={"ok":False,"message":"Operação inválida."}
    else:
        result=handle(sys.argv[1],sys.stdin.buffer)
    print(json.dumps(result,ensure_ascii=True))
    return 0 if result.get("ok") else 1

if __name__=="__main__":
    raise SystemExit(main())
