<?php
declare(strict_types=1);
require_once __DIR__.'/chat-sync.php';
require_once __DIR__.'/settings-sync.php';
require_once __DIR__.'/work-sync.php';
require_once __DIR__.'/power-control.php';
const ACCOUNT_API_LIMIT=800000;
function entitlement(array $u): bool {return ($u['status']??'')==='active'&&(($u['role']??'')==='client'&&!empty($u['plan_id'])&&(!array_key_exists('plan_active',$u)||(bool)$u['plan_active']));}
function acc_secret(mixed $v): bool {return is_string($v)&&preg_match('/^[A-Za-z0-9_-]{32,128}$/D',$v)===1;}
function acc_id(mixed $v): bool {return is_string($v)&&preg_match('/^[a-f0-9]{32}$/D',$v)===1;}
function acc_str(mixed $v,int $max): string {if(!is_string($v)||!preg_match('//u',$v))return ''; $v=substr($v,0,$max);while($v!==''&&!preg_match('//u',$v))$v=substr($v,0,-1);return $v;}
// Structured, narrowly bounded receipt; no raw path, file bytes or model output.
function acc_task_receipt(mixed $raw):?string {
 if(!is_array($raw))return null;
 $counts=[];foreach(['concluida','pendente','bloqueada','incerta','recusada','agents_total','agents_done'] as $k){$n=$raw['counts'][$k]??0;$counts[$k]=is_int($n)&&$n>=0?min($n,1024):0;}
 $items=[];foreach(array_slice(is_array($raw['artifacts']??null)?$raw['artifacts']:[],0,32) as $a){
  if(!is_array($a)||($a['validated']??false)!==true)continue;
  $name=$a['name']??null;$fmt=$a['format']??null;$digest=$a['sha256']??null;$bytes=$a['bytes']??null;
  if(!is_string($name)||$name===''||strlen($name)>720||!preg_match('//u',$name)||str_contains($name,chr(92))||str_contains($name,'/')||str_contains($name,':')||preg_match('~[\x00-\x1f\x7f]~u',$name)||in_array($name,['.','..'],true))continue;
  if(!is_string($fmt)||!preg_match('/^[A-Z0-9]{1,12}$/D',$fmt)||!is_string($digest)||!preg_match('/^[a-f0-9]{64}$/D',$digest)||!is_int($bytes)||$bytes<0||$bytes>1000000)continue;
  $items[]=['name'=>$name,'format'=>$fmt,'sha256'=>$digest,'bytes'=>$bytes,'validated'=>true];
 }
 return json_encode(['counts'=>$counts,'artifacts'=>$items,'delivery_incomplete'=>($raw['delivery_incomplete']??false)===true],JSON_UNESCAPED_UNICODE|JSON_INVALID_UTF8_SUBSTITUTE);
}
function portal_task_controls(array $d,array $job):array {
 if(!acc_online($d)||!empty($d['paused'])||empty($d['allow_task_control'])||!acc_id($d['task_control_revision']??null)||($job['delivery']??'')!=='accepted'||!in_array($job['kind']??'', ['mission','computer'],true))return [];
 $status=$job['job_status']??'';$kind=$job['kind'];$hold=!empty($job['job_hold']);$out=[];
 if(in_array($status,['queued','running','paused','dispatching'],true))$out[]='cancel';
 if(($status==='queued'&&!$hold)||($status==='running'&&$kind==='mission'))$out[]='pause';
 if(($status==='queued'&&$hold)||($status==='paused'&&$kind==='mission'))$out[]='resume';
 return $out;
}
function acc_update_terminal(array $j):bool {return in_array($j['delivery']??'', ['rejected','expired','cancelled'],true)||in_array($j['job_status']??'', ['completed','success','up_to_date','failed','error','cancelled','interrupted','interrompida','rejected'],true);}
function acc_online(array $d): bool {return (bool)$d['active']&&!(bool)$d['revoked']&&time()-(int)$d['last_seen']<30;}
function acc_tx(callable $cb): mixed { $p=db();$p->beginTransaction();try{$out=$cb();$p->commit();return $out;}catch(Throwable $e){$p->rollBack();throw $e;} }
function acc_lock_user(int $id): array {
    $u=q('SELECT id,name,email,role,status,plan_id FROM ph_users WHERE id=? FOR UPDATE',[$id])->fetch();
    if(!$u||!entitlement($u)||!(bool)q('SELECT active FROM ph_plans WHERE id=?',[$u['plan_id']])->fetchColumn())throw new DomainException('Conta sem acesso ativo à Central.');return $u;
}
// The photo stays private: only an authenticated, owned device response can
// include the already normalized JPEG. No unauthenticated avatar URL or token
// in the browser. Bad/missing/oversize images simply use an initials fallback.
function acc_identity(array $u,array $p=[]): array {
    $out=['name'=>(string)$u['name'],'email'=>(string)$u['email']];if(($p['identity_v']??null)===2)$out['id']=(int)$u['id'];
    if(($p['plan_v']??null)===1&&!empty($u['plan_id']))try{$plan=q('SELECT name FROM ph_plans WHERE id=? AND active=1',[$u['plan_id']])->fetch();if($plan)$out['plan']=acc_str($plan['name']??'',120);}catch(Throwable){}
    if(($p['avatar_v']??null)===1&&function_exists('avatar_exists'))try{
        if(avatar_exists((int)$u['id'])){
            $path=avatar_path((int)$u['id']);$raw=@file_get_contents($path,false,null,0,131073);
            if(is_string($raw)&&strlen($raw)<=131072&&str_starts_with($raw,"\xff\xd8\xff")&&str_ends_with($raw,"\xff\xd9")){
                $digest=hash('sha256',$raw);$known=$p['avatar_etag']??null;
                if(is_string($known)&&hash_equals($digest,$known))$out['avatar_same']=$digest;
                else $out['avatar']='data:image/jpeg;base64,'.base64_encode($raw);
            }
        }
    }catch(Throwable){} // No path or file diagnostic in the authenticated API.
    return $out;
}
function acc_owned(int $uid,int $id,bool $lock=false): array {
    $d=q('SELECT id,user_id,name,generation,active,revoked,paused,last_seen,allow_mission,allow_computer,allow_chat,allow_history,allow_update,allow_settings,allow_task_control,task_control_revision,client_version FROM ph_devices WHERE id=? AND user_id=?'.($lock?' FOR UPDATE':''),[$id,$uid])->fetch();
    if(!$d)throw new DomainException('Computador não encontrado.');return $d;
}
function acc_retire(int $id): void {
    q("UPDATE ph_device_jobs SET delivery='cancelled',message='Conexão encerrada antes da confirmação.' WHERE device_id=? AND delivery IN ('pending','sent')",[$id]);
}
function acc_generate(array $u): void {
    if(!entitlement($u))throw new DomainException('Ative um plano antes de conectar um computador.');
    throttle('activation',(string)$u['id'],10,3600);
    $code=rtrim(strtr(base64_encode(random_bytes(32)),'+/','-_'),'=');
    acc_tx(function()use($u,$code){
        acc_lock_user((int)$u['id']);
        q('DELETE FROM ph_activation_codes WHERE expires<? OR (user_id=? AND device_id IS NULL)',[time(),$u['id']]);
        q('INSERT INTO ph_activation_codes (code_hash,user_id,expires) VALUES (?,?,?)',[hash('sha256',$code),$u['id'],time()+600]);
    });
    $_SESSION['activation_code']=$code; // One display, expires in ten minutes.
    go('devices');
}
function acc_web_action(string $a,array $u): never {
    if(($u['role']??'')!=='client')throw new DomainException('A Central online está disponível somente na área do cliente.');
    if($a==='device_code'){acc_generate($u);exit;}
    if($a!=='device_revoke'&&!entitlement($u))throw new DomainException('Ative um plano antes de usar a Central.');
    $id=filter_var(txt('device',20),FILTER_VALIDATE_INT,['options'=>['min_range'=>1]]);if($id===false)throw new DomainException('Computador inválido.');
    if($a==='device_power'){power_submit($u,$id);notice('Solicitação registrada. Aguarde a confirmação do Windows.');if(PHP_SAPI!=='cli'){header('Location: /?view=operation&device='.$id.'&panel=overview',true,303);exit;}go('operation',$id);}
    if($a==='device_revoke'){
        acc_tx(function()use($u,$id){q('SELECT id FROM ph_users WHERE id=? FOR UPDATE',[$u['id']]);acc_owned((int)$u['id'],$id,true);q('UPDATE ph_devices SET active=0,revoked=1,last_seen=0,allow_mission=0,allow_computer=0,allow_chat=0,allow_history=0,allow_update=0,allow_settings=0,allow_task_control=0,task_control_revision="",client_version="",generation="" WHERE id=?',[$id]);acc_retire($id);history_clear($id);settings_clear($id);work_clear($id);});
        notice('Computador desconectado. Tarefas já recebidas devem ser gerenciadas na Central.');go('devices');
    }
    if($a==='device_pause'||$a==='device_resume'){
        $paused=$a==='device_pause'?1:0;
        acc_tx(function()use($u,$id,$paused){
            acc_lock_user((int)$u['id']);$d=acc_owned((int)$u['id'],$id,true);
            if($d['revoked'])throw new DomainException('Computador desconectado.');
            q('UPDATE ph_devices SET paused=? WHERE id=?',[$paused,$id]);
            if($paused&&acc_id($d['generation']))power_invalidate($id,$d['generation']);
        });
        notice($paused?'Envios remotos pausados. Tarefas já recebidas continuam sob controle da Central.':'Envios remotos retomados, sujeitos às permissões locais.');go('devices');
    }
    if($a==='device_rename'){
        $name=txt('name',120);acc_tx(function()use($u,$id,$name){acc_lock_user((int)$u['id']);$d=acc_owned((int)$u['id'],$id,true);if($d['revoked'])throw new DomainException('Computador desconectado.');q('UPDATE ph_devices SET name=? WHERE id=?',[$name,$id]);});
        notice('Nome atualizado.');go('devices');
    }
    if($a==='device_update'||$a==='device_update_cancel'){
        $rid=txt($a==='device_update'?'request_id':'job',32);if(!acc_id($rid))throw new DomainException('Atualização inválida.');
        if($a==='device_update'&&($_POST['confirm_update']??null)!=='1')throw new DomainException('Confirme que a Central pode reiniciar durante a atualização.');
        acc_tx(function()use($a,$u,$id,$rid){
            acc_lock_user((int)$u['id']);$d=acc_owned((int)$u['id'],$id,true);
            if($d['revoked'])throw new DomainException('Computador desconectado.');
            if($a==='device_update_cancel'){
                $row=q("UPDATE ph_device_jobs SET delivery='cancelled',message='Atualização cancelada antes da entrega.' WHERE id=? AND device_id=? AND generation=? AND kind='update' AND delivery='pending'",[$rid,$id,$d['generation']]);
                if(!$row->rowCount())throw new DomainException('Atualização já entregue ou concluída; confira a Central.');return;
            }
            if(!acc_online($d)||!empty($d['paused'])||empty($d['allow_update']))throw new DomainException('Conecte o computador e autorize atualizações remotas na Central.');
            $existing=q('SELECT id,kind,generation,delivery FROM ph_device_jobs WHERE id=? AND device_id=?',[$rid,$id])->fetch();
            if($existing){if($existing['kind']!=='update'||$existing['generation']!==$d['generation'])throw new DomainException('Identificador inválido.');return;}
            q("UPDATE ph_device_jobs SET delivery='expired',message='Sem confirmação; confira a Central.' WHERE device_id=? AND delivery IN ('pending','sent') AND created<?",[$id,time()-90]);
            $active=q("SELECT id,delivery,job_status FROM ph_device_jobs WHERE device_id=? AND generation=? AND kind='update' AND delivery IN ('pending','sent','accepted') AND (delivery<>'accepted' OR job_status NOT IN ('completed','success','up_to_date','failed','error','cancelled','interrupted','interrompida','rejected')) ORDER BY created DESC,id DESC LIMIT 1",[$id,$d['generation']])->fetch();
            if($active&&!acc_update_terminal($active))throw new DomainException('Já existe uma atualização em andamento neste computador.');
            q('INSERT INTO ph_device_jobs (id,device_id,generation,kind,objective,created) VALUES (?,?,?,?,?,?)',[$rid,$id,$d['generation'],'update','update',time()]);
        });
        $returnChat=$_POST['return_chat']??'';$returnChat=is_string($returnChat)&&($returnChat==='new'||history_id($returnChat))?$returnChat:'';
        notice($a==='device_update'?'Atualização solicitada ao computador. Acompanhe o estado real.':'Atualização cancelada antes do envio.');go('operation',$id,$returnChat);
    }
    if($a==='device_work_control'||$a==='device_work_enqueue'||$a==='device_work_mission_new')work_web_action($a,$u,$id);
    if($a==='device_job_control'){
        $rid=txt('request_id',32);$target=txt('job',32);$op=txt('operation',20);
        if(!acc_id($rid)||!acc_id($target)||!in_array($op,['cancel','pause','resume'],true))throw new DomainException('Controle inválido.');
        acc_tx(function()use($u,$id,$rid,$target,$op){
            acc_lock_user((int)$u['id']);$d=acc_owned((int)$u['id'],$id,true);
            $job=q("SELECT id,kind,delivery,job_status,job_hold FROM ph_device_jobs WHERE id=? AND device_id=? AND generation=? AND kind IN ('mission','computer')",[$target,$id,$d['generation']])->fetch();
            if(!$job||!in_array($op,portal_task_controls($d,$job),true))throw new DomainException('Controle não autorizado no estado atual.');
            $obj=json_encode(['target'=>$target,'operation'=>$op,'revision'=>$d['task_control_revision']],JSON_UNESCAPED_UNICODE);
            $old=q('SELECT kind,objective FROM ph_device_jobs WHERE id=? AND device_id=? AND generation=?',[$rid,$id,$d['generation']])->fetch();
            if($old){if($old['kind']!=='control'||$old['objective']!==$obj)throw new DomainException('Identificador utilizado.');return;}
            if((int)q("SELECT COUNT(*) FROM ph_device_jobs WHERE device_id=? AND generation=? AND delivery IN ('pending','sent')",[$id,$d['generation']])->fetchColumn()>=10)throw new DomainException('Fila de envio cheia.');
            q("INSERT INTO ph_device_jobs (id,device_id,generation,kind,objective,created) VALUES (?,?,?,?,?,?)",[$rid,$id,$d['generation'],'control',$obj,time()]);
        });
        notice('Controle solicitado. Aguarde a confirmação da Central.');
        if(PHP_SAPI!=='cli'){header('Location: /?view=operation&device='.$id.'&mode=mission',true,303);exit;}go('operation',$id);
    }
    if($a==='device_cancel'){
        $rid=txt('job',32);if(!acc_id($rid))throw new DomainException('Tarefa inválida.');
        acc_tx(function()use($u,$id,$rid){acc_lock_user((int)$u['id']);acc_owned((int)$u['id'],$id,true);$row=q("UPDATE ph_device_jobs SET delivery='cancelled',message='Envio cancelado antes da entrega.' WHERE id=? AND device_id=? AND kind IN ('mission','computer','chat') AND delivery='pending'",[$rid,$id]);if(!$row->rowCount())throw new DomainException('O envio já saiu da fila. Confira a situação na Central.');});
        notice('Envio cancelado.');go('operation',$id);
    }
    if($a==='device_submit'){
        $kind=txt('kind',20);$obj=txt('objective',$kind==='chat'?24000:12000);$rid=txt('request_id',32);$chat=$kind==='chat'?txt('chat_id',32,false):'';if($chat!==''&&!history_id($chat))throw new DomainException('Conversa inválida.');
        if(!in_array($kind,['mission','computer','chat'],true)||!acc_id($rid))throw new DomainException('Tarefa inválida.');
        acc_tx(function()use($u,$id,$kind,$obj,$rid,$chat){
            acc_lock_user((int)$u['id']);$d=acc_owned((int)$u['id'],$id,true);
            if(!acc_online($d))throw new DomainException('Computador offline. Abra a Central antes de enviar.');
            if(!empty($d['paused']))throw new DomainException('Envios remotos pausados neste computador.');
            if(empty($d['allow_'.$kind]))throw new DomainException('Autorize este modo na Central local.');
            if($chat!==''&&($kind!=='chat'||empty($d['allow_history'])||!history_chat_exists($id,$d['generation'],$chat)))throw new DomainException('Conversa indisponível neste computador.');
            $existing=q('SELECT id,kind,objective,generation,delivery,chat_id FROM ph_device_jobs WHERE id=? AND device_id=?',[$rid,$id])->fetch();
            if($existing){if($existing['generation']!==$d['generation']||in_array($existing['delivery'],['cancelled','expired'],true))throw new DomainException('Atualize a página e gere um novo pedido.');if($existing['kind']!==$kind||$existing['objective']!==$obj||($existing['chat_id']??'')!==$chat)throw new DomainException('Identificador reutilizado.');return;}
            q("UPDATE ph_device_jobs SET delivery='expired',message='Sem confirmação; confira a fila local.' WHERE device_id=? AND delivery IN ('pending','sent') AND created<?",[$id,time()-90]);
            if((int)q("SELECT COUNT(*) FROM ph_device_jobs WHERE device_id=? AND delivery IN ('pending','sent')",[$id])->fetchColumn()>=10)throw new DomainException('Fila de envio cheia.');
            if($kind==='chat'&&!empty($d['allow_history']))q('INSERT INTO ph_device_jobs (id,device_id,generation,kind,objective,created,chat_id) VALUES (?,?,?,?,?,?,?)',[$rid,$id,$d['generation'],$kind,$obj,time(),$chat]);
            else q('INSERT INTO ph_device_jobs (id,device_id,generation,kind,objective,created) VALUES (?,?,?,?,?,?)',[$rid,$id,$d['generation'],$kind,$obj,time()]);
        });
        notice('Tarefa enviada à Central. Acompanhe o retorno aqui.');if($kind==='chat'&&($chat!==''||($_POST['sync_chat']??'')==='1')){go('operation',$id,$chat,$chat===''?$rid:'');}if($kind!=='chat'&&PHP_SAPI!=='cli'){header('Location: /?view=operation&device='.$id.'&mode=mission',true,303);exit;}go('operation',$id);
    }
    throw new DomainException('Operação inválida.');
}
function acc_enroll(array $p): array {
    $code=$p['setup_key']??null;$token=$p['device_token']??null;$gen=$p['generation']??null;
    if(!acc_secret($code)||!acc_secret($token)||!acc_id($gen))throw new DomainException('Chave de instalação inválida.');
    $codehash=hash('sha256',$code);$tokenhash=hash('sha256',$token);
    $hint=q('SELECT user_id FROM ph_activation_codes WHERE code_hash=?',[$codehash])->fetch();
    if(!$hint)throw new DomainException('Chave de instalação inválida.');
    return acc_tx(function()use($p,$codehash,$tokenhash,$gen,$hint){
        $uid=(int)$hint['user_id'];$account=acc_identity(acc_lock_user($uid));
        $c=q('SELECT * FROM ph_activation_codes WHERE code_hash=? AND user_id=? FOR UPDATE',[$codehash,$uid])->fetch();
        if(!$c||$c['expires']<time())throw new DomainException('Chave de instalação inválida.');
        if($c['device_id']){
            $d=q('SELECT id,token_hash,revoked FROM ph_devices WHERE id=? AND user_id=? FOR UPDATE',[$c['device_id'],$uid])->fetch();
            if(!$d||$d['revoked']||!hash_equals($d['token_hash'],$tokenhash))throw new DomainException('Chave de instalação inválida.');
            return ['ok'=>true,'device_id'=>(int)$d['id'],'account'=>$account];
        }
        if((int)q('SELECT COUNT(*) FROM ph_devices WHERE user_id=? AND revoked=0',[$uid])->fetchColumn()>=10)throw new DomainException('Limite de computadores atingido.');
        if(q('SELECT id FROM ph_devices WHERE token_hash=?',[$tokenhash])->fetch())throw new DomainException('Credencial já existente. Desconecte a instalação anterior.');
        $name=trim(acc_str($p['device_name']??'Computador Windows',120));if($name==='')$name='Computador Windows';
        q('INSERT INTO ph_devices (user_id,name,token_hash,generation) VALUES (?,?,?,?)',[$uid,$name,$tokenhash,$gen]);$id=(int)db()->lastInsertId();
        q('UPDATE ph_activation_codes SET device_id=? WHERE code_hash=?',[$id,$codehash]);
        return ['ok'=>true,'device_id'=>$id,'account'=>$account];
    });
}
// Login during installation: the existing portal password verifies the same
// active client account. The password is used only for authentication and
// never written to the device table. Existing activation codes still work.
function acc_enroll_password(array $p): array {
    $email=$p['email']??null;$pw=$p['password']??null;
    $token=$p['device_token']??null;$gen=$p['generation']??null;$name=$p['device_name']??null;
    if(!is_string($email)||strlen($email)>254||!is_string($pw)||$pw===''||strlen($pw)>28000)
        throw new DomainException('E-mail ou senha inválidos.');
    $email=strtolower(trim($email));
    if(!filter_var($email,FILTER_VALIDATE_EMAIL))throw new DomainException('E-mail ou senha inválidos.');
    if(!acc_secret($token)||!acc_id($gen)||!is_string($name)||!preg_match('/^[^\p{Cc}]{1,80}$/uD',trim($name)))
        throw new DomainException('Solicitação recusada.');
    $name=trim($name);$hash=hash('sha256',$token);
    // Share the portal's login buckets so the native route cannot expand
    // the password guessing quota. Consume them before any password hash work.
    throttle('login-ip','',40,900);throttle('login',$email,8,900);
    return acc_tx(function()use($email,$pw,$name,$hash,$gen){
        $u=q('SELECT id,name,email,role,status,plan_id,password_hash FROM ph_users WHERE email=? FOR UPDATE',[$email])->fetch();
        // Do the same password-verification path for absent users; no
        // account-status or plan disclosure until credentials are valid.
        $stored=$u['password_hash']??'$2y$12$YyFSGc5CcJ7wqjEx5XgKx.EQH/PScsYp9ZYvH0yFNiZTm3u3nKC6W';
        try{$valid=verify_pass($pw,$stored);}catch(ValueError){$valid=false;}
        if(!$valid||!$u||$u['status']!=='active')throw new DomainException('E-mail ou senha inválidos.');
        if(!entitlement($u))throw new DomainException('Conta sem acesso ativo à Central.');
        $uid=(int)$u['id'];acc_lock_user($uid);$account=acc_identity($u);
        // The row lock on the authenticated user serializes quota checks.
        // A lost HTTPS response may be retried with the exact same token;
        // a different account cannot claim the existing credential.
        $d=q('SELECT id,user_id,generation,name,revoked FROM ph_devices WHERE token_hash=?',[$hash])->fetch();
        if($d){
            if((int)$d['user_id']!==$uid||$d['revoked']||!hash_equals($d['generation'],$gen)||$d['name']!==$name)
                throw new DomainException('Credencial já existente. Desconecte a instalação anterior.');
            return ['ok'=>true,'device_id'=>(int)$d['id'],'account'=>$account];
        }
        if((int)q('SELECT COUNT(*) FROM ph_devices WHERE user_id=? AND revoked=0',[$uid])->fetchColumn()>=10)
            throw new DomainException('Limite de computadores atingido.');
        q('INSERT INTO ph_devices (user_id,name,token_hash,generation) VALUES (?,?,?,?)',[$uid,$name,$hash,$gen]);
        return ['ok'=>true,'device_id'=>(int)db()->lastInsertId(),'account'=>$account];
    });
}
// Native account pages use the same authenticated device session. Only the
// account bound to that device is read; saving changes the existing safe name
// field only, never a credential, plan or payment.
function acc_profile_details(array $u,array $p,bool $save):array {
    $allowed=['action','device_token','generation','identity_v','plan_v','avatar_v','avatar_etag'];
    if($save)$allowed[]='name';
    if(array_diff(array_keys($p),$allowed))throw new DomainException('Solicitação de perfil inválida.');
    if($save){
        $name=$p['name']??null;
        if(!is_string($name)||strlen($name)>480||!preg_match('/^[^\p{Cc}]{1,120}$/uD',trim($name)))
            throw new DomainException('Informe um nome válido de até 120 caracteres.');
        $name=trim($name);
        q('UPDATE ph_users SET name=? WHERE id=?',[$name,(int)$u['id']]);$u['name']=$name;
    }
    $plan=q('SELECT name,description,price_cents,active FROM ph_plans WHERE id=? AND active=1',[(int)$u['plan_id']])->fetch();
    if(!$plan||empty($plan['active']))throw new DomainException('Plano ativo indisponível.');
    $details=['name'=>acc_str($plan['name']??'',480),'description'=>acc_str($plan['description']??'',4000),
              'price_cents'=>($plan['price_cents']??null)===null?null:(int)$plan['price_cents'],'active'=>true];
    $identity=acc_identity($u,array_replace($p,['identity_v'=>2,'plan_v'=>1]));
    $identity['plan']=$details['name'];
    return ['ok'=>true,'licensed'=>true,'account'=>$identity,'plan_details'=>$details];
}
function acc_avatar_action(array $u,array $p,string $action):array {
    $allowed=['action','generation','device_token','identity_v','plan_v','avatar_v','avatar_etag'];
    if($action==='account_avatar_upload')$allowed[]='avatar';
    if(array_diff(array_keys($p),$allowed))throw new DomainException('Solicitação de foto inválida.');
    if(!function_exists('avatar_native_upload')||!function_exists('avatar_remove_account'))throw new DomainException('Fotos indisponíveis nesta hospedagem.');
    $uid=(int)$u['id'];
    // Confirm the plan before touching the filesystem. Afterwards read only
    // the normalized avatar; no second database operation can reject an
    // otherwise successful photo mutation.
    $response=acc_profile_details($u,['action'=>'account_profile','identity_v'=>2,'plan_v'=>1],false);
    throttle('avatar',(string)$uid,20,3600);
    if($action==='account_avatar_upload')avatar_native_upload($uid,$p['avatar']??null);
    else avatar_remove_account($uid);
    // Ignore a pre-mutation ETag. Upload returns the freshly encoded photo;
    // removal returns no avatar, so the native account cache is cleared.
    $fresh=acc_identity($u,['identity_v'=>2,'avatar_v'=>1]);
    $fresh['plan']=$response['plan_details']['name'];$response['account']=$fresh;
    return $response+($action==='account_avatar_upload'?['avatar_changed'=>true]:['avatar_removed'=>true]);
}
function acc_device(array $p): array {
    $a=$p['action']??null;if($a==='enroll')return acc_enroll($p);
    if($a==='enroll_account')return acc_enroll_password($p);
    $token=$p['device_token']??null;
    if(!acc_secret($token)||!in_array($a,['activate','disable','poll','ack','verify','settings_fetch','account_profile','account_profile_save','account_avatar_upload','account_avatar_remove'],true))throw new DomainException('Dispositivo não autorizado.');
    $hash=hash('sha256',$token);
    $hint=q('SELECT id,user_id FROM ph_devices WHERE token_hash=?',[$hash])->fetch();
    if(!$hint)throw new DomainException('Dispositivo não autorizado.');
    return acc_tx(function()use($p,$a,$hash,$hint){
        $lockedUser=acc_lock_user((int)$hint['user_id']);
        $account=in_array($a,['account_profile','account_profile_save','account_avatar_upload','account_avatar_remove'],true)?null:acc_identity($lockedUser,$p);
        $d=q('SELECT * FROM ph_devices WHERE id=? AND token_hash=? FOR UPDATE',[$hint['id'],$hash])->fetch();
        if(!$d||$d['revoked'])throw new DomainException('Dispositivo não autorizado.');
        $id=(int)$d['id'];$g=$p['generation']??null;
        if($a==='disable'){
            q('UPDATE ph_devices SET active=0,last_seen=0,allow_mission=0,allow_computer=0,allow_chat=0,allow_history=0,allow_update=0,allow_settings=0,allow_task_control=0,task_control_revision="",client_version="",generation="" WHERE id=?',[$id]);acc_retire($id);history_clear($id);settings_clear($id);work_clear($id);return ['ok'=>true];
        }
        if(!acc_id($g))throw new DomainException('Solicitação recusada.');
        if($a==='activate'){
            if($d['generation']!==$g||!$d['active']){
                acc_retire($id);history_clear($id);settings_clear($id);work_clear($id);
                q('UPDATE ph_devices SET generation=?,active=1,last_seen=?,allow_mission=0,allow_computer=0,allow_chat=0,allow_history=0,allow_update=0,allow_settings=0,allow_task_control=0,task_control_revision="",client_version="" WHERE id=?',[$g,time(),$id]);
            }
            return ['ok'=>true,'licensed'=>true,'account'=>$account];
        }
        if(!$d['active']||!hash_equals($d['generation'],$g))throw new DomainException('Acesso desativado.');
        if($a==='account_profile'||$a==='account_profile_save')return acc_profile_details($lockedUser,$p,$a==='account_profile_save');
        if($a==='account_avatar_upload'||$a==='account_avatar_remove')return acc_avatar_action($lockedUser,$p,$a);
        if($a==='settings_fetch')return settings_fetch($d,$p);
        if($a==='verify')return ['ok'=>true,'licensed'=>true,'account'=>$account];
        if($a==='ack'){
            $ack=$p['ack']??null;if(!is_array($ack)||!acc_id($ack['id']??null)||!is_bool($ack['accepted']??null))throw new DomainException('Solicitação recusada.');
            if(($ack['kind']??null)==='power'){power_ack($d,$ack);return ['ok'=>true];}
            $ctrl=q("SELECT objective FROM ph_device_jobs WHERE id=? AND device_id=? AND generation=? AND kind='control' AND delivery IN ('sent','expired')",[$ack['id'],$id,$g])->fetch();
            q("UPDATE ph_device_jobs SET delivery=?,message=? WHERE id=? AND device_id=? AND generation=? AND delivery IN ('pending','sent','expired')",[$ack['accepted']?'accepted':'rejected',acc_str($ack['message']??'',500),$ack['id'],$id,$g]);
            if($ctrl){
                $bound=json_decode($ctrl['objective'],true);
                if(is_array($bound)&&acc_id($bound['target']??null)){
                    q("UPDATE ph_device_jobs SET message=? WHERE id=? AND device_id=? AND generation=? AND kind IN ('mission','computer') AND delivery='accepted'",[acc_str($ack['message']??'',500),$bound['target'],$id,$g]);
                }
            }
            if(!empty($d['allow_history'])&&$ack['accepted']&&history_id($ack['chat_id']??null))q("UPDATE ph_device_jobs SET chat_id=? WHERE id=? AND device_id=? AND generation=? AND kind='chat' AND chat_id IS NOT NULL AND (chat_id='' OR chat_id=?)",[$ack['chat_id'],$ack['id'],$id,$g,$ack['chat_id']]);
            return ['ok'=>true];
        }
        $s=$p['snapshot']??[];if(!is_array($s))throw new DomainException('Solicitação recusada.');
        $pol=$s['policy']??[];if(!is_array($pol))$pol=[];
        $version=$s['client_version']??'';$version=is_string($version)&&preg_match('/^v?\d+\.\d+\.\d+(?:[-+][a-zA-Z0-9.-]{1,20})?$/D',$version)&&strlen($version)<=32?$version:'';
        q('UPDATE ph_devices SET last_seen=?,allow_mission=?,allow_computer=?,allow_chat=?,client_version=? WHERE id=?',[time(),($pol['mission']??false)===true?1:0,($pol['computer']??false)===true?1:0,($pol['chat']??false)===true?1:0,$version,$id]);
        $controlAdvertised=array_key_exists('control',$pol);
        $control=($pol['control']??false)===true&&acc_id($s['control_revision']??null);
        $revision=$control?$s['control_revision']:'';
        $changed=$control!==!empty($d['allow_task_control'])||$revision!==($d['task_control_revision']??'');
        if($changed){
            q('UPDATE ph_devices SET allow_task_control=?,task_control_revision=? WHERE id=?',[$control?1:0,$revision,$id]);
            // Commands queued under the previous grant never become valid again.
            q("UPDATE ph_device_jobs SET delivery='rejected',message='Controle revogado na Central.' WHERE device_id=? AND generation=? AND kind='control' AND delivery IN ('pending','sent')",[$id,$g]);
        }
        $pol['control']=$control;
        $powerAdvertised=array_key_exists('power',$pol);$powerGranted=false;
        try{$powerGranted=power_sync($d,$pol['power']??false,$s['power_sync']??null);}catch(Throwable){$powerGranted=false;}
        $workAdvertised=array_key_exists('work',$pol);
        $workEnabled=($pol['work']??false)===true;
        $workControl=$workEnabled&&($pol['work_control']??false)===true;
        try{$workAck=work_apply($id,$g,$workEnabled,$workControl,$s['work_sync']??null);}catch(DomainException|TypeError|JsonException){$workAck=null;}
        $pol['work_control']=$workAck!==null&&$workControl;
        $update=($pol['update']??false)===true;if($update!==!empty($d['allow_update']))q('UPDATE ph_devices SET allow_update=? WHERE id=?',[$update?1:0,$id]);
        $settings=($pol['settings']??false)===true;if($settings!==!empty($d['allow_settings']))q('UPDATE ph_devices SET allow_settings=? WHERE id=?',[$settings?1:0,$id]);
        if(!$settings){if(!empty($d['allow_settings']))settings_clear($id);}elseif(isset($s['config_sync'])){try{$configOk=settings_sync($id,$g,$s['config_sync']);}catch(DomainException|TypeError|JsonException){$configOk=false;}} 
        $history=($pol['history']??false)===true;
        if($history!==!empty($d['allow_history']))q('UPDATE ph_devices SET allow_history=? WHERE id=?',[$history?1:0,$id]);
        if(!$history){if(!empty($d['allow_history']))history_clear($id);}
        elseif(isset($s['chat_sync'])){try{history_apply($id,$g,$s['chat_sync']);}catch(DomainException){$historyOk=false;}}
        if(is_array($s['jobs']??null))foreach(array_slice($s['jobs'],0,30) as $j){
            if(!is_array($j)||!acc_id($j['request_id']??null))continue;
            q("UPDATE ph_device_jobs SET delivery='accepted',job_status=?,progress=?,result=?,error=? WHERE id=? AND device_id=? AND generation=? AND delivery IN ('sent','accepted','expired')",[acc_str($j['status']??'',60),acc_str($j['progress']??'',1200),acc_str($j['result']??'',12000),acc_str($j['error']??'',2000),$j['request_id'],$id,$g]);
            if(array_key_exists('task_receipt',$j)){
                q("UPDATE ph_device_jobs SET evidence_json=?,job_hold=? WHERE id=? AND device_id=? AND generation=? AND kind IN ('mission','computer') AND delivery='accepted'",[acc_task_receipt($j['task_receipt']),($j['hold']??false)===true?1:0,$j['request_id'],$id,$g]);
            }
            if($history&&history_id($j['chat_id']??null))q("UPDATE ph_device_jobs SET chat_id=? WHERE id=? AND device_id=? AND generation=? AND kind='chat' AND chat_id IS NOT NULL AND (chat_id='' OR chat_id=?)",[$j['chat_id'],$j['request_id'],$id,$g,$j['chat_id']]);
        }
        q("UPDATE ph_device_jobs SET delivery='expired',message='Sem confirmação; confira a fila local.' WHERE device_id=? AND delivery IN ('pending','sent') AND created<?",[$id,time()-90]);
        q('DELETE FROM ph_device_jobs WHERE device_id=? AND created<?',[$id,time()-2592000]); // 30 days
        $j=!empty($d['paused'])?false:q("SELECT id,kind,objective FROM ph_device_jobs WHERE device_id=? AND generation=? AND (delivery='pending' OR (delivery='sent' AND sent<?)) ORDER BY created,id LIMIT 1",[$id,$g,time()-10])->fetch();
        if($j&&($pol[$j['kind']]??false)!==true){q("UPDATE ph_device_jobs SET delivery='rejected',message='Permissão local não disponível.' WHERE id=? AND device_id=?",[$j['id'],$id]);$j=false;}
        if($j&&$j['kind']==='chat'&&$history){$j['chat_id']=(string)(q('SELECT chat_id FROM ph_device_jobs WHERE id=? AND device_id=? AND generation=?',[$j['id'],$id,$g])->fetchColumn()??'');}
        if($j){q("UPDATE ph_device_jobs SET delivery='sent',sent=? WHERE id=? AND device_id=?",[time(),$j['id'],$id]);$j['generation']=$g;}
        if($powerAdvertised){try{if($j)power_invalidate($id,$g);else $j=power_deliver($d,$powerGranted);}catch(Throwable){/* No power command is sent on a state-store failure. */}}
        // Confirm what was committed on this same authenticated device, not
        // merely what the client requested. A portal pause is independent.
        $effective=acc_owned((int)$hint['user_id'],$id);$policyAck=[];foreach(['chat','history','update','settings'] as $key)$policyAck[$key]=!empty($effective['allow_'.$key]);if($controlAdvertised)$policyAck['control']=!empty($effective['allow_task_control']);
        if($powerAdvertised)$policyAck['power']=$powerGranted;
        if($workAdvertised){$policyAck['work']=$workAck!==null;$policyAck['work_control']=$pol['work_control'];}
        return ['ok'=>true,'licensed'=>true,'command'=>$j?:null,'account'=>$account,'policy_ack'=>$policyAck] + ($workAdvertised?['work_ack'=>$workAck]:[])+(($historyOk??true)?[]:['history_ok'=>false])+(isset($configOk)?['config_ok'=>$configOk]:[]);
    });
}
function acc_reply(array $out,int $status=200): never {http_response_code($status);header('Content-Type: application/json; charset=utf-8');echo json_encode($out,JSON_UNESCAPED_UNICODE|JSON_INVALID_UTF8_SUBSTITUTE);exit;}
// RFC 6750-style bearer credential for native 4.0.4. Older supported
// clients use their existing JSON device_token field. Never try one transport
// after the other: reject mixed credentials and preserve explicit protocols.
function acc_bearer_payload(array $p,mixed $authorization):array {
    if($authorization===null||$authorization===''){if(in_array($p['action']??null,['account_profile','account_profile_save','account_avatar_upload','account_avatar_remove'],true))throw new DomainException('Dispositivo não autorizado.');return $p;}
    if(!is_string($authorization)||!preg_match('/^Bearer ([A-Za-z0-9_-]{32,128})$/Di',$authorization,$m)||
       array_key_exists('device_token',$p)||!in_array($p['action']??null,['activate','verify','poll','ack','disable','settings_fetch','account_profile','account_profile_save','account_avatar_upload','account_avatar_remove'],true))
        throw new DomainException('Dispositivo não autorizado.');
    $p['device_token']=$m[1];
    return $p;
}
function account_api(): never {
    if(($_SERVER['REQUEST_METHOD']??'')!=='POST')acc_reply(['ok'=>false,'error'=>'Método inválido.'],405);
    if(!str_starts_with(strtolower($_SERVER['CONTENT_TYPE']??''),'application/json')||(int)($_SERVER['CONTENT_LENGTH']??0)>ACCOUNT_API_LIMIT)acc_reply(['ok'=>false,'error'=>'Solicitação inválida.'],400);
    try{
        $raw=file_get_contents('php://input',false,null,0,ACCOUNT_API_LIMIT+1);
        if($raw===false||strlen($raw)>ACCOUNT_API_LIMIT)throw new DomainException('Solicitação recusada.');
        $p=json_decode($raw,true,16,JSON_THROW_ON_ERROR);
        if(!is_array($p))throw new DomainException('Solicitação recusada.');
        $auth=$_SERVER['HTTP_AUTHORIZATION']??null;$redirected=$_SERVER['REDIRECT_HTTP_AUTHORIZATION']??null;
        if($auth!==null&&$redirected!==null&&$auth!==$redirected)throw new DomainException('Dispositivo não autorizado.');
        // CGI/Apache can expose the same genuine header through either normal
        // variable. This does not synthesize a missing Authorization header.
        $p=acc_bearer_payload($p,$auth??$redirected);
        if(($p['action']??null)==='enroll')throttle('device-enroll','',30,600);
        acc_reply(acc_device($p));
    }catch(DomainException $x){acc_reply(['ok'=>false,'error'=>$x->getMessage()],403);}
     catch(JsonException){acc_reply(['ok'=>false,'error'=>'Solicitação inválida.'],400);}
     catch(Throwable){acc_reply(['ok'=>false,'error'=>'Servidor indisponível. Confira a configuração de hospedagem.'],503);}
}
