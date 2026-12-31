<?php
declare(strict_types=1);
// Actual settings protocol functions with a deterministic scoped SQL double.
require __DIR__.'/../storage/settings-sync.php';require __DIR__.'/../storage/settings-upload.php';
function acc_id(mixed $v):bool{return is_string($v)&&preg_match('/^[a-f0-9]{32}$/D',$v)===1;}
function acc_str(mixed $v,int $max):string{if(!is_string($v)||!preg_match('//u',$v))return ''; $v=substr($v,0,$max);while($v!==''&&!preg_match('//u',$v))$v=substr($v,0,-1);return $v;}
function entitlement(array $u):bool{return $u['role']==='client';}function acc_online(array $d):bool{return (bool)$d['active'];}function acc_update_terminal(array $j):bool{return in_array($j['delivery'],['rejected','expired','cancelled'],true)||in_array($j['job_status'],['completed','failed','interrupted'],true);}
function check(bool $b,string $s):void{if(!$b)throw new RuntimeException($s);echo "PASS $s\n";}function rejects(callable $f,string $s):void{try{$f();}catch(DomainException){check(true,$s);return;}throw new RuntimeException($s);}
function result(mixed $v=false):object{return new class($v){function __construct(private mixed $v){}function fetch():mixed{return $this->v;}function fetchColumn():mixed{return $this->v;}function fetchAll():array{return $this->v?:[];}};}
$cache=[];$jobs=[];$payloads=[];$uploads=[];$devices=[];
function q(string $s,array $p=[]):object{global $cache,$jobs,$payloads,$uploads,$devices;
 if(str_starts_with($s,'INSERT INTO ph_device_settings (')){$k=$p[0].':'.$p[1];$cache[$k]=array_replace($cache[$k]??['instruction_revision'=>'','instruction_total'=>0,'instruction_received'=>0,'instruction_text'=>''],array_combine(['device_id','generation','revision','values_json','updated'],$p));return result();}
 if(str_starts_with($s,'SELECT instruction_revision'))return result($cache[$p[0].':'.$p[1]]??false);
 if(str_starts_with($s,'SELECT instruction_text'))return result($cache[$p[0].':'.$p[1]]['instruction_text']??false);
 if(str_starts_with($s,'UPDATE ph_device_settings SET instruction_revision=')){$k=$p[3].':'.$p[4];$cache[$k]=array_replace($cache[$k],['instruction_revision'=>$p[0],'instruction_total'=>$p[1],'instruction_received'=>0,'instruction_text'=>$p[2]]);return result();}
 if(str_starts_with($s,'UPDATE ph_device_settings SET instruction_received=?')){$k=$p[2].':'.$p[3];$cache[$k]=array_replace($cache[$k],['instruction_received'=>$p[0],'instruction_text'=>$p[1]]);return result();}
 if(str_starts_with($s,'UPDATE ph_device_settings SET instruction_received=0')){$k=$p[1].':'.$p[2];$cache[$k]['instruction_received']=0;$cache[$k]['instruction_text']=$p[0];return result();}
 if(str_starts_with($s,'SELECT s.revision,s.updated,s.instruction_revision')){$d=$devices[$p[1]]??null;$r=$d&&$d['user_id']===$p[0]&&!empty($d['allow_settings'])?($cache[$p[1].':'.$d['generation']]??false):false;return result($r?array_intersect_key($r,array_flip(['revision','updated','instruction_revision','instruction_total','instruction_received'])):false);}
 if(str_starts_with($s,'SELECT JSON_EXTRACT(s.values_json')){$d=$devices[$p[1]]??null;$r=$d&&$d['user_id']===$p[0]&&$d['generation']===$p[2]&&!$d['revoked']&&!empty($d['allow_settings'])?($cache[$p[1].':'.$d['generation']]??false):false;if(!$r)return result(false);$v=json_decode($r['values_json'],true);return result(['resources_json'=>json_encode($v['resources']??[]),'activity_json'=>json_encode($v['resource_activity']??null),'updated'=>$r['updated']]);}
 if(str_starts_with($s,'SELECT p.payload FROM ph_device_jobs')){$d=$devices[$p[1]]??null;$j=$jobs[$p[3]]??null;$v=$payloads[$p[3]]??null;return result($d&&$j&&$v&&$d['user_id']===$p[0]&&$d['generation']===$p[2]&&!$d['revoked']&&!empty($d['allow_settings'])&&$j['device_id']===$p[1]&&$j['generation']===$p[2]&&$j['kind']==='settings'&&$j['delivery']==='accepted'&&$v['section']==='resource_download'?['payload'=>$v['payload']]:false);}
 if(str_starts_with($s,'SELECT s.* FROM ph_device_settings')){$d=$devices[$p[1]]??null;return result($d&&$d['user_id']===$p[0]&&!empty($d['allow_settings'])?($cache[$p[1].':'.$d['generation']]??false):false);}
 if(str_starts_with($s,'SELECT j.id,j.kind,j.generation,p.section')){$j=$jobs[$p[0]]??null;return result($j&&$j['device_id']===$p[1]?$j+($payloads[$p[0]]??[]):false);}
 if(str_starts_with($s,'UPDATE ph_device_jobs SET delivery='))return result();
 if(str_starts_with($s,'SELECT id,delivery,job_status FROM ph_device_jobs')){$r=array_values(array_filter($jobs,fn($j)=>$j['device_id']===$p[0]&&$j['generation']===$p[1]&&in_array($j['delivery'],['pending','sent','accepted'],true)&&!settings_terminal($j)));return result($r?end($r):false);}
 if(str_starts_with($s,'INSERT INTO ph_device_jobs')){$jobs[$p[0]]=array_combine(['id','device_id','generation','kind','objective','created'],$p)+['delivery'=>'pending','job_status'=>''];return result();}
 if(str_starts_with($s,'INSERT INTO ph_device_settings_payloads')){$payloads[$p[0]]=array_combine(['job_id','section','expected_revision','payload'],$p);return result();}
 if(str_starts_with($s,'SELECT p.section,p.expected_revision,OCTET_LENGTH')){$j=$jobs[$p[2]]??null;$payload=$payloads[$p[2]]??null;if(!$j||!$payload||$j['device_id']!==$p[3]||$j['generation']!==$p[4]||!in_array($j['delivery'],['sent','accepted'],true))return result(false);$text=$payload['payload'];return result(['section'=>$payload['section'],'expected_revision'=>$payload['expected_revision'],'total'=>strlen($text),'sha256'=>hash('sha256',$text),'chunk'=>substr($text,$p[0]-1,$p[1])]+$j);}
 if(str_starts_with($s,'SELECT j.id FROM ph_device_jobs j JOIN ph_device_settings_payloads')){$j=$jobs[$p[0]]??null;$v=$payloads[$p[0]]??null;return result($j&&$v&&$j['device_id']===$p[1]&&$j['generation']===$p[2]&&$j['kind']==='settings'&&$v['section']==='instructions'&&$v['expected_revision']===$p[3]?$j['id']:false);}
 if(str_starts_with($s,'SELECT * FROM ph_device_settings_uploads')){$r=$uploads[$p[0]]??null;return result($r&&$r['device_id']===$p[1]&&$r['generation']===$p[2]?$r:false);}
 if(str_starts_with($s,'INSERT INTO ph_device_settings_uploads')){$uploads[$p[0]]=array_combine(['upload_id','device_id','generation','expected_revision','sha256','total','text','created'],$p)+['received'=>0];return result();}
 if(str_starts_with($s,'UPDATE ph_device_settings_uploads')){$r=&$uploads[$p[3]];$r['received']=$p[0];$r['text']=$p[1];$r['created']=$p[2];return result();}
 if(str_starts_with($s,'DELETE FROM ph_device_settings_uploads WHERE upload_id')){unset($uploads[$p[0]]);return result();}
 if(str_starts_with($s,'DELETE FROM ph_device_settings_uploads WHERE device_id')){foreach($uploads as $k=>$r)if($r['device_id']===$p[0]&&(count($p)===1||$r['created']<$p[1]))unset($uploads[$k]);return result();}
 if(str_starts_with($s,'DELETE FROM ph_device_settings WHERE device_id')){foreach($cache as $k=>$r)if($r['device_id']===$p[0])unset($cache[$k]);return result();}
 if(str_starts_with($s,'DELETE FROM ph_device_jobs WHERE device_id')){foreach($jobs as $k=>$r)if($r['device_id']===$p[0]&&$r['kind']==='settings'){unset($jobs[$k],$payloads[$k]);}return result();}
 throw new RuntimeException($s);
}
function fixture_values():array{return ['appearance'=>['theme'=>'teal','look'=>'orb','voiceMode'=>'local','localVoice'=>'pf_dora','realtimeVoice'=>'marin','voiceStyle'=>'natural','voiceMaturity'=>'neutral','rate'=>1.0,'brainMode'=>'local'],'startup'=>['enabled'=>false,'available'=>true,'status'=>'Disponível'],'local'=>['auto_prepare'=>true,'model'=>'local:1b','models'=>['local:1b']],'pilot'=>['enabled'=>false,'block_apps'=>false,'block_browser'=>false,'excluded_roots'=>[]],'providers'=>[['id'=>str_repeat('a',32),'name'=>'QA','adapter'=>'openai','model'=>'qa-model','model_mode'=>'manual','model_policy'=>'free_first','max_tokens'=>4096,'timeout'=>60,'has_secret'=>true,'connection_status'=>'online','secret'=>'NEVER_EXPORT_QA','url'=>'https://invalid.example']],'resources'=>[['id'=>'voice','title'=>'Voz local','state'=>'available','approx_mb'=>100,'can_install'=>true]],'queue'=>['enabled'=>true,'paused'=>false,'allow_computer'=>false],'security'=>['enabled'=>false],'update'=>['enabled'=>true],'memory'=>[['id'=>str_repeat('b',32),'text'=>'Memória QA','enabled'=>true,'pinned'=>false]],'agents'=>[['id'=>str_repeat('c',32),'name'=>'Agente QA','role'=>'Organizar tarefas','provider_id'=>null,'enabled'=>true]]];}
$v=fixture_values();$rev=str_repeat('e',64);$g=str_repeat('1',32);$g2=str_repeat('2',32);$u=['id'=>1,'role'=>'client'];$u2=['id'=>2,'role'=>'client'];$d=['id'=>11,'user_id'=>1,'generation'=>$g,'active'=>1,'paused'=>0,'revoked'=>0,'allow_settings'=>1];$d2=['id'=>22,'user_id'=>2,'generation'=>$g2,'active'=>1,'paused'=>0,'revoked'=>0,'allow_settings'=>1];$devices=[11=>$d,22=>$d2];
$full=str_repeat('🙂',2000000);$sha=hash('sha256',$full);$total=strlen($full);$b=['revision'=>$rev,'values'=>$v];
for($offset=0;$offset<$total;$offset+=100000){$page=$b+['instructions'=>['revision'=>$sha,'total'=>$total,'offset'=>$offset,'text'=>substr($full,$offset,100000)]];if(!settings_sync(11,$g,$page))throw new RuntimeException('ACK failed');if($offset===100000)check(settings_sync(11,$g,$page),'duplicate UTF8 page acknowledged');}
check($cache['11:'.$g]['instruction_text']===$full&&$cache['11:'.$g]['instruction_received']===8000000,'2 million Unicode characters mirrored byte-exact');
check(!str_contains($cache['11:'.$g]['values_json'],'NEVER_EXPORT_QA')&&!str_contains($cache['11:'.$g]['values_json'],'invalid.example'),'provider secrets and URLs never cached');
check(!settings_cache($u2,$d),'foreign account cannot access settings');$meta=settings_cache_meta($u,$d);check(settings_meta_full($meta)&&!isset($meta['instruction_text'],$meta['values_json']),'status metadata omits 8MB instructions and cached values');
$invalid=$b+['instructions'=>['revision'=>str_repeat('f',64),'total'=>5,'offset'=>2,'text'=>'abc']];check(!settings_sync(22,$g2,$invalid),'out-of-order page denied');
$invalid=$b+['instructions'=>['revision'=>str_repeat('f',64),'total'=>3,'offset'=>0,'text'=>'abc']];check(!settings_sync(22,$g2,$invalid),'invalid SHA denied');$emptyInvalid=$b+['instructions'=>['revision'=>str_repeat('a',64),'total'=>0,'offset'=>0,'text'=>'']];check(!settings_sync(22,$g2,$emptyInvalid)&&!settings_sync(22,$g2,$emptyInvalid),'invalid empty SHA never ACKs on retry');$emptyValid=$b+['instructions'=>['revision'=>hash('sha256',''),'total'=>0,'offset'=>0,'text'=>'']];check(settings_sync(22,$g2,$emptyValid)&&settings_sync(22,$g2,$emptyValid),'valid empty instructions and duplicate ACK');
rejects(fn()=>settings_payload('pilot_rules',['enabled'=>true,'block_apps'=>false,'block_browser'=>false,'excluded_roots'=>[]],$v),'new pilot grant denied');
rejects(fn()=>settings_payload('provider_options',['id'=>$v['providers'][0]['id'],'model'=>'a','model_mode'=>'manual','model_policy'=>'free_first','max_tokens'=>1,'timeout'=>5,'secret'=>'x'],$v),'arbitrary secret field rejected');
rejects(fn()=>settings_payload('provider_test',['id'=>$v['providers'][0]['id'],'confirmed'=>false],$v),'paid provider test requires confirmation');
rejects(fn()=>settings_payload('memory_save',['text'=>str_repeat('a',501),'enabled'=>true,'pinned'=>false],$v),'memory save length bound');
rejects(fn()=>settings_queue_locked($u,$d,str_repeat('a',32),'appearance',str_repeat('f',64),$v['appearance']),'stale revision rejected');
$upload=str_repeat('9',32);for($offset=0;$offset<$total;$offset+=100000){$x=settings_upload_locked($u,$d,['action'=>'instruction_chunk','upload_id'=>$upload,'expected_revision'=>$sha,'sha256'=>$sha,'total'=>$total,'offset'=>$offset,'text'=>substr($full,$offset,100000)]);if($x['received']!==$offset+100000)throw new RuntimeException('Upload mismatch');}
settings_upload_locked($u,$d,['action'=>'instruction_commit','upload_id'=>$upload,'expected_revision'=>$sha]);$again=settings_upload_locked($u,$d,['action'=>'instruction_commit','upload_id'=>$upload,'expected_revision'=>$sha]);check($again['request_id']===$upload&&count($jobs)===1,'lost commit response retry does not queue another job');check($jobs[$upload]['objective']==='settings'&&$jobs[$upload]['kind']==='settings'&&json_decode($payloads[$upload]['payload'],true)['text']===$full,'2M Unicode upload queued fixed typed payload byte-exact');
rejects(fn()=>settings_fetch($d,['request_id'=>$upload,'offset'=>0]),'undelivered payload cannot fetch');$jobs[$upload]['delivery']='accepted';
rejects(fn()=>settings_fetch($d2,['request_id'=>$upload,'offset'=>0]),'foreign device payload fetch denied');
$got='';for($off=0;;){$p=settings_fetch($d,['request_id'=>$upload,'offset'=>$off]);$got.=$p['text'];$off+=strlen($p['text']);if($off===$p['total'])break;}
check(hash('sha256',$got)===$p['sha256']&&json_decode($got,true)['text']===$full,'authenticated fetch exact UTF8 chunks and full SHA');
$sameSecond=str_repeat('f',32);$jobs[$sameSecond]=array_replace($jobs[$upload],['id'=>$sameSecond,'delivery'=>'accepted','job_status'=>'completed']);rejects(fn()=>settings_queue_locked($u,$d,str_repeat('8',32),'appearance',$rev,$v['appearance']),'same-second terminal row cannot hide active configuration');unset($jobs[$sameSecond]);
settings_clear(11);check(!isset($cache['11:'.$g],$jobs[$upload],$payloads[$upload])&&isset($cache['22:'.$g2]),'opt-out purge only owned device cache/payload');

