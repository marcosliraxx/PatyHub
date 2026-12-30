"""User-controlled lower-right Windows orb and compact Central window.

No new listener, Python JS bridge, arbitrary URL, microphone, or startup
registration. The same authenticated WebView2 window changes presentation.
The shell keeps the orb visible after closing a full window only after the
owner chose the compact/orb mode in that session. The orb's close explicitly
ends this UI process, leaving the independently supervised local server alone.
"""
from __future__ import annotations

COMPACT_SIZES={"dock":(164,172),"widget":(388,590)}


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
    def __init__(self,window,icon_path,alive):
        self.window=window
        self.icon_path=str(icon_path)
        self.alive=alive
        self.saved=None
        self.mode="full"
        self.keep_orb=False
        self.exiting=False
        self.tray=None
        self.tray_menu=None
        self.tray_icon=None
        self.tray_handlers=[]
        self.tray_dock=None

    def _ui(self,action):
        form=self.window.native
        if not form:return
        if form.InvokeRequired:
            from System import Action
            form.BeginInvoke(Action(lambda:action(form)))
        else:action(form)

    def _sync_renderer(self,form,mode):
        # Fixed, non-sensitive presentation actions only. The local page
        # decides whether its authenticated application exists.
        if mode not in ("normal","dock","widget"):return False
        try:
            form.webview.CoreWebView2.ExecuteScriptAsync(
                'window.PatyCompanion?.nativeSelect("'+mode+'")')
            return True
        except Exception:
            # The genuine browser mode remains usable if tray integration is
            # unavailable in a WebView2 version.
            return False

    def _apply(self,form,mode,sync=False):
        from System.Windows.Forms import FormBorderStyle,FormWindowState,Screen
        from System.Drawing import Rectangle,Size
        if mode=="exit":
            self.exiting=True;self.keep_orb=False
            form.Close()
            return
        if mode=="full":
            if self.saved is not None:
                bounds,border,minimum,top,taskbar,state=self.saved;self.saved=None
                form.WindowState=FormWindowState.Normal
                form.FormBorderStyle=border;form.MinimumSize=minimum
                form.TopMost=top;form.ShowInTaskbar=taskbar;form.Bounds=bounds
                if state==FormWindowState.Maximized:form.WindowState=state
            elif form.WindowState==FormWindowState.Minimized:
                form.WindowState=FormWindowState.Normal
            self.mode="full"
            if sync:self._sync_renderer(form,"normal")
            return
        if mode not in COMPACT_SIZES:return
        if sync and not self._sync_renderer(form,mode):return
        screen=Screen.FromControl(form).WorkingArea
        dpi=int(getattr(form,"DeviceDpi",96) or 96)
        if self.saved is None:
            state=form.WindowState
            bounds=form.Bounds if state==FormWindowState.Normal else form.RestoreBounds
            self.saved=(bounds,form.FormBorderStyle,form.MinimumSize,form.TopMost,form.ShowInTaskbar,state)
        form.WindowState=FormWindowState.Normal
        form.MinimumSize=Size(1,1)
        # pythonnet's enum members may use a reserved Python identifier.
        form.FormBorderStyle=getattr(FormBorderStyle,"None") if mode=="dock" else FormBorderStyle.SizableToolWindow
        form.TopMost=True;form.ShowInTaskbar=mode!="dock"
        coords=corner_bounds((screen.X,screen.Y,screen.Width,screen.Height),dpi,mode)
        form.Bounds=Rectangle(*coords)
        self.mode=mode;self.keep_orb=True
        if self.tray_dock is not None:self.tray_dock.Enabled=True

    def select(self,mode,sync=False):
        if mode not in ("dock","widget","full","exit"):return
        self._ui(lambda form:self._apply(form,mode,sync))

    def recovery(self):
        # Recovery/login must always remain visible and comfortably usable.
        self.keep_orb=False
        if self.tray_dock is not None:self.tray_dock.Enabled=False
        if self.mode!="full":self.select("full",sync=False)

    def closing(self,*args):
        # An explicit orb close or retirement of the server always exits.
        # Otherwise, opting in to the widget keeps it on-screen instead of
        # leaving a hidden microphone or an orphan background UI.
        if self.exiting or not self.alive() or not self.keep_orb or self.mode=="dock":return True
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
                for title,mode in (("Abrir Central","full"),("Mostrar orb no canto","dock"),("Fechar janela da Paty","exit")):
                    item=ToolStripMenuItem(title)
                    handler=lambda sender,event,m=mode:self.select(m,sync=m!="exit")
                    self.tray_handlers.append(handler);item.Click += handler
                    if mode=="dock":self.tray_dock=item;item.Enabled=self.keep_orb
                    self.tray_menu.Items.Add(item)
                restore=lambda sender,event:self.select("full",sync=True)
                self.tray_handlers.append(restore);self.tray.DoubleClick += restore
                self.tray.ContextMenuStrip=self.tray_menu;self.tray.Visible=True
            except Exception:self.dispose()
        try:self._ui(install)
        except Exception:pass

    def dispose(self):
        for name in ("tray","tray_menu","tray_icon"):
            item=getattr(self,name,None)
            try:
                if item is not None:
                    if name=="tray":item.Visible=False
                    item.Dispose()
            except Exception:pass
            setattr(self,name,None)
        self.tray_handlers.clear();self.tray_dock=None
