<?php
declare(strict_types=1);
require_once __DIR__.'/customer-helpers.php';
require_once __DIR__.'/power-view.php';
// Shared desktop/mobile workbench view. No paths or content inferred from
// the native API: all data is the selected device's explicitly shared mirror.
function wb_icon(string $key):string {
 $parts=['missions'=>'<rect x="3" y="7" width="18" height="14" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 12h18M10 12v2h4v-2"/>','activity'=>'<path d="M3 12h4l3-8 4 16 3-8h4"/>','team'=>'<path d="M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M22 21v-2a4 4 0 0 0-3-3.9"/><circle cx="10" cy="7" r="4"/><path d="M16 3.3a4 4 0 0 1 0 7.4"/>','robot'=>'<rect x="4" y="7" width="16" height="13" rx="3"/><path d="M12 3v4M8 12h.01M16 12h.01M9 16h6M2 11v5M22 11v5"/>','check'=>'<path d="m5 12 4 4L19 6"/>','search'=>'<circle cx="10.5" cy="10.5" r="6"/><path d="m15 15 4 4"/>','arrow'=>'<path d="M5 12h14m-6-6 6 6-6 6"/>','back'=>'<path d="M19 12H5m6-6-6 6 6 6"/>','pause'=>'<path d="M9 5v14M15 5v14"/>','play'=>'<path d="m8 5 12 7-12 7z"/>','stop'=>'<rect x="6" y="6" width="12" height="12" rx="1"/>','plus'=>'<path d="M12 5v14M5 12h14"/>','terminal'=>'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="m7 9 3 3-3 3M13 15h4"/>','file'=>'<path d="M6 3h8l4 4v14H6zM14 3v5h4M9 13h6M9 17h6"/>','layers'=>'<path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5"/>','close'=>'<path d="m6 6 12 12M18 6 6 18"/>'];
 return '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'.($parts[$key]??$parts['missions']).'</svg>';
}
function wb_label(string $status):array {
 $labels=['rascunho'=>['Rascunho',''],'planejando'=>['Planejando','active'],'executando'=>['Executando','active'],'sintetizando'=>['Sintetizando','active'],'aplicando'=>['Aplicando','active'],'pausada'=>['Pausada','pending'],'cancelando'=>['Cancelando','pending'],'cancelada'=>['Cancelada','bad'],'interrompida'=>['Interrompida','pending'],'aguardando_acoes'=>['Aguardando ações','pending'],'concluida'=>['Concluída','good'],'concluido'=>['Concluído','good'],'cancelado'=>['Cancelado','bad'],'interrompido'=>['Interrompido','pending'],'aguardando'=>['Aguardando','pending'],'pendente'=>['Pendente','pending'],'bloqueada'=>['Bloqueada','bad'],'recusada'=>['Recusada','bad'],'incerta'=>['Incerta','pending'],'aprovada'=>['Aprovada','good'],'erro'=>['Erro','bad'],'em_espera'=>['Em espera','pending'],'falhou'=>['Falhou','bad'],'queued'=>['Na fila','pending'],'dispatching'=>['Preparando','active'],'running'=>['Em execução','active'],'paused'=>['Pausada','pending'],'cancelling'=>['Cancelando','pending'],'success'=>['Concluída','good'],'failed'=>['Falhou','bad'],'cancelled'=>['Cancelada','bad'],'blocked'=>['Bloqueada','bad'],'review'=>['Requer revisão','pending'],'interrupted'=>['Interrompida','pending'],'pending'=>['Aguardando entrega','pending'],'sent'=>['Enviada','active'],'accepted'=>['Recebida','active'],'rejected'=>['Recusada','bad'],'expired'=>['Sem confirmação','bad'],'completed'=>['Concluída','good'],'enabled'=>['Ativo','good'],'disabled'=>['Inativo','']];
 return $labels[$status]??['Estado indisponível',''];
}
function wb_badge(string $status):string{[$label,$cls]=wb_label($status);return '<span class="wb-badge '.e($cls).'">'.e($label).'</span>';}
function wb_url(string $view,int $device,bool $mobile,string $extra=''):string {
 return ($mobile?mobile_route(['overview'=>'dashboard','tasks'=>'tasks','fila'=>'fila'][$view],$device):portal_view_url('operation',$device,$view==='tasks'?'mission':'',$view==='tasks'?'':$view)).$extra;
}
function wb_date(mixed $date):string {if(!$date)return '—';try{$dt=is_numeric($date)?new DateTimeImmutable('@'.(int)$date):new DateTimeImmutable((string)$date);return $dt->setTimezone(new DateTimeZone('America/Belem'))->format('d/m/Y H:i');}catch(Throwable){return '—';}}
function wb_stat(string $label,mixed $value,string $icon,string $variant=''):void{echo '<div class="wb-stat"><div class="wb-stat-icon '.e($variant).'">'.wb_icon($icon).'</div><div><div class="wb-stat-value">'.e($value).'</div><div class="wb-stat-label">'.e($label).'</div></div></div>';}
function wb_empty(string $title,string $sub,string $icon='missions'):void{echo '<div class="wb-empty">'.wb_icon($icon).'<h3>'.e($title).'</h3><p>'.e($sub).'</p></div>';}
function wb_count_value(array $values,string $key):?int {
 return isset($values[$key])&&is_int($values[$key])&&$values[$key]>=0?$values[$key]:null;
}
function wb_state_total(?array $mirror,string $group,array $states,?string $fallback=null):mixed{
 if(!$mirror)return '—';
 // The full snapshot, not the bounded visible list, determines each metric.
 if(isset($mirror['states'][$group])&&is_array($mirror['states'][$group])){
  $sum=0;foreach($states as $state)$sum+=wb_count_value($mirror['states'][$group],$state)??0;
  return $sum;
 }
 return $fallback!==null?(wb_count_value($mirror['counts']??[],$fallback)??'—'):'—';
}
function wb_scope_notice(?array $mirror,string $countKey,int $visible):void {
 if(!$mirror)return;
 $total=wb_count_value($mirror['counts']??[],$countKey);
 if($total!==null&&$total>$visible)echo '<p class="wb-scope-note"><strong>'.e($visible).' de '.e($total).' registros compartilhados.</strong> A Central limita a lista de registros recentes; os totais incluem o histórico retido. Os filtros pesquisam apenas os registros compartilhados.</p>';
}
function wb_queue_policy(?array $mirror,array $u,array $device):void {
 if(!$mirror)return;
 $p=$mirror['queue_policy']??[];
 $text=!empty($mirror['stale'])?'Última configuração sincronizada. Verifique a conexão para enviar ou controlar tarefas.':
  (empty($p['enabled'])?'Autonomia desativada. Configure Permissões na Central.':
  (!empty($p['paused'])?'Fila pausada · novos trabalhos aguardam':
  (!empty($p['can_dispatch'])?'Fila ativa · desktop '.(!empty($p['desktop_available'])?'disponível':'bloqueado'):
  'Fila bloqueada · verifique as autorizações na Central.')));
 // Pause/resume of the whole queue is an existing typed Settings operation.
 // The work grant does not confer it. Read only the revision/receipt metadata
 // under the separately scoped, authenticated Settings grant.
 $setting=null;
 if(empty($mirror['stale'])&&!empty($p['enabled'])&&acc_online($device)&&empty($device['paused'])&&empty($device['revoked'])&&!empty($device['allow_settings'])&&function_exists('settings_page_read')){
  try{$setting=settings_page_read($u,$device,true);}catch(Throwable){}
 }
 $job=$setting['job']??null;$revision=$setting['cache']['revision']??'';
 $ready=($setting['ready']??false)===true&&is_string($revision)&&preg_match('/^[a-f0-9]{64}$/D',$revision);
 echo '<div class="wb-policy" data-wb-live="queue-policy"><p role="status">'.e($text).'</p><small>Estado informado pela Central.</small>';
 if($job&&($job['section']??'')==='queue_pause'){
  $label=(in_array($job['delivery']??'', ['rejected','expired','cancelled'],true)||in_array($job['job_status']??'', ['failed','error','conflict','timeout','interrupted','interrompida','cancelled','rejected'],true))?'Alteração da pausa não concluída.':
   (in_array($job['job_status']??'', ['completed','success','applied','up_to_date'],true)?'A Central confirmou a alteração da pausa.':
   (!empty($setting['busy'])?'Alteração da pausa aguardando confirmação da Central.':'Alteração da pausa não confirmada.'));
  echo '<p class="wb-pause-receipt" role="status">'.e($label).'</p>';
 }
 if($ready){
  $paused=!empty($p['paused']);
  echo '<form class="wb-queue-pause" method="post" data-settings-queue-pause action="'.e('/device-settings.php?device='.(int)$device['id']).'">'.csrf().'<input type="hidden" name="expected_revision" value="'.e($revision).'"><input type="hidden" name="request_id" value="'.e(bin2hex(random_bytes(16))).'"><input type="hidden" name="paused" value="'.($paused?'0':'1').'"><button type="submit" class="wb-button">'.wb_icon($paused?'play':'pause').e($paused?'Liberar fila':'Pausar novos trabalhos').'</button></form>';
 }elseif(!empty($setting['busy']))echo '<small>Há uma alteração de configuração em andamento. Aguarde a confirmação.</small>';
 else echo '<small>Controle de pausa indisponível no portal. Depende da autorização de Configurações e da fila disponível na Central.</small>';
 echo '<p class="wb-queue-pause-response" role="status" hidden></p></div>';
}
function wb_controls(array $item,array $mirror,int $id,string $source,bool $mobile=false):void {
 if(empty($mirror['allow_control'])||!empty($mirror['stale']))return;
 $allowed=['pause'=>['Pausar','pause'],'resume'=>['Continuar','play'],'cancel'=>['Cancelar','stop'],'launch'=>['Iniciar','play'],'start'=>['Executar','play']];
 foreach($allowed as $op=>[$label,$icon]){
 if(!in_array($op,$item['controls']??[],true))continue;
 if($source==='mission'&&$op==='resume')$label='Retomar';
 if($source==='workflow'&&$op==='cancel')$label='Parar fluxo';
 echo '<form method="post" class="wb-control" action="'.e(wb_url($source==='mission'||$source==='operator'?'tasks':'fila',$id,$mobile)).'">'.csrf().'<input type="hidden" name="action" value="device_work_control"><input type="hidden" name="device" value="'.e($id).'"><input type="hidden" name="source" value="'.e($source).'"><input type="hidden" name="target" value="'.e($item['id']).'"><input type="hidden" name="operation" value="'.e($op).'"><input type="hidden" name="revision" value="'.e($mirror['revision']).'"><input type="hidden" name="request_id" value="'.e(bin2hex(random_bytes(16))).'">';
 if($source==='template'&&$op==='launch')echo '<input type="hidden" name="template_revision" value="'.e($item['revision']).'">';
 $confirm=$op==='cancel'?($source==='workflow'?' data-confirm-flow-stop':' data-confirm-stop'):($op==='launch'?' data-confirm-launch':'');
 echo '<button type="submit" class="task-action-icon'.($op==='cancel'?' wb-destructive':'').'" aria-label="'.e($label).'" title="'.e($label).'"'.$confirm.'>'.wb_icon($icon).'</button></form>';
 }
}
function wb_evidence(array $item):void{
 $receipt=$item['receipt']??[];$artifacts=$receipt['artifacts']??[];$counts=$receipt['counts']??[];
 if(!$receipt)return;
 echo '<div class="wb-evidence"><h3>Arquivos validados na Central</h3>';
 $shown=0;foreach($artifacts as $f){if(empty($f['validated']))continue;$shown++;echo '<div class="wb-listrow wb-artifact"><strong>'.e($f['name']??'').'</strong><small>'.e($f['format']??'').' · '.e(number_format((int)($f['bytes']??0),0,',','.')).' bytes · Validação registrada</small><code title="SHA-256 na entrega">'.e($f['sha256']??'').'</code></div>';}
 $total=wb_count_value($receipt,'artifacts_total')??$shown;
 if($shown===0)echo '<p>Nenhum comprovante de arquivo validado compartilhado.</p>';
 if($total>$shown)echo '<p>'.e($shown).' de '.e($total).' comprovantes de arquivos compartilhados.</p>';
 if($counts){echo '<div class="wb-mini-grid">';foreach(['concluida'=>'Ações concluídas','pendente'=>'Ações pendentes','bloqueada'=>'Ações bloqueadas','incerta'=>'Ações incertas','recusada'=>'Ações recusadas'] as $key=>$label){$value=wb_count_value($counts,$key);if($value!==null)echo '<div><strong>'.e($value).'</strong><small>'.e($label).'</small></div>';}echo '</div>';}
 if(!empty($receipt['delivery_incomplete']))echo '<p class="wb-warning" role="alert">Entrega incompleta confirmada. Não considere a tarefa resolvida sem conferir os arquivos na Central.</p>';
 echo '<p>Validação registrada na entrega não garante o estado atual do arquivo. Os arquivos permanecem no computador.</p></div>';
}
function wb_compose(array $device,int $id,bool $mobile,string $view,?array $mirror=null):void{
 $schedule=$view==='fila'&&$mirror&&!empty($mirror['allow_control'])&&empty($mirror['stale']);
 $draft=$view==='tasks'&&$mirror&&!empty($mirror['allow_control'])&&empty($mirror['stale']);
 $missionAllowed=!empty($device['allow_mission'])&&(!$schedule||!empty($mirror['queue_policy']['can_dispatch']));
 $computerAllowed=!empty($device['allow_computer'])&&(!$schedule||!empty($mirror['queue_policy']['can_computer']));
 $allowed=acc_online($device)&&empty($device['paused'])&&($draft?$missionAllowed:($missionAllowed||$computerAllowed));
 ?><section class="wb-panel wb-compose"><h3>Nova tarefa</h3><?php if(!$allowed):?><p>Envio indisponível neste computador.</p><?php else:?><form method="post" action="<?=e(wb_url($view,$id,$mobile))?>"><?=csrf()?><input type="hidden" name="action" value="<?=$schedule?'device_work_enqueue':($draft?'device_work_mission_new':'device_submit')?>"><?php if($schedule||$draft):?><input type="hidden" name="revision" value="<?=e($mirror['revision'])?>"><input type="hidden" name="not_before" value=""><?php endif?><input type="hidden" name="device" value="<?=e($id)?>"><input type="hidden" name="request_id" value="<?=e(bin2hex(random_bytes(16)))?>"><?php if($draft):?><label>Título<input name="title" maxlength="100" placeholder="Nome da tarefa"></label><?php endif?><label>Descreva a tarefa<textarea name="objective" rows="4" maxlength="12000" placeholder="O que a Paty deve fazer enquanto tu estiver fora?" required></textarea></label><?php if(!$draft):?><label>Modo de execução<select name="kind"><?php if($missionAllowed):?><option value="mission">Segundo plano · arquivos novos e agentes</option><?php endif?><?php if($computerAllowed):?><option value="computer">Operação visível · escopo autorizado</option><?php endif?></select></label><?php endif;if($schedule):?><label>Iniciar depois (opcional)<input type="datetime-local" data-wb-when></label><p>Em segundo plano não precisa da área de trabalho aberta. Para cliques e digitação, o Windows deve estar desbloqueado.</p><?php elseif(!$draft):?><p>Envio direto pelo portal. <?php if($view==='fila'):?>O agendamento depende do compartilhamento e controle da fila.<?php else:?>A criação de rascunhos depende do controle de trabalho da Central.<?php endif?></p><?php endif?><button type="submit" class="wb-button primary"><?=e($schedule?'Adicionar tarefa':($draft?'Criar tarefa':'Enviar tarefa'))?></button></form><?php endif?></section><?php
}
$wbMobile=$wbMobile??false;$wbView=$wbView??$contentView;
$wbDevice=$wbDevice??$selectedDevice??null;$wbId=$wbDevice?(int)$wbDevice['id']:0;
$wbEntitled=entitlement($u);$mirror=null;
if($wbEntitled&&$wbDevice&&function_exists('work_read'))try{
 $mirror=work_read($wbDevice);
 // Defense in depth: a disconnected/paused device cannot expose action
 // forms even if a mirror was returned just before its connection changed.
 if($mirror&&(!acc_online($wbDevice)||!empty($wbDevice['paused']))){
  $mirror['allow_control']=false;
  if(!acc_online($wbDevice))$mirror['stale']=true;
 }
}catch(Throwable){}
$wbReceipts=[];
if($wbEntitled&&$wbDevice&&$wbView!=='overview')try{$wbReceipts=q("SELECT j.id,j.kind,j.objective,j.delivery,j.created,j.job_status,j.progress,j.result,j.error,j.message,j.evidence_json,j.job_hold,d.id AS device_id FROM ph_device_jobs j JOIN ph_devices d ON d.id=j.device_id AND d.generation=j.generation WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND j.kind IN ('mission','computer') ORDER BY j.created DESC,j.id DESC LIMIT 50",[(int)$u['id'],$wbId])->fetchAll();}catch(Throwable){}
$counts=$mirror['counts']??[];$missions=$mirror['missions']??[];$agents=$mirror['agents']??[];$queue=$mirror['queue']??[];
?>
<section class="wb-page" data-workbench="<?=e($wbView)?>" data-live-panel="workbench" data-work-device="<?=e($wbId)?>" data-work-shared="<?=$mirror?'1':'0'?>" data-work-current="<?=$mirror&&empty($mirror['stale'])?'1':'0'?>" data-work-control="<?=!empty($mirror['allow_control'])?'1':'0'?>">
<?php if(!$wbEntitled||!$wbDevice):?><section class="wb-panel"><?php wb_empty('Central indisponível',$wbEntitled?'Selecione um computador vinculado.':'Plano ativo necessário.');?></section>
<?php else:?>
<div class="wb-notices" data-wb-live="notices"><?php if(!empty($mirror['last_control'])):?><p class="wb-notice" role="status"><strong>Último comando</strong> · <?=e(wb_date($mirror['last_control']['created']??null))?> · <?=e(wb_label((string)($mirror['last_control']['delivery']??''))[0])?> · <?=e($mirror['last_control']['message']??'Comando registrado')?></p><?php endif?>
<?php if(!$mirror||!empty($mirror['stale'])):?><p class="wb-notice" role="status"><?=$mirror?'Últimos dados sincronizados. Controle indisponível até nova comunicação.':'Dados locais ainda não compartilhados por este computador.'?></p><?php elseif(empty($mirror['allow_control'])):?><p class="wb-notice" role="status">Consulta sincronizada · controle de trabalho local não autorizado.</p><?php endif?>
</div>
<?php if($wbView==='overview'):?>
<div class="wb-intro"><p>Acompanhe a Central, seus agentes e suas tarefas.</p></div>
<?php render_device_power($u,$wbDevice,wb_url('overview',$wbId,$wbMobile));?>
<div class="wb-stats"><?php wb_stat('Tarefas registradas',$counts['missions']??'—','missions');wb_stat('Em execução',$counts['active']??'—','activity','cyan');wb_stat('Concluídas',$counts['completed']??'—','check','green');wb_stat('Agentes ativos',$counts['agents_enabled']??'—','team','amber')?></div>
<div class="wb-grid-2"><section class="wb-panel"><header><h2>Tarefas recentes</h2><small>Estado real das últimas tarefas</small></header><?php if($missions):foreach(array_slice($missions,0,7) as $item):?><div class="wb-listrow"><div class="wb-stat-icon"><?=wb_icon('missions')?></div><div class="wb-grow"><h3><?=e($item['title'])?></h3><small><?=e(wb_date($item['updated_at']??null))?></small></div><?=wb_badge($item['status'])?><a class="wb-button" href="<?=e(wb_url('tasks',$wbId,$wbMobile,'&task='.$item['id']))?>" aria-label="<?=e('Abrir tarefa '.$item['title'])?>"><?=wb_icon('arrow')?>Abrir</a></div><?php endforeach;else:wb_empty($mirror?'Nenhuma tarefa registrada':'Tarefas indisponíveis',$mirror?'As tarefas aparecerão aqui quando forem registradas.':'Aguarde o compartilhamento da Central.');endif?></section>
<section class="wb-panel"><header><h2>Equipe digital</h2><small>Agentes configurados na Central</small></header><?php if($agents):foreach(array_slice($agents,0,6) as $a):?><div class="wb-listrow"><div class="wb-stat-icon"><?=wb_icon('robot')?></div><div class="wb-grow"><h3><?=e($a['name'])?></h3><small>Agente</small></div><?=wb_badge(!empty($a['enabled'])?'enabled':'disabled')?></div><?php endforeach;else:wb_empty($mirror?'Equipe ainda vazia':'Equipe indisponível',$mirror?'Os agentes cadastrados aparecerão aqui.':'Aguarde o compartilhamento da Central.','team');endif?></section></div>
<section class="wb-panel"><header><h2>Sistema</h2><small>Recursos locais confirmados pela Central</small></header><div class="wb-system"><div><span>CPU</span><strong>—</strong><span class="wb-metric-unavailable" role="img" aria-label="Medida não compartilhada"></span></div><div><span>RAM</span><strong>—</strong><span class="wb-metric-unavailable" role="img" aria-label="Medida não compartilhada"></span></div><div><span>Provedor / Modelo</span><strong>Somente na Central local</strong></div></div></section>
<section class="wb-panel"><h2>Proteção por tarefa</h2><p>O trabalho é executado dentro da autonomia configurada na Central. Ações fora desse escopo aguardam autorização.</p></section>
<?php elseif($wbView==='tasks'):
 $detailId=is_string($_GET['task']??null)?$_GET['task']:'';$detail=null;
 if($detailId!=='')foreach($missions as $item)if(hash_equals((string)$item['id'],$detailId)){$detail=$item;break;}
 if($detailId!==''&&!$detail):?><section class="wb-panel"><?php wb_empty('Tarefa indisponível','Selecione uma tarefa compartilhada pelo computador atual.');?><a class="wb-button" href="<?=e(wb_url('tasks',$wbId,$wbMobile))?>"><?=wb_icon('back')?>Voltar</a></section>
 <?php elseif($detail):$taskTab=$_GET['task_tab']??'equipe';$detailCounts=$detail['receipt']['counts']??[];$detailFiles=wb_count_value($detail['receipt']??[],'artifacts_total');$detailTabs=['equipe'=>['Equipe','team',count($detail['team']??[])],'acoes'=>['Ações','terminal',null],'atividade'=>['Atividade','activity',null],'arquivos'=>['Arquivos','file',$detailFiles],'contexto'=>['Contexto','layers',null]];if(!is_string($taskTab)||!isset($detailTabs[$taskTab]))$taskTab='equipe';?>
 <nav class="wb-tabs" aria-label="Detalhes da tarefa"><?php foreach($detailTabs as $key=>[$label,$glyph,$tabCount]):?><a href="<?=e(wb_url('tasks',$wbId,$wbMobile,'&task='.$detail['id'].'&task_tab='.$key))?>" <?=$taskTab===$key?'aria-current="page" class="active"':''?>><?=wb_icon($glyph)?><?=e($label)?><?php if($tabCount!==null):?><span class="wb-tab-count" aria-label="<?=e($tabCount)?> itens compartilhados"><?=e($tabCount)?></span><?php endif?></a><?php endforeach?></nav>
 <div class="wb-intro"><a class="wb-button" href="<?=e(wb_url('tasks',$wbId,$wbMobile))?>"><?=wb_icon('back')?>Tarefas</a><div class="wb-actions" role="toolbar" aria-label="Ações da tarefa"><?php wb_controls($detail,$mirror,$wbId,'mission',$wbMobile);?></div></div>
 <section class="wb-panel"><header><small>TAREFA · <?=e(wb_date($detail['created_at']??null))?></small><h2><?=e($detail['title'])?></h2><div><?=wb_badge($detail['status'])?></div></header>
 <?php if(in_array($detail['status'],['falhou','interrompida','cancelada'],true)):?><div class="wb-warning" role="alert"><strong><?=e(['falhou'=>'A tarefa não foi concluída.','interrompida'=>'A execução foi interrompida.','cancelada'=>'A tarefa foi cancelada.'][$detail['status']])?></strong><p><?=$detail['status']==='cancelada'?'Ações executadas antes do cancelamento não são desfeitas.':'Detalhes do erro não compartilhados; consulte a atividade na Central antes de repetir.'?></p></div><?php elseif($detail['status']==='aguardando_acoes'):?><p class="wb-warning" role="status">Há ações aguardando revisão. Revise na Central local; não é necessário iniciar outra execução.</p><?php endif?>
 <?php if(!empty($detail['receipt']['delivery_incomplete'])):?><p class="wb-warning" role="alert">A entrega registrada está incompleta. Confira os arquivos e a atividade na Central.</p><?php endif?>
 <div class="wb-grid-2"><div><h3>Objetivo</h3><p>Instrução não compartilhada. Consulte a Central local.</p></div><div><h3>Produção</h3><small>Dados confirmados no recibo, quando disponíveis.</small><div class="wb-mini-grid"><?php $agentDone=wb_count_value($detailCounts,'agents_done');$agentTotal=wb_count_value($detailCounts,'agents_total');foreach([['Agentes concluídos',$agentDone!==null&&$agentTotal!==null?$agentDone.'/'.$agentTotal:'—'],['Ações pendentes',wb_count_value($detailCounts,'pendente')??'—'],['Arquivos validados',$detailFiles??'—']] as [$label,$value]):?><div><strong><?=e($value)?></strong><small><?=e($label)?></small></div><?php endforeach?></div></div></div></section>
 <section class="wb-panel"><?php if($taskTab==='equipe'):?><header><h2>Equipe desta tarefa</h2><small>Especialistas convocados pelo gerente</small></header><?php foreach(($detail['team']??[]) as $agent):?><div class="wb-listrow"><div class="wb-stat-icon"><?=wb_icon('robot')?></div><div class="wb-grow"><?=e($agent['name'])?></div><?=wb_badge((string)$agent['status'])?></div><?php endforeach;if(empty($detail['team']))wb_empty('Nenhum agente convocado','Nenhum especialista informado pela Central.','team');?>
 <?php elseif($taskTab==='arquivos'):?><?php wb_evidence($detail);if(empty($detail['receipt']))wb_empty('Comprovantes indisponíveis','Nenhum comprovante sincronizado. Os arquivos permanecem no computador.');?>
 <?php elseif($taskTab==='atividade'):?><header><h2>Atividade</h2></header><p>Última atualização: <?=e(wb_date($detail['updated_at']??null))?></p><p>Eventos detalhados permanecem na Central local.</p>
 <?php else:?><h2><?=e($detailTabs[$taskTab][0])?></h2><?php if($taskTab==='acoes'&&wb_count_value($detailCounts,'pendente')!==null):?><p><?=e($detailCounts['pendente'])?> ações pendentes informadas pelo recibo.</p><?php endif?><p><?=$taskTab==='acoes'?'A lista e a aprovação das ações estão disponíveis somente na Central local.':'Os dados de contexto aprovado não são compartilhados com o portal.'?></p><?php endif?></section>
 <?php else:?>
