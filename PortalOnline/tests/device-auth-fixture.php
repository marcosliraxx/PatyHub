<?php
declare(strict_types=1);
require __DIR__.'/account-protocol-401.php';
const PORTAL_ORIGIN='https://patyhub.digital.log.br';
function cfg():array{return ['app_key'=>str_repeat('a',64)];}
require dirname(__DIR__).'/storage/device-auth.php';
$ver=native_b64(random_bytes(32));
$challenge=native_b64(hash('sha256',$ver,true));
$base=['client_id'=>NATIVE_CLIENT,'scope'=>NATIVE_SCOPE,'code_challenge_method'=>'S256','code_challenge'=>$challenge,
       'email'=>'A@example.invalid','device_name'=>'Desktop local'];
function requested(array $base): array {
    $r=native_start($base);
    check($r['ok']===true,'native request accepted');
    $id=substr($r['verification_uri_complete'],-32);
    check(native_request_id($id)&&!str_contains($r['verification_uri_complete'],$r['device_code']),'browser URI only public request ID, not device secret');
    return [$r,$id];
}
[$r,$id]=requested($base);
$gen=bin2hex(random_bytes(16));
$exchange=['client_id'=>NATIVE_CLIENT,'grant_type'=>NATIVE_GRANT,'device_code'=>$r['device_code'],'code_verifier'=>$ver,'generation'=>$gen];
check($db->grants[$id]['device_code_hash']===hash('sha256',$r['device_code']),'only hash of device code persisted');
check(native_exchange($exchange)['error']==='authorization_pending','token withheld before consent');
check(native_exchange($exchange)['error']==='slow_down','poll interval enforced');
check(native_exchange(array_merge($exchange,['code_verifier'=>str_repeat('Z',43)]))['error']==='invalid_grant','S256 verifier required');
rejects(fn()=>native_consent($id,$b,hash('sha256',$db->users[2]['password_hash']),true),'other portal account cannot approve');
$version=hash('sha256',$db->users[1]['password_hash']);
rejects(fn()=>native_consent($id,$a,'invalid',true),'invalid authenticated session version cannot approve');
native_consent($id,$a,$version,true);
$approved=native_exchange($exchange);$device=$approved['device_id'];$token=$approved['access_token'];
check($approved['token_type']==='Bearer'&&acc_secret($token)&&$db->devices[$device]['token_hash']===hash('sha256',$token),'opaque bearer issued; only its hash stored');
check($approved['account']['id']===1&&$db->devices[$device]['user_id']===1&&$db->devices[$device]['name']==='Desktop local','consent exchanges only licensed expected account');
check(!$db->devices[$device]['active']&&!$db->devices[$device]['allow_mission'],'grant does not activate or authorize jobs');
check(native_exchange($exchange)['device_id']===$device&&native_exchange($exchange)['access_token']===$token,'same grant retry returns exact opaque bearer');
check(native_exchange(array_merge($exchange,['generation'=>str_repeat('e',32)]))['error']==='invalid_grant','grant cannot mint second device generation');
check(native_exchange(array_merge($exchange,['device_token'=>str_repeat('Y',43)]))['error']==='invalid_request','client cannot supply replacement bearer token');
$bearer=acc_bearer_payload(['action'=>'activate','generation'=>$gen,'identity_v'=>2],'Bearer '.$token);
check($bearer['device_token']===$token,'standard bearer header maps to existing authorization checks');
rejects(fn()=>acc_bearer_payload(array_merge($bearer,['device_token'=>$token]),'Bearer '.$token),'mixed body/header credentials rejected');
rejects(fn()=>acc_bearer_payload(['action'=>'activate'],'Basic '.$token),'wrong bearer scheme rejected');
$activated=acc_device($bearer);
check($activated['licensed']===true&&$activated['account']['id']===1,'activation confirms real license and stable account id');
check(!isset($approved['portal_defaults']),'legacy consent never creates automatic portal permissions');
$profile=acc_bearer_payload(['action'=>'account_profile','generation'=>$gen],'Bearer '.$token);
$read=acc_device($profile);
check($read['account']['id']===1&&$read['account']['email']===$db->users[1]['email']&&$read['plan_details']['name']==='Plano QA'&&$read['plan_details']['price_cents']===5000,'native profile and plan are read only from bound licensed account');
rejects(fn()=>acc_bearer_payload(['action'=>'account_profile','generation'=>$gen,'device_token'=>$token],null),'native profile requires bearer transport');
rejects(fn()=>acc_device(array_merge($profile,['generation'=>str_repeat('a',32)])),'stale generation cannot read profile');
rejects(fn()=>acc_device(array_merge($profile,['user_id'=>2])),'profile cannot target another account');
$save=acc_bearer_payload(['action'=>'account_profile_save','generation'=>$gen,'name'=>'Nome QA atualizado'],'Bearer '.$token);
$updated=acc_device($save);
check($updated['account']['name']==='Nome QA atualizado'&&$db->users[1]['name']==='Nome QA atualizado'&&$db->users[2]['name']!=='Nome QA atualizado','native name edit affects only bound account');
rejects(fn()=>acc_device(array_merge($save,['email'=>'other@example.invalid'])),'native profile cannot mutate email');
rejects(fn()=>acc_device(array_merge($save,['plan_id'=>2])),'native profile cannot mutate plan');
rejects(fn()=>acc_device(array_merge($save,['name'=>"Bad\nName"])),'control characters refused in native display name');

