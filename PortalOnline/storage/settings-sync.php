<?php
declare(strict_types=1);
const SETTINGS_CHUNK=100000;
const SETTINGS_TEXT_MAX=8000000;
const SETTINGS_PAYLOAD_MAX=12100000;
function settings_hash(mixed $v):bool{return is_string($v)&&preg_match('/^[a-f0-9]{64}$/D',$v)===1;}
function settings_json(array $v):string{return json_encode($v,JSON_UNESCAPED_UNICODE|JSON_UNESCAPED_SLASHES|JSON_THROW_ON_ERROR);}
function settings_str(mixed $v,int $max):string{if(!is_string($v)||strlen($v)>$max||!preg_match('//u',$v))throw new DomainException('Texto de configuração inválido.');return $v;}
function settings_bool(mixed $v):bool{if(!is_bool($v))throw new DomainException('Opção de configuração inválida.');return $v;}
function settings_int(mixed $v,int $min,int $max):int{if(!is_int($v)||$v<$min||$v>$max)throw new DomainException('Número de configuração inválido.');return $v;}
function settings_choice(mixed $v,array $options):string{if(!is_string($v)||!in_array($v,$options,true))throw new DomainException('Opção de configuração inválida.');return $v;}
function settings_id(mixed $v):string{if(!is_string($v)||!preg_match('/^[A-Za-z0-9_-]{1,100}$/D',$v))throw new DomainException('Identificador de configuração inválido.');return $v;}
function settings_list(mixed $v,int $max):array{if(!is_array($v)||!array_is_list($v)||count($v)>$max)throw new DomainException('Lista de configuração inválida.');return $v;}
function settings_fields(mixed $v,array $keys):array{if(!is_array($v)||array_diff(array_keys($v),$keys)||array_diff($keys,array_keys($v)))throw new DomainException('Campos de configuração inválidos.');return $v;}
function settings_appearance(array $v):array{
  $choices=['theme'=>['teal','blue','violet','amber','rose'],'look'=>['orb','humanoid'],'voiceMode'=>['local','realtime'],'localVoice'=>['pf_dora','pm_alex','pm_santa'],'realtimeVoice'=>['marin','cedar','alloy','ash','ballad','coral','echo','sage','shimmer','verse'],'voiceStyle'=>['natural','warm','calm','direct','energetic'],'voiceMaturity'=>['neutral','young_adult','mature_adult'],'brainMode'=>['auto','local','online']];$o=[];
  foreach($choices as $k=>$opts)$o[$k]=settings_choice($v[$k]??null,$opts);$rate=$v['rate']??null;if(!is_int($rate)&&!is_float($rate)||$rate<.75||$rate>1.5)throw new DomainException('Velocidade inválida.');$o['rate']=$rate;return $o;
}
function settings_pilot(array $v):array{return ['enabled'=>settings_bool($v['enabled']??null),'block_apps'=>settings_bool($v['block_apps']??null),'block_browser'=>settings_bool($v['block_browser']??null),'excluded_roots'=>array_map(fn($x)=>settings_str($x,16384),settings_list($v['excluded_roots']??null,80))];}
function settings_provider(array $v):array{return ['id'=>settings_id($v['id']??null),'model'=>settings_str($v['model']??null,800),'model_mode'=>settings_choice($v['model_mode']??null,['auto','manual']),'model_policy'=>settings_choice($v['model_policy']??null,['free_first','free_only','value']),'max_tokens'=>settings_int($v['max_tokens']??null,1,65536),'timeout'=>settings_int($v['timeout']??null,5,90)];}
function settings_memory(array $v,bool $save=false):array{$out=['text'=>settings_str($v['text']??null,16000),'enabled'=>settings_bool($v['enabled']??null),'pinned'=>settings_bool($v['pinned']??null)];if(preg_match_all('/./us',$out['text'])>($save?500:4000)||$save&&trim($out['text'])==='')throw new DomainException('Memória extensa demais.');if(!$save||isset($v['id']))$out['id']=settings_id($v['id']??null);return $out;}
function settings_agent(array $v,bool $save=false):array{$out=['name'=>settings_str($v['name']??null,400),'role'=>settings_str($v['role']??null,40000),'provider_id'=>($v['provider_id']??null)===null?null:settings_id($v['provider_id']),'enabled'=>settings_bool($v['enabled']??null)];if(preg_match_all('/./us',$out['role'])>10000||preg_match_all('/./us',$out['name'])>100||$save&&(trim($out['name'])===''||trim($out['role'])===''))throw new DomainException('Especialidade extensa demais.');if(!$save||isset($v['id']))$out['id']=settings_id($v['id']??null);return $out;}
// Resource inventory metadata only; no hardware diagnostics, installed
// paths, local job handles, download URLs or arbitrary log data.
function settings_resource_rows(mixed $v):array {
 $rows=[];foreach(settings_list($v,100) as $r){
  $mb=$r['approx_mb']??0;if((!is_int($mb)&&!is_float($mb))||$mb<0||$mb>1000000)throw new DomainException('Recurso inválido.');
  $state=settings_str($r['state']??'',200);
  $rows[]=['id'=>settings_id($r['id']??null),'title'=>settings_str($r['title']??'',640),'state'=>$state,'approx_mb'=>$mb,
    'can_install'=>settings_bool($r['can_install']??false)&&!in_array($state,['ready','needs_attention','verification_failed'],true),
    'installed'=>isset($r['installed'])?settings_bool($r['installed']):null,
    'can_repair'=>$state==='verification_failed'&&settings_bool($r['can_repair']??false)];
 }return $rows;
}
function settings_resource_activity(mixed $r):?array{
 if(!is_array($r)||!acc_id($r['request_id']??null))return null;
 try{$id=settings_id($r['id']??null);$status=settings_choice($r['status']??null,['running','pending','success','failed','cancelled']);$phase=settings_choice($r['phase']??null,['checking','creating','resolving','downloading','installing','model','testing','verifying','starting','running','done']);}
 catch(DomainException){return null;}
 $pct=$r['progress']??null;$scope=$r['scope']??null;
 if(!in_array($scope,['arquivo atual','arquivos da voz','camada do modelo','instalador'],true)||(!is_int($pct)&&!is_float($pct))||$pct<0||$pct>100){$pct=$scope=null;}
 $downloaded=$r['downloaded_bytes']??null;$total=$r['total_bytes']??null;
 if($pct===null||!is_int($downloaded)||!is_int($total)||$downloaded<0||$total<=0||$downloaded>$total||$total>10000000000000){$downloaded=$total=null;}
 return ['request_id'=>$r['request_id'],'id'=>$id,'status'=>$status,'phase'=>$phase,'progress'=>$pct,'scope'=>$scope,'downloaded_bytes'=>$downloaded,'total_bytes'=>$total];
}
// A receipt is displayable only if it matches an actual resource_download
// requested through this authorized account, device and current generation.
// The native handle is never stored in the web cache.
function settings_resource_receipt(array $u,array $d,?array $activity):?array{
 if(!$activity||!entitlement($u)||empty($d['allow_settings'])||!empty($d['revoked'])||!acc_id($d['generation']??null))return null;
 $row=q("SELECT p.payload FROM ph_device_jobs j JOIN ph_device_settings_payloads p ON p.job_id=j.id JOIN ph_devices d ON d.id=j.device_id AND d.generation=j.generation WHERE d.user_id=? AND d.id=? AND d.generation=? AND d.revoked=0 AND d.allow_settings=1 AND j.id=? AND j.kind='settings' AND p.section='resource_download' AND j.delivery='accepted'",[(int)$u['id'],(int)$d['id'],$d['generation'],$activity['request_id']])->fetch();
 if(!$row)return null;
 $payload=json_decode($row['payload'],true);
 if(!is_array($payload)||($payload['id']??null)!==$activity['id'])return null;
 unset($activity['request_id']);return $activity;
}
function settings_resource_display(array $u,array $d,array $values,int $updated):array{
 if(!entitlement($u)||empty($d['allow_settings'])||!empty($d['revoked'])||!acc_id($d['generation']??null))return ['available'=>false,'fresh'=>false,'resources'=>[],'activity'=>null];
 $online=acc_online($d)&&empty($d['paused']);
 $fresh=$online&&$updated>0&&$updated<=time()&&time()-$updated<65;
 return ['available'=>true,'fresh'=>$fresh,'resources'=>settings_resource_rows($values['resources']??[]),'activity'=>settings_resource_receipt($u,$d,settings_resource_activity($values['resource_activity']??null))];
}
function settings_resource_read(array $u,array $d):array{
 $empty=['available'=>false,'fresh'=>false,'resources'=>[],'activity'=>null];
 if(!entitlement($u)||empty($d['allow_settings'])||!empty($d['revoked'])||!acc_id($d['generation']??null))return $empty;
 // Project resource fields only; do not copy private instruction text,
 // memory, or unrelated settings into the polling query (up to 8 MB).
 $row=q("SELECT JSON_EXTRACT(s.values_json,'$.resources') AS resources_json,JSON_EXTRACT(s.values_json,'$.resource_activity') AS activity_json,s.updated FROM ph_device_settings s JOIN ph_devices d ON d.id=s.device_id AND d.generation=s.generation WHERE d.user_id=? AND d.id=? AND s.generation=? AND d.revoked=0 AND d.allow_settings=1",[(int)$u['id'],(int)$d['id'],$d['generation']])->fetch();
 if(!$row)return $empty;
 return settings_resource_display($u,$d,['resources'=>json_decode($row['resources_json']??'[]',true,32,JSON_THROW_ON_ERROR),'resource_activity'=>json_decode($row['activity_json']??'null',true,32,JSON_THROW_ON_ERROR)],(int)$row['updated']);
}
// Rebuild a safe allowlisted cache. Never trust nested arbitrary keys, URLs,
// credentials, provider secrets, machine paths outside explicit pilot rules.
function settings_values(mixed $v):array{
  if(!is_array($v))throw new DomainException('Configuração inválida.');$o=[];
  $o['appearance']=settings_appearance($v['appearance']??[]);
  $s=$v['startup']??[];$o['startup']=['enabled'=>settings_bool($s['enabled']??null),'available'=>settings_bool($s['available']??null),'status'=>settings_str($s['status']??'',1200)];
  $l=$v['local']??[];$o['local']=['auto_prepare'=>settings_bool($l['auto_prepare']??null),'model'=>settings_str($l['model']??'',800),'models'=>array_map(fn($x)=>settings_str($x,800),settings_list($l['models']??[],100))];
  $o['pilot']=settings_pilot($v['pilot']??[]);
  $o['providers']=[];foreach(settings_list($v['providers']??[],100) as $p){$o['providers'][]=settings_provider($p)+['name'=>settings_str($p['name']??'',480),'adapter'=>settings_str($p['adapter']??'',160),'has_secret'=>settings_bool($p['has_secret']??false),'connection_status'=>settings_str($p['connection_status']??'',120)];}
  $o['resources']=settings_resource_rows($v['resources']??[]);
  $o['resource_activity']=settings_resource_activity($v['resource_activity']??null);
  $q=$v['queue']??[];$o['queue']=['enabled'=>settings_bool($q['enabled']??null),'paused'=>settings_bool($q['paused']??null),'allow_computer'=>settings_bool($q['allow_computer']??null)];
  foreach(['security','update'] as $k)$o[$k]=['enabled'=>settings_bool($v[$k]['enabled']??null)];
  $o['memory']=array_map(fn($x)=>settings_memory($x),settings_list($v['memory']??[],500));$o['agents']=array_map(fn($x)=>settings_agent($x),settings_list($v['agents']??[],200));return $o;
}
function settings_clear(int $id):void{
 q('DELETE FROM ph_device_settings_uploads WHERE device_id=?',[$id]);q('DELETE FROM ph_device_settings WHERE device_id=?',[$id]);q("DELETE FROM ph_device_jobs WHERE device_id=? AND kind='settings'",[$id]);
}
// Account-wide cleanup is called by password changes and account blocks in
// the existing authenticated transaction. Invalidate task-control grants here
// so installation-specific portal.php need not be replaced.
function settings_clear_user(int $uid):void{
 q("UPDATE ph_devices SET allow_task_control=0,task_control_revision='' WHERE user_id=?",[$uid]);
 if(function_exists('work_clear_user'))work_clear_user($uid);
 foreach(q('SELECT id FROM ph_devices WHERE user_id=?',[$uid])->fetchAll() as $d)settings_clear((int)$d['id']);
}
function settings_text_valid(string $s):bool{return strlen($s)<=SETTINGS_TEXT_MAX&&preg_match('//u',$s)===1&&preg_match_all('/./us',$s)<=2000000;}
function settings_sync(int $id,string $g,mixed $raw):bool{
 if(!is_array($raw)||!settings_hash($raw['revision']??null))throw new DomainException('Revisão de configuração inválida.');
 $values=settings_json(settings_values($raw['values']??null));if(strlen($values)>800000)throw new DomainException('Configuração muito extensa.');
 q('INSERT INTO ph_device_settings (device_id,generation,revision,values_json,updated) VALUES (?,?,?,?,?) ON DUPLICATE KEY UPDATE revision=VALUES(revision),values_json=VALUES(values_json),updated=VALUES(updated)',[$id,$g,$raw['revision'],$values,time()]);
 if(!isset($raw['instructions']))return true;$p=$raw['instructions'];if(!is_array($p)||!settings_hash($p['revision']??null))throw new DomainException('Revisão de instruções inválida.');$total=settings_int($p['total']??null,0,SETTINGS_TEXT_MAX);$offset=settings_int($p['offset']??null,0,$total);$chunk=settings_str($p['text']??null,SETTINGS_CHUNK);if($offset+strlen($chunk)>$total)throw new DomainException('Página de instruções inválida.');
 $row=q('SELECT instruction_revision,instruction_total,instruction_received FROM ph_device_settings WHERE device_id=? AND generation=?',[$id,$g])->fetch();$rev=$p['revision'];
 if($row['instruction_revision']===$rev&&(int)$row['instruction_total']===$total&&(int)$row['instruction_received']===$total&&$offset===$total&&$chunk==='')return $total!==0||hash_equals($rev,hash('sha256',''));
 if($row['instruction_revision']!==$rev||((int)$row['instruction_total'])!==$total){q('UPDATE ph_device_settings SET instruction_revision=?,instruction_total=?,instruction_received=0,instruction_text=? WHERE device_id=? AND generation=?',[$rev,$total,'',$id,$g]);$row=['instruction_received'=>0];}
 $received=(int)$row['instruction_received'];$previous=$received>0?(string)q('SELECT instruction_text FROM ph_device_settings WHERE device_id=? AND generation=?',[$id,$g])->fetchColumn():'';
 if($offset!==$received)return $offset+strlen($chunk)<=$received&&hash_equals(substr($previous,$offset,strlen($chunk)),$chunk); // only exact duplicate is acknowledged
 $new=$previous.$chunk;$received+=strlen($chunk);
 if($received===$total&&(!settings_text_valid($new)||!hash_equals($rev,hash('sha256',$new)))){q('UPDATE ph_device_settings SET instruction_received=0,instruction_text=? WHERE device_id=? AND generation=?',['',$id,$g]);return false;}
 q('UPDATE ph_device_settings SET instruction_received=?,instruction_text=? WHERE device_id=? AND generation=?',[$received,$new,$id,$g]);return true;
}
function settings_lookup(array $items,string $id):?array{foreach($items as $v)if(($v['id']??null)===$id)return $v;return null;}
function settings_payload(string $section,mixed $raw,array $v):array{
 if(!is_array($raw))throw new DomainException('Configuração inválida.');
 switch($section){
 case 'appearance':settings_fields($raw,array_keys($v['appearance']));return settings_appearance($raw);
 case 'instructions':settings_fields($raw,['text']);$t=settings_str($raw['text'],SETTINGS_TEXT_MAX);if(!settings_text_valid($t))throw new DomainException('Instruções excedem dois milhões de caracteres.');return ['text'=>$t];
 case 'startup':settings_fields($raw,['enabled']);if(empty($v['startup']['available']))throw new DomainException('Inicialização indisponível neste computador.');return ['enabled'=>settings_bool($raw['enabled'])];
 case 'bootstrap':settings_fields($raw,['auto_prepare']);return ['auto_prepare'=>settings_bool($raw['auto_prepare'])];
 case 'local_model':settings_fields($raw,['model']);return ['model'=>settings_choice($raw['model'],$v['local']['models'])];
 case 'pilot_rules':settings_fields($raw,['enabled','block_apps','block_browser','excluded_roots']);$p=settings_pilot($raw);if($p['enabled']&&!$v['pilot']['enabled'])throw new DomainException('Nova autorização do piloto apenas no computador.');return $p;
 case 'provider_options':settings_fields($raw,['id','model','model_mode','model_policy','max_tokens','timeout']);$p=settings_provider($raw);if(!settings_lookup($v['providers'],$p['id']))throw new DomainException('Provedor indisponível neste computador.');return $p;
 case 'provider_test':settings_fields($raw,['id','confirmed']);$id=settings_id($raw['id']);if($raw['confirmed']!==true||!settings_lookup($v['providers'],$id))throw new DomainException('Confirme o teste do provedor existente.');return ['id'=>$id,'confirmed'=>true];
 case 'resource_download':settings_fields($raw,['id','confirmed']);$id=settings_id($raw['id']);$r=settings_lookup($v['resources'],$id);if(!$r||!$r['can_install']||in_array($r['state'],['ready','needs_attention','verification_failed'],true)||$raw['confirmed']!==true)throw new DomainException('Confirme a instalação do recurso disponível.');return ['id'=>$id];
 case 'queue_pause':settings_fields($raw,['paused']);if(!$v['queue']['enabled'])throw new DomainException('Fila indisponível.');return ['paused'=>settings_bool($raw['paused'])];
 case 'memory_save':settings_fields($raw,array_merge(['text','enabled','pinned'],isset($raw['id'])?['id']:[]));$p=settings_memory($raw,true);if(isset($p['id'])&&!settings_lookup($v['memory'],$p['id']))throw new DomainException('Memória indisponível.');return $p;
 case 'memory_delete':settings_fields($raw,['id','confirmed']);$id=settings_id($raw['id']);if($raw['confirmed']!==true||!settings_lookup($v['memory'],$id))throw new DomainException('Confirme a remoção da memória.');return ['id'=>$id,'confirmed'=>true];
 case 'agent_save':settings_fields($raw,array_merge(['name','role','provider_id','enabled'],isset($raw['id'])?['id']:[]));$p=settings_agent($raw,true);if(isset($p['id'])&&!settings_lookup($v['agents'],$p['id'])||$p['provider_id']!==null&&!settings_lookup($v['providers'],$p['provider_id']))throw new DomainException('Agente ou provedor indisponível.');return $p;
 case 'agent_delete':settings_fields($raw,['id','confirmed']);$id=settings_id($raw['id']);if($raw['confirmed']!==true||!settings_lookup($v['agents'],$id))throw new DomainException('Confirme a remoção do agente.');return ['id'=>$id,'confirmed'=>true];
 default:throw new DomainException('Esta configuração só pode ser alterada no computador.');
 }
}
function settings_cache(array $u,array $d):?array{
 if(!entitlement($u)||empty($d['allow_settings'])||!empty($d['revoked']))return null;
 $r=q('SELECT s.* FROM ph_device_settings s JOIN ph_devices d ON d.id=s.device_id AND d.generation=s.generation WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND d.allow_settings=1',[(int)$u['id'],(int)$d['id']])->fetch();return $r?:null;
}
function settings_cache_meta(array $u,array $d):?array{
 if(!entitlement($u)||empty($d['allow_settings'])||!empty($d['revoked']))return null;
 $r=q('SELECT s.revision,s.updated,s.instruction_revision,s.instruction_total,s.instruction_received FROM ph_device_settings s JOIN ph_devices d ON d.id=s.device_id AND d.generation=s.generation WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND d.allow_settings=1',[(int)$u['id'],(int)$d['id']])->fetch();return $r?:null;
}
// A single scoped read path serves the dedicated settings API/page and
// central console. State polling never loads complete instruction text.
function settings_page_url(int $id):string{return '/device-settings.php?device='.$id;}
function settings_page_read(array $u,array $d,bool $stateOnly=false):array{
 if(!entitlement($u)||!empty($d['revoked']))throw new DomainException('Computador indisponível.');
 $cache=$stateOnly?settings_cache_meta($u,$d):settings_cache($u,$d);
 $values=!$stateOnly&&$cache?json_decode($cache['values_json'],true,32,JSON_THROW_ON_ERROR):[];
 $full=settings_meta_full($cache)&&($stateOnly||hash_equals($cache['instruction_revision'],hash('sha256',(string)$cache['instruction_text'])));
 $job=q("SELECT j.id,j.delivery,j.job_status,j.progress,j.result,j.error,j.message,p.section FROM ph_device_jobs j JOIN ph_devices d ON d.id=j.device_id AND d.generation=j.generation LEFT JOIN ph_device_settings_payloads p ON p.job_id=j.id WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND d.allow_settings=1 AND j.kind='settings' ORDER BY (j.delivery IN ('pending','sent','accepted') AND (j.delivery<>'accepted' OR j.job_status NOT IN ('completed','success','up_to_date','failed','error','cancelled','interrupted','interrompida','rejected','applied','conflict','timeout','partial'))) DESC,j.created DESC,j.id DESC LIMIT 1",[(int)$u['id'],(int)$d['id']])->fetch();
 $busy=$job&&!settings_terminal($job);$ready=$cache&&acc_online($d)&&empty($d['paused'])&&!$busy;
 return ['cache'=>$cache,'values'=>$values,'full'=>(bool)$full,'job'=>$job,'busy'=>(bool)$busy,'ready'=>(bool)$ready];
}
function settings_meta_full(?array $cache):bool{
 return $cache&&settings_hash($cache['instruction_revision']??null)&&(int)$cache['instruction_received']===(int)$cache['instruction_total']&&((int)$cache['instruction_total']!==0||hash_equals($cache['instruction_revision'],hash('sha256','')));
}
function settings_expected(array $u,array $d,string $section,string $expected):array{
 if(!acc_online($d)||!empty($d['paused'])||empty($d['allow_settings'])||!settings_hash($expected))throw new DomainException('Configuração remota indisponível neste computador.');
 $cache=settings_cache($u,$d);if(!$cache)throw new DomainException('Aguarde a sincronização da configuração.');$actual=$section==='instructions'?$cache['instruction_revision']:$cache['revision'];if(!hash_equals((string)$actual,$expected))throw new DomainException('Configuração mudou no computador. Atualize antes de salvar.');
 if($section==='instructions'&&((int)$cache['instruction_received']!==(int)$cache['instruction_total']||!hash_equals($actual,hash('sha256',(string)$cache['instruction_text']))))throw new DomainException('Aguarde a sincronização completa das instruções.');
 return $cache;
}
function settings_queue_locked(array $u,array $d,string $rid,string $section,string $expected,array $raw):void{
 if(!acc_id($rid))throw new DomainException('Pedido inválido.');$cache=settings_expected($u,$d,$section,$expected);$v=json_decode($cache['values_json'],true,32,JSON_THROW_ON_ERROR);$payload=settings_json(settings_payload($section,$raw,$v));if(strlen($payload)>SETTINGS_PAYLOAD_MAX)throw new DomainException('Configuração extensa demais.');$id=(int)$d['id'];$g=$d['generation'];
 if($section==='resource_download'&&((int)$cache['updated']>time()||time()-(int)$cache['updated']>=65))throw new DomainException('Aguarde o estado atualizado dos recursos.');
 $existing=q('SELECT j.id,j.kind,j.generation,p.section,p.expected_revision,p.payload FROM ph_device_jobs j LEFT JOIN ph_device_settings_payloads p ON p.job_id=j.id WHERE j.id=? AND j.device_id=?',[$rid,$id])->fetch();
 if($existing){if($existing['kind']!=='settings'||$existing['generation']!==$g||$existing['section']!==$section||$existing['expected_revision']!==$expected||$existing['payload']!==$payload)throw new DomainException('Identificador reutilizado.');return;}
 q("UPDATE ph_device_jobs SET delivery='expired',message='Sem confirmação; confira a Central.' WHERE device_id=? AND delivery IN ('pending','sent') AND created<?",[$id,time()-90]);
 $old=q("SELECT id,delivery,job_status FROM ph_device_jobs WHERE device_id=? AND generation=? AND kind='settings' AND delivery IN ('pending','sent','accepted') AND (delivery<>'accepted' OR job_status NOT IN ('completed','success','up_to_date','failed','error','cancelled','interrupted','interrompida','rejected','applied','conflict','timeout','partial')) ORDER BY created DESC,id DESC LIMIT 1",[$id,$g])->fetch();if($old&&!settings_terminal($old))throw new DomainException('Há uma alteração em andamento. Aguarde o retorno.');
 q('INSERT INTO ph_device_jobs (id,device_id,generation,kind,objective,created) VALUES (?,?,?,?,?,?)',[$rid,$id,$g,'settings','settings',time()]);
 q('INSERT INTO ph_device_settings_payloads (job_id,section,expected_revision,payload) VALUES (?,?,?,?)',[$rid,$section,$expected,$payload]);
}
function settings_terminal(array $j):bool{return acc_update_terminal($j)||in_array($j['job_status']??'',['applied','conflict','timeout','partial'],true);}
function settings_fetch(array $d,array $p):array{
 if(empty($d['allow_settings'])||!empty($d['paused'])||!acc_id($p['request_id']??null))throw new DomainException('Configuração não autorizada.');$offset=settings_int($p['offset']??null,0,SETTINGS_PAYLOAD_MAX);
 // Return only the requested byte window from MySQL, not an entire
 // multi-megabyte profile for every 100k page. The whole-payload digest is
 // computed on the same private immutable row and remains protocol-identical.
 $r=q("SELECT p.section,p.expected_revision,OCTET_LENGTH(p.payload) AS total,SHA2(p.payload,256) AS sha256,SUBSTRING(CAST(p.payload AS BINARY),?,?) AS chunk,j.delivery,j.job_status FROM ph_device_settings_payloads p JOIN ph_device_jobs j ON j.id=p.job_id WHERE j.id=? AND j.device_id=? AND j.generation=? AND j.kind='settings' AND j.delivery IN ('sent','accepted')",[$offset+1,SETTINGS_CHUNK,$p['request_id'],$d['id'],$d['generation']])->fetch();
 if(!$r||settings_terminal($r)||!settings_hash($r['sha256']??null))throw new DomainException('Configuração indisponível.');$total=(int)$r['total'];$text=(string)$r['chunk'];
 if($offset>$total||($offset<$total&&($text===''||(ord($text[0])&0xC0)===0x80)))throw new DomainException('Posição inválida.');
 while($text!==''&&!preg_match('//u',$text))$text=substr($text,0,-1);if($text===''&&$offset<$total)throw new DomainException('Página inválida.');
 return ['ok'=>true,'section'=>$r['section'],'expected_revision'=>$r['expected_revision'],'total'=>$total,'offset'=>$offset,'text'=>$text,'sha256'=>$r['sha256']];
}
