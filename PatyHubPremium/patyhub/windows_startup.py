"""Current-user, explicitly opted-in Windows sign-in startup.

No services, elevated privileges, passwords, automatic account enrollment, or
network access. The one HKCU Run value uses the installed private pythonw.exe
and app.py, with the existing account gate and headless Central mode intact.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import stat
import subprocess

STARTUP_NAME = "PatyHubPremiumAutonomy"
RUN_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_PATH = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
RUNTIME = re.compile(r"runtime(?:-[a-f0-9]{32})?\Z", re.I)


class StartupError(ValueError):
    """Sanitized local configuration failure."""


def _plain(path: Path, *, file=False):
    """Do not follow installer/runtime reparse points to other programs."""
    try:
        path = Path(path)
        for entry in (path, *path.parents):
            st = entry.lstat()
            if stat.S_ISLNK(st.st_mode) or int(getattr(st, "st_file_attributes", 0)) & 0x400:
                return False
        return path.is_file() if file else path.is_dir()
    except OSError:
        return False


def _registry_command(executable, entry):
    # Windows Run (documented 260-character command limit). The default
    # PatyHub data folder is pinned to this Windows user's LocalAppData.
    return subprocess.list2cmdline([str(executable), str(entry), "--start-at-login", "--no-browser"])


class WindowsStartup:
    def __init__(self, root, directory, *, registry=None, windows=None, localappdata=None):
        self.root = Path(root).absolute()
        self.directory = Path(directory).absolute()
        self.windows = os.name == "nt" if windows is None else bool(windows)
        # Injectable registry/platform solely for deterministic tests.
        self.localappdata = localappdata if localappdata is not None else os.environ.get("LOCALAPPDATA")
        self.registry = registry

    def _installed(self):
        if not self.windows or not self.localappdata:
            return False
        local = Path(self.localappdata).absolute()
        root = local / "Programs" / "PatyHubPremium"
        directory = local / "PatyHubPremium"
        try:
            return (self.root == root and self.directory == directory and
                    _plain(root) and _plain(directory) and _plain(root / "app.py", file=True))
        except OSError:
            return False

    def command(self):
        if not self._installed():
            raise StartupError("A inicialização é disponível na instalação oficial deste usuário do Windows.")
        marker = self.directory / "runtime-current.txt"
        try:
            if not _plain(marker, file=True) or marker.stat().st_size > 128:
                raise OSError()
            runtime = marker.read_text(encoding="ascii").strip()
            if not RUNTIME.fullmatch(runtime):
                raise OSError()
            private = self.directory / runtime
            exe = private / "Scripts" / "pythonw.exe"
            if not _plain(private / "pyvenv.cfg", file=True) or not _plain(exe, file=True):
                raise OSError()
            command = _registry_command(exe, self.root / "app.py")
            if len(command) > 259:
                raise StartupError("O caminho da instalação é longo demais para a inicialização do Windows.")
            return command
        except (OSError, UnicodeError):
            raise StartupError("O inicializador privado do PatyHub não foi encontrado. Repare a instalação.") from None

    def _registry(self):
        if not self.windows:
            raise StartupError("Disponível somente no Windows.")
        if self.registry is not None:
            return self.registry
        try:
            import winreg
            return winreg
        except ImportError:
            raise StartupError("O registro deste usuário do Windows não está disponível.") from None

    def _existing(self, registry):
        try:
            with registry.OpenKey(registry.HKEY_CURRENT_USER, RUN_PATH, 0, registry.KEY_READ) as key:
                value, kind = registry.QueryValueEx(key, STARTUP_NAME)
                return value, kind
        except FileNotFoundError:
            return None

    def _owned(self, registry, existing):
        """Match only exact old/current private PatyHub launch commands.

        Repair across runtime replacement even if the prior executable was
        removed. Never execute, expand or interpret the stored registry text.
        """
        if not existing or not self._installed():
            return False
        value, kind = existing
        if kind != registry.REG_SZ or not isinstance(value,str) or not 0 < len(value) <= 4096:
            return False
        match = re.search(r"[\\/](runtime(?:-[a-f0-9]{32})?)[\\/]Scripts[\\/]pythonw?\.exe", value, re.I)
        if not match:
            return False
        runtime = self.directory / match.group(1) / "Scripts"
        app = self.root / "app.py"
        for leaf in ("python.exe", "pythonw.exe"):
            exe = runtime / leaf
            # Historical autonomy mode had an explicit --data-dir. The new
            # installed-only launcher uses the same default private profile.
            expected = (
                _registry_command(exe, app),
                subprocess.list2cmdline([str(exe), str(app), "--no-browser", "--data-dir", str(self.directory)]),
            )
            if any(value.casefold() == command.casefold() for command in expected):
                return True
        return False

    def _windows_disabled(self, registry):
        # Respect Windows Task Manager/Settings Startup Apps policy. Read
        # only; never adjust StartupApproved or group policy to bypass it.
        try:
            with registry.OpenKey(registry.HKEY_CURRENT_USER, APPROVED_PATH, 0, registry.KEY_READ) as key:
                value, kind = registry.QueryValueEx(key, STARTUP_NAME)
                return kind == registry.REG_BINARY and isinstance(value, bytes) and len(value)>=1 and value[0] in (3,7)
        except OSError:
            return False

    def summary(self):
        result={"windows":self.windows,"start_at_login":False,"startup_available":False,
                "startup_state":"unavailable","startup_message":"Inicialização automática disponível no PatyHub instalado no Windows."}
        if not self.windows:
            return result
        try:
            command=self.command()
            registry=self._registry();existing=self._existing(registry)
            if existing is None:
                result.update(startup_available=True,startup_state="disabled",startup_message="Não inicia automaticamente.")
            elif not self._owned(registry,existing):
                result.update(startup_state="conflict",startup_message="Existe outra entrada com o nome da PatyHub. Nenhuma entrada externa será modificada.")
            else:
                blocked=self._windows_disabled(registry)
                current=existing[0].casefold()==command.casefold()
                state="windows_disabled" if blocked else "enabled" if current else "repair"
                message=("O Windows bloqueou esta entrada. Confira Aplicativos de Inicialização nas Configurações do Windows." if blocked else
                         "Inicia em segundo plano após entrar no Windows." if current else
                         "Preferência anterior detectada. Atualize o inicializador da PatyHub.")
                result.update(startup_available=True,start_at_login=True,startup_state=state,startup_message=message)
        except StartupError as exc:
            result["startup_message"]=str(exc)
        except OSError:
            result["startup_message"]="Não foi possível consultar o registro deste usuário do Windows."
        return result

    def set(self, enabled):
        """Enable/disable one exact Run value, only after caller confirmation."""
        if type(enabled) is not bool:
            raise StartupError("Confirme a preferência de inicialização.")
        if not self.windows:
            if enabled:
                raise StartupError("Inicialização automática disponível somente no Windows.")
            return self.summary()
        # Refuse to register arbitrary source checkouts, test directories,
        # downloaded scripts, alternate accounts, or damaged private runtime.
        command=self.command()
        registry=self._registry()
        try:
            with registry.CreateKeyEx(registry.HKEY_CURRENT_USER,RUN_PATH,0,registry.KEY_READ|registry.KEY_SET_VALUE) as key:
                try:existing=registry.QueryValueEx(key,STARTUP_NAME)
                except FileNotFoundError:existing=None
                if existing is not None and not self._owned(registry,existing):
                    raise StartupError("A entrada de inicialização não pertence à instalação da PatyHub. Nada foi alterado.")
                if enabled:
                    registry.SetValueEx(key,STARTUP_NAME,0,registry.REG_SZ,command)
                elif existing is not None:
                    registry.DeleteValue(key,STARTUP_NAME)
        except OSError:
            raise StartupError("O Windows não permitiu ajustar a inicialização automática.") from None
        return self.summary()

    def repair_enabled(self):
        """Migrate an already authorized legacy entry; never create one."""
        if not self.windows:
            return False
        try:
            command=self.command()
            registry=self._registry()
            # Open rather than create the standard key; absent means opted
            # out. Check the existing entry with the same retained key.
            with registry.OpenKey(registry.HKEY_CURRENT_USER,RUN_PATH,0,registry.KEY_READ|registry.KEY_SET_VALUE) as key:
                try:existing=registry.QueryValueEx(key,STARTUP_NAME)
                except FileNotFoundError:return False
                if not self._owned(registry,existing):
                    return False
                if existing[0].casefold()!=command.casefold():
                    registry.SetValueEx(key,STARTUP_NAME,0,registry.REG_SZ,command)
                return True
        except (StartupError,OSError):
            return False


def main(argv=None):
    # Installer invokes this installed module directly after writing its
    # private runtime marker. No caller-specified app/data paths are accepted.
    parser=argparse.ArgumentParser(description="Preferência de inicialização local da PatyHub")
    action=parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--enable",action="store_true")
    action.add_argument("--disable",action="store_true")
    action.add_argument("--repair",action="store_true")
    args=parser.parse_args(argv)
    local=os.environ.get("LOCALAPPDATA")
    if not local or os.name!="nt":
        return 0 if args.repair else 1
    startup=WindowsStartup(Path(__file__).resolve().parents[1],Path(local)/"PatyHubPremium")
    if args.repair:
        startup.repair_enabled()
        return 0
    try:
        startup.set(args.enable)
    except StartupError:
        return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
