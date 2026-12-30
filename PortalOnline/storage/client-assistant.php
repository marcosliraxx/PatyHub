<?php
declare(strict_types=1);
// The web console never claims to expose the desktop's raw screen, microphone,
// local hardware metrics or internal chats. These are real remote task receipts.
if(!isset($u)||!is_array($u)||($u['role']??null)!=='client'){http_response_code(403);return;}
require_once __DIR__.'/customer-helpers.php';
$entitled=entitlement($u);
$deviceContext=$deviceContext??portal_devices_context($u,$_GET['device']??null);
$selectedDevice=$deviceContext['selected'];$selectedDeviceId=$deviceContext['id'];
$mode=($mode??'')==='mission'?'mission':'';
$hasChat=!empty($selectedDevice['allow_chat']);
$hasMission=(bool)($selectedDevice['allow_mission']??false);
$hasComputer=(bool)($selectedDevice['allow_computer']??false);
$connected=$selectedDevice&&acc_online($selectedDevice);
$paused=$selectedDevice&&device_paused($selectedDevice);
$ready=$entitled&&$connected&&!$paused&&($hasMission||($mode!=='mission'&&($hasComputer||$hasChat)));
$jobs=[];
if($entitled&&$selectedDeviceId>0){
    $jobs=q('SELECT j.id,j.kind,j.objective,j.delivery,j.created,j.message,j.job_status,j.progress,j.result,j.error,d.id AS device_id,d.name AS device FROM ph_device_jobs j JOIN ph_devices d ON d.id=j.device_id WHERE d.user_id=? AND d.id=? AND d.revoked=0'.($mode==='mission'?" AND j.kind='mission'":'').' ORDER BY j.created DESC,j.id DESC LIMIT 50',[$u['id'],$selectedDeviceId])->fetchAll();
}
$waiting=count(array_filter($jobs,fn($j)=>in_array($j['delivery'],['pending','sent'],true)));
$accepted=count(array_filter($jobs,fn($j)=>$j['delivery']==='accepted'));
$labels=['pending'=>'Aguardando entrega','sent'=>'Enviada, aguardando confirmação','accepted'=>'Recebida pela Central','rejected'=>'Recusada','expired'=>'Sem confirmação','cancelled'=>'Cancelada'];
$state='ready';$headline='Pronta para enviar';$subline='A tarefa será entregue à Central selecionada.';
if(!$entitled){$state='offline';$headline='Ative teu plano';$subline='Consulte os planos disponíveis para liberar a Central.';}
elseif(!$selectedDevice){$state='waiting';$headline='Selecione um computador';$subline='Escolha tua instalação no cabeçalho para conversar.';}
elseif($paused){$state='paused';$headline='Acesso remoto pausado';$subline='Retome o acesso em Computadores antes de enviar.';}
elseif(!$connected){$state='offline';$headline='Computador offline';$subline='Mantenha este computador ligado e a Central aberta.';}
elseif(!$ready){$state='waiting';$headline='Modo não autorizado';$subline='Autorize o modo desejado diretamente neste computador.';}
elseif($waiting){$state='queued';$headline='Tarefas aguardando';$subline='Acompanhando as confirmações da Central.';}
$homeUrl=portal_view_url('operation',$selectedDeviceId);
$missionUrl=portal_view_url('operation',$selectedDeviceId,'mission');
?>
<div class="neural-board">
<section class="neural-chat" tabindex="0" data-live-panel="history" aria-label="<?=$mode==='mission'?'Histórico de missões':'Conversa e histórico de tarefas'?>">
  <div class="neural-panel-head"><h2><?=$mode==='mission'?'MISSÕES':'CONVERSA'?></h2><span class="neural-panel-number"><?=count($jobs)?> <span><?=count($jobs)===1?'recente':'recentes'?></span></span></div>
  <?php if(!$jobs):?><div class="neural-chat-empty">
    <span class="neural-empty-icon"><?=portal_icon('chat')?></span>
    <h3><?=$selectedDevice?'Converse com a tua Central':'Tua Central, em qualquer lugar.'?></h3>
    <p><?=$selectedDevice?'Converse por texto ou envie uma tarefa autorizada. A resposta e o andamento aparecerão aqui quando a Central os devolver.':'Vincule uma instalação em Computadores, depois escolha o aparelho que deve receber as tarefas.'?></p>
    <?php if(!$selectedDevice):?><a class="neural-secondary-link" href="<?=e(portal_view_url('devices',$selectedDeviceId))?>"><?=portal_icon('computer')?>Computadores</a><?php endif?>
  </div><?php else:foreach(array_reverse($jobs) as $j):
    $delivery=(string)($j['delivery']??'');$status=$labels[$delivery]??'Estado indisponível';?>
  <article class="neural-turn" data-job="<?=e($j['id'])?>">
    <div class="neural-message-meta"><strong>VOCÊ</strong><time datetime="<?=e(gmdate('c',(int)$j['created']))?>"><?=e(customer_date((int)$j['created']))?></time></div>
    <div class="neural-message user-message"><p><?=e((string)$j['objective'])?></p><small><?=e($j['kind']==='chat'?'Conversa por texto':($j['kind']==='computer'?'Operação no computador':'Missão com agentes'))?></small></div>
    <div class="neural-message-meta neural-paty-meta"><strong>PATY · RETORNO</strong><span class="neural-job-status <?=in_array($delivery,['rejected','expired','cancelled'],true)?'negative':($delivery==='accepted'?'positive':'waiting')?>"><?=e($status)?></span></div>
    <div class="neural-message paty-message"><?php if(!empty($j['job_status'])):?><p class="job-state"><?=e($j['job_status'])?></p><?php endif?>
      <?php if(!empty($j['progress'])):?><p><?=e($j['progress'])?></p><?php endif?>
      <?php if(!empty($j['message'])):?><p><?=e($j['message'])?></p><?php endif?>
      <?php if($j['kind']==='chat'&&!empty($j['result'])&&empty($j['error'])):?><p class="neural-chat-result"><?=e($j['result'])?></p><?php elseif(!empty($j['result'])||!empty($j['error'])):?><details class="neural-return"><summary><?=$j['error']?'Detalhes do erro':'Detalhes do resultado'?></summary><div class="neural-return-body"><?=e($j['error']?:$j['result'])?></div></details>
      <?php elseif(empty($j['job_status'])&&empty($j['progress'])&&empty($j['message'])):?><p class="neural-muted">Nenhum retorno detalhado recebido.</p><?php endif?>
      <?php if($delivery==='pending'):?><form method="post" class="neural-cancel"><?=csrf()?><input type="hidden" name="action" value="device_cancel"><input type="hidden" name="device" value="<?=e($j['device_id'])?>"><input type="hidden" name="job" value="<?=e($j['id'])?>"><button class="neural-small-button" type="submit">Cancelar envio</button></form><?php endif?>
    </div>
  </article><?php endforeach;endif?>
