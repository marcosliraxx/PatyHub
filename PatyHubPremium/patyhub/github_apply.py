"""Trusted, detached updater runner. Copied outside the app before replacement.
This file is deliberately independent from the package being replaced."""
from __future__ import annotations
import argparse
import errno
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import stat
import subprocess
import sys
import time
import urllib.request


# Duplicated deliberately: this detached worker is copied out of the
# installation and must not import the package that it is swapping.
def retry_io(action, attempts=6):
    for attempt in range(attempts):
        try:
            return action()
        except OSError as exc:
            win=getattr(exc,"winerror",None)
            transient=win in {5,32,33} or (win is None and exc.errno in {errno.EACCES,errno.EPERM,errno.EBUSY})
            if not transient or attempt+1==attempts:
                raise
            time.sleep(min(.08*(2**attempt),.8))


def diagnostic(exc):
    win=getattr(exc,"winerror",None)
    if isinstance(win,int):
        return " (WinError "+str(win)+")"
    code=getattr(exc,"errno",None)
    return " (erro de sistema "+str(code)+")" if isinstance(code,int) else ""


def atomic_text(path, text):
    def create_temp():
        tmp=path.with_name(".paty-"+secrets.token_hex(8)+".tmp")
        stream=tmp.open("x",encoding="utf-8")
        try:
            with stream:
                stream.write(text)
                stream.flush()
                os.fsync(stream.fileno())
        except OSError:
            try:tmp.unlink(missing_ok=True)
            except OSError:pass
            raise
        return tmp
    tmp=retry_io(create_temp)
    try:
        retry_io(lambda:os.replace(tmp,path))
    finally:
        try:retry_io(lambda:tmp.unlink(missing_ok=True),attempts=3)
        except OSError:pass


def read_json(path):
    try:
        path=Path(path)
        if retry_io(path.stat,attempts=3).st_size > 65536:
            return {}
        obj = json.loads(retry_io(lambda:path.read_text(encoding="utf-8"),attempts=3))
        return obj if isinstance(obj, dict) else {}
    except (OSError, ValueError):
        return {}


def status(directory, phase, message, version, commit, progress):
    path = directory / "github-update-status.json"
    try:
        atomic_text(path,json.dumps({"phase": phase, "message": message,
                    "version": version, "commit": commit, "progress": progress},
                    ensure_ascii=False))
        return True
    except OSError:
        # Cosmetic status cannot cause a failed install or rollback, especially
        # when an old/new browser tab or scanner holds the current status file.
        return False


def lock_profile(directory, timeout=30):
    """Hold the same instance byte lock the local app uses during replacement."""
    import msvcrt
    f = retry_io(lambda:(directory / "instance.lock").open("a+b"))
    try:
        if f.seek(0, 2) == 0:
            f.write(b"1"); f.flush()
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                return f
            except OSError:
                time.sleep(.2)
        raise RuntimeError("instance busy")
    except Exception:
        f.close()
        raise


def unlock(f):
    if not f:
        return
    import msvcrt
    try:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    finally:
        f.close()


def backup_db(directory, file):
    db = directory / "patyhub.sqlite3"
    if db.is_file():
        with sqlite3.connect(str(db),timeout=10) as source, sqlite3.connect(str(file),timeout=10) as target:
            source.backup(target)


def restore_db(directory, file):
    if file.is_file():
        with sqlite3.connect(str(file),timeout=10) as source, sqlite3.connect(str(directory / "patyhub.sqlite3"),timeout=10) as target:
            source.backup(target)


def launch(app, directory, port=0):
    # Same interpreter/virtual environment; no shell, no elevated process.
    args=[sys.executable, str(app / "app.py"), "--data-dir", str(directory)]
    if type(port) is int and 1<=port<=65535:args.extend(["--port",str(port)])
    return subprocess.Popen(args,
                cwd=str(app.parent), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, close_fds=True, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))


def ready(process, directory, previous_nonce, timeout=35):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            return False
        rec = read_json(directory / "running.json")
        url, nonce = rec.get("url", ""), rec.get("nonce")
        if (isinstance(nonce,str) and re.fullmatch("[0-9a-f]{32}",nonce) and nonce != previous_nonce and
            isinstance(url,str) and re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}",url)):
            try:
                with opener.open(url + "/",timeout=2) as response:
                    body=response.read(200000)
                    if response.status == 200 and (b"paty-token" in body or b"paty-login-page" in body or b"paty-access-page" in body):
                        # App only writes running.json after its full check passed.
                        return True
            except OSError:
                pass
        time.sleep(.25)
    return False


def plain(path):
    try:
        for item in (path,*path.parents):
            st=item.lstat()
            if stat.S_ISLNK(st.st_mode) or int(getattr(st,"st_file_attributes",0))&0x400:return False
        return True
    except OSError:return False


