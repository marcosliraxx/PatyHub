"""Mock the actual Windows HKCU Run API; never alter the test machine registry."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from patyhub.windows_startup import WindowsStartup, StartupError, STARTUP_NAME, RUN_PATH, APPROVED_PATH


class FakeRegistry:
    HKEY_CURRENT_USER="HKCU"
    REG_SZ=1
    REG_BINARY=3
    KEY_READ=0x20019
    KEY_SET_VALUE=2

    class Key:
        def __init__(self, path):self.path=path
        def __enter__(self):return self
        def __exit__(self,*args):return False

    def __init__(self):
        self.values={}
        self.writes=[]
        self.reads=[]
    def OpenKey(self,hive,path,z=0,access=0):
        assert hive==self.HKEY_CURRENT_USER and path in (RUN_PATH,APPROVED_PATH)
        self.reads.append((hive,path,access))
        return self.Key(path)
    def CreateKeyEx(self,hive,path,z=0,access=0):
        assert hive==self.HKEY_CURRENT_USER and path==RUN_PATH
        self.writes.append(("open",path))
        return self.Key(path)
    def QueryValueEx(self,key,name):
        assert name==STARTUP_NAME
        try:return self.values[(key.path,name)]
        except KeyError:raise FileNotFoundError()
    def SetValueEx(self,key,name,z,kind,value):
        assert key.path==RUN_PATH and name==STARTUP_NAME and kind==self.REG_SZ
        self.writes.append(("set",name,value))
        self.values[(key.path,name)]=(value,kind)
    def DeleteValue(self,key,name):
        assert key.path==RUN_PATH and name==STARTUP_NAME
        self.writes.append(("delete",name))
        del self.values[(key.path,name)]


class StartupTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="paty startup ")
        local=Path(self.temp.name)
        self.root=local/"Programs"/"PatyHubPremium"
        self.data=local/"PatyHubPremium"
        self.root.mkdir(parents=True);self.data.mkdir()
        (self.root/"app.py").write_text("# installed entry")
        self.registry=FakeRegistry()
        self.entry=(RUN_PATH,STARTUP_NAME)
        self.startup=WindowsStartup(self.root,self.data,registry=self.registry,windows=True,localappdata=local)
        self.runtime=self.prepare_runtime("runtime")

    def tearDown(self):
        self.temp.cleanup()

    def prepare_runtime(self,name):
        runtime=self.data/name
        runtime.mkdir();(runtime/"Scripts").mkdir()
        (runtime/"pyvenv.cfg").write_text("home = private")
        (runtime/"Scripts"/"pythonw.exe").write_text("trusted private launcher")
        (self.data/"runtime-current.txt").write_text(name)
        return runtime

    def test_fresh_opt_out_then_enable_disable(self):
        summary=self.startup.summary()
        self.assertFalse(summary["start_at_login"])
        self.assertTrue(summary["startup_available"])
        self.assertEqual(summary["startup_state"],"disabled")
        self.assertFalse(self.startup.repair_enabled())
        self.assertFalse(self.registry.writes)
        enabled=self.startup.set(True)
        command=self.registry.values[self.entry][0]
        self.assertTrue(enabled["start_at_login"])
        self.assertEqual(enabled["startup_state"],"enabled")
        self.assertEqual(command,subprocess.list2cmdline([str(self.runtime/"Scripts"/"pythonw.exe"),
            str(self.root/"app.py"),"--start-at-login","--no-browser"]))
        self.assertNotIn("--data-dir",command)
        self.assertFalse(self.startup.set(False)["start_at_login"])
        self.assertNotIn(self.entry,self.registry.values)
        writes=len(self.registry.writes)
        self.assertFalse(self.startup.repair_enabled())
        self.assertEqual(len(self.registry.writes),writes)

    def test_migrate_exact_legacy_owned_entry_across_runtime(self):
        legacy=subprocess.list2cmdline([str(self.runtime/"Scripts"/"pythonw.exe"),str(self.root/"app.py"),
                                        "--no-browser","--data-dir",str(self.data)])
        self.registry.values[self.entry]=(legacy,self.registry.REG_SZ)
        self.assertTrue(self.startup.summary()["start_at_login"])
        self.assertEqual(self.startup.summary()["startup_state"],"repair")
        newer=self.prepare_runtime("runtime-"+"a"*32)
        self.assertTrue(self.startup.repair_enabled())
        value=self.registry.values[self.entry][0]
        self.assertEqual(value,subprocess.list2cmdline([str(newer/"Scripts"/"pythonw.exe"),str(self.root/"app.py"),
                                                      "--start-at-login","--no-browser"]))
        self.assertEqual(self.startup.summary()["startup_state"],"enabled")

    def test_never_touch_foreign_or_wrong_profile_run_value(self):
        prefix=subprocess.list2cmdline([str(self.runtime/"Scripts"/"pythonw.exe"),str(self.root/"app.py"),
                                         "--start-at-login","--no-browser"])
        for value in ("calc.exe",prefix+" --browser",prefix.replace("app.py","other.py"),
                      subprocess.list2cmdline([str(self.runtime/"Scripts"/"pythonw.exe"),str(self.root/"app.py"),
                                             "--no-browser","--data-dir",str(self.data/"other")])):
            self.registry.values[self.entry]=(value,self.registry.REG_SZ)
            self.assertEqual(self.startup.summary()["startup_state"],"conflict")
            self.assertFalse(self.startup.repair_enabled())
            for enabled in (True,False):
                with self.assertRaises(StartupError):self.startup.set(enabled)
            self.assertEqual(self.registry.values[self.entry][0],value)
        self.registry.values[self.entry]=(prefix,2) # REG_EXPAND_SZ, not our REG_SZ
        with self.assertRaises(StartupError):self.startup.set(True)

    def test_respect_windows_startup_apps_disabled(self):
        self.startup.set(True)
        self.registry.values[(APPROVED_PATH,STARTUP_NAME)]=(b"\x03"+b"\0"*11,self.registry.REG_BINARY)
        result=self.startup.summary()
        self.assertEqual(result["startup_state"],"windows_disabled")
        self.assertIn("Windows bloqueou",result["startup_message"])
        self.assertNotIn(("set",STARTUP_NAME,b"\x02"),self.registry.writes)
        self.assertTrue(self.startup.repair_enabled())
        self.assertEqual(self.registry.values[(APPROVED_PATH,STARTUP_NAME)][0][0],3)

    def test_untrusted_root_and_runtime_marker_fail_closed(self):
        bad=WindowsStartup(self.root.parent,self.data,registry=self.registry,windows=True,localappdata=self.root.parents[1])
        self.assertFalse(bad.summary()["startup_available"])
        with self.assertRaises(StartupError):bad.set(True)
        (self.data/"runtime-current.txt").write_text("../outside")
        self.assertFalse(self.startup.summary()["startup_available"])
        with self.assertRaises(StartupError):self.startup.set(True)
        self.assertFalse(self.registry.writes)

    def test_non_windows_and_installer_entry(self):
        non=WindowsStartup(self.root,self.data,registry=self.registry,windows=False)
        self.assertFalse(non.summary()["startup_available"])
        self.assertFalse(non.set(False)["start_at_login"])
        with self.assertRaises(StartupError):non.set(True)
        self.assertFalse(self.registry.writes)
        module=Path(__file__).resolve().parents[1]/"patyhub"/"windows_startup.py"
        # Same real module entry the installer runs; non-Windows never edits.
        if sys.platform!="win32":
            self.assertEqual(subprocess.run([sys.executable,str(module),"--repair"]).returncode,0)
            self.assertNotEqual(subprocess.run([sys.executable,str(module),"--enable"]).returncode,0)

    def test_installer_and_ui_require_explicit_preference(self):
        root=Path(__file__).resolve().parents[1]
        ps=(root/"Instalador.ps1").read_text("utf-8-sig")
        self.assertIn("$startup.Checked=([bool]$startupBefore.Owned -or [bool]$script:freshStartup)",ps)
        self.assertIn("if((!$AutoInstall -or $script:freshStartup) -and $startupActionAvailable)",ps)
        self.assertIn("@($startupHelper,'--repair')",ps)
        self.assertLess(ps.index("if(!$accountReady)"),ps.index("$startupChoice=if($startupSelected)"))
        self.assertIn("RegistryValueKind]::String",ps)
        source=(root/"web"/"app.js").read_text()
        self.assertIn("windows-startup-toggle",source)
        self.assertIn('confirm("Iniciar PatyHub com o Windows?"',source)
        self.assertIn('{approve:true,start_at_login:enable}',source)
        self.assertIn("loadStartupPreference()",source)


if __name__=="__main__":unittest.main()