</section>

<section class="neural-center" data-live-panel="presence" aria-label="Estado da assistente">
  <span class="neural-eyebrow">PATY · ASSISTENTE DIGITAL</span>
  <div class="neural-orb-wrap" aria-hidden="true"><span class="neural-scan"></span><span class="neural-orb" data-state="<?=e($state)?>"><canvas class="presence-particles" aria-hidden="true"></canvas><span class="neural-orb-core"></span></span></div>
  <div class="neural-current"><h1>Paty</h1><p class="neural-presence-status" aria-live="polite"><?=e($headline)?></p><p class="neural-presence-help"><?=e($subline)?></p></div>
  <div class="neural-controls">
    <a class="neural-control <?=$mode==='mission'?'':'active'?>" href="<?=e($homeUrl)?>" <?=$mode!=='mission'?'aria-current="page"':''?>><?=portal_icon('chat')?>Conversar</a>
    <a class="neural-control <?=$mode==='mission'?'active':''?>" href="<?=e($missionUrl)?>" <?=$mode==='mission'?'aria-current="page"':''?>><?=portal_icon('tasks')?>Missões</a>
    <?php if($ready&&$mode!=='mission'&&$hasComputer):?><button class="neural-control" type="button" data-remote-kind="computer"><?=portal_icon('computer')?>Modo piloto</button><?php endif?>
  </div>
  <span class="neural-context-label"><?=$selectedDevice?e($selectedDevice['name']):'Nenhum computador selecionado'?></span>
</section>