def valid(args):
    if os.name != "nt" or not os.environ.get("LOCALAPPDATA"):
        return False
    local = Path(os.environ["LOCALAPPDATA"]).absolute()
    expected = local / "Programs" / "PatyHubPremium"
    data = local / "PatyHubPremium"
    if args.app.absolute() != expected or args.data.absolute() != data:
        return False
    if args.stage.parent.absolute() != expected.parent or not re.fullmatch("PatyHub-update-stage-[0-9a-f]{32}",args.stage.name):
        return False
    if not all(plain(path) for path in (expected,data,args.stage,args.stage/"app.py")):
        return False
    if not re.fullmatch("[0-9a-f]{32}", args.nonce) or not re.fullmatch("[0-9a-f]{40}", args.commit):
        return False
    if not re.fullmatch(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}", args.version):
        return False
    if type(args.port) is not int or not 0<=args.port<=65535:
        return False
    return args.app.is_dir() and args.stage.is_dir() and (args.stage / "app.py").is_file()


def run(args):
    app, stage, data = args.app.resolve(), args.stage.resolve(), args.data.resolve()
    if not valid(args):
        return 2
    backup = app.parent / ("PatyHub-anterior-" + secrets.token_hex(16))
    db_backup = data / ("PatyHub-update-db-" + secrets.token_hex(16) + ".sqlite3")
    lock = None
    stopped = moved = replaced = False
    process = None
    operation = "verificação da versão"
    def set_status(phase, message, progress):
        status(data, phase, message, args.version, args.commit, progress)
    try:
        # Check new code before touching the running version or its database.
        set_status("preflight","Verificando a nova versão em banco temporário...",85)
        with __import__("tempfile").TemporaryDirectory(prefix="PatyHub-preflight-") as tmp:
            check = subprocess.run([sys.executable,str(stage / "app.py"),"--check","--no-browser","--data-dir",tmp],
                      cwd=str(stage), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                      timeout=90, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            if check.returncode:
                raise RuntimeError("preflight")
        record = read_json(data / "running.json")
        if record.get("nonce") != args.nonce:
            raise RuntimeError("session changed")
        set_status("restarting","Nova versão verificada. Encerrando a Central...",90)
        operation = "encerramento da Central"
        request = data / "stop.request"
        atomic_text(request,args.nonce)
        lock = lock_profile(data)
        stopped = True
        if read_json(data / "running.json").get("nonce") == args.nonce:
            raise RuntimeError("old session still active")
        operation = "backup da base local"
        backup_db(data, db_backup)
        # Preserve existing program directory intact for rollback. Both
        # directories are siblings on the same Windows volume.
        operation = "substituição dos arquivos instalados"
        retry_io(lambda:os.replace(app,backup)); moved = True
        retry_io(lambda:os.replace(stage,app)); replaced = True
        unlock(lock);lock = None
        set_status("restarting","Instalação concluída. Verificando a abertura...",96)
        operation = "abertura da nova Central"
        process = launch(app,data,args.port)
        if not ready(process,data,args.nonce):
            raise RuntimeError("startup")
        set_status("success","Atualização concluída e Central reaberta.",100)
        # Previous app is kept as a repair backup; DB backup contains only the
        # local profile and is deleted after a confirmed successful startup.
        try: db_backup.unlink()
        except OSError: pass
        return 0
    except Exception as failure:
        if process is not None and process.poll() is None:
            try:
                # Only this actual process, not a PID from user-controlled input.
                process.terminate()
                process.wait(timeout=10)
            except Exception:
                # Do not move an installation while its new process still runs.
                set_status("failed","A nova Central ainda está em execução. Não foi possível restaurar automaticamente; confira a instalação.",0)
                return 3
        try:
            if stopped and lock is None:
                lock=lock_profile(data)
            if replaced:
                # Move new app aside (do not erase unexpected files) before restoring.
                retry_io(lambda:os.replace(app,stage))
            if moved:
                retry_io(lambda:os.replace(backup,app))
                restore_db(data,db_backup)
            if lock:
                unlock(lock); lock=None
            if stopped:
                launch(app,data,args.port)
            set_status("failed","A atualização não concluiu na etapa de "+operation+diagnostic(failure)+
                       ". A versão anterior foi preservada.",0)
        except Exception:
            set_status("failed","Falha na atualização e restauração. A versão anterior e a cópia dos dados foram preservadas para reparo.",0)
            # Keep the backup and stage available for user recovery.
            return 4
        return 1
    finally:
        if lock:
            unlock(lock)


def main():
    parser = argparse.ArgumentParser()
    for name in ("app","stage","data"):
        parser.add_argument("--"+name,required=True,type=Path)
    for name in ("nonce","version","commit"):
        parser.add_argument("--"+name,required=True)
    parser.add_argument("--port",type=int,default=0)
    args=parser.parse_args()
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