<div class="wb-intro"><p>Organize os trabalhos e acompanhe as equipes em tempo real.</p><button type="button" class="wb-button primary" data-wb-new aria-expanded="false"><?=wb_icon('plus')?>Nova tarefa</button></div>
<div class="wb-new" data-wb-new-pane hidden><?php wb_compose($wbDevice,$wbId,$wbMobile,'tasks',$mirror);?></div>
<div class="wb-toolbar"><label class="wb-search"><?=wb_icon('search')?><input type="search" aria-label="Buscar tarefa" placeholder="Buscar por título" data-wb-search></label><select aria-label="Filtrar tarefas" data-wb-filter><option value="">Todos os estados</option><option value="active">Em execução</option><option value="pausada">Pausadas</option><option value="aguardando_acoes">Aguardando ações</option><option value="concluida">Concluídas</option><option value="falhou">Falhas</option><option value="interrompida">Interrompidas</option><option value="cancelada">Canceladas</option><option value="rascunho">Rascunhos</option></select><button class="wb-button" type="button" data-wb-clear hidden><?=wb_icon('close')?>Limpar filtros</button></div>
<div data-wb-live="mission-scope"><?php wb_scope_notice($mirror,'missions',count($missions));?></div><div class="wb-cardgrid" data-wb-list data-wb-live="cards"><?php foreach($missions as $item):?><article class="wb-card" data-wb-row data-id="<?=e($item['id'])?>" data-state="<?=e($item['status'])?>" data-title="<?=e($item['title'])?>"><div class="wb-cardtitle"><div class="wb-stat-icon"><?=wb_icon('missions')?></div><div><h3><?=e($item['title'])?></h3><?=wb_badge($item['status'])?></div></div><div class="wb-details"><span>Pasta</span><span>Somente local</span></div><div class="wb-details"><span>Atualizada</span><span><?=e(wb_date(($item['updated_at']??null)?:($item['created_at']??null)))?></span></div><div class="wb-bottomline"><small><?=e(wb_date($item['created_at']??null))?></small><a class="wb-button" href="<?=e(wb_url('tasks',$wbId,$wbMobile,'&task='.$item['id']))?>"><?=wb_icon('arrow')?>Abrir</a></div></article><?php endforeach?></div>
<div data-wb-live="task-empty"><?php if(!$missions):?><section class="wb-panel"><?php wb_empty('Nenhuma tarefa encontrada',$mirror?'Crie uma nova tarefa ou remova os filtros.':'Aguarde o compartilhamento das tarefas locais.');?></section><?php else:?><section class="wb-panel" data-wb-filter-empty hidden><?php wb_empty('Nenhuma tarefa encontrada','Altere os filtros para encontrar outras tarefas.');?></section><?php endif?></div>
<?php endif;endif?>
<?php if($wbView==='fila'):$tab=($_GET['tab']??'')==='modelos'?'modelos':'fila';?>
<nav class="wb-tabs" aria-label="Seções da fila de trabalho"><?php foreach(['fila'=>['Fila','activity'],'modelos'=>['Modelos','layers']] as $key=>[$label,$glyph]):?><a href="<?=e(wb_url('fila',$wbId,$wbMobile,'&tab='.$key))?>" <?=$tab===$key?'aria-current="page" class="active"':''?>><?=wb_icon($glyph)?><?=e($label)?></a><?php endforeach?></nav>
<?php if($tab==='fila'):?><div class="wb-workflow-content"><div class="wb-queue-metrics" data-wb-live="queue-metrics"><?php foreach([
 ['Na fila',wb_count_value($counts,'queued')??'—','Aguardando execução'],
 ['Em andamento',wb_count_value($counts,'running')??'—','Uma execução por vez'],
 ['Requer atenção',wb_state_total($mirror,'queue',['review','failed','blocked','interrupted'],'review'),'Confira evidências'],
 ['Concluídas',wb_state_total($mirror,'queue',['success']),'Sucesso confirmado']
 ] as [$label,$value,$sub]):?><article class="wb-panel"><small><?=e($label)?></small><strong><?=e($value)?></strong><small><?=e($sub)?></small></article><?php endforeach?></div><?php wb_queue_policy($mirror,$u,$wbDevice);?><div class="wb-queue-grid"><?php wb_compose($wbDevice,$wbId,$wbMobile,'fila',$mirror);?><section class="wb-panel wb-queue-list"><div class="wb-toolbar"><input type="search" data-wb-search placeholder="Buscar tarefas ou fluxos" aria-label="Buscar tarefas"><select data-wb-filter aria-label="Filtrar por situação"><option value="">Todas as situações</option><option value="queued">Na fila / agendadas</option><option value="active">Em andamento</option><option value="review">Requer atenção</option><option value="terminal">Finalizadas</option></select><select data-wb-kind aria-label="Filtrar tipo"><option value="">Todos os tipos</option><option value="mission">Segundo plano</option><option value="computer">Operação visível</option></select><button class="wb-button" type="button" data-wb-clear hidden><?=wb_icon('close')?>Limpar filtros</button></div><div class="wb-queue-results" data-wb-live="queue-results"><h3><?php if($mirror):?><span data-wb-count><?=count($queue)?></span> tarefa(s)<?php else:?>Tarefas indisponíveis<?php endif?></h3><?php wb_scope_notice($mirror,'queue_total',count($queue));?><?php foreach($queue as $item):?><article class="wb-job" data-wb-row data-id="<?=e($item['id'])?>" data-state="<?=e($item['status'])?>" data-kind="<?=e($item['kind'])?>" data-title="<?=e($item['title'])?>"><header><h3><?=e($item['title'])?></h3><?=wb_badge(!empty($item['hold'])&&$item['status']==='queued'?'em_espera':$item['status'])?></header><p><?=e($item['kind']==='mission'?'Segundo plano':'Operação visível')?></p><?php if(!empty($item['not_before'])&&(int)$item['not_before']>time()):?><small>Após <?=e(wb_date($item['not_before']))?></small><?php endif?><?php if(in_array($item['status'],['review','failed','blocked','interrupted'],true)):?><p class="wb-warning">Requer atenção. Detalhes e resultado permanecem na Central local; confira os comprovantes disponíveis.</p><?php endif?><div class="wb-actions"><?php wb_controls($item,$mirror,$wbId,'queue',$wbMobile);?></div><details><summary>Progresso e evidências</summary><?php wb_evidence($item);if(empty($item['receipt'])):?><p>Nenhum comprovante sincronizado. Consulte os eventos na Central local.</p><?php endif?><p>Atualizada: <?=e(wb_date($item['updated_at']??null))?></p></details></article><?php endforeach;if(!$queue):?><p><?=$mirror?'Nenhuma tarefa sincronizada.':'Aguarde o compartilhamento da Central.'?></p><?php else:?><p data-wb-filter-empty hidden>Nenhuma tarefa corresponde aos filtros.</p><?php endif?></div></section></div></div>
