import hmac
import hashlib
import json
from ..sentinel_security.injection_guard import envelope

def card(to,ref,summary):
    if not 0<len(summary)<=900:raise ValueError()
    buttons=[{"type":"reply","reply":{"id":choice+"_"+ref,"title":title}} for choice,title in
             (("yes","Aprovar uma vez"),("no","Negar"))]
    return dict(messaging_product="whatsapp",to=to,type="interactive",
                interactive=dict(type="button",body={"text":summary},action={"buttons":buttons}))

def parse(channel,body,headers,secret,owner):
    if not secret or not owner:raise PermissionError()
    if channel=="telegram":
        if not hmac.compare_digest(headers.get("X-Telegram-Bot-Api-Secret-Token",""),secret):raise PermissionError()
        m=json.loads(body)["message"]
        if m["chat"]["type"]!="private" or str(m["from"]["id"])!=owner:raise PermissionError()
        text=m["text"]
    elif channel=="whatsapp":
        sig="sha256="+hmac.new(secret.encode(),body,"sha256").hexdigest()
        if not hmac.compare_digest(headers.get("X-Hub-Signature-256",""),sig):raise PermissionError()
        m=json.loads(body)["entry"][0]["changes"][0]["value"]["messages"][0]
        if m["from"]!=owner:raise PermissionError()
        if m["type"]=="interactive":
            vote,ref=m["interactive"]["button_reply"]["id"].split("_",1)
            if vote not in ("yes","no"):raise PermissionError()
            return dict(ref=ref,approved=vote=="yes")
        text=m["text"]["body"]
    else:raise PermissionError()
    return dict(id=hashlib.sha256(body).hexdigest(),channel=channel,text=envelope(channel,text[:8000]))
