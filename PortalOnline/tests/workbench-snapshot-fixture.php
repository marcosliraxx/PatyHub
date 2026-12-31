<?php
declare(strict_types=1);
// Synthetic, owner-bound and already-sanitized work mirror. No real DB or jobs.
$wbView=$argv[1]??'tasks';$case=$argv[2]??'control';$wbMobile=($argv[3]??'')==='mobile';
$tab=$argv[4]??'';if($tab==='modelos')$_GET['tab']='modelos';
if($wbView==='tasks'&&$tab!==''){$_GET['task']=str_repeat($tab,32);$_GET['task_tab']=$argv[5]??'arquivos';}
$u=['id'=>55,'role'=>'client','status'=>'active','plan_id'=>1];
$wbDevice=['id'=>101,'name'=>'Computador QA','active'=>$case!=='offline','revoked'=>0,'paused'=>$case==='device-paused'?1:0,'allow_mission'=>1,'allow_computer'=>1,'allow_settings'=>$case!=='no-settings'?1:0,'generation'=>str_repeat('a',32)];
function entitlement(array $u):bool{return $u['role']==='client'&&$u['status']==='active';}
function e(mixed $v):string{return htmlspecialchars((string)$v,ENT_QUOTES|ENT_SUBSTITUTE,'UTF-8');}
function csrf():string{return '<input type="hidden" name="csrf" value="qa-token">';}
function acc_online(array $d):bool{return !empty($d['active'])&&empty($d['revoked']);}
function portal_view_url(string $view,int $device,string $mode,string $panel):string{return '/?view='.$view.'&device='.$device.($mode?'&mode='.$mode:'').($panel?'&panel='.$panel:'');}
function mobile_route(string $view,int $device):string{return '/mobile/?view='.$view.'&device='.$device;}
function q(string $sql,array $params=[]):object{
 if(!str_contains($sql,'d.user_id=? AND d.id=? AND d.revoked=0')||$params!==[55,101])throw new LogicException('Recibo fora da conta/computador selecionado.');
 return new class{function fetchAll():array{return [];}};
}
function settings_page_read(array $u,array $d,bool $stateOnly=false):array{
 global $case;
 if($u['id']!==55||$d['id']!==101||$d['generation']!==str_repeat('a',32)||!$stateOnly||empty($d['allow_settings']))throw new LogicException('Leitura de configuração não autorizada.');
 $busy=in_array($case,['settings-pending','settings-other-busy'],true);
 $job=$busy?['section'=>$case==='settings-other-busy'?'resource_download':'queue_pause','delivery'=>'accepted','job_status'=>'running']:($case==='settings-confirmed'?['section'=>'queue_pause','delivery'=>'accepted','job_status'=>'completed']:null);
 return ['cache'=>['revision'=>str_repeat('d',64)],'job'=>$job,'busy'=>$busy,'ready'=>!$busy];
}
function work_read(array $d):?array {
 global $case;
 if($d['id']!==101||$d['generation']!==str_repeat('a',32))throw new LogicException('Escopo incorreto.');
 if($case==='revoked')return null;
 $controlled=!in_array($case,['stale','read-only'],true);
 $receipt=['counts'=>['concluida'=>2,'pendente'=>1,'bloqueada'=>1,'incerta'=>0,'recusada'=>0,'agents_total'=>3,'agents_done'=>2],
 'artifacts_total'=>5,'artifacts'=>[['name'=>'entrega-qa.txt','format'=>'TXT','validated'=>true,'bytes'=>503,'sha256'=>str_repeat('f',64)]],
 'delivery_incomplete'=>true];
 $items=[];foreach(['a'=>['<QA> somente título','rascunho',['start']],'b'=>['Operação pausada','pausada',['cancel','resume']],'c'=>['Tarefa falha','falhou',[]],'d'=>['Tarefa cancelada','cancelada',[]],'e'=>['Revisão QA','aguardando_acoes',[]],'f'=>['Tarefa executando','executando',['cancel','pause']]] as $key=>[$title,$status,$controls]){
  $items[]=['id'=>str_repeat($key,32),'title'=>$title,'status'=>$status,'created_at'=>'2026-12-30T03:00:00Z','updated_at'=>'2026-12-30T04:00:00Z','team'=>[],'receipt'=>$key==='c'||$key==='e'?$receipt:[],'controls'=>$controlled?$controls:[]];
 }
 return ['revision'=>str_repeat('b',32),'stale'=>$case==='stale','allow_control'=>$controlled,
 'counts'=>['missions'=>20,'queue_total'=>50,'queued'=>5,'running'=>4,'review'=>2,'templates'=>7,'workflows'=>3],
 'states'=>['queue'=>['queued'=>5,'running'=>3,'paused'=>1,'review'=>2,'failed'=>3,'blocked'=>4,'interrupted'=>2,'success'=>30]],
 'queue_policy'=>['enabled'=>$case!=='disabled','paused'=>in_array($case,['queue-paused','settings-confirmed'],true),'can_dispatch'=>!in_array($case,['disabled','queue-paused','settings-confirmed'],true),'can_computer'=>!in_array($case,['disabled','queue-paused','settings-confirmed'],true),'desktop_available'=>false],
 'missions'=>$items,'agents'=>[],
 'queue'=>[
  ['id'=>str_repeat('1',32),'title'=>'Agendada QA','status'=>'queued','kind'=>'mission','hold'=>true,'not_before'=>time()+120,'controls'=>$controlled?['cancel','resume']:[]],
  ['id'=>str_repeat('2',32),'title'=>'Fila com falha','status'=>'failed','kind'=>'computer','receipt'=>$receipt,'controls'=>[]],
  ['id'=>str_repeat('3',32),'title'=>'Fila pausada','status'=>'paused','kind'=>'mission','controls'=>$controlled?['cancel','resume']:[]]],
 'templates'=>[['id'=>str_repeat('4',32),'revision'=>str_repeat('c',32),'name'=>'Modelo QA','steps'=>3,'controls'=>$controlled?['launch']:[]],
 ['id'=>str_repeat('5',32),'revision'=>str_repeat('d',32),'name'=>'Modelo indisponível','steps'=>4,'controls'=>[]]],
 'workflows'=>[['id'=>str_repeat('6',32),'name'=>'Fluxo QA','status'=>'running','steps'=>3,'completed'=>1,'controls'=>$controlled?['cancel']:[]]]];
}
ob_start();require dirname(__DIR__).'/storage/workbench-view.php';$html=ob_get_clean();
$dir=dirname(__DIR__).'/public/';
echo '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>'.file_get_contents($dir.'workbench.css').'</style></head><body>'.$html.'<script>'.file_get_contents($dir.'workbench.js').'</script></body></html>';
