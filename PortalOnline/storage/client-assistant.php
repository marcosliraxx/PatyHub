<?php
declare(strict_types=1);
// The web console never claims to expose the desktop's raw screen, microphone,
// local hardware metrics or internal chats. These are real remote task receipts.
if(!isset($u)||!is_array($u)||($u['role']??null)!=='client'){http_response_code(403);return;}
require_once __DIR__.'/customer-helpers.php';
require_once __DIR__.'/device-update-view.php';
$entitled=entitlement($u);
$deviceContext=$deviceContext??portal_devices_context($u,$_GET['device']??null);
$selectedDevice=$deviceContext['selected'];$selectedDeviceId=$deviceContext['id'];
$mode=($mode??'')==='mission'?'mission':'';
$hasChat=!empty($selectedDevice['allow_chat']);
$hasMission=(bool)($selectedDevice['allow_mission']??false);
$hasComputer=(bool)($selectedDevice['allow_computer']??false);
$connected=$selectedDevice&&acc_online($selectedDevice);
$paused=$selectedDevice&&device_paused($selectedDevice);
$ready=$entitled&&$connected&&!$paused&&($mode==='mission'?($hasMission||$hasComputer):($hasChat||$hasComputer));
$contentView=$contentView??'';
if($contentView===''){
    require __DIR__.'/client-history.php';
}else{$historyOn=false;$activeChat='';$chatRequest='';$chatInvalid=false;$chatCatalog=[];}
$jobs=[];
if($contentView===''&&$entitled&&$selectedDeviceId>0&&!$historyOn){
    $jobs=q('SELECT j.id,j.kind,j.objective,j.delivery,j.created,j.message,j.job_status,j.progress,j.result,j.error,j.evidence_json,j.job_hold,d.id AS device_id,d.name AS device FROM ph_device_jobs j JOIN ph_devices d ON d.id=j.device_id AND d.generation=j.generation WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND j.kind NOT IN (\'update\',\'settings\',\'control\')'.($mode==='mission'?" AND j.kind IN ('mission','computer')":'').' ORDER BY j.created DESC,j.id DESC LIMIT 50',[$u['id'],$selectedDeviceId])->fetchAll();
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
if($historyOn&&$chatRequest!==''&&!$activeChat){$headline=$chatInvalid?'Conversa indisponível':'Criando conversa';$subline=$chatInvalid?'Escolha uma conversa ou inicie outra.':'Aguarde a sincronização da Central.';}elseif($historyOn&&$chatInvalid){$headline='Conversa indisponível';$subline='Escolha uma conversa ou inicie outra.';}
$homeUrl=portal_view_url('operation',$selectedDeviceId).($historyOn&&$activeChat?'&chat='.$activeChat:'');
$missionUrl=portal_view_url('operation',$selectedDeviceId,'mission');
$planLabel='Sem plano ativo';if(!empty($u['plan_id']))try{$planRow=q('SELECT name FROM ph_plans WHERE id=?',[$u['plan_id']])->fetch();$planLabel=$planRow?(string)$planRow['name']:'Plano ativo';}catch(Throwable){$planLabel='Plano ativo';}
$selectedKind=$mode==='mission'?((($_GET['compose']??null)==='computer'&&$hasComputer)||!$hasMission?'computer':'mission'):((($_GET['compose']??null)==='computer'&&$hasComputer)?'computer':($hasChat?'chat':'computer'));
$sidebarHistory=!empty($selectedDevice['allow_history'])&&$entitled;
if(($mode==='mission'||$contentView!=='')&&$sidebarHistory)$chatCatalog=q('SELECT c.chat_id,c.title,c.updated_at,c.status,c.total FROM ph_device_chats c JOIN ph_devices d ON d.id=c.device_id AND d.generation=c.generation WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND d.allow_history=1 ORDER BY c.updated_at DESC,c.chat_id DESC',[$u['id'],$selectedDeviceId])->fetchAll();
$chatSearch=$sidebarHistory?conversation_search_term($_GET['chat_search']??null):'';
$sidebarCatalog=$chatSearch!==''?conversation_search($u,$selectedDevice,$chatSearch):$chatCatalog;
?>
<div class="neural-board <?=$contentView!==''?'neural-board-content':($mode==='mission'?'neural-board-tasks':'')?>">
<aside class="neural-sidebar" id="neural-sidebar" aria-label="Navegação e conversas">
    <div class="neural-device-picker" data-live-panel="device-selector">
      <details class="neural-picker"><summary class="neural-sidebar-computer" aria-label="<?=e($selectedDevice?'Computador selecionado: '.$selectedDevice['name']:'Selecionar computador')?>" title="<?=e($selectedDevice?$selectedDevice['name'].' · '.(acc_online($selectedDevice)?'Online':'Offline'):'Selecionar computador')?>"><?=$selectedDevice?device_identity_markup($selectedDevice):portal_icon('computer')?><span><?=e($selectedDevice?$selectedDevice['name']:'Computador')?></span><?=portal_icon('arrow')?></summary>
        <div class="neural-picker-popover"><h2>Computadores</h2>
          <form method="get" action="/" aria-label="Computador ativo"><input type="hidden" name="view" value="<?=e($contextView??'operation')?>"><?php if($mode):?><input type="hidden" name="mode" value="<?=e($mode)?>"><?php endif?><?php if(!empty($visiblePanel)):?><input type="hidden" name="panel" value="<?=e($visiblePanel)?>"><?php endif?><?php if(in_array($visiblePanel??'',['settings','trabalho','conhecimento','controle'],true)&&is_string($_GET['tab']??null)&&preg_match('/^[a-z]{1,20}$/D',$_GET['tab'])):?><input type="hidden" name="tab" value="<?=e($_GET['tab'])?>"><?php endif?>
            <?php foreach($deviceContext['devices'] as $d):?><button type="submit" class="neural-picker-option<?=((int)$d['id']===$selectedDeviceId)?' selected':''?>" name="device" value="<?=e($d['id'])?>" <?=((int)$d['id']===$selectedDeviceId)?'aria-current="true"':''?>><?=device_identity_markup($d)?><span><strong><?=e($d['name'])?></strong><small><?=acc_online($d)?'Online':'Offline'?><?=!empty($d['paused'])?' · Pausado':''?></small></span><i class="connection-dot <?=acc_online($d)?'online':'offline'?>"></i></button><?php endforeach?>
            <?php if(!$deviceContext['devices']):?><p class="neural-muted">Nenhum computador vinculado.</p><?php endif?>
          </form>
          <a class="neural-secondary-link" href="<?=e(portal_view_url('devices',$selectedDeviceId))?>"><?=portal_icon('computer')?>Computadores</a>
        </div>
      </details>
    </div>
  <a class="neural-sidebar-link neural-new-chat" title="Nova conversa" aria-label="Nova conversa" href="<?=e(portal_view_url('operation',$selectedDeviceId).(!empty($selectedDevice['allow_history'])?'&chat=new':''))?>"><?=portal_icon('plus')?><span>Nova</span></a>
  <a class="neural-sidebar-link <?=$contentView==='overview'?'active':''?>" href="<?=e(portal_view_url('operation',$selectedDeviceId,'','overview'))?>"><?=portal_icon('dashboard')?><span>Painel</span></a>
  <a class="neural-sidebar-link <?=$contentView===''&&$mode!=='mission'?'active':''?>" href="<?=e($homeUrl)?>"><?=portal_icon('chat')?><span>Paty</span></a>
  <a class="neural-sidebar-link <?=$contentView===''&&$mode==='mission'?'active':''?>" href="<?=e($missionUrl)?>"><?=portal_icon('missions')?><span>Tarefas</span></a>
  <a class="neural-sidebar-link <?=$contentView==='fila'?'active':''?>" href="<?=e(portal_view_url('operation',$selectedDeviceId,'','fila'))?>" title="Configuração da fila sincronizada"><?=portal_icon('activity')?><span>Fila</span></a>
  <section class="neural-chat-index" data-live-panel="chat-index" data-history-enabled="<?=$sidebarHistory?'1':'0'?>" data-active-chat="<?=e($activeChat)?>" aria-label="Conversas recentes"><h2>Recentes</h2>
    <?php if($sidebarHistory):?><form class="neural-history-search" method="get" action="/"><input type="hidden" name="view" value="operation"><input type="hidden" name="device" value="<?=e($selectedDeviceId)?>"><?php if($activeChat!==''):?><input type="hidden" name="chat" value="<?=e($activeChat)?>"><?php endif?><input name="chat_search" type="search" minlength="2" maxlength="120" placeholder="Buscar conversas" aria-label="Buscar conversas e mensagens" value="<?=e($chatSearch)?>"><button type="submit" aria-label="Buscar" title="Buscar"><?=portal_icon('search')?></button></form><?php endif?>
    <div class="neural-chat-index-list"><?php if($sidebarHistory&&$sidebarCatalog):foreach($sidebarCatalog as $c):?><a class="neural-chat-link <?=$activeChat===$c['chat_id']?'active':''?>" href="<?=e(portal_view_url('operation',$selectedDeviceId).'&chat='.$c['chat_id'])?>" <?=$activeChat===$c['chat_id']?'aria-current="page"':''?> title="<?=e($c['title']?:'Conversa sem título')?>"><?=e($c['title']?:'Conversa sem título')?></a><?php endforeach;elseif($chatSearch!==''):?><p class="neural-muted">Nenhuma conversa encontrada.</p><?php elseif(!$selectedDevice):?><p class="neural-muted">Selecione um computador.</p><?php elseif(empty($selectedDevice['allow_history'])):?><p class="neural-muted">Histórico não sincronizado.</p><?php else:?><p class="neural-muted">Suas conversas aparecem aqui.</p><?php endif?></div>
  </section>
  <details class="neural-profile"><summary aria-label="Menu do usuário"><?=portal_sidebar_avatar($u)?><span><strong><?=e($u['name'])?></strong><small><?=e($planLabel)?></small></span><?=portal_icon('arrow')?></summary><div class="neural-profile-menu">
    <a href="<?=e(portal_view_url('operation',$selectedDeviceId,'','account'))?>"><?=portal_icon('profile')?>Conta</a><a href="<?=e(portal_view_url('profile',$selectedDeviceId))?>"><?=portal_icon('profile')?>Perfil</a><a href="<?=e(portal_view_url('billing',$selectedDeviceId))?>"><?=portal_icon('plans')?>Plano</a><a href="<?=e(portal_view_url('support',$selectedDeviceId))?>"><?=portal_icon('support')?>Atendimento</a><?=form('logout','','Sair')?>
  </div></details>
</aside>
<header class="neural-topbar">
  <div class="neural-top-left">
  
    <button type="button" class="neural-iconbutton neural-mobile-menu" data-sidebar-toggle aria-controls="neural-sidebar" aria-expanded="true" aria-label="Recolher navegação" title="Recolher navegação"><?=portal_icon('arrow')?></button>
    <span class="neural-page-label" aria-current="page"><?=e($pageLabel)?></span>
  </div>
  <div class="neural-head-actions">
    <div class="neural-update-panel" data-live-panel="update"><?php if($selectedDevice&&entitlement($u)):?><?php render_device_update($u,$selectedDevice,update_device_status($u,$selectedDevice),'',true);?><?php else:?><a class="neural-iconbutton" href="<?=e($refreshUrl)?>" title="Atualizar página" aria-label="Atualizar página"><?=portal_icon('refresh')?></a><?php endif?></div>
    <details class="neural-settings-menu"><summary class="neural-iconbutton<?=in_array($contentView,['settings','trabalho','agentes','recursos','conhecimento','memoria','controle'],true)?' active':''?>" title="Menu de configurações" aria-label="Menu de configurações"><?=portal_icon('settings')?></summary><div class="neural-settings-popover" role="group" aria-label="Áreas de configuração">
      <?php foreach([['settings','Configurações','settings',['settings']],['trabalho','Trabalho','clients',['trabalho','agentes','recursos']],['conhecimento','Conhecimento','orders',['conhecimento','memoria']],['controle','Controle','shield',['controle']]] as [$section,$label,$icon,$matches]):$scopeUrl=$section==='settings'?$settings:portal_view_url('operation',$selectedDeviceId,'',$section);?><a href="<?=e($scopeUrl)?>" <?=in_array($contentView,$matches,true)?'aria-current="page"':''?>><?=portal_icon($icon)?><span><?=e($label)?></span></a><?php endforeach?>
    </div></details>
  </div>
</header>
<?php if($contentView!==''):require __DIR__.'/client-content.php';echo '</div>';return;endif?>
<section class="neural-chat" tabindex="0" data-live-panel="history" data-history-enabled="<?=$historyOn?'1':'0'?>" data-active-chat="<?=e($activeChat)?>" aria-label="<?=$mode==='mission'?'Histórico de tarefas':'Conversa'?>">
  <?php if($historyOn):?>
  <?php if($activeChatInfo):?><p class="neural-history-status<?=$chatCount>= (int)$activeChatInfo['total']?' sr-only':''?>"><?=e($chatCount)?> de <?=e($activeChatInfo['total'])?> mensagens sincronizadas<?php if($chatCount<(int)$activeChatInfo['total']):?> · Sincronização em andamento<?php endif?></p>
  <?php if($historyOlder):?><a class="neural-secondary-link" href="<?=e(portal_view_url('operation',$selectedDeviceId).'&chat='.$activeChat.'&before='.$chatMessages[0]['position'])?>">Mensagens anteriores</a><?php endif?>
  <?php foreach($chatMessages as $m):?><article class="neural-turn" data-chat-message="<?=e($m['id'])?>" data-chat-role="<?=e($m['role'])?>"><div class="neural-message-meta"><strong><?=$m['role']==='user'?'VOCÊ':'PATY'?></strong><?php $at=strtotime((string)$m['time'])?:0;?><time datetime="<?=e($m['time'])?>"><?=$at?e(customer_date($at)):''?></time></div><div class="neural-message <?=$m['role']==='user'?'user-message':'paty-message'?>"><p class="neural-chat-result"><?=e($m['text'])?></p></div><?php if($m['role']==='assistant'&&($m['provider']||$m['model'])):?><div class="neural-message-tools"><?=e(implode(' · ',array_filter([$m['provider'],$m['model']])))?></div><?php endif?></article><?php endforeach?>
  <?php elseif($chatRequest!==''):?><p class="neural-history-status"><?=e($headline)?></p><?php endif?>
  <?php endif?>
  <?php if(!$jobs&&!$historyOn):?><?php if($mode==='mission'):?><div class="neural-chat-empty"><p>Nenhuma tarefa registrada neste computador.</p></div><?php endif?><?php else:foreach(array_reverse($jobs) as $j):
    $delivery=(string)($j['delivery']??'');$status=$labels[$delivery]??'Estado indisponível';?>
  <article class="neural-turn" data-job="<?=e($j['id'])?>">
    <div class="neural-message-meta"><strong>VOCÊ</strong><time datetime="<?=e(gmdate('c',(int)$j['created']))?>"><?=e(customer_date((int)$j['created']))?></time></div>
    <div class="neural-message user-message"><p><?=e((string)$j['objective'])?></p><small><?=e($j['kind']==='chat'?'Conversa por texto':($j['kind']==='computer'?'Operação no computador':'Tarefa com agentes'))?></small></div>
    <div class="neural-message-meta neural-paty-meta"><strong>PATY · RETORNO</strong><span class="neural-job-status <?=in_array($delivery,['rejected','expired','cancelled'],true)?'negative':($delivery==='accepted'?'positive':'waiting')?>"><?=e($status)?></span></div>
    <div class="neural-message paty-message"><?php if(!empty($j['job_status'])):?><p class="job-state"><?=e(!empty($j['job_hold'])?'Pausada':$j['job_status'])?></p><?php endif?>
      <?php if(!empty($j['progress'])):?><p><?=e($j['progress'])?></p><?php endif?>
      <?php if(!empty($j['message'])):?><p><?=e($j['message'])?></p><?php endif?>
      <?php if($j['kind']==='chat'&&!empty($j['result'])&&empty($j['error'])):?><p class="neural-chat-result"><?=e($j['result'])?></p><?php $actionJob=$j;$actionJob['result']='';task_receipt_actions($actionJob,(int)$j['device_id'],false,$selectedDevice);elseif($j['kind']!=='chat'||!empty($j['result'])||!empty($j['error'])||$delivery==='pending'):task_receipt_actions($j,(int)$j['device_id'],false,$selectedDevice);elseif(empty($j['job_status'])&&empty($j['progress'])&&empty($j['message'])):?><p class="neural-muted">Nenhum retorno detalhado recebido.</p><?php endif?>
    </div>
  </article><?php endforeach;endif?>
</section>

<?php if($mode==='mission'):?>
<section class="neural-task-heading" data-live-panel="presence" aria-label="Estado das tarefas"><?php if($waiting):?><span role="status"><?=e($waiting)?> aguardando</span><?php endif?></section>
<?php else:?>
<section class="neural-center" data-live-panel="presence" aria-label="Estado da assistente">
  <?php $orbAppearance=portal_orb_appearance($u,$selectedDevice);?>
  <div class="neural-orb-wrap" aria-hidden="true" data-paty-look="<?=e($orbAppearance['look'])?>"><span class="neural-scan"></span><span class="neural-orb" data-state="<?=e($state)?>" data-paty-theme="<?=e($orbAppearance['theme'])?>" data-paty-look="<?=e($orbAppearance['look'])?>"><canvas class="presence-particles" width="240" height="240" aria-hidden="true"></canvas><span class="neural-orb-core"></span></span></div>
  <span class="sr-only" role="status"><?=e($headline)?></span>
</section>
<?php endif?>
<section class="neural-composer" id="nova-tarefa" data-live-panel="composer" data-history-enabled="<?=$historyOn?'1':'0'?>" aria-label="<?=$mode==='mission'?'Nova tarefa':'Mensagem'?>">
  <?php if($ready):?>
  <form method="post" class="neural-command-form"><?=csrf()?><input type="hidden" name="action" value="device_submit"><input type="hidden" name="request_id" value="<?=e(bin2hex(random_bytes(16)))?>"><input type="hidden" name="device" value="<?=e($selectedDeviceId)?>">
    <?php if($historyOn):?><input type="hidden" name="chat_id" value="<?=e($activeChat)?>"><input type="hidden" name="sync_chat" value="1"><?php endif?><label for="neural-objective" class="sr-only">Mensagem para a assistente</label><textarea name="objective" id="neural-objective" rows="2" maxlength="<?= $historyOn?24000:12000 ?>" required placeholder="Fale comigo" autocomplete="off" enterkeyhint="send"></textarea>
    <select id="neural-kind" name="kind" class="neural-mode-select" hidden aria-label="Modo de trabalho"><?php if($mode==='mission'&&$hasMission):?><option value="mission" <?=$selectedKind==='mission'?'selected':''?>>Tarefa</option><?php elseif($mode!=='mission'&&$hasChat):?><option value="chat" <?=$selectedKind==='chat'?'selected':''?>>Texto</option><?php endif?><?php if($hasComputer):?><option value="computer" <?=$selectedKind==='computer'?'selected':''?>>Piloto</option><?php endif?></select>
    <div class="neural-compose-actions">
      <?php if($mode!=='mission'):?><button class="neural-iconbutton neural-mic" type="button" data-portal-voice title="Ditar pelo microfone" aria-label="Ditar pelo microfone" <?=!$hasChat?'disabled':''?>><?=portal_icon('mic')?></button><button class="neural-iconbutton neural-unavailable" type="button" data-portal-vision title="Visão disponível na Central local" aria-label="Visão · somente local"><?=portal_icon('eye')?></button><?php endif?>
      <button class="neural-iconbutton neural-pilot <?=$selectedKind==='computer'?'active':''?>" type="button" data-remote-kind="computer" data-toggle-pilot data-default-kind="<?=$mode==='mission'?'mission':'chat'?>" title="<?=$hasComputer?'Piloto':'Piloto não autorizado neste computador'?>" aria-label="Piloto" aria-pressed="<?=$selectedKind==='computer'?'true':'false'?>" <?=$hasComputer?'':'disabled'?>><?=portal_icon('terminal')?></button>
      <button class="neural-send" type="submit" title="Enviar" aria-label="Enviar"><?=portal_icon('send')?></button>
    </div>
    <span class="sr-only">Enter envia · Shift+Enter quebra linha</span>
  </form>
  <?php else:?><div class="neural-composer-unavailable" role="status"><span><?=portal_icon('chat')?></span><div><strong><?=e($headline)?></strong><small><?=e($subline)?></small></div><a class="neural-send" href="<?=e(portal_view_url(!$entitled?'billing':'devices',$selectedDeviceId))?>"><?=portal_icon(!$entitled?'plans':'computer')?><?=$entitled?'Computadores':'Planos'?></a></div><?php endif?>
  <span class="sr-only">Não envie senhas ou chaves. A Central valida suas permissões antes de executar.</span>
</section>
</div>

<dialog class="neural-access-dialog" id="portal-feature-dialog" aria-labelledby="portal-feature-title">
 <div class="neural-feature-body"><header><h2 id="portal-feature-title">Voz</h2><button type="button" class="neural-iconbutton" data-feature-close aria-label="Fechar"><?=portal_icon('close')?></button></header>
 <p data-feature-description></p><div data-feature-voice hidden><label class="neural-voice-choice"><input type="checkbox" data-feature-speak> Ouvir próximas respostas na voz do navegador</label><label class="neural-voice-choice">Voz disponível no aparelho<select data-feature-voice-select></select></label><button type="button" class="neural-secondary-link" data-feature-listen><?=portal_icon('speaker')?>Ouvir última resposta</button><button type="button" class="neural-send" data-feature-start><?=portal_icon('mic')?>Ativar microfone</button></div><p class="neural-muted" data-feature-status aria-live="polite"></p></div>
</dialog>
<span class="neural-voice-status" data-voice-status aria-live="polite" hidden></span>
