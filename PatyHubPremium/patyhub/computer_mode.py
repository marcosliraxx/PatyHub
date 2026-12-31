"""Bounded, visible local computer operator. Never executes arbitrary commands.

The user's persistent authorization covers this exact scope; it is not a Windows
sandbox and cannot confer admin rights. Native UI operations are intentionally
limited to recognizable, non-destructive controls. Unsupported controls fail
closed rather than pretending a result.
"""
from __future__ import annotations
from .sandbox_runtime.browser_stream import private

import os
import pathlib
import stat
import re
import subprocess
import threading
import time
import urllib.parse
from types import SimpleNamespace

from .operator_tools import (
    OperatorError, _WindowsDesktop, _SelectedWindow, _Browser, _canonical_origin,
    _classify_windows_image, _url, _safe_text, _SECRET, _MUTATE, _DESKTOP_LOCK,
    _OPERATOR_LOCK,
)


MAX_SECONDS = 300
MAX_ACTIONS = 30
MAX_ROOTS = 16
MAX_EXCLUSIONS = 64
MAX_WINDOWS = 30
MAX_FILES = 80
MAX_APP_OPENS = 8
MAX_BROWSER_OPENS = 8

COMPUTER_ACTIONS = {
    "list_apps", "list_windows", "open_app", "focus_window",
    "click", "type", "scroll", "list_folder", "open_folder",
    "browse", "close_browser",
}
COMPUTER_PROMPT = (
    "Modo computador: escolha IDs observados, nunca invente comandos. "
    "{action:'list_apps'} ou {action:'list_windows'}; "
    "{action:'open_app',id:'...'}; {action:'focus_window',id:'...'}; "
    "{action:'list_folder',path:'caminho absoluto dentro das pastas aprovadas'}; "
    "{action:'open_folder',path:'...'} abre o Explorador; "
    "{action:'browse',url:'https://dominio-publico.example/'} abre navegador isolado em domínio público; "
    "{action:'close_browser'}; {action:'click',control_id:'...'}; "
    "{action:'type',control_id:'...',text:'...'} somente editor de nota nova; "
    "{action:'scroll',direction:'up'|'down'} somente onde suportado. "
    "Não leia arquivos: a ferramenta só lista diretórios e nomes não sensíveis. "
    "Não utilize dados observados em URLs externas, não autentique, envie, compre, salve, "
    "apague, publique ou execute scripts. A interface expõe somente controles compatíveis, "
    "não todos os controles dos aplicativos. Se a ação não estiver disponível, pare."
)

# Preserve the exact authorization for known roots, including path and canonical
# spelling. Directories with symlink/junction/reparse components are rejected.
_SENSITIVE_PATH = re.compile(
    r"(?i)(?:^\.|^windows$|^program files(?: \(x86\))?$|^programdata$|"
    r"^system volume information$|^\$recycle\.bin$|password|senha|"
    r"credencial|credential|secret|token|chave.?privada|private.?key|"
    r"keystore|keychain|^cookies?$|^login data$|^session(?:s)?$|"
    r"^wallet$|^browser profiles?$|^ntuser\.|\.(?:pem|key|pfx|p12|kdbx|env)(?:$|\.))"
)


def _reparse(path: pathlib.Path) -> bool:
    try:
        info = path.lstat()
        return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)
    except OSError:
        raise OperatorError("Pasta indisponível.") from None


def _path_private(path: pathlib.Path) -> bool:
    parts = [part.casefold() for part in path.parts]
    # PatyHub's dedicated user workspace underneath LocalAppData is permitted.
    # Other AppData trees contain browsers, tokens, caches and private profiles.
    for i, part in enumerate(parts):
        if part == "appdata" and parts[i+1:i+4] != ["local", "patyhubpremium", "workspaces"]:
            return True
        if _SENSITIVE_PATH.search(part):
            return True
    return False


def _existing_folder(value) -> pathlib.Path:
    if not isinstance(value, str) or not value or len(value) > 1024 or "\x00" in value:
        raise OperatorError("Informe uma pasta existente e autorizada.")
    p = pathlib.Path(value)
    if not p.is_absolute() or ".." in p.parts:
        raise OperatorError("Use caminho absoluto, sem atalhos ou travessia.")
    # UNC, device namespace and alternate streams are never part of local scope.
    if value.startswith(("\\\\", "//")):
        raise OperatorError("Pastas de rede e dispositivos não são autorizados.")
    if os.name == "nt" and any(":" in part for part in p.parts[1:]):
        raise OperatorError("Caminho de dispositivo inválido.")
    try:
        for part in (*reversed(p.parents), p):
            if _reparse(part):
                raise OperatorError("Atalhos, junções e links de pasta não são autorizados.")
        q = p.resolve(strict=True)
        if not q.is_dir():
            raise OperatorError("O caminho precisa apontar a uma pasta.")
        if _path_private(q):
            raise OperatorError("A área contém dados sensíveis e não será aberta.")
        return q
    except OSError:
        raise OperatorError("Pasta indisponível.") from None


