"""Dedicated Windows desktop shell. The local server runs independently of it.

The native window uses WinForms and the system WebView2 engine. Existing local
authentication remains in force; no token, password or Python bridge is passed
to the renderer. The optional Edge app-window fallback uses a separate profile.
"""
from __future__ import annotations
import importlib.metadata
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import webbrowser

TITLE="PatyHub Premium"
WEBVIEW_VERSION="6.2.1"
DEPENDENCIES=("pywebview=="+WEBVIEW_VERSION,"pythonnet>=3.1,<4")
LOCAL_ORIGIN=re.compile(r"http://127\.0\.0\.1:([0-9]{1,5})\Z")


def valid_origin(origin):
    match=LOCAL_ORIGIN.fullmatch(origin) if isinstance(origin,str) else None
    return bool(match and 1<=int(match.group(1))<=65535)


def same_origin(origin,url):
    if not valid_origin(origin) or not isinstance(url,str):
        return False
    try:
        parsed=urllib.parse.urlsplit(url)
        expected=urllib.parse.urlsplit(origin)
        return parsed.scheme=="http" and parsed.hostname=="127.0.0.1" and parsed.port==expected.port and parsed.username is None and parsed.password is None
    except ValueError:
        return False


def browser_link(url):
    try:
        parsed=urllib.parse.urlsplit(url)
        return parsed.scheme in {"http","https"} and bool(parsed.hostname) and parsed.username is None and parsed.password is None
    except (ValueError,TypeError):
        return False


def read_record(directory):
    try:
        obj=json.loads((Path(directory)/"running.json").read_text(encoding="utf-8"))
        if not isinstance(obj,dict) or not valid_origin(obj.get("url")) or not isinstance(obj.get("nonce"),str) or not re.fullmatch(r"[a-f0-9]{32}",obj["nonce"]):
            return None
        return obj
    except (OSError,ValueError,TypeError):
        return None


def server_ready(record):
    if not record:
        return False
    try:
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs):return None
        opener.add_handler(NoRedirect())
        with opener.open(record["url"]+"/",timeout=3) as response:
            data=response.read(200000)
            return response.status==200 and (b'paty-token' in data or b'paty-login-page' in data or b'paty-access-page' in data)
    except Exception:
        return False


def _diagnostic(code):
    from app import log
    log(code)


def _dialog(message,offer_browser=False):
    try:
        import ctypes
        return ctypes.windll.user32.MessageBoxW(None,message,TITLE,0x31 if offer_browser else 0x40)==1
    except Exception:
        return False


def _current_python_is_private(directory):
    """Never install dependencies into arbitrary/global Python environments."""
    try:
        prefix=Path(sys.prefix).resolve()
        expected=(Path(os.environ["LOCALAPPDATA"])/"PatyHubPremium").resolve()
        return (Path(directory).resolve()==expected and prefix.parent==expected
                and re.fullmatch(r"runtime(?:-[a-fA-F0-9]{32})?",prefix.name)
                and prefix!=Path(sys.base_prefix).resolve())
    except (OSError,KeyError,ValueError):
        return False


def _has_bindings():
    try:return importlib.metadata.version("pywebview")==WEBVIEW_VERSION
    except importlib.metadata.PackageNotFoundError:return False


def prepare_bindings(directory):
    if _has_bindings():return True
    if not _current_python_is_private(directory):return False
    # A first-run install is necessary after an in-app update from 3.2.2.
    # Only fixed packages from the official PyPI index, in the existing private
    # runtime; never use a local PATH pip or a command from the web.
    exe=Path(sys.prefix)/"Scripts"/"python.exe"
    if not exe.is_file():return False
    try:
        result=subprocess.run([str(exe),"-I","-m","pip","--isolated","install",
            "--disable-pip-version-check","--no-input","--index-url","https://pypi.org/simple",
            "--retries","1","--timeout","12",*DEPENDENCIES],
            cwd=str(directory),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),timeout=100)
        return result.returncode==0 and _has_bindings()
    except (OSError,subprocess.SubprocessError):
        return False


