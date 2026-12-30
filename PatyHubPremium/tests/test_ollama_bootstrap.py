"""Post-license, local-only bootstrap. HTTP fixture on exact Ollama loopback port."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from patyhub.engine import Engine
from patyhub.store import Store
from patyhub import ollama_setup as setup

MODELS=[{'name':'llama3.2:1b','size':1300000000},
        {'name':'qwen3.5:2b','size':1800000000},
        {'name':'llama3.2:cloud','size':10,'remote_host':'https://example.invalid'},
        {'name':'my-custom-alias','size':1}]


class BootstrapTests(unittest.TestCase):
    def engine(self,tmp,verified=True):
        e=Engine(Store(Path(tmp)/'data'))
        e.account_access_required=True
        e.account_access=lambda:verified
        return e

    def wait(self,e):
        end=time.monotonic()+8
        while time.monotonic()<end:
            state=e.ollama.bootstrap_status()
            if state['state']!='checking':return state
            time.sleep(.02)
        self.fail('bootstrap did not finish')

    def test_actual_loopback_http_post_license(self):
        seen=[]
        class H(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def respond(self,obj):
                data=json.dumps(obj).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
            def do_GET(self):
                seen.append((self.path,self.headers.get('Authorization'),None))
                if self.path=='/api/version':self.respond({'version':'0.6.0'})
                elif self.path=='/api/tags':self.respond({'models':MODELS})
                else:self.send_error(404)
            def do_POST(self):
                data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                seen.append((self.path,self.headers.get('Authorization'),data))
                if self.path=='/api/chat':self.respond({'model':data['model'],'message':{'content':'OK'},'done':True})
                else:self.send_error(404)
        try:server=ThreadingHTTPServer(('127.0.0.1',11434),H)
        except OSError:self.skipTest('Standard local Ollama port occupied; do not touch existing service.')
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        try:
            with tempfile.TemporaryDirectory() as tmp, patch.dict('os.environ',{'PATY_EGRESS_SOCKET':''}):
                e=self.engine(tmp,False)
                self.assertEqual(e.ollama.auto_prepare()['state'],'waiting_account');self.assertFalse(seen)
                e.account_access=lambda:True
                e.ollama.auto_prepare();state=self.wait(e)
                self.assertEqual(state['state'],'ready',state)
                self.assertEqual(state['model'],'qwen3.5:2b')
                p=e.store.get('provider',state['provider_id']);self.assertEqual(p['url'],'http://127.0.0.1:11434/v1');self.assertEqual(p['connection_tested_model'],'qwen3.5:2b')
                self.assertEqual(len(e.store.all('provider')),5)
                self.assertTrue(all(auth is None for _,auth,_ in seen))
                posts=[(path,data) for path,_,data in seen if data is not None]
                self.assertEqual(len(posts),1,seen);self.assertEqual(posts[0][0],'/api/chat');self.assertEqual(posts[0][1]['model'],'qwen3.5:2b');self.assertFalse(posts[0][1]['think']);self.assertEqual(posts[0][1]['options']['num_predict'],24)
                before=len(seen);e.ollama.auto_prepare();self.assertEqual(len(seen),before)
        finally:server.shutdown();server.server_close();t.join(timeout=2)

    def test_no_download_or_arbitrary_alias_auto(self):
        with tempfile.TemporaryDirectory() as tmp:
            e=self.engine(tmp)
            with patch.object(setup,'installed_models',return_value=[{'id':'random:latest','size':1}]),patch.object(setup,'pull_model') as pull,patch.object(e,'provider_test') as test:
                e.ollama.auto_prepare();self.assertEqual(self.wait(e)['state'],'needs_prepare')
                pull.assert_not_called();test.assert_not_called()

    def test_existing_ready_cloud_provider_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            e=self.engine(tmp)
            p=next(x for x in e.store.all('provider') if x['name']=='OpenAI')
            e.store.modify('provider',p['id'],lambda row:row.update(model='gpt-4o-mini',model_mode='manual',connection_tested_at='prior',connection_tested_model='gpt-4o-mini'))
            e.store.volatile[p['id']]='fixture-key'
            with patch.object(setup,'installed_models') as models,patch.object(e,'provider_test') as test:
                e.ollama.auto_prepare();self.assertEqual(self.wait(e)['state'],'existing_provider')
                models.assert_not_called();test.assert_not_called()
            self.assertEqual(e.store.get('provider',p['id'])['model'],'gpt-4o-mini')

    def test_opt_out_and_deleted_or_edited_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            e=self.engine(tmp)
            e.ollama.set_auto_enabled(False);self.assertFalse(setup.auto_enabled(e.store.directory))
            with patch.object(setup,'installed_models') as models:
                self.assertEqual(e.ollama.auto_prepare()['state'],'disabled');models.assert_not_called()
            p=next(x for x in e.store.all('provider') if x['name']=='Ollama local')
            e.store.delete('provider',p['id'])
            with patch.object(setup,'installed_models') as models:
                e.ollama.set_auto_enabled(True);self.assertEqual(self.wait(e)['state'],'existing_provider');models.assert_not_called()

    def test_installer_does_not_register_without_account(self):
        with patch.object(setup,'installed_models',return_value=[{'id':setup.MODEL,'size':100}]),patch.object(setup,'configure') as register,patch.object(setup,'pull_model') as pull:
            self.assertEqual(setup.main(['--configure']),0)
            self.assertEqual(setup.main(['--download']),0)
            register.assert_not_called();pull.assert_not_called()

    def test_cancellation_after_license_loss(self):
        with tempfile.TemporaryDirectory() as tmp:
            e=self.engine(tmp);started=threading.Event();release=threading.Event()
            def test(*args,**kwargs):started.set();release.wait(2);return {'model':setup.MODEL,'test_token':'not-a-real-receipt'}
            with patch.object(setup,'installed_models',return_value=[{'id':setup.MODEL,'size':100}]),patch.object(e,'provider_test',side_effect=test),patch.object(e,'provider_save') as save:
                e.ollama.auto_prepare();self.assertTrue(started.wait(1));e.account_access=lambda:False;release.set()
                for _ in range(200):
                    if e.ollama.job['status']!='running':break
                    time.sleep(.01)
                self.assertEqual(e.ollama.job['status'],'cancelled');save.assert_not_called()

if __name__=='__main__':unittest.main()