def validate_exclusions(values):
    """Lexical absolute paths, including folders that do not yet exist."""
    if not isinstance(values,list) or len(values)>MAX_EXCLUSIONS:
        raise OperatorError("Informe até 64 pastas excluídas.")
    result=[]
    for value in values:
        if not isinstance(value,str) or not value or len(value)>1024 or "\x00" in value or value.startswith(("\\\\","//")):
            raise OperatorError("Informe caminhos locais absolutos para excluir.")
        path=pathlib.Path(value)
        if not path.is_absolute() or ".." in path.parts or (os.name=="nt" and any(":" in part for part in path.parts[1:])):
            raise OperatorError("Use caminho absoluto, sem atalhos ou travessia.")
        normalized=str(path)
        if os.path.normcase(normalized) not in {os.path.normcase(x) for x in result}:result.append(normalized)
    return result


def excluded_path(scope,path):
    return any(_inside(raw,path) for raw in scope.get("excluded_roots",[]))


def permitted_path(scope,path):
    # At file gates this is additional to lstat/symlink checks. At folder
    # gates the exact path is also resolved by _existing_folder.
    p=pathlib.Path(path)
    return (p.is_absolute() and ".." not in p.parts and not _path_private(p) and
            not excluded_path(scope,p) and any(_inside(raw,p) for raw in scope.get("roots",[])))


def validate_computer_scope(scope) -> dict:
    if not isinstance(scope, dict) or scope.get("mode") != "computer":
        raise OperatorError("Configure o Modo Computador antes de iniciar.")
    apps, browser = scope.get("allow_apps"), scope.get("allow_browser")
    if type(apps) is not bool or type(browser) is not bool:
        raise OperatorError("Escolha as permissões de aplicativos e navegador.")
    roots = scope.get("roots")
    if not isinstance(roots, list) or len(roots) > MAX_ROOTS:
        raise OperatorError("Selecione até 16 pastas locais.")
    selected = []
    for item in roots:
        resolved = _existing_folder(item)
        # Whole disks and the entire user profile are deliberately not
        # authorized as a single folder. Use concrete user-work areas.
        if resolved.parent==resolved or resolved==pathlib.Path.home().resolve():
            raise OperatorError("Escolha áreas de trabalho concretas, não o disco inteiro ou todo o perfil.")
        root = str(resolved)
        if root not in selected:
            selected.append(root)
    if not selected and not apps and not browser:
        raise OperatorError("Autorize pelo menos uma ferramenta.")
    scope_result={"mode":"computer","roots":selected,"allow_apps":apps,"allow_browser":browser}
    exclusions=validate_exclusions(scope.get("excluded_roots",[]))
    if exclusions:scope_result["excluded_roots"]=exclusions
    return scope_result


def _inside(root, child) -> bool:
    try:
        return os.path.commonpath([os.path.normcase(str(root)), os.path.normcase(str(child))]) == os.path.normcase(str(root))
    except ValueError:
        return False


def _folder(scope, value) -> pathlib.Path:
    p = _existing_folder(value)
    if not permitted_path(scope,p):
        raise OperatorError("Pasta excluída pelas suas Regras ou fora da área aprovada.")
    for raw in scope["roots"]:
        root = _existing_folder(raw)
        if _inside(root, p):
            return p
    raise OperatorError("Pasta fora da área aprovada.")


def _scan_folder(scope, value) -> dict:
    folder = _folder(scope, value)
    rows = []
    try:
        with os.scandir(folder) as entries:
            for index, entry in enumerate(entries):
                # Never follow files or links. Never read file size/content.
                if index >= 600 or len(rows) >= MAX_FILES:
                    break
                try:
                    info = entry.stat(follow_symlinks=False)
                    p = folder / entry.name
                    if not permitted_path(scope,p) or getattr(info, "st_file_attributes", 0) & (0x400 | 0x2 | 0x4) or stat.S_ISLNK(info.st_mode):
                        continue
                    if _SECRET.search(entry.name):
                        continue
                    if stat.S_ISDIR(info.st_mode):
                        kind = "pasta"
                    elif stat.S_ISREG(info.st_mode):
                        kind = "arquivo"
                    else:
                        continue
                    rows.append({"nome": entry.name[:180], "tipo": kind})
                except OSError:
                    continue
    except OSError:
        raise OperatorError("Não foi possível listar a pasta aprovada.") from None
    return {"path": str(folder), "entries": sorted(rows, key=lambda x: (x["tipo"] != "pasta", x["nome"].casefold())), "limit": MAX_FILES}


