"""Ferramentas locais com escopo explícito. Sem shell, scripts arbitrários ou login automático.

A autorização pertence ao coordenador (permissões da missão / aprovação individual).
As aprovações individuais precisam usar o hash retornado por preview_action.
A lista de ferramentas não constitui um sandbox de SO; use projetos controlados
pelo usuário, não diretórios compartilhados com processos locais não confiáveis.
"""
from __future__ import annotations
from .sandbox_runtime.browser_stream import private

import ast
import hashlib
import io
import ipaddress
import json
import os
import pathlib
import re
import socket
import stat
import shutil
import subprocess
import tempfile
import threading
import urllib.parse
import webbrowser
import xml.etree.ElementTree as ET
import zipfile
from typing import Any

MAX_FILE_BYTES = 1_000_000
MAX_LIST = 250
MAX_CONTENT = 100_000
MAX_STEPS = 8
MAX_BROWSER_TEXT = 20_000
_LOCK = threading.RLock()
_BROWSER_LOCK = threading.RLock()


class ActionError(ValueError):
    """Erro verificável, sem exposição de credenciais."""


_FS = {"listar", "ler", "criar", "editar", "pasta", "validar"}
_EXT = {"abrir", "navegar", "interagir", "aplicativo"}
_WINDOWS_RESERVED = {
    "con", "prn", "aux", "nul", "conin$", "conout$",
    *("com" + k for k in "123456789¹²³"),
    *("lpt" + k for k in "123456789¹²³"),
}
_BARRIER_NAMES = {
    ".git", ".svn", ".hg", ".ssh", ".gnupg", ".aws", ".azure", ".kube",
    ".docker", ".config", ".venv", "venv", "node_modules", "__pycache__",
    ".npmrc", ".pypirc", ".netrc", ".git-credentials", ".gitconfig",
    "wp-config.php", "credentials.json", "secrets.json", "tokens.json",
    "local.settings.json", "id_rsa", "id_ed25519", "ntuser.dat",
    "web.config", ".htaccess", ".user.ini", "autorun.inf",
}
_SENSITIVE_SUFFIXES = {".pem", ".key", ".pfx", ".p12", ".kdbx", ".cer", ".crt", ".ppk"}
_EXEC_SUFFIXES = {".exe", ".dll", ".com", ".scr", ".msi", ".msp", ".sys", ".lnk", ".url"}
_APPS = {"bloco_de_notas": "notepad.exe", "calculadora": "calc.exe",
         "paint": "mspaint.exe", "explorador": "explorer.exe"}
_APP_ALIASES = {"notepad": "bloco_de_notas", "calc": "calculadora",
                "mspaint": "paint", "explorer": "explorador"}


