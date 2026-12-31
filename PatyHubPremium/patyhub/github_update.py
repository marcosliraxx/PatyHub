"""Public GitHub release channel: pinned source, bounded ZIP, verified staged installation."""
from __future__ import annotations

import ast
import base64
import errno
import hashlib
import io
import stat
import zipfile
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request


REPOSITORY = "marcosliraxx/PatyHub"
BRANCH = "homologacao-3"
API = "https://api.github.com/repos/" + REPOSITORY
MANIFEST = "patyhub-release.json"
APP_DIR = "PatyHubPremium"
MAX_FILE = 3_000_000
MAX_TOTAL = 40_000_000
MAX_FILES = 1000
MAX_ARCHIVE = 45_000_000
MAX_ARCHIVE_ENTRIES = 5000
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
VERSION_RE = re.compile(r"(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\Z")
REQUIRED = {"app.py", "patyhub/__init__.py", "patyhub/store.py", "patyhub/engine.py",
            "patyhub/server.py", "patyhub/github_update.py", "patyhub/github_apply.py",
            "web/index.html", "web/app.js", "web/update.js", "web/style.css", "web/favicon.svg"}
ALLOWED_ROOT_FILES = {"app.py", "Instalador.ps1", "INSTALAR.cmd", "Iniciar.cmd", "Iniciar.ps1",
                      "Diagnostico.cmd", "Testar.cmd", "Instalar_Navegador_IA.cmd", "COMECE_AQUI.txt",
                      "LEIA-ME.txt", "NOVIDADES.txt", "VALIDACAO.txt", "COMPARATIVO_PROJETO.txt"}
STATE_FILE = "github-update-status.json"


class UpdateError(ValueError):
    """Sanitized message safe for the local UI."""


def version_tuple(value):
    match = VERSION_RE.fullmatch(value) if isinstance(value, str) else None
    if not match:
        raise UpdateError("Versão publicada inválida; informe uma versão X.Y.Z.")
    return tuple(map(int, match.groups()))


def read_version(root):
    try:
        program = ast.parse((Path(root) / "app.py").read_text(encoding="utf-8-sig"))
        versions = [node.value.value for node in program.body if isinstance(node, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == "VERSION" for t in node.targets)
                    and isinstance(node.value, ast.Constant)]
        if len(versions) != 1:
            raise ValueError()
        version_tuple(versions[0])
        return versions[0]
    except (OSError, SyntaxError, ValueError, TypeError):
        raise UpdateError("Não foi possível confirmar a versão local do PatyHub.") from None


def checked_path(path):
    # Strict portable relative paths; no Windows ADS, device names, traversal,
    # trailing dot/space, hidden directories, or names colliding on Windows.
    if not isinstance(path, str) or len(path) > 220 or "\\" in path:
        raise UpdateError("O manifesto contém um caminho inválido.")
    raw = path.split("/")
    if any(not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}", p) or p.endswith(".") or
           p.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL",
             *("COM"+str(i) for i in range(1, 10)), *("LPT"+str(i) for i in range(1, 10))}
           or p.lower() == "__pycache__" for p in raw):
        raise UpdateError("O manifesto contém um caminho inválido.")
    rel = PurePosixPath(path)
    if len(raw) == 1 and path in ALLOWED_ROOT_FILES:
        return rel
    if len(raw) >= 2 and raw[0] in {"patyhub", "web", "tests"}:
        # Constrain executable types to the source tree and static asset types.
        suffixes = {"patyhub": {".py"}, "tests": {".py"},
                    "web": {".js", ".html", ".css", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".ico", ".woff2", ".json"}}
        if rel.suffix.lower() in suffixes[raw[0]]:
            return rel
    raise UpdateError("O manifesto contém arquivos fora da aplicação permitida.")


