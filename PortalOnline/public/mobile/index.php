<?php
declare(strict_types=1);
// This entrypoint uses the existing portal session and account database.
// Deploy only this folder at public/mobile; no duplicate credentials/config.
require dirname(__DIR__,2).'/storage/portal.php';
require dirname(__DIR__,2).'/storage/account-devices.php';require_once dirname(__DIR__,2).'/storage/mobile-shell.php';
portal_headers();
if(!in_array($_SERVER['REQUEST_METHOD']??'GET',['GET','HEAD','POST'],true)){http_response_code(405);header('Allow: GET, HEAD, POST');exit;}
$u=null;$devices=[];$error=false;$access=false;$loginError='';$register=($_GET['register']??null)==='1';
try{
    portal_session();
    if(($_SERVER['REQUEST_METHOD']??'GET')==='POST'){
        $mobileAction=$_POST['action']??null;if(!in_array($mobileAction,['login','register'],true)){http_response_code(405);exit;}$register=$mobileAction==='register';
        // Same production login function, rate limit, CSRF and session rotation.
        // Only the successful normal client redirect is adapted to return to
        // the mobile launcher. Owner/native-device flows remain unchanged.
        header_register_callback(static function():void{
            foreach(headers_list() as $h)if(strcasecmp($h,'Location: /?view=account')===0){header('Location: /mobile/?open=1',true,303);break;}
        });
        try{process($mobileAction);}catch(DomainException $ex){$loginError=$ex->getMessage();}
    }
    $u=user();
    if($u&&($u['role']??null)==='client'&&preg_match('/Android|iPhone|iPod|iPad|Mobile|IEMobile/i',(string)($_SERVER['HTTP_USER_AGENT']??'')))$_SESSION['presentation']='mobile';
    $access=$u!==null&&entitlement($u);
    if($access)$devices=q('SELECT id,name,active,revoked,paused,last_seen,allow_chat,allow_update,client_version FROM ph_devices WHERE user_id=? AND revoked=0 ORDER BY id DESC',[(int)$u['id']])->fetchAll();
    if($access&&($_GET['open']??null)==='1'){
        $ready=array_values(array_filter($devices,static fn($d)=>acc_online($d)&&empty($d['paused'])&&!empty($d['allow_chat'])));
        if(count($ready)===1){header('Location: /mobile/chat.php?device='.(int)$ready[0]['id'],true,303);exit;}
    }
    if($u&&($u['role']??null)==='client'&&mobile_request()){header('Location: '.mobile_route('computers'),true,303);exit;}
}catch(Throwable){$error=true;http_response_code(503);}
require __DIR__.'/view.php';
