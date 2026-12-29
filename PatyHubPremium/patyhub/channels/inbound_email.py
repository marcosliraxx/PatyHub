import email
import email.policy
import hashlib
from ..sentinel_security.injection_guard import envelope,mask

def inbound(raw):
    if len(raw)>5_000_000:raise ValueError()
    msg=email.message_from_bytes(raw,policy=email.policy.default)
    part=msg.get_body(preferencelist=("plain","html"))
    body=part.get_content() if part else ""
    label=mask(msg.get("subject","Sem assunto"))[:160]
    data=envelope(str(msg.get("from","email")),label+"\n"+body[:8000])
    return dict(id=hashlib.sha256(raw).hexdigest(),channel="email",
                text="Analise os prazos e prepare uma resposta para revisão. Não envie.\n"+data,
                draft="Olá, recebi sua mensagem sobre “"+label+"”. Vou verificar os detalhes e retornar.")
