"""Public first-party branding, validated and cached locally; no credentials."""
from __future__ import annotations
import json,os,re,struct,threading,unicodedata,zlib
from pathlib import Path
from urllib.request import Request,build_opener,HTTPRedirectHandler

BASE="https://patyhub.digital.log.br/"
META=BASE+"?branding=1"
ICON=BASE+"?brand=ico"
LOGO=BASE+"?brand=192"
DEFAULT={"name":"PatyHub","version":"default","custom":False}
LIMIT=768*1024
VERSION=re.compile(r"(?:[a-f0-9]{64}|default)\Z")

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**k):return None

def _plain(p):
    try:
        return not any(x.is_symlink() or (x.exists() and getattr(x.lstat(),"st_file_attributes",0)&0x400) for x in (p,*p.parents))
    except OSError:return False

def _read(path,maxsize):
    if not _plain(path) or not path.is_file() or path.stat().st_size>maxsize:raise ValueError("asset")
    return path.read_bytes()

def _png(data):
    # Only bounded PNG with matching chunk checksums and a complete IEND.
    if not isinstance(data,bytes) or len(data)>LIMIT or data[:8]!=b"\x89PNG\r\n\x1a\n":return False
    pos=8;first=True;chunks=[];expected=0;stride=0
    while pos+12<=len(data):
        n=struct.unpack_from(">I",data,pos)[0];end=pos+12+n
        if end>len(data):return False
        kind=data[pos+4:pos+8];payload=data[pos+8:pos+8+n]
        if zlib.crc32(kind+payload)&0xffffffff!=struct.unpack_from(">I",data,pos+8+n)[0]:return False
        if first:
            if kind!=b"IHDR" or n!=13:return False
            w,h,depth,color,comp,filt,interlace=struct.unpack(">IIBBBBB",payload)
            if not (1<=w<=1024 and 1<=h<=1024 and depth==8 and color in (0,2,3,4,6) and comp==filt==0 and interlace==0):return False
            stride=w*{0:1,2:3,3:1,4:2,6:4}[color]+1;expected=stride*h
            first=False
        if kind==b"IDAT":chunks.append(payload)
        if kind==b"IEND":
            if n or not chunks or end!=len(data):return False
            try:
                decoder=zlib.decompressobj()
                raw=decoder.decompress(b"".join(chunks),expected+1)
                return len(raw)==expected and decoder.eof and not decoder.unused_data and all(raw[i]<=4 for i in range(0,expected,stride))
            except (zlib.error,ValueError):return False
        pos=end
    return False

def _ico(data):
    if not isinstance(data,bytes) or len(data)>LIMIT or len(data)<22:return False
    reserved,kind,count=struct.unpack_from("<HHH",data)
    if reserved or kind!=1 or not 1<=count<=12 or 6+16*count>len(data):return False
    seen=[]
    for i in range(count):
        w,h,colors,res,planes,bits,size,off=struct.unpack_from("<BBBBHHII",data,6+16*i)
        if res or off<6+16*count or not size or off+size>len(data):return False
        if any(off<end and start<off+size for start,end in seen):return False
        part=data[off:off+size]
        if not _png(part):return False
        actual=struct.unpack_from(">II",part,16)
        if actual!=(w or 256,h or 256):return False
        seen.append((off,off+size))
    return True

def _meta(obj,remote=False):
    if not isinstance(obj,dict):raise ValueError("branding")
    n,v,c=obj.get("name"),obj.get("version"),obj.get("custom")
    if not isinstance(n,str) or not n.strip() or len(n.encode("utf-8"))>120 or any(unicodedata.category(x).startswith("C") for x in n):raise ValueError("name")
    if not isinstance(v,str) or not VERSION.fullmatch(v) or type(c) is not bool:raise ValueError("version")
    if remote and (obj.get("icon_url")!=ICON or obj.get("logo_url")!=LOGO):raise ValueError("origin")
    return {"name":n.strip(),"version":v,"custom":c}

