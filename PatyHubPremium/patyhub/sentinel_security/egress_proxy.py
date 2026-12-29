"""Narrow Unix RPC, no arbitrary TCP or CONNECT. One service per cell."""
import json
import os
import socket
import socketserver
from urllib.request import Request
from .injection_guard import AUTH,LINK,mask
from ..providers import _read_response,ProviderError

MAX=8000000

class Policy:
    def __init__(self,trusted,public=()):
        self.trusted=set(trusted)
        self.public=set(public)
        self.tainted=False

    def private_read(self):
        self.tainted=True

    def allow(self,method,url):
        return url in self.trusted and method in {"GET","POST"} or (
            not self.tainted and url in self.public and method=="GET")

def send(path,packet,timeout=30):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(timeout)
        s.connect(path)
        s.sendall(json.dumps(packet).encode()+b'\n')
        result=json.loads(s.makefile("rb").readline(MAX))
        if "data" not in result:raise PermissionError()
        return result["data"]

def forward(path,req,timeout):
    headers={k.lower():v for k,v in req.header_items()}
    token=(headers.get("authorization") or headers.get("x-api-key") or headers.get("x-goog-api-key") or "").removeprefix("Bearer ")
    try:
        return send(path,dict(url=req.full_url,method=req.get_method(),token=token,
                              body=(req.data or b'').decode()),timeout)
    except Exception:
        raise ProviderError("O serviço de saída recusou a chamada ou ficou indisponível.") from None

def dispatch(policy,vault,d):
    if d=={"private":True}:
        policy.private_read()
        return True
    url,method=d["url"],d["method"]
    if not policy.allow(method,url) or method!="POST":raise PermissionError()
    secret=vault.resolve(d["token"],url)
    headers={"Content-Type":"application/json"}
    if url.startswith("https://api.anthropic.com/"):
        headers.update({"x-api-key":secret,"anthropic-version":"2023-06-01"})
    elif url.startswith("https://generativelanguage.googleapis.com/"):
        headers["x-goog-api-key"]=secret
    else:headers["Authorization"]="Bearer "+secret
    raw=d["body"]
    payload=json.loads(raw)
    if not isinstance(payload,dict) or not ("messages" in payload or "contents" in payload):
        raise PermissionError()
    def scrub(x):
        if isinstance(x,dict):return {k:scrub(v) for k,v in x.items()}
        if isinstance(x,list):return [scrub(v) for v in x]
        return mask(x) if isinstance(x,str) and (AUTH.search(x) or LINK.search(x)) else x
    payload=scrub(payload)
    result=_read_response(Request(url,data=json.dumps(payload).encode(),headers=headers),90,None)
    def redact(value):
        if isinstance(value,str):return value.replace(secret,"[protegido]")
        if isinstance(value,list):return [redact(v) for v in value]
        if isinstance(value,dict):return {redact(k):redact(v) for k,v in value.items()}
        return value
    return redact(result)

class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(10)
        try:
            packet=json.loads(self.rfile.readline(MAX))
            answer={"data":dispatch(self.server.policy,self.server.vault,packet)}
        except Exception:answer={"error":"DENY"}
        self.wfile.write(json.dumps(answer).encode()+b"\n")

if __name__=="__main__":
    from .authd_vault import Vault
    os.umask(0o117)
    with socketserver.ThreadingUnixStreamServer(os.environ["PATY_HOST_SOCKET"],Handler) as server:
        server.policy=Policy(os.environ["PATY_ENDPOINTS"].split(","))
        server.vault=Vault(os.environ["PATY_VAULT"])
        server.serve_forever()
