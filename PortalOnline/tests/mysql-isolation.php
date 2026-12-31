<?php
// Run only against a private staging directory. Existing production data is
// never used: the installer duplicates schema into a randomly named prefix.
declare(strict_types=1);
if(PHP_SAPI!=='cli'){http_response_code(404);exit;}
$src=$argv[1]??'';$live=$argv[2]??'';
if(!is_dir($src)||!is_file($live)||is_link($live))throw new RuntimeException('Informe a pasta staging e config privada.');
$dir=$src.'/qa-'.bin2hex(random_bytes(6));if(!mkdir($dir,0700))throw new RuntimeException('Não foi possível criar staging.');
$prefix='phqa_'.bin2hex(random_bytes(4)).'_';
function check(bool $ok,string $name):void {if(!$ok)throw new RuntimeException('FALHA: '.$name);echo "PASS: $name\n";}
function rejected(callable $cb,string $name):void {try{$cb();}catch(DomainException){check(true,$name);return;}throw new RuntimeException('FALHA: '.$name);}
$files=['portal.php','portal-schema.php','account-schema.php','account-devices.php','work-sync.php','settings-sync.php','chat-sync.php','device-auth.php'];
try{
 foreach($files as $file){
  $raw=file_get_contents($src.'/'.$file);
  if($raw===false)throw new RuntimeException('Arquivo staging ausente.');
  $raw=str_replace('ph_',$prefix,$raw);
  file_put_contents($dir.'/'.$file,$raw);chmod($dir.'/'.$file,0600);
 }
 // Includes the private configuration locally, never copies or prints password.
 file_put_contents($dir.'/portal-config.php',"<?php return require ".var_export($live,true).";\n");chmod($dir.'/portal-config.php',0600);
 require $dir.'/portal.php';require $dir.'/account-devices.php';require $dir.'/device-auth.php';
 foreach(array_merge(require $dir.'/portal-schema.php',require $dir.'/account-schema.php') as $sql)db()->exec($sql);
 $t=fn($name)=>$prefix.$name;
 $plan=(int)q('SELECT id FROM '.$t('plans').' ORDER BY id LIMIT 1')->fetchColumn();
 $id=[];$passwords=[];
 foreach(['owner','a','b','no-plan'] as $n){
   q('INSERT INTO '.$t('users').' (name,email,password_hash,role,status,plan_id) VALUES (?,?,?,?,?,?)',['QA '.$n,$n.'@example.invalid',hash_pass($passwords[$n]='qa-only-'.bin2hex(random_bytes(12))),$n==='owner'?'owner':'client','active',$n==='no-plan'?null:$plan]);$id[$n]=(int)db()->lastInsertId();
 }
 check(count($id)===4,'schema e contas isoladas');
 $data=[];
 foreach(['a','b','no-plan'] as $n){
   $code=bin2hex(random_bytes(32));$token=bin2hex(random_bytes(32));$g=bin2hex(random_bytes(16));
   q('INSERT INTO '.$t('activation_codes').' (code_hash,user_id,expires) VALUES (?,?,?)',[hash('sha256',$code),$id[$n],time()+300]);
   $d=['action'=>'enroll','setup_key'=>$code,'device_token'=>$token,'generation'=>$g,'device_name'=>'PC '.$n];
   if($n==='no-plan'){rejected(fn()=>acc_device($d),'conta sem plano recusada');continue;}
   $r=acc_device($d);$data[$n]=[$r['device_id'],$token,$g,$d];
   check($r['device_id']===acc_device($d)['device_id'],'enroll idempotente '.$n);
   rejected(fn()=>acc_device(array_merge($d,['device_token'=>bin2hex(random_bytes(32))])),'código não reutilizável '.$n);
   check(acc_device(['action'=>'activate','device_token'=>$token,'generation'=>$g])['ok'],'ativação '.$n);
   check(acc_device(['action'=>'poll','device_token'=>$token,'generation'=>$g,'snapshot'=>['policy'=>['mission'=>true,'computer'=>false],'jobs'=>[]]])['ok'],'poll '.$n);
 }
 [$da,$ta,$ga]=$data['a'];[$dbb,$tb,$gb]=$data['b'];
 // Actual prepared queries and shared rate limiter for password enrollment.
 $native=['action'=>'enroll_account','email'=>'a@example.invalid','password'=>$passwords['a'],
     'device_name'=>'PC Escritorio','device_token'=>bin2hex(random_bytes(32)),'generation'=>bin2hex(random_bytes(16))];
 $nativeId=acc_device($native)['device_id'];
 check(acc_device($native)['device_id']===$nativeId,'installer login idempotente');
 $second=array_merge($native,['device_name'=>'PC Casa','device_token'=>bin2hex(random_bytes(32)),'generation'=>bin2hex(random_bytes(16))]);
 $secondId=acc_device($second)['device_id'];
 check($secondId!==$nativeId&&acc_owned($id['a'],$secondId)['name']==='PC Casa','vários computadores nomeados da mesma conta');
 rejected(fn()=>acc_device(array_merge($native,['email'=>'b@example.invalid','password'=>$passwords['b']])),'token do instalador não pode mudar de conta');
 rejected(fn()=>acc_device(array_merge($native,['password'=>'wrong'])),'senha inválida recusada');
 rejected(fn()=>acc_device(array_merge($native,['email'=>'owner@example.invalid','password'=>$passwords['owner']])),'administrador não vincula instalação cliente');
 rejected(fn()=>acc_device(array_merge($native,['email'=>'no-plan@example.invalid','password'=>$passwords['no-plan']])),'conta sem plano não vincula instalação');
 check(!acc_owned($id['a'],$nativeId)['active']&&!acc_owned($id['a'],$nativeId)['allow_computer'],'instalação não libera acesso remoto automaticamente');
 rejected(fn()=>acc_owned($id['b'],$secondId),'computador por senha isolado do outro cliente');
 $verifier=native_b64(random_bytes(32));$challenge=native_b64(hash('sha256',$verifier,true));
 $grequest=['client_id'=>NATIVE_CLIENT,'scope'=>NATIVE_SCOPE,'email'=>'a@example.invalid','device_name'=>'PC autorizado pelo portal',
    'code_challenge_method'=>'S256','code_challenge'=>$challenge];
 $grant=native_start($grequest);$requestId=substr($grant['verification_uri_complete'],-32);
 $newGeneration=bin2hex(random_bytes(16));
 $exchange=['client_id'=>NATIVE_CLIENT,'grant_type'=>NATIVE_GRANT,'device_code'=>$grant['device_code'],
    'code_verifier'=>$verifier,'generation'=>$newGeneration];
 check(native_exchange($exchange)['error']==='authorization_pending','grant aguarda consentimento no portal');
 $auser=q('SELECT id,name,email,role,status,plan_id,password_hash FROM '.$t('users').' WHERE id=?',[$id['a']])->fetch();
 $buser=q('SELECT id,name,email,role,status,plan_id,password_hash FROM '.$t('users').' WHERE id=?',[$id['b']])->fetch();
 rejected(fn()=>native_consent($requestId,$buser,hash('sha256',$buser['password_hash']),true),'outra conta não aprova grant');
 native_consent($requestId,$auser,hash('sha256',$auser['password_hash']),true);
 $linked=native_exchange($exchange);$linkedId=$linked['device_id'];$newToken=$linked['access_token'];
 check($linked['token_type']==='Bearer'&&$linked['account']['id']===$id['a']&&native_exchange($exchange)['device_id']===$linkedId&&native_exchange($exchange)['access_token']===$newToken,'grant S256 emite bearer idempotente à conta esperada');
 check(native_exchange(array_merge($exchange,['code_verifier'=>str_repeat('X',43)]))['error']==='invalid_grant','verificador incorreto rejeitado');
 $licensed=acc_device(acc_bearer_payload(['action'=>'activate','generation'=>$newGeneration,'identity_v'=>2],'Bearer '.$newToken));
 check($licensed['licensed']===true&&$licensed['account']['id']===$id['a'],'ativação confirma licença e ID estável');
 q('UPDATE '.$t('plans').' SET active=0 WHERE id=?',[$plan]);
 rejected(fn()=>acc_device(['action'=>'verify','device_token'=>$newToken,'generation'=>$newGeneration]),'plano inativo bloqueia verificação');
 q('UPDATE '.$t('plans').' SET active=1 WHERE id=?',[$plan]);
 

 rejected(fn()=>acc_owned($id['b'],$da),'cliente B não acessa computador A');
 rejected(fn()=>acc_owned($id['owner'],$da),'admin não acessa computador A');
 $ja=bin2hex(random_bytes(16));$jb=bin2hex(random_bytes(16));
 foreach([[$ja,$da,$ga,'somente A'],[$jb,$dbb,$gb,'somente B']] as [$j,$d,$g,$obj])q('INSERT INTO '.$t('device_jobs').' (id,device_id,generation,kind,objective,created) VALUES (?,?,?,?,?,?)',[$j,$d,$g,'mission',$obj,time()]);
 $pa=acc_device(['action'=>'poll','device_token'=>$ta,'generation'=>$ga,'snapshot'=>['policy'=>['mission'=>true]]]);
 $pb=acc_device(['action'=>'poll','device_token'=>$tb,'generation'=>$gb,'snapshot'=>['policy'=>['mission'=>true]]]);
 check($pa['command']['id']===$ja&&$pb['command']['id']===$jb,'fila independente por computador');
 acc_device(['action'=>'ack','device_token'=>$tb,'generation'=>$gb,'ack'=>['id'=>$ja,'accepted'=>true,'message'=>'forged']]);
 check(q('SELECT delivery FROM '.$t('device_jobs').' WHERE id=?',[$ja])->fetchColumn()==='sent','ACK estrangeiro ignorado');
 acc_device(['action'=>'ack','device_token'=>$ta,'generation'=>$ga,'ack'=>['id'=>$ja,'accepted'=>true]]);
 acc_device(['action'=>'poll','device_token'=>$ta,'generation'=>$ga,'snapshot'=>['policy'=>['mission'=>true],'jobs'=>[['request_id'=>$ja,'status'=>'completed','progress'=>'100%','result'=>'resultado A','error'=>''],['request_id'=>$jb,'status'=>'completed','result'=>'foreign']]]]);
 check(q('SELECT result FROM '.$t('device_jobs').' WHERE id=?',[$ja])->fetchColumn()==='resultado A','resultado próprio armazenado');
 check(q('SELECT result FROM '.$t('device_jobs').' WHERE id=?',[$jb])->fetchColumn()===null,'snapshot estrangeiro ignorado');
 // Actual MySQL byte-window settings fetch and confirmed policy; synthetic only.
 $ack=acc_device(['action'=>'poll','device_token'=>$ta,'generation'=>$ga,'snapshot'=>['policy'=>['settings'=>true,'chat'=>true,'history'=>false,'update'=>true]]]);
 check($ack['policy_ack']===['chat'=>true,'history'=>false,'update'=>true,'settings'=>true],'policy_ack persistido no MySQL');
 $sj=bin2hex(random_bytes(16));$expected=str_repeat('a',64);$raw=settings_json(['text'=>str_repeat('🙂',60001)]);
 q('INSERT INTO '.$t('device_jobs').' (id,device_id,generation,kind,objective,created,delivery) VALUES (?,?,?,?,?,?,?)',[$sj,$da,$ga,'settings','settings',time(),'sent']);
 q('INSERT INTO '.$t('device_settings_payloads').' (job_id,section,expected_revision,payload) VALUES (?,?,?,?)',[$sj,'instructions',$expected,$raw]);
 rejected(fn()=>acc_device(['action'=>'settings_fetch','device_token'=>$tb,'generation'=>$gb,'request_id'=>$sj,'offset'=>0]),'payload de outro computador recusado');
 $joined='';do{$part=acc_device(['action'=>'settings_fetch','device_token'=>$ta,'generation'=>$ga,'request_id'=>$sj,'offset'=>strlen($joined)]);check(strlen($part['text'])>0&&strlen($part['text'])<=SETTINGS_CHUNK&&$part['sha256']===hash('sha256',$raw),'janela MySQL UTF-8/SHA real');$joined.=$part['text'];}while(strlen($joined)<$part['total']);
 check($joined===$raw,'payload MySQL reconstruído byte por byte');
 q('DELETE FROM '.$t('device_jobs').' WHERE id=?',[$sj]);
 acc_device(['action'=>'disable','device_token'=>$ta]);
 rejected(fn()=>acc_device(['action'=>'poll','device_token'=>$ta,'generation'=>$ga,'snapshot'=>[]]),'desativação imediata');
 q('UPDATE '.$t('devices').' SET revoked=1 WHERE id=?',[$da]);
 rejected(fn()=>acc_device(['action'=>'activate','device_token'=>$ta,'generation'=>$ga]),'revogação impede reativação');
 q('UPDATE '.$t('users')." SET status='blocked' WHERE id=?",[$id['b']]);
 rejected(fn()=>acc_device(['action'=>'poll','device_token'=>$tb,'generation'=>$gb,'snapshot'=>[]]),'conta bloqueada sem acesso');
 // Check the exact security and commercial query primitives for this schema.
 check((int)q('SELECT COUNT(*) FROM '.$t('users')." WHERE role='client'")->fetchColumn()===3,'consulta administrativa');
 check((int)q('SELECT COUNT(*) FROM '.$t('device_jobs').' j JOIN '.$t('devices').' d ON d.id=j.device_id WHERE d.user_id=?',[$id['a']])->fetchColumn()===1,'histórico específico por conta');
 echo "QA MYSQL CONCLUÍDO.\n";
}finally{
 if(function_exists('db'))foreach(['device_settings_uploads','device_settings_payloads','device_settings','device_chat_messages','device_chats','device_authorizations','device_jobs','activation_codes','devices','tickets','requests','limits','users','plans','install'] as $name){try{db()->exec('DROP TABLE IF EXISTS '.$prefix.$name);}catch(Throwable){}}
 foreach(array_merge($files,['portal-config.php'])as $name)@unlink($dir.'/'.$name);@rmdir($dir);
}
