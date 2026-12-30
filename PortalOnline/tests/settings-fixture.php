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
 if(str_starts_with($s,'SELECT s.* FROM ph_device_settings')){$d=$devices[$p[1]]??null;return result($d&&$d['user_id']===$p[0]&&!empty($d['allow_settings'])?($cache[$p[1].':'.$d['generation']]??false):false);}
 if(str_starts_with($s,'SELECT j.id,j.kind,j.generation,p.section')){$j=$jobs[$p[0]]??null;return result($j&&$j['device_id']===$p[1]?$j+($payloads[$p[0]]??[]):false);}
 if(str_starts_with($s,'UPDATE ph_device_jobs SET delivery='))return result();
 if(str_starts_with($s,'SELECT id,delivery,job_status FROM ph_device_jobs')){$r=array_values(array_filter($jobs,fn($j)=>$j['device_id']===$p[0]&&$j['generation']===$p[1]&&in_array($j['delivery'],['pending','sent','accepted'],true)));return result($r?end($r):false);}
 if(str_starts_with($s,'INSERT INTO ph_device_jobs')){$jobs[$p[0]]=array_combine(['id','device_id','generation','kind','objective','created'],$p)+['delivery'=>'pending','job_status'=>''];return result();}
 if(str_starts_with($s,'INSERT INTO ph_device_settings_payloads')){$payloads[$p[0]]=array_combine(['job_id','section','expected_revision','payload'],$p);return result();}
 if(str_starts_with($s,'SELECT p.section,p.expected_revision,p.payload')){$j=$jobs[$p[0]]??null;return result($j&&$j['device_id']===$p[1]&&$j['generation']===$p[2]&&in_array($j['delivery'],['sent','accepted'],true)?$payloads[$p[0]]+$j:false);}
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
check(!settings_cache($u2,$d),'foreign account cannot access settings');
$invalid=$b+['instructions'=>['revision'=>str_repeat('f',64),'total'=>5,'offset'=>2,'text'=>'abc']];check(!settings_sync(22,$g2,$invalid),'out-of-order page denied');
$invalid=$b+['instructions'=>['revision'=>str_repeat('f',64),'total'=>3,'offset'=>0,'text'=>'abc']];check(!settings_sync(22,$g2,$invalid),'invalid SHA denied');
rejects(fn()=>settings_payload('pilot_rules',['enabled'=>true,'block_apps'=>false,'block_browser'=>false,'excluded_roots'=>[]],$v),'new pilot grant denied');
rejects(fn()=>settings_payload('provider_options',['id'=>$v['providers'][0]['id'],'model'=>'a','model_mode'=>'manual','model_policy'=>'free_first','max_tokens'=>1,'timeout'=>5,'secret'=>'x'],$v),'arbitrary secret field rejected');
rejects(fn()=>settings_payload('provider_test',['id'=>$v['providers'][0]['id'],'confirmed'=>false],$v),'paid provider test requires confirmation');
rejects(fn()=>settings_payload('memory_save',['text'=>str_repeat('a',501),'enabled'=>true,'pinned'=>false],$v),'memory save length bound');
rejects(fn()=>settings_queue_locked($u,$d,str_repeat('a',32),'appearance',str_repeat('f',64),$v['appearance']),'stale revision rejected');
$upload=str_repeat('9',32);for($offset=0;$offset<$total;$offset+=100000){$x=settings_upload_locked($u,$d,['action'=>'instruction_chunk','upload_id'=>$upload,'expected_revision'=>$sha,'sha256'=>$sha,'total'=>$total,'offset'=>$offset,'text'=>substr($full,$offset,100000)]);if($x['received']!==$offset+100000)throw new RuntimeException('Upload mismatch');}
settings_upload_locked($u,$d,['action'=>'instruction_commit','upload_id'=>$upload,'expected_revision'=>$sha]);check($jobs[$upload]['objective']==='settings'&&$jobs[$upload]['kind']==='settings'&&json_decode($payloads[$upload]['payload'],true)['text']===$full,'2M Unicode upload queued fixed typed payload byte-exact');
rejects(fn()=>settings_fetch($d,['request_id'=>$upload,'offset'=>0]),'undelivered payload cannot fetch');$jobs[$upload]['delivery']='accepted';
rejects(fn()=>settings_fetch($d2,['request_id'=>$upload,'offset'=>0]),'foreign device payload fetch denied');
$got='';for($off=0;;){$p=settings_fetch($d,['request_id'=>$upload,'offset'=>$off]);$got.=$p['text'];$off+=strlen($p['text']);if($off===$p['total'])break;}
check(hash('sha256',$got)===$p['sha256']&&json_decode($got,true)['text']===$full,'authenticated fetch exact UTF8 chunks and full SHA');
rejects(fn()=>settings_queue_locked($u,$d,str_repeat('8',32),'appearance',$rev,$v['appearance']),'duplicate active configuration denied');
settings_clear(11);check(!isset($cache['11:'.$g],$jobs[$upload],$payloads[$upload])&&isset($cache['22:'.$g2]),'opt-out purge only owned device cache/payload');