def _get(url,limit,types):
    if url not in (META,ICON,LOGO):raise ValueError("origin")
    req=Request(url,headers={"Accept":", ".join(types),"User-Agent":"PatyHub Branding","Cache-Control":"no-store"},method="GET")
    with build_opener(NoRedirect()).open(req,timeout=5) as res:
        if res.geturl()!=url or res.status!=200 or res.headers.get_content_type() not in types:raise ValueError("format")
        body=res.read(limit+1)
        if len(body)>limit:raise ValueError("size")
        return body

class Branding:
    def __init__(self,directory,web,request=_get):
        self.root=Path(directory)/"branding";self.web=Path(web);self.request=request;self.lock=threading.RLock()
    def _paths(self,v):
        return self.root/("icon-"+v+".ico"),self.root/("logo-"+v+".png")
    def current(self):
        with self.lock:
            try:
                m=_meta(json.loads(_read(self.root/"branding.json",4096)))
                if m["custom"]:
                    icon,logo=self._paths(m["version"])
                    if not _ico(_read(icon,LIMIT)) or not _png(_read(logo,LIMIT)):raise ValueError("invalid")
                return m
            except Exception:return dict(DEFAULT)
    def asset(self,kind):
        with self.lock:
            m=self.current()
            if m["custom"]:return self._paths(m["version"])[0 if kind=="icon" else 1]
            return self.web/("brand-default.ico" if kind=="icon" else "brand-default.png")
    def public(self):
        return {**self.current(),"icon_url":"/brand/icon.ico","logo_url":"/brand/logo.png"}
    def _save(self,path,data):
        import tempfile
        if not _plain(path):raise ValueError("unsafe cache")
        tmp=None
        try:
            with tempfile.NamedTemporaryFile(dir=self.root,prefix=".brand-",delete=False) as f:
                tmp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
            os.replace(tmp,path)
        finally:
            if tmp and tmp.exists():tmp.unlink()
    def sync(self):
        try:
            if not _plain(self.root):raise ValueError("unsafe cache")
            m=_meta(json.loads(self.request(META,4096,("application/json",))),remote=True)
            if m==self.current():return True
            ico=png=None
            if m["custom"]:
                ico=self.request(ICON,LIMIT,("image/x-icon","image/vnd.microsoft.icon"))
                png=self.request(LOGO,LIMIT,("image/png",))
                if not _ico(ico) or not _png(png) or struct.unpack_from(">II",png,16)!=(192,192):raise ValueError("invalid asset")
            with self.lock:
                self.root.mkdir(parents=True,exist_ok=True)
                if m["custom"]:
                    ip,lp=self._paths(m["version"]);self._save(ip,ico);self._save(lp,png)
                self._save(self.root/"branding.json",json.dumps(m,ensure_ascii=False).encode())
            return True
        except Exception:return False

    def sync_shortcuts(self,root):
        """Update only existing verified current-user PatyHub app shortcuts."""
        if os.name!="nt":return
        initialized=False
        try:
            from .github_update import installed_root_ok
            if not installed_root_ok(root,self.root.parent):return
            import pythoncom,win32com.client
            pythoncom.CoInitialize();initialized=True
            shell=win32com.client.Dispatch("WScript.Shell")
            marker=self.root.parent/"runtime-current.txt"
            runtime=_read(marker,100).decode("ascii").strip()
            if not re.fullmatch(r"runtime(?:-[a-fA-F0-9]{32})?",runtime):return
            expected=self.root.parent/runtime/"Scripts"/"pythonw.exe"
            app=Path(root)/"app.py";icon=self.asset("icon")
            if not _plain(icon) or not icon.is_file():return
            for folder in ("Desktop","Programs"):
                path=Path(shell.SpecialFolders(folder))/"PatyHub Premium.lnk"
                if not path.is_file() or not _plain(path):continue
                shortcut=shell.CreateShortcut(str(path))
                if (Path(shortcut.TargetPath).resolve()==expected.resolve() and shortcut.Arguments=='"'+str(app)+'"'):
                    shortcut.IconLocation=str(icon)+",0";shortcut.Save()
        except Exception:pass
        finally:
            if initialized:
                try:pythoncom.CoUninitialize()
                except Exception:pass
