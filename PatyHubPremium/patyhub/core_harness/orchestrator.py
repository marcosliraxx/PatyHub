from dataclasses import asdict,dataclass
import re

@dataclass
class WorkingMemoryState:
    facts:list
    files:list
    pending:list
    turns:int

def compress(items,window=32000):
    if len(items)<8 and sum(len(str(x)) for x in items)<window*2.4:
        return items
    old=items[:-4]
    texts=[str(x.get("text",x.get("action",""))) for x in old]
    files=list(dict.fromkeys(re.findall(r'[\w.-]+\.(?:pdf|csv|docx|py|xlsx|pptx|txt)'," ".join(texts))))
    pending=[s[:220] for s,x in zip(texts,old) if x.get('ok') is False or re.search('pendente|falta|aguard',s,re.I)]
    return [{"working_memory":asdict(WorkingMemoryState([s[:320] for s in texts[-12:]],files[:30],pending[-6:],len(old)))}]+items[-4:]

PLANNER = (" Apresente na mensagem etapas, dependências, riscos e validações antes de agir. "
           "Para missões complexas distribua recortes independentes entre Navegação, Pesquisa e Dados. "
           "Cite apenas fontes recebidas ou verificadas. Solicite leitura quando faltarem evidências.")
