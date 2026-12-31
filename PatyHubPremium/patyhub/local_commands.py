"""Comandos do dia a dia executados na hora, sem IA, dentro da permissão concedida."""
import json
import os
import re
import shutil
import stat
import tempfile
import urllib.parse
import webbrowser
from pathlib import Path

from .operator_tools import OperatorError

_END = r"\s*[.!?]?\s*\Z"
_VERB = r"(?i)\A\s*(?:abra|abre|abrir|acesse|entre)\s+"
_APPS = {"bloco de notas":"notepad","notepad":"notepad","paint":"paint","calculadora":"calculator",
         "calculator":"calculator","word":"word","microsoft word":"word","excel":"excel","microsoft excel":"excel",
         "powerpoint":"powerpoint","microsoft powerpoint":"powerpoint"}
_APP_CANONICAL = {"notepad":"bloco de notas","calculator":"calculadora","word":"word","excel":"excel","powerpoint":"powerpoint","paint":"paint"}
_FOLDERS = {"downloads": "Downloads", "documentos": "Documents", "área de trabalho": "Desktop",
            "area de trabalho": "Desktop", "desktop": "Desktop"}
_APP = re.compile(_VERB + r"(?:o\s+|a\s+)?(" + "|".join(map(re.escape,sorted(_APPS,key=len,reverse=True))) + r")(?:\s+do\s+windows)?" + _END)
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
            return {"kind": kind, "value": value if kind == "mkdir" else _APP_CANONICAL[_APPS[value.lower()]] if kind=="app" else value.lower()}
    return None


def _safe_directory(path):
    path = Path(path)
    try:
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or path.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
            raise OperatorError("A pasta autorizada não pode ser um atalho/junção.")
        if path.resolve(strict=True) != path.absolute():
            raise OperatorError("O destino da pasta autorizada mudou.")
    except OSError as exc:
        raise OperatorError("A pasta autorizada não está disponível.") from exc
    return path


def _safe_file(path):
    try:
        info = path.lstat()
        return stat.S_ISREG(info.st_mode) and not path.is_symlink() and not (getattr(info, "st_file_attributes", 0) & 0x400)
    except OSError:
        return False