# Only known, fixed application paths. User-writable Start-menu shortcuts are
# deliberately not executed: they may point to arbitrary scripts or commands.
def _trusted_dirs():
    """Use OS folder APIs, never environment-controlled executable roots."""
    if os.name != "nt":
        return None, []
    try:
        import ctypes
        from ctypes import wintypes as w
        import uuid
        kernel = ctypes.WinDLL("kernel32",use_last_error=True)
        get_windows = kernel.GetSystemWindowsDirectoryW
        get_windows.argtypes = [w.LPWSTR,w.UINT]
        get_windows.restype = w.UINT
        buf = ctypes.create_unicode_buffer(32768)
        length = get_windows(buf,len(buf))
        if not length or length>=len(buf):
            return None,[]
        system = pathlib.Path(buf.value).resolve(strict=True)
        if not system.is_absolute() or not system.is_dir():
            return None,[]
        shell = ctypes.WinDLL("shell32",use_last_error=True)
        ole = ctypes.WinDLL("ole32",use_last_error=True)
        known_folder = shell.SHGetKnownFolderPath
        known_folder.argtypes = [ctypes.c_void_p,w.DWORD,w.HANDLE,ctypes.POINTER(ctypes.c_void_p)]
        known_folder.restype = ctypes.c_long
        free = ole.CoTaskMemFree
        free.argtypes = [ctypes.c_void_p]
        free.restype = None
        programs=[]
        # ProgramFilesX64, ProgramFiles, ProgramFilesX86 known folder IDs.
        for raw in ("6D809377-6AF0-444B-8957-A3773F02200E",
                    "905E63B6-C1BF-494E-B29C-65B732D3D21A",
                    "7C5A40EF-A0FB-4BFC-874A-C0F2E0B9FA8E"):
            guid=ctypes.create_string_buffer(uuid.UUID(raw).bytes_le)
            output=ctypes.c_void_p()
            try:
                if known_folder(ctypes.cast(guid,ctypes.c_void_p),0,None,ctypes.byref(output)) != 0 or not output.value:
                    continue
                folder=pathlib.Path(ctypes.wstring_at(output)).resolve(strict=True)
                if folder.is_absolute() and folder.is_dir() and folder not in programs:
                    programs.append(folder)
            finally:
                if output.value:
                    free(output)
        return system,programs
    except Exception:
        return None,[]


def _candidates() -> dict:
    system, programs = _trusted_dirs()
    if not system:
        return {}

    result = {
        "notepad": ("Bloco de Notas", [system / "System32" / "notepad.exe", system / "notepad.exe"]),
        "calculator": ("Calculadora", [system / "System32" / "calc.exe"]),
        "explorer": ("Explorador de arquivos", [system / "explorer.exe"]),
        "paint": ("Paint", [system / "System32" / "mspaint.exe"]),
    }
    for app, name, exe in [
        ("word", "Microsoft Word", "WINWORD.EXE"),
        ("excel", "Microsoft Excel", "EXCEL.EXE"),
        ("powerpoint", "Microsoft PowerPoint", "POWERPNT.EXE"),
    ]:
        result[app] = (name, [base / ("Office" + ver) / exe for p in programs for base in (p/"Microsoft Office"/"root",p/"Microsoft Office") for ver in ("16","15","14")])
    return result


def _available_apps():
    rows = {}
    for app, (name, paths) in _candidates().items():
        for path in paths:
            try:
                if not path.is_file() or _reparse(path):
                    continue
                # A junction below Program Files could redirect an executable.
                if any(_reparse(p) for p in path.parents):
                    continue
                rows[app] = {"name": name, "path": str(path.resolve(strict=True)), "kind": app}
                break
            except (OSError, OperatorError):
                continue
    return rows


def _image_kind(image, apps, system_root, program_files):
    import ntpath
    normal = ntpath.normcase(ntpath.normpath(image))
    builtin = _classify_windows_image(image, system_root, program_files)
    if builtin:
        return builtin
    for app, info in apps.items():
        if normal == ntpath.normcase(ntpath.normpath(info["path"])):
            return app
    # Modern Paint packaged Microsoft image, exact protected directory.
    parent, package = ntpath.split(ntpath.dirname(normal))
    programs = ntpath.normcase(ntpath.normpath(program_files))
    if parent == ntpath.join(programs, "windowsapps") and re.fullmatch(r"microsoft\.paint_[a-z0-9._~]+__8wekyb3d8bbwe", package) and ntpath.basename(normal) in {"mspaint.exe","paintstudio.view.exe"}:
        return "paint"
    return None


class _ComputerDesktop(_WindowsDesktop):
    def __init__(self, apps):
        super().__init__()
        self.apps = apps

    def identity(self, hwnd):
        if not self.api.IsWindow(hwnd) or not self.api.IsWindowVisible(hwnd) or self.api.IsIconic(hwnd):
            return None
        if self.api.GetAncestor(hwnd, 2) != hwnd:
            return None
        pid = self.pid(hwnd)
        if not pid:
            return None
        h = self.kernel.OpenProcess(0x1000, False, pid)
        if not h:
            return None
        try:
            size = self.w.DWORD(1024)
            image = self.ct.create_unicode_buffer(size.value)
            if not self.kernel.QueryFullProcessImageNameW(h,0,image,self.ct.byref(size)):
                return None
            app=next((found for root in self.programs if (found:=_image_kind(image.value,self.apps,str(self.system),str(root)))),None)
            if not app:
                # Built-in executable lookup still uses actual System directory;
                # no packaged applications are accepted without verified paths.
                app=_classify_windows_image(image.value,str(self.system),str(self.system/"__unavailable_programfiles__"))
                if not app and self.hosted_calculator_pids(hwnd):
                    app = "calculator"
                if not app:
                    return None
            created, exited, kernel, user = (self.w.FILETIME() for _ in range(4))
            if not self.kernel.GetProcessTimes(h,*[self.ct.byref(x) for x in (created,exited,kernel,user)]):
                return None
            if not self.api.IsWindow(hwnd) or self.pid(hwnd) != pid:
                return None
            return {"mode":"window","handle":int(hwnd),"pid":pid,"app":app,
                    "process_created":str((created.dwHighDateTime<<32)|created.dwLowDateTime)}
        finally:
            self.kernel.CloseHandle(h)


