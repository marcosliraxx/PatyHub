"""Static safety checks; no registry, PowerShell, or deletion is executed on CI."""
import base64
import pathlib
import re
import tempfile
import sqlite3
import json
import subprocess
import sys
import unittest

SOURCE=pathlib.Path(__file__).resolve().parents[1]/"Instalador.ps1"


class TestUninstallContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw=SOURCE.read_bytes()
        cls.text=cls.raw.decode("utf-8-sig").replace("\r\n","\n")
        cls.uninstall=cls.text.split("# Startup failures (before the form appears)",1)[0]

    def test_install_source_preserves_bom_and_crlf(self):
        self.assertTrue(self.raw.startswith(b'\xef\xbb\xbf'))
        self.assertNotIn(b"\n",self.raw.replace(b"\r\n",b""))

    def test_early_dispatch_and_registry(self):
        self.assertIn("[switch]$RegisterUninstall",[line for line in self.text.splitlines() if line.startswith("param(")][0])
        self.assertIn("HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\PatyHubPremium",self.uninstall)
        self.assertIn("UninstallString=",self.uninstall)
        self.assertIn("'-RegisterUninstall'",self.text.split("# Startup failures")[1])
        self.assertIn("else{Invoke-PatyHubUninstall -DryRun:$UninstallDryRun}",self.uninstall)

    def test_no_recursive_deletes_or_process_killing(self):
        executable="\n".join(line for line in self.uninstall.splitlines() if not line.lstrip().startswith("#"))
        self.assertNotRegex(executable,r"(?i)Remove-Item[^\n]*-Recurse")
        self.assertNotRegex(executable,r"(?i)Stop-Process|taskkill|\.Kill\(")
        self.assertNotRegex(executable,r"\[IO\.Directory\]::Delete\([^\n]*,\s*\$true")
        self.assertIn("[IO.Directory]::Delete($dir,$false)",executable)
        self.assertIn("$handle.Lock(0,1)",executable)
        self.assertIn("Acquire-IdlePatyProfile",executable)
        self.assertIn("'stop.request'",executable)

    def test_dryrun_before_confirmation_and_stop(self):
        body=self.uninstall.split("function Invoke-PatyHubUninstall",1)[1]
        dry=body.index("if($DryRun){$plan | ConvertTo-Json -Depth 3;return}")
        self.assertLess(dry,body.index("MessageBox]::Show"))
        self.assertLess(dry,body.index("Acquire-IdlePatyProfile"))

    def test_owned_unmodified_and_paths(self):
        self.assertIn("Get-OwnedRelativePath",self.uninstall)
        self.assertIn("Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -eq $file.sha256",self.uninstall)
        self.assertIn("[IO.FileAttributes]::ReparsePoint",self.uninstall)
        self.assertIn("^runtime(?:-[a-fA-F0-9]{32})?$",self.uninstall)
        self.assertIn("'pyvenv.cfg'",self.uninstall)
        self.assertIn("Get-RegisteredRuntime",self.uninstall)
        self.assertIn("if(!$record -or $record.version -ne $version)",self.uninstall)

    def test_readonly_workspace_probe(self):
        # Test the actual embedded Python expression. No native uninstall,
        # registry edits, file deletion, or real user database is exercised.
        encoded=re.search(r"b64decode\('([A-Za-z0-9+/=]+)'\)",self.uninstall).group(1)
        code=base64.b64decode(encoded).decode("utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            db=root/"test.sqlite3";rt=root/"runtime";rt.mkdir()
            with sqlite3.connect(db) as conn:
                conn.execute("CREATE TABLE records(kind TEXT,doc TEXT)")
                conn.execute("INSERT INTO records VALUES('mission',?)",(json.dumps({"workspace":str(root/"outside")}),))
            def run():
                return subprocess.check_output([sys.executable,"-I","-c",code,str(db),str(rt)],text=True).strip()
            self.assertEqual(run(),"safe")
            with sqlite3.connect(db) as conn:
                conn.execute("INSERT INTO records VALUES('mission',?)",(json.dumps({"workspace":str(rt/"projects")}),))
            self.assertEqual(run(),"preserve")


if __name__=="__main__":unittest.main()