def _root(scope, name):
    for root in scope.get("roots") or []:
        if Path(root).name.casefold() == name.casefold():
            from .computer_mode import _folder
            return _safe_directory(_folder(scope,str(root)))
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
    folder = _data()
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder, delete=False) as f:
        temp = Path(f.name)
        json.dump(value, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(temp, folder / name)
    finally:
        temp.unlink(missing_ok=True)


def _organize(folder, cancel, gate, scope=None):
    from .computer_mode import permitted_path,_folder
    if scope is None:scope={"roots":[str(folder)]}
    folder = _safe_directory(_folder(scope,str(folder)))
    kinds = {"." + e: k for k, v in _TYPES.items() for e in v.split()}
    previous = _load("organizacao.json").get("moves", [])
    moves = list(previous) if isinstance(previous, list) else []
    count = 0
    for item in sorted(folder.iterdir()):
        gate()
        if cancel.is_set():
            break
        kind = kinds.get(item.suffix.lower())
        if not kind or item.name.startswith(".") or not _safe_file(item) or not permitted_path(scope,item):
            continue
        target = folder / kind / item.name
        if target.exists() or target.is_symlink() or not permitted_path(scope,target):
            continue
        try:
            target.parent.mkdir(exist_ok=True)
            _safe_directory(_folder(scope,str(target.parent)))
            # Write the intent before rename. If interrupted, undo safely detects
            # whether the original or destination actually exists.
            pending = [str(item), str(target)]
            moves.append(pending)
            _save("organizacao.json", {"moves": moves})
            gate()
            if cancel.is_set():
                break
            if target.exists() or target.is_symlink() or not _safe_file(item) or not permitted_path(scope,item) or not permitted_path(scope,target):
                raise OperatorError("O arquivo mudou durante a organização.")
            item.rename(target)
        except OSError:
            continue
        count += 1
    return f"{count} arquivo(s) organizados em {folder}. Diga “desfaça a organização” para voltar."


def _undo(scope, cancel=None, gate=lambda: None):
    from .computer_mode import permitted_path,_folder
    done, left = 0, []
    roots = [Path(r) for r in scope.get("roots") or []]
    labels = set(_TYPES)
    for pair in _load("organizacao.json").get("moves", []):
        gate()
        if not isinstance(pair, list) or len(pair) != 2 or not all(isinstance(v, str) for v in pair):
            continue
        a, b = map(Path, pair)
        try:
            root = next((r for r in roots if a.parent == r), None)
            if root is None or b.parent.parent != root or b.parent.name not in labels or a.name != b.name:
                left.append(pair); continue
            if not permitted_path(scope,a) or not permitted_path(scope,b):
                left.append(pair);continue
            _safe_directory(_folder(scope,str(root)))
            if a.exists() and not b.exists():
                # Intent persisted, but rename never happened; nothing to undo.
                continue
            if cancel is not None and cancel.is_set():
                left.append(pair); continue
            _safe_directory(_folder(scope,str(b.parent)))
            if not _safe_file(b) or a.exists() or a.is_symlink():
                left.append(pair); continue
            b.rename(a)
            done += 1
        except (OSError, OperatorError):
            left.append(pair)
    _save("organizacao.json", {"moves": left})
    return f"{done} arquivo(s) devolvidos ao lugar; {len(left)} pendente(s)."


def _find(term, scope, cancel, gate):
    from .computer_mode import permitted_path,_folder
    found, seen = [], 0
    for root in scope.get("roots") or []:
        if not permitted_path(scope,root):continue
        for base, dirs, files in os.walk(_safe_directory(_folder(scope,str(root))), followlinks=False):
            gate()
            if not permitted_path(scope,base):
                dirs[:]=[];continue
            safe = []
            for d in dirs:
                if d.startswith(".") or d == "node_modules":
                    continue
                try:
                    _safe_directory(_folder(scope,str(Path(base)/d)))
                    safe.append(d)
                except OperatorError:
                    pass
            dirs[:] = safe
            seen += len(files)
            found += [os.path.join(base, n) for n in files if term in n.casefold() and permitted_path(scope,Path(base)/n) and _safe_file(Path(base) / n)]
            if cancel.is_set() or len(found) >= 20 or seen > 20000:
                return "\n".join(found[:20]) + "\n(busca interrompida no limite)"
    return "\n".join(found) or "Nenhum arquivo encontrado nas pastas autorizadas."


def run_command(parsed, scope, cancel, gate, event=lambda text: None, session=None, receipts=None):
    gate()
    if cancel.is_set():
        raise OperatorError("Comando cancelado.")
    kind, value = parsed["kind"], parsed["value"]
    if kind == "chain":
        results = []
        for number, step in enumerate(parsed["steps"], 1):
            results.append(run_command(step, scope, cancel, gate, event, session=session, receipts=receipts))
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
        return run_command(steps, scope, cancel, gate, event, session=session, receipts=receipts)
    if kind == "status":
        d = shutil.disk_usage(Path.home())
        return f"Disco do perfil: {d.free / 1e9:.1f} GB livres de {d.total / 1e9:.1f} GB."
    if kind == "find":
        return _find(value.casefold(), scope, cancel, gate)
    if kind == "undo":
        return _undo(scope, cancel, gate)
    if kind == "organize":
        return _organize(_root(scope, _FOLDERS[value]), cancel, gate, scope)
    if kind in {"file", "tests"}:
        from .computer_mode import permitted_path,_folder
        desk = _root(scope, "Desktop")
        if kind == "file":
            files = {desk / value: parsed["text"]}
        else:
            folder = desk / "PatyHub-Teste"
            if not permitted_path(scope,folder):raise OperatorError("A pasta está excluída pelas Regras.")
            folder.mkdir(exist_ok=True)
            _safe_directory(folder)
            files = {folder / f"teste{i}.txt": f"Arquivo de teste {i}" for i in (1, 2, 3)}
        if any(not permitted_path(scope,path) for path in files):
            raise OperatorError("O destino está excluído pelas Regras ou é protegido.")
        if any(path.exists() or path.is_symlink() for path in files):
            raise OperatorError("Um dos arquivos já existe. Nada foi sobrescrito.")
        for path, text in files.items():
            gate()
            if cancel.is_set():
                raise OperatorError("Comando cancelado. Confira os arquivos já criados.")
            _safe_directory(_folder(scope,str(path.parent)))
            if not permitted_path(scope,path):raise OperatorError("O destino está excluído pelas Regras.")
            with path.open("x", encoding="utf-8") as f:
                f.write(text)
        return "Criado e conferido: " + ", ".join(str(p) for p in files if p.is_file())
    if kind == "known":
        kind, value = "site", _KNOWN[value]
    if kind == "youtube":
        gate()
        if cancel.is_set():raise OperatorError("Comando cancelado.")
        if not scope.get("allow_browser") or not webbrowser.open("https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": value}), new=2):
            raise OperatorError("Navegação não autorizada ou navegador indisponível.")
        if receipts is not None:receipts.append({"kind":"browser","confirmed":False})
        return f"Pedi ao navegador a busca no YouTube por “{value}”."
    if kind == "site":
        if not scope.get("allow_browser"):
            raise OperatorError("Navegação não autorizada em Permissões.")
        from .operator_tools import _url
        url=_url("https://"+value)
        gate()
        if cancel.is_set():raise OperatorError("Comando cancelado.")
        if not webbrowser.open(url, new=2):
            raise OperatorError("O Windows não abriu o navegador padrão.")
        if receipts is not None:receipts.append({"kind":"browser","confirmed":False})
        return f"Pedi ao seu navegador para abrir https://{value}."
    if kind in {"app","folder"}:
        if not scope.get("allow_apps"):
            raise OperatorError("Aplicativos não autorizados em Permissões.")
        def execute(active):
            if kind=="app":
                app=_APPS.get(value)
                if not app:raise OperatorError("Aplicativo não reconhecido no escopo autorizado.")
                return active.open_confirmed_app(app,gate)
            folder=_root(scope,_FOLDERS[value])
            return active.open_confirmed_folder(str(folder),gate)
        if session is not None:return execute(session)
        if os.name != "nt":raise OperatorError("Comando disponível somente no Windows.")
        from .computer_mode import ComputerSession
        with ComputerSession(scope,cancel=cancel) as active:
            active.authorization_gate=gate
            return execute(active)
    if os.name != "nt":raise OperatorError("Comando disponível somente no Windows.")
    target = _root(scope, "Desktop") / value
    from .computer_mode import permitted_path
    if not permitted_path(scope,target):raise OperatorError("O destino está excluído pelas Regras ou é protegido.")
    if target.exists():
        raise OperatorError("Já existe um item com esse nome. Nada foi alterado.")
    target.mkdir()
    return f"Pasta criada: {target}"