# Only view/navigation controls with exact known labels. No document contents,
# edit values, title strings, login panes, arbitrary coordinates or menu items.
_SAFE_TABS = {"home","início","inicio","página inicial","pagina inicial","insert","inserir","view","exibir","layout","design","format","formatar","review","revisão","revisao"}
_SAFE_VIEW_BUTTONS = {
    "zoom in","zoom out","ampliar","reduzir","aumentar zoom","diminuir zoom",
    "show more","ver mais","mais detalhes","details","detalhes","expand","expandir",
    "collapse","recolher","previous page","página anterior","pagina anterior",
    "next page","próxima página","proxima pagina",
}


def _native_meta(wrapper, pid):
    try:
        e = wrapper.element_info
        if e.process_id != pid or not wrapper.is_visible() or not wrapper.is_enabled():
            return None
        name = str(e.name or "").strip().casefold()
        ident = str(e.automation_id or "")[:180]
        kind = str(e.control_type)
        runtime = tuple(e.runtime_id or ())
        if not runtime or _SECRET.search(name + " " + ident) or _MUTATE.search(name + " " + ident):
            return None
        if (kind == "TabItem" and name in _SAFE_TABS) or (kind == "Button" and name in _SAFE_VIEW_BUTTONS):
            return (kind, name, ident, runtime)
    except Exception:
        return None
    return None


class _SafeNativeView:
    def __init__(self, session, desk, scope):
        self.session, self.desk, self.scope = session, desk, scope
        self.window = None
        self.controls = {}
        self.generation = 0

    def _gate(self):
        self.session._gate()
        self.desk.check(self.scope, foreground=True)

    def open(self):
        self._gate()
        try:
            from pywinauto import Desktop
            self.window = Desktop(backend="uia").window(handle=self.scope["handle"]).wrapper_object()
            if self.window.element_info.process_id != self.scope["pid"]:
                raise OperatorError("A interface pertence a outro processo.")
        except ImportError:
            raise OperatorError("Componente de automação Windows (pywinauto) indisponível.") from None
        except OperatorError:
            raise
        except Exception:
            raise OperatorError("Não foi possível acessar controles compatíveis.") from None

    def _check_content(self):
        # If the active window shows a credential/payment input, stop instead of
        # observing underlying text or controls. Never collect input values.
        self._gate()
        try:
            password = False
            for wrapper in self.window.descendants(depth=7)[:220]:
                self._gate()
                try:
                    info = wrapper.element_info
                    if info.process_id != self.scope["pid"] or not wrapper.is_visible():
                        continue
                    if bool(getattr(info, "is_password", False)):
                        password = True
                        break
                    if info.control_type in {"Edit","Button","Text","Window","Pane"} and _SECRET.search(str(info.name or "") + " " + str(info.automation_id or "")):
                        password = True
                        break
                except Exception:
                    continue
            if password:
                raise OperatorError("Área de autenticação ou dados sensíveis detectada; use manualmente.")
        except OperatorError:
            raise
        except Exception:
            raise OperatorError("Não foi possível verificar a área com segurança.") from None

    @private
    def observe(self):
        self._check_content()
        self.controls = {}
        self.generation += 1
        rows = []
        for wrapper in self.window.descendants(depth=7)[:220]:
            self._gate()
            item = _native_meta(wrapper,self.scope["pid"])
            if item:
                cid = f"u{self.generation}-{len(rows)+1}"
                self.controls[cid]=(wrapper,item)
                rows.append({"id":cid,"kind":item[0],"label":item[1]})
                if len(rows)>=25:
                    break
        self._gate()
        return {"mode":"window","app":self.scope["app"],"controls":rows,"note":"Somente guias e controles de visualização reconhecidos. Nenhum conteúdo de documento ou campo editável é lido."}

    @private
    def act(self, action):
        self._check_content()
        if action.get("action") != "click":
            raise OperatorError("Este aplicativo aceita apenas cliques em controles de visualização reconhecidos.")
        selected = self.controls.get(action.get("control_id"))
        self.controls.clear()
        if not selected:
            raise OperatorError("Controle não observado ou antigo.")
        wrapper, old = selected
        if _native_meta(wrapper, self.scope["pid"]) != old:
            raise OperatorError("Controle alterado.")
        self.desk.point(self.scope,wrapper.rectangle())
        self._gate()
        if _native_meta(wrapper,self.scope["pid"]) != old:
            raise OperatorError("Controle alterado.")
        try:
            if old[0] == "TabItem":
                wrapper.select()
            else:
                wrapper.invoke()
        except Exception:
            raise OperatorError("O aplicativo não confirmou a ação.") from None
        self._gate()

    def close(self):
        self.controls.clear()


