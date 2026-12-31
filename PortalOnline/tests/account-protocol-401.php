<?php
declare(strict_types=1);
/**
 * Local, deterministic protocol fixture. Runs the actual account-devices.php
 * with an in-memory SQL double. No production DB, network, customer data or
 * credentials; not a replacement for actual InnoDB/concurrent HTTP tests.
 * Usage: php account_protocol_fixture.php [path/to/account-devices.php]
 */
final class Redirected extends RuntimeException {}
final class Result {
    public function __construct(private mixed $value=false){}
    public function fetch(): mixed {return $this->value;}
    public function fetchColumn(): mixed {return $this->value;}
}
final class FixtureDb {
    public array $users=[], $codes=[], $devices=[], $jobs=[], $grants=[], $plans=[1=>1,2=>1];
    private ?array $backup=null;
    public int $last=0;
    public function beginTransaction(): bool {
        if ($this->backup!==null) throw new LogicException('nested transaction');
        $this->backup=[$this->users,$this->codes,$this->devices,$this->jobs,$this->last,$this->grants,$this->plans];
        return true;
    }
    public function commit(): bool {$this->backup=null;return true;}
    public function rollBack(): bool {
        if($this->backup===null)throw new LogicException('no transaction');
        [$this->users,$this->codes,$this->devices,$this->jobs,$this->last,$this->grants,$this->plans]=$this->backup;
        $this->backup=null;return true;
    }
    public function lastInsertId(): string {return (string)$this->last;}
    public function selectDevices(callable $condition): array {
        return array_values(array_filter($this->devices,$condition));
    }
}
$fake = new FixtureDb();
function db(): FixtureDb {global $fake;return $fake;}
function q(string $sql,array $p=[]): Result {
    $d=db();$s=strtolower(str_replace(["'","\"", " for update"],["","",""],$sql));
    // Strip lock syntax only to dispatch fixture operations. Actual source
    // retains locking; this fixture does not model MySQL locking semantics.
    $s=str_replace(' for update','',$s);
    if(str_starts_with($s,'select name,description,price_cents,active from ph_plans where id=?'))return new Result(!empty($d->plans[(int)$p[0]])?['name'=>'Plano QA','description'=>'Descrição QA','price_cents'=>5000,'active'=>1]:false);
    if(str_starts_with($s,'select name from ph_plans where id=?'))return new Result(!empty($d->plans[(int)$p[0]])?['name'=>'Plano QA']:false);
    if(str_starts_with($s,'update ph_users set name=? where id=?')){$d->users[(int)$p[1]]['name']=$p[0];return new Result;}
    if(str_starts_with($s,'select active from ph_plans where id=?'))return new Result($d->plans[(int)$p[0]]??false);
    if(str_starts_with($s,'select password_hash from ph_users where id=?'))return new Result($d->users[(int)$p[0]]['password_hash']??false);
    if(str_starts_with($s,'select * from ph_device_authorizations where request_id=?'))return new Result($d->grants[$p[0]]??false);
    if(str_starts_with($s,'select * from ph_device_authorizations where device_code_hash=?')){
        foreach($d->grants as $r)if(hash_equals($r['device_code_hash'],$p[0]))return new Result($r);
        return new Result;
    }
    if(str_starts_with($s,'delete from ph_device_authorizations where expires<?')){
        foreach($d->grants as $id=>$r)if($r['expires']<$p[0])unset($d->grants[$id]);
        return new Result;
    }
    if(str_starts_with($s,'insert into ph_device_authorizations')){
        [$id,$code,$email,$name,$challenge,$expires]=$p;
        $d->grants[$id]=['request_id'=>$id,'device_code_hash'=>$code,'expected_email'=>$email,'device_name'=>$name,
            'code_challenge'=>$challenge,'expires'=>$expires,'last_poll'=>0,'status'=>'pending','approved_user'=>null,'auth_version'=>null,'device_id'=>null];
        return new Result;
    }
    if(str_starts_with($s,'update ph_device_authorizations set status=?')){
        [$status,$uid,$version,$id]=$p;$d->grants[$id]=array_replace($d->grants[$id],['status'=>$status,'approved_user'=>$uid,'auth_version'=>$version]);return new Result;
    }
    if(str_starts_with($s,'update ph_device_authorizations set last_poll=?')){
        $d->grants[$p[1]]['last_poll']=$p[0];return new Result;
    }
    if(str_starts_with($s,'update ph_device_authorizations set device_id=?')){
        $d->grants[$p[1]]['device_id']=$p[0];return new Result;
    }
    if(str_starts_with($s,'update ph_devices set paused=?')){
        $d->devices[(int)$p[1]]['paused']=$p[0];return new Result;
    }
    if(str_contains($s,'select ') && str_contains($s,' from ph_users where email=?')){
        foreach($d->users as $u)if(($u['email']??null)===$p[0])return new Result($u);
        return new Result;
    }
    if(str_contains($s,'select ') && str_contains($s,' from ph_users where id=?')){
        return new Result($d->users[(int)$p[0]]??false);
    }
    if(str_starts_with($s,'select user_id from ph_activation_codes where code_hash=?')){
        return new Result($d->codes[$p[0]]??false);
    }
    if(str_starts_with($s,'select * from ph_activation_codes where code_hash=? and user_id=?')){
        $r=$d->codes[$p[0]]??null;return new Result($r&&$r['user_id']==(int)$p[1]?$r:false);
    }
    if(str_starts_with($s,'delete from ph_activation_codes where expires<? or')){
        foreach($d->codes as $k=>$r)if($r['expires']<$p[0]||($r['user_id']==$p[1]&&!$r['device_id']))unset($d->codes[$k]);
        return new Result;
    }
    if(str_starts_with($s,'insert into ph_activation_codes')){
        $d->codes[$p[0]]=['code_hash'=>$p[0],'user_id'=>(int)$p[1],'expires'=>$p[2],'device_id'=>null];
        return new Result;
    }
    if(str_starts_with($s,'update ph_activation_codes set device_id=?')){
        $d->codes[$p[1]]['device_id']=(int)$p[0];return new Result;
    }
    if(str_starts_with($s,'select count(*) from ph_devices where user_id=? and revoked=0')){
        return new Result(count($d->selectDevices(fn($r)=>$r['user_id']==(int)$p[0]&&!$r['revoked'])));
    }
    if(str_starts_with($s,'select ')&&str_contains($s,' from ph_devices where token_hash=?')){
        $matches=$d->selectDevices(fn($r)=>hash_equals($r['token_hash'],$p[0]));
        return new Result($matches[0]??false);
    }
    if(str_starts_with($s,'select ')&&str_contains($s,' from ph_devices where id=? and user_id=?')){
        $r=$d->devices[(int)$p[0]]??null;return new Result($r&&$r['user_id']==(int)$p[1]?$r:false);
    }
    if(str_starts_with($s,'select * from ph_devices where id=? and token_hash=?')){
        $r=$d->devices[(int)$p[0]]??null;return new Result($r&&hash_equals($r['token_hash'],$p[1])?$r:false);
    }
    if(str_starts_with($s,'insert into ph_devices')){
        $id=++$d->last;
        $d->devices[$id]=['id'=>$id,'user_id'=>(int)$p[0],'name'=>$p[1],'token_hash'=>$p[2],'generation'=>$p[3],
            'active'=>0,'revoked'=>0,'paused'=>0,'last_seen'=>0,'allow_mission'=>0,'allow_computer'=>0,'allow_chat'=>0,'allow_history'=>0,'allow_update'=>0,'allow_settings'=>0,'client_version'=>''];
        return new Result;
    }
    if(str_starts_with($s,'update ph_devices set active=0')){
        $id=(int)$p[0];$v=['active'=>0,'last_seen'=>0,'allow_mission'=>0,'allow_computer'=>0,'allow_chat'=>0,'allow_history'=>0,'allow_update'=>0,'allow_settings'=>0,'client_version'=>'','generation'=>''];
        if(str_contains($s,'revoked=1'))$v['revoked']=1;
        $d->devices[$id]=array_replace($d->devices[$id],$v);return new Result;
    }
    if(str_starts_with($s,'update ph_devices set generation=?,active=1')){
        $id=(int)$p[2];$d->devices[$id]=array_replace($d->devices[$id],['generation'=>$p[0],'active'=>1,'last_seen'=>$p[1],'allow_mission'=>0,'allow_computer'=>0,'allow_chat'=>0,'allow_history'=>0,'allow_update'=>0,'allow_settings'=>0,'client_version'=>'']);return new Result;
    }
    if(str_starts_with($s,'update ph_devices set last_seen=?')){
        $id=(int)$p[5];$d->devices[$id]=array_replace($d->devices[$id],['last_seen'=>$p[0],'allow_mission'=>$p[1],'allow_computer'=>$p[2],'allow_chat'=>$p[3],'client_version'=>$p[4]]);return new Result;
    }
    if(str_starts_with($s,'update ph_devices set allow_update=?')){$d->devices[(int)$p[1]]['allow_update']=$p[0];return new Result;}
    if(str_starts_with($s,'update ph_devices set name=?')){
        $d->devices[(int)$p[1]]['name']=$p[0];return new Result;
    }
    if(str_starts_with($s,'select ')&&str_contains($s,'from ph_device_jobs where id=? and device_id=?')){
        $r=$d->jobs[$p[0]]??null;return new Result($r&&$r['device_id']==(int)$p[1]?$r:false);
    }
    if(str_starts_with($s,'update ph_device_jobs set delivery=cancelled')){
        foreach($d->jobs as &$j)if($j['device_id']==(int)$p[0]&&in_array($j['delivery'],['pending','sent'],true))$j['delivery']='cancelled';
        unset($j);return new Result;
    }
    if(str_starts_with($s,'update ph_device_jobs set delivery=expired')){
        foreach($d->jobs as &$j)if($j['device_id']==(int)$p[0]&&in_array($j['delivery'],['pending','sent'],true)&&$j['created']<$p[1])$j['delivery']='expired';
        unset($j);return new Result;
    }
    if(str_starts_with($s,'select count(*) from ph_device_jobs')){
        return new Result(count(array_filter($d->jobs,fn($j)=>$j['device_id']==(int)$p[0]&&in_array($j['delivery'],['pending','sent'],true))));
    }
    if(str_starts_with($s,'insert into ph_device_jobs')){
        if(isset($d->jobs[$p[0]]))throw new RuntimeException('duplicate id');
        [$id,$device,$gen,$kind,$objective,$created]=$p;
        $d->jobs[$id]=['id'=>$id,'device_id'=>(int)$device,'generation'=>$gen,'kind'=>$kind,'objective'=>$objective,'created'=>$created,'sent'=>0,'delivery'=>'pending','message'=>'','job_status'=>'','progress'=>'','result'=>'','error'=>''];
        return new Result;
    }
    if(str_starts_with($s,'delete from ph_device_settings_uploads')||str_starts_with($s,'delete from ph_device_settings'))return new Result;
    if(str_starts_with($s,'delete from ph_device_jobs where device_id')&&str_contains($s,'kind=settings'))return new Result;
    if(str_starts_with($s,'delete from ph_device_chat_messages')||str_starts_with($s,'delete from ph_device_chats'))return new Result;
    if(str_starts_with($s,'delete from ph_device_jobs where device_id')&&str_contains($s,'chat_id is not null'))return new Result;
    if(str_starts_with($s,'delete from ph_device_jobs where device_id')){
        foreach($d->jobs as $id=>$j)if($j['device_id']==(int)$p[0]&&$j['created']<$p[1])unset($d->jobs[$id]);
        return new Result;
    }
    if(str_starts_with($s,'select id,kind,objective from ph_device_jobs where device_id')){
        $r=array_values(array_filter($d->jobs,fn($j)=>$j['device_id']==(int)$p[0]&&$j['generation']===$p[1]&&($j['delivery']==='pending'||($j['delivery']==='sent'&&$j['sent']<$p[2]))));
        usort($r,fn($a,$b)=>[$a['created'],$a['id']]<=>[$b['created'],$b['id']]);
        return new Result(isset($r[0])?array_intersect_key($r[0],array_flip(['id','kind','objective'])):false);
    }
    if(str_starts_with($s,'update ph_device_jobs set delivery=sent')){
        $j=$d->jobs[$p[1]]??null;if($j&&$j['device_id']==(int)$p[2])$d->jobs[$p[1]]=array_replace($j,['delivery'=>'sent','sent'=>$p[0]]);
        return new Result;
    }
    if(str_starts_with($s,'update ph_device_jobs set delivery=?,message=?')){
        $j=$d->jobs[$p[2]]??null;
        if($j&&$j['device_id']==(int)$p[3]&&$j['generation']===$p[4]&&in_array($j['delivery'],['pending','sent','expired'],true))
            $d->jobs[$p[2]]=array_replace($j,['delivery'=>$p[0],'message'=>$p[1]]);
        return new Result;
    }
    if(str_starts_with($s,'update ph_device_jobs set delivery=accepted,job_status')){
        $j=$d->jobs[$p[4]]??null;
        if($j&&$j['device_id']==(int)$p[5]&&$j['generation']===$p[6]&&in_array($j['delivery'],['sent','accepted','expired'],true))
            $d->jobs[$p[4]]=array_replace($j,['delivery'=>'accepted','job_status'=>$p[0],'progress'=>$p[1],'result'=>$p[2],'error'=>$p[3]]);
        return new Result;
    }
    throw new LogicException("Fixture SQL not implemented: ".$sql);
}
$limit_calls=[];$fixture_avatar=[];
if(!defined('AVATAR_FIXTURE_REAL')){function avatar_exists(int $id):bool {global $fixture_avatar;return isset($fixture_avatar[$id])&&is_file($fixture_avatar[$id]);}
function avatar_path(int $id):string {global $fixture_avatar;return $fixture_avatar[$id];}}
function throttle(string $type,string $identity,int $max,int $period): void {global $limit_calls;$limit_calls[]=[$type,$identity,$max,$period];}
function verify_pass(string $p,string $h): bool {return str_starts_with($h,'ph2:')?password_verify(hash('sha256',$p),substr($h,4)):password_verify($p,$h);}
function txt(string $field,int $limit,bool $required=true): string {
    $v=$_POST[$field]??'';if(!is_string($v)||strlen($v)>$limit||($required&&trim($v)===''))throw new DomainException('Campo inválido');return trim($v);
}
function notice(string $text): void {}
function go(string $route): never {throw new Redirected($route);}
$source=$argv[1]??dirname(__DIR__).'/storage/account-devices.php';
require $source;
function check(bool $v,string $label): void {if(!$v)throw new RuntimeException("FAIL: ".$label);echo "PASS: ".$label."\n";}
function rejects(callable $fn,string $label): void {
    try{$fn();}catch(DomainException){check(true,$label);return;}throw new RuntimeException("FAIL: denied operation accepted: ".$label);
}
function submit(array $u,int $device,string $rid,string $kind='mission',string $obj='Fixture'): void {
    $_POST=['device'=>(string)$device,'request_id'=>$rid,'kind'=>$kind,'objective'=>$obj];
    try{acc_web_action('device_submit',$u);}catch(Redirected $r){if($r->getMessage()==='operation')return;throw $r;}
}
function code(array $u): string {
    try{acc_web_action('device_code',$u);}catch(Redirected $r){if($r->getMessage()!=='devices')throw $r;}
    return $_SESSION['activation_code'];
}
function enroll(string $code,string $token,string $gen): int {
    return acc_device(['action'=>'enroll','setup_key'=>$code,'device_token'=>$token,'generation'=>$gen,'device_name'=>'Fixture PC'])['device_id'];
}
function device(string $token,string $gen,string $action,array $extra=[]): array {
    return acc_device(['action'=>$action,'device_token'=>$token,'generation'=>$gen]+$extra);
}
$a=['id'=>1,'name'=>'A','email'=>'a@example.invalid','status'=>'active','role'=>'client','plan_id'=>1];$b=['id'=>2,'name'=>'B','email'=>'b@example.invalid','status'=>'active','role'=>'client','plan_id'=>2];
$owner=['id'=>3,'status'=>'active','role'=>'owner','plan_id'=>null];$noPlan=['id'=>4,'status'=>'active','role'=>'client','plan_id'=>null];
$db=db();$db->users=[1=>$a,2=>$b,3=>$owner,4=>$noPlan];$_SESSION=[];
check(entitlement($a)&&!entitlement($owner)&&!entitlement($noPlan),'client plan only entitlement');
check(acc_str('A🙂B',4)==='A'&&acc_str('A🙂B',5)==='A🙂'&&acc_str("\xff",10)==='','UTF-8 byte truncation retains valid codepoints');
rejects(fn()=>code($noPlan),'no-plan user cannot generate enrollment');
rejects(fn()=>code($owner),'owner cannot enroll a device');
$ca=code($a);$cb=code($b);
$ta=str_repeat('A',43);$tb=str_repeat('B',43);$ga=str_repeat('a',32);$gb=str_repeat('b',32);$gc=str_repeat('c',32);
check(acc_secret($ca)&&!isset($db->codes[$ca])&&isset($db->codes[hash('sha256',$ca)]),'activation code stored only by hash');
$ida=enroll($ca,$ta,$ga);$idb=enroll($cb,$tb,$gb);
check($ida!==$idb&&$db->devices[$ida]['user_id']===1&&$db->devices[$idb]['user_id']===2,'device enrollment bound to account');
check($db->devices[$ida]['token_hash']===hash('sha256',$ta)&&$db->devices[$ida]['token_hash']!==$ta,'device token stored only by hash');
check(enroll($ca,$ta,$ga)===$ida&&count($db->devices)===2,'same-token lost-response retry is idempotent');
rejects(fn()=>enroll($ca,str_repeat('C',43),$ga),'used code cannot enroll a different token');
rejects(fn()=>enroll(code($a),$tb,$ga),'same device credential cannot be registered to different account');
$expired=code($a);$db->codes[hash('sha256',$expired)]['expires']=time()-1;
rejects(fn()=>enroll($expired,str_repeat('D',43),$ga),'expired code rejected');
rejects(fn()=>device($ta,$ga,'poll'),'unenrolled device must activate to poll');
check(device($ta,$ga,'activate')['account']===['name'=>'A','email'=>'a@example.invalid'],'activate returns only own identity');check(device($tb,$gb,'activate')['account']===['name'=>'B','email'=>'b@example.invalid'],'separate device identity');
$policy=['snapshot'=>['policy'=>['mission'=>true,'computer'=>false]]];
check(device($ta,$ga,'poll',$policy)['account']===['name'=>'A','email'=>'a@example.invalid'],'poll reports own account');check(device($tb,$gb,'poll',$policy)['account']===['name'=>'B','email'=>'b@example.invalid'],'poll identity scoped');
$rid=str_repeat('1',32);$rid2=str_repeat('2',32);
rejects(fn()=>submit($b,$ida,$rid),'foreign client cannot send to A');
rejects(fn()=>submit($owner,$ida,$rid),'owner cannot send to customer device');
rejects(fn()=>submit($a,$ida,$rid,'computer'),'local computer permission enforced');
submit($a,$ida,$rid);submit($a,$ida,$rid);
check(count($db->jobs)===1,'duplicate current-generation submission creates one job');
rejects(fn()=>submit($a,$ida,$rid,'mission','Other'),'same request ID cannot change objective');
submit($b,$idb,$rid2);
$out=device($tb,$gb,'poll',$policy);
check($out['command']['id']===$rid2&&$out['command']['generation']===$gb,'B poll sees B job only');
$out=device($ta,$ga,'poll',$policy);
check($out['command']['id']===$rid&&$out['command']['generation']===$ga,'A poll sees A job only');
check(device($ta,$ga,'poll',$policy)['command']===null,'immediate duplicate poll does not redeliver');
$db->jobs[$rid]['sent']=time()-11;
check(device($ta,$ga,'poll',$policy)['command']['id']===$rid,'lost acknowledgement permits same job redelivery');
device($tb,$gb,'ack',['ack'=>['id'=>$rid,'accepted'=>false]]);
check($db->jobs[$rid]['delivery']==='sent','foreign acknowledgement cannot modify A job');
device($tb,$gb,'poll',['snapshot'=>['policy'=>['mission'=>true], 'jobs'=>[['request_id'=>$rid,'status'=>'completed','result'=>'FOREIGN']]]]);
check($db->jobs[$rid]['result']==='','foreign snapshot cannot modify A job');
device($ta,$ga,'ack',['ack'=>['id'=>$rid,'accepted'=>true]]);
device($ta,$ga,'ack',['ack'=>['id'=>$rid,'accepted'=>false]]);
check($db->jobs[$rid]['delivery']==='accepted','accepted acknowledgement is idempotent');
device($ta,$ga,'poll',['snapshot'=>['policy'=>['mission'=>true], 'jobs'=>[['request_id'=>$rid,'status'=>'completed','result'=>'A-PRIVATE-FIXTURE']]]]);
check($db->jobs[$rid]['result']==='A-PRIVATE-FIXTURE','matching generation snapshot recorded');
$rid3=str_repeat('3',32);submit($a,$ida,$rid3);
device($ta,$gc,'activate');
check($db->jobs[$rid3]['delivery']==='cancelled','generation change retires pending tasks');
rejects(fn()=>device($ta,$ga,'poll',$policy),'stale generation cannot poll');
device($ta,$gc,'poll',$policy);
rejects(fn()=>submit($a,$ida,$rid3),'cancelled request ID cannot falsely report new delivery');
$_POST=['device'=>(string)$ida];
rejects(fn()=>acc_web_action('device_revoke',$b),'other account cannot revoke device');
try{acc_web_action('device_revoke',$a);}catch(Redirected $r){if($r->getMessage()!=='devices')throw $r;}
rejects(fn()=>device($ta,$gc,'activate'),'revoked token cannot reactivate');
$db->users[2]['status']='blocked';
rejects(fn()=>device($tb,$gb,'poll',$policy),'blocked account cannot poll');
check($db->devices[$ida]['revoked']===1,'own portal revoke recorded');
$db->users[2]['status']='active';$db->users[2]['plan_id']=null;
$_POST=['device'=>(string)$idb];
try{acc_web_action('device_revoke',$db->users[2]);}catch(Redirected $r){if($r->getMessage()!=='devices')throw $r;}
check($db->devices[$idb]['revoked']===1,'own device can be revoked after plan loss');
// Installer's login-based enrollment reuses the existing account hash,
// does not expand password-guess quotas, and does not enable local policy.
$pw='fixture-only-password';
foreach([1,2,3,4] as $uid)$db->users[$uid]['password_hash']='ph2:'.password_hash(hash('sha256',$pw),PASSWORD_BCRYPT,['cost'=>4]);
$db->users[2]['plan_id']=2;
$db->users[3]['name']='Owner';$db->users[3]['email']='owner@example.invalid';
$db->users[4]['name']='No plan';$db->users[4]['email']='no-plan@example.invalid';
$new=['action'=>'enroll_account','email'=>'A@example.invalid','password'=>$pw,'device_name'=>'PC Escritório',
      'device_token'=>str_repeat('E',43),'generation'=>str_repeat('e',32)];
