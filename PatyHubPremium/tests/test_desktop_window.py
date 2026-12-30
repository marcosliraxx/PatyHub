"""Desktop shell safety, startup route and visual consistency (native UI requires Windows)."""
import json
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch, Mock
import app
from patyhub import desktop_window as desk

class DesktopWindowTests(unittest.TestCase):
    def test_approved_loopback_origin(self):
        for url in ('http://127.0.0.1:8766','http://127.0.0.1:1'):
            self.assertTrue(desk.valid_origin(url))
        for url in ('https://127.0.0.1:8766','http://localhost:8766','http://127.0.0.1:0','http://127.0.0.1:99999','http://127.0.0.1:8766/a'):
            self.assertFalse(desk.valid_origin(url))
        self.assertTrue(desk.same_origin('http://127.0.0.1:8766','http://127.0.0.1:8766/settings'))
        for url in ('http://127.0.0.1:8766@bad.example/','https://127.0.0.1:8766','http://127.0.0.1:8767','file:///x','https://bad.example'):
            self.assertFalse(desk.same_origin('http://127.0.0.1:8766',url))
    def test_record_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'running.json'
            self.assertIsNone(desk.read_record(tmp))
            value={'url':'http://127.0.0.1:8766','nonce':'a'*32}
            p.write_text(json.dumps(value))
            self.assertEqual(desk.read_record(tmp),value)
            p.write_text(json.dumps({**value,'url':'https://example.com'}))
            self.assertIsNone(desk.read_record(tmp))
    def test_only_exact_dedicated_child_identity(self):
        import ntpath
        root=r"C:\Users\test\AppData\Local\PatyHubPremium"
        app_path=r"C:\Users\test\AppData\Local\Programs\PatyHubPremium\app.py"
        launcher=root+r"\runtime\Scripts\pythonw.exe"
        base=r"C:\Users\test\AppData\Local\Programs\Python\Python314\pythonw.exe"
        argv=[launcher,app_path,"--desktop-window","--data-dir",root]
        self.assertTrue(desk._dedicated_child_identity(argv,base,app_path,root,[base]))
        self.assertTrue(desk._dedicated_child_identity(argv,launcher,app_path,root,[]))
        wrong_root=r"C:\Users\test\Desktop"
        for args in ([launcher,app_path,"--data-dir",root],
                     [launcher,app_path,"--desktop-window","--data-dir",wrong_root],
                     [launcher,r"C:\Other\app.py","--desktop-window","--data-dir",root],
                     [r"C:\Other\python.exe",app_path,"--desktop-window","--data-dir",root],
                     argv+["--browser"]):
            self.assertFalse(desk._dedicated_child_identity(args,base,app_path,root,[base]))
        self.assertFalse(desk._dedicated_child_identity(argv,r"C:\Other\pythonw.exe",app_path,root,[base]))
        self.assertFalse(desk._dedicated_child_identity(argv,r"C:\Windows\explorer.exe",app_path,root,[base]))
    def test_self_retirement_watchdog_bounded(self):
        window=Mock();finished=Mock()
        companion=Mock()
        finished.wait.return_value=False
        with patch.object(desk.os,"_exit") as stop,patch.object(desk,"_diagnostic"):
            desk._close_retired_window(window,finished,companion=companion)
        finished.wait.assert_called_once_with(5)
        stop.assert_called_once_with(0)
        finished.wait.return_value=True
        with patch.object(desk.os,"_exit") as stop:
            desk._close_retired_window(window,finished)
        stop.assert_not_called()
    def test_native_navigation_guard(self):
        class FakeEdge:
            def on_navigation_start(self,sender,args):self.loaded=True
            def load_url(self,url):self.new=url
        backend=types.SimpleNamespace(EdgeChrome=FakeEdge)
        desk._configure_navigation(backend,'http://127.0.0.1:8766')
        view=FakeEdge()
        def event(url,user=False):
            return types.SimpleNamespace(Uri=url,IsUserInitiated=user,Cancel=False,Handled=False)
        with patch.object(desk.webbrowser,'open') as browser:
            allowed=event('http://127.0.0.1:8766/settings')
            view.on_navigation_start(None,allowed)
            self.assertTrue(view.loaded)
            self.assertFalse(allowed.Cancel)
            for url in ('file:///x','javascript:alert(1)','https://other.example'):
                arg=event(url)
                view.on_navigation_start(None,arg)
                self.assertTrue(arg.Cancel)
            browser.assert_not_called()
            clicked=event('https://other.example',True)
            view.on_navigation_start(None,clicked)
            self.assertTrue(clicked.Cancel)
            browser.assert_called_once_with('https://other.example',new=2)
            new=event('http://127.0.0.1:8766/privacy',True)
            view.on_new_window_request(None,new)
            self.assertTrue(new.Handled)
            self.assertEqual(view.new,new.Uri)
    def test_windows_default_launch_and_explicit_browser(self):
        folder='C:/Users/test/AppData/Local/PatyHubPremium'
        with patch.object(app,'os',types.SimpleNamespace(name='nt')),patch.object(app.subprocess,'Popen') as popen,patch.object(app,'open_browser') as browser:
            app.launch_central('http://127.0.0.1:8766',folder)
            self.assertIn('--desktop-window',popen.call_args.args[0])
            self.assertEqual(popen.call_args.kwargs['cwd'],folder)
            browser.assert_not_called()
            app.launch_central('http://127.0.0.1:8766',folder,True)
            browser.assert_called_once_with('http://127.0.0.1:8766')
    def test_enterprise_theme(self):
        p=Path(app.ROOT)/'web'
        css=(p/'style.css').read_text()
        for color in ('#15364f','#007f98','#f4f6f8','#ffffff'):
            self.assertIn(color,css)
        self.assertIn('color-scheme:light',css)
        corporate, neural = css.split('/* PATY · neural console.',1)
        self.assertNotIn('gradient(',corporate)
        self.assertIn('gradient(',neural)
        self.assertIn('#shell[data-companion-mode=focus]',neural)
        self.assertIn('pywebview==6.2.1',(Path(app.ROOT)/'Instalador.ps1').read_text('utf-8-sig'))
        self.assertIn('color-scheme" content="light"',(p/'index.html').read_text())
