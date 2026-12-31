"""Companion presentation contract; native WinForms smoke requires Windows."""
import os
import sys
from pathlib import Path
import subprocess
import shutil
import types
import unittest
from unittest.mock import Mock, patch
from patyhub.desktop_companion.compact import corner_bounds, CompanionWindow, widget_bounds, widget_appearance, widget_hue_matrix, widget_layout, widget_hit
from patyhub import desktop_window

ROOT=Path(__file__).resolve().parents[1]

DOM_FIXTURE = 'const fs=require("fs"),vm=require("vm"),assert=require("assert");\nconst {parseHTML}=require("linkedom");\nconst {window,document}=parseHTML(fs.readFileSync("web/index.html","utf8"));\nconst delay=()=>new Promise(r=>setImmediate(r));\nlet native=[],voice=0,vision=0,stops=0,voiceState=null,visionState={active:false};\nwindow.pywebview={}; window.open=(route)=>native.push(route);\nwindow.PatyVision={open(){vision++},stop(){stops++},status:()=>visionState};\nwindow.PatyLocalVoice={startConversation(){voice++},busy:()=>false,stop(){stops++},state:()=>voiceState};\nwindow.PatyHubWorkspace={initial:"chat",quickLinks:()=>[],isPage:()=>false,deactivate:()=>{}};\nwindow.patyAutonomy={deactivate:()=>{}};\nconst storage={getItem:()=>null,setItem:()=>{}};\nconst context=vm.createContext({window,document,console,localStorage:storage,navigator:{},location:{search:"",pathname:"/",replace:x=>native.push(x)},history:{},AbortController,URLSearchParams,\nsetTimeout:()=>0,clearTimeout:()=>{},setInterval:()=>0,clearInterval:()=>{},fetch:async(path,opts)=>{\n let data={ok:true};\n if(path==="/api/state")data={ok:true,agents:[],providers:[],catalogue:[],missions:[],chats:[],settings:{},platform:{},assistant_profile:{}};\n if(path==="/api/hosted-mobile/settings")data={ok:true,licensed:true,account_verified:true,enabled:true,connected:true,account:{id:123,name:"Teste"}};\n return {ok:true,status:200,json:async()=>data};\n}});\nfor(const name of ["web/avatar_stage.js","web/app.js"])vm.runInContext(fs.readFileSync(name,"utf8"),context,{filename:name});\nconst q=s=>document.querySelector(s),click=async action=>{\n const el=q(\'[data-action="\'+action+\'"]\');assert(el,action+" missing");\n el.dispatchEvent(new window.Event("click",{bubbles:true,cancelable:true}));await delay();\n};\n(async()=>{\n await delay();await delay();\n assert(q("#chatInput"),"normal composer");\n const shell=q("#shell"),dock=q("#companionDock");\n assert.equal(shell.dataset.companionMode,"focus");\n assert(!q(".focus-system-details"));assert(q(".neural-orb-wrap"));assert(dock.hidden);assert.equal(voice+vision+native.length,0);\n q("#chatInput").value="rascunho";q("#chatInput").dispatchEvent(new window.Event("input",{bubbles:true}));\n q("#assistantSettings").dispatchEvent(new window.Event("click",{bubbles:true,cancelable:true}));await delay();\n q(\'#headerNavigationMenu [data-page="control"]\').dispatchEvent(new window.Event("click",{bubbles:true,cancelable:true}));await delay();\n assert(q("#assistantDrawer").hidden);assert(q("#content").textContent.includes("COMPANHEIRA"));assert.equal(shell.dataset.companionMode,"focus");\n q(\'#navigation [data-page="chat"]\').dispatchEvent(new window.Event("click",{bubbles:true,cancelable:true}));await delay();\n assert(q("#assistantDrawer").hidden);\n assert.equal(shell.dataset.companionMode,"focus");assert.equal(q("#chatInput").value,"rascunho");\n assert.equal(document.querySelectorAll("#chatInput").length,1);\n await click("companion-vision");await click("companion-local-conversation");\n assert.equal(voice,1);assert.equal(vision,1);\n voiceState="recording";window.PatyCompanion.sync();\n assert.equal(q(\'[data-paty-orb]\').dataset.state,"listening");\n voiceState=null;visionState={active:true,analyzing:true};window.PatyCompanion.sync();\n \n visionState={active:false};window.PatyCompanion.sync();\n await click("companion-dock");\n assert.equal(shell.dataset.companionMode,"dock");assert.equal(native.at(-1),"/?paty_companion=dock");\n assert(!dock.hidden);assert(stops>=2);\n await click("companion-expand");\n assert.equal(shell.dataset.companionMode,"focus");assert.equal(native.at(-1),"/?paty_companion=full");\n await click("companion-widget");assert.equal(shell.dataset.companionMode,"widget");assert.equal(native.at(-1),"/?paty_companion=widget");\n assert.equal(q("#chatInput").value,"rascunho");\n window.PatyCompanion.nativeSelect("dock");\n assert.equal(shell.dataset.companionMode,"dock");assert(!dock.hidden);\n await click("companion-exit");assert.equal(native.at(-1),"/?paty_companion=exit");\n vm.runInContext("lockAccountShell()",context);assert(shell.hidden);assert.equal(native.at(-1),"/access");\n console.log("Companion real DOM navigation, status, explicit capture, draft and account lock passed.");\n})().catch(e=>{console.error(e);process.exitCode=1});\n'

