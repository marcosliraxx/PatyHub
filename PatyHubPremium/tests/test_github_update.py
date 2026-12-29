"""Offline checks for the updater; real GitHub and native Windows are not exercised."""
import base64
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
                                  checked_path, parse_manifest, read_version, busy_engine, unpack_verified)
from patyhub.github_apply import backup_db, restore_db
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
