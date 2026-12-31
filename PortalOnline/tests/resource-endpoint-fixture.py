"""Actual PHP resource state JSON entry point with scoped synthetic SQL; no live DB."""
import json,os,subprocess,shutil,tempfile
from pathlib import Path
here=Path(__file__).resolve().parents[1]
php=os.getenv('PHP_BIN','php')
with tempfile.TemporaryDirectory(prefix='paty-resource-endpoint-') as tmp:
 root=Path(tmp);(root/'public').mkdir();(root/'storage').mkdir()
 shutil.copy(here/'public/device-settings.php',root/'public/device-settings.php')
 for file in ('settings-sync.php','settings-upload.php','settings-permissions-view.php','mobile-shell.php'):
  shutil.copy(here/'storage'/file,root/'storage'/file)
 (root/'storage/portal.php').write_text(r'''<?php
 function portal_headers(){}function portal_session(){$_SESSION=['csrf'=>'QA'];}
 function user(){return ['id'=>(int)($_GET['owner']??1),'role'=>'client'];}
 function entitlement($u){return true;}
 function e($s){return htmlspecialchars((string)$s);}
 function fixture($data=false){return new class($data){function __construct(private $data){}function fetch(){return $this->data;}};}
 function q($sql,$p){
   $id=(int)$_GET['device'];$uid=(int)($_GET['owner']??1);$d=acc_owned($uid,$id);
   $gen=$d['generation'];$updated=time()-(!empty($_GET['stale'])?90:0);
   if(str_starts_with($sql,'SELECT s.revision,s.updated,s.instruction_revision')){
     if($p!==[$uid,$id])throw new RuntimeException('wrong tenant');
     return fixture(['revision'=>str_repeat('e',64),'updated'=>$updated,'instruction_revision'=>hash('sha256',''),'instruction_total'=>0,'instruction_received'=>0]);
   }
   if(str_starts_with($sql,'SELECT j.id,j.delivery,j.job_status')){
     if($p!==[$uid,$id])throw new RuntimeException('wrong tenant');
     return fixture(false);
   }
   if(str_starts_with($sql,'SELECT JSON_EXTRACT(s.values_json')){
     if($p!==[$uid,$id,$gen])throw new RuntimeException('wrong tenant/generation');
     $values=['resources'=>[['id'=>'voice','title'=>'Voz local','state'=>'available','approx_mb'=>100,'can_install'=>true,'installed'=>false,'private'=>'PRIVATE_PATH']],
     'resource_activity'=>['request_id'=>str_repeat('a',32),'id'=>'voice','status'=>'running','phase'=>'downloading','progress'=>25,'scope'=>'arquivo atual','downloaded_bytes'=>25,'total_bytes'=>100,'local_job'=>'PRIVATE_HANDLE'],
     'instructions'=>'PRIVATE_INSTRUCTIONS','providers'=>[['secret'=>'PRIVATE_PROVIDER']]];
     return fixture(['resources_json'=>json_encode($values['resources']),'activity_json'=>json_encode($values['resource_activity']),'updated'=>$updated]);
   }
   if(str_starts_with($sql,'SELECT p.payload FROM ph_device_jobs')){
     if($p!==[$uid,$id,$gen,str_repeat('a',32)])throw new RuntimeException('wrong tenant/generation');
     return fixture($id===11?['payload'=>'{"id":"voice"}']:false);
   }
   throw new RuntimeException('unexpected query');
 }
 ''')
 (root/'storage/account-devices.php').write_text(r'''<?php
 function acc_id($v){return is_string($v)&&preg_match('/^[a-f0-9]{32}$/D',$v)===1;}
 function acc_online($d){return $d['active']&&!$d['revoked'];}
 function acc_update_terminal($j){return false;}
 function acc_owned($uid,$id,$lock=false){
   if($uid!==1||!in_array($id,[11,12],true))throw new DomainException('Computador indisponível.');
   return ['id'=>$id,'generation'=>str_repeat($id===11?'1':'2',32),'active'=>empty($_GET['offline']),'revoked'=>!empty($_GET['revoked']),'paused'=>!empty($_GET['paused']),'allow_settings'=>empty($_GET['no_grant'])];
 }
 ''')
 def request(**kw):
  data=dict(device='11',state='1',resources='1',**kw) if not {'device','state','resources'}&kw.keys() else dict({'device':'11','state':'1','resources':'1'},**kw)
  script='$_GET=json_decode($argv[1],true);$_SERVER["REQUEST_METHOD"]="GET";require $argv[2];'
  result=subprocess.check_output([php,'-n','-r',script,json.dumps(data),str(root/'public/device-settings.php')],text=True)
  assert 'PRIVATE_' not in result
  return json.loads(result)
 a=request();assert a['ok'] and a['resource_view']['fresh'] and a['resource_view']['activity']['progress']==25
 assert 'request_id' not in a['resource_view']['activity']
 b=request(device='12');assert b['ok'] and b['resource_view']['activity'] is None
 assert request(owner='2')['ok'] is False
 assert request(revoked='1')['ok'] is False
 assert not request(no_grant='1')['resource_view']['available']
 assert not request(offline='1')['resource_view']['fresh']
 assert not request(paused='1')['resource_view']['fresh']
 assert not request(stale='1')['resource_view']['fresh']
 assert 'resource_view' not in request(resources='0')
 print('PASS actual PHP resource state endpoint: scoped account/device receipts, stale/offline/paused/default grants, no private values and opt-in query')
