<?php
declare(strict_types=1);
// Owner-enrolled native work metadata, never a generic filesystem/API proxy.
const WORK_LIMIT=240000;
function work_id(mixed $v):bool{return acc_id($v);}
function work_count(mixed $v):int{return is_int($v)&&$v>=0?min($v,1000000000):0;}
function work_name(mixed $v):string{
 $v=acc_str($v,240);
 // Never display absolute paths even if a malicious client supplied one.
 if(preg_match('~https?://~i',$v))return '[referência privada]';
 if(preg_match('~(?:[a-zA-Z]:[\\\\/]|\\\\\\\\|file://|(?<![[:alnum:]])/(?:[^/[:space:]]+/)+)~',$v))return '[caminho local]';
 return preg_replace('/[\x00-\x1f\x7f]/u',' ',$v)??'';
}
function work_status(mixed $v):string{return is_string($v)&&preg_match('/^[a-z_]{1,32}$/D',$v)?$v:'desconhecido';}
function work_time(mixed $v):string{return is_string($v)&&preg_match('/^[0-9T:+.Z -]{1,40}$/D',$v)?$v:'';}
function work_controls_for(string $source,array $r,bool $allowed):array{
 if(!$allowed)return [];$state=$r['status']??'';$kind=$r['kind']??'';$hold=($r['hold']??false)===true;$out=[];
 if($source==='queue'){
  if(in_array($state,['queued','running','paused','dispatching'],true))$out[]='cancel';
  if(($state==='queued'&&!$hold)||($state==='running'&&$kind==='mission'))$out[]='pause';
  if(($state==='queued'&&$hold)||($state==='paused'&&$kind==='mission'))$out[]='resume';return $out;
 }
 if($source==='mission'&&$state==='rascunho'&&($r['start_allowed']??false)===true)return ['start'];
 if($source==='mission'&&in_array($state,['planejando','executando','sintetizando','aplicando','pausada'],true))return $state==='pausada'?['cancel','resume']:['cancel','pause'];
 if($source==='operator'&&$state==='running')return ['cancel'];
 if($source==='template'&&($r['launch_allowed']??false)===true)return ['launch'];
 if($source==='workflow'&&in_array($state,['queued','running','paused','cancelling','dispatching'],true))return ['cancel'];
 return [];
}
function work_receipt(mixed $r):array{
 if(!is_array($r)||!$r)return [];
 $json=acc_task_receipt($r);$out=is_string($json)?json_decode($json,true):[];
 if(!is_array($out))return [];
 $out['artifacts_total']=max(count($out['artifacts']??[]),work_count($r['artifacts_total']??0));return $out;
}
function work_payload(string $json,bool $control):?array{
 if(strlen($json)>WORK_LIMIT||!preg_match('//u',$json))return null;
 try{$raw=json_decode($json,true,16,JSON_THROW_ON_ERROR);}catch(Throwable){return null;}
 if(!is_array($raw)||!is_array($raw['counts']??null)||!is_array($raw['queue_policy']??null)||!is_array($raw['summary']??null))return null;
 $out=['counts'=>[],'states'=>[],'queue_policy'=>[],'summary'=>[]];
 foreach(['missions','active','completed','failed','agents','agents_enabled','queue_total','queued','running','review','templates','workflows','operators'] as $key){
  if(!is_int($raw['counts'][$key]??null)||$raw['counts'][$key]<0)return null;$out['counts'][$key]=work_count($raw['counts'][$key]);
 }
 foreach(['missions','queue','operators'] as $g){$states=$raw['states'][$g]??[];if(!is_array($states))return null;$out['states'][$g]=[];foreach(array_slice($states,0,40,true) as $k=>$v)if(work_status($k)===$k)$out['states'][$g][$k]=work_count($v);}
 foreach(['enabled','paused','can_dispatch','can_computer','desktop_available'] as $k)$out['queue_policy'][$k]=($raw['queue_policy'][$k]??false)===true;
 foreach(['goals','watches','inbox','facts','spaces','artifacts','approvals','pending_actions','audit_entries'] as $k)if(is_int($raw['summary'][$k]??null)&&$raw['summary'][$k]>=0)$out['summary'][$k]=work_count($raw['summary'][$k]);
 foreach(['missions'=>'mission','agents'=>'agent','queue'=>'queue','operators'=>'operator','templates'=>'template','workflows'=>'workflow'] as $key=>$source){
  $rows=$raw[$key]??null;if(!is_array($rows)||count($rows)>100)return null;$out[$key]=[];$ids=[];
  foreach($rows as $r){
   if(!is_array($r)||!work_id($r['id']??null)||isset($ids[$r['id']]))return null;$ids[$r['id']]=true;
   $row=['id'=>$r['id']];
   if(in_array($source,['mission','queue','operator'],true))$row['title']=work_name($r['title']??'');
   else $row['name']=work_name($r['name']??'');
   if($source!=='agent'&&$source!=='template')$row['status']=work_status($r['status']??'');
   if($source==='agent')$row['enabled']=($r['enabled']??false)===true;
   if($source==='mission'||$source==='queue')$row['receipt']=work_receipt($r['receipt']??[]);
   if($source==='mission'){
     $row['start_allowed']=($r['start_allowed']??false)===true;
     $row['team']=[];foreach(array_slice(is_array($r['team']??null)?$r['team']:[],0,6) as $team)if(is_array($team))$row['team'][]=['name'=>work_name($team['name']??''),'status'=>work_status($team['status']??'')];
   }
   if($source==='queue'){$row['kind']=in_array($r['kind']??null,['mission','computer'],true)?$r['kind']:'mission';$row['hold']=($r['hold']??false)===true;$row['not_before']=is_int($r['not_before']??null)?max(0,min($r['not_before'],4102444800)):0;}
   if($source==='template'){if(!work_id($r['revision']??null))return null;$row['revision']=$r['revision'];$row['steps']=min(work_count($r['steps']??0),6);$row['launch_allowed']=($r['launch_allowed']??false)===true;}
   if($source==='workflow'){$row['steps']=min(work_count($r['steps']??0),6);$row['completed']=min(work_count($r['completed']??0),$row['steps']);}
   if(isset($r['created_at']))$row['created_at']=work_time($r['created_at']);
   if(isset($r['updated_at']))$row['updated_at']=work_time($r['updated_at']);
   $declared=is_array($r['controls']??null)?$r['controls']:[];$row['controls']=array_values(array_intersect(work_controls_for($source,$row,$control),$declared));
   $out[$key][]=$row;
  }
 }
 return $out;
}
function work_clear(int $id):void{q('DELETE FROM ph_device_work WHERE device_id=?',[$id]);}
function work_clear_user(int $uid):void{foreach(q('SELECT id FROM ph_devices WHERE user_id=?',[$uid])->fetchAll() as $d)work_clear((int)$d['id']);}
function work_state_row(int $id,string $gen):array|false{return q('SELECT revision,digest,allow_control,payload,updated FROM ph_device_work WHERE device_id=? AND generation=?',[$id,$gen])->fetch();}
function work_apply(int $id,string $gen,bool $enabled,bool $control,mixed $sync):?string{
 $prior=work_state_row($id,$gen);
 if(!$enabled){
  if($prior){work_clear($id);q("UPDATE ph_device_jobs SET delivery='rejected',message='Compartilhamento de trabalho revogado.' WHERE device_id=? AND generation=? AND kind='work_control' AND delivery IN ('pending','sent')",[$id,$gen]);}
  return null;
 }
 if(!is_array($sync)||!work_id($sync['revision']??null)||!is_string($sync['digest']??null)||!preg_match('/^[a-f0-9]{64}$/D',$sync['digest'])||($sync['control']??null)!==$control)return null;
 $rev=$sync['revision'];$digest=$sync['digest'];
 if($prior&&($prior['revision']!==$rev||!empty($prior['allow_control'])!==$control)){
  work_clear($id);$prior=false;
  q("UPDATE ph_device_jobs SET delivery='rejected',message='Autorização de trabalho mudou.' WHERE device_id=? AND generation=? AND kind='work_control' AND delivery IN ('pending','sent')",[$id,$gen]);
 }
 if(!array_key_exists('payload',$sync)){
  if(!$prior||$prior['digest']!==$digest)return null;
  q('UPDATE ph_device_work SET updated=? WHERE device_id=? AND generation=? AND revision=? AND digest=?',[time(),$id,$gen,$rev,$digest]);return $digest;
 }
 $json=$sync['payload'];if(!is_string($json)||!hash_equals(hash('sha256',$json),$digest))return null;
 $payload=work_payload($json,$control);if($payload===null)return null;
 $safe=json_encode($payload,JSON_UNESCAPED_UNICODE|JSON_INVALID_UTF8_SUBSTITUTE);
 if($safe===false||strlen($safe)>WORK_LIMIT)return null;
 if($prior&&$prior['digest']===$digest){
  q('UPDATE ph_device_work SET updated=? WHERE device_id=? AND generation=? AND revision=? AND digest=?',[time(),$id,$gen,$rev,$digest]);return $digest;
 }
 q('INSERT INTO ph_device_work (device_id,generation,revision,digest,allow_control,payload,updated) VALUES (?,?,?,?,?,?,?) ON DUPLICATE KEY UPDATE revision=VALUES(revision),digest=VALUES(digest),allow_control=VALUES(allow_control),payload=VALUES(payload),updated=VALUES(updated)',[$id,$gen,$rev,$digest,$control?1:0,$safe,time()]);
 return $digest;
}
function work_read(array $d):?array{
 if(empty($d['id'])||!work_id($d['generation']??null)||!empty($d['revoked']))return null;
 $row=work_state_row((int)$d['id'],$d['generation']);if(!$row)return null;
 $data=json_decode($row['payload'],true);if(!is_array($data))return null;
 $stale=!acc_online($d)||time()-(int)$row['updated']>=30;
 $control=!$stale&&empty($d['paused'])&&!empty($row['allow_control']);
 if(!$control)foreach(['missions','queue','operators','templates','workflows'] as $key)foreach($data[$key] as &$r)$r['controls']=[];
 unset($r);
 $last=q("SELECT id,delivery,message,created FROM ph_device_jobs WHERE device_id=? AND generation=? AND kind='work_control' ORDER BY created DESC,id DESC LIMIT 1",[(int)$d['id'],$d['generation']])->fetch();
 return $data+['revision'=>$row['revision'],'updated'=>(int)$row['updated'],'stale'=>$stale,'allow_control'=>$control,'last_control'=>$last?:null];
}
// Reject normalized impossible dates rather than silently scheduling a different day.
function work_schedule_timestamp(string $stamp):int{
 if(!preg_match('/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?(Z|[+-]\d{2}:\d{2})$/D',$stamp,$m))throw new DomainException('Informe data e hora com fuso.');
 if(!checkdate((int)$m[2],(int)$m[3],(int)$m[1])||(int)$m[4]>23||(int)$m[5]>59||($m[6]!==''&&(int)$m[6]>59))throw new DomainException('Data ou hora inválida.');
 $zone=$m[7];
 if($zone!=='Z'&&((int)substr($zone,1,2)>14||(int)substr($zone,4,2)>59||((int)substr($zone,1,2)===14&&substr($zone,4,2)!=='00')))throw new DomainException('Fuso horário inválido.');
 try{$when=new DateTimeImmutable($stamp);}catch(Throwable){throw new DomainException('Data inválida.');}
 return $when->getTimestamp();
}
function work_web_action(string $action,array $u,int $id):never{
 $rid=txt('request_id',32);$revision=txt('revision',32);
 if(!work_id($rid)||!work_id($revision))throw new DomainException('Solicitação inválida.');
 acc_tx(function()use($action,$u,$id,$rid,$revision){
  acc_lock_user((int)$u['id']);$d=acc_owned((int)$u['id'],$id,true);$work=work_read($d);
  if(!$work||!$work['allow_control']||$work['revision']!==$revision)throw new DomainException('Controle de trabalho local não autorizado ou desatualizado.');
  if($action==='device_work_mission_new'){
   $objective=txt('objective',12000);$title=txt('title',100,false);
   $p=['source'=>'mission','target'=>'','operation'=>'new','revision'=>$revision,'title'=>$title,'objective'=>$objective];
  }elseif($action==='device_work_enqueue'){
   $kind=txt('kind',20);$objective=txt('objective',12000);$stamp=txt('not_before',40,false);
   if(!in_array($kind,['mission','computer'],true)||empty($work['queue_policy'][$kind==='computer'?'can_computer':'can_dispatch']))throw new DomainException('Fila não autorizada.');
   if($stamp!==''){
    if(work_schedule_timestamp($stamp)>time()+366*86400)throw new DomainException('Data fora do limite.');
   }
   $p=['source'=>'queue','target'=>'','operation'=>'enqueue','revision'=>$revision,'kind'=>$kind,'objective'=>$objective,'not_before'=>$stamp];
  }else{
   $source=txt('source',20);$target=txt('target',32);$op=txt('operation',20);
   $map=['mission'=>'missions','queue'=>'queue','operator'=>'operators','template'=>'templates','workflow'=>'workflows'];
   if(!isset($map[$source])||!work_id($target))throw new DomainException('Controle inválido.');
   $row=null;foreach($work[$map[$source]] as $r)if($r['id']===$target){$row=$r;break;}
   if(!$row||!in_array($op,$row['controls'],true))throw new DomainException('Controle não disponível.');
   $p=['source'=>$source,'target'=>$target,'operation'=>$op,'revision'=>$revision];
   if($source==='template'&&$op==='launch'){$tr=txt('template_revision',32);if($tr!==$row['revision'])throw new DomainException('Modelo alterado. Atualize.');$p['template_revision']=$tr;}
  }
  $payload=json_encode($p,JSON_UNESCAPED_UNICODE);if(!is_string($payload)||strlen($payload)>50000)throw new DomainException('Solicitação inválida.');
  $old=q('SELECT kind,objective FROM ph_device_jobs WHERE id=? AND device_id=? AND generation=?',[$rid,$id,$d['generation']])->fetch();
  if($old){if($old['kind']!=='work_control'||$old['objective']!==$payload)throw new DomainException('Identificador reutilizado.');return;}
  q("UPDATE ph_device_jobs SET delivery='expired',message='Sem confirmação; confira a Central.' WHERE device_id=? AND generation=? AND kind='work_control' AND delivery IN ('pending','sent') AND created<?",[$id,$d['generation'],time()-90]);
  if((int)q("SELECT COUNT(*) FROM ph_device_jobs WHERE device_id=? AND generation=? AND delivery IN ('pending','sent')",[$id,$d['generation']])->fetchColumn()>=10)throw new DomainException('Fila de envio cheia.');
  q('INSERT INTO ph_device_jobs (id,device_id,generation,kind,objective,created) VALUES (?,?,?,?,?,?)',[$rid,$id,$d['generation'],'work_control',$payload,time()]);
 });
 notice('Solicitação registrada. Aguarde confirmação da Central.');
 if(PHP_SAPI!=='cli'){
  $panel=$action==='device_work_enqueue'||in_array($_POST['source']??'', ['queue','template','workflow'],true);
  $tab=in_array($_POST['source']??'', ['template','workflow'],true)?'&tab=modelos':'';
  header('Location: /?view=operation&device='.$id.($panel?'&panel=fila'.$tab:'&mode=mission'),true,303);exit;
 }go('operation',$id);
}