<aside class="neural-system" data-live-panel="connections" aria-label="Sistema e atividade">
  <h2>SISTEMA <i class="neural-health <?=$connected?'online':'offline'?>" role="img" aria-label="<?=$connected?'Online':'Sem conexão'?>"></i></h2>
  <dl><dt>COMPUTADOR</dt><dd><?=$selectedDevice?e($selectedDevice['name']):'Não selecionado'?></dd>
    <dt>VERSÃO</dt><dd><?=e($selectedDevice['client_version']??'')?:'Não informada'?></dd><dt>CONEXÃO</dt><dd><?=$selectedDevice?($connected?'Online':'Offline'):'Indisponível'?></dd>
    <dt>ÚLTIMO CONTATO</dt><dd><?=$selectedDevice?e(customer_date((int)$selectedDevice['last_seen'])):'—'?></dd>
    <dt>ACESSO REMOTO</dt><dd><?=$selectedDevice?($paused?'Pausado':(device_authorized($selectedDevice)?'Autorizado':'Não autorizado')):'—'?></dd>
  </dl>
  <h2>ATIVIDADE · PERMISSÕES LOCAIS</h2>
  <div class="neural-indicators"><span class="<?=$hasChat?'enabled':''?>"><?=portal_icon('chat')?>Texto <small><?=$hasChat?'Autorizado':'Não autorizado'?></small></span><span>Voz <small>Somente local</small></span><span>Visão <small>Somente local</small></span><span class="<?=$hasMission?'enabled':''?>"><?=portal_icon('tasks')?>Missões <small><?=$hasMission?'Autorizadas':($selectedDevice?'Não autorizadas':'—')?></small></span><span class="<?=$hasComputer?'enabled':''?>"><?=portal_icon('computer')?>Piloto <small><?=$hasComputer?'Autorizado':($selectedDevice?'Não autorizado':'—')?></small></span></div>
  <h2 class="neural-activity-head">ATIVIDADE RECENTE</h2>
  <div class="neural-counts"><span><strong><?=e($waiting)?></strong>Aguardando</span><span><strong><?=e($accepted)?></strong>Recebidas</span></div>
  <div class="neural-side-actions"><a class="neural-secondary-link" href="<?=e(portal_view_url('devices',$selectedDeviceId))?>"><?=portal_icon('computer')?>Computadores</a></div>
  <p class="neural-system-note">O portal acompanha apenas tarefas e retornos autorizados. Voz, visão e funções locais permanecem na Central do computador.</p>
</aside>

<section class="neural-composer" id="nova-tarefa" data-live-panel="composer" aria-label="<?=$mode==='mission'?'Nova missão':'Nova tarefa'?>">
  <?php if($ready):?>
  <form method="post" class="neural-command-form"><?=csrf()?><input type="hidden" name="action" value="device_submit"><input type="hidden" name="request_id" value="<?=e(bin2hex(random_bytes(16)))?>"><input type="hidden" name="device" value="<?=e($selectedDeviceId)?>">
    <label for="neural-objective" class="sr-only">Mensagem para a assistente</label><textarea name="objective" id="neural-objective" rows="2" maxlength="12000" required placeholder="Converse ou peça uma ação aqui…" autocomplete="off"></textarea>
    <div class="neural-compose-actions"><span class="neural-command-target"><?=portal_icon('computer')?>Destino: <strong><?=e($selectedDevice['name'])?></strong></span><div>
    <?php if($mode==='mission'):?><input type="hidden" name="kind" value="mission"><span class="neural-mode-label">Missão</span>
    <?php else:?><label class="sr-only" for="neural-kind">Modo de trabalho</label><select id="neural-kind" name="kind"><?php if($hasChat):?><option value="chat">Texto · conversa</option><?php endif?><?php if($hasMission):?><option value="mission">Missão com agentes</option><?php endif?><?php if($hasComputer):?><option value="computer">Modo piloto · operação</option><?php endif?></select><?php endif?>
    <button class="neural-send" type="submit"><?=portal_icon('send')?>Enviar</button></div></div>
  </form>
  <?php else:?><div class="neural-composer-unavailable" role="status"><span><?=portal_icon('chat')?></span><div><strong><?=e($headline)?></strong><small><?=e($subline)?></small></div><a class="neural-send" href="<?=e(portal_view_url(!$entitled?'billing':'devices',$selectedDeviceId))?>"><?=portal_icon(!$entitled?'plans':'computer')?><?=$entitled?'Computadores':'Planos'?></a></div><?php endif?>
  <p class="neural-privacy"><?=portal_icon('shield')?> Não envie senhas ou chaves. A Central valida suas permissões antes de executar.</p>
</section>
</div>
