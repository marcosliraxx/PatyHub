"""Local policy or separate Unix socket service. Never accept approvals from the socket."""
import json
import os
import socket
import socketserver
from .injection_guard import AUTH, LINK

READ = {'ler','listar','validar','pesquisa','rascunho','criar','pasta'}
ASK = {'editar','abrir','navegar','interagir','aplicativo','email','whatsapp','calendar','companion','payment','post'}

def decide(tool,target=''):
    if not isinstance(target,str) or AUTH.search(target) or LINK.search(target):
        return 'DENY'
    if tool in READ:
        return 'ALLOW'
    return 'ASK_USER' if tool in ASK else 'DENY'

def check(store,actor,tool,target='',approved=False):
    from ..storage.audit_trail import log
    path = os.getenv('PATY_SENTINEL_SOCKET')
    if path:
        verdict = 'DENY'
        try:
            with socket.socket(socket.AF_UNIX) as s:
                s.settimeout(3)
                s.connect(path)
                s.sendall(json.dumps([tool,target]).encode()+b'\n')
                verdict = s.makefile('rb').readline(32).decode().strip()
        except (OSError,UnicodeError):
            pass
    else:
        verdict = decide(tool,target)
    log(store,actor,tool,verdict,approved=bool(approved))
    return verdict == 'ALLOW' or (verdict == 'ASK_USER' and approved is True)

class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(3)
        tool,target = json.loads(self.rfile.readline(8192))
        self.wfile.write((decide(tool,target)+'\n').encode())

if __name__ == '__main__':
    os.umask(0o117)
    with socketserver.ThreadingUnixStreamServer(os.environ['PATY_SENTINEL_SOCKET'],Handler) as server:
        server.serve_forever()