$receipt=acc_device($new);$pc=$receipt['device_id'];
check($db->devices[$pc]['user_id']===1&&$db->devices[$pc]['name']==='PC Escritório','installer login creates owned named PC');
check(!$db->devices[$pc]['active']&&!$db->devices[$pc]['allow_computer']&&!$db->devices[$pc]['allow_mission'],'installer association does not authorize tasks');
check($db->devices[$pc]['token_hash']===hash('sha256',$new['device_token'])&&!isset($db->devices[$pc]['password']),'installer persists hash only');
check($receipt['account']===['name'=>'A','email'=>'a@example.invalid'],'installer reveals own identity only');
check($limit_calls[count($limit_calls)-2]===['login-ip','',40,900]&&end($limit_calls)===['login','a@example.invalid',8,900],'shares portal login rate limit');
check(acc_device($new)['device_id']===$pc,'installer lost response retry reuses owned device');
rejects(fn()=>acc_device(array_merge($new,['email'=>'b@example.invalid'])),'other authenticated user cannot claim token');
rejects(fn()=>acc_device(array_merge($new,['password'=>'wrong'])),'wrong password refused even with existing token');
rejects(fn()=>acc_device(array_merge($new,['email'=>'missing@example.invalid'])),'unknown user refused');
rejects(fn()=>acc_device(array_merge($new,['email'=>'owner@example.invalid'])),'owner account cannot install client PC');
rejects(fn()=>acc_device(array_merge($new,['email'=>'no-plan@example.invalid'])),'no-plan account cannot install PC');
$new2=array_merge($new,['device_name'=>'PC Casa','device_token'=>str_repeat('F',43),'generation'=>str_repeat('f',32)]);
$home=acc_device($new2)['device_id'];
check($pc!==$home&&$db->devices[$home]['name']==='PC Casa'&&$db->devices[$home]['user_id']===1,'same login can register another named computer');
rejects(fn()=>acc_owned(2,$home),'another account cannot access new PC');
$answer=device($new2['device_token'],$new2['generation'],'activate');
check($answer['account']===['name'=>'A','email'=>'a@example.invalid'],'device activation confirms account identity');
check(!$db->devices[$home]['allow_mission']&&!$db->devices[$home]['allow_computer'],'first activation does not grant remote task permissions');
// A credential for the same account can read only that account's normalized
// JPEG; the capability digest minimizes traffic and deletion clears the cache.
if(!defined('AVATAR_FIXTURE_REAL')){
$photo=tempnam(sys_get_temp_dir(),'patyhub-fixture-avatar-');
try{
    $jpeg="\xff\xd8\xfffixtureA\xff\xd9";file_put_contents($photo,$jpeg);$fixture_avatar[1]=$photo;
    $opt=['avatar_v'=>1,'snapshot'=>['policy'=>[]]];
    $linked=device($new2['device_token'],$new2['generation'],'poll',$opt);
    check(($linked['account']['avatar']??null)==='data:image/jpeg;base64,'.base64_encode($jpeg),'owned device receives bounded avatar');
    $opt['avatar_etag']=hash('sha256',$jpeg);
    $cached=device($new2['device_token'],$new2['generation'],'poll',$opt)['account'];
    check(!isset($cached['avatar'])&&$cached['avatar_same']===$opt['avatar_etag'],'matching avatar digest avoids retransmission');
    check(!isset(device($new2['device_token'],$new2['generation'],'poll')['account']['avatar']),'legacy clients do not receive photo');
    check(!isset(acc_identity($b,['avatar_v'=>1])['avatar']),'other account never receives A photo');
    file_put_contents($photo,str_repeat('X',131073));
    check(!isset(device($new2['device_token'],$new2['generation'],'poll',$opt)['account']['avatar']),'oversized avatar ignored');
    unlink($photo);
    $removed=device($new2['device_token'],$new2['generation'],'poll',$opt)['account'];
    check(!isset($removed['avatar'])&&!isset($removed['avatar_same']),'deleted avatar clears local cache');
}finally{if(is_file($photo))unlink($photo);unset($fixture_avatar[1]);}}

$db->users[1]['status']='blocked';
rejects(fn()=>acc_device($new2),'blocked account cannot retry installer enrollment');
$db->users[1]['status']='active';
$db->devices[$home]['revoked']=1;
rejects(fn()=>acc_device($new2),'revoked device cannot reclaim its token through login');
echo "All protocol fixture checks passed. No MySQL concurrency/HTTP or live deployment was tested.\n";