// Scoped resource status: legacy clients, explicit prepare only, measured
// receipts, no job handle/raw diagnostics, stale and unauthorized devices.
$legacy=settings_resource_rows($v['resources'])[0];
check($legacy['installed']===null&&$legacy['can_repair']===false,'older inventory keeps unknown installation metadata');
$rid=str_repeat('7',32);$resource=['id'=>'voice','title'=>'Voz local','state'=>'available','approx_mb'=>100,'can_install'=>true,'installed'=>false,'path'=>'SECRET_PATH'];
$activity=['request_id'=>$rid,'id'=>'voice','status'=>'running','phase'=>'downloading','progress'=>48,'scope'=>'arquivo atual','downloaded_bytes'=>48,'total_bytes'=>100,'local_job'=>'LOCAL_JOB_PRIVATE','message'=>'PRIVATE_LOG'];
$resValues=array_replace($v,['resources'=>[$resource],'resource_activity'=>$activity]);
settings_sync(11,$g,['revision'=>$rev,'values'=>$resValues]);$view=settings_resource_read($u,$d);
check($view['activity']===null&&$view['resources'][0]['installed']===false,'unmatched receipt suppressed, installed metadata mirrored');
check(!str_contains($cache['11:'.$g]['values_json'],'SECRET_PATH')&&!str_contains($cache['11:'.$g]['values_json'],'LOCAL_JOB_PRIVATE')&&!str_contains($cache['11:'.$g]['values_json'],'PRIVATE_LOG'),'resource cache excludes paths, local handles and logs');
rejects(fn()=>settings_queue_locked($u,$d,$rid,'resource_download',$rev,['id'=>'voice','confirmed'=>false]),'resource installation requires explicit confirmation');
settings_queue_locked($u,$d,$rid,'resource_download',$rev,['id'=>'voice','confirmed'=>true]);settings_queue_locked($u,$d,$rid,'resource_download',$rev,['id'=>'voice','confirmed'=>true]);
check(count($jobs)===1,'duplicate prepare request does not create a second job');
check(settings_resource_read($u,$d)['activity']===null,'pending request not treated as confirmed progress');
$jobs[$rid]['delivery']='accepted';$jobs[$rid]['job_status']='running';
$view=settings_resource_read($u,$d);
check($view['fresh']&&$view['activity']['progress']===48&&!isset($view['activity']['request_id']),'exact portal receipt exposes measured scope but no request or local handle');
check(settings_resource_read($u2,$d)['available']===false,'other account cannot poll resource inventory');
settings_sync(22,$g2,['revision'=>$rev,'values'=>$resValues]);
check(settings_resource_read($u2,$d2)['activity']===null,'receipt cannot cross device or generation');
check(settings_resource_read($u,array_replace($d,['generation'=>$g2]))['available']===false,'stale generation cannot poll newer cache');
check(!settings_resource_read($u,array_replace($d,['active'=>0]))['fresh'],'offline resource inventory explicitly stale');
check(!settings_resource_read($u,array_replace($d,['paused'=>1]))['fresh'],'paused resource inventory explicitly stale');
check(!settings_resource_read($u,array_replace($d,['allow_settings'=>0]))['available'],'default-disabled grant reveals no resource data');
$cache['11:'.$g]['updated']=time()-70;
check(!settings_resource_read($u,$d)['fresh'],'old inventory explicitly stale even after heartbeat');
rejects(fn()=>settings_queue_locked($u,$d,str_repeat('6',32),'resource_download',$rev,['id'=>'voice','confirmed'=>true]),'stale inventory cannot queue a new preparation');
$bad=$activity;$bad['scope']='PRIVATE_PATH';$bad['progress']=200;
check(settings_resource_activity($bad)['progress']===null,'invalid or unmeasured progress is indeterminate');
$bad=$activity;$bad['id']='vision';check(settings_resource_receipt($u,$d,settings_resource_activity($bad))===null,'receipt cannot be reassigned to another resource');
$bad=$resource;$bad['state']='ready';check(!settings_resource_rows([$bad])[0]['can_install'],'ready resource has no download action');
$bad['state']='verification_failed';$bad['can_repair']=true;
check(settings_resource_rows([$bad])[0]['can_repair']&&!settings_resource_rows([$bad])[0]['can_install'],'repair indication does not grant preparation');
rejects(fn()=>settings_payload('resource_cancel',['id'=>'voice','confirmed'=>true],$resValues),'no remote cancellation loophole');
