<?php
declare(strict_types=1);

/** Browser-mediated native connection using OAuth device grant semantics plus
 * PKCE-style S256. The public request ID navigates the browser; it is not a
 * device credential. No portal password, verifier, or device token in URLs.
 */
const NATIVE_CLIENT='patyhub-windows';
const NATIVE_SCOPE='device.connect';
const NATIVE_GRANT='urn:ietf:params:oauth:grant-type:device_code';
const NATIVE_TTL=600;
const NATIVE_INTERVAL=5;
function native_b64(string $raw):string {return rtrim(strtr(base64_encode($raw),'+/','-_'),'=');}
function native_challenge(mixed $v):bool {return is_string($v)&&preg_match('/^[A-Za-z0-9_-]{43}$/D',$v)===1;}
function native_verifier(mixed $v):bool {return is_string($v)&&preg_match('/^[A-Za-z0-9._~-]{43,128}$/D',$v)===1;}
function native_error(string $code,int $retry=0):array {
    $r=['ok'=>false,'error'=>$code];if($retry>0)$r['interval']=$retry;return $r;
}
function native_start(array $p):array {
    if(($p['client_id']??null)!==NATIVE_CLIENT||($p['scope']??null)!==NATIVE_SCOPE||
       ($p['code_challenge_method']??null)!=='S256'||!native_challenge($p['code_challenge']??null))
        return native_error('invalid_request');
    $email=$p['email']??null;$name=$p['device_name']??null;
    if(!is_string($email)||strlen($email)>254||!is_string($name)||!preg_match('/^[^\p{Cc}]{1,80}$/uD',trim($name)))
        return native_error('invalid_request');
    $email=strtolower(trim($email));if(!filter_var($email,FILTER_VALIDATE_EMAIL))return native_error('invalid_request');
    // Creating a request does not confirm whether an account exists.
    throttle('native-device-start','',30,600);
    $request=bin2hex(random_bytes(16));$code=native_b64(random_bytes(32));$now=time();
    q('DELETE FROM ph_device_authorizations WHERE expires<?',[$now]);
    q('INSERT INTO ph_device_authorizations (request_id,device_code_hash,expected_email,device_name,code_challenge,expires) VALUES (?,?,?,?,?,?)',
       [$request,hash('sha256',$code),$email,trim($name),$p['code_challenge'],$now+NATIVE_TTL]);
    $uri=PORTAL_ORIGIN.'/?view=native_authorize';
    return ['ok'=>true,'device_code'=>$code,'verification_uri'=>$uri,'verification_uri_complete'=>$uri.'&request='.$request,
            'expires_in'=>NATIVE_TTL,'interval'=>NATIVE_INTERVAL];
}
function native_request_id(mixed $v):bool{return acc_id($v);}
function native_read_request(string $id,bool $lock=false):array|false {
    return q('SELECT * FROM ph_device_authorizations WHERE request_id=?'.($lock?' FOR UPDATE':''),[$id])->fetch();
}
// Browser consent only: caller has a valid portal session and checked CSRF.
// Lock grant first, then the expected account, same order as token exchange.
function native_portal_consent_version(string $passwordHash):string{return hash('sha256','patyhub-portal-defaults-v1|'.$passwordHash);}
function native_consent(string $id,array $user,string $auth_version,bool $approve,bool $portalDefaults=false):void {
    acc_tx(function()use($id,$user,$auth_version,$approve,$portalDefaults){
        $r=native_read_request($id,true);if(!$r||(int)$r['expires']<=time()||$r['status']!=='pending')
            throw new DomainException('Solicitação expirada. Abra a Central e faça uma nova solicitação.');
        if(strtolower((string)$user['email'])!==$r['expected_email'])
            throw new DomainException('Entre com a conta solicitada pela Central.');
        $u=acc_lock_user((int)$user['id']);
        $hash=q('SELECT password_hash FROM ph_users WHERE id=?',[(int)$user['id']])->fetchColumn();
        if(!hash_equals(hash('sha256',(string)$hash),$auth_version)||strtolower((string)$u['email'])!==$r['expected_email'])
            throw new DomainException('Sessão expirada. Entre novamente.');
        q('UPDATE ph_device_authorizations SET status=?,approved_user=?,auth_version=? WHERE request_id=?',
           [$approve?'approved':'denied',(int)$u['id'],$approve&&$portalDefaults?native_portal_consent_version((string)$hash):$auth_version,$id]);
    });
}
function native_exchange(array $p):array {
    if(($p['client_id']??null)!==NATIVE_CLIENT||($p['grant_type']??null)!==NATIVE_GRANT||
        !acc_secret($p['device_code']??null)||!native_verifier($p['code_verifier']??null)||
        array_key_exists('device_token',$p)||!acc_id($p['generation']??null))
        return native_error('invalid_request');
    // Bound per-IP traffic and per-grant polling; no password attempts here.
    throttle('native-device-token','',300,600);
    $hash=hash('sha256',$p['device_code']);$challenge=native_b64(hash('sha256',$p['code_verifier'],true));
    $gen=$p['generation'];$code=$p['device_code'];$verifier=$p['code_verifier'];
    return acc_tx(function()use($hash,$challenge,$gen,$code,$verifier){
        $r=q('SELECT * FROM ph_device_authorizations WHERE device_code_hash=? FOR UPDATE',[$hash])->fetch();
        if(!$r||!hash_equals($r['code_challenge'],$challenge))return native_error('invalid_grant');
        if((int)$r['expires']<=time())return native_error('expired_token');
        if($r['status']==='denied')return native_error('access_denied');
        if($r['status']==='pending'){
            $now=time();
            if($now-(int)$r['last_poll']<NATIVE_INTERVAL)return native_error('slow_down',NATIVE_INTERVAL+5);
            q('UPDATE ph_device_authorizations SET last_poll=? WHERE request_id=?',[$now,$r['request_id']]);
            return native_error('authorization_pending',NATIVE_INTERVAL);
        }
        // Approval belongs to the expected active client and current password
        // session version; changes/revocation before exchange invalidate it.
        try{$uid=(int)$r['approved_user'];$u=acc_lock_user($uid);}catch(DomainException){return native_error('access_denied');}
        $version=q('SELECT password_hash FROM ph_users WHERE id=?',[$uid])->fetchColumn();
        $portalDefaults=is_string($r['auth_version'])&&hash_equals($r['auth_version'],native_portal_consent_version((string)$version));
        if(strtolower((string)$u['email'])!==$r['expected_email']||!is_string($r['auth_version'])||
            (!$portalDefaults&&!hash_equals($r['auth_version'],hash('sha256',(string)$version))))return native_error('access_denied');
        // An opaque server-issued bearer key, recoverable only by this exact
        // unexpired device grant + verifier and the private server key. Store
        // only its hash in ph_devices. No plaintext access token in the DB.
        $key=cfg()['app_key']??null;
        if(!is_string($key)||!preg_match('/^[a-f0-9]{64}$/D',$key))return native_error('temporarily_unavailable');
        $token=native_b64(hash_hmac('sha256',"patyhub-device-v2|".$r['request_id'].'|'.$code.'|'.$verifier,hex2bin($key),true));
        $tokenhash=hash('sha256',$token);

        if($r['device_id']){
            $existing=q('SELECT id,user_id,token_hash,generation,revoked FROM ph_devices WHERE id=? AND user_id=? FOR UPDATE',[$r['device_id'],$uid])->fetch();
            if(!$existing||$existing['revoked']||!hash_equals($existing['token_hash'],$tokenhash)||!hash_equals($existing['generation'],$gen))
                return native_error('invalid_grant');
            // Lost HTTPS reply: idempotent only for the same verifier and token.
            return ['ok'=>true,'device_id'=>(int)$existing['id'],'account'=>acc_identity($u,['identity_v'=>2]),'access_token'=>$token,'token_type'=>'Bearer']+($portalDefaults?['portal_defaults'=>true]:[]);
        }
        if((int)q('SELECT COUNT(*) FROM ph_devices WHERE user_id=? AND revoked=0',[$uid])->fetchColumn()>=10)
            return native_error('device_limit');
        if(q('SELECT id FROM ph_devices WHERE token_hash=?',[$tokenhash])->fetch())return native_error('invalid_grant');
        q('INSERT INTO ph_devices (user_id,name,token_hash,generation) VALUES (?,?,?,?)',[$uid,$r['device_name'],$tokenhash,$gen]);
        $id=(int)db()->lastInsertId();
        q('UPDATE ph_device_authorizations SET device_id=? WHERE request_id=?',[$id,$r['request_id']]);
        // Enrollment itself never grants remote task permission.
        return ['ok'=>true,'device_id'=>$id,'account'=>acc_identity($u,['identity_v'=>2]),'access_token'=>$token,'token_type'=>'Bearer']+($portalDefaults?['portal_defaults'=>true]:[]);
    });
}
function native_http_input():array {
    if(($_SERVER['REQUEST_METHOD']??'')!=='POST'||strtolower(trim(explode(';',$_SERVER['CONTENT_TYPE']??'')[0]))!=='application/x-www-form-urlencoded'||
       (int)($_SERVER['CONTENT_LENGTH']??0)>8192)throw new DomainException('invalid_request');
    // Browser forms only use the authenticated consent page. Native endpoints
    // have no ambient cookie authorization and accept explicit grant fields.
    return $_POST;
}
function native_auth_start_http():never {
    try{$r=native_start(native_http_input());acc_reply($r,$r['ok']?200:400);}
    catch(DomainException){acc_reply(native_error('invalid_request'),400);}
    catch(Throwable){acc_reply(native_error('temporarily_unavailable'),503);}
}
function native_auth_token_http():never {
    try{$r=native_exchange(native_http_input());acc_reply($r,$r['ok']?200:400);}
    catch(DomainException){acc_reply(native_error('slow_down',10),429);}
    catch(Throwable){acc_reply(native_error('temporarily_unavailable'),503);}
}
function native_auth_page():never {
    $incoming=$_GET['request']??null;
    if(native_request_id($incoming))$_SESSION['native_device_request']=$incoming;
    $id=$_SESSION['native_device_request']??null;$u=user();
    if(!native_request_id($id)){http_response_code(400);exit('Solicitação de computador inválida.');}
    if(!$u)go('login');
    $message='';$success=false;$request=null;
    try{
        if(($_SERVER['REQUEST_METHOD']??'')==='POST'){
            check_post();
            if(!is_string($_POST['request_id']??null)||!hash_equals($id,$_POST['request_id'])||
               !in_array($_POST['decision']??null,['approve','approve_portal','deny'],true))throw new DomainException('Solicitação inválida.');
            $approve=in_array($_POST['decision'],['approve','approve_portal'],true);
            native_consent($id,$u,(string)($_SESSION['auth_version']??''),$approve,$_POST['decision']==='approve_portal');
            $success=true;$message=$approve?'Computador autorizado. Volte à Central.':'Solicitação recusada.';
            unset($_SESSION['native_device_request']);
        }else{
            $request=native_read_request($id);
            if(!$request||(int)$request['expires']<=time()||$request['status']!=='pending')throw new DomainException('Solicitação expirada ou já respondida. Volte à Central.');
            if(strtolower((string)$u['email'])!==$request['expected_email'])throw new DomainException('Entre com a conta solicitada pela Central.');
            if(!entitlement($u))throw new DomainException('A vinculação exige uma conta cliente ativa com plano ativo.');
        }
    }catch(DomainException $x){$message=$x->getMessage();$request=null;}
    catch(Throwable){$message='O portal não conseguiu verificar a solicitação. Volte à Central.';$request=null;}
    ?><!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Autorizar computador | PatyHub</title><link rel="stylesheet" href="/portal.css?v=4"></head>
    <body class="public-site"><main class="section wrap narrow"><div class="auth-form"><h1>Autorizar computador</h1>
    <?php if($message!==''):?><p role="status" class="alert <?=$success?'success':'error'?>"><?=e($message)?></p><?php endif?>
    <?php if($request):?><p>Você está conectado como <strong><?=e($u['email'])?></strong>.</p><p>Computador solicitado: <strong><?=e($request['device_name'])?></strong>.</p>
    <p>Confirme somente se você acabou de iniciar a conexão no aplicativo PatyHub. A autorização vincula este computador à tua conta e permite, inicialmente, conversa e histórico sincronizados, configurações e instruções sincronizadas, ajustes remotos comuns e atualizações oficiais. Tudo pode ser revogado nas configurações locais. Não concede controle arbitrário do computador, câmera, captura de tela, microfone remoto, senhas nem acesso a arquivos. Nenhuma senha é enviada à Central.</p>
    <form method="post" action="/?view=native_authorize"><?=csrf()?><input type="hidden" name="request_id" value="<?=e($id)?>">
    <button class="btn primary" name="decision" value="approve_portal" type="submit">Autorizar este computador</button> <button class="btn ghost" name="decision" value="deny" type="submit">Recusar</button></form>
    <?php elseif(!$success):?><p><a href="/?view=login">Entrar com outra conta</a></p><?php endif?>
    <p><a href="/?view=devices">Ir ao portal</a></p></div></main></body></html><?php exit;
}
