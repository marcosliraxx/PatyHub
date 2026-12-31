<?php
declare(strict_types=1);
require dirname(__DIR__,2).'/storage/portal.php';require dirname(__DIR__,2).'/storage/account-devices.php';require dirname(__DIR__,2).'/storage/avatar.php';require_once dirname(__DIR__,2).'/storage/mobile-shell.php';require_once dirname(__DIR__,2).'/storage/device-update-view.php';
portal_headers();$method=$_SERVER['REQUEST_METHOD']??'GET';if(!in_array($method,['GET','HEAD','POST'],true)){http_response_code(405);exit;}
$section=is_string($_GET['section']??null)?$_GET['section']:'account';if(!in_array($section,['dashboard','account','profile','billing','support','computers','tasks','fila','settings'],true))$section='account';$error='';$u=null;
try{
 portal_session();$u=user();if(!$u){header('Location: /mobile/',true,303);exit;}if(($u['role']??'')!=='client')go('admin');if(mobile_request())$_SESSION['presentation']='mobile';
 $entitled=entitlement($u);$devices=$entitled?q('SELECT id,name,generation,active,revoked,paused,last_seen,allow_mission,allow_computer,allow_chat,allow_history,allow_update,allow_settings,allow_task_control,task_control_revision,client_version FROM ph_devices WHERE user_id=? AND revoked=0 ORDER BY id DESC',[(int)$u['id']])->fetchAll():[];
 $requested=filter_var($_GET['device']??'',FILTER_VALIDATE_INT,['options'=>['min_range'=>1]]);$selected=$requested?mobile_has_device($devices,(int)$requested):null;$id=$selected?(int)$selected['id']:0;
 if($method==='GET'&&$section==='settings'&&$id){$group=in_array($_GET['group']??null,['trabalho','conhecimento','controle'],true)?$_GET['group']:'settings';header('Location: '.mobile_settings_url($id,$group),true,303);exit;}
 if($method==='POST'){
   $action=is_string($_POST['action']??null)?$_POST['action']:'';
   $allowed=['dashboard'=>['device_power'],'account'=>['logout'],'profile'=>['profile','change_password','avatar_upload','avatar_remove','logout'],'billing'=>['request_plan'],'support'=>['ticket'],'computers'=>['device_rename','device_pause','device_resume','device_revoke','device_update','device_update_cancel','device_power'],'tasks'=>['device_submit','device_cancel','device_job_control','device_work_control','device_work_mission_new'],'fila'=>['device_submit','device_cancel','device_job_control','device_work_control','device_work_enqueue'],'settings'=>[]][$section];
   if(!in_array($action,$allowed,true))throw new DomainException('Ação indisponível nesta página.');
   if(str_starts_with($action,'device_')){
      $target=filter_var($_POST['device']??'',FILTER_VALIDATE_INT,['options'=>['min_range'=>1]]);if(!$target||!mobile_has_device($devices,(int)$target))throw new DomainException('Computador indisponível nesta conta.');
      if(in_array($section,['dashboard','tasks','fila'],true)&&$id!==(int)$target)throw new DomainException('O computador selecionado mudou.');
      if($action==='device_submit'&&!in_array($_POST['kind']??null,['mission','computer'],true))throw new DomainException('Modo de tarefa inválido.');
      if($action==='device_cancel'){$job=$_POST['job']??null;if(!acc_id($job)||!q("SELECT j.id FROM ph_device_jobs j JOIN ph_devices d ON d.id=j.device_id AND d.generation=j.generation WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND j.id=? AND j.kind IN ('mission','computer')",[(int)$u['id'],$id,$job])->fetchColumn())throw new DomainException('Tarefa indisponível.');}
      if($action==='device_revoke'&&($_POST['confirm_revoke']??null)!=='1')throw new DomainException('Confirme a remoção deste computador.');
   }
   header_register_callback(static function()use($section,$id,$action):void{
     foreach(headers_list() as $h){if(!str_starts_with(strtolower($h),'location: '))continue;$parts=parse_url(substr($h,10));if(!$parts||isset($parts['host'])||($parts['path']??null)!=='/')continue;parse_str($parts['query']??'',$p);$view=$p['view']??'';
       if($action==='logout'&&$view==='home'){header('Location: /mobile/',true,303);break;}
       if(in_array($section,['dashboard','tasks','fila'],true)&&$view==='operation'||$section==='computers'&&in_array($view,['devices','operation'],true)||in_array($section,['profile','billing','support'],true)&&$view===$section){header('Location: '.mobile_route($section,$id).($section==='fila'&&($p['tab']??'')==='modelos'?'&tab=modelos':''),true,303);break;}
     }
   });
   if(in_array($action,['avatar_upload','avatar_remove'],true))avatar_action($action);process($action);
 }
 $flash=$_SESSION['notice']??'';unset($_SESSION['notice']);
}catch(DomainException $ex){$error=$ex->getMessage();http_response_code(422);}
catch(Throwable){$error='Não foi possível carregar esta página agora.';http_response_code(503);}
if(!$u){header('Location: /mobile/',true,303);exit;}
$devices=$devices??[];$selected=$selected??null;$id=$id??0;$entitled=$entitled??false;$flash=$flash??'';
require dirname(__DIR__,2).'/storage/mobile-panel-view.php';