<?php else:?><section class="wb-panel"><header><h2>Modelos reutilizáveis</h2><small>Criação e edição disponíveis na Central local.</small></header><?php wb_scope_notice($mirror,'templates',count($mirror['templates']??[]));foreach(($mirror['templates']??[]) as $item):?><article class="wb-job" data-id="<?=e($item['id'])?>"><header><h3><?=e($item['name'])?></h3><small><?=e((int)$item['steps'])?> etapa(s)</small></header><p>As instruções das etapas permanecem na Central local.</p><?php if(!empty($mirror['allow_control'])&&empty($mirror['stale'])&&!in_array('launch',$item['controls']??[],true)):?><small>Início indisponível pelas autorizações atuais da fila.</small><?php endif?><div class="wb-actions"><?php wb_controls($item,$mirror,$wbId,'template',$wbMobile);?></div></article><?php endforeach;if(empty($mirror['templates'])):?><p><?=$mirror?'Nenhum modelo sincronizado.':'Modelos não compartilhados.'?></p><?php endif?></section><section class="wb-panel"><h2>Execuções de fluxos</h2><?php wb_scope_notice($mirror,'workflows',count($mirror['workflows']??[]));foreach(($mirror['workflows']??[]) as $item):?><article class="wb-job" data-id="<?=e($item['id'])?>"><header><h3><?=e($item['name'])?></h3><?=wb_badge($item['status'])?></header><?php $total=wb_count_value($item,'steps');$done=wb_count_value($item,'completed');if($total!==null&&$done!==null&&$total>0&&$done<=$total):?><p><?=e($done)?>/<?=e($total)?> etapas concluídas</p><progress class="wb-flow-progress" max="<?=e($total)?>" value="<?=e($done)?>" aria-label="Etapas concluídas"><?=e($done)?>/<?=e($total)?></progress><?php endif?><small>Detalhes e erros de cada etapa não são compartilhados.</small><div class="wb-actions"><?php wb_controls($item,$mirror,$wbId,'workflow',$wbMobile);?></div></article><?php endforeach;if(empty($mirror['workflows'])):?><p><?=$mirror?'Nenhuma execução sincronizada.':'Execuções não compartilhadas.'?></p><?php endif?></section><?php endif?>
<?php endif?>
<?php if(($wbView==='tasks'&&empty($detailId))||($wbView==='fila'&&$tab==='fila')):?><div data-wb-live="receipts"><?php if($wbReceipts):?><details class="wb-panel wb-receipts" <?=$mirror?'':'open'?>><summary><strong>Envios pelo portal</strong> <small>(<?=count($wbReceipts)?> recibos)</small></summary><div class="wb-cardgrid"><?php foreach($wbReceipts as $j):?><article class="wb-card" data-job="<?=e($j['id'])?>"><div class="wb-cardtitle"><div class="wb-stat-icon"><?=wb_icon('missions')?></div><div><h3><?=e($j['objective'])?></h3><?=wb_badge(!empty($j['job_hold'])?'paused':($j['job_status']?:$j['delivery']))?></div></div><p><?=e($j['progress']?:($j['message']??''))?></p><div class="wb-bottomline"><small><?=e(wb_date($j['created']))?></small><?php task_receipt_actions($j,$wbId,$wbMobile,$wbDevice)?></div></article><?php endforeach?></div></details><?php endif?></div><?php endif?>
<?php endif?></section>
