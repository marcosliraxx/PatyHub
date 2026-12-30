<?php
declare(strict_types=1);
require dirname(__DIR__).'/storage/portal.php';require dirname(__DIR__).'/storage/account-devices.php';require_once dirname(__DIR__).'/storage/settings-sync.php';require_once dirname(__DIR__).'/storage/mobile-shell.php';require dirname(__DIR__).'/storage/settings-upload.php';portal_headers();
function settings_http_json(array $data,int $status=200):never{http_response_code($status);header('Content-Type: application/json; charset=utf-8');echo json_encode($data,JSON_UNESCAPED_UNICODE|JSON_INVALID_UTF8_SUBSTITUTE);exit;}
function settings_page_url(int $id):string{return '/device-settings.php?device='.$id;}
$method=$_SERVER['REQUEST_METHOD']??'GET';if(!in_array($method,['GET','HEAD','POST'],true)){http_response_code(405);exit;}
try{
 portal_session();$u=user();if(!$u){if($method==='POST'||($_GET['state']??null)==='1')settings_http_json(['ok'=>false,'error'=>'Sessão expirada.'],403);if(($_GET['from']??null)==='mobile'){header('Location: /mobile/',true,303);exit;}go('login');}
 if(!entitlement($u))throw new DomainException('A configuração está disponível para clientes com plano ativo.');
 $id=filter_var($_GET['device']??'',FILTER_VALIDATE_INT,['options'=>['min_range'=>1]]);if(!$id)throw new DomainException('Escolha um computador.');
 $d=acc_owned((int)$u['id'],(int)$id);if($d['revoked'])throw new DomainException('Computador indisponível.');
 if($method==='POST'){
   if(($_SERVER['HTTP_ORIGIN']??null)!==PORTAL_ORIGIN||!is_string($_SERVER['HTTP_X_CSRF_TOKEN']??null)||!hash_equals($_SESSION['csrf'],$_SERVER['HTTP_X_CSRF_TOKEN'])||!str_starts_with(strtolower($_SERVER['CONTENT_TYPE']??''),'application/json')||(int)($_SERVER['CONTENT_LENGTH']??0)>650000)throw new DomainException('Solicitação ou sessão inválida.');
   $raw=file_get_contents('php://input',false,null,0,650001);if($raw===false||strlen($raw)>650000)throw new DomainException('Pedido muito extenso.');$p=json_decode($raw,true,20,JSON_THROW_ON_ERROR);if(!is_array($p))throw new DomainException('Pedido inválido.');
   $out=acc_tx(function()use($u,$id,$p){acc_lock_user((int)$u['id']);$d=acc_owned((int)$u['id'],(int)$id,true);if($d['revoked'])throw new DomainException('Computador indisponível.');
      if(($p['action']??null)==='device_settings'){$rid=$p['request_id']??'';$section=$p['section']??'';$rev=$p['expected_revision']??'';$payload=$p['payload']??null;if(!is_string($rid)||!is_string($section)||!is_string($rev)||!is_array($payload)||$section==='instructions')throw new DomainException('Pedido inválido.');settings_queue_locked($u,$d,$rid,$section,$rev,$payload);return ['ok'=>true,'request_id'=>$rid];}
      return settings_upload_locked($u,$d,$p);
   });settings_http_json($out);
 }
 $stateOnly=($_GET['state']??null)==='1';
 $cache=$stateOnly?settings_cache_meta($u,$d):settings_cache($u,$d);$values=!$stateOnly&&$cache?json_decode($cache['values_json'],true,32,JSON_THROW_ON_ERROR):[];
 $full=settings_meta_full($cache)&&($stateOnly||hash_equals($cache['instruction_revision'],hash('sha256',(string)$cache['instruction_text'])));
 $job=q("SELECT j.id,j.delivery,j.job_status,j.progress,j.result,j.error,j.message,p.section FROM ph_device_jobs j JOIN ph_devices d ON d.id=j.device_id AND d.generation=j.generation LEFT JOIN ph_device_settings_payloads p ON p.job_id=j.id WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND d.allow_settings=1 AND j.kind='settings' ORDER BY j.created DESC,j.id DESC LIMIT 1",[(int)$u['id'],(int)$id])->fetch();
 $busy=$job&&!settings_terminal($job);$ready=$cache&&acc_online($d)&&empty($d['paused'])&&!$busy;
 if(($_GET['state']??null)==='1')settings_http_json(['ok'=>true,'authorized'=>!empty($d['allow_settings']),'ready'=>(bool)$ready,'busy'=>(bool)$busy,'revision'=>$cache['revision']??'','instruction_revision'=>$cache['instruction_revision']??'','received'=>(int)($cache['instruction_received']??0),'total'=>(int)($cache['instruction_total']??0),'full'=>(bool)$full,'label'=>$job?($busy?'Alteração em andamento':(in_array($job['job_status'],['completed','success','applied'],true)?'Alteração aplicada':'Alteração não concluída')):'','detail'=>$job?trim(implode(' · ',array_filter([$job['progress']??'',$job['message']??'',$job['error']??'',$job['result']??'']))):'']);
}catch(DomainException $ex){if($method==='POST'||($_GET['state']??null)==='1')settings_http_json(['ok'=>false,'error'=>$ex->getMessage()],$method==='POST'?409:403);http_response_code(403);echo '<p>'.e($ex->getMessage()).'</p><a href="/mobile/">Computadores</a>';exit;}
catch(Throwable){if($method==='POST'||($_GET['state']??null)==='1')settings_http_json(['ok'=>false,'error'=>'Configuração indisponível.'],503);http_response_code(503);exit('Configuração indisponível.');}
require dirname(__DIR__).'/storage/settings-view.php';
