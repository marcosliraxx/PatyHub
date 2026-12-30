<?php
declare(strict_types=1);
// PatyHub private mobile relay. Requires PHP 8.1+ and HTTPS.
// Only the paired owner's Central is allowed to poll; no OS/API proxy.
const PATY_ORIGIN = 'https://patyhub.digital.log.br';
const SETUP_HASH = '__SETUP_HASH__';
const COOKIE = '__Host-patyhub-relay';
const LIMIT = 800000;
header('Cache-Control: no-store, max-age=0');
header('X-Content-Type-Options: nosniff');
header('X-Frame-Options: DENY');
header('Referrer-Policy: no-referrer');
header('Permissions-Policy: camera=(), microphone=(), geolocation=()');
header("Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'");
if (($_SERVER['HTTPS'] ?? '') !== 'on' && ($_SERVER['HTTPS'] ?? '') !== '1') {
    http_response_code(403); exit('Este painel exige HTTPS válido.');
}
if (strtolower($_SERVER['HTTP_HOST'] ?? '') !== parse_url(PATY_ORIGIN, PHP_URL_HOST)) {
    http_response_code(403); exit('Endereço inválido.');
}
header('Strict-Transport-Security: max-age=31536000');
function reply(array $out, int $status=200): never {
    http_response_code($status);header('Content-Type: application/json; charset=utf-8');
    echo json_encode($out, JSON_UNESCAPED_UNICODE|JSON_INVALID_UTF8_SUBSTITUTE);exit;
}
class RelayError extends RuntimeException {}
function fail(string $msg='Solicitação recusada.',int $code=400): never {throw new RelayError($msg,$code);}
function valid_token(mixed $v): bool {return is_string($v) && preg_match('/^[A-Za-z0-9_-]{32,128}$/D',$v)===1;}
function digest(string $v): string {return hash('sha256',$v);}
function same(mixed $a,mixed $b): bool {return is_string($a)&&is_string($b)&&hash_equals($a,$b);}
function gen(mixed $v): bool {return is_string($v)&&preg_match('/^[a-f0-9]{32}$/D',$v)===1;}
function bounded(mixed $v,int $n): string {return is_string($v)?substr($v,0,$n):'';}
function fresh(array $s): bool {return !empty($s['active']) && time()-(int)($s['seen']??0)<30;}
function cookie_set(string $v,int $when): void {
    setcookie(COOKIE,$v,['expires'=>$when,'path'=>'/','secure'=>true,'httponly'=>true,'samesite'=>'Strict']);
}
function private_dir(): string {
    // cPanel home directory, deliberately outside public_html and subdomain roots.
    $dir=realpath(__DIR__);$root=realpath($_SERVER['DOCUMENT_ROOT']??'');
    if(!$dir||!$root||!preg_match('#^(/home[0-9]*/[^/]+)(?:/|$)#',$dir,$m)) fail('Hospedagem sem diretório privado reconhecido.',503);
    $home=realpath($m[1]);if(!$home||$home!==$m[1])fail('Diretório privado indisponível.',503);
    $data=$home.'/.patyhub-relay-'.substr(hash('sha256',PATY_ORIGIN),0,16);
    if($data===$root||str_starts_with($data.'/',rtrim($root,'/').'/')||str_starts_with($data.'/',rtrim($dir,'/').'/')||is_link($data))
        fail('Armazenamento não pode ficar na pasta pública.',503);
    if(!is_dir($data) && !@mkdir($data,0700,true) && !is_dir($data))fail('Não foi possível criar armazenamento privado.',503);
    if(!is_dir($data)||is_link($data)||!@chmod($data,0700))fail('Armazenamento privado indisponível.',503);
    return $data;
}
function with_state(callable $fn): array {
    $dir=private_dir();$lock=@fopen($dir.'/state.lock','c+b');
    if(!$lock||!flock($lock,LOCK_EX)) fail('Servidor ocupado.',503);
    @chmod($dir.'/state.lock',0600);
    try{
        $path=$dir.'/state.json';
        if(is_link($path))fail('Armazenamento privado indisponível.',503);
        $raw=is_file($path)?file_get_contents($path,false,null,0,2000001):null;
        $s=$raw===null?[]:json_decode($raw,true);
        if(!is_array($s)||($raw!==null&&strlen($raw)>2000000))fail('Estado indisponível.',503);
        $now=time();
        $s['requests']=array_values(array_filter($s['requests']??[],fn($j)=>($j['created']??0)>$now-86400));
        foreach($s['requests'] as &$j)if(in_array($j['status'],['pending','sent'],true)&&$j['created']<$now-90){$j['status']='expired';$j['message']='Não confirmado pelo computador; verifique a fila local antes de reenviar.';}
        unset($j);
        $out=$fn($s);
        $json=json_encode($s,JSON_UNESCAPED_UNICODE|JSON_INVALID_UTF8_SUBSTITUTE);
        if($json===false||strlen($json)>2000000)fail('Estado excedeu limite.',503);
        $tmp=tempnam($dir,'state-');if($tmp===false)fail('Estado indisponível.',503);
        if(!@chmod($tmp,0600)||file_put_contents($tmp,$json)!==strlen($json)||!@rename($tmp,$path)){
            @unlink($tmp);fail('Não foi possível gravar estado.',503);
        }
        return $out;
    }finally{flock($lock,LOCK_UN);fclose($lock);}
}
function phone_session(array $s,array $d,bool $csrf=true): void {
    $token=$_COOKIE[COOKIE]??'';
    if(!valid_token($token)||empty($s['active'])||($s['session_exp']??0)<time()||!same($s['session']??null,digest($token)))fail('Pareie este aparelho na Central.',401);
    if($csrf&&!same($s['csrf']??null,$d['csrf']??null))fail('Sessão inválida.',403);
}
function reset_sessions(array &$s): void {
    $s['pair']='';$s['pair_exp']=0;$s['session']='';$s['csrf']='';$s['session_exp']=0;$s['requests']=[];$s['snapshot']=[];$s['attempts']=[];
}
function apply_snapshot(array &$s,mixed $snap): void {
    if(!is_array($snap))return;
    $pol=$snap['policy']??[];
    $s['snapshot']=['policy'=>['mission'=>($pol['mission']??null)===true,'computer'=>($pol['computer']??null)===true]];
    $rows=[];
    foreach(array_slice(is_array($snap['jobs']??null)?$snap['jobs']:[],0,30) as $j){
        if(!is_array($j)||!gen($j['request_id']??null))continue;
        $rows[$j['request_id']]=['status'=>bounded($j['status']??'',60),'progress'=>bounded($j['progress']??'',1200),'result'=>bounded($j['result']??'',12000),'error'=>bounded($j['error']??'',2000)];
    }
    foreach($s['requests'] as &$j){
        if(isset($rows[$j['id']])&&in_array($j['status'],['pending','sent','accepted','expired'],true)){
            $j['status']='accepted';$j['job']=$rows[$j['id']];
        }
    }unset($j);
}
function device(array &$s,array $d,string $a): array {
    $token=$d['device_token']??null;
    if(!valid_token($token))fail('Dispositivo não autorizado.',403);
    if($a==='enroll'){
        $key=$d['setup_key']??null;
        if(!valid_token($key)||!same(SETUP_HASH,digest($key))||!gen($d['generation']??null))fail('Chave de instalação inválida.',403);
        if(isset($s['device'])&&!same($s['device'],digest($token)))fail('Servidor já associado a um computador.',409);
        $s['device']=digest($token);$s['active']=false;reset_sessions($s);
        return ['ok'=>true];
    }
    if(!same($s['device']??null,digest($token)))fail('Dispositivo não autorizado.',403);
    if($a==='activate'){
        if(!gen($d['generation']??null))fail();
        reset_sessions($s);$s['generation']=$d['generation'];$s['active']=true;$s['seen']=time();
        return ['ok'=>true];
    }
    if($a==='disable'){reset_sessions($s);$s['active']=false;$s['seen']=0;return ['ok'=>true];}
    if(empty($s['active'])||!same($s['generation']??null,$d['generation']??null))fail('Acesso desativado.',403);
    if($a==='pair_code'){
        if(!is_string($d['digest']??null)||!preg_match('/^[a-f0-9]{64}$/D',$d['digest']))fail();
        $s['pair']=$d['digest'];$s['pair_exp']=time()+600;$s['attempts']=[];return ['ok'=>true];
    }
    if($a==='poll'){
        $s['seen']=time();apply_snapshot($s,$d['snapshot']??null);
        $command=null;
        foreach($s['requests'] as &$j){
            if($j['status']==='pending'||($j['status']==='sent'&&time()-($j['sent']??0)>=10)){
                $j['status']='sent';$j['sent']=time();
                $command=['id'=>$j['id'],'kind'=>$j['kind'],'objective'=>$j['objective'],'generation'=>$s['generation']];break;
            }
        }unset($j);
        return ['ok'=>true,'command'=>$command];
    }
    if($a==='ack'){
        $ack=$d['ack']??null;if(!is_array($ack)||!gen($ack['id']??null)||!is_bool($ack['accepted']??null))fail();
        foreach($s['requests'] as &$j)if($j['id']===$ack['id']&&in_array($j['status'],['pending','sent','expired'],true)){
            $j['status']=$ack['accepted']?'accepted':'rejected';$j['message']=bounded($ack['message']??'',500);break;
        }unset($j);
        return ['ok'=>true];
    }
    fail();
}
function phone(array &$s,array $d,string $a): array {
    if(($_SERVER['HTTP_ORIGIN']??'')!==PATY_ORIGIN)fail('Origem inválida.',403);
    if($a==='pair'){
        // Only successful pair consumes the high entropy one-time secret.
        $now=time();$s['attempts']=array_values(array_filter($s['attempts']??[],fn($t)=>$t>$now-600));
        if(count($s['attempts'])>=8)return ['ok'=>false,'error'=>'Muitas tentativas. Gere outro código no computador.','status'=>429];
        $s['attempts'][]=$now;
        $code=$d['code']??null;
        if(!fresh($s)||!valid_token($code)||($s['pair_exp']??0)<$now||!same($s['pair']??null,digest($code)))return ['ok'=>false,'error'=>'Código inválido, vencido ou computador offline.','status'=>403];
        $token=bin2hex(random_bytes(32));$s['session']=digest($token);$s['csrf']=bin2hex(random_bytes(32));$s['session_exp']=$now+86400;
        $s['pair']='';$s['pair_exp']=0;$s['attempts']=[];cookie_set($token,$s['session_exp']);return ['ok'=>true];
    }
    phone_session($s,$d,$a!=='status');
    if($a==='status')return ['ok'=>true,'csrf'=>$s['csrf'],'online'=>fresh($s),'policy'=>$s['snapshot']['policy']??['mission'=>false,'computer'=>false],'requests'=>array_reverse($s['requests'])];
    if($a==='logout'){$s['session']='';$s['session_exp']=0;$s['csrf']='';cookie_set('',time()-3600);return ['ok'=>true];}
    if($a==='submit'){
        if(!fresh($s))fail('Computador offline. Abra a Central antes de enviar.',409);
        $kind=$d['kind']??null;$obj=$d['objective']??null;$rid=$d['request_id']??null;
        if(!in_array($kind,['mission','computer'],true)||!is_string($obj)||strlen(trim($obj))<1||strlen($obj)>48000||!gen($rid))fail('Tarefa inválida.');
        if(($s['snapshot']['policy'][$kind]??false)!==true)fail('Autorize este modo na Central do computador.',403);
        foreach($s['requests'] as $j)if($j['id']===$rid){
            if($j['kind']!==$kind||$j['objective']!==trim($obj))fail('Identificador reutilizado.',409);return ['ok'=>true];
        }
        if(count(array_filter($s['requests'],fn($j)=>in_array($j['status'],['pending','sent'],true)))>=10)fail('Fila de envio cheia.',429);
        if(count($s['requests'])>=30)array_shift($s['requests']);
        $s['requests'][]=['id'=>$rid,'kind'=>$kind,'objective'=>trim($obj),'status'=>'pending','created'=>time()];return ['ok'=>true];
    }
    fail();
}
if(isset($_GET['api'])){
    if(($_SERVER['REQUEST_METHOD']??'')!=='POST')reply(['ok'=>false,'error'=>'Método inválido.'],405);
    if(!str_starts_with(strtolower($_SERVER['CONTENT_TYPE']??''),'application/json')||(int)($_SERVER['CONTENT_LENGTH']??0)>LIMIT)reply(['ok'=>false,'error'=>'Solicitação inválida.'],400);
    try{
        $raw=file_get_contents('php://input',false,null,0,LIMIT+1);
        if($raw===false||strlen($raw)>LIMIT)fail();
        $d=json_decode($raw,true,16,JSON_THROW_ON_ERROR);
        if(!is_array($d)||!is_string($d['action']??null))fail();
        $a=$d['action'];
        $out=with_state(function(array &$s)use($d,$a){
            return in_array($a,['enroll','activate','disable','pair_code','poll','ack'],true)?device($s,$d,$a):phone($s,$d,$a);
        });
        $status=$out['status']??200;unset($out['status']);reply($out,(int)$status);
    }catch(RelayError $e){reply(['ok'=>false,'error'=>$e->getMessage()],$e->getCode()?:400);}
    catch(Throwable $e){reply(['ok'=>false,'error'=>'Servidor indisponível. Confira a configuração de hospedagem.'],503);}
}
?><!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="color-scheme" content="dark"><title>PatyHub · Central móvel</title><link rel="stylesheet" href="mobile.css"><script src="mobile.js" defer></script></head>
<body><header><span class="mark">PH</span><div><h1>PatyHub <small>PRO</small></h1><p>Central móvel · Servidor próprio</p></div><button id="logout" hidden>Sair</button></header>
<main><div id="message" role="status" aria-live="polite">Conectando…</div>
<section id="pairing" hidden><h2>Conectar meu celular</h2><p>Na Central do computador, abra Configurações › Acesso pelo celular › Servidor próprio. Gere um código de pareamento de uso único.</p><form id="pairForm"><label for="code">Código de pareamento</label><input id="code" type="password" autocomplete="off" autocapitalize="none" spellcheck="false" required maxlength="128"><button type="submit">Conectar</button></form></section>
<div id="dashboard" hidden><section><div class="row"><h2>Nova tarefa</h2><span id="online" class="pill"></span></div><form id="submitForm"><label for="kind">Modo</label><select id="kind"><option value="mission">Missão com agentes</option><option value="computer">Operação no computador</option></select><label for="objective">O que a Paty deve fazer?</label><textarea id="objective" rows="4" maxlength="12000" required></textarea><button id="send">Enviar à Central</button></form><p id="policy" class="muted"></p></section>
<section><div class="row"><h2>Minhas tarefas</h2><button id="refresh" type="button">Atualizar</button></div><div id="requests"></div></section></div></main>
<footer>Conexão HTTPS · Pareamento revogável no computador</footer></body></html>