class CompanionTests(unittest.TestCase):
    def test_corner_bounds(self):
        self.assertEqual(corner_bounds((0,0,1920,1040),96,"dock"),(1744,856,164,172))
        self.assertEqual(corner_bounds((-1920,-100,1920,1040),144,"dock"),(-264,664,246,258))
        for mode in ("dock","widget"):
            x,y,w,h=corner_bounds((-50,-20,300,150),192,mode)
            self.assertGreaterEqual(x,-50);self.assertGreaterEqual(y,-20)
            self.assertLessEqual(x+w,250); self.assertLessEqual(y+h,130)
        with self.assertRaises(ValueError):corner_bounds((0,0,100,100),96,"bad")
    def test_widget_bounds_appearance_atlas(self):
        self.assertEqual(widget_bounds((0,0,1920,1040),96),(1788,908,120,120))
        for dpi in (72,96,144,192,384):
            for screen in ((-1920,-100,1920,1040),(0,0,120,80),(0,0,1,1)):
                x,y,w,h=widget_bounds(screen,dpi)
                self.assertGreaterEqual(x,screen[0]);self.assertGreaterEqual(y,screen[1])
                self.assertLessEqual(x+w,screen[0]+screen[2]);self.assertLessEqual(y+h,screen[1]+screen[3])
        self.assertEqual(widget_appearance('["humanoid","violet"]'),("humanoid","violet"))
        for data in ('null','{}','["alien","teal"]','["orb","bad"]','["orb","teal",1]',None):
            self.assertIsNone(widget_appearance(data))
        identity=widget_hue_matrix("teal")
        for i in range(3):
            for j in range(3):self.assertAlmostEqual(identity[i][j],1.0 if i==j else 0.0)
        # Native atlases have a fixed 8×6 grid of 128-pixel frames and
        # explicit PNG alpha; no runtime download is needed.
        for name in ("orb","humanoid"):
            asset=(ROOT/"web"/"paty-widget"/(name+"-atlas.png")).read_bytes()
            self.assertEqual(asset[:8],b"\x89PNG\r\n\x1a\n")
            self.assertEqual(int.from_bytes(asset[16:20],"big"),1024)
            self.assertEqual(int.from_bytes(asset[20:24],"big"),768)
            self.assertIn(b"tRNS",asset)
    def test_widget_single_canvas_no_close_mark(self):
        # Four-monitor arrangement with staggered/negative work areas and
        # different scaling factors; coordinates stay inside each work area.
        screens=((-2560,-360,2560,1400),(0,0,1920,1040),
                 (1920,-200,1920,1040),(3840,160,2560,1400))
        for dpi in (72,96,120,144,192,384):
            for sx,sy,sw,sh in screens:
                x,y,w,h=widget_bounds((sx,sy,sw,sh),dpi)
                self.assertGreaterEqual(x,sx)
                self.assertGreaterEqual(y,sy)
                self.assertLess(x+w,sx+sw)
                self.assertLess(y+h,sy+sh)
                layout=widget_layout(w,h)
                self.assertEqual(set(layout),{"art"})
                for name,(rx,ry,rw,rh) in layout.items():
                    self.assertGreaterEqual(rx,0);self.assertGreaterEqual(ry,0)
                    self.assertLessEqual(rx+rw,w);self.assertLessEqual(ry+rh,h)
                    self.assertEqual(widget_hit(layout,rx+rw//2,ry+rh//2),"open")
                self.assertIsNone(widget_hit(layout,w-1,0))
        with self.assertRaises(ValueError):widget_layout(10,20)
        # Direct per-pixel compositing uses a genuine transparent canvas,
        # no transparency-key controls or RGB subpixel text raster.
        source=(ROOT/"patyhub/desktop_companion/compact.py").read_text()
        self.assertIn("UpdateLayeredWindow",source)
        self.assertIn("Format32bppPArgb",source)
        self.assertNotIn('g.DrawString("PATY"',source)
        self.assertNotIn("orb.TransparencyKey=",source)
        self.assertNotIn('close.Text=',source)

    def test_atlas_alpha_zero_on_every_frame_border(self):
        # The PNG palette's exact alpha values matter: the old orb atlas
        # had dark-green but almost opaque border pixels and looked square.
        # Decode indexed PNG rows in stdlib, including filter predictors.
        import struct,zlib
        for name in ("orb","humanoid"):
            data=(ROOT/"web/paty-widget"/(name+"-atlas.png")).read_bytes()
            pos=8; chunks={}; encoded=bytearray()
            while pos<len(data):
                length=int.from_bytes(data[pos:pos+4],"big")
                kind=data[pos+4:pos+8];body=data[pos+8:pos+8+length];pos+=12+length
                if kind==b"IDAT":encoded.extend(body)
                else:chunks[kind]=body
            w,h,depth,color,*_=struct.unpack(">IIBBBBB",chunks[b"IHDR"])
            self.assertEqual((w,h,depth,color),(1024,768,8,3))
            trns=chunks[b"tRNS"]
            alpha=list(trns)+[255]*(256-len(trns))
            raw=zlib.decompress(encoded)
            self.assertEqual(len(raw),h*(w+1))
            prev=[0]*w;opaque=0
            for y in range(h):
                off=y*(w+1);kind=raw[off];row=list(raw[off+1:off+w+1])
                self.assertIn(kind,(0,1,2,3,4))
                for x in range(w):
                    a=row[x-1] if x else 0;b=prev[x];c=prev[x-1] if x else 0
                    if kind==1:pred=a
                    elif kind==2:pred=b
                    elif kind==3:pred=(a+b)//2
                    elif kind==4:
                        p=a+b-c;pa,pb,pc=abs(p-a),abs(p-b),abs(p-c)
                        pred=a if pa<=pb and pa<=pc else b if pb<=pc else c
                    else:pred=0
                    row[x]=(row[x]+pred)&255
                    if x%128 in (0,1,126,127) or y%128 in (0,1,126,127):
                        self.assertEqual(alpha[row[x]],0,(name,x,y))
                    elif alpha[row[x]]>0:opaque+=1
                prev=row
            self.assertGreater(opaque,0)

    def test_native_appearance_poll_is_bounded(self):
        form=Mock(InvokeRequired=False)
        c=CompanionWindow(types.SimpleNamespace(native=form),"icon.ico",lambda:True)
        c.account_ready=True
        task=types.SimpleNamespace(IsCompleted=False,IsFaulted=False,IsCanceled=False,Result='["humanoid","amber"]')
        form.webview.CoreWebView2.ExecuteScriptAsync.return_value=task
        self.assertFalse(c._appearance_tick(form))
        self.assertIn("dataset.patyLook",form.webview.CoreWebView2.ExecuteScriptAsync.call_args.args[0])
        self.assertFalse(c._appearance_tick(form))
        task.IsCompleted=True
        self.assertTrue(c._appearance_tick(form))
        self.assertEqual((c.orb_look,c.orb_theme),("humanoid","amber"))
    def test_native_user_gesture(self):
        class Edge:
            def on_navigation_start(self,sender,args):self.original=args.Uri
            def load_url(self,url):self.loaded=url
        mode=Mock(); recovery=Mock()
        desktop_window._configure_navigation(types.SimpleNamespace(EdgeChrome=Edge),"http://127.0.0.1:8766",mode,recovery)
        view=Edge()
        def nav(url,user=True):
            return types.SimpleNamespace(Uri=url,IsUserInitiated=user,Cancel=False,Handled=False)
        base="http://127.0.0.1:8766"
        for value in ("dock","widget","full","exit","minimize","maximize","close"):
            args=nav(base+"/?paty_companion="+value)
            view.on_new_window_request(None,args)
            self.assertTrue(args.Handled)
            mode.assert_called_with(value)
        mode.reset_mock()
        for value in ("dock","minimize","maximize","close"):
            view.on_new_window_request(None,nav(base+"/?paty_companion="+value,False))
        mode.assert_not_called()
        for route in ("/?paty_companion=dock&other=1","/foo?paty_companion=dock",
                      "/?paty_companion=minimize&other=1","/?paty_companion=maximize&x=true",
                      "/?paty_companion=close&other=1","/foo?paty_companion=close"):
            view.on_new_window_request(None,nav(base+route))
            self.assertEqual(view.loaded,base+route)
            mode.assert_not_called()
        view.on_navigation_start(None,nav(base+"/access"))
        recovery.assert_called_once()
    def test_frameless_native_window_buttons(self):
        form=Mock(InvokeRequired=False,WindowState="Normal")
        c=CompanionWindow(types.SimpleNamespace(native=form),"icon.ico",lambda:True)
        c.account_ready=True;c.keep_orb=True
        c._update_orb=Mock()
        states=types.SimpleNamespace(Normal="Normal",Minimized="Minimized",Maximized="Maximized")
        work=object();screen=types.SimpleNamespace(FromControl=lambda f:types.SimpleNamespace(WorkingArea=work))
        forms=types.SimpleNamespace(FormBorderStyle=object(),FormWindowState=states,Screen=screen)
        drawing=types.SimpleNamespace(Rectangle=object(),Size=object())
        with patch.dict(sys.modules,{"System.Windows.Forms":forms,"System.Drawing":drawing}):
            c.select("minimize")
            self.assertEqual(form.WindowState,"Minimized")
            c.select("maximize")
            self.assertEqual(form.WindowState,"Maximized")
            self.assertTrue(any('nativeWindowState("maximized")' in call.args[0] for call in form.webview.CoreWebView2.ExecuteScriptAsync.call_args_list))
            self.assertIs(form.MaximizedBounds,work)
            c.select("maximize")
            self.assertEqual(form.WindowState,"Normal")
            self.assertTrue(any('nativeWindowState("normal")' in call.args[0] for call in form.webview.CoreWebView2.ExecuteScriptAsync.call_args_list))
            c.select("close")
            form.Close.assert_called_once()
            self.assertFalse(c.exiting)
            self.assertTrue(c.keep_orb)
            c.select("unexpected");form.Close.assert_called_once()
            c.select("exit")
            self.assertTrue(c.exiting)
            self.assertFalse(c.keep_orb)
            self.assertEqual(form.Close.call_count,2)
        source=(ROOT/"patyhub/desktop_window.py").read_text()
        self.assertIn("frameless=True,easy_drag=False",source)
        self.assertIn('"DRAG_REGION_SELECTOR":".pywebview-drag-region"',source)
        self.assertIn('"DRAG_REGION_DIRECT_TARGET_ONLY":True',source)
        self.assertIn("js_api=None",source)

    def test_close_behavior_and_recovery(self):
        c=CompanionWindow(None,"icon.ico",lambda:True)
        self.assertTrue(c.closing());self.assertTrue(c.exiting)
        # A closed native form is disposed and not reused; a new one can dock.
        c=CompanionWindow(None,"icon.ico",lambda:True)
        c.select=Mock()
        c.keep_orb=True;c.account_ready=True
        self.assertFalse(c.closing());c.select.assert_called_once_with("dock",sync=True)
        c.mode="dock";c.recovery();self.assertFalse(c.keep_orb);c.select.assert_called_with("full",sync=False)
        c.exiting=True;self.assertTrue(c.closing())
    def test_detached_orb_independent_of_main_geometry(self):
        form=Mock(InvokeRequired=False)
        c=CompanionWindow(types.SimpleNamespace(native=form),"icon.ico",lambda:True)
        orb=Mock(Visible=False);timer=Mock()
        orb.Show.side_effect=lambda:setattr(orb,"Visible",True)
        orb.Hide.side_effect=lambda:setattr(orb,"Visible",False)
        c._place_orb=Mock()
        def create(_):c.orb=orb;c.orb_timer=timer
        c._create_orb=Mock(side_effect=create)
        c.account_loaded(False)
        c._create_orb.assert_not_called()
        c.account_loaded(True)
        self.assertTrue(orb.Visible);self.assertEqual(c.mode,"full");self.assertTrue(c.keep_orb)
        timer.Start.assert_called_once()
        form.Close.assert_not_called()
        c.hide_orb();self.assertFalse(orb.Visible);self.assertFalse(c.keep_orb)
        c.toggle_orb();self.assertTrue(orb.Visible);self.assertTrue(c.keep_orb)
        c.mode="dock";c._update_orb(form);self.assertFalse(orb.Visible)
        c.mode="full";c._update_orb(form);self.assertTrue(orb.Visible)
        c.recovery();self.assertFalse(orb.Visible);self.assertFalse(c.account_ready)
        c.toggle_orb();self.assertFalse(orb.Visible)
    def test_detached_suspend_receipt_hide_reveal_and_failed_lease(self):
        class Hook:
            def __iadd__(self,fn):self.fn=fn;return self
        class Timer:
            def __init__(self):self.Tick=Hook();self.stopped=False;self.disposed=False
            def Start(self):pass
            def Stop(self):self.stopped=True
            def Dispose(self):self.disposed=True
        form=Mock(InvokeRequired=False,WindowState="Normal")
        native=types.SimpleNamespace(native=form)
        c=CompanionWindow(native,"icon.ico",lambda:True)
        c.account_ready=True;c.keep_orb=True
        c.orb=Mock(Visible=True);c.orb_timer=Mock()
        c._update_orb=Mock()
        form.webview.CoreWebView2.ExecuteScriptAsync.return_value=types.SimpleNamespace(IsCompleted=False,IsFaulted=False,IsCanceled=False,Result="true")
        forms=types.SimpleNamespace(Timer=Timer,FormBorderStyle=object(),FormWindowState=types.SimpleNamespace(Normal="Normal",Minimized="Minimized",Maximized="Maximized"),Screen=object())
        drawing=types.SimpleNamespace(Rectangle=object(),Size=object())
        with patch.dict(sys.modules,{"System.Windows.Forms":forms,"System.Drawing":drawing}):
            self.assertFalse(c.closing())
            receipt=c.suspend_timer;form.Hide.assert_not_called()
            receipt.Tick.fn(None,None);form.Hide.assert_not_called()
            form.webview.CoreWebView2.ExecuteScriptAsync.return_value.IsCompleted=True
            receipt.Tick.fn(None,None)
            form.Hide.assert_called_once();self.assertTrue(c.main_hidden)
            self.assertTrue(receipt.disposed)
            self.assertIsNone(c.saved);self.assertEqual(c.mode,"full")
            c.select("full",sync=True)
            form.Show.assert_called_once();form.Activate.assert_called_once()
            self.assertFalse(c.main_hidden)
            self.assertTrue(any('nativeSelect("focus")' in call.args[0] for call in form.webview.CoreWebView2.ExecuteScriptAsync.call_args_list))
            c.select("dock");c.suspend_timer.Tick.fn(None,None)
            self.assertTrue(c.main_hidden)
            # Hidden native timer invokes existing authenticated lease checker.
            c._hidden_lease_tick(form)
            self.assertIn("checkAccountLease",form.webview.CoreWebView2.ExecuteScriptAsync.call_args.args[0])
            c.lease_task.Result="false";c._hidden_lease_tick(form)
            self.assertFalse(c.account_ready);self.assertFalse(c.main_hidden)
            self.assertEqual(form.Show.call_count,2)
            c.dispose();self.assertIsNone(c.orb);self.assertIsNone(c.orb_timer)
    def test_failure_preserves_window_without_opaque_fallback(self):
        form=Mock(InvokeRequired=False)
        c=CompanionWindow(types.SimpleNamespace(native=form),"icon.ico",lambda:True)
        c.account_ready=True;c.keep_orb=True
        c._update_orb=Mock();c._sync_renderer=Mock(return_value=True);c._apply=Mock()
        c._hide_or_fallback(form)
        form.Hide.assert_not_called()
        c._apply.assert_called_once_with(form,"full",True)
        self.assertFalse(c.orb_enabled);self.assertFalse(c.keep_orb)
        c._apply.reset_mock();c._sync_renderer.return_value=False
        c.orb_enabled=True;c.keep_orb=True
        c._hide_or_fallback(form)
        c._apply.assert_called_once_with(form,"full",True)
        c._apply.reset_mock();c.main_hidden=True;c.hide_orb()
        c._apply.assert_called_once_with(form,"full",True)
    def test_actual_dom(self):
        node=shutil.which("node")
        if not node:self.skipTest("Node unavailable")
        if subprocess.run([node,"-e","require.resolve('linkedom')"],capture_output=True).returncode:self.skipTest("Linkedom unavailable")
        result=subprocess.run([node,"-e",DOM_FIXTURE],cwd=ROOT,capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
