"""Installer probe contract checks (native PowerShell/Windows not available)."""
import os,re,sys,subprocess,tempfile,unittest,venv
from pathlib import Path
SCRIPT=Path(__file__).resolve().parents[1]/"Instalador.ps1"
class InstallerReuseTests(unittest.TestCase):
 def test_reuse_before_network_and_dependency_gates(self):
  text=SCRIPT.read_text(encoding="utf-8-sig")
  start=text.index("$existing=Find-ExistingRuntime")
  base=text.index("$python=Find-Python",start)
  download=text.index("Invoke-WebRequest -UseBasicParsing -Uri ('https://www.python.org",base)
  self.assertLess(start,base);self.assertLess(base,download)
  self.assertIn("if(!$venv -and !$python)",text[base:download])
  self.assertIn("if(!$venv){",text[download:])
  self.assertIn("runtime-current.txt",text)
  self.assertIn("if(!$package){",text)
  self.assertIn("if(!$chromium){",text)
  self.assertIn("if(!$automation){",text)
  self.assertIn("$process.Kill()",text)
  self.assertIn("$exitCode=[int]$process.ExitCode",text)
  self.assertIn("$info.UseShellExecute=$false",text)
  self.assertIn("$ollama.Checked=!(Test-Path -LiteralPath $script:ollamaOptOut)",text)
  self.assertIn("ollama-auto.disabled",text)
  self.assertIn("$python=Find-Python",text[text.index("$installResult=Invoke-Native"):])
  self.assertIn("PrependPath=0",text)
 def test_exact_probe_program_with_space_and_unicode_path(self):
  text=SCRIPT.read_text(encoding="utf-8-sig")
  code=re.search(r"\$probe=Invoke-PythonProbe \$exe '([^']+)'",text).group(1)
  with tempfile.TemporaryDirectory(prefix="PatyHub espaço ") as tmp:
   root=Path(tmp)/"runtime"
   venv.EnvBuilder(with_pip=False).create(root)
   exe=root/("Scripts/python.exe" if os.name=="nt" else "bin/python")
   r=subprocess.run([str(exe),"-I","-X","utf8","-c",code],capture_output=True,timeout=10,text=True,encoding="utf-8",check=True)
   lines=r.stdout.splitlines()
   self.assertEqual(len(lines),4)
   self.assertEqual(Path(lines[0]),exe)
   self.assertEqual(Path(lines[1]),root)
   self.assertNotEqual(lines[1],lines[2])
   self.assertTrue(Path(lines[3]).is_file())
if __name__=="__main__":unittest.main()
