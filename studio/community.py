"""Opt-in local registry and metadata-only remote catalog refresh."""
import hashlib
import json
import sqlite3
import urllib.request
import urllib.parse
import os
from pathlib import Path
from .model import validate_spec,ident,LIBRARY

DEFAULT=Path.home()/".local"/"share"/"eng-is-easy"/"blocks.sqlite3"
def connect_registry(path=DEFAULT):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    if path.is_symlink():raise ValueError("Registry path may not be a symlink")
    if not path.exists():
        # Create new database with user-only permissions before SQLite opens it.
        try:
            fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
        except FileExistsError:pass
    conn=sqlite3.connect(path)
    conn.execute("CREATE TABLE IF NOT EXISTS blocks(id TEXT PRIMARY KEY,name TEXT NOT NULL,version TEXT NOT NULL,sha256 TEXT NOT NULL,package TEXT NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS catalog(id TEXT NOT NULL,version TEXT NOT NULL,name TEXT NOT NULL,sha256 TEXT NOT NULL,license TEXT NOT NULL,description TEXT NOT NULL,PRIMARY KEY(id,version))")
    return conn

def canonical(package):
    return json.dumps(package,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()

def make_package(block_id,definition,version="1.0.0",license_name="MIT",author=""):
    ident(block_id);validated=validate_spec(definition)
    # A verification fixture may contain samples from the training dataset.
    if isinstance(validated.get("ml"),dict): validated["ml"].pop("verification_fixture",None)
    return {"schema":1,"id":block_id,"version":str(version),"license":str(license_name),"author":str(author),"definition":validated}

def validate_package(package):
    if not isinstance(package,dict) or package.get("schema")!=1:raise ValueError("Unsupported block package")
    ident(package.get("id"))
    if package["id"] in LIBRARY:raise ValueError("A package cannot override a built-in block")
    if len(canonical(package))>2_000_000:raise ValueError("Package exceeds 2 MB")
    for k in ("version","license","author"):
        if not isinstance(package.get(k),str) or len(package[k])>200:raise ValueError(f"Invalid {k}")
    if not package["license"].strip():raise ValueError("A license must be declared")
    validate_spec(package["definition"])
    return package

def install(package,approved=False,expected_hash=None,path=DEFAULT):
    if not approved:raise PermissionError("Explicit user approval is required")
    package=validate_package(package);data=canonical(package);digest=hashlib.sha256(data).hexdigest()
    if expected_hash is not None and expected_hash.lower()!=digest:raise ValueError("Package integrity mismatch")
    with connect_registry(path) as c:
        c.execute("INSERT OR REPLACE INTO blocks VALUES (?,?,?,?,?)",(package["id"],package["definition"]["label"],package["version"],digest,data.decode()))
    return digest

def installed(path=DEFAULT):
    with connect_registry(path) as c:
        return [json.loads(row[0]) for row in c.execute("SELECT package FROM blocks ORDER BY name")]

def remove(block_id,path=DEFAULT):
    with connect_registry(path) as c: c.execute("DELETE FROM blocks WHERE id=?",(block_id,))

def refresh_catalog(url,path=DEFAULT):
    """Explicit metadata-only refresh; no download or code execution."""
    parsed=urllib.parse.urlsplit(url)
    if parsed.scheme!="https" or not parsed.hostname or parsed.username or parsed.password:raise ValueError("Catalog URL must be HTTPS without embedded credentials")
    class SameOriginHTTPS(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):
            q=urllib.parse.urlsplit(newurl)
            if q.scheme!="https" or q.hostname!=parsed.hostname or (q.port or 443)!=(parsed.port or 443) or q.username or q.password:
                raise ValueError("Catalog redirect to a different or insecure origin blocked")
            return super().redirect_request(req,fp,code,msg,headers,newurl)
    opener=urllib.request.build_opener(SameOriginHTTPS())
    with opener.open(urllib.request.Request(url,headers={"Accept":"application/json"}),timeout=12) as response:
        if not response.geturl().startswith("https://"):raise ValueError("Insecure redirect")
        raw=response.read(2_000_001)
    if len(raw)>2_000_000:raise ValueError("Catalog is too large")
    entries=json.loads(raw)
    if not isinstance(entries,list) or len(entries)>5000:raise ValueError("Invalid catalog format")
    rows=[]
    for e in entries:
        if not isinstance(e,dict):raise ValueError("Invalid entry")
        ident(e["id"])
        d=e["sha256"]
        if not isinstance(d,str) or len(d)!=64 or any(c not in "0123456789abcdefABCDEF" for c in d):raise ValueError("Invalid catalog digest")
        rows.append((e["id"],str(e["version"])[:100],str(e["name"])[:100],d.lower(),str(e["license"])[:100],str(e.get("description",""))[:1000]))
    with connect_registry(path) as conn:
        conn.execute("DELETE FROM catalog")
        conn.executemany("INSERT INTO catalog VALUES (?,?,?,?,?,?)",rows)
    return len(rows)

def catalog(path=DEFAULT):
    with connect_registry(path) as conn:return conn.execute("SELECT id,version,name,sha256,license,description FROM catalog ORDER BY name").fetchall()
