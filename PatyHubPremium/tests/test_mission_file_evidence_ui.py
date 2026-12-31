"""Mission Files UI distinguishes validated deliverables from historic paths."""
import shutil
import subprocess
import unittest
from pathlib import Path

WEB=Path(__file__).resolve().parents[1]/"web"/"app.js"

@unittest.skipUnless(shutil.which("node"), "Node unavailable")
class MissionEvidenceUI(unittest.TestCase):
    def test_render_real_delivery_metadata_only(self):
        code=r"""
const fs=require('fs'), vm=require('vm'), assert=require('assert');
const text=fs.readFileSync(process.argv[1],'utf8');
const c={safeData:x=>Array.isArray(x)?x:[], str:String,
 esc:x=>String(x).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'),
 panel:(title,subtitle,body)=>title+' '+subtitle+' '+body,
 button:()=>'',ico:()=>'',empty:()=>''};
vm.createContext(c);
vm.runInContext(text.slice(text.indexOf('function fileEvidence('),text.indexOf('function contextBody(')),c);
const good={caminho:'financeiro.xlsx',status:'concluida',evidence:{path:'financeiro.xlsx',bytes:2048,sha256:'ab'.repeat(32),format:'xlsx',validated:true}};
const mission={changed:['financeiro.xlsx','antigo.txt'],actions:[good]};
const html=c.filesBody(mission);
assert(html.includes('XLSX'));assert(html.includes('2 KB'));assert(html.includes(good.evidence.sha256));assert(html.includes('antigo.txt'));
assert.equal(c.fileEvidence(mission,'antigo.txt'),'');
assert(html.includes('Alteração registrada · validação não confirmada'));
const latestEdit={tipo:'editar',caminho:'financeiro.xlsx',status:'incerta'};
assert.equal(c.fileEvidence({...mission,actions:[good,latestEdit]},good.caminho),'');
assert.equal(c.fileEvidence({...mission,actions:[good,{...latestEdit,status:'executando'}]},good.caminho),'');
assert.equal(c.fileEvidence({...mission,actions:[good,{...latestEdit,status:'concluida'}]},good.caminho),'');
assert(c.fileEvidence({...mission,actions:[good,{tipo:'ler',caminho:good.caminho,status:'concluida'}]},good.caminho).includes(good.evidence.sha256));

for(const e of [{...good.evidence,path:'outro.xlsx'}, {...good.evidence,validated:false}, {...good.evidence,sha256:'<script>'}, {...good.evidence,bytes:-1}]){
 assert.equal(c.fileEvidence({actions:[{...good,evidence:e}]},good.caminho),'');
}
assert.equal(c.fileEvidence({actions:[{...good,status:'incerta'}]},good.caminho),'');
assert(c.fileEvidence({actions:[{...good,evidence:{...good.evidence,format:'<x>'}}]},good.caminho).includes('&lt;X&gt;'));
"""
        result=subprocess.run(["node","-e",code,str(WEB)],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