def parse_manifest(data):
    try:
        obj = json.loads(data, object_pairs_hook=_unique_pairs)
    except (ValueError, TypeError, UnicodeError):
        raise UpdateError("Manifesto de atualização inválido.") from None
    if not isinstance(obj, dict) or obj.get("format") != 1 or type(obj.get("format")) is not int:
        raise UpdateError("Formato de manifesto não suportado.")
    version = obj.get("version")
    version_tuple(version)
    files = obj.get("files")
    if not isinstance(files, dict) or not REQUIRED <= files.keys() or len(files) > MAX_FILES:
        raise UpdateError("O manifesto está incompleto ou contém arquivos em excesso.")
    seen = set()
    for path, digest in files.items():
        checked_path(path)
        if not isinstance(digest, str) or not HEX64.fullmatch(digest) or path.casefold() in seen:
            raise UpdateError("O manifesto contém arquivos ou hashes inválidos.")
        seen.add(path.casefold())
    # Reject file-vs-directory conflicts, including differently cased parents.
    ancestors = set()
    spellings = {}
    for path in files:
        parts = path.split("/")
        for i in range(1, len(parts)+1):
            name = "/".join(parts[:i])
            key = name.casefold()
            if key in spellings and spellings[key] != name:
                raise UpdateError("O manifesto contém nomes conflitantes.")
            spellings[key] = name
            if i < len(parts):
                ancestors.add(key)
    if seen & ancestors:
        raise UpdateError("O manifesto contém nomes conflitantes.")
    return {"version": version, "files": files}


def _unique_pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate")
        result[key] = value
    return result


def transient_io(exc):
    """Windows sharing/lock errors and a bounded retry for access-denied only."""
    win = getattr(exc, "winerror", None)
    return win in {5, 32, 33} or (win is None and exc.errno in {errno.EACCES, errno.EPERM, errno.EBUSY})


def retry_io(action, attempts=6):
    for attempt in range(attempts):
        try:
            return action()
        except OSError as exc:
            if attempt + 1 == attempts or not transient_io(exc):
                raise
            time.sleep(min(0.08 * (2 ** attempt), 0.8))


def io_diagnostic(exc):
    win = getattr(exc, "winerror", None)
    if isinstance(win, int):
        return "WinError " + str(win)
    code = getattr(exc, "errno", None)
    return "erro de sistema " + str(code) if isinstance(code, int) else "erro de acesso"


def remove_temp(path):
    try:
        retry_io(lambda: path.unlink(missing_ok=True), attempts=3)
    except OSError:
        pass


def write_exclusive(path, data):
    # A retryable open cannot have written bytes. Never repeat stream.write()
    # in place after a partial write: retry whole private temp with fresh name.
    stream = path.open("xb")
    try:
        with stream:
            if stream.write(data) != len(data):
                raise OSError(errno.EIO,"short write")
            stream.flush()
            os.fsync(stream.fileno())
    except OSError:
        remove_temp(path)
        raise


def atomic_bytes(path, data, *, expected_new=False):
    path = Path(path)
    retry_io(lambda: path.parent.mkdir(parents=True, exist_ok=True))
    if expected_new and path.exists():
        raise FileExistsError(errno.EEXIST, "exclusive destination already exists")
    def create_temp():
        tmp = path.with_name(".paty-" + secrets.token_hex(8) + ".tmp")
        write_exclusive(tmp, data)
        return tmp
    tmp = retry_io(create_temp)
    try:
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        retry_io(lambda: os.replace(tmp, path))
    finally:
        remove_temp(tmp)