def _edge_runtime_available():
    """Require genuine WebView2 Runtime; never use the old IE/MSHTML renderer."""
    try:
        import winreg
        guid="{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
        for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
            for suffix in (r"SOFTWARE\Microsoft\EdgeUpdate\Clients",r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients"):
                try:
                    with winreg.OpenKey(hive,suffix+"\\"+guid) as key:
                        value=winreg.QueryValueEx(key,"pv")[0]
                        if re.fullmatch(r"[0-9]+(?:\.[0-9]+){3}",str(value)) and int(str(value).split(".")[0])>=86:return True
                except OSError:pass
    except ImportError:pass
    return False


def _edge_binary():
    # Microsoft Edge's standard installation locations; no arbitrary PATH executables.
    for env in ("ProgramFiles(x86)","ProgramFiles","LOCALAPPDATA"):
        path=os.environ.get(env)
        if not path:continue
        candidate=Path(path)/"Microsoft"/"Edge"/"Application"/"msedge.exe"
        if candidate.is_file():return candidate
    return None


def _windows_child_window(directory,pid):
    """Return only the HWND belonging to the recorded dedicated child."""
    import ctypes
    from ctypes import wintypes
    user=ctypes.windll.user32
    user.FindWindowW.argtypes=[wintypes.LPCWSTR,wintypes.LPCWSTR]
    user.FindWindowW.restype=wintypes.HWND
    user.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
    user.GetWindowThreadProcessId.restype=wintypes.DWORD
    try:title=(Path(directory)/"desktop-window"/"title").read_text("utf-8")
    except OSError:title=TITLE
    if not title or len(title)>120:title=TITLE
    hwnd=user.FindWindowW(None,title);actual=wintypes.DWORD()
    if hwnd and user.GetWindowThreadProcessId(hwnd,ctypes.byref(actual)) and actual.value==pid:return hwnd
    return None


def _focus_existing(directory):
    try:
        import ctypes
        from ctypes import wintypes
        # Only bring a window to the foreground when it belongs to the
        # dedicated UI child registered in the owner's local data.
        pid=int((Path(directory)/"desktop-window"/"pid").read_text())
        user=ctypes.windll.user32
        user.ShowWindowAsync.argtypes=[wintypes.HWND,ctypes.c_int]
        user.ShowWindowAsync.restype=wintypes.BOOL
        user.SetForegroundWindow.argtypes=[wintypes.HWND]
        hwnd=_windows_child_window(directory,pid)
        if hwnd:
            # The old synchronous ShowWindow call can hang when the retired
            # WebView's UI thread is blocked. Never block this new launcher.
            user.ShowWindowAsync(hwnd,9)
            user.SetForegroundWindow(hwnd)
            return True
    except (OSError,ValueError,AttributeError):pass
    return False


def _canonical(path):
    # ntpath normalizes case on all platforms for testable Windows identity
    # checks. The actual process handle and recovered arguments are verified
    # on Windows, not inferred from a matching basename.
    import ntpath
    return ntpath.normcase(ntpath.normpath(str(path)))


def _dedicated_child_identity(argv,image,app_path,directory,interpreters):
    """Exact private desktop command only. Reject server, work, shells, tools."""
    import ntpath
    if not isinstance(argv,(list,tuple)) or len(argv)!=5:return False
    if tuple(argv[2:4])!=("--desktop-window","--data-dir"):return False
    if not all(isinstance(a,str) and a and "\x00" not in a for a in argv):return False
    if not isinstance(image,str) or not image:return False
    if _canonical(argv[1])!=_canonical(app_path) or _canonical(argv[4])!=_canonical(directory):return False
    if not all(ntpath.isabs(x) for x in (argv[0],argv[1],argv[4],image)):return False
    if ntpath.basename(argv[0]).lower() not in ("python.exe","pythonw.exe"):return False
    if ntpath.basename(image).lower() not in ("python.exe","pythonw.exe"):return False
    approved={_canonical(p) for p in interpreters if isinstance(p,(str,Path))}
    def permitted(exe):
        normalized=_canonical(exe)
        if normalized in approved:return True
        try:
            relative=ntpath.relpath(normalized,_canonical(directory)).split("\\")
            return (len(relative)==3 and re.fullmatch(r"runtime(?:-[a-f0-9]{32})?",relative[0]) is not None and
                    relative[1]=="scripts" and relative[2] in ("python.exe","pythonw.exe"))
        except ValueError:return False
    return permitted(argv[0]) and permitted(image)


def _approved_interpreters():
    # Python venv redirectors may report the genuine base pythonw.exe image
    # rather than the Scripts launcher. Require the exact current/private
    # interpreter path, or the corresponding base executable beside it.
    candidates=[]
    for p in (sys.executable,getattr(sys,"_base_executable",None)):
        if p:
            path=Path(p)
            if path.name.lower() in ("python.exe","pythonw.exe"):
                candidates.extend((str(path.parent/"python.exe"),str(path.parent/"pythonw.exe")))
    return candidates


def _retire_stale_desktop(directory,record):
    """Retire one positively identified, *older* standalone UI child.

    4.0.7's desktop process could retain the instance lock after the server
    had already restarted. No process-name search, taskkill by name, or
    deletion of the lock file is used. Read the old child's command line
    and creation time from the same retained immutable Windows process
    handle, so PID reuse or an unrelated Python process is not eligible.
    If identity cannot be proved, leave it alone and use ordinary fallback.
    """
    if os.name!="nt" or not _still_same(directory,record):return False
    import ctypes
    from ctypes import wintypes as w
    try:
        root=Path(directory)
        registered=(root/"desktop-window"/"pid")
        if registered.is_symlink() or registered.stat().st_size>20:return False
        pid=int(registered.read_text(encoding="ascii"))
        if pid<=0 or pid==os.getpid():return False
        current_file=root/"running.json"
        if current_file.is_symlink():return False
        current_start=current_file.stat().st_mtime
        kernel=ctypes.windll.kernel32
        ntdll=ctypes.windll.ntdll
        shell=ctypes.windll.shell32
        user=ctypes.windll.user32
        kernel.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD]
        kernel.OpenProcess.restype=w.HANDLE
        kernel.CloseHandle.argtypes=[w.HANDLE]
        kernel.GetProcessTimes.argtypes=[w.HANDLE,*([ctypes.POINTER(w.FILETIME)]*4)]
        kernel.GetProcessTimes.restype=w.BOOL
        kernel.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,ctypes.POINTER(w.DWORD)]
        kernel.QueryFullProcessImageNameW.restype=w.BOOL
        kernel.WaitForSingleObject.argtypes=[w.HANDLE,w.DWORD]
        kernel.WaitForSingleObject.restype=w.DWORD
        kernel.TerminateProcess.argtypes=[w.HANDLE,w.UINT]
        kernel.TerminateProcess.restype=w.BOOL
        # Query limited information, wait, and (only after exact checks) close
        # this specific standalone UI. Do not request debugging privileges.
        handle=kernel.OpenProcess(0x1000|0x100000|0x0001,False,pid)
        if not handle:return False
        try:
            c,e,k,u=(w.FILETIME() for _ in range(4))
            if not kernel.GetProcessTimes(handle,*[ctypes.byref(v) for v in (c,e,k,u)]):return False
            created=((c.dwHighDateTime<<32)|c.dwLowDateTime)/10_000_000-11644473600
            # The running record is written before the current UI starts.
            # Allow a tolerance for coarse filesystem timestamp resolution.
            if not created<current_start-.15:return False
            image=ctypes.create_unicode_buffer(32768);chars=w.DWORD(len(image))
            if not kernel.QueryFullProcessImageNameW(handle,0,image,ctypes.byref(chars)):return False
            class UnicodeString(ctypes.Structure):
                _fields_=[("Length",w.USHORT),("MaximumLength",w.USHORT),("Buffer",ctypes.c_void_p)]
            ntdll.NtQueryInformationProcess.argtypes=[w.HANDLE,w.ULONG,ctypes.c_void_p,w.ULONG,ctypes.POINTER(w.ULONG)]
            ntdll.NtQueryInformationProcess.restype=ctypes.c_long
            returned=w.ULONG(0);buf=ctypes.create_string_buffer(65536)
            # ProcessCommandLineInformation gives a query of the retained handle;
            # never inspect arbitrary process memory or run a shell command.
            if ntdll.NtQueryInformationProcess(handle,60,buf,len(buf),ctypes.byref(returned))!=0:return False
            item=UnicodeString.from_buffer(buf)
            maxbytes=min(len(buf),int(returned.value or len(buf)))
            if (not item.Buffer or not item.Length or item.Length%2 or item.Length>32766 or
                item.Buffer<ctypes.addressof(buf) or item.Buffer+item.Length>ctypes.addressof(buf)+maxbytes):
                return False
            cmd=ctypes.wstring_at(item.Buffer,item.Length//2)
            shell.CommandLineToArgvW.argtypes=[w.LPCWSTR,ctypes.POINTER(ctypes.c_int)]
            shell.CommandLineToArgvW.restype=ctypes.POINTER(w.LPWSTR)
            kernel.LocalFree.argtypes=[ctypes.c_void_p]
            argc=ctypes.c_int();args=shell.CommandLineToArgvW(cmd,ctypes.byref(argc))
            if not args:return False
            try:argv=[args[i] for i in range(argc.value)] if 0<argc.value<=10 else []
            finally:kernel.LocalFree(args)
            if not _dedicated_child_identity(argv,image.value,Path(__file__).resolve().parents[1]/"app.py",root,_approved_interpreters()):
                return False
            if not _still_same(root,record) or current_file.stat().st_mtime!=current_start:return False
            # Let a responsive native UI close itself; stale hidden widgets
            # can otherwise keep this process alive across server upgrades.
            hwnd=_windows_child_window(root,pid)
            if hwnd:
                user.PostMessageW.argtypes=[w.HWND,w.UINT,w.WPARAM,w.LPARAM]
                user.PostMessageW(hwnd,0x0010,0,0) # WM_CLOSE
            if kernel.WaitForSingleObject(handle,1800)==0:return True
            if not _still_same(root,record) or current_file.stat().st_mtime!=current_start:return False
            # Only the positively identified stale *desktop child* handle.
            # No persisted work or credential stores belong to this process.
            if not kernel.TerminateProcess(handle,0):return False
            return kernel.WaitForSingleObject(handle,1800)==0
        finally:kernel.CloseHandle(handle)
    except (OSError,ValueError,AttributeError,TypeError):return False


def _close_retired_window(window,finished,*,companion=None,on_timeout=None):
    """UI-only shutdown that cannot indefinitely retain its OS instance lock."""
    def close_native():
        try:
            if companion:companion.retire()
            window.destroy()
        except Exception:pass
    threading.Thread(target=close_native,daemon=True,name="PatyDesktopRetire").start()
    if finished.wait(5):return
    _diagnostic("JANELA_NATIVA_RETIRO_LIMITE")
    if on_timeout:
        try:on_timeout()
        except Exception:pass
    # This watchdog runs exclusively in the dedicated "--desktop-window"
    # child, never the local service/database/work process. OS closes its lock.
    os._exit(0)


def _still_same(directory,record):
    return read_record(directory)==record


def _configure_navigation(backend,origin,companion_mode=None,recovery_mode=None):
    """Pinned pywebview backend hooks: cancel non-local top-level navigation.

    Only explicit user clicks may open a safe HTTP(S) URL outside Central.
    No file URLs, arbitrary protocols or remote page get the embedded bridge.
    """
    original=backend.EdgeChrome.on_navigation_start
    def navigation(view,sender,args):
        url=str(args.Uri)
        if url=="about:blank" or same_origin(origin,url):
            if recovery_mode and same_origin(origin,url) and urllib.parse.urlsplit(url).path in ("/access","/login","/security"):
                try:recovery_mode()
                except Exception:pass
            return original(view,sender,args)
        args.Cancel=True
        if bool(args.IsUserInitiated) and browser_link(url):
            webbrowser.open(url,new=2)
    def new_window(view,sender,args):
        args.Handled=True
        url=str(args.Uri)
        if not bool(args.IsUserInitiated):return
        if companion_mode and url in {origin+"/?paty_companion="+m for m in ("dock","widget","full","exit","minimize","maximize","close")}:
            try:companion_mode(url.rsplit("=",1)[1])
            except Exception:_diagnostic("ORB_JANELA_INDISPONIVEL")
            return
        if same_origin(origin,url):view.load_url(url)
        elif browser_link(url):webbrowser.open(url,new=2)
    backend.EdgeChrome.on_navigation_start=navigation
    backend.EdgeChrome.on_new_window_request=new_window


def run_native(directory,record):
    import webview
    from importlib import import_module
    guilib=import_module("webview.guilib")
    # Initialize before creating a form, verify that MSHTML was not selected.
    logging.getLogger("pywebview").disabled=True
    webview.settings.update({"ALLOW_DOWNLOADS":True,"ALLOW_FILE_URLS":False,
        "OPEN_EXTERNAL_LINKS_IN_BROWSER":True,"IGNORE_SSL_ERRORS":False,"REMOTE_DEBUGGING_PORT":None,
        # Pinned pywebview drag support; only the explicit, empty header
        # element is movable. Never turn arbitrary clicks into window drags.
        "DRAG_REGION_SELECTOR":".pywebview-drag-region",
        "DRAG_REGION_DIRECT_TARGET_ONLY":True})
    gui=guilib.initialize("edgechromium")
    if gui.renderer!="edgechromium":
        raise RuntimeError("WebView2 required")
    from webview.platforms import edgechromium
    # Preserve local login and controls without exposing a JS API or starting
    # another HTTP listener. The native window is frameless; three fixed,
    # explicit user-click routes drive the ordinary WinForms window state.
    from .branding import Branding
    branding=Branding(directory,Path(__file__).resolve().parents[1]/"web")
    identity=branding.current()
    title=identity["name"]
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PatyHub.Premium")
        (Path(directory)/"desktop-window"/"title").write_text(title,encoding="utf-8")
    except Exception:pass
    window=webview.create_window(title,record["url"]+"/",width=1260,height=820,
        min_size=(300,300),background_color="#07131c",text_select=True,zoomable=True,
        frameless=True,easy_drag=False,resizable=True,js_api=None)
    if not window:
        raise RuntimeError("Desktop window unavailable")
    from .desktop_companion.compact import CompanionWindow
    companion=CompanionWindow(window,branding.asset("icon"),lambda:_still_same(directory,record),diagnostic=_diagnostic)
    _configure_navigation(edgechromium,record["url"],companion.select,companion.recovery)
    window.events.before_show += companion.install_tray
    window.events.closing += companion.closing
    def mark_native(*args):
        try:
            window.run_js("window.__patyNativeWindow=true;window.PatyCompanion?.sync?.()")
            # At "/" the server may serve the recovery screen instead of Central.
            # Verify that the authenticated shell actually loaded before showing
            # the independent native shortcut; no access token crosses here.
            ready=window.evaluate_js("Boolean(window.PatyCompanion && document.querySelector('#shell:not([hidden])'))")
            companion.account_loaded(ready is True)
        except Exception:companion.account_loaded(False)
    window.events.loaded += mark_native
    finished=threading.Event()
    failed=threading.Event()
    closed=threading.Event()
    window.events.closed += closed.set
    def watch():
        started=time.monotonic()
        while not finished.wait(.4):
            if closed.is_set():
                # A closed form can still leave the separate WinForms
                # message loop alive. Bound cleanup of the dedicated UI.
                if not finished.wait(5):
                    _diagnostic("JANELA_NATIVA_RETIRO_LIMITE")
                    os._exit(0)
                return
            if not _still_same(directory,record):
                # A server record is written atomically only on startup; a
                # transient read during replacement should not kill a UI.
                if finished.wait(.3) or _still_same(directory,record):continue
                _close_retired_window(window,finished,companion=companion)
                return
            if not window.events.loaded.is_set() and time.monotonic()-started>30:
                failed.set()
                _close_retired_window(window,finished,companion=companion,on_timeout=lambda: _still_same(directory,record) and webbrowser.open(record["url"]+"/",new=2))
                return
    threading.Thread(target=watch,daemon=True).start()
    try:
        _diagnostic("JANELA_NATIVA_WEBVIEW2")
        # Keep desktop cookies isolated from the owner's ordinary web browser.
        webview.start(gui="edgechromium",debug=False,private_mode=True,icon=str(branding.asset("icon")),
            storage_path=str(Path(directory)/"desktop-window"/"webview"))
    finally:
        try:companion.dispose()
        finally:finished.set()
    if failed.is_set():raise RuntimeError("WebView2 startup timeout")


def run_edge_fallback(directory,record):
    edge=_edge_binary()
    if not edge:return False
    # Browser engine fallback only. The actual system browser profile and tabs
    # remain untouched. Launch only a genuine Edge app-window of the verified URL.
    folder=Path(directory)/"desktop-window"/"edge-profile"
    folder.mkdir(parents=True,exist_ok=True)
    args=[str(edge),"--app="+record["url"]+"/","--user-data-dir="+str(folder),
          "--no-first-run","--no-default-browser-check","--disable-background-mode"]
    try:
        proc=subprocess.Popen(args,cwd=str(directory),stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        _diagnostic("JANELA_ALTERNATIVA_EDGE_APP")
        try:
            while proc.poll() is None and _still_same(directory,record):time.sleep(.5)
        finally:
            if proc.poll() is None:
                # Stop only our own app-mode process, never the normal browser.
                try:proc.terminate();proc.wait(timeout=3)
                except (OSError,subprocess.SubprocessError):pass
        return proc.returncode==0 or not _still_same(directory,record)
    except OSError:return False


def main(directory):
    from .store import InstanceLock,StoreError
    record=read_record(directory)
    if not server_ready(record):return 2
    path=Path(directory)/"desktop-window"
    # The server is independently restarted by installers/updaters. Wait
    # briefly for its previous desktop child to release the lock. If a
    # positively identified legacy UI is older than this run, retire it.
    try:lock=InstanceLock(path)
    except StoreError:
        if _retire_stale_desktop(directory,record):
            _diagnostic("JANELA_NATIVA_ANTERIOR_ENCERRADA")
        deadline=time.monotonic()+4
        lock=None
        while _still_same(directory,record) and time.monotonic()<deadline:
            try:lock=InstanceLock(path);break
            except StoreError:time.sleep(.25)
        if lock is None:
            if not _still_same(directory,record):return 0
            if _focus_existing(directory):return 0
            # Unknown or inaccessible processes are never touched. A visible
            # recovery path remains instead of silently leaving a tray icon.
            _diagnostic("JANELA_NATIVA_OCUPADA")
            if _dialog("A janela da Paty ainda está abrindo ou ocupada. Clique em OK para usar temporariamente a Central no navegador.",True):
                webbrowser.open(record["url"]+"/",new=2)
            return 0
    try:
        (path/"pid").write_text(str(os.getpid()),encoding="ascii")
        if _edge_runtime_available() and prepare_bindings(directory) and _still_same(directory,record):
            try:
                run_native(directory,record)
                return 0
            except Exception:_diagnostic("JANELA_NATIVA_INDISPONIVEL")
        if not _still_same(directory,record):return 0
        if run_edge_fallback(directory,record):return 0
        if _still_same(directory,record) and _dialog("Não foi possível abrir a janela própria. Instale ou repare o Microsoft Edge WebView2 e abra o PatyHub novamente. Clique em OK se desejar usar temporariamente o navegador.",True):
            webbrowser.open(record["url"]+"/",new=2)
        return 0
    finally:
        try:(path/"pid").unlink()
        except OSError:pass
        lock.close()
