<?php
declare(strict_types=1);
// Render operation/overview under an owned, foreign, unselected or offline ID.
$case=$argv[1]??'owned';$view=$case==='overview'?'account':(str_starts_with($case,'devices')?'devices':($case==='downloads'?'downloads':'operation'));$mode=$case==='mission'?'mission':'';
$requested=['owned'=>101,'mission'=>101,'overview'=>101,'offline'=>102,'computer'=>103,'paused-operation'=>101,'devices'=>101,'devices-paused'=>101,'devices-filtered'=>101,'devices-renamed'=>101,'devices-removed'=>101,'downloads'=>101,'foreign'=>999,'missing'=>null,'revoked'=>104,'malformed'=>['101']][$case]??null;
$u=['role'=>'client','id'=>55,'name'=>'Cliente QA','email'=>'qa@example.invalid','plan_id'=>1];
$_GET['device']=$requested;$_SESSION=['activation_code'=>str_repeat('x',43)];
if($case==='devices-filtered'){$_GET['device_search']='proprio';$_GET['device_filter']='online';}
function e(mixed $v):string{return htmlspecialchars((string)$v,ENT_QUOTES|ENT_SUBSTITUTE,'UTF-8');}
function brand_name():string{return 'PatyHub';}
function brand_logo_url():string{return '/paty-logo.svg';}
function brand_label():string{return 'Paty<span>Hub</span>';}
function avatar_markup(array $u,string $c=''):string{return '<span class="user-avatar '.e($c).'" aria-hidden="true">'.portal_icon('profile').'</span>';}
function csrf():string{return '<input type="hidden" name="csrf" value="qa-token">';}
function entitlement(array $u):bool{return $u['role']==='client';}
function acc_online(array $d):bool{return (bool)$d['active']&&!(bool)$d['revoked']&&time()-(int)$d['last_seen']<30;}
function q(string $sql,array $p=[]):object{
  global $case;
  if(str_contains($sql,'FROM ph_plans'))$rows=[['name'=>'Profissional','description'=>'QA','price_cents'=>null]];
  elseif(str_contains($sql,'FROM ph_devices WHERE user_id=? AND revoked=0')){
    if($p!==[55])throw new RuntimeException('Seleção fora do usuário.');
    $base=['active'=>1,'revoked'=>0,'paused'=>0,'last_seen'=>time(),'allow_mission'=>1,'allow_computer'=>1];
    $rows=[['id'=>101,'name'=>$case==='devices-renamed'?'Mesa Nova':'PC próprio & A','paused'=>in_array($case,['devices-paused','paused-operation'],true)?1:0]+$base,['id'=>102,'name'=>'PC offline','active'=>0]+$base,['id'=>103,'name'=>'PC somente operação','allow_mission'=>0]+$base,['id'=>105,'name'=>'Máquina pausada','paused'=>1]+$base];
    if($case==='devices-empty')$rows=[];
    if($case==='devices-removed')$rows=array_values(array_filter($rows,fn($d)=>$d['id']!==101));
  }elseif(str_contains($sql,'FROM ph_device_jobs')){
    if($p!==[55,101]&&$p!==[55,102]&&$p!==[55,103])throw new RuntimeException('Histórico consultado fora do destino selecionado.');
    if(!str_contains($sql,'WHERE d.user_id=? AND d.id=? AND d.revoked=0'))throw new RuntimeException('Histórico sem isolamento.');
    if(str_contains($sql,'COUNT(*)'))$rows=[['total'=>1,'waiting'=>1,'accepted'=>0]];
    else $rows=[['id'=>str_repeat('d',32),'kind'=>'mission','objective'=>'QA objetivo permitido','delivery'=>'pending','created'=>time(),'message'=>'','job_status'=>'','progress'=>'','result'=>'','error'=>'','device_id'=>$p[1],'device'=>'PC próprio & A']];
  }else throw new RuntimeException('Consulta inesperada '.$sql);
  return new class($rows) {function __construct(private array $rows){}function fetch():array{return $this->rows[0];}function fetchAll():array{return $this->rows;}};
}
$index=file_get_contents(dirname(__DIR__).'/public/index.php');$a=strpos($index,'function field(');$b=strpos($index,'$internal=',$a);eval(substr($index,$a,$b-$a));
$deviceContext=portal_devices_context($u,$requested);$selectedDeviceId=$deviceContext['id'];
ob_start();require dirname(__DIR__).'/storage/customer-view.php';$html=ob_get_clean();
$expected=['owned'=>101,'mission'=>101,'overview'=>101,'offline'=>102,'computer'=>103,'paused-operation'=>101,'devices'=>101,'devices-paused'=>101,'devices-filtered'=>101,'devices-renamed'=>101,'downloads'=>101][$case]??0;
if($selectedDeviceId!==$expected)throw new RuntimeException('Destino incorreto');
if(in_array($view,['devices','downloads'],true)){
 if(substr_count($html,'class="computer-toolbar"')!==1||substr_count($html,'class="btn primary computer-download"')!==1||!str_contains($html,'https://github.com/marcosliraxx/PatyHub/archive/refs/heads/homologacao-3.zip')||str_contains($html,'device_code')||isset($_SESSION['activation_code']))throw new RuntimeException('Página única/Download incorretos ou código legado exibido');
 if(!str_contains($html,'name="device_search"')||!str_contains($html,'name="device_filter"')||!str_contains($html,'hora de Belém'))throw new RuntimeException('Busca/filtro ou hora ausente.');
 if($case==='devices-empty'){
     if(str_contains($html,'data-device-card')||!str_contains($html,'Nenhum computador vinculado'))throw new RuntimeException('Estado vazio inválido.');
 }else{
     $count=$case==='devices-removed'?3:4;
     if(substr_count($html,' data-device-card ')!==$count||!str_contains($html,'name="confirm_revoke" value="1" required')||!str_contains($html,'name="csrf" value="qa-token"'))throw new RuntimeException('Cartões/CSRF/remoção incorretos.');
     if(!str_contains($html,'device_pause')||!str_contains($html,'device_resume')||!str_contains($html,'data-paused="1"'))throw new RuntimeException('Pausa/reinício não disponíveis.');
     if($case==='devices-filtered'&&(!str_contains($html,'1 de 4 computadores')||substr_count($html,' hidden>')!==4))throw new RuntimeException('Filtro servidor incorreto.');
     if($case==='devices-paused'&&!preg_match('/data-device-name="PC próprio &amp; A" data-online="1" data-paused="1" data-authorized="0"/',$html))throw new RuntimeException('Pausa deve distinguir saúde e autorização.');
 }
}elseif($expected===0){
 if(!str_contains($html,'Selecione um computador')||str_contains($html,'device_submit')||str_contains($html,'QA objetivo permitido'))throw new RuntimeException('Sem seleção não pode enviar nem ver histórico.');
}elseif($case==='overview'){
 if(!str_contains($html,'PC próprio &amp; A')||!str_contains($html,'QA objetivo permitido'))throw new RuntimeException('Painel selecionado incompleto.');
}elseif($case==='paused-operation'){
 if(str_contains($html,'device_submit')||!str_contains($html,'Acesso remoto pausado'))throw new RuntimeException('Pausa deve impedir composição de tarefa.');
}elseif($case==='offline'){
 if(str_contains($html,'device_submit')||!str_contains($html,'Central indisponível'))throw new RuntimeException('Offline deve impedir composição de tarefa.');
}else{
 if(!str_contains($html,'name="device" value="'.$expected.'"')||!str_contains($html,'name="csrf" value="qa-token"')||!str_contains($html,'device_submit'))throw new RuntimeException('Destino/CSRF não definidos na tarefa.');
 if($case==='mission'&&(!str_contains($html,'name="kind" value="mission"')||str_contains($html,'<option value="computer">')))throw new RuntimeException('Modo Missões deve ser restrito.');
 if($case==='computer'&&(str_contains($html,'<option value="mission">')||!str_contains($html,'<option value="computer">')))throw new RuntimeException('Modo não autorizado apareceu.');
}
if(($argv[2]??'')==='render')echo $html;
elseif(($argv[2]??'')==='page'){
 $internal=$clientShell=true;$selectedDevice=$deviceContext['selected'];$clientTitle=in_array($view,['devices','downloads'],true)?'Computadores':($view==='account'?'Visão geral':($mode==='mission'?'Missões':'Conversar'));
 $a=strpos($index,'<?php if($clientShell):?><div class="app-shell unified-shell client-shell"');$b=strpos($index,'<?php if($error):?>',$a);ob_start();eval('?>'.substr($index,$a,$b-$a));$shell=ob_get_clean();
 $dir=dirname(__DIR__).'/public/';
 $css='';foreach(['portal.css','admin-layout.css','customer-layout.css','sidebar.css'] as $file)$css.=file_get_contents($dir.$file)."\n";
 $a=strpos($index,'<footer class="client-footer">');$b=strpos($index,'</footer>',$a)+strlen('</footer>');ob_start();eval('?>'.substr($index,$a,$b-$a));$footer=ob_get_clean();
 echo '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>PatyHub QA</title><style>'.$css.'</style></head><body class="internal client-app">'.$shell.$html.'</main>'.$footer.'</div><script>'.file_get_contents($dir.'sidebar.js').'</script><script>'.file_get_contents($dir.'portal-live.js').'</script></body></html>';
}else echo "PASS $case\n";
