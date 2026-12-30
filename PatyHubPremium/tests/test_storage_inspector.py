import os
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace

from patyhub.storage_inspector import inspect_workspace, inspect_project, projects
from patyhub.store import StoreError


class StorageInspectorTest(unittest.TestCase):
    def test_local_counts_duplicates_and_protected_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'project'; root.mkdir()
            (root/'a.txt').write_bytes(b'abc')
            (root/'b.txt').write_bytes(b'abc')
            (root/'different.txt').write_bytes(b'abd')
            (root/'larger.bin').write_bytes(b'abcdefg')
            (root/'.env').write_bytes(b'abc')
            (root/'credentials.json').write_bytes(b'abc')
            (root/'.git').mkdir();(root/'.git'/'data').write_bytes(b'abc')
            outside=Path(tmp)/'outside';outside.mkdir();(outside/'private.txt').write_bytes(b'abc')
            try:(root/'escape').symlink_to(outside,target_is_directory=True)
            except OSError:pass
            try:os.link(outside/'private.txt',root/'hardlink.txt')
            except OSError:pass
            result=inspect_workspace(root)
            self.assertEqual(result['files'],4)
            self.assertEqual(result['bytes'],16)
            self.assertEqual(result['potential_bytes'],3)
            self.assertEqual(result['duplicates'][0]['paths'],['a.txt','b.txt'])
            self.assertEqual(result['largest'][0],{'path':'larger.bin','bytes':7})
            self.assertGreaterEqual(result['excluded'],3)
            self.assertFalse(result['partial'])
            self.assertNotIn('private',str(result))
            self.assertNotIn('credentials',str(result))
            self.assertTrue((root/'b.txt').exists())

    def test_bounds_and_no_comparison_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for i in range(4):(root/f'{i}.txt').write_bytes(b'bytes')
            self.assertTrue(inspect_workspace(root,max_files=2)['partial'])
            result=inspect_workspace(root,hash_budget=5)
            self.assertTrue(result['partial'])
            self.assertEqual(result['bytes_compared'],5)
            result=inspect_workspace(root,duplicates=False)
            self.assertEqual(result['bytes_compared'],0)
            self.assertFalse(result['duplicates_requested'])
            self.assertEqual(result['duplicates'],[])

    def test_mission_approval_and_path_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            data=Path(tmp)/'data';data.mkdir()
            root=data/'Workspaces'/'mission';root.mkdir(parents=True)
            (root/'local.txt').write_text('ok')
            mission={'id':'m','title':'Projeto','workspace':str(root),'permissions':{'auto_read':False}}
            store=SimpleNamespace(directory=data,get=lambda kind,key:mission,all=lambda kind:[mission])
            self.assertEqual(projects(store),[])
            with self.assertRaises(StoreError):inspect_project(store,'m')
            mission['permissions']['auto_read']=True
            self.assertEqual(projects(store)[0]['id'],'m')
            self.assertEqual(inspect_project(store,'m')['files'],1)
            mission['workspace']=str(data)
            with self.assertRaises(StoreError):inspect_project(store,'m')

if __name__=='__main__':unittest.main()
