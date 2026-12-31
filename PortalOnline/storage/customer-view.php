<?php
declare(strict_types=1);
if(!isset($u,$view)||!is_array($u)||!in_array($view,['account','billing','downloads','devices','operation','profile','support'],true)||!function_exists('q')){http_response_code(404);return;}
if($u['role']==='owner'&&$view!=='profile'){http_response_code(403);return;}
$entitled=entitlement($u);
$plan=$u['plan_id']?q('SELECT name,description,price_cents FROM ph_plans WHERE id=?',[$u['plan_id']])->fetch():null;
$deviceContext=$deviceContext??portal_devices_context($u,$_GET['device']??null);
$devices=$deviceContext['devices'];$selectedDevice=$deviceContext['selected'];$selectedDeviceId=$deviceContext['id'];
$online=count(array_filter($devices,'acc_online'));$mode=$mode??($view==='operation'&&($_GET['mode']??null)==='mission'?'mission':'');
require_once __DIR__.'/customer-helpers.php';
require_once __DIR__.'/power-view.php';
?>
<section class="client-console">
<?php if($view==='account'):
if(!$entitled):?><section class="panel"><h2>Plano necessário</h2><p>As funções da Central estão disponíveis com um plano ativo.</p></section><?php elseif(!$selectedDevice):?>
<section class="panel"><h2>Computadores disponíveis</h2><?php if(!$devices):client_empty('Nenhum computador conectado','Instale a Central Windows e entre com tua conta para vincular o primeiro computador.');else:?><p>Selecione o computador no cabeçalho. Cada destino é independente.</p><?php foreach($devices as $d):?><div class="device-row"><?=customer_icon('computer')?><div><b><?=e($d['name'])?></b><small><?=e(customer_date((int)$d['last_seen']))?></small></div><?=device_status($d)?></div><?php endforeach;endif?></section>
<?php else:
$jobs=q("SELECT j.id,j.kind,j.objective,j.delivery,j.created FROM ph_device_jobs j JOIN ph_devices d ON d.id=j.device_id AND d.generation=j.generation WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND j.kind IN ('mission','computer') ORDER BY j.created DESC,j.id DESC LIMIT 7",[$u['id'],$selectedDeviceId])->fetchAll();
$counts=q("SELECT COUNT(*) AS total,COALESCE(SUM(j.delivery IN ('pending','sent')),0) AS waiting,COALESCE(SUM(j.delivery='accepted'),0) AS accepted FROM ph_device_jobs j JOIN ph_devices d ON d.id=j.device_id AND d.generation=j.generation WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND j.kind IN ('mission','computer')",[$u['id'],$selectedDeviceId])->fetch();?>
<section class="client-hero"><div><h2><?=e($selectedDevice['name'])?></h2><p>Estado da Central selecionada e resumo das tarefas autorizadas.</p></div><?=device_status($selectedDevice)?><?php if(device_paused($selectedDevice)):?><span class="badge pending">Acesso pausado</span><?php endif?></section>
<div class="client-kpis"><div class="client-kpi"><?=customer_icon('tasks')?><small>Tarefas remotas</small><b><?=e($counts['total']??0)?></b><span>Enviadas pelo portal</span></div><div class="client-kpi"><?=customer_icon('refresh')?><small>Aguardando</small><b><?=e($counts['waiting']??0)?></b><span>Entrega pendente</span></div><div class="client-kpi"><?=customer_icon('shield')?><small>Recebidas</small><b><?=e($counts['accepted']??0)?></b><span>Confirmação da Central</span></div><div class="client-kpi"><?=customer_icon('computer')?><small>Modo remoto</small><b><?=device_paused($selectedDevice)?'Pausado':(device_authorized($selectedDevice)?'Autorizado':'Não autorizado')?></b><span>Permissões locais</span></div></div>
<div class="client-grid"><section class="panel"><h2>Tarefas recentes</h2><?php if(!$jobs):client_empty('Nenhuma tarefa remota','Aqui aparecem as últimas tarefas da Central.','tasks');else:foreach($jobs as $j):?><div class="device-row"><?=customer_icon('tasks')?><div><b><?=e($j['objective'])?></b><small><?=e($j['kind']==='mission'?'Tarefa':'Operação')?> · <?=e(customer_date((int)$j['created']))?></small></div></div><?php endforeach;endif?></section><section class="panel"><h2>Proteção do computador</h2><p>Última comunicação: <?=e(customer_date((int)$selectedDevice['last_seen']))?></p><p class="small">A Central mantém o controle local. Tarefas remotas dependem das permissões configuradas neste computador.</p></section></div>
<?php endif?>
<?php elseif($view==='billing'): ?>
<section class="account-plan-card"><header class="account-plan-heading"><div><span class="account-plan-kicker">Plano atual</span><h2><?=e($plan['name']??'Nenhum plano contratado')?></h2></div><span class="account-plan-status <?=$entitled?'active':''?>"><?=$entitled?'Licença ativa':'Plano necessário'?></span></header><div class="account-plan-body"><strong class="account-plan-price"><?=e(money($plan&&$plan['price_cents']!==null?(string)$plan['price_cents']:null))?></strong><p><?=e($plan['description']??'Selecione uma modalidade disponível.')?></p><small>A ativação é confirmada pela administração. Nenhuma cobrança automática.</small></div></section>
<div class="client-plans"><?php foreach(plans() as $p):?><article class="panel plan"><h3><?=e($p['name'])?></h3><p><?=e($p['description'])?></p><strong class="price"><?=e(money($p['price_cents']===null?null:(string)$p['price_cents']))?></strong><?=form('request_plan','<input type="hidden" name="plan" value="'.e($p['id']).'">','Solicitar')?></article><?php endforeach?></div>
<section class="panel"><h2>Minhas solicitações</h2><?php $requests=q('SELECT r.created_at,r.status,p.name FROM ph_requests r JOIN ph_plans p ON p.id=r.plan_id WHERE r.user_id=? ORDER BY r.id DESC LIMIT 100',[$u['id']])->fetchAll();if(!$requests):client_empty('Nenhuma solicitação','Os pedidos de plano aparecerão aqui.','plans');else:?><div class="table-scroll"><table><thead><tr><th>Plano</th><th>Data</th><th>Situação</th></tr></thead><tbody><?php foreach($requests as $r):?><tr><td><?=e($r['name'])?></td><td><?=e($r['created_at'])?></td><td><?=badge($r['status'])?></td></tr><?php endforeach?></tbody></table></div><?php endif?></section>
<?php elseif(in_array($view,['devices','downloads'],true)): if(!$entitled):client_entitle();else:
unset($_SESSION['activation_code']); // Manual codes are no longer displayed in the normal flow.
$search=is_string($_GET['device_search']??null)?trim($_GET['device_search']):'';
if(strlen($search)>120||!preg_match('//u',$search))$search='';
$filterLabels=['all'=>'Todos','online'=>'Online','offline'=>'Offline','paused'=>'Pausados','authorized'=>'Acesso autorizado','unauthorized'=>'Sem acesso autorizado'];
$filter=is_string($_GET['device_filter']??null)&&isset($filterLabels[$_GET['device_filter']])?$_GET['device_filter']:'all';
$matching=count(array_filter($devices,fn($d)=>device_filter_matches($d,$search,$filter)));?>
<div class="computer-toolbar">
  <form class="computer-filter" action="/" method="get" aria-label="Pesquisar e filtrar computadores"><input type="hidden" name="view" value="devices"><?php if($selectedDeviceId):?><input type="hidden" name="device" value="<?=e($selectedDeviceId)?>"><?php endif?>
    <label class="computer-search"><?=customer_icon('search')?><span class="sr-only">Buscar computador</span><input id="device-search" type="search" name="device_search" maxlength="120" placeholder="Buscar computador..." value="<?=e($search)?>" autocomplete="off"></label>
    <label class="computer-filter-select"><span class="sr-only">Filtrar computadores</span><select id="device-filter" name="device_filter" aria-label="Filtrar computadores"><?php foreach($filterLabels as $value=>$label):?><option value="<?=e($value)?>" <?=$value===$filter?'selected':''?>><?=e($label)?></option><?php endforeach?></select></label>
    <button class="btn ghost computer-filter-submit" type="submit">Filtrar</button>
  </form>
  <a class="btn primary computer-download" href="https://github.com/marcosliraxx/PatyHub/archive/refs/heads/homologacao-3.zip" rel="noopener" title="Baixar PatyHub para Windows"><?=customer_icon('download')?>Baixar</a>
