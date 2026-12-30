"""Precisely matched, private informational commands with no inference or effects."""
import datetime
import re
import unicodedata
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError

def kind(text):
    if not isinstance(text,str) or len(text)>180:return None
    plain="".join(c for c in unicodedata.normalize("NFD",text.casefold()) if unicodedata.category(c)!="Mn")
    plain=re.sub(r"^\s*(?:oi[,!]?\s+)?(?:paty|pati)[,!:]?\s+","",plain).strip(" .!?")
    patterns={"clock":r"(?:que horas sao(?: agora)?|qual (?:e )?a hora(?: agora)?|hora atual|me diga as horas)",
              "date":r"(?:que dia e hoje|qual (?:e )?a data de hoje|data de hoje|qual o dia de hoje)",
              "system":r"status do sistema",
              "status":r"(?:quanto de memoria (?:ram )?(?:esta livre|tem livre)|qual a memoria livre(?: do computador)?)"}
    return next((k for k,p in patterns.items() if re.fullmatch(p,plain)),None)

def answer(text,directory):
    action=kind(text)
    if not action:return None
    try:t=datetime.datetime.now(ZoneInfo("America/Belem"))
    except ZoneInfoNotFoundError:t=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-3)))
    if action=="clock":return f"São {t:%H:%M}, no horário de Belém."
    if action=="date":return f"Hoje é {t.day:02d}/{t.month:02d}/{t.year}."
    from .assistant_telemetry import snapshot
    m=snapshot(directory)
    v=m.get("ram_available_bytes")
    if action=="system":
        parts=[]
        cpu=m.get("cpu_percent")
        if isinstance(cpu,(int,float)):parts.append(f"CPU: {cpu:.1f}%".replace(".",","))
        total=m.get("ram_bytes")
        if isinstance(v,(int,float)) and isinstance(total,(int,float)) and 0<=v<=total:
            parts.append(f"RAM livre: {v/1073741824:.1f} de {total/1073741824:.1f} GB".replace(".",","))
        elif isinstance(v,(int,float)):parts.append(f"RAM livre: {v/1073741824:.1f} GB".replace(".",","))
        return "; ".join(parts)+"." if parts else "Não consegui identificar o uso do computador neste momento."
    if isinstance(v,(int,float)):return f"O computador está com {v/1073741824:.1f} GB de memória RAM livre.".replace(".",",",1)
    return "Não consegui identificar a memória livre neste momento."
