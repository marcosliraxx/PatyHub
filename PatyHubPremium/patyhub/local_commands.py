"""Comandos do dia a dia executados na hora, sem IA, dentro da permissão concedida."""
import json
import os
import re
import shutil
import urllib.parse
import webbrowser
from pathlib import Path

from .operator_tools import OperatorError

_END = r"\s*[.!?]?\s*\Z"
_VERB = r"(?i)\A\s*(?:abra|abre|abrir|acesse|entre)\s+"
_APPS = {"bloco de notas": "notepad.exe", "paint": "mspaint.exe", "calculadora": "calc.exe"}
_FOLDERS = {"downloads": "Downloads", "documentos": "Documents", "área de trabalho": "Desktop",
            "area de trabalho": "Desktop", "desktop": "Desktop"}
_APP = re.compile(_VERB + r"(?:o\s+|a\s+)?(bloco de notas|paint|calculadora)" + _END)
_FOLDER = re.compile(_VERB + r"(?:a\s+)?(?:pasta\s+)?(?:de\s+|do\s+|da\s+|meus\s+|minha\s+)?"
                     r"(downloads|documentos|área de trabalho|area de trabalho|desktop)" + _END)
_SITE = re.compile(_VERB + r"(?:n?o\s+)?(?:site\s+)?(?:https://)?((?:[a-z0-9-]+\.)+[a-z]{2,})/?" + _END)
_MAKE = re.compile(r"(?i)\A\s*(?:crie|criar|cria)\s+(?:uma\s+)?pasta\s+(?:chamada\s+|com o nome\s+)?"
                   r"([\wÀ-ÿ][\wÀ-ÿ -]{0,59}?)\s+na\s+(?:área|area) de trabalho" + _END)


_KNOWN = {"youtube": "youtube.com", "gmail": "mail.google.com", "whatsapp": "web.whatsapp.com",
          "google drive": "drive.google.com", "agenda": "calendar.google.com"}
_TYPES = {"Imagens": "jpg jpeg png gif webp bmp svg", "Documentos": "pdf doc docx xls xlsx ppt pptx txt csv md",
          "Compactados": "zip rar 7z", "Videos": "mp4 mkv mov avi", "Audios": "mp3 wav m4a ogg", "Instaladores": "exe msi"}
_FIXED = {
    "known": _VERB + r"(?:o\s+|a\s+|meu\s+|minha\s+)?(youtube|gmail|whatsapp|google drive|agenda)" + _END,
    "youtube": r"(?i)\A\s*(?:pesquise|procure|toque)\s+no\s+youtube\s+(?:por\s+)?(.+?)" + _END,
    "organize": r"(?i)\A\s*(?:organize|organizar|arrume)\s+(?:a\s+pasta\s+|os\s+|meus\s+|a\s+|minha\s+)?(downloads|documentos|área de trabalho|desktop)" + _END,
    "undo": r"(?i)\A\s*desfa(?:ça|z|zer)\s+(?:a\s+)?organização" + _END,
    "find": r"(?i)\A\s*(?:procure|ache|encontre|localize)\s+(?:o\s+|os\s+)?arquivos?\s+(.+?)" + _END,
    "tests": r"(?i)\A\s*crie\s+(?:três|tres|3)\s+arquivos\s+de\s+teste.*\Z",
    "status": r"(?i)\A\s*(?:status|situação|situacao)\s+do\s+(?:computador|pc)" + _END,
    "routines": r"(?i)\A\s*(?:minhas|listar)\s+rotinas" + _END,
    "run": r"(?i)\A\s*(?:rodar?\s+|execute\s+)?(?:a\s+)?rotina\s+([\wÀ-ÿ ]{1,40}?)" + _END,
}
_FILE = re.compile(r"(?is)\A\s*crie\s+(?:um\s+)?arquivo\s+([\wÀ-ÿ-]{1,50}\.(?:txt|md))\s+com\s+(?:o\s+texto\s+)?(.{1,1500})\Z")
_SAVE = re.compile(r"(?is)\A\s*(?:salve|salvar|crie)\s+(?:a\s+)?rotina\s+([\wÀ-ÿ ]{1,40}?)\s*:\s*(.+)\Z")


def parse_command(objective):
    if not isinstance(objective, str) or len(objective) > 1800:
        return None
    m = _SAVE.match(objective)
    if m:
        steps = parse_command(m.group(2))
        return {"kind": "save", "value": m.group(1).strip().lower(), "text": m.group(2)} if steps else None
    m = _FILE.match(objective)
    if m:
        return {"kind": "file", "value": m.group(1), "text": m.group(2).strip()}
    parts = [p for p in re.split(r"(?i)\s*(?:;\s*(?:e\s+)?(?:depois\s+)?|,?\s+(?:e\s+)?depois\s+|,?\s+em seguida\s+)", objective) if p.strip()]
    if len(parts) > 1:
        steps = [parse_command(p) for p in parts[:8]]
        ok = len(parts) <= 8 and all(s and s["kind"] not in {"chain", "run", "save"} for s in steps)
        return {"kind": "chain", "value": "", "steps": steps} if ok else None
    for kind, pattern in _FIXED.items():
        m = re.match(pattern, objective)
        if m:
            return {"kind": kind, "value": m.group(1).strip().lower() if m.groups() else ""}
    for kind, pattern in (("app", _APP), ("folder", _FOLDER), ("site", _SITE), ("mkdir", _MAKE)):
        m = pattern.match(objective)
        if m:
            value = m.group(1).strip()
            return {"kind": kind, "value": value if kind == "mkdir" else value.lower()}
    return None


def _root(scope, name):
    for root in scope.get("roots") or []:
        if Path(root).name.casefold() == name.casefold():
            return Path(root)
    raise OperatorError(f"A pasta {name} não está autorizada em Permissões.")


