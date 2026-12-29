"""Offline checks for the updater; real GitHub and native Windows are not exercised."""
import base64
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import threading

from patyhub.github_update import (GitHubUpdater, GitHubClient, UpdateError, REQUIRED,
                                  checked_path, parse_manifest, read_version, busy_engine)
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
    def test_invalid_token(self):
        with self.assertRaises(UpdateError):GitHubClient(" ghp_token ")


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
        with patch.object(self.up,"_token",return_value="secret-token"):
            result=self.up.check()
        self.assertEqual(result["commit"],"a"*40);self.assertTrue(result["available"])
        self.assertEqual(result["target"],"2.3.0")
        self.assertNotIn("secret-token",str(self.up.state()))
    def test_approve_exact_release_and_no_busy(self):
        with patch.object(self.up,"_token",return_value="secret"),patch("patyhub.github_update.installed_root_ok",return_value=True):
            result=self.up.check()
            with self.assertRaises(UpdateError):
                self.up.install({"challenge":result["challenge"],"commit":"b"*40,"version":result["target"]})
            self.engine.active["1"]=True
            with self.assertRaises(UpdateError):
                self.up.install({"challenge":result["challenge"],"commit":result["commit"],"version":result["target"]})
    def test_no_downgrade(self):
        (self.root/"app.py").write_text('VERSION="2.3.1"\n')
        with patch.object(self.up,"_token",return_value="secret"):
            self.assertFalse(self.up.check()["available"])
    def test_busy_extra_and_native_install_required(self):
        with patch.object(self.up,"_token",return_value="secret"):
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
