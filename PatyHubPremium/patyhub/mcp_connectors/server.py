"""Host-side MCP stdio. One connector and read-only OAuth grant per process."""
import json
import os
import sys
from urllib.request import Request,build_opener,ProxyHandler
from ..providers import _NoRedirect
from ..sentinel_security.injection_guard import envelope

ENDPOINTS={
 "gmail":"https://gmail.googleapis.com/gmail/v1/users/me/messages?maxResults=20",
 "calendar":"https://www.googleapis.com/calendar/v3/calendars/primary/events?maxResults=30",
 "drive":"https://www.googleapis.com/drive/v3/files?pageSize=30",
 "github":"https://api.github.com/user/repos?per_page=30",
 "slack":"https://slack.com/api/conversations.list?limit=30",
 "notion":"https://api.notion.com/v1/search"}

def fetch(name):
    token=os.environ["PATY_OAUTH"]
    headers={"Authorization":"Bearer "+token,"Content-Type":"application/json","Notion-Version":"2022-06-28"}
    opener=build_opener(ProxyHandler({}),_NoRedirect())
    with opener.open(Request(ENDPOINTS[name],headers=headers,data=b'{"page_size":30}' if name=="notion" else None),timeout=15) as r:
        raw=r.read(250000).decode().replace(token,"[protegido]")
    return envelope(name,raw)

def rpc(name,packet):
    method=packet["method"]
    if method=="initialize":return dict(protocolVersion="2025-03-26",capabilities={"tools":{}},serverInfo=dict(name="paty-"+name,version="3.0.0"))
    if method=="ping":return {}
    if method=="tools/list":
        return dict(tools=[dict(name="list_"+name,description="Listar registros autorizados",inputSchema=dict(type="object",properties={},additionalProperties=False))])
    if method=="tools/call" and packet["params"]["name"]=="list_"+name and not packet["params"].get("arguments"):
        return dict(content=[dict(type="text",text=fetch(name))])
    raise ValueError()

if __name__=="__main__":
    name=sys.argv[1]
    if name not in ENDPOINTS:raise SystemExit(2)
    for line in sys.stdin:
        key=None
        try:
            packet=json.loads(line)
            if "id" not in packet:continue
            key=packet["id"]
            response={"result":rpc(name,packet)}
        except Exception:response={"error":{"code":-32603,"message":"Operação recusada ou indisponível."}}
        print(json.dumps(dict(jsonrpc="2.0",id=key,**response)),flush=True)