def _data():
    from .store import default_dir
    path = Path(default_dir())
    path.mkdir(parents=True, exist_ok=True)
    return path


def _load(name):
    try:
        return json.loads((_data() / name).read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def _save(name, value):
    (_data() / name).write_text(json.dumps(value, ensure_ascii=False), "utf-8")


def _organize(folder, cancel, gate):
    kinds = {"." + e: k for k, v in _TYPES.items() for e in v.split()}
    moves = []
    for item in sorted(folder.iterdir()):
        gate()
        if cancel.is_set():
            break
        kind = kinds.get(item.suffix.lower())
        if not kind or item.name.startswith(".") or item.is_symlink() or not item.is_file():
            continue
        target = folder / kind / item.name
        if target.exists() or (folder / kind).is_symlink():
            continue
        try:
            target.parent.mkdir(exist_ok=True)
            item.rename(target)
        except OSError:
            continue
        moves.append([str(item), str(target)])
        _save("organizacao.json", {"moves": moves})
    return f"{len(moves)} arquivo(s) organizados em {folder}. Diga “desfaça a organização” para voltar."


def _undo(scope):
    done = 0
    roots = [Path(r) for r in scope.get("roots") or []]
    left = []
    for source, target in _load("organizacao.json").get("moves", []):
        a, b = Path(source), Path(target)
        if any(a.parent == r for r in roots) and b.is_file() and not a.exists():
            b.rename(a)
            done += 1
        else:
            left.append([source, target])
    _save("organizacao.json", {"moves": left})
    return f"{done} arquivo(s) devolvidos ao lugar; {len(left)} pendente(s)."


def _find(term, scope, cancel, gate):
    found, seen = [], 0
    for root in scope.get("roots") or []:
        for base, dirs, files in os.walk(root):
            gate()
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "node_modules"]
            seen += len(files)
            found += [os.path.join(base, n) for n in files if term in n.casefold()]
            if cancel.is_set() or len(found) >= 20 or seen > 20000:
                return "\n".join(found[:20]) + "\n(busca interrompida no limite)"
    return "\n".join(found) or "Nenhum arquivo encontrado nas pastas autorizadas."


def run_command(parsed, scope, cancel, gate, event=lambda text: None):
    gate()
    if cancel.is_set():
        raise OperatorError("Comando cancelado.")
    kind, value = parsed["kind"], parsed["value"]
    if kind == "chain":
        results = []
        for number, step in enumerate(parsed["steps"], 1):
            results.append(run_command(step, scope, cancel, gate, event))
            event(f"Passo {number}/{len(parsed['steps'])}: {results[-1]}")
        return "\n".join(results)
    if kind == "save":
        routines = _load("rotinas.json")
        routines[value] = parsed["text"]
        _save("rotinas.json", routines)
        return f"Rotina “{value}” salva. Para usar, diga: rotina {value}"
    if kind == "routines":
        return "\n".join(f"{k}: {v}" for k, v in _load("rotinas.json").items()) or "Nenhuma rotina salva."
    if kind == "run":
        steps = parse_command(_load("rotinas.json").get(value, ""))
        if not steps or steps["kind"] in {"run", "save"}:
            raise OperatorError(f"Rotina “{value}” não encontrada.")
        return run_command(steps, scope, cancel, gate, event)
    if kind == "status":
        d = shutil.disk_usage(Path.home())
        return f"Disco do perfil: {d.free / 1e9:.1f} GB livres de {d.total / 1e9:.1f} GB."
    if kind == "find":
        return _find(value.casefold(), scope, cancel, gate)
    if kind == "undo":
        return _undo(scope)
    if kind == "organize":
        return _organize(_root(scope, _FOLDERS[value]), cancel, gate)
    if kind in {"file", "tests"}:
        desk = _root(scope, "Desktop")
        if kind == "file":
            files = {desk / value: parsed["text"]}
        else:
            folder = desk / "PatyHub-Teste"
            folder.mkdir(exist_ok=True)
            files = {folder / f"teste{i}.txt": f"Arquivo de teste {i}" for i in (1, 2, 3)}
        for path, text in files.items():
            if path.exists():
                raise OperatorError(f"{path.name} já existe. Nada foi sobrescrito.")
            path.write_text(text, "utf-8")
        return "Criado e conferido: " + ", ".join(str(p) for p in files if p.is_file())
    if kind == "known":
        kind, value = "site", _KNOWN[value]
    if kind == "youtube":
        if not scope.get("allow_browser") or not webbrowser.open("https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": value}), new=2):
            raise OperatorError("Navegação não autorizada ou navegador indisponível.")
        return f"Pedi ao navegador a busca no YouTube por “{value}”."
    if kind == "site":
        if not scope.get("allow_browser"):
            raise OperatorError("Navegação não autorizada em Permissões.")
        if not webbrowser.open("https://" + value, new=2):
            raise OperatorError("O Windows não abriu o navegador padrão.")
        return f"Pedi ao seu navegador para abrir https://{value}."
    if os.name != "nt":
        raise OperatorError("Comando disponível somente no Windows.")
    if kind == "app":
        if not scope.get("allow_apps"):
            raise OperatorError("Aplicativos não autorizados em Permissões.")
        os.startfile(_APPS[value])
        return f"Pedi ao Windows para abrir: {value}."
    if kind == "folder":
        folder = _root(scope, _FOLDERS[value])
        os.startfile(str(folder))
        return f"Pasta aberta: {folder}"
    target = _root(scope, "Desktop") / value
    if target.exists():
        raise OperatorError("Já existe um item com esse nome. Nada foi alterado.")
    target.mkdir()
    return f"Pasta criada: {target}"
