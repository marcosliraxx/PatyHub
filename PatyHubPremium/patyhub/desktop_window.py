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


def _focus_existing(directory):
    try:
        import ctypes
        from ctypes import wintypes
        # Only bring a window to the foreground when it belongs to the
        # dedicated UI child registered in the owner's local data.
        pid=int((Path(directory)/"desktop-window"/"pid").read_text())
        user=ctypes.windll.user32
        user.FindWindowW.argtypes=[wintypes.LPCWSTR,wintypes.LPCWSTR]
        user.FindWindowW.restype=wintypes.HWND
        user.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
        user.ShowWindow.argtypes=[wintypes.HWND,ctypes.c_int]
        user.SetForegroundWindow.argtypes=[wintypes.HWND]
        try:title=(Path(directory)/"desktop-window"/"title").read_text("utf-8")
        except OSError:title=TITLE
        if not title or len(title)>120:title=TITLE
        hwnd=user.FindWindowW(None,title); actual=wintypes.DWORD()
        if hwnd and user.GetWindowThreadProcessId(hwnd,ctypes.byref(actual)) and actual.value==pid:
            user.ShowWindow(hwnd,9)
            user.SetForegroundWindow(hwnd)
    except (OSError,ValueError,AttributeError):pass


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
        if companion_mode and url in {origin+"/?paty_companion="+m for m in ("dock","widget","full","exit")}:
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
        "OPEN_EXTERNAL_LINKS_IN_BROWSER":True,"IGNORE_SSL_ERRORS":False,"REMOTE_DEBUGGING_PORT":None})
    gui=guilib.initialize("edgechromium")
    if gui.renderer!="edgechromium":
        raise RuntimeError("WebView2 required")
    from webview.platforms import edgechromium
    # Preserve local login and controls without exposing a JS API or starting
    # another HTTP listener. Use a standalone window with normal Windows chrome.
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
        min_size=(300,300),background_color="#f4f6f8",text_select=True,zoomable=True,js_api=None)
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
    window.events.closed += finished.set
    def watch():
        started=time.monotonic()
        while not finished.wait(.4):
            if not _still_same(directory,record):
                try:window.destroy()
                except Exception:pass
                return
            if not window.events.loaded.is_set() and time.monotonic()-started>30:
                failed.set()
                try:window.destroy()
                except Exception:pass
                return
    threading.Thread(target=watch,daemon=True).start()
    try:
        _diagnostic("JANELA_NATIVA_WEBVIEW2")
        # Keep desktop cookies isolated from the owner's ordinary web browser.
        webview.start(gui="edgechromium",debug=False,private_mode=True,icon=str(branding.asset("icon")),
            storage_path=str(Path(directory)/"desktop-window"/"webview"))
    finally:finished.set();companion.dispose()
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
    try:lock=InstanceLock(path)
    except StoreError:
        _focus_existing(directory)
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
