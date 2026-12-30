"""Offline checks for the updater; real GitHub and native Windows are not exercised."""
import base64
import errno
import os
import hashlib
import io
import stat
import zipfile
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import threading

from patyhub.github_update import (GitHubUpdater, GitHubClient, UpdateError, REQUIRED,
                                  checked_path, parse_manifest, read_version, busy_engine, unpack_verified, atomic_json, retry_io)
from patyhub.github_apply import backup_db, restore_db, status as worker_status, retry_io as worker_retry_io
import sqlite3


def payload(v="2.3.0"):
    return {"format": 1, "version": v, "files": {
        path: hashlib.sha256(path.encode()).hexdigest() for path in REQUIRED}}


class FakeClient:
    def __init__(self, token):
        self.token=token
        self.pinned = []
    def commit(self): return "a"*40
    def content(self,path,commit,missing=False):
        self.pinned.append((path,commit))
        return json.dumps(payload()).encode()
    def archive(self,commit):
        self.pinned.append(("archive",commit))
        return make_zip({"app.py":b"not the expected contents"},commit)


class TestManifest(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(parse_manifest(json.dumps(payload()).encode())["version"], "2.3.0")
    def test_rejects_traversal_ads_reserved_case(self):
        for path in ("../app.py","patyhub/../x.py","patyhub/a:b.py","patyhub/NUL.py",
                     "/app.py","patyhub\\x.py","patyhub/__pycache__/x.py","data/token.json",
                     "patyhub/.hidden.py","web/a.exe","patyhub/a./x.py","PATYHUB/a.py"):
            with self.subTest(path=path),self.assertRaises(UpdateError):
                checked_path(path)
    def test_conflicting_case(self):
        data=payload()
        data["files"]["web/App.js"]="f"*64
        with self.assertRaises(UpdateError):
            parse_manifest(json.dumps(data))
    def test_missing_and_wrong_hash(self):
        data=payload();del data["files"]["app.py"]
        with self.assertRaises(UpdateError):
            parse_manifest(json.dumps(data))
        data=payload();data["files"]["app.py"]="malicious"
        with self.assertRaises(UpdateError):
            parse_manifest(json.dumps(data))
    def test_duplicate_json_keys(self):
        with self.assertRaises(UpdateError):
            parse_manifest('{"format":1,"format":1,"version":"2.3.0","files":{}}')


class TestGitHubTransport(unittest.TestCase):
    def test_immutable_commit_content(self):
        client=GitHubClient("github_pat_"+ "Z"*30)
        content=b"example"
        with patch.object(client,"_get",return_value={"path":"PatyHubPremium/app.py","type":"file",
             "encoding":"base64","size":len(content),"content":base64.b64encode(content).decode()}) as getter:
            self.assertEqual(client.content("PatyHubPremium/app.py","a"*40),content)
            self.assertTrue(getter.call_args.args[0].endswith("?ref="+"a"*40))
        with self.assertRaises(UpdateError):
            client.content("PatyHubPremium/app.py","ArcMod")
        with self.assertRaises(UpdateError):
            client.content("../../x","a"*40)
    def test_public_transport_never_sends_token(self):
        client=GitHubClient("old-secret-not-used")
        fake=SimpleNamespace(status=200,geturl=lambda:"https://codeload.github.com/marcosliraxx/PatyHub/zip/"+"a"*40,read=lambda _:b"data")
        class Context:
            def __enter__(self):return fake
            def __exit__(self,*_):pass
        with patch.object(client._opener,"open",return_value=Context()) as open_:
            self.assertEqual(client.archive("a"*40),b"data")
            req=open_.call_args.args[0]
            self.assertEqual(req.full_url,"https://codeload.github.com/marcosliraxx/PatyHub/zip/"+"a"*40)
            self.assertIsNone(req.get_header("Authorization"))
        with self.assertRaises(UpdateError):client.archive("moving-branch")


class TestUpdater(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        directory=Path(self.tmp.name)
        self.root=directory/"app";self.root.mkdir()
        (self.root/"app.py").write_text('VERSION="2.2.0"\n')
        self.engine=SimpleNamespace(store=SimpleNamespace(directory=directory),
            lock=threading.RLock(),active={},action_busy=set(),closing=False)
        self.up=GitHubUpdater(self.engine,self.root,client_class=FakeClient)
    def tearDown(self):
        self.tmp.cleanup()
    def test_check_pinned_and_no_token_public(self):
        result=self.up.check()
        self.assertEqual(result["commit"],"a"*40);self.assertTrue(result["available"])
        self.assertEqual(result["target"],"2.3.0")
        self.assertNotIn("secret-token",str(self.up.state()))
    def test_approve_exact_release_and_no_busy(self):
        with patch("patyhub.github_update.installed_root_ok",return_value=True):
            result=self.up.check()
            with self.assertRaises(UpdateError):
                self.up.install({"challenge":result["challenge"],"commit":"b"*40,"version":result["target"]})
            self.engine.active["1"]=True
            with self.assertRaises(UpdateError):
                self.up.install({"challenge":result["challenge"],"commit":result["commit"],"version":result["target"]})
    def test_no_downgrade(self):
        (self.root/"app.py").write_text('VERSION="2.3.1"\n')
        self.assertFalse(self.up.check()["available"])
    def test_busy_extra_and_native_install_required(self):
        result=self.up.check()
        details={"challenge":result["challenge"],"commit":result["commit"],"version":result["target"]}
        with patch("patyhub.github_update.installed_root_ok",return_value=False),self.assertRaises(UpdateError):
            self.up.install(details)
        self.up.busy_extra=lambda: True
        with patch("patyhub.github_update.installed_root_ok",return_value=True),self.assertRaises(UpdateError):
            self.up.install(details)
    def test_integrity_failure_no_handoff(self):
        version="2.3.0";commit="a"*40
        pending={"release":{"version":version,"files":{"app.py":"0"*64}},"commit":commit}
        with patch("patyhub.github_update.subprocess.Popen") as popen:
            self.up.active=True
            self.up._prepare(FakeClient("secret"),pending)
            popen.assert_not_called()
        self.assertFalse(self.up.active);self.assertFalse(self.engine.closing)
        self.assertEqual(self.up.state()["status"]["phase"],"failed")
    def test_version_ast_not_execution(self):
        (self.root/"app.py").write_text('raise Exception("never execute")\nVERSION="2.2.0"\n')
        self.assertEqual(read_version(self.root),"2.2.0")
    def test_busy_realtime_and_ollama(self):
        from time import monotonic
        self.engine.realtime=SimpleNamespace(_active={"deadline":monotonic()+30})
        self.assertTrue(busy_engine(self.engine))
        self.engine.realtime._active=None
        self.engine.ollama=SimpleNamespace(job={"status":"running"})
        self.assertTrue(busy_engine(self.engine))
        self.engine.ollama.job["status"]="success"
        self.assertFalse(busy_engine(self.engine))



def make_zip(files,commit="a"*40,extras=()):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for rel,data in files.items():z.writestr("PatyHub-"+commit+"/PatyHubPremium/"+rel,data)
        for name,data in extras:z.writestr(name,data)
    return buf.getvalue()


class TestArchive(unittest.TestCase):
    def extract(self,archive,files,commit="a"*40):
        with TemporaryDirectory() as tmp:
            stage=Path(tmp)
            unpack_verified(archive,files,commit,stage)
            return {p.relative_to(stage).as_posix():p.read_bytes() for p in stage.rglob("*") if p.is_file()}
    def test_good_single_zip_only_manifest_members(self):
        source={path:path.encode() for path in REQUIRED}
        expected={p:hashlib.sha256(b).hexdigest() for p,b in source.items()}
        z=make_zip(source,extras=[("PatyHub-"+"a"*40+"/README.md",b"not installed")])
        self.assertEqual(self.extract(z,expected),source)
    def test_wrong_hash_missing_and_wrong_commit(self):
        expected={"app.py":hashlib.sha256(b"good").hexdigest()}
        for z in (make_zip({"app.py":b"bad"}),make_zip({}),make_zip({"app.py":b"good"},"b"*40)):
            with self.assertRaises(UpdateError):self.extract(z,expected)
    def test_traversal_symlinks_case_conflicts(self):
        expected={"app.py":hashlib.sha256(b"good").hexdigest()}
        prefix="PatyHub-"+"a"*40+"/"
        symlink=zipfile.ZipInfo(prefix+"link");symlink.create_system=3;symlink.external_attr=(stat.S_IFLNK|0o777)<<16
        for extra in ((prefix+"../escape",b"x"),(prefix+"x\\bad",b"x"),(symlink,b"../target"),
                      (prefix+"PatyHubPremium/APP.py",b"bad")):
            with self.subTest(extra=repr(extra[0])), self.assertRaises(UpdateError):
                self.extract(make_zip({"app.py":b"good"},extras=[extra]),expected)
    def test_expanded_size_bound(self):
        expected={"app.py":hashlib.sha256(b"payload").hexdigest()}
        z=make_zip({"app.py":b"payload"})
        with patch("patyhub.github_update.MAX_TOTAL",3),self.assertRaises(UpdateError):
            self.extract(z,expected)
        with patch("patyhub.github_update.MAX_ARCHIVE",3),self.assertRaises(UpdateError):
            self.extract(z,expected)


def sharing_error(code=32):
    exc=PermissionError(errno.EACCES,"Private Windows profile path must never be exposed")
    exc.winerror=code
    return exc


class TestWindowsSharing(unittest.TestCase):
    def test_atomic_status_retries_replace_and_cleans_temp(self):
        with TemporaryDirectory() as folder:
            dest=Path(folder)/"status.json"
            replace=os.replace
            calls=[]
            def flaky(*args):
                calls.append(args)
                if len(calls)<=2:raise sharing_error()
                return replace(*args)
            with patch("patyhub.github_update.os.replace",side_effect=flaky),patch("patyhub.github_update.time.sleep"):
                atomic_json(dest,{"phase":"download","progress":10})
            self.assertEqual(len(calls),3)
            self.assertEqual(json.loads(dest.read_text())["progress"],10)
            self.assertEqual(list(Path(folder).iterdir()),[dest])

    def test_persistent_sharing_bounded_and_preserves_existing_status(self):
        with TemporaryDirectory() as folder:
            dest=Path(folder)/"status.json";dest.write_text("old")
            with patch("patyhub.github_update.os.replace",side_effect=sharing_error()) as replace,patch("patyhub.github_update.time.sleep"):
                with self.assertRaises(PermissionError):atomic_json(dest,{"progress":10})
            self.assertEqual(replace.call_count,6)
            self.assertEqual(dest.read_text(),"old")
            self.assertEqual(list(Path(folder).iterdir()),[dest])

    def test_non_transient_disk_full_is_not_retried(self):
        with patch("patyhub.github_update.time.sleep") as sleep:
            calls=[]
            def fail():
                calls.append(True);raise OSError(errno.ENOSPC,"disk full")
            with self.assertRaises(OSError):retry_io(fail)
            self.assertEqual(len(calls),1)
            sleep.assert_not_called()

    def test_worker_status_same_retry_not_critical(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            replace=os.replace;calls=[]
            def flaky(*args):
                calls.append(args)
                if len(calls)<=2:raise sharing_error(33)
                return replace(*args)
            with patch("patyhub.github_apply.os.replace",side_effect=flaky),patch("patyhub.github_apply.time.sleep"):
                self.assertTrue(worker_status(root,"success","ok","2.3.0","a"*40,100))
            self.assertEqual(len(calls),3)
            dest=root/"github-update-status.json"
            with patch("patyhub.github_apply.os.replace",side_effect=sharing_error(5)) as replace_mock,patch("patyhub.github_apply.time.sleep"):
                self.assertFalse(worker_status(root,"success","ok","2.3.0","a"*40,100))
            self.assertEqual(replace_mock.call_count,6)
            self.assertEqual(list(root.iterdir()),[dest])

    def test_transient_directory_move_recovered(self):
        calls=[]
        def move():
            calls.append(True)
            if len(calls)<=2:raise sharing_error()
            return "moved"
        with patch("patyhub.github_apply.time.sleep"):
            self.assertEqual(worker_retry_io(move),"moved")
        self.assertEqual(len(calls),3)

    def test_progress_observer_failure_does_not_reject_verified_package(self):
        source={"app.py":b"good","web/app.js":b"js"}
        expected={p:hashlib.sha256(b).hexdigest() for p,b in source.items()}
        with TemporaryDirectory() as folder:
            stage=Path(folder)
            unpack_verified(make_zip(source),expected,"a"*40,stage,lambda n: (_ for _ in ()).throw(sharing_error()))
            self.assertEqual({p:(stage/p).read_bytes() for p in source},source)

    def test_stage_error_reports_relative_path_and_winerror_not_zip_or_secret(self):
        with TemporaryDirectory() as folder:
            stage=Path(folder)
            with patch("patyhub.github_update.atomic_bytes",side_effect=sharing_error()):
                with self.assertRaises(UpdateError) as raised:
                    unpack_verified(make_zip({"app.py":b"good"}),{"app.py":hashlib.sha256(b"good").hexdigest()},"a"*40,stage)
            msg=str(raised.exception)
            self.assertIn("app.py",msg)
            self.assertIn("WinError 32",msg)
            self.assertNotIn("Private Windows",msg)
            self.assertNotIn("ZIP",msg)

    def test_bad_zip_is_distinguished(self):
        with TemporaryDirectory() as folder:
            with self.assertRaisesRegex(UpdateError,"ZIP"):
                unpack_verified(b"invalid zip",{},"a"*40,Path(folder))

    def test_in_memory_snapshot_without_status_file(self):
        with TemporaryDirectory() as folder:
            directory=Path(folder);root=directory/"app";root.mkdir()
            (root/"app.py").write_text('VERSION="2.2.0"\n')
            engine=SimpleNamespace(store=SimpleNamespace(directory=directory),lock=threading.RLock(),active={},action_busy=set(),closing=False)
            up=GitHubUpdater(engine,root,client_class=FakeClient)
            with patch("patyhub.github_update.atomic_json",side_effect=sharing_error()):
                up._set("download","verificando",progress=56)
                self.assertEqual(up.state()["status"]["progress"],56)
                up._set("failed","teste",progress=0)
                self.assertEqual(up.state()["status"]["phase"],"failed")

class TestBackup(unittest.TestCase):
    def test_sqlite_backup_restore(self):
        with TemporaryDirectory() as directory:
            directory=Path(directory)
            with sqlite3.connect(directory/"patyhub.sqlite3") as conn:
                conn.execute("CREATE TABLE data(x)");conn.execute("INSERT INTO data VALUES('keep')")
            backup=directory/"backup.sqlite3"
            backup_db(directory,backup)
            with sqlite3.connect(directory/"patyhub.sqlite3") as conn:conn.execute("UPDATE data SET x='changed'")
            restore_db(directory,backup)
            with sqlite3.connect(directory/"patyhub.sqlite3") as conn:
                self.assertEqual(conn.execute("SELECT x FROM data").fetchone()[0],"keep")


if __name__=="__main__":unittest.main()


class TestWorkerReadiness(unittest.TestCase):
    def test_recovery_screen_is_healthy_but_does_not_unlock_account(self):
        from patyhub.github_apply import ready
        from unittest.mock import Mock
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            (path/"running.json").write_text(json.dumps({"nonce":"1"*32,"url":"http://127.0.0.1:8766"}))
            process=Mock();process.poll.return_value=None
            response=Mock(status=200);response.read.return_value=b'<meta name="paty-access-page" content="1">'
            response.__enter__ = Mock(return_value=response);response.__exit__=Mock(return_value=None)
            opener=Mock();opener.open.return_value=response
            with patch("patyhub.github_apply.urllib.request.build_opener",return_value=opener):
                self.assertTrue(ready(process,path,"2"*32,timeout=1))
            opener.open.assert_called_once_with("http://127.0.0.1:8766/",timeout=2)

    def test_restart_preserves_port(self):
        from patyhub.github_apply import launch
        with patch("patyhub.github_apply.subprocess.Popen") as popen:
            launch(Path("/test/app"),Path("/test/data"),8768)
        self.assertEqual(popen.call_args.args[0][-2:],["--port","8768"])
