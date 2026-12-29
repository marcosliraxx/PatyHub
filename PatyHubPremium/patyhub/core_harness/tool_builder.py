"""Generate isolated parsers from a constrained specification. Never eval model code."""
import json
import re
import subprocess
import sys
from pathlib import Path

def build(root,name,column,sample,expected,delimiter=";"):
    if not re.fullmatch("[a-z][a-z0-9_]{0,39}",name) or type(column)!=int or not 0<=column<100 or delimiter not in (";",",","\t"):
        raise ValueError()
    folder=Path(root).resolve()/"custom_tools"
    folder.mkdir(exist_ok=True)
    if folder.is_symlink():raise PermissionError()
    script=folder/(name+".py")
    source=f"""import csv,io,sys,json
def run(text):
    return [r[{column}] for r in csv.reader(io.StringIO(text),delimiter={delimiter!r}) if len(r)>{column}]
if __name__=='__main__':
    print(json.dumps(run(sys.stdin.read(200000))))
"""
    test=subprocess.run([sys.executable,"-I","-S","-c",source],input=sample,encoding="utf-8",capture_output=True,check=True,timeout=4)
    if json.loads(test.stdout)!=expected:raise ValueError("Teste do parser falhou.")
    with script.open("x",encoding="utf-8") as f:f.write(source)
    schema=dict(name=name,column=column,delimiter=delimiter,inputSchema={"type":"object","properties":{"text":{"type":"string"}},"required":["text"]})
    with script.with_suffix(".json").open("x",encoding="utf-8") as f:json.dump(schema,f)
    return schema

def catalog(root):
    for path in (Path(root)/"custom_tools").glob("*.json"):
        if path.is_symlink() or path.stat().st_size>8192:continue
        schema=json.loads(path.read_text(encoding="utf-8"))
        if schema["name"]==path.stem:yield schema

def run(root,name,text):
    import csv,io
    schema=next(s for s in catalog(root) if s["name"]==name)
    # Reconstruct the parser without executing scripts from writable storage.
    col=schema["column"]
    return [r[col] for r in csv.reader(io.StringIO(text[:200000]),delimiter=schema["delimiter"]) if len(r)>col]
