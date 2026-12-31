"""Read lifecycle regression using the real JS functions with deferred transport.

The latest operation identity rule is adapted from GesTIX
0ae2b1499325d773e586a48795a4550225c54f7c PageDataLoad.cs. The fixture
does not send actual commands, network requests, or claim Windows rendering.
"""
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'


@unittest.skipUnless(shutil.which('node'), 'Node not installed')
class ReadGenerationRaceTest(unittest.TestCase):
    def test_latest_reads_win_and_late_errors_are_ignored(self):
        code = r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const hub=fs.readFileSync(process.argv[1],'utf8'), queue=fs.readFileSync(process.argv[2],'utf8');
function cut(s,a,b){const start=s.indexOf(a),end=s.indexOf(b,start);assert(start>=0&&end>start);return s.slice(start,end);}
function transport(){const pending=[];return {pending,read(path){return new Promise((resolve,reject)=>pending.push({path,resolve,reject}));}};}
const node=()=>({children:[], append(...n){this.children.push(...n)},replaceChildren(...n){this.children=[...n]}});
(async()=>{
 // Run actual Workbench refresh, isolated from unrelated formatter/editor code.
 const t=transport(),error={hidden:true,textContent:''}, h={seq:0,epoch:1,root:{isConnected:true},state:null, error,
   current(stamp){return stamp===h.epoch&&h.root.isConnected;},request:()=>t.read('workbench'),local:()=>error,
   refreshMetrics(){h.metrics=h.state;},showList(){h.rendered=h.state;}};
 vm.createContext(h);vm.runInContext(cut(hub,' async function refresh(force=false)',' function mount('),h);
 let old=h.refresh(),recent=h.refresh();t.pending[1].resolve({marker:'current'});await recent;
 t.pending[0].reject(Error('old error'));await old;assert.equal(h.rendered.marker,'current');assert(error.hidden);
 old=h.refresh();recent=h.refresh();t.pending[3].resolve({marker:'newer'});await recent;t.pending[2].resolve({marker:'old'});await old;assert.equal(h.rendered.marker,'newer');
 let latest=h.refresh();t.pending[4].reject(Error('current error'));await latest;assert.equal(error.textContent,'current error');assert(!error.hidden);assert.equal(h.rendered.marker,'newer');
 latest=h.refresh();h.epoch++;t.pending[5].reject(Error('unmounted error'));await latest;assert.equal(error.textContent,'current error');
 latest=h.refresh();t.pending[6].resolve({});await latest;assert(error.hidden);assert.deepEqual(h.rendered,{});

 // Run the queue and workflow render functions against controlled pending reads.
 const q=transport();let live=true;
 const context={generation:1,queueRead:0,workflowRead:0,latestJobs:[],lastJobsKey:'',lastMetricsKey:'',lastWorkflowsKey:'',
   deletingTemplate:null,cancellingRun:null,metrics:node(),templateList:node(),runList:node(),
   mounted:()=>live,call:path=>q.read(path),el:node,put:(n,...x)=>{n.append(...x);return n;},btn:node,
   renderJobs(){context.rendered=context.latestJobs;}};
 vm.createContext(context);
 vm.runInContext(cut(queue,'  async function refresh(){','  function makeInput('),context);
 vm.runInContext(cut(queue,'  async function getWorkflows(){','  async function poll('),context);
 const getQueue=marker=>({policy:{},jobs:[{id:marker,status:'queued'}],counts:{queued:1}});
 const getWorkflow=marker=>({marker,templates:[],runs:[]});
 old=context.refresh();recent=context.refresh();q.pending[1].resolve(getQueue('new'));await recent;q.pending[0].resolve(getQueue('old'));await old;assert.equal(context.rendered[0].id,'new');
 old=context.refresh();recent=context.refresh();q.pending[3].resolve(getQueue('newest'));await recent;q.pending[2].reject(Error('old error'));await old;assert.equal(context.rendered[0].id,'newest');
 latest=context.refresh();q.pending[4].reject(Error('current queue error'));await assert.rejects(latest,/current queue error/);assert.equal(context.rendered[0].id,'newest');
 old=context.getWorkflows();recent=context.getWorkflows();q.pending[6].resolve(getWorkflow('new'));await recent;q.pending[5].resolve(getWorkflow('old'));await old;assert.equal(JSON.parse(context.lastWorkflowsKey)[0].marker,'new');
 old=context.getWorkflows();recent=context.getWorkflows();q.pending[8].resolve(getWorkflow('newest'));await recent;q.pending[7].reject(Error('old workflow error'));await old;assert.equal(JSON.parse(context.lastWorkflowsKey)[0].marker,'newest');
 latest=context.getWorkflows();q.pending[9].reject(Error('current workflow error'));await assert.rejects(latest,/current workflow error/);
 let before=context.refresh(),other=context.getWorkflows();q.pending[10].resolve(getQueue('independent'));q.pending[11].resolve(getWorkflow('independent'));await Promise.all([before,other]);assert.equal(context.rendered[0].id,'independent');assert.equal(JSON.parse(context.lastWorkflowsKey)[0].marker,'independent');
 before=context.refresh();other=context.getWorkflows();context.generation++;q.pending[12].resolve(getQueue('unmounted'));q.pending[13].reject(Error('old generation'));await Promise.all([before,other]);assert.equal(context.rendered[0].id,'independent');assert.equal(JSON.parse(context.lastWorkflowsKey)[0].marker,'independent');
 before=context.refresh();live=false;q.pending[14].reject(Error('unmounted'));await before;assert.equal(context.rendered[0].id,'independent');
})().catch(e=>{console.error(e);process.exitCode=1});
'''
        result = subprocess.run(['node', '-e', code, str(WEB / 'hub.js'), str(WEB / 'autonomy.js')],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
