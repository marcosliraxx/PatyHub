"""Open only the existing, registered PatyHub uninstaller after local consent."""
from pathlib import Path
import os
import hashlib
import subprocess
from .github_update import installed_root_ok
from .engine import EngineError


def _plain(path):
    """Refuse symlinks / Windows reparse points in every component."""
    path=Path(path)
    try:
        for part in (path,*path.parents):
            if part.exists() or part.is_symlink():
                st=part.lstat()
                if part.is_symlink() or getattr(st,"st_file_attributes",0)&0x400:return False
        return True
    except OSError:return False


def _hash(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").digest()


def available(root,directory):
    if not installed_root_ok(root,directory):return False
    root,profile=Path(root),Path(directory)
    source=root/"Instalador.ps1"
    stable=profile/"desinstalador.ps1"
    inventory=profile/"app-owned-files.json"
    try:
        return all(x.is_file() and _plain(x) for x in (source,stable,inventory)) and _hash(source)==_hash(stable)
    except OSError:return False


def launch(root,directory,data):
    # Local API itself verifies origin, CSRF and local login. Never accept an
    # executable, argument, command or arbitrary file from the web request.
    if not isinstance(data,dict) or set(data)!={"confirmed"} or data["confirmed"] is not True:raise EngineError("Confirme a abertura do desinstalador.")
    if not available(root,directory):
        raise EngineError("Desinstalador registrado ainda indisponível. Abra Aplicativos instalados do Windows ou execute o instalador oficial para reparar.")
    import ctypes
    buf=ctypes.create_unicode_buffer(32768)
    n=ctypes.windll.kernel32.GetSystemDirectoryW(buf,len(buf))
    if not 0<n<len(buf):raise EngineError("Não foi possível localizar o PowerShell do Windows.")
    shell=Path(buf.value)/"WindowsPowerShell"/"v1.0"/"powershell.exe"
    script=Path(directory)/"desinstalador.ps1"
    if not shell.is_file() or not _plain(shell):raise EngineError("PowerShell do Windows indisponível.")
    try:
        subprocess.Popen([str(shell),"-NoProfile","-ExecutionPolicy","Bypass","-File",str(script),"-Uninstall"],
                        cwd=str(directory),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except OSError:raise EngineError("Não foi possível abrir o desinstalador do Windows.") from None
    return {"launched":True,"message":"Desinstalador aberto. Confirme na janela do Windows."}
