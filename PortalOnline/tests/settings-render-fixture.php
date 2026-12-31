<?php
declare(strict_types=1);
function e(mixed $x):string{return htmlspecialchars((string)$x,ENT_QUOTES|ENT_SUBSTITUTE,'UTF-8');}function acc_online($d):bool{return true;}function settings_page_url(int $id):string{return '/device-settings.php?device='.$id;}function acc_str($s,$n):string{return substr($s,0,$n);}
require __DIR__.'/settings-render-values.php';
$text='Instruções QA';$cache=['revision'=>str_repeat('e',64),'instruction_revision'=>hash('sha256',$text),'instruction_total'=>strlen($text),'instruction_received'=>strlen($text),'instruction_text'=>$text];$d=['id'=>11,'name'=>'Meu computador QA','allow_settings'=>1,'client_version'=>'4.0.18'];$id=11;$job=null;$ready=($argv[1]??'')!=='busy';$full=true;$busy=!$ready;if($busy){$values['startup']['available']=false;$values['local']['models']=[];}$_SESSION=['csrf'=>'qa-token'];
if(isset($argv[2])&&in_array($argv[2],['trabalho','conhecimento','controle'],true)){
 $settingsContext=$argv[2];
 function work_read(array $d):?array{
  if(($GLOBALS['argv'][3]??'')!=='grant')return null;
  assert($d['id']===11);return ['stale'=>false,'summary'=>['goals'=>3,'watches'=>4,'inbox'=>5,'facts'=>6,'spaces'=>7,'artifacts'=>8,'approvals'=>9,'pending_actions'=>10,'audit_entries'=>11]];
 }
}
require __DIR__.'/../storage/settings-view.php';
