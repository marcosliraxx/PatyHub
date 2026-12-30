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
    """A compact but labeled shortcut inside the monitor work area.

    The close control belongs *inside* the window, not beyond its top/right
    edges when Windows applies DPI scaling.
    """
    x,y,w,h=(int(v) for v in work)
    if w<1 or h<1:raise ValueError("invalid monitor")
    scale=max(.75,min(4,int(dpi or 96)/96))
    margin=min(round(12*scale),max(0,(min(w,h)-1)//2))
    width=max(1,min(w-margin*2,round(120*scale)))
    height=max(1,min(h-margin*2,round(148*scale)))
    return x+w-width-margin,y+h-height-margin,width,height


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
        self.tray_dock=None
        self.orb=None
        self.orb_timer=None
        self.orb_tip=None
        self.orb_regions=[]
        self.orb_handlers=[]
        self.orb_enabled=True
        self.account_ready=False
        self.orb_frame=0
        self.orb_look="orb"
        self.orb_theme="teal"
        self.orb_assets={}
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
        self.orb.Bounds=Rectangle(*widget_bounds((area.X,area.Y,area.Width,area.Height),dpi))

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

    def _create_orb(self,form):
        from System.Drawing import Color,Point,Size,SolidBrush,Rectangle,Font,FontStyle,GraphicsUnit,ContentAlignment
        from System.Drawing.Drawing2D import SmoothingMode,InterpolationMode
        from System.Windows.Forms import Form,Button,Label,Timer,ToolTip,FormBorderStyle,FormStartPosition,FlatStyle,Cursors,AutoScaleMode
        key=Color.FromArgb(255,0,255)
        dark=Color.FromArgb(9,24,42)
        orb=Form();self.orb=orb
        orb.Text="Atalho flutuante Paty"
        orb.FormBorderStyle=getattr(FormBorderStyle,"None")
        orb.StartPosition=FormStartPosition.Manual
        orb.AutoScaleMode=getattr(AutoScaleMode,"None")
        orb.ShowInTaskbar=False;orb.TopMost=True
        orb.BackColor=key;orb.TransparencyKey=key
        self._place_orb(form)
        self._load_widget_assets()
        self._widget_palette()
        main=Button();main.Text="";main.AccessibleName="Abrir assistente Paty"
        main.FlatStyle=FlatStyle.Flat;main.FlatAppearance.BorderSize=0
        main.FlatAppearance.MouseOverBackColor=key;main.FlatAppearance.MouseDownBackColor=key
        main.UseVisualStyleBackColor=False;main.TabStop=False
        main.BackColor=key;main.Cursor=Cursors.Hand

        name=Label();name.Text="PATY";name.AccessibleName="Abrir assistente Paty"
        name.TextAlign=ContentAlignment.MiddleCenter;name.BackColor=key
        name.ForeColor=Color.FromArgb(*WIDGET_PALETTE[self.orb_theme]);name.Cursor=Cursors.Hand
        close=Button();close.AccessibleName="Ocultar atalho flutuante"
        close.Text="×";close.ForeColor=Color.White;close.BackColor=dark
        close.FlatStyle=FlatStyle.Flat;close.FlatAppearance.BorderSize=0;close.Cursor=Cursors.Hand
        close.UseVisualStyleBackColor=False;close.TabStop=False
        orb.Controls.Add(main);orb.Controls.Add(name);orb.Controls.Add(close)
        close.BringToFront()
        tip=ToolTip();self.orb_tip=tip
        tip.SetToolTip(main,"Abrir a assistente Paty");tip.SetToolTip(name,"Abrir a assistente Paty");tip.SetToolTip(close,"Ocultar atalho flutuante")

        def layout(*args):
            w=max(1,int(orb.ClientSize.Width));h=max(1,int(orb.ClientSize.Height))
            # Place controls entirely inside the *client* rectangle, before
            # painting. Never assume the rectangle equals an unscaled frame.
            n=max(1,min(w,h,round(min(w,h)*.20)))
            footer=max(1,min(h,round(w*.23)))
            side=max(1,min(w,max(1,h-n-footer)))
            main.Bounds=Rectangle(max(0,(w-side)//2),n,side,side)
            name.Bounds=Rectangle(0,max(0,h-footer),w,footer)
            close.Bounds=Rectangle(max(0,w-n),0,n,n)
            name.Font=Font("Segoe UI",float(max(7,footer*.64)),FontStyle.Bold,GraphicsUnit.Pixel)
            close.Font=Font("Segoe UI",float(max(9,n*.71)),FontStyle.Bold,GraphicsUnit.Pixel)
        layout()
        orb.SizeChanged+=layout;self.orb_handlers.append(layout)

        def paint(sender,event):
            g=event.Graphics;g.Clear(key)
            g.SmoothingMode=SmoothingMode.AntiAlias
            g.InterpolationMode=InterpolationMode.NearestNeighbor
            w=min(int(main.ClientSize.Width),int(main.ClientSize.Height))
            if w<6:return
            image=self.orb_assets.get(self.orb_look)
            if image is None:image=self.orb_assets.get("orb")
            if image is not None:
                i=self.orb_frame%WIDGET_ATLAS_FRAMES
                sx=(i%WIDGET_ATLAS_COLUMNS)*WIDGET_ATLAS_SIZE
                sy=(i//WIDGET_ATLAS_COLUMNS)*WIDGET_ATLAS_SIZE
                dest=Rectangle(0,0,w,w)
                if self.orb_attrs is None:
                    g.DrawImage(image,dest,Rectangle(sx,sy,WIDGET_ATLAS_SIZE,WIDGET_ATLAS_SIZE),GraphicsUnit.Pixel)
                else:
                    try:g.DrawImage(image,dest,sx,sy,WIDGET_ATLAS_SIZE,WIDGET_ATLAS_SIZE,GraphicsUnit.Pixel,self.orb_attrs)
                    except Exception:g.DrawImage(image,dest,Rectangle(sx,sy,WIDGET_ATLAS_SIZE,WIDGET_ATLAS_SIZE),GraphicsUnit.Pixel)
                return
            # Safe lightweight fallback if a release asset is unavailable.
            # A rotating organic cloud, not the former concentric-ring icon.
            t=self.orb_frame*.1;center=w/2;radius=w*.37
            rgb=WIDGET_PALETTE[self.orb_theme]
            for i in range(450):
                y=1-2*(i+.5)/450;r=math.sqrt(max(0,1-y*y));a=i*2.3999632297+t*.33
                x,z=r*math.cos(a),r*math.sin(a)
                k=1+.12*math.sin(x*5+y*4+z*2+t)+.08*math.cos(z*6-t*1.7)
                d=.72+.25*(z+1)/2
                px=center+x*radius*k*d;py=center+y*radius*k*d
                bright=.30+.65*(z+1)/2
                brush=SolidBrush(Color.FromArgb(*(max(1,int(c*bright)) for c in rgb)))
                try:g.FillEllipse(brush,float(px),float(py),float(max(1,w*.014)),float(max(1,w*.014)))
                finally:brush.Dispose()

        def open_main(sender,event):
            if self.account_ready:self.select("full",sync=True)
        def hide(sender,event):self.hide_orb()
        def tick(sender,event):
            if not self.account_ready or not self.alive():
                self._update_orb(form);return
            self._hidden_lease_tick(form)
            if self._appearance_tick(form):
                self._widget_palette()
                name.ForeColor=Color.FromArgb(*WIDGET_PALETTE[self.orb_theme])
            self.orb_frame=(self.orb_frame+1)%100000;main.Invalidate()

        def closing(sender,event):
            if not self.exiting:
                event.Cancel=True;self.hide_orb()
        timer=Timer();self.orb_timer=timer;timer.Interval=100
        main.Paint+=paint;main.Click+=open_main;name.Click+=open_main;close.Click+=hide;timer.Tick+=tick;orb.FormClosing+=closing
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
        for image in self.orb_assets.values():
            try:image.Dispose()
            except Exception:pass
        self.orb_assets.clear()
        if self.orb_attrs is not None:
            try:self.orb_attrs.Dispose()
            except Exception:pass
        self.orb_attrs=None;self.appearance_task=None;self.appearance_next=0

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

    def retire(self):
        """Release independent WinForms elements before the main UI closes."""
        self.exiting=True;self.keep_orb=False
        self._ui(lambda _form:self.dispose())

    def dispose(self):
        self.exiting=True
        self._finish_suspend();self.lease_task=None
        self._dispose_orb();self._dispose_tray()
