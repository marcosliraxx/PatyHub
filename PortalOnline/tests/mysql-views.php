<?php
declare(strict_types=1);
// Real MySQL render smoke test with fresh synthetic prefix; CLI/private only.
if(PHP_SAPI!=='cli'){http_response_code(404);exit;}
$src=$argv[1]??'';$live=$argv[2]??'';$view=$argv[3]??'';
$routes=['admin','admin_clients','admin_plans','admin_orders','admin_support','account','billing','downloads','devices','operation','profile','support'];
if(!is_dir($src)||!is_file($live)||!in_array($view,$routes,true))throw new RuntimeException('Argumentos QA inválidos.');
$dir=$src.'/viewqa-'.bin2hex(random_bytes(6));mkdir($dir,0700);$prefix='phqav_'.bin2hex(random_bytes(4)).'_';
$files=['portal.php','portal-schema.php','account-schema.php','account-devices.php','work-sync.php','settings-sync.php','chat-sync.php','admin-view.php','customer-view.php','customer-helpers.php','client-assistant.php','device-update-view.php','client-history.php','avatar.php','branding.php'];
try{
 foreach($files as $name){file_put_contents($dir.'/'.$name,str_replace('ph_',$prefix,file_get_contents($src.'/'.$name)));chmod($dir.'/'.$name,0600);}
 file_put_contents($dir.'/portal-config.php',"<?php return require ".var_export($live,true).";\n");chmod($dir.'/portal-config.php',0600);
 require $dir.'/portal.php';require $dir.'/account-devices.php';require $dir.'/avatar.php';require $dir.'/branding.php';foreach(array_merge(require $dir.'/portal-schema.php',require $dir.'/account-schema.php') as $sql)db()->exec($sql);
 $t=fn($name)=>$prefix.$name;$plan=(int)q('SELECT id FROM '.$t('plans').' ORDER BY id LIMIT 1')->fetchColumn();
 foreach(['owner','client','foreign'] as $name){q('INSERT INTO '.$t('users').' (name,email,password_hash,role,status,plan_id) VALUES (?,?,?,?,?,?)',['QA '.$name,$name.'@example.invalid',hash_pass('qa-only-'.bin2hex(random_bytes(12))),$name==='owner'?'owner':'client','active',$plan]);$ids[$name]=(int)db()->lastInsertId();}
 $u=q('SELECT id,name,email,role,status,plan_id FROM '.$t('users').' WHERE id=?',[$ids[str_starts_with($view,'admin')?'owner':'client']])->fetch();
 foreach(['client','foreign'] as $n){
  q('INSERT INTO '.$t('devices').' (user_id,name,token_hash,generation,active,last_seen,allow_mission,allow_computer) VALUES (?,?,?,?,1,?,1,1)',[$ids[$n],$n==='client'?'QA PC próprio':'QA PC privado',hash('sha256',random_bytes(32)),str_repeat('a',32),time()]);
  $d=(int)db()->lastInsertId();$deviceIds[$n]=$d;q('INSERT INTO '.$t('device_jobs').' (id,device_id,generation,kind,objective,created) VALUES (?,?,?,?,?,?)',[bin2hex(random_bytes(16)),$d,str_repeat('a',32),'mission',$n==='client'?'QA objetivo permitido':'QA CONTEUDO PRIVADO',time()]);
 }
 q('INSERT INTO '.$t('requests').' (user_id,plan_id) VALUES (?,?)',[$ids['client'],$plan]);
 q('INSERT INTO '.$t('tickets').' (user_id,subject,message) VALUES (?,?,?)',[$ids['client'],'QA Atendimento','Mensagem fictícia']);
 $_SESSION=['csrf'=>str_repeat('c',64)];
 // Operational views require an explicit, owned destination.
 if(in_array($view,['operation','account'],true))$_GET['device']=(string)$deviceIds['client'];
 $source=str_replace('ph_',$prefix,file_get_contents($src.'/index.php'));$start=strpos($source,'function field(');$end=strpos($source,'$internal=',$start);if($start===false||$end===false)throw new RuntimeException('Helpers não encontrados.');
 eval(substr($source,$start,$end-$start));
 set_error_handler(function($severity,$message){if(error_reporting()&$severity)throw new ErrorException($message,0,$severity);return false;});
 ob_start();require $dir.'/'.(str_starts_with($view,'admin')?'admin-view.php':'customer-view.php');$html=ob_get_clean();restore_error_handler();
 if(strlen($html)<200||str_contains($html,'QA CONTEUDO PRIVADO')||str_contains($html,'Não foi possível carregar'))throw new RuntimeException('Render inválido ou conteúdo alheio.');
 if($view==='operation'&&!str_contains($html,'QA objetivo permitido'))throw new RuntimeException('Histórico próprio não exibido.');
 echo "PASS: render ".$view." (".strlen($html)." bytes)\n";
}finally{
 if(function_exists('db'))foreach(['device_settings_uploads','device_settings_payloads','device_settings','device_chat_messages','device_chats','device_authorizations','device_jobs','activation_codes','devices','tickets','requests','limits','users','plans','install'] as $name){try{db()->exec('DROP TABLE IF EXISTS '.$prefix.$name);}catch(Throwable){}}
 foreach(array_merge($files,['portal-config.php'])as $name)@unlink($dir.'/'.$name);@rmdir($dir);
}
