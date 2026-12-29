"""Host only. The key file must be outside all agent mounts."""
import getpass
import json
import os
import secrets
from pathlib import Path
from cryptography.fernet import Fernet

class Vault:
    def __init__(self,folder):
        self.folder=Path(folder)
        self.folder.mkdir(mode=0o700,parents=True,exist_ok=True)
        key=self.folder/"master.key"
        if not key.exists():
            with os.fdopen(os.open(key,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as f:f.write(Fernet.generate_key())
        if os.name!="nt" and (key.stat().st_mode|self.folder.stat().st_mode)&0o077:
            raise PermissionError("Cofre precisa de diretório 0700 e chave 0600.")
        self.box=Fernet(key.read_bytes())

    def issue(self,url,secret):
        if not secret or not url.startswith("https://"):raise ValueError("Credencial ou URL inválida.")
        token="surrogate_"+secrets.token_hex(24)
        with (self.folder/token).open("xb") as f:
            f.write(self.box.encrypt(json.dumps([url,secret]).encode()))
        return token

    def resolve(self,token,url):
        import re
        if not re.fullmatch("surrogate_[0-9a-f]{48}",token):raise PermissionError()
        bound,secret=json.loads(self.box.decrypt((self.folder/token).read_bytes()))
        if url!=bound:raise PermissionError()
        return secret

if __name__=="__main__":
    import sys
    os.umask(0o077)
    print(Vault(os.environ["PATY_VAULT"]).issue(sys.argv[1],getpass.getpass("Chave do provedor: ")))