</div>
<p class="computer-help small">Windows: extraia o pacote, execute INSTALAR.vbs, entre na tua conta e escolha um apelido. Pausar o acesso remoto bloqueia novas tarefas sem desligar o computador ou interromper trabalhos já recebidos.</p>
<div class="computer-list" data-live-panel="device-cards" data-computer-list><div class="computer-list-meta"><span data-device-result-count role="status"><?=e($matching)?> de <?=count($devices)?> computadores</span><span>Última comunicação · hora de Belém</span></div>
<?php if(!$devices):?><section class="panel"><?php client_empty('Nenhum computador vinculado','Baixe e instale a Central Windows para associar o teu primeiro computador.');?></section><?php else:?>
<div class="computer-card-grid"><?php foreach($devices as $d):
$paused=device_paused($d);$authorized=device_authorized($d);$matches=device_filter_matches($d,$search,$filter);$id=(int)$d['id'];$current=$id===$selectedDeviceId;?>
<article class="computer-card <?=$current?'device-selected':''?>" data-device-card data-device-name="<?=e($d['name'])?>" data-online="<?=acc_online($d)?'1':'0'?>" data-paused="<?=$paused?'1':'0'?>" data-authorized="<?=$authorized?'1':'0'?>" <?=$matches?'':'hidden'?>>
  <div class="computer-card-head"><div class="computer-card-icon"><?=customer_icon('computer')?></div><div class="computer-card-title"><h2><?=e($d['name'])?></h2><?php if($current):?><span class="device-current">Selecionado</span><?php endif?></div><?=device_status($d)?></div>
  <div class="computer-card-info"><div><small>Última comunicação</small><strong><?=e(customer_date((int)$d['last_seen']))?></strong></div><div><small>Acesso remoto</small><span class="badge <?=$paused?'pending':($authorized?'active':'closed')?>"><?=$paused?'Pausado':($authorized?'Autorizado':'Não autorizado')?></span></div></div>

  <div class="computer-card-actions"><a class="btn primary" href="<?=e(portal_view_url('operation',$id))?>" title="Abrir Central deste computador"><?=customer_icon('chat')?>Abrir Central</a><?=device_action_form($paused?'device_resume':'device_pause',$d,$paused?'Retomar':'Pausar',$paused?'play':'pause')?></div>
  <details class="computer-manage"><summary><?=customer_icon('settings')?>Gerenciar</summary>
    <?=form('device_rename','<input type="hidden" name="device" value="'.e($id).'">'.field('Apelido','name','text',(string)$d['name'],'required maxlength="120"'),'Salvar nome')?>
    <?=form('device_revoke','<input type="hidden" name="device" value="'.e($id).'"><p class="small">Remover revoga permanentemente esta instalação. Para vincular novamente, autentique pela Central. Não interrompe tarefas já recebidas.</p><label class="check-label"><input type="checkbox" name="confirm_revoke" value="1" required> Confirmo a remoção desta instalação.</label>','Remover computador')?>
  </details>
  <?php render_device_power($u,$d,portal_view_url('devices',$id));?>
