"""User-controlled lower-right Windows orb and compact Central window.

No new listener, Python JS bridge, arbitrary URL, microphone, or startup
registration. An independently painted WinForms shortcut coexists with the authenticated
WebView2 window. It never receives media, credentials, or work content.
The existing compact and dock presentation modes remain available.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import time

COMPACT_SIZES={"dock":(164,172),"widget":(388,590)}
WIDGET_ATLAS_SIZE=128
WIDGET_ATLAS_COLUMNS=8
WIDGET_ATLAS_FRAMES=48
WIDGET_PALETTE={"teal":(55,225,216),"blue":(88,161,255),"violet":(187,128,255),
                "amber":(255,203,106),"rose":(255,124,178)}
# Only fixed presentation fields cross from the genuine local renderer;
# no text, conversation, credentials, camera or other data are read.
WIDGET_APPEARANCE_SCRIPT="""(()=>{const s=document.querySelector('#shell:not([hidden])');
return s?[s.dataset.patyLook||'orb',s.dataset.patyTheme||'teal']:null;})()"""


def widget_appearance(value):
    """Decode WebView2's bounded JSON palette and model receipt."""
    try:
        if not isinstance(value,str) or len(value)>64:return None
        data=json.loads(value)
        if (isinstance(data,list) and len(data)==2 and
                isinstance(data[0],str) and data[0] in ("orb","humanoid") and
                isinstance(data[1],str) and data[1] in WIDGET_PALETTE):
            return tuple(data)
    except (ValueError,TypeError):
        pass
    return None


