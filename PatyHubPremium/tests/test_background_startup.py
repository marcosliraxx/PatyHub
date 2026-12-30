"""Actual entry point starts local server and stops by authenticated local nonce."""
import json, socket, subprocess, sys, tempfile, time, unittest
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
                with urlopen(record["url"]+"/brand/icon.ico",timeout=3) as response:
                    self.assertEqual(response.status,200)
                    self.assertIn("image/x-icon",response.headers.get("Content-Type",""))
                result=subprocess.run([sys.executable,str(root/"app.py"),"--stop","--data-dir",tmp],capture_output=True,timeout=20)
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertEqual(proc.wait(timeout=5),0)
                self.assertFalse(marker.exists())
            finally:
                if proc.poll() is None:proc.terminate();proc.wait(timeout=5)
    def test_default_fixed_port_survives_two_restarts_and_duplicate_start(self):
        from app import DEFAULT_PORT
        root=Path(__file__).resolve().parents[1]
        expected=f"http://127.0.0.1:{DEFAULT_PORT}"
        with tempfile.TemporaryDirectory() as tmp:
            marker=Path(tmp)/"running.json"
            command=[sys.executable,str(root/"app.py"),"--no-browser","--data-dir",tmp]
            nonces=[];tokens=[]
            for _ in range(2):
                proc=subprocess.Popen(command,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                try:
                    deadline=time.monotonic()+12
                    while time.monotonic()<deadline and not marker.exists():
                        if proc.poll() is not None:self.fail("Server exited before fixed-port readiness.")
                        time.sleep(.05)
                    record=json.loads(marker.read_text());nonces.append(record["nonce"])
                    self.assertEqual(record["url"],expected)
                    with urlopen(expected+"/",timeout=3) as response:
                        import re
                        html=response.read()
                        self.assertIn(b"paty-access-page",html)
                        self.assertNotIn(b'name="paty-token"',html)
                        tokens.append(re.search(rb'name="paty-access-token" content="([^"]+)"',html).group(1))
                    duplicate=subprocess.run(command,capture_output=True,timeout=12)
                    self.assertEqual(duplicate.returncode,0,duplicate.stderr)
                    self.assertEqual(json.loads(marker.read_text()),record)
                    result=subprocess.run([sys.executable,str(root/"app.py"),"--stop","--data-dir",tmp],capture_output=True,timeout=20)
                    self.assertEqual(result.returncode,0,result.stderr)
                    self.assertEqual(proc.wait(timeout=5),0)
                finally:
                    if proc.poll() is None:proc.terminate();proc.wait(timeout=5)
            self.assertNotEqual(nonces[0],nonces[1])
            self.assertNotEqual(tokens[0],tokens[1])
    def test_port_collision_never_chooses_another_port(self):
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp,socket.socket() as existing:
            existing.bind(("127.0.0.1",0));existing.listen(1)
            port=existing.getsockname()[1]
            result=subprocess.run([sys.executable,str(root/"app.py"),"--no-browser","--data-dir",tmp,"--port",str(port)],capture_output=True,timeout=20)
            self.assertEqual(result.returncode,6,result.stdout+result.stderr)
            self.assertIn(b"PORTA_LOCAL_OCUPADA",result.stdout)
            self.assertFalse((Path(tmp)/"running.json").exists())
            self.assertEqual(existing.getsockname()[1],port)
    def test_password_enabled_profile_starts_after_restart(self):
        from patyhub.store import Store
        from patyhub.local_auth import LocalAuth
        from urllib.error import HTTPError
        from urllib.request import Request
        import re
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            auth=LocalAuth(Store(tmp))
            auth.configure({"action":"setup","username":"dono","new_password":"senha-de-teste-123","confirm_password":"senha-de-teste-123"})
            command=[sys.executable,str(root/"app.py"),"--no-browser","--data-dir",tmp,"--port","0"]
            proc=subprocess.Popen(command,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                marker=Path(tmp)/"running.json";deadline=time.monotonic()+12
                while time.monotonic()<deadline and not marker.exists():
                    if proc.poll() is not None:self.fail("Protected central failed readiness.")
                    time.sleep(.05)
                url=json.loads(marker.read_text())["url"]
                with urlopen(url+"/",timeout=3) as response:html=response.read()
                self.assertIn(b'paty-access-page',html);self.assertNotIn(b'name="paty-token"',html)
                with self.assertRaises(HTTPError) as exc:urlopen(url+"/api/state",timeout=3)
                self.assertEqual(exc.exception.code,403)
                self.assertTrue(json.loads(exc.exception.read())["account_required"])
                # A prior correct local password may not unlock an unlicensed
                # profile. The local security record remains intact.
                body=json.dumps({"username":"dono","password":"senha-de-teste-123"}).encode()
                with self.assertRaises(HTTPError) as exc:
                    urlopen(Request(url+"/api/security/login",data=body,headers={"Content-Type":"application/json","Origin":url}),timeout=3)
                self.assertEqual(exc.exception.code,403)
                self.assertTrue(json.loads(exc.exception.read())["account_required"])
                self.assertTrue(auth.settings()["enabled"])
                self.assertEqual(auth.settings()["username"],"dono")
                result=subprocess.run([sys.executable,str(root/"app.py"),"--stop","--data-dir",tmp],capture_output=True,timeout=20)
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertEqual(proc.wait(timeout=5),0)
            finally:
                if proc.poll() is None:proc.terminate();proc.wait(timeout=5)
if __name__=="__main__":unittest.main()
