import tempfile
import threading
import unittest
from patyhub.store import Store, StoreError
from patyhub import appearance_settings as prefs


class AppearanceSettingsTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.store = Store(self.folder.name)

    def test_defaults_migration_and_persistence(self):
        first = prefs.get(self.store)
        self.assertEqual(first, {"revision": 0, "initialized": False, "values": prefs.DEFAULTS})
        selected = {**first["values"], "theme": "rose", "look": "humanoid"}
        saved = prefs.save(self.store, selected, 0)
        self.assertEqual(saved["revision"], 1)
        self.assertTrue(saved["initialized"])
        self.assertEqual(saved, prefs.get(Store(self.folder.name)))
        # Idempotent replay should not keep generating revisions.
        self.assertEqual(saved, prefs.save(self.store, selected, 1))

    def test_portal_wins_over_late_browser_migration(self):
        remote = prefs.save(self.store, {**prefs.DEFAULTS, "look": "humanoid"}, 0)
        with self.assertRaises(StoreError):
            prefs.save(self.store, prefs.DEFAULTS, 0)
        self.assertEqual(prefs.get(self.store), remote)

    def test_exact_validated_fields_and_revision(self):
        for update in [
            {"path": "/anything"}, {"theme": "red"}, {"rate": True},
            {"rate": float("nan")}, {"rate": 5}, {"voiceMode": "other"},
            {"brainMode": "unknown"}, {"localVoice": []}, {"look": None}
        ]:
            with self.assertRaises(StoreError):
                prefs.save(self.store, {**prefs.DEFAULTS, **update}, 0)
        for bad in [True, -1, "0", 0.0]:
            with self.assertRaises(StoreError):
                prefs.save(self.store, prefs.DEFAULTS, bad)
        self.assertFalse(prefs.get(self.store)["initialized"])
        with self.assertRaises(StoreError):
            prefs.save(self.store, {"theme":"teal"}, 0)

    def test_concurrent_revision(self):
        results = []
        def run(theme):
            try:
                results.append(prefs.save(self.store, {**prefs.DEFAULTS, "theme": theme}, 0))
            except StoreError:
                results.append(None)
        threads = [threading.Thread(target=run,args=(theme,)) for theme in ("blue","amber")]
        for t in threads:t.start()
        for t in threads:t.join()
        self.assertEqual(sum(r is not None for r in results),1)
        self.assertEqual(prefs.get(self.store)["revision"],1)


class AppearanceDOMTests(unittest.TestCase):
    def test_migration_remote_theme_and_deferred_voice_keep_draft(self):
        import shutil, subprocess
        from test_companion_ui import DOM_FIXTURE, ROOT
        node = shutil.which("node")
        if not node or subprocess.run([node,"-e","require.resolve('linkedom')"],capture_output=True).returncode:
            self.skipTest("Node/Linkedom unavailable")
        script = DOM_FIXTURE.replace(
            'const storage={getItem:()=>null,setItem:()=>{}};',
            '''const storage={getItem:key=>key==="patyhub-appearance"?JSON.stringify({theme:"violet",rate:1.2}):null,setItem:()=>{}};
let settings={revision:0,initialized:false,values:{theme:"teal",look:"orb",voiceMode:"local",localVoice:"pf_dora",realtimeVoice:"marin",voiceStyle:"natural",voiceMaturity:"neutral",rate:1,brainMode:"local"}},writes=0,voiceBusy=false;
window.PatyLocalVoice.busy=()=>voiceBusy;'''
        ).replace(
            'let data={ok:true};',
            '''let data={ok:true};
 if(path==="/api/appearance-settings"){
   if(opts.method==="POST"){const p=JSON.parse(opts.body);assert.equal(p.expected_revision,settings.revision);writes++;settings={revision:settings.revision+1,initialized:true,values:p.values};}
   data=JSON.parse(JSON.stringify(settings));
 }'''
        ).replace(
            'assert(q("#chatInput"),"normal composer");',
            '''assert(q("#chatInput"),"normal composer");
 assert.equal(writes,1);assert.equal(settings.values.theme,"violet");assert.equal(settings.values.rate,1.2);
 q("#chatInput").value="draft remote";q("#chatInput").dispatchEvent(new window.Event("input",{bubbles:true}));
 settings={revision:2,initialized:true,values:{...settings.values,look:"humanoid",theme:"blue",brainMode:"online",localVoice:"pm_alex",rate:1.4}};
 voiceBusy=true;
 await vm.runInContext("syncAppearance()",context);
 assert.equal(q("#shell").dataset.patyLook,"humanoid");assert.equal(q("#shell").dataset.patyTheme,"blue");
 assert.equal(window.PatyVoicePrefs.localVoice(),"pf_dora");assert.equal(window.PatyVoicePrefs.rate(),1.2);
 assert.equal(vm.runInContext("brainMode",context),"local");assert.equal(q("#chatInput").value,"draft remote");
 voiceBusy=false;await vm.runInContext("syncAppearance()",context);
 assert.equal(window.PatyVoicePrefs.localVoice(),"pm_alex");assert.equal(window.PatyVoicePrefs.rate(),1.4);
 assert.equal(vm.runInContext("brainMode",context),"online");assert.equal(q("#chatInput").value,"draft remote");
 assert.equal(writes,1);'''
        )
        result=subprocess.run([node,"-e",script],cwd=ROOT,capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