def widget_bounds(work,dpi):
    """A compact animation-only shortcut inside the monitor work area.

    The animation belongs inside the selected monitor's actual
    work area, not beyond a mixed-DPI virtual desktop edge.
    """
    x,y,w,h=(int(v) for v in work)
    if w<1 or h<1:raise ValueError("invalid monitor")
    scale=max(.75,min(4,int(dpi or 96)/96))
    margin=min(round(12*scale),max(0,(min(w,h)-1)//2))
    width=max(1,min(w-margin*2,round(120*scale)))
    height=max(1,min(h-margin*2,round(120*scale)))
    return x+w-width-margin,y+h-height-margin,width,height



def widget_layout(width,height):
    """One square pixel-space surface: animation only.

    A single coordinate system avoids WinForms child-control autoscaling.
    Every returned rectangle is inside the actual layered-window client area.
    """
    w,h=int(width),int(height)
    if w<32 or h<32:raise ValueError("insufficient widget area")
    pad=max(2,min(w//8,h//10,round(min(w,h)*.055)))
    side=min(w-2*pad,h-2*pad)
    if side<8:raise ValueError("insufficient widget area")
    return {"art":((w-side)//2,(h-side)//2,side,side)}


def widget_hit(layout,x,y):
    """Resolve left clicks only within the visible animation's footprint."""
    a,b,w,h=layout["art"]
    return "open" if a<=x<a+w and b<=y<b+h else None


def _hwnd(form):
    return int(form.Handle.ToInt64())


def _monitor_widget_bounds(form):
    # MonitorFromWindow and UpdateLayeredWindow operate on the same native
    # screen coordinates. This avoids mixing DeviceDpi-scaled WinForms bounds
    # with independently scaled controls on a mixed-DPI virtual desktop.
    import ctypes
    from ctypes import wintypes as w
    class MonitorInfo(ctypes.Structure):
        _fields_=[("cbSize",w.DWORD),("rcMonitor",w.RECT),("rcWork",w.RECT),("flags",w.DWORD)]
    user=ctypes.WinDLL("user32",use_last_error=True)
    user.MonitorFromWindow.argtypes=[w.HWND,w.DWORD]
    user.MonitorFromWindow.restype=w.HANDLE
    user.GetMonitorInfoW.argtypes=[w.HANDLE,ctypes.POINTER(MonitorInfo)]
    user.GetMonitorInfoW.restype=w.BOOL
    hwnd=_hwnd(form);info=MonitorInfo();info.cbSize=ctypes.sizeof(info)
    monitor=user.MonitorFromWindow(hwnd,2) # MONITOR_DEFAULTTONEAREST
    if not monitor or not user.GetMonitorInfoW(monitor,ctypes.byref(info)):
        raise OSError("monitor work area unavailable")
    dpi=int(getattr(form,"DeviceDpi",96) or 96)
    try:
        user.GetDpiForWindow.argtypes=[w.HWND]
        user.GetDpiForWindow.restype=w.UINT
        dpi=int(user.GetDpiForWindow(hwnd) or dpi)
    except AttributeError:pass
    r=info.rcWork
    return widget_bounds((r.left,r.top,r.right-r.left,r.bottom-r.top),dpi)


class _LayeredSurface:
    """Native Windows per-pixel alpha, using one PArgb DIB and no color key.

    UpdateLayeredWindow requires premultiplied BGRA; the GDI+ compositor
    supplies Format32bppPArgb. No child HWND or GDI ClearType label touches
    this surface. Windows passes mouse hits through alpha-zero pixels.
    """
    def __init__(self,hwnd):
        import ctypes
        from ctypes import wintypes as w
        self.ct=ctypes;self.w=w;self.hwnd=hwnd
        self.user=ctypes.WinDLL("user32",use_last_error=True)
        self.gdi=ctypes.WinDLL("gdi32",use_last_error=True)
        self.mem=None;self.dib=None;self.old=None;self.bits=None;self.size=None
        class BitmapInfoHeader(ctypes.Structure):
            _fields_=[("biSize",w.DWORD),("biWidth",w.LONG),("biHeight",w.LONG),
                      ("biPlanes",w.WORD),("biBitCount",w.WORD),("biCompression",w.DWORD),
                      ("biSizeImage",w.DWORD),("biXPelsPerMeter",w.LONG),("biYPelsPerMeter",w.LONG),
                      ("biClrUsed",w.DWORD),("biClrImportant",w.DWORD)]
        class BitmapInfo(ctypes.Structure):
            _fields_=[("bmiHeader",BitmapInfoHeader),("bmiColors",w.DWORD)]
        class BlendFunction(ctypes.Structure):
            _fields_=[("BlendOp",ctypes.c_ubyte),("BlendFlags",ctypes.c_ubyte),
                      ("SourceConstantAlpha",ctypes.c_ubyte),("AlphaFormat",ctypes.c_ubyte)]
        self.BitmapInfo=BitmapInfo;self.BlendFunction=BlendFunction
        h=w.HANDLE;ptr=ctypes.c_void_p
        user=self.user;gdi=self.gdi
        user.GetDC.argtypes=[w.HWND];user.GetDC.restype=h
        user.ReleaseDC.argtypes=[w.HWND,h];user.ReleaseDC.restype=ctypes.c_int
        user.UpdateLayeredWindow.argtypes=[w.HWND,h,ctypes.POINTER(w.POINT),ctypes.POINTER(w.SIZE),
                                          h,ctypes.POINTER(w.POINT),w.DWORD,ctypes.POINTER(BlendFunction),w.DWORD]
        user.UpdateLayeredWindow.restype=w.BOOL
        gdi.CreateCompatibleDC.argtypes=[h];gdi.CreateCompatibleDC.restype=h
        gdi.DeleteDC.argtypes=[h];gdi.DeleteDC.restype=w.BOOL
        gdi.CreateDIBSection.argtypes=[h,ctypes.POINTER(BitmapInfo),w.UINT,
                                      ctypes.POINTER(ptr),h,w.DWORD]
        gdi.CreateDIBSection.restype=h
        gdi.SelectObject.argtypes=[h,h];gdi.SelectObject.restype=h
        gdi.DeleteObject.argtypes=[h];gdi.DeleteObject.restype=w.BOOL
        # Layered style is set before display, without using Form.Opacity,
        # TransparencyKey or SetLayeredWindowAttributes (incompatible with
        # UpdateLayeredWindow until the style is reset).
        get_style=getattr(user,"GetWindowLongPtrW",None)
        set_style=getattr(user,"SetWindowLongPtrW",None)
        if get_style is None or set_style is None:
            get_style=user.GetWindowLongW;set_style=user.SetWindowLongW
        longptr=ctypes.c_ssize_t
        get_style.argtypes=[w.HWND,ctypes.c_int];get_style.restype=longptr
        set_style.argtypes=[w.HWND,ctypes.c_int,longptr];set_style.restype=longptr
        ctypes.set_last_error(0)
        style=get_style(hwnd,-20)
        if not style and ctypes.get_last_error():raise OSError("window style unavailable")
        ctypes.set_last_error(0)
        old=set_style(hwnd,-20,style|0x00080000) # WS_EX_LAYERED
        if not old and ctypes.get_last_error():raise OSError("layered style unavailable")

    def _free_buffer(self):
        g=self.gdi
        if self.mem and self.old:
            try:g.SelectObject(self.mem,self.old)
            except Exception:pass
        if self.dib:
            try:g.DeleteObject(self.dib)
            except Exception:pass
        if self.mem:
            try:g.DeleteDC(self.mem)
            except Exception:pass
        self.mem=None;self.dib=None;self.old=None;self.bits=None;self.size=None

    def _allocate(self,screen,width,height):
        if self.size==(width,height):return
        self._free_buffer()
        self.mem=self.gdi.CreateCompatibleDC(screen)
        if not self.mem:raise OSError("alpha canvas unavailable")
        try:
            info=self.BitmapInfo()
            info.bmiHeader.biSize=self.ct.sizeof(info.bmiHeader)
            info.bmiHeader.biWidth=width
            info.bmiHeader.biHeight=-height # top-down, matches GDI+ scanlines
            info.bmiHeader.biPlanes=1
            info.bmiHeader.biBitCount=32
            info.bmiHeader.biSizeImage=width*height*4
            bits=self.ct.c_void_p()
            self.dib=self.gdi.CreateDIBSection(screen,self.ct.byref(info),0,self.ct.byref(bits),None,0)
            self.bits=bits.value
            if not self.dib or not self.bits:raise OSError("alpha DIB unavailable")
            self.old=self.gdi.SelectObject(self.mem,self.dib)
            if not self.old or self.old==self.ct.c_void_p(-1).value:
                self.old=None;raise OSError("alpha DIB selection unavailable")
            self.size=(width,height)
        except Exception:
            self._free_buffer();raise

    def present(self,bitmap,bounds):
        from System.Drawing import Rectangle
        from System.Drawing.Imaging import PixelFormat,ImageLockMode
        ct=self.ct;w=self.w;user=self.user
        x,y,width,height=(int(v) for v in bounds)
        if not (32<=width<=480 and 32<=height<=480 and
                bitmap.Width==width and bitmap.Height==height):
            raise ValueError("invalid alpha canvas size")
        screen=user.GetDC(None)
        if not screen:raise OSError("screen DC unavailable")
        try:
            self._allocate(screen,width,height)
            data=bitmap.LockBits(Rectangle(0,0,width,height),ImageLockMode.ReadOnly,PixelFormat.Format32bppPArgb)
            try:
                scan=int(data.Scan0.ToInt64());stride=int(data.Stride)
                if not scan or abs(stride)<width*4:raise OSError("invalid alpha scanline")
                for row in range(height):
                    ct.memmove(self.bits+row*width*4,scan+row*stride,width*4)
            finally:bitmap.UnlockBits(data)
            dest=w.POINT(x,y);src=w.POINT(0,0);sz=w.SIZE(width,height)
            blend=self.BlendFunction(0,0,255,1) # AC_SRC_OVER, AC_SRC_ALPHA
            if not user.UpdateLayeredWindow(self.hwnd,screen,ct.byref(dest),ct.byref(sz),
                                            self.mem,ct.byref(src),0,ct.byref(blend),2):
                raise OSError("per-pixel layered update unavailable")
        finally:user.ReleaseDC(None,screen)

    def dispose(self):
        self._free_buffer()


def widget_hue_matrix(theme):
    """W3C hue-rotation matrix, transposed for GDI+ row-vector format."""
    import colorsys
    if theme not in WIDGET_PALETTE:return None
    def hue(rgb):return colorsys.rgb_to_hsv(*(v/255 for v in rgb))[0]
    a=(hue(WIDGET_PALETTE[theme])-hue(WIDGET_PALETTE["teal"]))*2*math.pi
    c,s=math.cos(a),math.sin(a)
    rows=((.213+.787*c-.213*s,.715-.715*c-.715*s,.072-.072*c+.928*s),
          (.213-.213*c+.143*s,.715+.285*c+.140*s,.072-.072*c-.283*s),
          (.213-.213*c-.787*s,.715-.715*c+.715*s,.072+.928*c+.072*s))
    return tuple(tuple(rows[j][i] for j in range(3)) for i in range(3))



def corner_bounds(work, dpi, mode):
    """Return bounded physical bounds within the current monitor work area."""
    if mode not in COMPACT_SIZES:raise ValueError("invalid mode")
    x,y,w,h=(int(v) for v in work)
    if w<1 or h<1:raise ValueError("invalid monitor")
    scale=max(.75,min(4,int(dpi or 96)/96))
    target=COMPACT_SIZES[mode]
    margin=min(round(12*scale),max(0,(min(w,h)-1)//2))
    width=min(round(target[0]*scale),w-2*margin)
    height=min(round(target[1]*scale),h-2*margin)
    return x+w-width-margin,y+h-height-margin,width,height


class CompanionWindow:
    """WinForms adapter; all geometry changes are on its UI thread."""
    def __init__(self,window,icon_path,alive,diagnostic=None):
        self.window=window
        self.icon_path=str(icon_path)
        self.alive=alive
        self.diagnostic=diagnostic or (lambda code:None)
        self.saved=None
        self.mode="full"
        self.keep_orb=False
        self.exiting=False
        self.tray=None
        self.tray_menu=None
        self.tray_icon=None
        self.tray_handlers=[]
        self.tray_key_handler=None
        self.tray_key_form=None
        self.resize_handler=None
        self.resize_form=None
        self.last_window_state=None
        self.tray_dock=None
        self.orb=None
        self.orb_timer=None
        self.orb_tip=None
        self.orb_menu=None
        self.orb_regions=[]
        self.orb_handlers=[]
        self.orb_enabled=True
        self.account_ready=False
        self.orb_frame=0
        self.orb_look="orb"
        self.orb_theme="teal"
        self.orb_assets={}
        self.orb_surface=None
        self.orb_bounds=None
        self.orb_layout=None
        self.orb_attrs=None
        self.appearance_task=None
        self.appearance_started=0
        self.appearance_next=0
        self.main_hidden=False
        self.suspend_timer=None
        self.suspend_handler=None
        self.lease_task=None
        self.lease_started=0
        self.lease_next=0

    def _ui(self,action):
        form=getattr(self.window,"native",None)
        if not form:return
        if form.InvokeRequired:
            from System import Action
            form.BeginInvoke(Action(lambda:action(form)))
        else:action(form)

    def _sync_window_state(self,form,force=False):
        """Native WindowState is the sole source of truth for the icon."""
        try:
            from System.Windows.Forms import FormWindowState
            state="maximized" if form.WindowState==FormWindowState.Maximized else "minimized" if form.WindowState==FormWindowState.Minimized else "normal"
            if not force and state==self.last_window_state:return
            form.webview.CoreWebView2.ExecuteScriptAsync('window.PatyCompanion?.nativeWindowState("'+state+'")')
            self.last_window_state=state
        except Exception:pass

    def _bind_window_state(self,form):
        if self.resize_form is not form:
            if self.resize_form is not None and self.resize_handler is not None:
                try:self.resize_form.Resize-=self.resize_handler
                except Exception:pass
            try:
                def changed(sender,event):self._sync_window_state(form)
                form.Resize+=changed
                self.resize_handler=changed;self.resize_form=form
            except Exception:pass
        # Explicit initialization also runs after every authenticated reload.
        self._sync_window_state(form,True)

    def _sync_renderer(self,form,mode):
        # Fixed, non-sensitive presentation actions only. The local page
        # decides whether its authenticated application exists.
        if mode not in ("normal","focus","dock","widget"):return False
        try:
            form.webview.CoreWebView2.ExecuteScriptAsync(
                'window.PatyCompanion?.nativeSelect("'+mode+'")')
            return True
        except Exception:
            # The genuine browser mode remains usable if tray integration is
            # unavailable in a WebView2 version.
            return False

    def _finish_suspend(self):
        timer=self.suspend_timer;self.suspend_timer=None
        self.suspend_handler=None
        if timer is not None:
            try:timer.Stop();timer.Dispose()
            except Exception:pass

    def _begin_suspend(self,form):
        """Suspend explicitly, then hide only after a successful JS receipt."""
        if self.main_hidden or self.suspend_timer is not None:return
        if not self.account_ready or not self.alive():return
        try:
            from System.Windows.Forms import Timer
            task=form.webview.CoreWebView2.ExecuteScriptAsync(
                'Boolean(window.PatyCompanion?.nativeSuspend?.())')
            timer=Timer();timer.Interval=50
            self.suspend_timer=timer
            deadline=time.monotonic()+3
            def check(sender,event):
                if not self.account_ready or self.exiting or not self.alive():
                    self._finish_suspend();return
                try:
                    if not task.IsCompleted:
                        if time.monotonic()<deadline:return
                        raise RuntimeError("suspend timeout")
                    if task.IsFaulted or task.IsCanceled or str(task.Result)!="true":
                        raise RuntimeError("suspend unavailable")
                except Exception:
                    # No capture-stop receipt: do not hide active media.
                    self.diagnostic("ORB_SUSPENSAO_NAO_CONFIRMADA")
                    self._finish_suspend()
                    self._apply(form,"full",True)
                    return
                self._finish_suspend()
                self._hide_or_fallback(form)
            self.suspend_handler=check
            timer.Tick+=check;timer.Start()
        except Exception:
            self._finish_suspend()
            self._apply(form,"full",True)

    def _hide_or_fallback(self,form):
        # Never remove the taskbar entry without a real clickable standalone orb.
        if not self.account_ready or not self.alive() or self.exiting:return
        self.orb_enabled=True;self.keep_orb=True
        if self.mode!="full":self._apply(form,"full",False)
        self._update_orb(form)
        try:
            if self.orb is not None and self.orb.Visible and self.orb_timer is not None:
                # The main form keeps exactly its geometry and conversation;
                # only the separate native shortcut remains.
                form.Hide();self.main_hidden=True
                self.diagnostic("ORB_AVULSO_ATIVO")
                self.lease_next=0
                return
        except Exception:
            pass
        # An opaque replacement is not the requested floating shortcut.
        # Preserve the fully usable main window if alpha rendering fails.
        self.main_hidden=False
        self.orb_enabled=False;self.keep_orb=False
        self.diagnostic("ORB_ALPHA_RESERVA_JANELA")
        self._apply(form,"full",True)

    def _hidden_lease_tick(self,form):
        # Chromium may throttle hidden-document timers. Request the same
        # bounded account lease check explicitly, without accessing any data.
        if not self.main_hidden:return
        # Another invocation of the desktop shortcut may use ShowWindowAsync
        # to restore the existing native form. Reconcile real visibility so
        # the next click on X can dock it again without a stale hidden flag.
        try:
            if form.Visible is True:
                self.main_hidden=False;self.lease_task=None
                self._sync_renderer(form,"focus");return
        except Exception:pass
        now=time.monotonic()
        try:
            if self.lease_task is not None:
                task=self.lease_task
                if not task.IsCompleted:
                    if now-self.lease_started>5:raise RuntimeError("lease renderer timeout")
                    return
                if task.IsFaulted or task.IsCanceled or str(task.Result)!="true":
                    raise RuntimeError("lease renderer unavailable")
                self.lease_task=None;self.lease_next=now+3
            if now>=self.lease_next:
                self.lease_started=now
                self.lease_task=form.webview.CoreWebView2.ExecuteScriptAsync(
                    'Boolean(window.checkAccountLease && (window.checkAccountLease(),true))')
        except Exception:
            # Do not strand a hidden window when secure checking is unavailable.
            self.diagnostic("ORB_VALIDACAO_REABRIR")
            self.recovery()

    def _apply(self,form,mode,sync=False,compact_fallback=False):
        from System.Windows.Forms import FormBorderStyle,FormWindowState,Screen
        from System.Drawing import Rectangle,Size
        if mode=="exit":
            self._finish_suspend();self.exiting=True;self.keep_orb=False
            self._dispose_orb();self._dispose_tray()
            form.Close()
            return
        if mode=="close":
            # User-facing close uses normal FormClosing logic: preserve the
            # independent transparent widget when enabled. Tray Exit still
            # closes this desktop child for real, without stopping the server.
            form.Close()
            return
        if mode=="minimize":
            if not self.main_hidden:form.WindowState=FormWindowState.Minimized
            self._sync_window_state(form,True)
            return
        if mode=="maximize":
            # Restore a compact or independently hidden main form first,
            # then toggle the OS window state (normal/maximized).
            if self.mode!="full" or self.main_hidden:self._apply(form,"full",True)
            self._finish_suspend()
            if form.WindowState==FormWindowState.Maximized:
                form.WindowState=FormWindowState.Normal
            else:
                # A borderless maximum should stay inside the actual
                # monitor work area (not cover the Windows taskbar).
                try:form.MaximizedBounds=Screen.FromControl(form).WorkingArea
                except Exception:pass
                form.WindowState=FormWindowState.Maximized
            try:form.Show();form.Activate()
            except Exception:pass
            self._sync_window_state(form,True)
            return
        if mode=="full":
            self._finish_suspend()
            was_hidden=self.main_hidden;self.main_hidden=False;self.lease_task=None
            if self.saved is not None:
                bounds,border,minimum,top,taskbar,state,background=self.saved;self.saved=None
                form.WindowState=FormWindowState.Normal
                form.FormBorderStyle=border;form.MinimumSize=minimum
                form.TopMost=top;form.ShowInTaskbar=taskbar;form.Bounds=bounds;form.BackColor=background
                if state==FormWindowState.Maximized:form.WindowState=state
            elif form.WindowState==FormWindowState.Minimized:
                form.WindowState=FormWindowState.Normal
            self.mode="full"
            if sync and self.account_ready:self._sync_renderer(form,"focus")
            if sync or was_hidden:
                try:form.Show();form.Activate()
                except Exception:pass
            self._update_orb(form)
            self._sync_window_state(form,True)
            return
        if mode not in COMPACT_SIZES:return
        if mode=="dock" and not compact_fallback:
            self._begin_suspend(form);return
        if self.main_hidden:self._apply(form,"full",False)
        if sync and not self._sync_renderer(form,mode):return
        screen=Screen.FromControl(form).WorkingArea
        dpi=int(getattr(form,"DeviceDpi",96) or 96)
        if self.saved is None:
            state=form.WindowState
            bounds=form.Bounds if state==FormWindowState.Normal else form.RestoreBounds
            self.saved=(bounds,form.FormBorderStyle,form.MinimumSize,form.TopMost,form.ShowInTaskbar,state,form.BackColor)
        form.WindowState=FormWindowState.Normal
        form.MinimumSize=Size(1,1)
        # pythonnet's enum members may use a reserved Python identifier.
        form.FormBorderStyle=getattr(FormBorderStyle,"None")
        form.TopMost=True;form.ShowInTaskbar=mode!="dock"
        coords=corner_bounds((screen.X,screen.Y,screen.Width,screen.Height),dpi,mode)
        form.Bounds=Rectangle(*coords)
        if compact_fallback:
            from System.Drawing import Color
            form.BackColor=Color.FromArgb(8,26,43)
        self.mode=mode;self.keep_orb=True
        self._update_orb(form)
        self._sync_window_state(form,True)

    def select(self,mode,sync=False):
        if mode not in ("dock","widget","full","exit","minimize","maximize","close"):return
        self._ui(lambda form:self._apply(form,mode,sync))

    def recovery(self):
        # Recovery/login must always remain visible and comfortably usable.
        self.account_ready=False
        self.keep_orb=False
        self._ui(self._update_orb)
        if self.mode!="full" or self.main_hidden or self.suspend_timer is not None:self.select("full",sync=False)

    def closing(self,*args):
        # An explicit orb close or retirement of the server always exits.
        # Otherwise, opting in to the widget keeps it on-screen instead of
        # leaving a hidden microphone or an orphan background UI.
        if self.exiting or not self.alive() or not self.keep_orb or not self.account_ready or self.mode=="dock":
            # Dispose the independent top-level WinForms shortcut before
            # pywebview closes the owner, never leave its loop orphaned.
            self.retire()
            return True
        try:
            self.select("dock",sync=True)
            return False
        except Exception:return True

    def install_tray(self,*args):
        """Optional system tray restore controls with no additional privileges."""
        def install(form):
            try:
                from System.Drawing import Icon
                from System.Windows.Forms import NotifyIcon,ContextMenuStrip,ToolStripMenuItem
                self.tray_icon=Icon(self.icon_path)
                self.tray=NotifyIcon();self.tray.Icon=self.tray_icon;self.tray.Text="PatyHub Premium"
                self.tray_menu=ContextMenuStrip()
                for title,mode in (("Abrir Central","full"),("Minimizar janela","minimize"),
                                   ("Maximizar/restaurar janela","maximize"),
                                   ("Ocultar orb flutuante","toggle-orb"),("Fechar janela da Paty","exit")):
                    item=ToolStripMenuItem(title)
                    handler=lambda sender,event,m=mode:self.toggle_orb() if m=="toggle-orb" else self.select(m,sync=m!="exit")
                    self.tray_handlers.append(handler);item.Click += handler
                    if mode=="toggle-orb":self.tray_dock=item;item.Enabled=self.account_ready
                    self.tray_menu.Items.Add(item)
                restore=lambda sender,event:self.select("full",sync=True)
                self.tray_handlers.append(restore);self.tray.DoubleClick += restore
                self.tray.ContextMenuStrip=self.tray_menu;self.tray.Visible=True
                # Escape may be delivered by WinForms while a compact form
                # is focused. The normal conversation/modal receives its
                # own WebView Escape; do not hijack it in full window mode.
                try:
                    from System.Windows.Forms import Keys
                    form.KeyPreview=True
                    def compact_escape(sender,event):
                        if event.KeyCode==Keys.Escape and (self.mode!="full" or self.suspend_timer is not None):
                            self.select("full",sync=True);event.Handled=True;event.SuppressKeyPress=True
                    self.tray_key_handler=compact_escape;self.tray_key_form=form
                    form.KeyDown+=compact_escape
                except Exception:pass
            except Exception:self._dispose_tray()
        try:self._ui(install)
        except Exception:pass

    def account_loaded(self,verified):
        """Only the loaded authenticated Central shell qualifies. No secrets."""
        self.account_ready=verified is True
        if not self.account_ready:
            self.recovery();return
        if self.orb_enabled:self.keep_orb=True
        def loaded(form):
            self._bind_window_state(form);self._update_orb(form)
        self._ui(loaded)

    def toggle_orb(self):
        if not self.account_ready:return
        self.orb_enabled=not self.orb_enabled
        self.keep_orb=self.orb_enabled
        if not self.orb_enabled and self.main_hidden:self.select("full",sync=True)
        self._ui(self._update_orb)

    def hide_orb(self):
        self.orb_enabled=False;self.keep_orb=False
        if self.main_hidden:self.select("full",sync=True)
        self._ui(self._update_orb)

    def _orb_failed(self,form,code):
        self.diagnostic(code)
        self.orb_enabled=False;self.keep_orb=False
        self._dispose_orb()
        if self.main_hidden:self._apply(form,"full",True)
        if self.tray_dock is not None:self.tray_dock.Text="Mostrar orb flutuante"

    def _update_orb(self,form):
        show=self.account_ready and self.orb_enabled and self.mode=="full" and not self.exiting and self.alive()
        if self.tray_dock is not None:
            self.tray_dock.Enabled=self.account_ready
            self.tray_dock.Text="Ocultar orb flutuante" if self.orb_enabled else "Mostrar orb flutuante"
        if not show:
            if self.orb_timer is not None:self.orb_timer.Stop()
            if self.orb is not None:self.orb.Hide()
            return
        if self.orb is None:
            try:self._create_orb(form)
            except Exception:
                self._orb_failed(form,"ORB_NATIVO_ALPHA_CRIACAO_FALHOU")
                return
        if self.orb is not None and not self.orb.Visible:
            try:
                # Present a valid transparent surface while hidden, then
                # immediately refresh after Show in case WinForms recreated
                # the HWND. This avoids exposing a default rectangular form.
                self._place_orb(form)
                self.orb.Show()
                if self.orb_surface is not None:self._render_orb()
                self.diagnostic("ORB_NATIVO_ALPHA_VISIVEL")
            except Exception:
                self._orb_failed(form,"ORB_NATIVO_ALPHA_EXIBICAO_FALHOU")
                return
            try:
                from System.Windows.Forms import FormWindowState
                if form.WindowState!=FormWindowState.Minimized:form.Activate()
            except Exception:pass
            self.orb_timer.Start()

    def _place_orb(self,form,render=True):
        self.orb_bounds=_monitor_widget_bounds(form)
        self.orb_layout=widget_layout(self.orb_bounds[2],self.orb_bounds[3])
        if render:self._render_orb()

    def _appearance_tick(self,form):
        # Asynchronous receipt, with a bounded timeout; the UI thread and the
        # animation never wait on a hidden WebView. Do not disturb lease checks.
        if not self.account_ready:return False
        now=time.monotonic()
        changed=False
        try:
            if self.appearance_task is not None:
                task=self.appearance_task
                if not task.IsCompleted:
                    if now-self.appearance_started>4:
                        self.appearance_task=None;self.appearance_next=now+2
                    return False
                self.appearance_task=None;self.appearance_next=now+.65
                if not task.IsFaulted and not task.IsCanceled:
                    value=widget_appearance(str(task.Result))
                    if value is not None:
                        changed=value!=(self.orb_look,self.orb_theme)
                        self.orb_look,self.orb_theme=value
            if now>=self.appearance_next:
                self.appearance_started=now
                self.appearance_task=form.webview.CoreWebView2.ExecuteScriptAsync(WIDGET_APPEARANCE_SCRIPT)
        except Exception:
            self.appearance_task=None;self.appearance_next=now+2
        return changed

    def _load_widget_assets(self):
        # Rendered from the licensed OpenUltron v3 shader (Apache-2.0),
        # palette-adapted for Paty. Fixed, offline atlases are loaded once,
        # so the widget does not spawn another Chromium process.
        from System.Drawing import Bitmap
        asset_dir=Path(__file__).resolve().parents[2]/"web"/"paty-widget"
        for model in ("orb","humanoid"):
            try:
                image=Bitmap(str(asset_dir/(model+"-atlas.png")))
                if (int(image.Width)!=WIDGET_ATLAS_SIZE*WIDGET_ATLAS_COLUMNS or
                    int(image.Height)!=WIDGET_ATLAS_SIZE*(WIDGET_ATLAS_FRAMES//WIDGET_ATLAS_COLUMNS)):
                    image.Dispose();continue
                self.orb_assets[model]=image
            except Exception:
                self.diagnostic("ORB_ATLAS_INDISPONIVEL")

    def _widget_palette(self):
        from System.Drawing.Imaging import ColorMatrix,ImageAttributes
        try:
            if self.orb_attrs is not None:self.orb_attrs.Dispose()
        except Exception:pass
        self.orb_attrs=None
        if self.orb_theme=="teal":return
        try:
            attrs=ImageAttributes()
            matrix=ColorMatrix()
            rotation=widget_hue_matrix(self.orb_theme)
            for i in range(3):
                for j in range(3):setattr(matrix,str("Matrix"+str(i)+str(j)),float(rotation[i][j]))
            attrs.SetColorMatrix(matrix)
            self.orb_attrs=attrs
        except Exception:
            # Default teal is always usable, even on older GDI+ versions.
            try:attrs.Dispose()
            except Exception:pass

    def _render_orb(self):
        """Compose only the animation on one alpha canvas."""
        from System.Drawing import Bitmap,Graphics,Color,SolidBrush,Rectangle,GraphicsUnit
        from System.Drawing.Drawing2D import SmoothingMode,InterpolationMode,CompositingMode
        from System.Drawing.Imaging import PixelFormat
        if self.orb is None or self.orb_bounds is None:raise OSError("alpha surface unavailable")
        hwnd=_hwnd(self.orb)
        if self.orb_surface is None or self.orb_surface.hwnd!=hwnd:
            if self.orb_surface is not None:self.orb_surface.dispose()
            self.orb_surface=_LayeredSurface(hwnd)
        layout=self.orb_layout
        w,h=self.orb_bounds[2:]
        bitmap=Bitmap(w,h,PixelFormat.Format32bppPArgb)
        try:
            g=Graphics.FromImage(bitmap)
            try:
                g.CompositingMode=CompositingMode.SourceOver
                g.Clear(Color.FromArgb(0,0,0,0))
                g.SmoothingMode=SmoothingMode.AntiAlias
                g.InterpolationMode=InterpolationMode.HighQualityBicubic
                ax,ay,aw,ah=layout["art"]
                dest=Rectangle(ax,ay,aw,ah)
                image=self.orb_assets.get(self.orb_look)
                if image is None:image=self.orb_assets.get("orb")
                if image is not None:
                    frame=self.orb_frame%WIDGET_ATLAS_FRAMES
                    sx=(frame%WIDGET_ATLAS_COLUMNS)*WIDGET_ATLAS_SIZE
                    sy=(frame//WIDGET_ATLAS_COLUMNS)*WIDGET_ATLAS_SIZE
                    if self.orb_attrs is None:
                        g.DrawImage(image,dest,Rectangle(sx,sy,WIDGET_ATLAS_SIZE,WIDGET_ATLAS_SIZE),GraphicsUnit.Pixel)
                    else:
                        try:g.DrawImage(image,dest,sx,sy,WIDGET_ATLAS_SIZE,WIDGET_ATLAS_SIZE,GraphicsUnit.Pixel,self.orb_attrs)
                        except Exception:g.DrawImage(image,dest,Rectangle(sx,sy,WIDGET_ATLAS_SIZE,WIDGET_ATLAS_SIZE),GraphicsUnit.Pixel)
                else:
                    # Safe procedural fallback if a release asset is missing.
                    # All empty pixels remain alpha zero just as with the atlas.
                    t=self.orb_frame*.1;center_x=ax+aw/2;center_y=ay+ah/2;radius=aw*.37
                    rgb=WIDGET_PALETTE[self.orb_theme]
                    for i in range(450):
                        yy=1-2*(i+.5)/450;r=math.sqrt(max(0,1-yy*yy));a=i*2.3999632297+t*.33
                        xx,z=r*math.cos(a),r*math.sin(a)
                        k=1+.12*math.sin(xx*5+yy*4+z*2+t)+.08*math.cos(z*6-t*1.7)
                        d=.72+.25*(z+1)/2
                        px=center_x+xx*radius*k*d;py=center_y+yy*radius*k*d
                        bright=.30+.65*(z+1)/2
                        brush=SolidBrush(Color.FromArgb(*(max(1,int(c*bright)) for c in rgb)))
                        try:g.FillEllipse(brush,float(px),float(py),float(max(1,aw*.014)),float(max(1,aw*.014)))
                        finally:brush.Dispose()
            finally:g.Dispose()
            self.orb_surface.present(bitmap,self.orb_bounds)
        finally:bitmap.Dispose()

    def _create_orb(self,form):
        from System.Windows.Forms import (Form,Timer,ToolTip,FormBorderStyle,FormStartPosition,Cursors,
                                          AutoScaleMode,MouseButtons,Keys,ContextMenuStrip,ToolStripMenuItem)
        orb=Form();self.orb=orb
        orb.Text="Atalho flutuante Paty"
        orb.AccessibleName="PATY — abrir assistente"
        orb.AccessibleDescription="Clique na animação para abrir. Menu de contexto ou Esc para ocultar."
        orb.FormBorderStyle=getattr(FormBorderStyle,"None")
        orb.StartPosition=FormStartPosition.Manual
        orb.AutoScaleMode=getattr(AutoScaleMode,"None")
        orb.ShowInTaskbar=False;orb.TopMost=True
        orb.Cursor=Cursors.Hand;orb.KeyPreview=True
        # This is a single native layered alpha surface; no Button/Label
        # child forms, color-key paint, rounded opaque square or WebView.
        self._load_widget_assets()
        self._widget_palette()
        self._place_orb(form)
        tip=ToolTip();self.orb_tip=tip
        tip.SetToolTip(orb,"PATY: clique para abrir · botão direito para ocultar")
        # The user requested no visible X. The contextual hide control only
        # appears on an explicit right-click; the existing tray also offers it.
        self.orb_menu=ContextMenuStrip()
        for text,action in (("Abrir Paty","open"),("Ocultar atalho","hide")):
            item=ToolStripMenuItem(text)
            def menu_click(sender,event,mode=action):
                if mode=="hide":self.hide_orb()
                elif self.account_ready:self.select("full",sync=True)
            item.Click+=menu_click;self.orb_handlers.append(menu_click)
            self.orb_menu.Items.Add(item)
        orb.ContextMenuStrip=self.orb_menu

        def mouse(sender,event):
            if event.Button!=MouseButtons.Left:return
            if not self.orb_layout:return
            hit=widget_hit(self.orb_layout,int(event.X),int(event.Y))
            if hit=="open" and self.account_ready:self.select("full",sync=True)
        def key(sender,event):
            if event.KeyCode==Keys.Escape:self.hide_orb();event.Handled=True
            elif event.KeyCode==Keys.Enter and self.account_ready:self.select("full",sync=True);event.Handled=True
        def tick(sender,event):
            if not self.account_ready or not self.alive():
                self._update_orb(form);return
            self._hidden_lease_tick(form)
            if self.orb is None or not self.orb.Visible:return
            if self._appearance_tick(form):self._widget_palette()
            self.orb_frame=(self.orb_frame+1)%100000
            try:
                # Refresh the native monitor rectangle (including changed
                # taskbars and DPI) without assigning autoscaled form Bounds.
                if self.orb_frame%10==0:self._place_orb(form,render=False)
                self._render_orb()
            except Exception:self._orb_failed(form,"ORB_NATIVO_ALPHA_FRAME_FALHOU")
        def closing(sender,event):
            if not self.exiting:
                event.Cancel=True;self.hide_orb()
        timer=Timer();self.orb_timer=timer;timer.Interval=100
        orb.MouseUp+=mouse;orb.KeyDown+=key;timer.Tick+=tick;orb.FormClosing+=closing
        self.orb_handlers.extend((mouse,key,tick,closing))

    def _dispose_orb(self):
        for name in ("orb_timer","orb_tip","orb_menu","orb"):
            obj=getattr(self,name,None)
            if obj is not None:
                try:
                    if name=="orb_timer":obj.Stop()
                    if name=="orb":obj.Hide()
                    obj.Dispose()
                except Exception:pass
                setattr(self,name,None)
        for region in self.orb_regions:
            try:region.Dispose()
            except Exception:pass
        self.orb_regions.clear();self.orb_handlers.clear()
        if self.orb_surface is not None:
            try:self.orb_surface.dispose()
            except Exception:pass
        self.orb_surface=None;self.orb_bounds=None;self.orb_layout=None
        for image in self.orb_assets.values():
            try:image.Dispose()
            except Exception:pass
        self.orb_assets.clear()
        if self.orb_attrs is not None:
            try:self.orb_attrs.Dispose()
            except Exception:pass
        self.orb_attrs=None;self.appearance_task=None;self.appearance_next=0

    def _dispose_tray(self):
        if self.tray_key_handler is not None and self.tray_key_form is not None:
            try:self.tray_key_form.KeyDown-=self.tray_key_handler
            except Exception:pass
        self.tray_key_handler=None;self.tray_key_form=None
        for name in ("tray","tray_menu","tray_icon"):
            item=getattr(self,name,None)
            try:
                if item is not None:
                    if name=="tray":item.Visible=False
                    item.Dispose()
            except Exception:pass
            setattr(self,name,None)
        self.tray_handlers.clear();self.tray_dock=None

    def retire(self):
        """Release independent WinForms elements before the main UI closes."""
        self.exiting=True;self.keep_orb=False
        self._ui(lambda _form:self.dispose())

    def dispose(self):
        self.exiting=True
        if self.resize_form is not None and self.resize_handler is not None:
            try:self.resize_form.Resize-=self.resize_handler
            except Exception:pass
        self.resize_form=None;self.resize_handler=None;self.last_window_state=None
        self._finish_suspend();self.lease_task=None
        self._dispose_orb();self._dispose_tray()
