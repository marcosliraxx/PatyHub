"""User-controlled lower-right Windows orb and compact Central window.

No new listener, Python JS bridge, arbitrary URL, microphone, or startup
registration. An independently painted WinForms shortcut coexists with the authenticated
WebView2 window. It never receives media, credentials, or work content.
The existing compact and dock presentation modes remain available.
"""
from __future__ import annotations

import time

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
        self.tray_dock=None
        self.orb=None
        self.orb_timer=None
        self.orb_tip=None
        self.orb_regions=[]
        self.orb_handlers=[]
        self.orb_enabled=True
        self.account_ready=False
        self.orb_frame=0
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
        # Detachment failed: use the existing compact surface, with a dark
        # native background and explicitly selected dark renderer. Do not hide.
        self.main_hidden=False
        self.diagnostic("ORB_COMPACTO_RESERVA")
        if not self._sync_renderer(form,"dock"):
            self._apply(form,"full",True);return
        self._apply(form,"dock",False,compact_fallback=True)

    def _hidden_lease_tick(self,form):
        # Chromium may throttle hidden-document timers. Request the same
        # bounded account lease check explicitly, without accessing any data.
        if not self.main_hidden:return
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
            self._update_orb(form)
            form.Close()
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
        form.FormBorderStyle=getattr(FormBorderStyle,"None") if mode=="dock" else FormBorderStyle.SizableToolWindow
        form.TopMost=True;form.ShowInTaskbar=mode!="dock"
        coords=corner_bounds((screen.X,screen.Y,screen.Width,screen.Height),dpi,mode)
        form.Bounds=Rectangle(*coords)
        if compact_fallback:
            from System.Drawing import Color
            form.BackColor=Color.FromArgb(8,26,43)
        self.mode=mode;self.keep_orb=True
        self._update_orb(form)

    def select(self,mode,sync=False):
        if mode not in ("dock","widget","full","exit"):return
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
        if self.exiting or not self.alive() or not self.keep_orb or not self.account_ready or self.mode=="dock":return True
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
                for title,mode in (("Abrir Central","full"),("Ocultar orb flutuante","toggle-orb"),("Fechar janela da Paty","exit")):
                    item=ToolStripMenuItem(title)
                    handler=lambda sender,event,m=mode:self.toggle_orb() if m=="toggle-orb" else self.select(m,sync=m!="exit")
                    self.tray_handlers.append(handler);item.Click += handler
                    if mode=="toggle-orb":self.tray_dock=item;item.Enabled=self.account_ready
                    self.tray_menu.Items.Add(item)
                restore=lambda sender,event:self.select("full",sync=True)
                self.tray_handlers.append(restore);self.tray.DoubleClick += restore
                self.tray.ContextMenuStrip=self.tray_menu;self.tray.Visible=True
            except Exception:self._dispose_tray()
        try:self._ui(install)
        except Exception:pass

    def account_loaded(self,verified):
        """Only the loaded authenticated Central shell qualifies. No secrets."""
        self.account_ready=verified is True
        if not self.account_ready:
            self.recovery();return
        if self.orb_enabled:self.keep_orb=True
        self._ui(self._update_orb)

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
                self.diagnostic("ORB_NATIVO_CRIACAO_FALHOU")
                self._dispose_orb()
                return
        if self.orb is not None and not self.orb.Visible:
            try:
                self._place_orb(form)
                self.orb.Show()
                self.diagnostic("ORB_NATIVO_VISIVEL")
            except Exception:
                self.diagnostic("ORB_NATIVO_EXIBICAO_FALHOU")
                self._dispose_orb()
                if self.main_hidden:self._apply(form,"full",True)
                return
            # Restore the original foreground window after first display.
            # The independent shortcut is not owned by the main form and
            # consequently stays displayed when the owner is minimized.
            try:
                from System.Windows.Forms import FormWindowState
                if form.WindowState!=FormWindowState.Minimized:form.Activate()
            except Exception:pass
            self.orb_timer.Start()

    def _place_orb(self,form):
        from System.Windows.Forms import Screen
        from System.Drawing import Rectangle
        area=Screen.FromControl(form).WorkingArea
        dpi=int(getattr(form,"DeviceDpi",96) or 96)
        x,y,w,h=corner_bounds((area.X,area.Y,area.Width,area.Height),dpi,"dock")
        # The separately painted shortcut is smaller than the old compact window.
        side=min(w,h,round(116*max(.75,min(4,dpi/96))))
        self.orb.Bounds=Rectangle(x+w-side,y+h-side,side,side)

    def _create_orb(self,form):
        import math
        from System.Drawing import Color,Point,Size,Pen,SolidBrush,Rectangle,Region
        from System.Drawing.Drawing2D import GraphicsPath,SmoothingMode
        from System.Windows.Forms import Form,Button,Timer,ToolTip,FormBorderStyle,FormStartPosition,FlatStyle,Cursors,AnchorStyles
        key=Color.FromArgb(255,0,255)
        dark=Color.FromArgb(9,24,42)
        orb=Form();self.orb=orb
        orb.Text="Atalho flutuante Paty"
        orb.FormBorderStyle=getattr(FormBorderStyle,"None")
        orb.StartPosition=FormStartPosition.Manual
        orb.ShowInTaskbar=False;orb.TopMost=True
        orb.BackColor=key;orb.TransparencyKey=key
        self._place_orb(form)
        size=max(16,min(orb.ClientSize.Width,orb.ClientSize.Height))
        main=Button();main.Text="";main.AccessibleName="Abrir assistente Paty"
        main.FlatStyle=FlatStyle.Flat;main.FlatAppearance.BorderSize=0
        main.BackColor=dark;main.Cursor=Cursors.Hand
        side=max(12,size-round(size*.13));main.Size=Size(side,side)
        main.Location=Point(0,size-side)
        path=GraphicsPath()
        try:path.AddEllipse(Rectangle(0,0,side,side));region=Region(path);main.Region=region;self.orb_regions.append(region)
        finally:path.Dispose()
        close=Button();close.AccessibleName="Ocultar orb flutuante"
        close.Text="×";close.ForeColor=Color.White;close.BackColor=dark
        close.FlatStyle=FlatStyle.Flat;close.FlatAppearance.BorderSize=0;close.Cursor=Cursors.Hand
        n=max(12,round(size*.23));close.Size=Size(n,n);close.Location=Point(size-n,0)
        close.Anchor=AnchorStyles.Top|AnchorStyles.Right
        orb.Controls.Add(main);orb.Controls.Add(close)
        tip=ToolTip();self.orb_tip=tip
        tip.SetToolTip(main,"Abrir a assistente Paty");tip.SetToolTip(close,"Ocultar atalho flutuante")
        def paint(sender,event):
            g=event.Graphics;g.SmoothingMode=SmoothingMode.AntiAlias
            w=min(main.ClientSize.Width,main.ClientSize.Height)
            if w<10:return
            # Independent decorative animation, never claims a listening or
            # processing state. Actual activity is shown inside Central.
            center=w/2;phase=self.orb_frame*.13
            for i in range(3):
                r=w*(.34+i*.053)
                alpha=int(80+60*(.5+.5*math.sin(phase-i*.8)))
                pen=Pen(Color.FromArgb(alpha,40,210,229),float(max(1,w*.017)))
                try:g.DrawEllipse(pen,float(center-r),float(center-r),float(2*r),float(2*r))
                finally:pen.Dispose()
            r=w*.22
            core=SolidBrush(Color.FromArgb(9,70,94))
            try:g.FillEllipse(core,float(center-r),float(center-r),float(r*2),float(r*2))
            finally:core.Dispose()
            for i in range(4):
                a=phase*.5+i*math.pi/2
                dot=SolidBrush(Color.FromArgb(210,102,238,247));dx=center+w*.1*math.cos(a);dy=center+w*.1*math.sin(a)
                try:g.FillEllipse(dot,float(dx-w*.026),float(dy-w*.026),float(w*.052),float(w*.052))
                finally:dot.Dispose()
        def open_main(sender,event):
            if self.account_ready:self.select("full",sync=True)
        def hide(sender,event):self.hide_orb()
        def tick(sender,event):
            if not self.account_ready or not self.alive():
                self._update_orb(form);return
            self._hidden_lease_tick(form)
            self.orb_frame=(self.orb_frame+1)%100000;main.Invalidate()
        def closing(sender,event):
            if not self.exiting:
                event.Cancel=True;self.hide_orb()
        timer=Timer();self.orb_timer=timer;timer.Interval=100
        main.Paint+=paint;main.Click+=open_main;close.Click+=hide;timer.Tick+=tick;orb.FormClosing+=closing
        self.orb_handlers.extend((paint,open_main,hide,tick,closing))

    def _dispose_orb(self):
        for name in ("orb_timer","orb_tip","orb"):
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

    def _dispose_tray(self):
        for name in ("tray","tray_menu","tray_icon"):
            item=getattr(self,name,None)
            try:
                if item is not None:
                    if name=="tray":item.Visible=False
                    item.Dispose()
            except Exception:pass
            setattr(self,name,None)
        self.tray_handlers.clear();self.tray_dock=None

    def dispose(self):
        self.exiting=True
        self._finish_suspend();self.lease_task=None
        self._dispose_orb();self._dispose_tray()
