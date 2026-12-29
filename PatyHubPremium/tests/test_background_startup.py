"""Actual entry point starts local server and stops by authenticated local nonce."""
import json, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from urllib.request import urlopen
class BackgroundTest(unittest.TestCase):
    def test_start_and_stop_actual_local_server(self):
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(prefix="Paty Hub runtime ") as tmp:
            directory=Path(tmp)
            proc=subprocess.Popen([sys.executable,str(root/"app.py"),"--no-browser","--data-dir",tmp],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                deadline=time.monotonic()+10
                marker=directory/"running.json"
                while time.monotonic()<deadline and not marker.exists():
                    if proc.poll() is not None:self.fail("Server exited before readiness.")
                    time.sleep(.05)
                record=json.loads(marker.read_text())
                with urlopen(record["url"]+"/favicon.svg",timeout=3) as response:
                    self.assertEqual(response.status,200)
                    self.assertIn("image/svg+xml",response.headers.get("Content-Type",""))
                result=subprocess.run([sys.executable,str(root/"app.py"),"--stop","--data-dir",tmp],capture_output=True,timeout=20)
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertEqual(proc.wait(timeout=5),0)
                self.assertFalse(marker.exists())
            finally:
                if proc.poll() is None:proc.terminate();proc.wait(timeout=5)
if __name__=="__main__":unittest.main()