def atomic_json(path, obj):
    atomic_bytes(path, json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def read_json(path, default=None):
    try:
        path = Path(path)
        if retry_io(lambda: path.stat()).st_size > 65536:
            return default
        return json.loads(retry_io(lambda: path.read_text(encoding="utf-8"), attempts=3))
    except (ValueError, OSError):
        return default


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class GitHubClient:
    def __init__(self, token=None):
        # Public channel: never send local GitHub credentials. The optional
        # positional argument keeps the client constructor compatible with old tests.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())

    def _get(self, endpoint, *, allow_missing=False, max_bytes=5_000_000):
        # Endpoint comes exclusively from fixed literals or validated paths.
        # Never forward the Authorization header to a redirect or other host.
        url = API + endpoint
        request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                  "User-Agent": "PatyHubPremium-Updater"})
        try:
            with self._opener.open(request, timeout=20) as response:
                if response.status != 200 or response.geturl() != url:
                    raise UpdateError("Resposta inesperada do GitHub.")
                raw = response.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    raise UpdateError("Resposta do GitHub excede o limite permitido.")
                return json.loads(raw)
        except urllib.error.HTTPError as e:
            if allow_missing and e.code == 404:
                return None
            if e.code == 429 or (e.code == 403 and e.headers.get("X-RateLimit-Remaining") == "0"):
                raise UpdateError("O limite temporário do GitHub foi atingido. Tente mais tarde.") from None
            if e.code in {401, 403, 404}:
                raise UpdateError("O canal público do PatyHub não está acessível no GitHub. Tente de novo mais tarde.") from None
            raise UpdateError("O GitHub não retornou a versão solicitada.") from None
        except (OSError, ValueError, UnicodeError) as e:
            if isinstance(e, UpdateError):
                raise
            raise UpdateError("Falha de conexão ou resposta inválida do GitHub.") from None

    def commit(self):
        result = self._get("/git/ref/heads/" + BRANCH, max_bytes=100_000)
        obj = result.get("object") if isinstance(result, dict) else None
        if (not isinstance(obj, dict) or obj.get("type") != "commit" or
            not isinstance(obj.get("sha"), str) or not HEX40.fullmatch(obj["sha"])):
            raise UpdateError("Não foi possível fixar o commit da versão.")
        return obj["sha"]

    def content(self, path, commit, missing=False):
        if not HEX40.fullmatch(commit):
            raise UpdateError("Commit inválido.")
        if path != MANIFEST:
            if not path.startswith(APP_DIR + "/"):
                raise UpdateError("Caminho inválido.")
            checked_path(path[len(APP_DIR)+1:])
        endpoint = "/contents/" + urllib.parse.quote(path, safe="/") + "?ref=" + commit
        obj = self._get(endpoint, allow_missing=missing, max_bytes=4*MAX_FILE//3+120000)
        if obj is None and missing:
            return None
        if not isinstance(obj, dict) or obj.get("type") != "file" or obj.get("path") != path or obj.get("encoding") != "base64":
            raise UpdateError("O GitHub retornou um arquivo inválido.")
        if type(obj.get("size")) is not int or not 0 <= obj["size"] <= MAX_FILE:
            raise UpdateError("O arquivo publicado excede o limite permitido.")
        try:
            b = base64.b64decode("".join(obj["content"].split()), validate=True)
        except (TypeError, ValueError, KeyError, AttributeError):
            raise UpdateError("Conteúdo publicado inválido.") from None
        if len(b) != obj["size"]:
            raise UpdateError("Tamanho publicado não confere.")
        return b

    def archive(self, commit):
        if not isinstance(commit, str) or not HEX40.fullmatch(commit):
            raise UpdateError("Commit inválido.")
        url = "https://codeload.github.com/" + REPOSITORY + "/zip/" + commit
        request = urllib.request.Request(url, headers={"Accept":"application/zip",
                                                     "User-Agent":"PatyHubPremium-Updater"})
        try:
            with self._opener.open(request, timeout=45) as response:
                if response.status != 200 or response.geturl() != url:
                    raise UpdateError("O GitHub não retornou o pacote do commit solicitado.")
                data = response.read(MAX_ARCHIVE + 1)
                if len(data) > MAX_ARCHIVE:
                    raise UpdateError("O pacote publicado excede o limite de tamanho.")
                return data
        except (OSError, ValueError) as exc:
            if isinstance(exc, UpdateError):
                raise
            raise UpdateError("Não foi possível baixar o pacote publicado do GitHub.") from None


def unpack_verified(data, files, commit, stage, progress=lambda n: None):
    """Validate the entire archive directory and hash only manifest-selected files.
    Never call ZipFile.extract/extractall; extra repository files are not installed."""
    if not isinstance(data, bytes) or len(data) > MAX_ARCHIVE or not HEX40.fullmatch(commit):
        raise UpdateError("Pacote de atualização inválido.")
    prefix = REPOSITORY.rsplit("/", 1)[1] + "-" + commit
    expected = {prefix + "/" + APP_DIR + "/" + rel: (rel, h) for rel, h in files.items()}
    known, members, spellings, descendants = set(), {}, {}, set()
    file_names = set()
    total = 0
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_ARCHIVE_ENTRIES:
                raise UpdateError("O pacote contém arquivos em excesso.")
            for item in infos:
                raw = item.filename
                if raw != item.orig_filename or len(raw) > 450 or "\\" in raw or ":" in raw:
                    raise UpdateError("O pacote contém um caminho inseguro.")
                name = raw[:-1] if item.is_dir() else raw
                parts = name.split("/")
                if parts[0] != prefix or any(not p or p in {".",".."} or
                    p.endswith((".", " ")) or any(ord(c)<32 or ord(c)==127 for c in p)
                    for p in parts):
                    raise UpdateError("O pacote contém um caminho inesperado.")
                mode = (item.external_attr >> 16) & 0xFFFF
                file_type = stat.S_IFMT(mode)
                # Git archive emits normal regular files/directories; no links,
                # devices, FIFOs, or encrypted entries anywhere in the archive.
                if file_type not in {0, stat.S_IFREG, stat.S_IFDIR} or (
                   file_type==stat.S_IFDIR and not item.is_dir()) or (
                   file_type==stat.S_IFREG and item.is_dir()) or item.flag_bits & 1:
                    raise UpdateError("O pacote contém um tipo de arquivo inseguro.")
                key = name.casefold()
                if key in known:
                    raise UpdateError("O pacote contém nomes duplicados.")
                known.add(key)
                for i in range(1, len(parts)+1):
                    spelling = "/".join(parts[:i])
                    folded = spelling.casefold()
                    if folded in spellings and spellings[folded] != spelling:
                        raise UpdateError("O pacote contém nomes conflitantes.")
                    spellings[folded] = spelling
                    if i<len(parts):
                        descendants.add(folded)
                if not item.is_dir():
                    file_names.add(key)
                    if item.file_size < 0 or item.file_size > MAX_TOTAL:
                        raise UpdateError("Arquivo publicado excede o limite de tamanho.")
                    total += item.file_size
                    if total > MAX_TOTAL:
                        raise UpdateError("O pacote descompactado excede o limite de tamanho.")
                    if name in expected:
                        if item.file_size > MAX_FILE:
                            raise UpdateError("Arquivo da versão excede o limite de tamanho.")
                        members[name] = item
            if file_names & descendants:
                raise UpdateError("O pacote contém conflito de arquivo e diretório.")
            if set(members) != set(expected):
                raise UpdateError("O pacote publicado está incompleto.")
            for count, (name, (rel, digest)) in enumerate(expected.items(), 1):
                member = members[name]
                with archive.open(member) as stream:
                    blob = stream.read(MAX_FILE + 1)
                if len(blob) != member.file_size or hashlib.sha256(blob).hexdigest() != digest:
                    raise UpdateError("O hash de um arquivo publicado não confere.")
                target = stage.joinpath(*checked_path(rel).parts)
                try:
                    atomic_bytes(target, blob, expected_new=True)
                except OSError as exc:
                    # Relative path from the already validated manifest only.
                    raise UpdateError("Falha ao preparar arquivo da atualização: " + rel +
                                      " (" + io_diagnostic(exc) + "). A instalação anterior permanece intacta.") from None
                try:
                    progress(count)
                except Exception:
                    # Reporting is observational and cannot invalidate an
                    # otherwise verified file/archive.
                    pass
    except (zipfile.BadZipFile, zipfile.LargeZipFile, RuntimeError, OSError, ValueError, EOFError, NotImplementedError) as exc:
        if isinstance(exc, UpdateError):
            raise
        raise UpdateError("O arquivo ZIP publicado está ilegível ou inválido.") from None


def busy_engine(engine, *, include_closing=True):
    if any(bool(getattr(engine, n, None)) for n in ("active", "action_busy", "_test_workers")) or (include_closing and getattr(engine,"closing",False)):
        return True
    if any(bool(getattr(getattr(engine, name, None), "active", None)) for name in ("chat", "operator")):
        return True
    if bool(getattr(getattr(engine,"chat",None),"workers",0)):
        return True
    voice = getattr(getattr(engine, "realtime", None), "_active", None)
    if isinstance(voice, dict) and voice.get("deadline", float("inf")) > time.monotonic():
        return True
    ollama = getattr(getattr(engine, "ollama", None), "job", None)
    if isinstance(ollama, dict) and ollama.get("status") == "running":
        return True
    return False


def hidden_flags():
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def installed_root_ok(root, directory=None):
    if os.name != "nt" or not os.environ.get("LOCALAPPDATA"):
        return False
    from .windows_startup import _plain
    local=Path(os.environ["LOCALAPPDATA"]).absolute()
    expected=local/"Programs"/"PatyHubPremium"
    data=local/"PatyHubPremium"
    return (Path(root).absolute()==expected and _plain(expected) and _plain(expected/"app.py",file=True)
            and (directory is None or (Path(directory).absolute()==data and _plain(data))))


class GitHubUpdater:
    def __init__(self, engine, root, port=0, client_class=GitHubClient, busy_extra=lambda: False):
        self.engine, self.root, self.port = engine, Path(root).resolve(), int(port)
        self.directory = Path(engine.store.directory).resolve()
        self.secret_path = self.directory / "github-update.dpapi.json"
        self.client_class, self.busy_extra = client_class, busy_extra
        self.lock = threading.RLock()
        self.pending = None
        self.active = False
        self._status_memory = None
        self._detached = False

    def state(self):
        with self.lock:
            # While this process prepares the release, do not open the status
            # file on each UI poll; that prevents a sharing race with its writer.
            if self._status_memory and not self._detached:
                saved = self._status_memory
            else:
                saved = read_json(self.directory / STATE_FILE, {})
                if not isinstance(saved, dict):
                    saved = {}
                if self._status_memory and not saved:
                    saved = self._status_memory
            try:
                age=time.time()-(self.directory/STATE_FILE).stat().st_mtime
                recent_completion=saved.get("phase")=="success" and 0<=age<=90
            except (OSError,ValueError):recent_completion=False
            return {"version": read_version(self.root), "repository": REPOSITORY, "branch": BRANCH,
                    "recent_completion":recent_completion,
                    "configured": True, "public_channel": True,
                    "available_on_windows": installed_root_ok(self.root, self.directory), "active": self.active,
                    "status": {k: saved[k] for k in ("phase", "message", "version", "commit", "progress") if k in saved}}

    def _set(self, phase, message, **kw):
        snapshot={"phase": phase, "message": message, **kw}
        self._status_memory=snapshot
        try:
            atomic_json(self.directory / STATE_FILE, snapshot)
        except OSError:
            # The status is noncritical. Local UI can still read the current
            # in-memory snapshot and the package is neither rejected nor swapped
            # back merely because a progress-file reader held a Windows handle.
            pass

    def configure(self, data):
        # Backward-compatible endpoint; no token or credentials are needed or
        # stored by this public release channel. Old credentials can be removed.
        if not isinstance(data, dict):
            raise UpdateError("Configuração inválida.")
        with self.lock:
            if self.active:
                raise UpdateError("Há uma atualização em andamento.")
            if data.get("remove") is True:
                try:
                    self.secret_path.unlink()
                except FileNotFoundError:
                    pass
            elif data.get("token"):
                raise UpdateError("Não é preciso informar um token; o canal de atualização é público.")
            return self.state()

    def check(self):
        # Do not trust a moving branch between manifest and downloads.
        with self.lock:
            if self.active:
                raise UpdateError("Já existe uma atualização em andamento.")
            self.pending = None
            client = self.client_class(None)
            commit = client.commit()
            raw = client.content(MANIFEST, commit, missing=True)
            if raw is None:
                return {"available": False, "release_available": False, "version": read_version(self.root), "message": "Ainda não há uma versão publicada no canal de atualizações."}
            release = parse_manifest(raw)
            version = release["version"]
            current = read_version(self.root)
            if version_tuple(version) <= version_tuple(current):
                return {"available": False, "version": current, "message": "Nenhuma versão publicada mais recente."}
            challenge = secrets.token_urlsafe(24)
            self.pending = {"release": release, "commit": commit, "challenge": challenge,
                            "expires": time.monotonic() + 600}
            return {"available": True, "version": current, "target": version, "commit": commit,
                    "files": len(release["files"]), "challenge": challenge,
                    "url": "https://github.com/" + REPOSITORY + "/commit/" + commit}

    def install(self, data, *, authorize=None):
        with self.lock:
            if authorize is not None:authorize()
            if self.active:
                raise UpdateError("Já existe uma atualização em andamento.")
            if not installed_root_ok(self.root, self.directory):
                raise UpdateError("A atualização automática requer a Central instalada pelo instalador oficial no Windows.")
            pending = self.pending
            if (not pending or pending["expires"] < time.monotonic() or not isinstance(data, dict)
                or data.get("challenge") != pending["challenge"] or data.get("commit") != pending["commit"]
                or data.get("version") != pending["release"]["version"]):
                raise UpdateError("Consulte e confirme novamente esta versão específica.")
            with self.engine.lock:
                if busy_engine(self.engine) or self.busy_extra():
                    raise UpdateError("Há atividades em andamento. Aguarde a conclusão para atualizar.")
            client = self.client_class(None)
            self.active = True
            self._detached = False
            self.pending = None
            self._set("download", "Preparando atualização...", version=pending["release"]["version"],
                      commit=pending["commit"], progress=0)
            try:
                threading.Thread(target=self._prepare, args=(client,pending) if authorize is None else (client,pending,authorize), daemon=True).start()
            except (OSError, RuntimeError):
                self.active=False
                self._set("failed", "Não foi possível iniciar a preparação da versão.", progress=0)
                raise UpdateError("Não foi possível iniciar a preparação da versão.") from None
            return {"started": True}

    def _prepare(self, client, pending, authorize=None):
        version, commit = pending["release"]["version"], pending["commit"]
        files = pending["release"]["files"]
        stage = self.root.parent / ("PatyHub-update-stage-" + secrets.token_hex(16))
        worker = self.root.parent / ("PatyHub-update-worker-" + secrets.token_hex(16) + ".py")
        handed_off = False
        operation = "criação da pasta temporária"
        try:
            if authorize is not None:authorize()
            retry_io(lambda: stage.mkdir(mode=0o700))
            # Exactly one ZIP request regardless of the number of source files:
            # anonymous API limits would prevent per-file fetching on large releases.
            operation = "download do pacote"
            data = client.archive(commit)
            operation = "preparação dos arquivos"
            last_progress = [0.0]
            def progress(count):
                now=time.monotonic()
                if count != len(files) and count != 1 and now-last_progress[0] < 0.5:
                    return
                self._set("download", "Conferindo arquivos da versão...", version=version, commit=commit,
                          progress=int(count/len(files)*80))
                last_progress[0]=time.monotonic()
            unpack_verified(data, files, commit, stage, progress)
            if read_version(stage) != version:
                raise UpdateError("A versão no código não confere com o manifesto.")
            # Keep the installed runtime and the generated launch/test shortcuts.
            # This updater only handles source releases compatible with the installed runtime.
            operation = "preservação dos atalhos de execução"
            for name in ("Abrir_PatyHub.cmd", "Iniciar.cmd", "Diagnostico.cmd", "Testar.cmd"):
                old = self.root / name
                if old.is_file() and not old.is_symlink():
                    atomic_bytes(stage / name, retry_io(old.read_bytes))
            # The worker runs a trusted copy of the currently installed code, outside
            # the directory being replaced. It does preflight and rollback itself.
            operation = "preparação do atualizador"
            atomic_bytes(worker, retry_io(Path(__file__).with_name("github_apply.py").read_bytes), expected_new=True)
            with self.engine.lock:
                if authorize is not None:authorize()
                if busy_engine(self.engine) or self.busy_extra():
                    raise UpdateError("Uma atividade começou durante o download. Termine-a e tente novamente.")
                record = read_json(self.directory / "running.json", {})
                if not isinstance(record, dict) or not re.fullmatch(r"[0-9a-f]{32}", str(record.get("nonce", ""))):
                    raise UpdateError("A sessão local não pôde ser confirmada; reinicie a Central.")
                self.engine.closing = True
                self._set("handoff", "Arquivos verificados. Preparando reinício...", version=version, commit=commit, progress=85)
                try:
                    process = subprocess.Popen([sys.executable, str(worker), "--app", str(self.root), "--stage", str(stage),
                                      "--data", str(self.directory), "--nonce", record["nonce"], "--version", version,
                                      "--commit", commit, "--port", str(self.port)], cwd=str(self.root.parent),
                                      stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                      close_fds=True, creationflags=hidden_flags())
                except OSError:
                    self.engine.closing = False
                    raise UpdateError("Não foi possível iniciar o atualizador do Windows.") from None
                handed_off = True
                self._detached = True
            # The old Central must release the closing gate if the detached
            # worker fails preflight or cannot stop it. On success this daemon
            # naturally exits with the old Central.
            code = process.wait()
            if code != 0:
                with self.engine.lock:
                    self.engine.closing = False
                with self.lock:
                    self.active = False
                    self._detached = False
                result = read_json(self.directory / STATE_FILE, {})
                if not isinstance(result, dict) or result.get("phase") != "failed":
                    self._set("failed", "O atualizador não conseguiu concluir. Confira a instalação anterior.", version=version, commit=commit, progress=0)
                else:
                    self._status_memory = result
        except Exception as exc:
            with self.engine.lock:
                if not handed_off:
                    self.engine.closing = False
            if isinstance(exc, UpdateError):
                message=str(exc)
            elif isinstance(exc,OSError):
                message="Falha local na " + operation + " (" + io_diagnostic(exc) + "). A instalação anterior foi preservada."
            else:
                message="Não foi possível preparar a atualização. A instalação anterior foi preservada."
            self._set("failed", message, version=version, commit=commit, progress=0)
        finally:
            if not handed_off:
                shutil.rmtree(stage, ignore_errors=True)
                try: worker.unlink()
                except OSError: pass
                with self.lock: self.active = False