</article><?php endforeach?></div>
<div class="panel computer-empty-filter" data-empty-device-filter <?=$matching?'hidden':''?>><?php client_empty('Nenhum resultado','Altere a busca ou o filtro para encontrar outros computadores.','search');?></div><?php endif?></div><?php endif?>
<?php elseif($view==='operation'):require __DIR__.'/client-assistant.php';?>
<?php elseif($view==='profile'): if($u['role']==='owner')heading('ADMINISTRAÇÃO','Perfil','Atualize os dados e a senha da tua conta.');?>
<div class="client-grid"><div class="panel"><h2>Dados pessoais</h2><?php $photoAction=portal_view_url('profile',$selectedDeviceId);require __DIR__.'/profile-photo-view.php';?><?=form('profile' ,field('Nome','name','text',$u['name'],'required maxlength="120"').'<label>E-mail<input type="email" readonly value="'.e($u['email']).'"></label>','Salvar')?></div><div class="panel"><h2>Alterar senha</h2><?=form('change_password',field('Senha atual','current','password','','required autocomplete="current-password"').field('Nova senha','password','password','','required autocomplete="new-password"').field('Confirmar senha','confirm','password','','required autocomplete="new-password"').'<p class="small">Alterar a senha revoga as conexões de computadores por segurança.</p>','Alterar senha')?></div></div>
<?php elseif($view==='support'): ?>
<div class="client-grid"><div class="panel"><h2>Novo atendimento</h2><?=form('ticket',field('Assunto','subject','text','','required maxlength="160"').'<label>Mensagem<textarea name="message" required maxlength="5000" rows="5"></textarea></label>','Enviar')?></div>
<div class="panel"><h2>Minhas solicitações</h2><?php $tickets=q('SELECT subject,message,reply,status FROM ph_tickets WHERE user_id=? ORDER BY id DESC LIMIT 100',[$u['id']])->fetchAll();if(!$tickets):client_empty('Nenhum chamado','Tu podes abrir um chamado aqui.','support');else:foreach($tickets as $r):?><article class="ticket"><div class="row"><h3><?=e($r['subject'])?></h3><?=badge($r['status'])?></div><p><?=nl2br(e($r['message']))?></p><?php if($r['reply']):?><div class="answer"><strong>Resposta</strong><p><?=nl2br(e($r['reply']))?></p></div><?php endif?></article><?php endforeach;endif?></div></div>
<?php endif?>
</section>
