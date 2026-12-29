"""Explicitly confirmed local desktop satellite. No shell or arbitrary program paths."""
import json
import os
import ssl
import subprocess
import sys
import time
from tkinter import Tk,messagebox
from websockets.sync.client import connect

def serve():
    from ..sentinel_security.sentinel_daemon import decide
    ctx=ssl.create_default_context(cafile=os.environ["PATY_CA"])
    ctx.load_cert_chain(os.environ["PATY_CERT"],os.environ["PATY_KEY"])
    url=os.environ["PATY_BRIDGE"]
    if not url.startswith("wss://"):raise ValueError()
    if sys.platform=="win32":
        root=os.path.join(os.environ["SystemRoot"],"System32")
        apps={"calculator":[os.path.join(root,"calc.exe")],"editor":[os.path.join(root,"notepad.exe")]}
    elif sys.platform=="darwin":
        apps={"calculator":["/usr/bin/open","-a","Calculator"],"editor":["/usr/bin/open","-a","TextEdit"]}
    else:raise RuntimeError("Requer Windows ou macOS.")
    Tk().withdraw()
    seen=set()
    with connect(url,ssl=ctx,max_size=4096) as ws:
        for raw in ws:
            req=json.loads(raw)
            key=req["id"]
            app=req["app"]
            allowed=False
            if key not in seen and app in apps and abs(time.time()-req["ts"])<60 and decide("companion",app)=="ASK_USER":
                seen.add(key)
                if messagebox.askyesno("PatyHub",f"Abrir {app} uma vez neste computador?"):
                    subprocess.Popen(apps[app],shell=False)
                    allowed=True
            ws.send(json.dumps(dict(id=key,started=allowed)))

if __name__=="__main__":serve()
