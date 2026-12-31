<?php
declare(strict_types=1);
// Render operation/overview under an owned, foreign, unselected or offline ID.
$case=$argv[1]??'owned';$view=in_array($case,['overview','overview-panel'],true)?'account':(str_starts_with($case,'devices')?'devices':(in_array($case,['downloads','billing','profile','support'],true)?$case:'operation'));$mode=in_array($case,['mission','work-detail','work-task-revoked','work-task-changed','work-task-regrant'],true)?'mission':'';
$requested=['update'=>101,'update-running'=>101,'update-success'=>101,'update-error'=>101,'update-old'=>101,'history'=>101,'history-search'=>101,'history-search-none'=>101,'history-foreign'=>101,'chat'=>101,'owned'=>101,'mission'=>101,'overview'=>101,'offline'=>102,'computer'=>103,'paused-operation'=>101,'devices'=>101,'devices-paused'=>101,'devices-filtered'=>101,'devices-renamed'=>101,'devices-removed'=>101,'downloads'=>101,'settings'=>101,'settings-active'=>101,'settings-fila'=>101,'settings-trabalho'=>101,'settings-conhecimento'=>101,'settings-controle'=>101,'account-menu'=>101,'overview-panel'=>101,'power-ready'=>101,'power-busy'=>101,'power-off'=>101,'power-receipt'=>101,'power-pending'=>101,'power-paused'=>101,'power-stale'=>101,'power-offline'=>102,'power-old'=>101,'power-accepted'=>101,'power-other-job'=>101,'work-offline'=>101,'work-revoked'=>101,'work-modelos'=>101,'work-detail'=>101,'work-task-revoked'=>101,'work-task-changed'=>101,'work-task-regrant'=>101,'billing'=>101,'profile'=>101,'support'=>101,'foreign'=>999,'missing'=>null,'revoked'=>104,'malformed'=>['101']][$case]??null;
$cid=str_repeat('c',32);if(in_array($case,['history','history-search','history-search-none'],true))$_GET['chat']=$cid;if($case==='history-search')$_GET['chat_search']='Resposta local';if($case==='history-search-none')$_GET['chat_search']='inexistente';if($case==='history-foreign')$_GET['chat']=str_repeat('f',32);
$u=['role'=>'client','id'=>55,'name'=>'Cliente QA','email'=>'qa@example.invalid','plan_id'=>1];
$_GET['device']=$requested;$_SESSION=['csrf'=>'qa-token','activation_code'=>str_repeat('x',43)];
if(str_starts_with($case,'power-'))$_GET['panel']='overview';if(in_array($case,['settings','settings-active'],true))$_GET['panel']='settings';if(in_array($case,['settings-fila','settings-trabalho','settings-conhecimento','settings-controle'],true))$_GET['panel']=substr($case,9);if($case==='account-menu')$_GET['panel']='account';if(in_array($case,['overview-panel','work-offline','work-revoked'],true))$_GET['panel']='overview';if($case==='work-modelos'){$_GET['panel']='fila';$_GET['tab']='modelos';}if($case==='work-detail'){$_GET['task']=str_repeat('2',32);$_GET['task_tab']='arquivos';}
if($case==='devices-filtered'){$_GET['device_search']='proprio';$_GET['device_filter']='online';}
function e(mixed $v):string{return htmlspecialchars((string)$v,ENT_QUOTES|ENT_SUBSTITUTE,'UTF-8');}
function brand_name():string{return 'PatyHub';}
function brand_logo_url():string{return '/paty-logo.svg';}
function brand_label():string{return 'Paty<span>Hub</span>';}
function avatar_markup(array $u,string $c=''):string{return '<span class="user-avatar '.e($c).'" aria-hidden="true">'.portal_icon('profile').'</span>';}
function history_id(mixed $id):bool{return is_string($id)&&preg_match('/^[a-f0-9]{32}$/D',$id)===1;}
function csrf():string{return '<input type="hidden" name="csrf" value="qa-token">';}
function entitlement(array $u):bool{return $u['role']==='client'&&($GLOBALS['case']??'')!=='plan-inactive';}
function avatar_exists(int $id):bool{return false;}
function plans():array{return [['id'=>1,'name'=>'Profissional','description'=>'QA','price_cents'=>null]];}
function money(?string $v):string{return 'Sob consulta';}
function acc_update_terminal(array $j):bool{return in_array($j['job_status']??'',['completed','success','up_to_date','failed','interrupted'],true);}
$taskSource=file_get_contents(dirname(__DIR__).'/storage/account-devices.php');$taskStart=strpos($taskSource,'function portal_task_controls(');$taskEnd=strpos($taskSource,'function acc_update_terminal(',$taskStart);eval(substr($taskSource,$taskStart,$taskEnd-$taskStart));
function acc_id(mixed $v):bool{return is_string($v)&&preg_match('/^[a-f0-9]{32}$/D',$v)===1;}
function acc_online(array $d):bool{return (bool)$d['active']&&!(bool)$d['revoked']&&time()-(int)$d['last_seen']<30;}
function work_read(array $d):?array{
 global $case;
 if(!in_array($case,['overview-panel','settings-fila','mission','work-offline','work-revoked','work-modelos','work-detail','work-task-revoked','work-task-changed','work-task-regrant'],true)||in_array($case,['work-revoked','work-task-revoked'],true))return null;
 return ['revision'=>str_repeat($case==='work-task-regrant'?'8':'a',32),'stale'=>$case==='work-offline','allow_control'=>$case!=='work-offline','counts'=>['missions'=>2,'active'=>1,'completed'=>0,'agents_enabled'=>6,'queued'=>2,'running'=>1,'review'=>1],'states'=>['queue'=>['queued'=>2,'running'=>1,'review'=>1,'success'=>1]],'queue_policy'=>['enabled'=>true,'paused'=>false,'desktop_available'=>true,'can_dispatch'=>true,'can_computer'=>true],
 'missions'=>[['id'=>str_repeat('1',32),'title'=>'Controle financeiro QA','status'=>'falhou','created_at'=>'2026-12-30T03:00:00Z','updated_at'=>'2026-12-30T04:00:00Z','team'=>[],'receipt'=>[],'controls'=>[]],['id'=>str_repeat('2',32),'title'=>'Relatório QA','status'=>$case==='work-task-changed'?'concluida':'executando','created_at'=>'2026-12-30T03:10:00Z','updated_at'=>'2026-12-30T04:10:00Z','team'=>[['name'=>'Analista','status'=>'concluido']],'receipt'=>['artifacts_total'=>1,'artifacts'=>[['name'=>'relatorio.txt','format'=>'TXT','validated'=>true,'bytes'=>42,'sha256'=>str_repeat('c',64)]]],'controls'=>['pause','cancel']]],
 'agents'=>array_map(fn($n)=>['name'=>$n,'enabled'=>true],['Gerente','Programador','Pesquisa','Analista','Auditor','Design']),
 'queue'=>[['id'=>str_repeat('3',32),'title'=>'Fluxo agendado QA','status'=>'queued','kind'=>'mission','not_before'=>time()+120,'controls'=>['cancel','pause']],['id'=>str_repeat('4',32),'title'=>'Entrega concluída QA','status'=>'success','kind'=>'mission','controls'=>[]],['id'=>str_repeat('5',32),'title'=>'Execução QA','status'=>'running','kind'=>'computer','controls'=>['cancel']]],
 'templates'=>[['id'=>str_repeat('6',32),'revision'=>str_repeat('7',32),'name'=>'Relatório semanal','steps'=>2,'controls'=>['launch']]],'workflows'=>[]];
}
function q(string $sql,array $p=[]):object{
  global $case;
  if(str_contains($sql,'FROM ph_requests')||str_contains($sql,'FROM ph_tickets')){if($p!==[55])throw new RuntimeException('Conta indevida.');$rows=[];}
  elseif(str_contains($sql,'FROM ph_plans'))$rows=[['name'=>'Profissional','description'=>'QA','price_cents'=>null]];
  elseif(str_contains($sql,'FROM ph_devices WHERE user_id=? AND revoked=0')){
    if($p!==[55])throw new RuntimeException('Seleção fora do usuário.');
    $base=['active'=>1,'revoked'=>0,'paused'=>0,'last_seen'=>time(),'allow_mission'=>1,'allow_computer'=>1,'allow_task_control'=>$case==='mission'?1:0,'task_control_revision'=>str_repeat('a',32),'allow_chat'=>0,'client_version'=>''];
    $rows=[['id'=>101,'name'=>$case==='devices-renamed'?'Mesa Nova':'PC próprio & A','paused'=>in_array($case,['devices-paused','paused-operation','power-paused'],true)?1:0,'allow_chat'=>in_array($case,['chat','history','history-foreign','history-search','history-search-none'])?1:0,'allow_history'=>str_starts_with($case,'history')?1:0,'client_version'=>str_starts_with($case,'update')?'v4.0.17':($case==='chat'?'v4.0.12':''),'allow_update'=>in_array($case,['update','update-running','update-success','update-error'],true)?1:0]+$base,['id'=>102,'name'=>'PC offline','active'=>0]+$base,['id'=>103,'name'=>'PC somente operação','allow_mission'=>0]+$base,['id'=>105,'name'=>'Máquina pausada','paused'=>1]+$base];
    if(str_starts_with($case,'power-')||$case==='settings-active'){foreach($rows as &$r){$r['generation']=str_repeat('b',32);$r['client_version']=$case==='power-old'?'4.0.33':'4.0.34';if($case==='settings-active'&&$r['id']===101)$r['allow_settings']=1;}unset($r);}
    if($case==='devices-empty')$rows=[];
    if($case==='devices-removed')$rows=array_values(array_filter($rows,fn($d)=>$d['id']!==101));
  }elseif(str_contains($sql,'FROM ph_device_power_requests')){
    if($p!==[$case==='power-offline'?102:101,str_repeat('b',32)])throw new RuntimeException('Recibo de energia fora do destino.');
    $rows=in_array($case,['power-receipt','power-pending','power-accepted'],true)?[['operation'=>'shutdown','status'=>$case==='power-pending'?'sent':'accepted','message'=>$case==='power-receipt'?'Windows recebeu a solicitação; efeito não verificado.':'','created'=>time()-($case==='power-receipt'?20:2),'expires'=>time()+($case==='power-receipt'?-8:10)]]:[];
  }elseif(str_contains($sql,'FROM ph_device_power')){
    if($p!==[$case==='power-offline'?102:101,str_repeat('b',32)])throw new RuntimeException('Permissão de energia fora do destino.');
    $rows=in_array($case,['power-ready','power-busy','power-receipt','power-pending','power-paused','power-stale','power-offline','power-accepted','power-other-job','settings-active'],true)?[['revision'=>str_repeat('c',32),'busy'=>$case==='power-busy'?1:0,'updated'=>time()-($case==='power-stale'?20:0)]]:[];
  }elseif(str_contains($sql,'FROM ph_device_chats c')){if(str_contains($sql,'LOCATE(')){if($p!==[55,101,$_GET['chat_search'],$_GET['chat_search']]||!str_contains($sql,'d.generation=c.generation')||!str_contains($sql,'d.allow_history=1')||!str_contains($sql,'m.generation=c.generation'))throw new RuntimeException('Busca fora da conta, dispositivo ou geração.');if($case==='history-search-none')return new class{function fetchAll():array{return [];}};}elseif($p!==[55,101])throw new RuntimeException('Histórico de outro usuário.');$rows=[['chat_id'=>str_repeat('c',32),'title'=>'Conversa QA','updated_at'=>'2026-12-30T03:00:00+00:00','status'=>'idle','total'=>2]];
  }elseif(str_contains($sql,'FROM ph_device_chat_messages m')){if($p[0]!==55||$p[1]!==101||$p[2]!==str_repeat('c',32))throw new RuntimeException('Histórico de outro dispositivo.');$rows=str_contains($sql,'COUNT(*)')?[[2]]:[['position'=>1,'id'=>str_repeat('f',32),'role'=>'assistant','text'=>'Resposta local <script>teste</script>','time'=>'2026-12-30T03:00:00+00:00','provider'=>'Ollama','model'=>'qa'],['position'=>0,'id'=>str_repeat('e',32),'role'=>'user','text'=>'Conversa anterior QA','time'=>'2026-12-30T03:00:00+00:00','provider'=>'','model'=>'']];
  }elseif(str_contains($sql,"j.kind='update'")){if($p!==[55,101]&&$p!==[55,102]&&$p!==[55,103])throw new RuntimeException('Atualização não isolada');$rows=in_array($case,['update-running','update-success','update-error'],true)?[['id'=>str_repeat('9',32),'delivery'=>'accepted','job_status'=>$case==='update-success'?'completed':($case==='update-error'?'failed':'installing'),'progress'=>$case==='update-running'?'Instalando pacote oficial':'','result'=>$case==='update-success'?'Versão confirmada':'','error'=>$case==='update-error'?'Falha de teste':'','message'=>'','created'=>time()]]:[];
  }elseif(str_contains($sql,'FROM ph_device_settings s')){if($case!=='settings-active'||$p!==[55,101])throw new RuntimeException('Configuração fora do destino.');require __DIR__.'/settings-render-values.php';$text='Instruções QA';$rows=[['revision'=>str_repeat('e',64),'values_json'=>json_encode($values),'instruction_revision'=>hash('sha256',$text),'instruction_total'=>strlen($text),'instruction_received'=>strlen($text),'instruction_text'=>$text]];
  }elseif(str_contains($sql,"j.kind='settings'")){$rows=$case==='settings-active'?[['id'=>str_repeat('d',32),'section'=>'startup','delivery'=>'accepted','job_status'=>'completed','progress'=>'Configuração registrada na Central.','result'=>'Configuração aplicada.','error'=>'','message'=>'']]:[];
  }elseif(str_starts_with($sql,"SELECT id FROM ph_device_jobs WHERE device_id=? AND generation=? AND delivery IN ('pending','sent')")){if($p!==[101,str_repeat('b',32)])throw new RuntimeException('Consulta de trabalho de outro computador.');$rows=$case==='power-other-job'?[['id'=>str_repeat('d',32)]]:[];
  }elseif(str_contains($sql,'FROM ph_device_jobs')){
    if($p!==[55,101]&&$p!==[55,102]&&$p!==[55,103])throw new RuntimeException('Histórico consultado fora do destino selecionado.');
    if(!str_contains($sql,'WHERE d.user_id=? AND d.id=? AND d.revoked=0'))throw new RuntimeException('Histórico sem isolamento.');
    if(str_contains($sql,'COUNT(*)'))$rows=[['total'=>1,'waiting'=>1,'accepted'=>0]];
    else $rows=[['id'=>str_repeat('d',32),'kind'=>$case==='chat'?'chat':'mission','objective'=>'QA objetivo permitido','delivery'=>'pending','created'=>time(),'message'=>'','job_status'=>'','progress'=>'','result'=>$case==='chat'?'Resposta de teste':'','error'=>'','device_id'=>$p[1],'device'=>'PC próprio & A']];
    if($case==='mission'&&!str_contains($sql,'COUNT(*)')){$rows[]=['id'=>str_repeat('b',32),'kind'=>'mission','objective'=>'Tarefa executando QA','delivery'=>'accepted','created'=>time()-2,'message'=>'','job_status'=>'running','progress'=>'Processando','result'=>'','error'=>'','evidence_json'=>json_encode(['artifacts'=>[['name'=>'teste.txt','bytes'=>40,'format'=>'TXT','sha256'=>str_repeat('a',64),'validated'=>true]],'counts'=>['concluida'=>1],'delivery_incomplete'=>false]),'job_hold'=>0,'device_id'=>$p[1],'device'=>'PC próprio & A'];$rows[]=['id'=>str_repeat('e',32),'kind'=>'mission','objective'=>'Tarefa concluída QA','delivery'=>'accepted','created'=>time()-1,'message'=>'','job_status'=>'completed','progress'=>'','result'=>'Evidência <script>QA</script>','error'=>'','device_id'=>$p[1],'device'=>'PC próprio & A'];}
  }else throw new RuntimeException('Consulta inesperada '.$sql);
  return new class($rows) {function __construct(private array $rows){}function fetch():mixed{return $this->rows[0]??false;}function fetchAll():array{return $this->rows;}function fetchColumn():mixed{return $this->rows[0][0]??false;}};
}
$index=file_get_contents(dirname(__DIR__).'/public/index.php');$a=strpos($index,'function field(');$b=strpos($index,'$internal=',$a);eval(substr($index,$a,$b-$a));
$deviceContext=portal_devices_context($u,$requested);$selectedDeviceId=$deviceContext['id'];
ob_start();require dirname(__DIR__).'/storage/customer-view.php';$html=ob_get_clean();
$expected=['update'=>101,'update-running'=>101,'update-success'=>101,'update-error'=>101,'update-old'=>101,'history'=>101,'history-search'=>101,'history-search-none'=>101,'history-foreign'=>101,'chat'=>101,'owned'=>101,'mission'=>101,'overview'=>101,'offline'=>102,'computer'=>103,'paused-operation'=>101,'devices'=>101,'devices-paused'=>101,'devices-filtered'=>101,'devices-renamed'=>101,'downloads'=>101,'settings'=>101,'settings-active'=>101,'settings-fila'=>101,'settings-trabalho'=>101,'settings-conhecimento'=>101,'settings-controle'=>101,'account-menu'=>101,'overview-panel'=>101,'power-ready'=>101,'power-busy'=>101,'power-off'=>101,'power-receipt'=>101,'power-pending'=>101,'power-paused'=>101,'power-stale'=>101,'power-offline'=>102,'power-old'=>101,'power-accepted'=>101,'power-other-job'=>101,'work-offline'=>101,'work-revoked'=>101,'work-modelos'=>101,'work-detail'=>101,'work-task-revoked'=>101,'work-task-changed'=>101,'work-task-regrant'=>101,'billing'=>101,'profile'=>101,'support'=>101][$case]??0;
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
}elseif(in_array($view,['billing','profile','support'],true)){
 $action=['billing'=>'request_plan','profile'=>'profile','support'=>'ticket'][$view];if(!str_contains($html,'name="action" value="'.$action.'"')||!str_contains($html,'name="csrf" value="qa-token"'))throw new RuntimeException('Conta sem formulário real.');
}elseif($case==='plan-inactive'){
 if(str_contains($html,'device_submit')||!str_contains($html,'Ative teu plano'))throw new RuntimeException('Plano inativo não deve enviar.');
}elseif($expected===0){
 if(!str_contains($html,'Selecione um computador')||str_contains($html,'device_submit')||str_contains($html,'QA objetivo permitido'))throw new RuntimeException('Sem seleção não pode enviar nem ver histórico.');
}elseif(in_array($case,['overview','overview-panel'],true)){
 if(!str_contains($html,'PC próprio &amp; A')||!str_contains($html,'QA objetivo permitido'))throw new RuntimeException('Painel selecionado incompleto.');
}elseif($case==='history-foreign'){if(str_contains($html,'device_submit')||str_contains($html,'Conversa anterior QA'))throw new RuntimeException('Conversa de outro dispositivo não selecionável.');
}elseif(in_array($case,['paused-operation','power-paused'],true)){
 if(str_contains($html,'device_submit')||!str_contains($html,'Acesso remoto pausado'))throw new RuntimeException('Pausa deve impedir composição de tarefa.');
}elseif(in_array($case,['offline','power-offline'],true)){
 if(str_contains($html,'device_submit')||!str_contains($html,'Computador offline'))throw new RuntimeException('Offline deve impedir composição de tarefa.');
}else{
 if(!str_contains($html,'name="device" value="'.$expected.'"')||!str_contains($html,'name="csrf" value="qa-token"')||!str_contains($html,'device_submit'))throw new RuntimeException('Destino/CSRF não definidos na tarefa.');

 if($case==='history'&&str_contains($html,'QA objetivo permitido'))throw new RuntimeException('Tarefa de outra conversa não deve misturar com histórico sincronizado.');
 if($case==='history'&&(!str_contains($html,'name="chat_id" value="'.str_repeat('c',32).'"')||!str_contains($html,'Resposta local &lt;script&gt;')||!str_contains($html,'2 de 2 mensagens sincronizadas')))throw new RuntimeException('Histórico real ou destino ausente');
 if($case==='chat'&&(!str_contains($html,'<option value="chat"')||!str_contains($html,'Resposta de teste')))throw new RuntimeException('Conversa real ausente');
 if($case==='mission'&&(!str_contains($html,'<option value="mission"')))throw new RuntimeException('Modo Missões deve ser restrito.');
 if($case==='computer'&&(str_contains($html,'<option value="mission"')||!str_contains($html,'<option value="computer"')))throw new RuntimeException('Modo não autorizado apareceu.');
}
if(($argv[2]??'')==='render'){echo $html;exit;}
require_once dirname(__DIR__).'/storage/settings-sync.php';
$internal=$clientShell=true;$selectedDevice=$deviceContext['selected'];$error=$flash='';
ob_start();require dirname(__DIR__).'/storage/client-neural.php';$shell=ob_get_clean();
$contentExpected=in_array($view,['devices','downloads','billing','profile','support'],true)||isset($_GET['panel'])||$mode==='mission';
if(!str_contains($shell,'class="neural-board')||str_contains($shell,'portal-sidebar')||!str_contains($shell,'class="neural-device-picker"')||!str_contains($shell,'id="neural-sidebar"'))throw new RuntimeException('Console neural único incorreto.');
if(str_contains($shell,'class="neural-orb-wrap"')!==(!$contentExpected&&$case!=='mission'))throw new RuntimeException('Orb deve estar apenas na conversa.');
if($case==='update'&&(!str_contains($shell,'value="device_update"')||!str_contains($shell,'name="confirm_update" value="1"')||!str_contains($shell,'class="update-trigger"')))throw new RuntimeException('Atualização autorizada sem POST explícito no atalho');
if($case==='update-running'&&(!str_contains($shell,'Instalando pacote oficial')||str_contains($shell,'value="device_update"')))throw new RuntimeException('Status da atualização incorreto');
if($case==='update-old'&&str_contains($shell,'value="device_update"'))throw new RuntimeException('Cliente antigo autorizou atualização');
if($expected===0&&str_contains($shell,'name="action" value="device_submit"'))throw new RuntimeException('Console sem destino não pode enviar.');
if(str_contains($shell,'class="neural-view-content"')!==$contentExpected||str_contains($shell,'class="neural-drawer" role="dialog"'))throw new RuntimeException('Conteúdo central incorreto.');
if($case==='history-search'&&(!str_contains($shell,'name="chat_search"')||!str_contains($shell,'value="Resposta local"')||!str_contains($shell,'Conversa QA')))throw new RuntimeException('Busca por conteúdo ausente');
if($case==='history-search-none'&&!str_contains($shell,'Nenhuma conversa encontrada.'))throw new RuntimeException('Busca vazia não indicada');
if($case==='settings'&&!str_contains($shell,'data-settings-tab="piloto"'))throw new RuntimeException('Ajustes reais ausentes');
if(($argv[2]??'')==='page'){
 $dir=dirname(__DIR__).'/public/';
 $css='';foreach(['portal.css','admin-layout.css','customer-layout.css','sidebar.css','neural.css','update-receipt.css','profile-photo.css','account-plan.css','workbench.css','device-settings.css'] as $file)$css.=file_get_contents($dir.$file)."\n";
 echo '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>PatyHub QA</title><style>'.$css.'</style></head><body class="internal client-app client-neural">'.$shell.'<script>'.file_get_contents($dir.'sidebar.js').'</script><script>'.file_get_contents($dir.'neural-orb.js').'</script><script>'.file_get_contents($dir.'neural-render.js').'</script><script>'.file_get_contents($dir.'neural.js').'</script><script>'.file_get_contents($dir.'portal-live.js').'</script><script>'.file_get_contents($dir.'workbench.js').'</script><script>'.file_get_contents($dir.'device-settings.js').'</script><script>'.file_get_contents($dir.'update-receipt.js').'</script><script>'.file_get_contents($dir.'profile-photo.js').'</script></body></html>';
}else echo "PASS $case\n";
