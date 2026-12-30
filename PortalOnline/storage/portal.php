<?php
declare(strict_types=1);
const PORTAL_ORIGIN='https://patyhub.digital.log.br';
const PORTAL_COOKIE='__Host-patyhub-portal';
const PORTAL_DB='patyhub';
const PORTAL_USER='patyhub_user';
const PORTAL_VERSION='2.0.0';
const PORTAL_STORAGE=__DIR__;

function portal_headers(): void {
    if(($_SERVER['HTTPS']??'')!=='on' && ($_SERVER['HTTPS']??'')!=='1'){http_response_code(403);exit('Acesso somente por HTTPS.');}
    if(strtolower($_SERVER['HTTP_HOST']??'')!==parse_url(PORTAL_ORIGIN,PHP_URL_HOST)){http_response_code(403);exit('Domínio inválido.');}
    header('Cache-Control: no-store, max-age=0');header('X-Content-Type-Options: nosniff');
    header('X-Frame-Options: DENY');header('Referrer-Policy: strict-origin-when-cross-origin');
    header('Permissions-Policy: camera=(), microphone=(), geolocation=()');
    header("Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'");
    header('Strict-Transport-Security: max-age=31536000');
}
function portal_session(): void {
    if(session_status()===PHP_SESSION_ACTIVE)return;
    $dir=PORTAL_STORAGE.'/sessions';
    if(is_link($dir)||(!is_dir($dir)&&!@mkdir($dir,0700,true)&&!is_dir($dir)))throw new RuntimeException('Sessões indisponíveis.');
    @chmod($dir,0700);
    ini_set('session.use_strict_mode','1');ini_set('session.use_only_cookies','1');
    ini_set('session.gc_maxlifetime','43200');session_save_path($dir);session_name(PORTAL_COOKIE);
    session_set_cookie_params(['lifetime'=>0,'path'=>'/','secure'=>true,'httponly'=>true,'samesite'=>'Strict']);
    session_start();
    if(isset($_SESSION['at'])&&time()-(int)$_SESSION['at']>43200){$_SESSION=[];session_regenerate_id(true);}
    $_SESSION['at']=time();
    if(!isset($_SESSION['csrf']))$_SESSION['csrf']=bin2hex(random_bytes(32));
}
function e(mixed $v): string {return htmlspecialchars((string)$v,ENT_QUOTES|ENT_SUBSTITUTE,'UTF-8');}
function go(string $view='home',int $device=0,string $chat='',string $request=''): never {header('Location: /?view='.rawurlencode($view).($view==='operation'&&$device>0?'&device='.$device: '').($view==='operation'&&$chat!==''?'&chat='.rawurlencode($chat):'').($view==='operation'&&$request!==''?'&request='.rawurlencode($request):''),true,303);exit;}
function notice(string $text): void {$_SESSION['notice']=$text;}
function csrf(): string {return '<input type="hidden" name="csrf" value="'.e($_SESSION['csrf']).'">';}
function check_post(): void {
    if(($_SERVER['REQUEST_METHOD']??'')!=='POST'||(int)($_SERVER['CONTENT_LENGTH']??0)>30000)throw new DomainException('Solicitação inválida.');
    if(isset($_SERVER['HTTP_ORIGIN'])&&$_SERVER['HTTP_ORIGIN']!==PORTAL_ORIGIN)throw new DomainException('Origem inválida.');
    if(!is_string($_POST['csrf']??null)||!hash_equals($_SESSION['csrf'],$_POST['csrf']))throw new DomainException('Sessão expirada; recarregue a página.');
}
function txt(string $field,int $limit,bool $required=true): string {
    $v=$_POST[$field]??'';if(!is_string($v))throw new DomainException('Campo inválido.');
    $v=trim($v);if(strlen($v)>$limit||($required&&$v===''))throw new DomainException('Confira os campos informados.');
    return $v;
}
function email_field(): string {$v=strtolower(txt('email',254));if(!filter_var($v,FILTER_VALIDATE_EMAIL))throw new DomainException('Informe um e-mail válido.');return $v;}
function pass_field(string $key='password',bool $new=false): string {
    $p=$_POST[$key]??'';if(!is_string($p)||$p===''||strlen($p)>28000)throw new DomainException('Informe a senha.');
    return $p;
}
function hash_pass(string $p): string {return 'ph2:'.password_hash(hash('sha256',$p),defined('PASSWORD_ARGON2ID')?PASSWORD_ARGON2ID:PASSWORD_DEFAULT);}
function verify_pass(string $p,string $h): bool {return str_starts_with($h,'ph2:')?password_verify(hash('sha256',$p),substr($h,4)):password_verify($p,$h);}
function cfg(): ?array {
    static $loaded=false,$c=null;if($loaded)return $c;$loaded=true;
    $f=PORTAL_STORAGE.'/portal-config.php';
    if(is_file($f)&&!is_link($f)){ $v=require $f;if(is_array($v))$c=$v;}
    return $c;
}
function connect_db(array $c): PDO {
    return new PDO('mysql:host=localhost;dbname='.PORTAL_DB.';charset=utf8mb4',PORTAL_USER,(string)$c['password'],[
        PDO::ATTR_ERRMODE=>PDO::ERRMODE_EXCEPTION,PDO::ATTR_DEFAULT_FETCH_MODE=>PDO::FETCH_ASSOC,
        PDO::ATTR_EMULATE_PREPARES=>false,PDO::ATTR_TIMEOUT=>5]);
}
function db(): PDO {static $pdo=null;if(!$pdo){$c=cfg();if(!$c)throw new DomainException('Conclua a instalação da plataforma.');$pdo=connect_db($c);}return $pdo;}
function q(string $sql,array $p=[]): PDOStatement {$s=db()->prepare($sql);$s->execute($p);return $s;}
function user(): ?array {
    if(!cfg()||!isset($_SESSION['uid']))return null;
    $u=q('SELECT id,name,email,role,status,plan_id,password_hash,(SELECT active FROM ph_plans WHERE id=ph_users.plan_id) AS plan_active FROM ph_users WHERE id=?',[(int)$_SESSION['uid']])->fetch();
    if(!$u||$u['status']!=='active'||!hash_equals(hash('sha256',$u['password_hash']),(string)($_SESSION['auth_version']??''))){unset($_SESSION['uid']);return null;}unset($u['password_hash']);return $u;
}
function login_user(int $id): void {$h=q('SELECT password_hash FROM ph_users WHERE id=?',[$id])->fetchColumn();session_regenerate_id(true);$_SESSION=['uid'=>$id,'auth_version'=>hash('sha256',(string)$h),'csrf'=>bin2hex(random_bytes(32)),'at'=>time()];}
function must_user(): array {if(!$u=user())go('login');return $u;}
function must_owner(): array {$u=must_user();if($u['role']!=='owner'){http_response_code(403);exit('Acesso restrito à administração.');}return $u;}
function portal_require_owner_api(): void {
    http_response_code(403);header('Content-Type: application/json; charset=utf-8');echo '{"ok":false,"error":"Use a Central online da conta do cliente."}';exit;
}
function throttle(string $type,string $identity,int $max=8,int $period=900): void {
    $key=hash_hmac('sha256',$type.'|'.($_SERVER['REMOTE_ADDR']??'').'|'.$identity,(string)cfg()['app_key']);
    $now=time();
    q('INSERT INTO ph_limits (bucket,hits,expires) VALUES (?,1,?) ON DUPLICATE KEY UPDATE hits=IF(expires<=?,1,hits+1),expires=IF(expires<=?,VALUES(expires),expires)',[$key,$now+$period,$now,$now]);
    $n=(int)q('SELECT hits FROM ph_limits WHERE bucket=?',[$key])->fetchColumn();
    if($n>$max)throw new DomainException('Muitas tentativas. Tente novamente mais tarde.');
    if(random_int(1,30)===1)q('DELETE FROM ph_limits WHERE expires<?',[$now]);
}
function money(?string $cents): string {return $cents===null || $cents===''?'Sob consulta': 'R$ '.number_format((int)$cents/100,2,',','.');}
function plans(): array {return cfg()?q('SELECT * FROM ph_plans WHERE active=1 ORDER BY sort_order,id')->fetchAll():[
 ['name'=>'Essencial','description'=>'Organize tarefas e documentos com a Central local.','price_cents'=>null,'id'=>0],
 ['name'=>'Profissional','description'=>'Fluxos de trabalho, agentes e acompanhamento de atividades.','price_cents'=>null,'id'=>0],
 ['name'=>'Empresa','description'=>'Solução para equipes e estrutura de gestão empresarial.','price_cents'=>null,'id'=>0]
];}
function setup(): never {
    if(cfg())go('login');
    $lock=fopen(PORTAL_STORAGE.'/portal-bootstrap.lock','c+b');
    if(!$lock||!flock($lock,LOCK_EX))throw new DomainException('Instalação ocupada; tente novamente.');
    @chmod(PORTAL_STORAGE.'/portal-bootstrap.lock',0600);
    try{
      if(is_file(PORTAL_STORAGE.'/portal-config.php'))go('login');
      $hashFile=PORTAL_STORAGE.'/portal-setup.php';
      if(!is_file($hashFile)||is_link($hashFile))throw new DomainException('Chave inicial não configurada.');
      $hash=require $hashFile;$setup=txt('setup_key',128);
      if(!is_string($hash)||!preg_match('/^[a-f0-9]{64}$/D',$hash)||!hash_equals($hash,hash('sha256',$setup))){
          usleep(300000);throw new DomainException('Chave de instalação inválida.');
      }
      $pass=$_POST['db_password']??'';
      if(!is_string($pass)||$pass===''||strlen($pass)>512)throw new DomainException('Informe a senha do banco.');
      $name=txt('name',120);$email=email_field();$admin=pass_field('password',true);
      if(!hash_equals($admin,pass_field('confirm')))throw new DomainException('As senhas não coincidem.');
      $c=['password'=>$pass,'app_key'=>bin2hex(random_bytes(32))];
      try{$pdo=connect_db($c);}catch(Throwable){throw new DomainException('O MySQL recusou a conexão. Confira senha e permissões do usuário no banco indicado.');}
      $schema=array_merge(require PORTAL_STORAGE.'/portal-schema.php',require PORTAL_STORAGE.'/account-schema.php');
      foreach($schema as $sql)$pdo->exec($sql);
      // Lock the singleton across concurrent requests and support safe retry if
      // schema/owner were committed but writing private config failed.
      $pdo->beginTransaction();
      $pdo->query('SELECT id FROM ph_install WHERE id=1 FOR UPDATE')->fetch();
      $existing=$pdo->query("SELECT id,email,password_hash FROM ph_users WHERE role='owner' LIMIT 1")->fetch();
      if($existing){
          if($existing['email']!==$email||!verify_pass($admin,$existing['password_hash']))throw new DomainException('Já existe uma conta administrativa. Informe as mesmas credenciais da tentativa anterior.');
          $id=(int)$existing['id'];
      }else{
          $s=$pdo->prepare("INSERT INTO ph_users (name,email,password_hash,role,status) VALUES (?,?,?,'owner','active')");
          $s->execute([$name,$email,hash_pass($admin)]);$id=(int)$pdo->lastInsertId();
      }
      $pdo->commit();
      $tmp=tempnam(PORTAL_STORAGE,'portal-config-');
      if(!$tmp||!chmod($tmp,0600))throw new DomainException('Não foi possível proteger a configuração.');
      $body="<?php\nreturn ".var_export($c,true).";\n";
      if(file_put_contents($tmp,$body)!==strlen($body)||!rename($tmp,PORTAL_STORAGE.'/portal-config.php')){@unlink($tmp);throw new DomainException('Não foi possível salvar a configuração privada.');}
      // Setup key is now permanently disabled; config existence gates setup.
      @unlink($hashFile);
      session_regenerate_id(true);$_SESSION=['uid'=>$id,'auth_version'=>hash('sha256',(string)$pdo->query('SELECT password_hash FROM ph_users WHERE id='.(int)$id)->fetchColumn()),'csrf'=>bin2hex(random_bytes(32)),'at'=>time()]; notice('Plataforma instalada e banco conectado.');go('admin');
    }finally{if(isset($pdo)&&$pdo->inTransaction())$pdo->rollBack();flock($lock,LOCK_UN);fclose($lock);}
}

