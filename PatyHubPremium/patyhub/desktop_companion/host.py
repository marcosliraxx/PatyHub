"""Transmit a single user-selected launch request over mTLS."""
import json,os,secrets,ssl,sys,time
from websockets.sync.server import serve

def main(app):
    if app not in ("calculator","editor"):raise ValueError()
    ctx=ssl.create_default_context(ssl.Purpose.CLIENT_AUTH,cafile=os.environ["PATY_CA"])
    ctx.verify_mode=ssl.CERT_REQUIRED
    ctx.load_cert_chain(os.environ["PATY_CERT"],os.environ["PATY_KEY"])
    def handle(ws):
        ref=secrets.token_hex(16)
        ws.send(json.dumps(dict(id=ref,app=app,ts=int(time.time()))))
        reply=json.loads(ws.recv(timeout=60))
        print("Aberto" if reply.get("id")==ref and reply.get("started") is True else "Recusado")
        server.shutdown()
    with serve(handle,"127.0.0.1",8790,ssl=ctx,max_size=4096) as server:server.serve_forever()

if __name__=="__main__":main(sys.argv[1])
