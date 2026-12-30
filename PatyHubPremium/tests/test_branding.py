"""Fixed-origin public brand updates, image validation and desktop UI wiring."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.request import urlopen
from patyhub import branding

WEB=Path(__file__).resolve().parents[1]/"web"
PNG=(WEB/"brand-default.png").read_bytes()
ICO=(WEB/"brand-default.ico").read_bytes()
def meta(version="a"*64,name="Marca Teste",custom=True,**extra):
    return {"name":name,"version":version,"custom":custom,"icon_url":branding.ICON,"logo_url":branding.LOGO,**extra}

class BrandTests(unittest.TestCase):
    def test_bundled_assets_are_valid(self):
        self.assertTrue(branding._png(PNG))
        self.assertTrue(branding._ico(ICO))
        self.assertFalse(branding._png(PNG[:-1]))
        self.assertFalse(branding._ico(ICO[:-1]))
        tampered=bytearray(PNG);tampered[30]^=1
        self.assertFalse(branding._png(bytes(tampered)))
    def test_fixed_routes_and_validated_cache(self):
        calls=[]
        values={branding.META:json.dumps(meta()).encode(),branding.ICON:ICO,branding.LOGO:PNG}
        def request(url,limit,types):
            calls.append(url);return values[url]
        with tempfile.TemporaryDirectory() as tmp:
            b=branding.Branding(tmp,WEB,request)
            self.assertEqual(b.current()["name"],"PatyHub")
            self.assertTrue(b.sync())
            self.assertEqual(calls,[branding.META,branding.ICON,branding.LOGO])
            self.assertEqual(b.public()["name"],"Marca Teste")
            self.assertEqual(b.asset("icon").read_bytes(),ICO)
            self.assertTrue(b.sync());self.assertEqual(calls.count(branding.ICON),1)
            values[branding.META]=json.dumps(meta("b"*64)).encode()
            values[branding.LOGO]=b"malformed"
            self.assertFalse(b.sync())
            self.assertEqual(b.current()["version"],"a"*64)
    def test_never_download_custom_origin_and_invalid_names(self):
        for override in ({"logo_url":"https://evil.example/logo.png"},{"version":"../unsafe"},{"name":"\u202eSpoof"}):
            with tempfile.TemporaryDirectory() as tmp:
                obj=meta();obj.update(override);calls=[]
                request=lambda url,*a:(calls.append(url),json.dumps(obj).encode())[1]
                b=branding.Branding(tmp,WEB,request)
                self.assertFalse(b.sync())
                self.assertEqual(calls,[branding.META])
                self.assertFalse(b.current()["custom"])
    def test_public_fetch_get_no_token_no_redirect(self):
        from types import SimpleNamespace
        calls=[]
        class Response:
            status=200
            headers=SimpleNamespace(get_content_type=lambda:"application/json")
            def geturl(self):return branding.META
            def read(self,n):return b"{}"
            def __enter__(self):return self
            def __exit__(self,*a):pass
        opener=SimpleNamespace(open=lambda req,timeout:(calls.append(req),Response())[1])
        with patch("patyhub.branding.build_opener",return_value=opener):
            self.assertEqual(branding._get(branding.META,8,("application/json",)),b"{}")
            self.assertEqual(calls[0].get_method(),"GET")
            self.assertIsNone(calls[0].data)
            self.assertNotIn("Authorization",calls[0].headers)
            with self.assertRaises(ValueError):branding._get("https://evil.example/",8,("application/json",))
        self.assertIsNone(branding.NoRedirect().redirect_request())
    def test_desktop_icon_and_header_wired(self):
        root=WEB.parent
        self.assertIn('icon=str(branding.asset("icon"))',(root/"patyhub/desktop_window.py").read_text())
        self.assertIn("brand-default.ico",(root/"Instalador.ps1").read_text("utf-8-sig"))
        self.assertIn('id="brandLogo"',(WEB/"index.html").read_text())
        self.assertIn('"/api/branding"',(WEB/"remote-settings.js").read_text())