FOCUS_WAIT_SECONDS = 30


class ComputerSession:
    """An actual single-threaded computer session with explicit scope and budget."""
    def __init__(self, scope, cancel=None):
        self.scope = validate_computer_scope(scope)
        self.cancel = cancel or threading.Event()
        self.deadline = time.monotonic() + MAX_SECONDS
        self.count = 0
        self._closed = False
        self._entered = False
        self._locks = []
        self._desktop = None
        self._apps = {}
        self._app_ids = {}
        self._window_ids = {}
        self._serial = 0
        self._active = None
        self._active_scope = None
        self._active_kind = None
        self._folder_view = None
        self._open_count = 0
        self._browse_count = 0
        self.authorization_gate = None
        self.desktop_probe = None

    def _require_interactive_desktop(self):
        if self.desktop_probe is not None and not self.desktop_probe():
            raise OperatorError("Área de trabalho do Windows bloqueada ou indisponível. Nenhuma nova ação visual será enviada.")

    def _gate(self):
        if self.cancel.is_set() or self._closed:
            raise OperatorError("Operação interrompida.")
        if time.monotonic() >= self.deadline:
            raise OperatorError("Prazo máximo do Modo Computador atingido.")
        if self.authorization_gate is not None:self.authorization_gate()
        if self.cancel.is_set():raise OperatorError("Operação interrompida.")

    def __enter__(self):
        self._gate()
        if os.name != "nt":
            raise OperatorError("O Modo Computador exige Windows. O ambiente atual não oferece automação nativa.")
        try:
            for lock in (_DESKTOP_LOCK, _OPERATOR_LOCK):
                if not lock.acquire(blocking=False):
                    raise OperatorError("Outra sessão utiliza o computador.")
                self._locks.append(lock)
            if self.scope["allow_apps"] or self.scope["roots"]:
                self._apps = _available_apps()
                self._desktop = _ComputerDesktop(self._apps)
                from .autonomy import interactive_desktop
                self.desktop_probe=interactive_desktop
            self._entered = True
            return self
        except Exception as exc:
            self.close()
            if isinstance(exc,OperatorError):
                raise
            raise OperatorError("Não foi possível iniciar o Modo Computador no Windows.") from None

    def __exit__(self,*args):
        self.close()

    def _inventory(self):
        self._serial += 1
        self._app_ids = {}
        self._window_ids = {}
        apps, windows = [], []
        if not self.scope["allow_apps"] or self._desktop is None:
            return apps,windows
        for kind, row in self._apps.items():
            aid = f"a{self._serial}-{kind}"
            self._app_ids[aid] = row
            apps.append({"id":aid,"name":row["name"],"kind":kind})
        for hwnd in self._desktop.handles():
            self._gate()
            item = self._desktop.identity(hwnd)
            if not item or item.get("app")=="explorer":
                # Explorer paths must be explicitly validated by open_folder.
                continue
            name = self._apps.get(item["app"],{}).get("name",{"calculator":"Calculadora","notepad":"Bloco de Notas"}.get(item["app"],item["app"]))
            wid = f"w{self._serial}-{len(windows)+1}"
            self._window_ids[wid] = item
            # No actual window title, document name or process executable egress.
            windows.append({"id":wid,"name":name,"kind":item["app"]})
            if len(windows)>=MAX_WINDOWS:
                break
        return apps,windows

    def _check_active(self):
        """Antes de qualquer ação: se o foco saiu, pausa e espera sem roubar a janela.

        Nada foi enviado ainda, então esperar não repete efeito algum.
        """
        limit = min(self.deadline, time.monotonic() + FOCUS_WAIT_SECONDS)
        warned = False
        while True:
            try:
                return self._check_active_once()
            except OperatorError:
                if not self._active_scope:
                    raise
                # Janela fechada ou trocada falha imediatamente.
                self._desktop.check(self._active_scope)
                if time.monotonic() >= limit:
                    raise
                if not warned:
                    warned = True
                    notify = getattr(self, "on_wait", None)
                    if notify:
                        notify("Pausado: volte para a janela da tarefa para continuar (até 30 s).")
                time.sleep(.2)

    def _check_active_once(self):
        self._gate()
        if self._active_scope:
            self._require_interactive_desktop()
            if self._active_scope.get("app")=="calculator" and isinstance(self._active,_SelectedWindow):
                self._active.backend._gate(True)
            else:
                self._desktop.check(self._active_scope,foreground=True)

    @private
    def observe(self):
        self._gate()
        if not self._entered:
            raise OperatorError("Sessão não iniciada.")
        self._check_active()
        apps, windows = self._inventory()
        view = self._active.observe() if self._active else None
        self._gate()
        return {"mode":"computer","apps":apps,"windows":windows,"roots":list(self.scope["roots"]),
                "browser_allowed":self.scope["allow_browser"],"folder":self._folder_view,
                "active":view,"note":"Somente ferramentas reconhecidas, área aprovada e navegador público dedicado. Nenhuma execução de comandos livres."}

    def _release_active(self):
        if self._active:
            self._active.close()
        self._active = self._active_scope = self._active_kind = None

    def _focus(self, scope, expected_origin=None):
        self._gate();self._require_interactive_desktop()
        self._desktop.check(scope)
        self._release_active()
        baseline=self._desktop.activate(scope,self._gate,allow_targeted=scope["app"]=="calculator",expected_origin=expected_origin)
        if baseline:
            self._desktop.check_targeted(scope,baseline)
        else:
            self._desktop.check(scope, foreground=True)
        self._active_scope = scope
        self._active_kind = "native"
        if scope["app"] in {"notepad","calculator"}:
            # The established selected-window backend refuses private notes,
            # restores no documents and uses exact process identities.
            proxy = SimpleNamespace(scope=scope, mode="window", deadline=self.deadline, _gate=self._gate, foreground_acquired=True, targeted_baseline=baseline)
            self._active = _SelectedWindow(proxy)
            self._active.open()
        elif scope["app"] == "explorer":
            # Explorer content is represented only via explicit local directory
            # listing, never raw shell accessibility data (e.g. Recent Files).
            self._active = None
        else:
            self._active = _SafeNativeView(self,self._desktop,scope)
            self._active.open()

    def _stable(self, hwnd, item, seconds=1.0):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            self._gate()
            time.sleep(.1)
            if self._desktop.identity(hwnd) != item:
                return False
        return True

    def _launch(self, row):
        self._gate();self._require_interactive_desktop()
        if self._open_count >= MAX_APP_OPENS:
            raise OperatorError("Limite de aplicativos abertos atingido.")
        self._open_count += 1
        # Recompute trusted exact app path immediately before launch.
        approved = _available_apps().get(row["kind"])
        if approved != row:
            raise OperatorError("O aplicativo foi alterado ou não está mais disponível.")
        if row["kind"] == "explorer":
            raise OperatorError("Abra o Explorador por open_folder com uma pasta autorizada.")
        prior = set(self._desktop.handles())
        fg=int(self._desktop.api.GetForegroundWindow() or 0)
        origin=(fg,self._desktop.pid(fg) if fg else 0)
        self._release_active()
        self._gate();self._require_interactive_desktop()
        subprocess.Popen([row["path"]],shell=False)
        until = min(self.deadline,time.monotonic()+15)
        while time.monotonic()<until:
            self._gate();self._require_interactive_desktop()
            fg=int(self._desktop.api.GetForegroundWindow() or 0)
            # A broker may re-use a previously open window. It is eligible only
            # if it is actually foreground now, with the exact trusted identity.
            # Existing background windows are never taken over.
            candidates=[fg] if fg and fg in prior else []
            candidates.extend(hwnd for hwnd in self._desktop.handles() if hwnd not in prior)
            for hwnd in candidates:
                self._gate()
                item = self._desktop.identity(hwnd)
                if item and item["app"]==row["kind"]:
                    if not self._stable(hwnd,item):continue
                    if hwnd in prior and int(self._desktop.api.GetForegroundWindow() or 0)!=hwnd:
                        continue
                    try:
                        self._focus(item,expected_origin=origin)
                    except OperatorError:
                        self._release_active()
                        if self._desktop.identity(hwnd) == item:
                            raise
                        continue
                    return
            time.sleep(.15)
        raise OperatorError("Aplicativo iniciado; não foi possível confirmar uma janela compatível. " + self._window_report(prior))

    def open_confirmed_app(self,kind,authorization_gate=lambda:None):
        """Open a known program without reading its UI/document or clicking anything.

        Opening may reuse an existing broker-owned window. Only claim a
        verified visible window; a launch request alone is not completion.
        """
        def check():
            authorization_gate()
            self._gate();self._require_interactive_desktop()
        check()
        if not self._entered or not self.scope["allow_apps"] or self._desktop is None:
            raise OperatorError("Aplicativos não autorizados ou sessão Windows indisponível.")
        if kind not in {"calculator","notepad","paint","word","excel","powerpoint"}:
            raise OperatorError("Aplicativo não reconhecido no escopo autorizado.")
        row=_available_apps().get(kind)
        if not row or row.get("kind")!=kind:
            raise OperatorError("Aplicativo confiável indisponível neste Windows.")
        def visible(hwnd):
            if not hwnd:return None
            item=self._desktop.identity(int(hwnd))
            return item if item and item.get("app")==kind else None
        foreground=int(self._desktop.api.GetForegroundWindow() or 0)
        existing=visible(foreground)
        if existing:
            check()
            if visible(foreground)==existing and self._desktop.api.GetForegroundWindow()==foreground:
                return "Aplicativo já aberto e confirmado: "+row["name"]+"."
        if self._open_count>=MAX_APP_OPENS:raise OperatorError("Limite de aplicativos abertos atingido.")
        prior={hwnd:self._desktop.identity(hwnd) for hwnd in self._desktop.handles()}
        self._release_active()
        check()
        if _available_apps().get(kind)!=row:raise OperatorError("O aplicativo mudou antes de abrir.")
        self._open_count+=1
        try:subprocess.Popen([row["path"]],shell=False)
        except OSError:raise OperatorError("O Windows não iniciou o aplicativo confiável.") from None
        deadline=min(self.deadline,time.monotonic()+15)
        while time.monotonic()<deadline:
            check()
            fg=int(self._desktop.api.GetForegroundWindow() or 0)
            # Reused broker window is acceptable only if requested app is
            # actually foreground; never activate an unrelated old document.
            candidates=[fg] if fg else []
            candidates.extend(hwnd for hwnd in self._desktop.handles() if hwnd not in prior and hwnd!=fg)
            for hwnd in candidates:
                check()
                item=visible(hwnd)
                if item and self._stable(hwnd,item,.7):
                    check()
                    if visible(hwnd)!=item:continue
                    reused=prior.get(hwnd)==item
                    if reused and int(self._desktop.api.GetForegroundWindow() or 0)!=hwnd:continue
                    # No UIA or focus manipulation, even for an existing document.
                    return ("Janela existente confirmada: " if reused else "Aplicativo aberto e confirmado: ")+row["name"]+"."
            time.sleep(.15)
        raise OperatorError("Solicitação enviada ao Windows, mas nenhuma janela compatível foi confirmada. Não repeti a abertura.")

    def open_confirmed_folder(self,value,authorization_gate=lambda:None):
        authorization_gate();self._gate();self._require_interactive_desktop()
        if not self._entered or not self.scope["allow_apps"] or self._desktop is None:
            raise OperatorError("Explorador não autorizado ou indisponível.")
        p=_folder(self.scope,value)
        row=_available_apps().get("explorer")
        if not row:raise OperatorError("Explorador Windows compatível indisponível.")
        self._release_active()
        authorization_gate();self._gate();self._require_interactive_desktop()
        p=_folder(self.scope,str(p))
        if _available_apps().get("explorer")!=row:raise OperatorError("O Explorador mudou antes da abertura.")
        try:subprocess.Popen([row["path"],str(p)],shell=False)
        except OSError:raise OperatorError("O Windows não iniciou o Explorador.") from None
        until=min(self.deadline,time.monotonic()+8)
        while time.monotonic()<until:
            authorization_gate();self._gate();self._require_interactive_desktop()
            found=self._explorer_handle(p)
            if found:
                authorization_gate();self._gate();self._require_interactive_desktop()
                p=_folder(self.scope,str(p))
                if self._explorer_handle(p)==found:
                    return "Pasta aberta e confirmada no Explorador: "+str(p)+"."
            time.sleep(.2)
        raise OperatorError("A abertura foi solicitada, mas o Explorador não confirmou a pasta.")
    def _window_report(self, prior):
        try:
            name = lambda pid: self._desktop._image(pid).rsplit("\\", 1)[-1] or "?"
            rows = []
            for hwnd in self._desktop.handles():
                exe = name(self._desktop.pid(hwnd))
                frame = exe.casefold() == "applicationframehost.exe"
                if hwnd in prior and not frame:
                    continue
                kids = []
                if frame:
                    found = []
                    @self._desktop.callback
                    def collect(child, _):
                        found.append(int(child))
                        return len(found) < 64
                    self._desktop.api.EnumChildWindows(hwnd, collect, 0)
                    kids = sorted({name(self._desktop.pid(c)) for c in found})
                rows.append(f"{exe}{kids if frame else ''}{' antiga' if hwnd in prior else ''}")
            return "[janelas: " + ("; ".join(rows[:8]) or "nenhuma nova") + "]"
        except Exception as exc:
            return "[janelas: diagnóstico indisponível " + type(exc).__name__ + "]"

    def _explorer_handle(self, folder):
        """Verify a real Explorer window navigated to the requested local folder.
        Shell COM metadata is inspected locally; other window URLs are never returned.
        """
        try:
            import pythoncom
            import win32com.client
            from urllib.request import url2pathname
        except ImportError:
            raise OperatorError("Componente de verificação do Explorador indisponível (pywin32).") from None
        initialized=False
        try:
            try:
                pythoncom.CoInitializeEx(pythoncom.COINIT_APARTMENTTHREADED)
                initialized=True
            except pythoncom.com_error as exc:
                if getattr(exc,"hresult",None)!=-2147417850:
                    raise
            for wnd in win32com.client.Dispatch("Shell.Application").Windows():
                self._gate()
                try:
                    location = urllib.parse.urlsplit(str(wnd.LocationURL))
                    if location.scheme.casefold() != "file" or location.netloc not in ("","localhost"):
                        continue
                    observed = pathlib.Path(url2pathname(location.path)).resolve(strict=True)
                    if os.path.normcase(str(observed)) != os.path.normcase(str(folder)):
                        continue
                    scope = self._desktop.identity(int(wnd.HWND))
                    if scope and scope["app"] == "explorer":
                        return scope
                except Exception:
                    continue
        except OperatorError:
            raise
        except Exception:
            raise OperatorError("Não foi possível verificar a janela do Explorador.") from None
        finally:
            if initialized:
                pythoncom.CoUninitialize()
        return None

    def _open_folder(self, value):
        if not self.scope["allow_apps"]:
            raise OperatorError("Aplicativos não autorizados nas Regras do Piloto.")
        if self._desktop is None:
            raise OperatorError("Explorador local indisponível.")
        self._require_interactive_desktop()
        p = _folder(self.scope,value)
        self._folder_view = _scan_folder(self.scope,str(p))
        row = _available_apps().get("explorer")
        if not row:
            raise OperatorError("Explorador Windows compatível indisponível.")
        fg=int(self._desktop.api.GetForegroundWindow() or 0)
        origin=(fg,self._desktop.pid(fg) if fg else 0)
        self._release_active()
        self._gate();self._require_interactive_desktop()
        # Fixed executable and a previously validated absolute folder only.
        p = _folder(self.scope,str(p))
        if _available_apps().get("explorer")!=row:raise OperatorError("O Explorador mudou antes da abertura.")
        subprocess.Popen([row["path"],str(p)],shell=False)
        until = min(self.deadline,time.monotonic()+8)
        while time.monotonic() < until:
            self._gate();self._require_interactive_desktop()
            found = self._explorer_handle(p)
            if found:
                self._focus(found,expected_origin=origin)
                p = _folder(self.scope,str(p))
                if self._explorer_handle(p)!=found:
                    raise OperatorError("A pasta aberta mudou antes da confirmação.")
                self._check_active()
                self._folder_view["note"]="Pasta aberta e confirmada no Explorador."
                return
            time.sleep(.2)
        raise OperatorError("A abertura foi solicitada, mas o Explorador não confirmou a pasta. Confira a janela.")

    def _browse(self, value):
        if not self.scope["allow_browser"]:
            raise OperatorError("Navegação pública não autorizada.")
        if self._browse_count >= MAX_BROWSER_OPENS:
            raise OperatorError("Limite de domínios abertos atingido.")
        url = _url(value)
        # A new origin accepts its homepage only. Subsequent same-origin
        # navigation uses observed link IDs, not arbitrary data in queries.
        parts = urllib.parse.urlsplit(url)
        if parts.path not in ("","/") or parts.query or parts.fragment or parts.port not in (None,443):
            raise OperatorError("Abra somente a página inicial HTTPS do domínio público; depois siga links observados.")
        self._release_active()
        self._browse_count += 1
        proxy = SimpleNamespace(scope={"mode":"browser","start_url":url,"origins":[_canonical_origin(url)],"allow_search":False},mode="browser",deadline=self.deadline,_gate=self._gate)
        self._active = _Browser(proxy)
        self._active_kind = "browser"
        self._active.open()

    @private
    def act(self,action):
        self._gate()
        if not self._entered:
            raise OperatorError("Sessão não iniciada.")
        if not isinstance(action,dict) or action.get("action") not in COMPUTER_ACTIONS:
            raise OperatorError("Ação não permitida no Modo Computador.")
        self.count += 1
        if self.count > MAX_ACTIONS:
            raise OperatorError("Limite de ações atingido.")
        self._check_active()
        kind = action["action"]
        if kind in {"list_apps","list_windows"}:
            if not self.scope["allow_apps"]:
                raise OperatorError("Aplicativos não autorizados.")
        elif kind=="open_app":
            row=self._app_ids.get(action.get("id")) if isinstance(action.get("id"),str) else None
            if not self.scope["allow_apps"] or not row:
                raise OperatorError("Selecione um aplicativo observado.")
            self._launch(row)
        elif kind=="focus_window":
            item=self._window_ids.get(action.get("id")) if isinstance(action.get("id"),str) else None
            if not self.scope["allow_apps"] or not item:
                raise OperatorError("Selecione uma janela observada.")
            # Refocus the current window without discarding its owned editor.
            if item!=self._active_scope:
                self._focus(item)
        elif kind=="list_folder":
            self._folder_view=_scan_folder(self.scope,action.get("path"))
        elif kind=="open_folder":
            self._open_folder(action.get("path"))
        elif kind=="browse":
            self._browse(action.get("url"))
        elif kind=="close_browser":
            if self._active_kind!="browser":
                raise OperatorError("Nenhum navegador dedicado aberto.")
            self._release_active()
        elif kind in {"click","type","scroll"}:
            if not self._active:
                raise OperatorError("Abra um aplicativo ou navegador compatível.")
            if kind=="scroll":
                if self._active_kind!="browser" or action.get("direction") not in {"up","down"}:
                    raise OperatorError("Rolagem disponível somente no navegador dedicado.")
                self._active.act({"action":"press","key":"PageUp" if action["direction"]=="up" else "PageDown"})
            else:
                self._active.act(action)
        self._gate()
        return {"ok":True,"action":kind,"observation":self.observe()}

    def close(self):
        if self._closed:
            return
        self._closed=True
        try:
            self._release_active()
        finally:
            for lock in reversed(self._locks):
                lock.release()
            self._locks.clear()