check(device($token,$gen,'verify',['identity_v'=>2])['licensed']===true,'fresh license verification');
$db->plans[1]=0;
rejects(fn()=>device($token,$gen,'verify'),'inactive plan cannot verify license');
$db->plans[1]=1;
$_POST=['device'=>(string)$device];
try{acc_web_action('device_pause',$a);}catch(Redirected $r){}
check($db->devices[$device]['paused']===1&&acc_online($db->devices[$device]),'pause does not fake connection status');
check(device($token,$gen,'verify',['identity_v'=>2])['licensed']===true,'pause does not revoke license');
rejects(fn()=>submit($a,$device,str_repeat('8',32)),'paused computer refuses new work');
$job=str_repeat('9',32);$db->jobs[$job]=['id'=>$job,'device_id'=>$device,'generation'=>$gen,'kind'=>'mission','objective'=>'Fixture','delivery'=>'pending','created'=>time(),'sent'=>0];
check(device($token,$gen,'poll',['snapshot'=>['policy'=>['mission'=>true]]])['command']===null,'paused computer cannot receive pending command');
$_POST=['device'=>(string)$device];
try{acc_web_action('device_resume',$a);}catch(Redirected $r){}
check($db->devices[$device]['paused']===0&&device($token,$gen,'poll',['snapshot'=>['policy'=>['mission'=>true]]])['command']['id']===$job,'resume makes permitted pending command available');
[$r2,$id2]=requested($base);$ex2=array_merge($exchange,['device_code'=>$r2['device_code'],'generation'=>bin2hex(random_bytes(16))]);
native_consent($id2,$a,$version,false);
check(native_exchange($ex2)['error']==='access_denied','user denial prevents exchange');
[$r3,$id3]=requested($base);$db->grants[$id3]['expires']=time()-1;
check(native_exchange(array_merge($exchange,['device_code'=>$r3['device_code']]))['error']==='expired_token','expired grant refused');
[$fresh,$freshId]=requested($base);$freshGen=bin2hex(random_bytes(16));$freshExchange=array_merge($exchange,['device_code'=>$fresh['device_code'],'generation'=>$freshGen]);
native_consent($freshId,$a,$version,true,true);
check($db->grants[$freshId]['auth_version']!==$version,'informed portal consent marker durably bound to password session');
$freshResult=native_exchange($freshExchange);check(($freshResult['portal_defaults']??false)===true,'fresh informed portal consent returns routine default receipt');
check((native_exchange($freshExchange)['portal_defaults']??false)===true,'idempotent token retry retains scoped consent only');
check(!$db->devices[$freshResult['device_id']]['active']&&!$db->devices[$freshResult['device_id']]['allow_computer']&&!$db->devices[$freshResult['device_id']]['allow_mission'],'fresh scope does not authorize arbitrary computer tasks or activate server-side flags');
[$r4,$id4]=requested($base);native_consent($id4,$a,$version,true);
$db->users[1]['password_hash']='changed-after-consent';
check(native_exchange(array_merge($exchange,['device_code'=>$r4['device_code']]))['error']==='access_denied','password change invalidates approved but unused grant');
echo "Native authorization fixture passed. No live HTTP or MySQL used.
";
