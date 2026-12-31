<?php
declare(strict_types=1);
// Mobile presentation only. Account, permissions, queue and persistence belong
// to the existing portal; this route does not write to the database directly.
require dirname(__DIR__,2).'/storage/portal.php';
require dirname(__DIR__,2).'/storage/account-devices.php';
require_once dirname(__DIR__,2).'/storage/customer-helpers.php';
require_once dirname(__DIR__,2).'/storage/device-update-view.php';require_once dirname(__DIR__,2).'/storage/mobile-shell.php';
portal_headers();
function mobile_chat_url(int $device,string $chat='',string $request='',?int $before=null):string{
    return '/mobile/chat.php?device='.$device.($chat!==''?'&chat='.rawurlencode($chat):'').($request!==''?'&request='.rawurlencode($request):'').($before!==null?'&before='.$before:'');
}
function mobile_time(mixed $v):string{try{$dt=is_int($v)?new DateTimeImmutable('@'.$v):new DateTimeImmutable((string)$v);return $dt->setTimezone(new DateTimeZone('America/Belem'))->format('d/m H:i');}catch(Throwable){return '';}}
function mobile_deny(int $status,string $message):never{http_response_code($status);echo '<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>PatyHub</title><p>'.e($message).'</p><a href="/mobile/">Voltar à Central móvel</a></html>';exit;}
$method=$_SERVER['REQUEST_METHOD']??'GET';if(!in_array($method,['GET','HEAD','POST'],true)){header('Allow: GET, HEAD, POST');mobile_deny(405,'Método inválido.');}
try{
    portal_session();$u=user();
    if(!$u){header('Location: /mobile/',true,303);exit;}
    if(!entitlement($u))mobile_deny(403,'A Central está disponível para clientes com plano ativo.');
    $requested=$_GET['device']??null;$selectedDeviceId=is_string($requested)?filter_var($requested,FILTER_VALIDATE_INT,['options'=>['min_range'=>1]]):false;
    if(!$selectedDeviceId){header('Location: /mobile/',true,303);exit;}
    $selectedDevice=q('SELECT id,name,generation,active,revoked,paused,last_seen,allow_chat,allow_history,allow_update,client_version FROM ph_devices WHERE user_id=? AND id=? AND revoked=0',[(int)$u['id'],$selectedDeviceId])->fetch();
    if(!$selectedDevice)mobile_deny(404,'Computador indisponível nesta conta.');
    $entitled=true;$mode='';$connected=acc_online($selectedDevice);$paused=!empty($selectedDevice['paused']);$ready=$connected&&!$paused&&!empty($selectedDevice['allow_chat']);$error='';$failedDraft='';
    if($ready)header('Permissions-Policy: camera=(), microphone=(self), geolocation=()');
    require dirname(__DIR__,2).'/storage/client-history.php';
    // Preserve the canonical chat across polling and as a new request acquires
    // its real local ID. Never select another chat based on untrusted input.
    $viewChat=$historyOn?($activeChat!==''?$activeChat:($chatInvalid&&history_id($_GET['chat']??null)?$_GET['chat']:(!$chatInvalid&&$chatRequest===''?'new':''))):'';
    $viewRequest=$historyOn&&$chatRequest!==''&&$activeChat===''?$chatRequest:'';
    $before=isset($_GET['before'])&&is_string($_GET['before'])?filter_var($_GET['before'],FILTER_VALIDATE_INT,['options'=>['min_range'=>0,'max_range'=>100000]]):false;
    $canonical=mobile_chat_url($selectedDeviceId,$viewChat,$viewRequest,$before===false?null:$before);
    $chatSearch=$historyOn?conversation_search_term($_GET['chat_search']??null):'';
    $sidebarCatalog=$chatSearch!==''?conversation_search($u,$selectedDevice,$chatSearch):$chatCatalog;
    if($chatSearch!=='')$canonical.='&chat_search='.rawurlencode($chatSearch);
    if($method==='POST'){
        if(!in_array($_POST['action']??null,['device_submit','device_update','device_update_cancel'],true)||(($_POST['action']??null)==='device_submit'&&($_POST['kind']??null)!=='chat')||($_POST['device']??null)!==(string)$selectedDeviceId)mobile_deny(405,'Ação indisponível.');
        // The production process rechecks CSRF/account/ownership/authorization
        // transactionally, as it does on the normal portal. Only adapt its
        // successful same-device redirect to this mobile presentation.
        $mobileAction=$_POST['action'];$failedDraft=$mobileAction==='device_submit'&&is_string($_POST['objective']??null)?acc_str($_POST['objective'],24000):'';
        header_register_callback(static function()use($selectedDeviceId,$mobileAction,$canonical):void{
            foreach(headers_list() as $h){if(!str_starts_with(strtolower($h),'location: '))continue;
                $parts=parse_url(substr($h,10));if(!$parts||isset($parts['host'])||($parts['path']??null)!=='/')continue;
                parse_str($parts['query']??'',$p);if(($p['view']??null)!=='operation'||($p['device']??null)!==(string)$selectedDeviceId)continue;
                $chat=history_id($p['chat']??null)?$p['chat']:'';$request=history_id($p['request']??null)?$p['request']:'';
                header('Location: '.($mobileAction==='device_submit'?mobile_chat_url($selectedDeviceId,$chat,$request):$canonical.'&updates=1'),true,303);break;
            }
        });
        try{if($mobileAction==='device_submit'&&(!$ready||($_POST['chat_id']??null)!==$activeChat))throw new DomainException('A conversa ou a autorização mudou. Escolhe novamente antes de enviar.');process($mobileAction);}catch(DomainException $ex){$error=$ex->getMessage();http_response_code(422);}
    }
    $updateJob=update_device_status($u,$selectedDevice);$updateBusy=update_device_busy($updateJob);$legacyRows=[];$recent=[];
    if(!$historyOn){
        // On old/no-history clients show only text chat receipts for this device
        // and current generation, never claim these are complete local history.
        $legacyRows=q("SELECT j.id,j.objective,j.delivery,j.created,j.job_status,j.result,j.error,j.message FROM ph_device_jobs j JOIN ph_devices d ON d.id=j.device_id AND d.generation=j.generation WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND j.kind='chat' AND j.chat_id IS NULL ORDER BY j.created DESC LIMIT 50",[(int)$u['id'],$selectedDeviceId])->fetchAll();$legacyRows=array_reverse($legacyRows);
    }elseif($activeChat!==''||$viewRequest!==''){
        $scope=$activeChat!==''?'j.chat_id=?':'j.id=?';$scopeId=$activeChat!==''?$activeChat:$viewRequest;
        $recent=q("SELECT j.id,j.delivery,j.job_status,j.message,j.error,j.result,j.created FROM ph_device_jobs j JOIN ph_devices d ON d.id=j.device_id AND d.generation=j.generation WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND d.allow_history=1 AND j.kind='chat' AND $scope ORDER BY j.created DESC LIMIT 1",[(int)$u['id'],$selectedDeviceId,$scopeId])->fetch();
    }
}catch(Throwable){mobile_deny(503,'A Central está indisponível agora. Tenta novamente.');}
require __DIR__.'/chat-view.php';