function process(string $action): never {
    check_post();
    if($action==='setup')setup();
    if(!cfg())throw new DomainException('Conclua a instalação antes de entrar.');
    if($action==='register'){
       $name=txt('name',120);$email=email_field();throttle('register','',8,3600);$pw=pass_field('password',true);
       if(!hash_equals($pw,pass_field('confirm')))throw new DomainException('As senhas não coincidem.');
       try{q("INSERT INTO ph_users (name,email,password_hash,role,status) VALUES (?,?,?,'client','active')",[$name,$email,hash_pass($pw)]);}
       catch(PDOException $x){if($x->getCode()==='23000')throw new DomainException('E-mail já cadastrado. Entre na conta existente.');throw $x;}
       login_user((int)db()->lastInsertId());notice('Conta criada.');go('account');
    }
    if($action==='login'){
       $email=email_field();throttle('login',$email);throttle('login-ip','',40);
       $u=q('SELECT id,password_hash,role,status FROM ph_users WHERE email=?',[$email])->fetch();
       $hash=$u['password_hash']??'$2y$12$YyFSGc5CcJ7wqjEx5XgKx.EQH/PScsYp9ZYvH0yFNiZTm3u3nKC6W';
       if(!verify_pass(pass_field(),$hash)||!$u||$u['status']!=='active')throw new DomainException('E-mail ou senha inválidos.');
       $native=$_SESSION['native_device_request']??null;
       login_user((int)$u['id']);
       if(is_string($native)&&preg_match('/^[a-f0-9]{32}$/D',$native)){$_SESSION['native_device_request']=$native;go('native_authorize');}
       go($u['role']==='owner'?'admin':'account');
    }
    if($action==='logout'){$_SESSION=[];session_regenerate_id(true);go();}
    $u=must_user();
    if($u['role']!=='client'&&(str_starts_with($action,'device_')||in_array($action,['request_plan','ticket'],true)))throw new DomainException('Esta função pertence à área do cliente.');
    if(str_starts_with($action,'device_'))acc_web_action($action,$u);
    if($action==='profile'){q('UPDATE ph_users SET name=? WHERE id=?',[txt('name',120),$u['id']]);notice('Perfil atualizado.');go('profile');}
    if($action==='change_password'){
       $old=q('SELECT password_hash FROM ph_users WHERE id=?',[$u['id']])->fetchColumn();
       if(!verify_pass(pass_field('current'),$old))throw new DomainException('Senha atual incorreta.');
       $new=pass_field('password',true);if(!hash_equals($new,pass_field('confirm')))throw new DomainException('As senhas não coincidem.');
       acc_tx(function()use($u,$new){q('SELECT id FROM ph_users WHERE id=? FOR UPDATE',[$u['id']]);q('UPDATE ph_users SET password_hash=? WHERE id=?',[hash_pass($new),$u['id']]);q('DELETE FROM ph_activation_codes WHERE user_id=?',[$u['id']]);history_clear_user((int)$u['id']);settings_clear_user((int)$u['id']);q("UPDATE ph_devices SET active=0,revoked=1,last_seen=0,allow_mission=0,allow_computer=0,allow_chat=0,allow_history=0,allow_update=0,allow_settings=0,client_version='',generation='' WHERE user_id=?",[$u['id']]);q("UPDATE ph_device_jobs j JOIN ph_devices d ON d.id=j.device_id SET j.delivery='cancelled',j.message='Credenciais da conta alteradas.' WHERE d.user_id=? AND j.delivery IN ('pending','sent')",[$u['id']]);});login_user((int)$u['id']);notice('Senha atualizada.');go('profile');
    }
    if($action==='request_plan'){
       $id=(int)txt('plan',20);if(!q('SELECT id FROM ph_plans WHERE id=? AND active=1',[$id])->fetch())throw new DomainException('Plano indisponível.');
       // Duplicate-safe one active request per plan/account.
       q("INSERT IGNORE INTO ph_requests (user_id,plan_id,status,open_key) VALUES (?,?,'pending',1)",[$u['id'],$id]);notice('Solicitação registrada; nenhuma cobrança foi realizada.');go('billing');
    }
    if($action==='ticket'){
       throttle('ticket',(string)$u['id'],8,3600);
       q('INSERT INTO ph_tickets (user_id,subject,message) VALUES (?,?,?)',[$u['id'],txt('subject',160),txt('message',5000)]);notice('Solicitação de atendimento enviada.');go('support');
    }
    must_owner();
    if($action==='client_create'){
       $name=txt('name',120);$email=email_field();$pw=pass_field('password',true);
       if(!hash_equals($pw,pass_field('confirm')))throw new DomainException('As senhas não coincidem.');
       $plan=(int)txt('plan',20,false);
       if($plan&&!q('SELECT id FROM ph_plans WHERE id=? AND active=1',[$plan])->fetch())throw new DomainException('Plano indisponível.');
       try{q("INSERT INTO ph_users (name,email,password_hash,role,status,plan_id) VALUES (?,?,?,'client','active',?)",[$name,$email,hash_pass($pw),$plan?:null]);}
       catch(PDOException $x){if($x->getCode()==='23000')throw new DomainException('E-mail já cadastrado.');throw $x;}
       notice('Cliente cadastrado. Nenhuma cobrança foi realizada.');go('admin_clients');
    }
    if($action==='plan_save'){
       $id=(int)txt('plan',20,false);$name=txt('name',80);$desc=txt('description',800);
       $price=txt('price',12,false);$cents=null;if($price!==''){if(!preg_match('/^\d{1,7}(?:[.,]\d{1,2})?$/D',$price))throw new DomainException('Preço inválido.');$cents=(int)round((float)str_replace(',','.',$price)*100);}
       $active=isset($_POST['active'])?1:0;
       if($id)q('UPDATE ph_plans SET name=?,description=?,price_cents=?,active=? WHERE id=?',[$name,$desc,$cents,$active,$id]);
       else q('INSERT INTO ph_plans (name,description,price_cents,active) VALUES (?,?,?,?)',[$name,$desc,$cents,$active]);
       notice('Plano atualizado.');go('admin_plans');
    }
    if($action==='request_update'){
       $id=(int)txt('id',20);$decision=txt('decision',20);if(!in_array($decision,['approved','declined'],true))throw new DomainException('Decisão inválida.');
       $pdo=db();$pdo->beginTransaction();
       try{$r=q("SELECT * FROM ph_requests WHERE id=? AND status='pending' FOR UPDATE",[$id])->fetch();if(!$r)throw new DomainException('Solicitação já tratada.');
           if($decision==='approved')q('UPDATE ph_users SET plan_id=? WHERE id=?',[$r['plan_id'],$r['user_id']]);
           q('UPDATE ph_requests SET status=?,open_key=NULL,decided_at=CURRENT_TIMESTAMP WHERE id=?',[$decision,$id]);$pdo->commit();
       }catch(Throwable $x){$pdo->rollBack();throw $x;}
       notice('Solicitação atualizada.');go('admin_orders');
    }
    if($action==='client_status'){
       $id=(int)txt('id',20);$status=txt('status',20);if(!in_array($status,['active','blocked'],true))throw new DomainException('Status inválido.');
       acc_tx(function()use($id,$status){$r=q("SELECT id FROM ph_users WHERE id=? AND role='client' FOR UPDATE",[$id])->fetch();if(!$r)throw new DomainException('Cliente não encontrado.');q("UPDATE ph_users SET status=? WHERE id=? AND role='client'",[$status,$id]);if($status==='blocked'){q('DELETE FROM ph_activation_codes WHERE user_id=?',[$id]);history_clear_user($id);settings_clear_user($id);q("UPDATE ph_devices SET active=0,revoked=1,last_seen=0,allow_mission=0,allow_computer=0,allow_chat=0,allow_history=0,allow_update=0,allow_settings=0,client_version='',generation='' WHERE user_id=?",[$id]);q("UPDATE ph_device_jobs j JOIN ph_devices d ON d.id=j.device_id SET j.delivery='cancelled',j.message='Conta bloqueada.' WHERE d.user_id=? AND j.delivery IN ('pending','sent')",[$id]);}});notice('Conta atualizada.');go('admin_clients');
    }
    if($action==='ticket_reply'){
       $id=(int)txt('id',20);$status=txt('status',20);if(!in_array($status,['open','closed'],true))throw new DomainException('Status inválido.');
       q('UPDATE ph_tickets SET reply=?,status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?',[txt('reply',4000),$status,$id]);notice('Atendimento atualizado.');go('admin_support');
    }
    throw new DomainException('Operação inválida.');
}