def _text(action: dict, key: str, *, default: str | None = None, max_len: int = MAX_FILE_BYTES) -> str:
    value = action.get(key, default)
    if not isinstance(value, str) or len(value) > max_len or "\x00" in value:
        raise ActionError(f"Campo inválido: {key}.")
    return value


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _fingerprint(*parts: Any) -> str:
    return _digest(json.dumps(parts, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _reparse(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def _check_path_component(part: str) -> None:
    folded = part.casefold()
    stem = folded.split(".", 1)[0]
    if (not part or part in {".", ".."} or part.endswith((" ", ".")) or stem in _WINDOWS_RESERVED
            or re.search(r'[<>:"|?*\x00-\x1f]', part)):
        raise ActionError("Nome de caminho inválido ou reservado.")
    if (folded in _BARRIER_NAMES or folded.startswith(".env") or
            folded.startswith(".patyhub") or folded.startswith("secret.") or
            folded.startswith("credentials.") or folded.startswith("token.") or
            folded.endswith((".credentials", ".secrets")) or
            pathlib.PurePath(folded).suffix in _SENSITIVE_SUFFIXES | _EXEC_SUFFIXES):
        raise ActionError("Arquivo ou pasta sensível/bloqueada.")


def _root(workspace: str | os.PathLike) -> pathlib.Path:
    if not isinstance(workspace, (str, os.PathLike)) or not os.fspath(workspace):
        raise ActionError("Selecione a pasta da missão.")
    base = pathlib.Path(workspace)
    if not base.is_absolute() or str(base).startswith(("\\\\", "//")):
        raise ActionError("A pasta da missão deve ser local e absoluta.")
    if base.parent == base or ".." in base.parts:
        raise ActionError("Selecione uma pasta de projeto, não a raiz do disco.")
    for component in base.parts[1:]:
        _check_path_component(component)
    for p in reversed([base, *base.parents]):
        try:
            info = p.lstat()
            if _reparse(info) or not stat.S_ISDIR(info.st_mode):
                raise ActionError("Pasta da missão inválida ou via link/junção.")
        except OSError as exc:
            raise ActionError("Pasta da missão indisponível.") from exc
    return base.resolve(strict=True)


def _path(workspace: str, relative: str, *, root_allowed: bool = False) -> pathlib.Path:
    base = _root(workspace)
    if not isinstance(relative, str):
        raise ActionError("Caminho relativo inválido.")
    # Treat both separators identically on every platform.
    if relative in {"", "."}:
        if root_allowed:
            return base
        raise ActionError("Informe caminho relativo de um arquivo.")
    value = relative.replace("\\", "/")
    if value.startswith("/") or re.match(r"^[a-zA-Z]:", value) or len(value) > 1024:
        raise ActionError("Caminho fora da pasta da missão.")
    parts = value.split("/")
    current = base
    for i, part in enumerate(parts):
        _check_path_component(part)
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            if i < len(parts) - 1:
                raise ActionError("Pasta pai não existe; crie a estrutura primeiro.")
            continue
        except OSError as exc:
            raise ActionError("Não foi possível verificar o caminho.") from exc
        if _reparse(info):
            raise ActionError("Links simbólicos e junções são bloqueados.")
        if i < len(parts) - 1 and not stat.S_ISDIR(info.st_mode):
            raise ActionError("Um componente do caminho não é pasta.")
        if i == len(parts) - 1 and not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
            raise ActionError("Tipo de arquivo não suportado.")
        if stat.S_ISREG(info.st_mode) and info.st_nlink > 1:
            raise ActionError("Links físicos são bloqueados.")
    try:
        current.resolve(strict=False).relative_to(base)
    except (ValueError, OSError) as exc:
        raise ActionError("Caminho fora da pasta da missão.") from exc
    return current


def validate_workspace(workspace: str) -> pathlib.Path:
    """Pasta local canônica e não sensível, sem links ou junções."""
    return _root(workspace)


def resolve_workspace_path(workspace: str, relative: str, *, root_allowed: bool = False) -> pathlib.Path:
    """Caminho do projeto, validado com os mesmos bloqueios das ferramentas."""
    return _path(workspace, relative, root_allowed=root_allowed)


def _read_bytes(path: pathlib.Path) -> bytes:
    if not path.is_file():
        raise ActionError("Arquivo não encontrado.")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
        with os.fdopen(fd, "rb") as source:
            info = os.fstat(source.fileno())
            if _reparse(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
                raise ActionError("Arquivo não regular ou via link físico.")
            if info.st_size > MAX_FILE_BYTES:
                raise ActionError("Arquivo excede o limite de 1 MB.")
            data = source.read(MAX_FILE_BYTES + 1)
    except OSError as exc:
        raise ActionError("Falha ao ler o arquivo.") from exc
    if len(data) > MAX_FILE_BYTES:
        raise ActionError("Arquivo excede o limite de 1 MB.")
    return data


def _decode(data: bytes) -> str:
    try:
        value = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ActionError("Apenas arquivos de texto UTF-8 são suportados.") from exc
    if "\x00" in value:
        raise ActionError("Arquivo binário bloqueado.")
    return value


def _origin(url: str) -> tuple[str, str, int]:
    try:
        parsed = urllib.parse.urlsplit(url)
        if (parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username or
                parsed.password or parsed.fragment or re.search(r"[\\\x00-\x20]", url)):
            raise ActionError("Informe URL HTTPS válida sem credenciais ou fragmento.")
        host = parsed.hostname.casefold().rstrip(".")
        if (host in {"localhost", "localhost.localdomain"} or host.endswith((".local", ".internal", ".localhost"))
                or "." not in host and ":" not in host):
            raise ActionError("Endereços de rede local não são permitidos.")
        try:
            ip = ipaddress.ip_address(host)
            if not ip.is_global:
                raise ActionError("Endereços IP não públicos são bloqueados.")
        except ValueError:
            # ActionError subclasses ValueError, so catch only the parser's error.
            if re.fullmatch(r"[0-9.]+", host) or ":" in host:
                ip = ipaddress.ip_address(host)
                if not ip.is_global:
                    raise ActionError("Endereços IP não públicos são bloqueados.")
        if any(re.search(r"password|senha|secret|otp|token|captcha|session|auth|api.?key", k, re.I)
               for k, _ in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)):
            raise ActionError("URL contém parâmetro de autenticação potencialmente sensível.")
        port = parsed.port or 443
    except (ValueError, UnicodeError) as exc:
        if isinstance(exc, ActionError):
            raise
        raise ActionError("URL inválida.") from exc
    return "https", host, port


def _validate_dns(url: str) -> None:
    _, host, port = _origin(url)
    try:
        resolved = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        if not resolved or any(not ipaddress.ip_address(x[4][0]).is_global for x in resolved):
            raise ActionError("O domínio resolve para uma rede não pública.")
    except OSError as exc:
        raise ActionError("Não foi possível validar o domínio.") from exc


def _browser_url(action: dict) -> str:
    url = _text(action, "url", default=action.get("caminho"), max_len=2048)
    _origin(url)
    return url


def _selector(value: Any) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 300 or any(x in value for x in ("\x00", ">>", "xpath=", "internal:")):
        raise ActionError("Informe seletor CSS simples e limitado.")
    return value


def _browser_steps(action: dict) -> list[dict]:
    values = action.get("passos")
    if not isinstance(values, list) or not 1 <= len(values) <= MAX_STEPS:
        raise ActionError("Informe de 1 a 8 passos explícitos.")
    result = []
    for step in values:
        if not isinstance(step, dict) or step.get("tipo") not in {"clicar", "preencher"}:
            raise ActionError("Somente clicar e preencher campos comuns são suportados.")
        new = {"tipo": step["tipo"], "seletor": _selector(step.get("seletor"))}
        if step["tipo"] == "preencher":
            new["texto"] = _text(step, "texto", max_len=2000)
        result.append(new)
    return result


_BINARY_SUFFIXES={".xlsx",".xlsm",".xls",".xlsb",".docx",".docm",".doc",".pptx",".pptm",".pdf",".zip",".png",".jpg",".jpeg"}

def _artifact_spec(action, path):
    """Only typed, internally generated OOXML, never arbitrary encoded bytes."""
    spec=action.get("artifact_spec")
    if not isinstance(spec,dict):raise ActionError("Especificação de arquivo inválida.")
    kind=spec.get("kind")
    if kind=="finance_xlsx" and path.suffix.casefold()==".xlsx":
        if set(spec)-{"kind","year","profile"}:raise ActionError("Dados de planilha inválidos.")
        year=spec.get("year")
        profile=spec.get("profile")
        if year is not None and (type(year) is not int or not 2000<=year<=2100):raise ActionError("Ano inválido.")
        if profile is not None and (not isinstance(profile,str) or len(profile)>40):raise ActionError("Perfil inválido.")
        return dict(spec)
    if kind=="docx" and path.suffix.casefold()==".docx":
        if set(spec)!={"kind","title","sections","academic"} or type(spec["academic"]) is not bool:raise ActionError("Dados de documento inválidos.")
        title=spec["title"];sections=spec["sections"]
        if not isinstance(title,str) or not 3<=len(title)<=1250 or not isinstance(sections,list) or not 1<=len(sections)<=8:
            raise ActionError("Documento inválido.")
        if any(not isinstance(row,list) or len(row)!=2 or any(not isinstance(x,str) or not x.strip() or "\x00" in x for x in row) or len(row[0])>120 or len(row[1])>16000 for row in sections):
            raise ActionError("Seções de documento inválidas.")
        if sum(len(row[1]) for row in sections)>64000:raise ActionError("Documento excede o limite.")
        return dict(spec)
    raise ActionError("Formato não suportado por este gerador.")

def _generate_artifact(spec):
    try:
        if spec["kind"]=="finance_xlsx":
            from .spreadsheets import financial_workbook
            data=financial_workbook(spec.get("year"))
        else:
            from .documents import save_docx
            buffer=io.BytesIO()
            save_docx(buffer,spec["title"],spec["sections"],academic=spec["academic"])
            data=buffer.getvalue()
        _verify_artifact(data,spec["kind"])
        return data
    except ActionError:raise
    except Exception as exc:raise ActionError("O gerador não produziu um arquivo válido. Nenhuma gravação foi iniciada.") from exc

def _verify_artifact(data,kind):
    """Validate generated bytes before committing, not model assertions."""
    if not isinstance(data,bytes) or not 0<len(data)<=MAX_FILE_BYTES:
        raise ActionError("O arquivo gerado ultrapassa o limite ou está vazio.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            names=set(package.namelist())
            if package.testzip() is not None or any("vbaproject" in name.casefold() or name.casefold().startswith("xl/externallinks/") for name in names):
                raise ValueError("unsafe package")
            core="xl/workbook.xml" if kind=="finance_xlsx" else "word/document.xml"
            if not {"[Content_Types].xml","_rels/.rels",core}<=names:raise ValueError("missing package")
            ET.fromstring(package.read(core))
        if kind=="finance_xlsx":
            from openpyxl import load_workbook
            book=load_workbook(io.BytesIO(data),read_only=True,data_only=False)
            try:
                if not {"Resumo","Lançamentos"}<=set(book.sheetnames):raise ValueError("missing sheets")
                if not any(cell.data_type=="f" for row in book["Resumo"].iter_rows(max_row=50,max_col=15) for cell in row):
                    raise ValueError("missing formulas")
            finally:book.close()
    except Exception as exc:raise ActionError("A verificação estrutural do arquivo Office falhou.") from exc

def _normalise(workspace: str, action: dict) -> tuple[dict, str, dict]:
    if not isinstance(action, dict):
        raise ActionError("A ação deve ser um objeto.")
    tipo = action.get("tipo")
    if tipo not in _FS | _EXT:
        raise ActionError("Ferramenta desconhecida; comandos/scripts arbitrários não são permitidos.")
    data: dict[str, Any] = {"tipo": tipo}
    meta: dict[str, Any] = {}
    if tipo in _FS:
        relative = _text(action, "caminho", default="." if tipo == "listar" else None, max_len=1024)
        path = _path(workspace, relative, root_allowed=tipo == "listar")
        data["caminho"] = relative
        meta["destino"] = str(path)
        if tipo == "listar" and not path.is_dir():
            raise ActionError("Pasta de listagem não encontrada.")
        if tipo in {"ler", "validar"}:
            meta["sha256_atual"] = _digest(_read_bytes(path))
        if tipo == "pasta" and path.exists():
            raise ActionError("Pasta de destino já existe.")
        if tipo=="criar" and "artifact_spec" in action:
            if path.exists():raise ActionError("O arquivo já existe; criar nunca sobrescreve.")
            data["artifact_spec"]=_artifact_spec(action,path)
            data["conteudo"]=_text(action,"conteudo",max_len=64000)
            meta["sha256_atual"]=None
            meta["formato"]=path.suffix.lstrip(".").upper()
            meta["gerador"]="Documento Office local; conteúdo vinculado à proposta"
        elif tipo in {"criar", "editar"}:
            if path.suffix.casefold() in _BINARY_SUFFIXES:raise ActionError("Não é possível gravar texto como arquivo binário.")
            content = _text(action, "conteudo")
            try:
                encoded = content.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise ActionError("Conteúdo não é UTF-8 válido.") from exc
            if len(encoded) > MAX_FILE_BYTES:
                raise ActionError("Conteúdo excede o limite de 1 MB.")
            data["conteudo"] = content
            meta["bytes"] = len(encoded)
            meta["sha256_novo"] = _digest(encoded)
            if tipo == "criar":
                if path.exists():
                    raise ActionError("O arquivo já existe; criar nunca sobrescreve.")
                meta["sha256_atual"] = None
            else:
                old = _read_bytes(path)
                meta["sha256_atual"] = _digest(old)
                meta["conteudo_anterior"] = _decode(old)
    elif tipo == "aplicativo":
        app = _text(action, "app", max_len=30).lower()
        app = _APP_ALIASES.get(app, app)
        if app not in _APPS:
            raise ActionError("Aplicativo não autorizado. Use bloco_de_notas, calculadora, paint ou explorador.")
        data["app"] = app
        relative = _text(action, "caminho", default="." if app == "explorador" else "", max_len=1024)
        if app == "explorador" and not relative:
            relative = "."
        data["caminho"] = relative
        if relative:
            if app == "calculadora":
                raise ActionError("Calculadora não aceita arquivo ou argumentos.")
            path = _path(workspace, relative, root_allowed=app == "explorador")
            if app == "explorador" and not path.is_dir():
                raise ActionError("Explorador exige uma pasta existente.")
            if app in {"bloco_de_notas", "paint"} and not path.is_file():
                raise ActionError("Aplicativo exige um arquivo existente.")
            if app == "paint" and path.suffix.lower() not in {".png", ".jpeg", ".jpg", ".bmp", ".gif"}:
                raise ActionError("Paint aceita somente imagens comuns.")
            meta["destino"] = str(path)
    else:
        url = _browser_url(action)
        data["url"] = url
        data["caminho"] = url
        if tipo == "navegar" and action.get("seletor"):
            data["seletor"] = _selector(action["seletor"])
        if tipo == "interagir":
            data["passos"] = _browser_steps(action)
    # Bind approval to exact normalized action, workspace and old content state.
    root = str(_root(workspace)) if workspace or tipo in _FS | {"aplicativo"} else ""
    snapshot = {k: v for k, v in meta.items() if k != "conteudo_anterior"}
    return data, _fingerprint(root, data, snapshot), meta


def preview_action(workspace: str, action: dict) -> dict:
    """Valida o escopo sem executar; retorna proposta e hash para aprovação."""
    with _LOCK:
        data, proposal_hash, meta = _normalise(workspace, action)
    return {
        **data,
        **meta,
        "hash": proposal_hash,
        "expected_hash": proposal_hash,
        "requer_aprovacao": data["tipo"] in _EXT | {"editar"},
        "mensagem": "Proposta verificada localmente; nenhuma ação executada.",
    }


def is_auto_allowed(action: dict, permissions: dict) -> bool:
    """Somente leitura/listagem/criação de novos arquivos podem ser pré-autorizadas."""
    if not isinstance(action, dict) or not isinstance(permissions, dict):
        return False
    tipo = action.get("tipo")
    if tipo not in {"listar", "ler", "criar", "pasta", "validar"}:
        return False
    equivalent = {"pasta": "criar", "validar": "ler"}.get(tipo, tipo)
    return (permissions.get(tipo) is True or permissions.get("permitir_" + tipo) is True
            or permissions.get(equivalent) is True or permissions.get("permitir_" + equivalent) is True)


def _list(path: pathlib.Path) -> list[dict]:
    entries = []
    for item in path.iterdir():
        try:
            _check_path_component(item.name)
            info = item.lstat()
            if _reparse(info):
                continue
            if stat.S_ISDIR(info.st_mode):
                entries.append({"nome": item.name, "tipo": "pasta"})
            elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                entries.append({"nome": item.name, "tipo": "arquivo", "bytes": info.st_size})
        except (ActionError, OSError):
            continue
        if len(entries) >= MAX_LIST:
            break
    return sorted(entries, key=lambda item: item["nome"].casefold())


def _atomic_write(workspace: str, data: dict, meta: dict, *, binary: bytes|None=None) -> None:
    target = _path(workspace, data["caminho"])
    content = data["conteudo"].encode("utf-8") if binary is None else binary
    fd, temporary = tempfile.mkstemp(prefix=".patyhub-", dir=target.parent)
    temp = pathlib.Path(temporary)
    try:
        with os.fdopen(fd, "wb") as fp:
            fp.write(content)
            fp.flush()
            os.fsync(fp.fileno())
        # Revalidate immediately before the commit.
        target = _path(workspace, data["caminho"])
        if data["tipo"] == "criar":
            if target.exists():
                raise ActionError("Arquivo já existe; nada sobrescrito.")
            try:
                # Atomic no-replace commit; if unavailable fail instead of unsafe overwrite.
                os.link(temp, target)
            except FileExistsError as exc:
                raise ActionError("Arquivo foi criado por outra ação; nada sobrescrito.") from exc
        else:
            old = _read_bytes(target)
            if _digest(old) != meta["sha256_atual"]:
                raise ActionError("Arquivo mudou desde a aprovação; revise novamente.")
            if os.name == "nt":
                # ReplaceFileW preserves existing file attributes/security descriptors.
                # Do not ignore merge errors; fail closed if Windows cannot preserve them.
                import ctypes
                from ctypes import wintypes
                replace = ctypes.WinDLL("kernel32", use_last_error=True).ReplaceFileW
                replace.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                    wintypes.DWORD, wintypes.LPVOID, wintypes.LPVOID]
                replace.restype = wintypes.BOOL
                if not replace(str(target), str(temp), None, 0, None, None):
                    raise ctypes.WinError(ctypes.get_last_error())
            else:
                os.chmod(temp, stat.S_IMODE(target.stat().st_mode))
                os.replace(temp, target)
    except OSError as exc:
        raise ActionError("Falha ao gravar de forma segura.") from exc
    finally:
        try:
            temp.unlink()
        except FileNotFoundError:
            pass


def _validate_syntax(workspace: str, data: dict, meta: dict) -> dict:
    target = _path(workspace, data["caminho"])
    actual = _read_bytes(target)
    if _digest(actual) != meta["sha256_atual"]:
        raise ActionError("Arquivo mudou desde a prévia.")
    content = _decode(actual)
    extension = target.suffix.lower()
    valid = False
    reason = ""
    try:
        if extension == ".py":
            ast.parse(content, filename=target.name)
            valid = True
        elif extension == ".json":
            json.loads(content)
            valid = True
        elif extension == ".xml":
            ET.fromstring(content)
            valid = True
        elif extension in {".php", ".js", ".mjs", ".cjs"}:
            executable_name = "php" if extension == ".php" else "node"
            executable = shutil.which(executable_name)
            if not executable:
                raise ActionError(f"Validador {executable_name} não instalado.")
            executable_path = pathlib.Path(executable).resolve(strict=True)
            try:
                executable_path.relative_to(_root(workspace))
            except ValueError:
                pass
            else:
                raise ActionError("Validador dentro do próprio projeto é bloqueado.")
            args = [str(executable_path)]
            args += ["-n", "-l", "--", str(target)] if extension == ".php" else ["--check", str(target)]
            environment = {k: v for k, v in os.environ.items()
                           if k.upper() in {"SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "LANG", "LC_ALL"}}
            check = subprocess.run(args, shell=False, env=environment, capture_output=True, text=True,
                                   timeout=10, errors="replace", cwd=str(target.parent))
            valid = check.returncode == 0
            if not valid:
                reason = (check.stderr or check.stdout or "Sintaxe inválida.")[:2000]
        else:
            raise ActionError("Validador disponível para Python, JSON, XML e, se instalados, PHP e JavaScript.")
    except ActionError:
        raise
    except (SyntaxError, ValueError, ET.ParseError) as exc:
        reason = f"{type(exc).__name__}: {getattr(exc, 'msg', 'sintaxe inválida')} (linha {getattr(exc, 'lineno', '?')})"
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ActionError("Falha ou tempo limite do validador.") from exc
    result = "Sintaxe válida; não é teste funcional." if valid else ("Sintaxe inválida: " + reason)
    return {"tipo": "validar", "caminho": data["caminho"], "valido": valid,
            "conteudo": result, "mensagem": result, "sha256": _digest(actual)}


def export_changed(workspace: str, changed: list[str], output: str) -> str:
    """Cria um novo ZIP apenas com arquivos indicados, sem sobrescrever destino."""
    if not isinstance(changed, list) or not 1 <= len(changed) <= 1000:
        raise ActionError("Informe uma lista de 1 a 1000 arquivos alterados.")
    if not isinstance(output, str) or not output.lower().endswith(".zip"):
        raise ActionError("Informe um nome ZIP relativo à pasta da missão.")
    with _LOCK:
        base = _root(workspace)
        destination = _path(workspace, output)
        if destination.exists():
            raise ActionError("O ZIP já existe; informe outro nome.")
        paths = []
        seen = set()
        for relative in changed:
            item = _path(workspace, relative)
            name = item.relative_to(base).as_posix()
            marker = name.casefold()
            if marker in seen or item == destination or not item.is_file():
                raise ActionError("Arquivo duplicado, não regular ou destino incluído na exportação.")
            seen.add(marker)
            paths.append((item, name))
        fd, temporary = tempfile.mkstemp(prefix=".patyhub-", dir=destination.parent)
        os.close(fd)
        temp = pathlib.Path(temporary)
        try:
            total = 0
            with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                for item, name in paths:
                    checked = _path(workspace, name)
                    content = _read_bytes(checked)
                    total += len(content)
                    if total > 100_000_000:
                        raise ActionError("ZIP excede o limite de 100 MB não comprimidos.")
                    info = zipfile.ZipInfo(name)
                    # Preserve useful portable file mode metadata in the archive.
                    info.external_attr = (stat.S_IFREG | stat.S_IMODE(checked.stat().st_mode)) << 16
                    info.compress_type = zipfile.ZIP_DEFLATED
                    archive.writestr(info, content)
            if _path(workspace, output).exists():
                raise ActionError("O ZIP já existe; nada sobrescrito.")
            os.link(temp, destination)
            return str(destination)
        except OSError as exc:
            raise ActionError("Falha ao criar o ZIP sem sobrescrever.") from exc
        finally:
            try:
                temp.unlink()
            except FileNotFoundError:
                pass


def _run_app(workspace: str, data: dict) -> dict:
    if os.name != "nt":
        raise ActionError("Abertura de aplicativos exige Windows.")
    system_root = pathlib.Path(os.environ.get("SystemRoot", r"C:\Windows"))
    app = data["app"]
    executable = system_root / ("explorer.exe" if app == "explorador" else "System32") 
    if app != "explorador":
        executable = executable / _APPS[app]
    if not executable.is_file():
        raise ActionError("Aplicativo padrão não encontrado no Windows.")
    arguments = [str(executable)]
    if data["caminho"]:
        target = _path(workspace, data["caminho"], root_allowed=app == "explorador")
        arguments.append(str(target))
    try:
        process = subprocess.Popen(arguments, cwd=str(_root(workspace)), shell=False)
    except OSError as exc:
        raise ActionError("Não foi possível abrir o aplicativo.") from exc
    return {"tipo": "aplicativo", "caminho": data["caminho"], "app": app, "pid": process.pid,
            "mensagem": "Aplicativo iniciado. Edição e fechamento da janela permanecem manuais."}


@private
def _run_browser(data: dict) -> dict:
    url = data["url"]
    _validate_dns(url)
    origin = _origin(url)
    if data["tipo"] == "abrir":
        if not webbrowser.open(url, new=2, autoraise=True):
            raise ActionError("O Windows não confirmou a abertura do navegador padrão.")
        return {"tipo": "abrir", "caminho": url, "mensagem": "Pedido de abertura enviado ao navegador padrão. A sessão não é controlada pelo PatyHub."}
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
    except ImportError as exc:
        raise ActionError("Instale o navegador: pip install playwright; python -m playwright install chromium.") from exc
    with _BROWSER_LOCK:
        try:
            with sync_playwright() as engine:
                browser = engine.chromium.launch(headless=False, timeout=15_000)
                context = browser.new_context(accept_downloads=False, service_workers="block",
                                              java_script_enabled=data["tipo"] == "interagir")
                try:
                    request_count = 0

                    def route_request(route):
                        nonlocal request_count
                        try:
                            request_count += 1
                            if request_count > 100:
                                route.abort()
                                return
                            target = route.request
                            if target.method not in {"GET", "HEAD"} or _origin(target.url) != origin:
                                route.abort()
                            else:
                                # Manual redirect inspection: Playwright routing alone may
                                # not intercept every request in a redirect chain.
                                response = route.fetch(max_redirects=0, timeout=8_000)
                                location = response.headers.get("location")
                                if 300 <= response.status < 400 and location:
                                    redirected = urllib.parse.urljoin(target.url, location)
                                    if _origin(redirected) != origin:
                                        route.abort()
                                        return
                                if int(response.headers.get("content-length", "0")) > 5_000_000:
                                    route.abort()
                                    return
                                route.fulfill(response=response)
                        except Exception:
                            # Route errors must not silently allow an unsafe request.
                            try:
                                route.abort()
                            except Exception:
                                pass

                    context.route("**/*", route_request)
                    # Route websocket traffic when the installed Playwright supports it.
                    if hasattr(context, "route_web_socket"):
                        context.route_web_socket("**/*", lambda websocket: websocket.close())
                    elif data["tipo"] == "interagir":
                        raise ActionError("Atualize Playwright para bloquear WebSockets antes de interagir.")
                    page = context.new_page()
                    context.on("page", lambda new_page: new_page.close() if new_page != page else None)
                    page.set_default_timeout(8_000)
                    response = page.goto(url, wait_until="domcontentloaded", timeout=20_000)
                    if not response or response.status >= 400 or _origin(page.url) != origin:
                        raise ActionError("A página não respondeu ou saiu do domínio aprovado.")
                    for step in data.get("passos", []):
                        element = page.locator(step["seletor"])
                        if element.count() != 1:
                            raise ActionError("Seletor não identifica exatamente um elemento.")
                        if step["tipo"] == "preencher":
                            tag_type = (element.get_attribute("type") or "").lower()
                            field_meta = " ".join(
                                (element.get_attribute(x) or "").lower()
                                for x in ("name", "id", "autocomplete", "aria-label", "placeholder")
                            )
                            if tag_type in {"password", "file", "hidden"} or re.search(r"password|senha|secret|otp|token|captcha|credit.?card|cvv|pin", field_meta):
                                raise ActionError("Campos de segredo, autenticação ou arquivo não são permitidos.")
                            element.fill(step["texto"], timeout=5_000)
                        else:
                            if element.evaluate("""e => (
                                (e.tagName === 'INPUT' && ['submit','image','file'].includes(e.type)) ||
                                (e.tagName === 'BUTTON' && e.form && e.type === 'submit')
                            )"""):
                                raise ActionError("Envio de formulário e uploads exigem controle manual.")
                            element.click(timeout=5_000)
                        if _origin(page.url) != origin:
                            raise ActionError("Navegação fora do domínio aprovado bloqueada.")
                    locator = page.locator(data.get("seletor", "body"))
                    if locator.count() != 1:
                        raise ActionError("Seletor de leitura não identifica exatamente um elemento.")
                    visible_text = locator.inner_text(timeout=5_000)[:MAX_BROWSER_TEXT]
                    return {"tipo": data["tipo"], "caminho": url, "url_final": page.url,
                            "conteudo": visible_text, "titulo": page.title()[:200],
                            "mensagem": "Sessão dedicada executada; leitura local do texto. Navegador fechado ao concluir."}
                finally:
                    context.close()
                    browser.close()
        except PlaywrightTimeout as exc:
            raise ActionError("Tempo limite da ação de navegador.") from exc
        except ActionError:
            raise
        except Exception as exc:
            # Playwright errors may contain private input values, avoid forwarding raw exception text.
            raise ActionError("Navegação/ação bloqueada ou indisponível no Chromium do PatyHub.") from exc


def execute_action(workspace: str, action: dict, *, expected_hash: str | None = None) -> dict:
    """Executa ação tipada e restrita. O coordenador decide a autorização de cada proposta."""
    with _LOCK:
        data, proposal_hash, meta = _normalise(workspace, action)
        tipo = data["tipo"]
        if tipo in _EXT | {"editar"} and expected_hash is None:
            raise ActionError("Esta ação exige aprovação individual com hash.")
        if expected_hash is not None and (not isinstance(expected_hash, str) or expected_hash != proposal_hash):
            raise ActionError("A proposta mudou; a aprovação anterior não serve.")
        if tipo == "listar":
            entries = _list(_path(workspace, data["caminho"], root_allowed=True))
            return {"tipo": tipo, "caminho": data["caminho"], "itens": entries,
                    "conteudo": json.dumps(entries, ensure_ascii=False),
                    "mensagem": f"{len(entries)} itens listados (limite {MAX_LIST})."}
        if tipo == "ler":
            read = _read_bytes(_path(workspace, data["caminho"]))
            if _digest(read) != meta["sha256_atual"]:
                raise ActionError("Arquivo mudou desde a prévia; tente novamente.")
            value = _decode(read)
            return {"tipo": tipo, "caminho": data["caminho"], "conteudo": value[:MAX_CONTENT],
                    "truncado": len(value) > MAX_CONTENT, "sha256": meta["sha256_atual"],
                    "mensagem": "Arquivo de texto lido localmente."}
        if tipo == "validar":
            return _validate_syntax(workspace, data, meta)
        if tipo == "pasta":
            try:
                _path(workspace, data["caminho"]).mkdir()
            except OSError as exc:
                raise ActionError("Não foi possível criar a pasta sem sobrescrever.") from exc
            return {"tipo": tipo, "caminho": data["caminho"], "mensagem": "Pasta criada."}
        if tipo in {"criar", "editar"}:
            spec=data.get("artifact_spec")
            content=_generate_artifact(spec) if spec else data["conteudo"].encode("utf-8")
            digest=_digest(content)
            _atomic_write(workspace,data,meta,**({"binary":content} if spec else {}))
            # Failure after commit is uncertain, not permission to retry.
            try:
                actual=_read_bytes(_path(workspace,data["caminho"]))
                if _digest(actual)!=digest:raise ValueError("digest changed")
                if spec:_verify_artifact(actual,spec["kind"])
            except Exception as exc:raise RuntimeError("Não foi possível confirmar os bytes gravados; confira o destino.") from exc
            ext=pathlib.Path(data["caminho"]).suffix.lstrip(".").upper() or "TXT"
            return {"tipo":tipo,"caminho":data["caminho"],"bytes":len(actual),"sha256":digest,"format":ext,
                    "validated":True,"mensagem":f"Arquivo {ext} gravado e reaberto: {len(actual)} bytes; SHA-256 {digest}."}
    # External actions use a separate lock/context; do not block independent file tools.
    if tipo == "aplicativo":
        return _run_app(workspace, data)
    return _run_browser(data)
