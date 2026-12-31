<?php
declare(strict_types=1);
// All authenticated clients enter this single neural console. The right-hand
// central content contains settings and account views; no second client UI.
if(!isset($u)||!is_array($u)||($u['role']??null)!=='client'){http_response_code(403);return;}
require_once __DIR__.'/customer-helpers.php';
require_once __DIR__.'/device-update-view.php';
$deviceContext=$deviceContext??portal_devices_context($u,$_GET['device']??null);
$selectedDevice=$deviceContext['selected'];$selectedDeviceId=$deviceContext['id'];
$mode=($mode??'')==='mission'?'mission':'';
$panel=is_string($_GET['panel']??null)?$_GET['panel']:'';
$panel=in_array($panel,['settings','account','overview','fila','agentes','recursos','memoria','trabalho','conhecimento','controle'],true)?$panel:'';
$drawerView=in_array($view,['billing','downloads','devices','profile','support'],true)?($view==='downloads'?'devices':$view):'';
if(!$drawerView&&$panel==='overview')$drawerView='overview';
if(!$drawerView&&in_array($panel,['settings','account','fila','agentes','recursos','memoria','trabalho','conhecimento','controle'],true))$drawerView=$panel;
$contentView=$drawerView;$contentOpen=$contentView!=='';
$drawerTitle=['settings'=>'Configurações','account'=>'Conta','overview'=>'Painel','devices'=>'Computadores','billing'=>'Plano','profile'=>'Perfil','support'=>'Atendimento','fila'=>'Fila','agentes'=>'Agentes','recursos'=>'Recursos','memoria'=>'Memória','trabalho'=>'Trabalho','conhecimento'=>'Conhecimento','controle'=>'Controle'][$drawerView]??'';
$pageLabel=$drawerTitle?:($mode==='mission'?'Tarefas':'Paty');
$chatSuffix='';if(!empty($selectedDevice['allow_history'])&&$mode!=='mission'){
    $requested=$_GET['chat']??'';$request=$_GET['request']??'';
    if(is_string($requested)&&($requested==='new'||preg_match('/^[a-f0-9]{32}$/D',$requested)))$chatSuffix='&chat='.rawurlencode($requested);
    elseif(is_string($request)&&preg_match('/^[a-f0-9]{32}$/D',$request))$chatSuffix='&request='.$request;
}
$home=portal_view_url('operation',$selectedDeviceId,$mode).$chatSuffix;
$settings=portal_view_url('operation',$selectedDeviceId,$mode,'settings').$chatSuffix;
$accountUrl=portal_view_url('operation',$selectedDeviceId,$mode,'account').$chatSuffix;
$contextView=$view==='downloads'?'devices':$view;
$visiblePanel=$contentView==='overview'?'overview':(in_array($contentView,['settings','account','fila','agentes','recursos','memoria','trabalho','conhecimento','controle'],true)?$contentView:'');
$refreshUrl=portal_view_url($contextView,$selectedDeviceId,$mode,$visiblePanel).$chatSuffix;
?>
<div class="client-shell neural-shell<?=$contentOpen?' neural-content-view':''?>" id="portal-shell" data-active-device="<?=e($selectedDeviceId)?>" data-live-settings="<?=in_array($contentView,['settings','fila','agentes','recursos','memoria','trabalho','conhecimento','controle'],true)?'1':'0'?>">
<header class="neural-topbar">
  <div class="neural-top-left">
  <a class="neural-brand" href="<?=e(portal_view_url('operation',$selectedDeviceId))?>" title="Central PatyHub"><img src="<?=e(brand_logo_url())?>" width="30" height="30" alt=""><span><b><?=e(brand_name())?></b></span></a>
    <button type="button" class="neural-iconbutton neural-mobile-menu" data-sidebar-toggle aria-controls="neural-sidebar" aria-expanded="true" aria-label="Recolher navegação" title="Recolher navegação"><?=portal_icon('arrow')?></button>
    <span class="neural-page-label" aria-current="page"><?=e($pageLabel)?></span>
  </div>
  <div class="neural-head-actions">
    <details class="neural-settings-menu"><summary class="neural-iconbutton<?=in_array($contentView,['settings','trabalho','agentes','recursos','conhecimento','memoria','controle'],true)?' active':''?>" title="Menu de configurações" aria-label="Menu de configurações"><?=portal_icon('settings')?></summary><div class="neural-settings-popover" role="group" aria-label="Áreas de configuração">
      <?php foreach([['settings','Configurações','settings',['settings']],['trabalho','Trabalho','clients',['trabalho','agentes','recursos']],['conhecimento','Conhecimento','orders',['conhecimento','memoria']],['controle','Controle','shield',['controle']]] as [$section,$label,$icon,$matches]):$scopeUrl=$section==='settings'?$settings:portal_view_url('operation',$selectedDeviceId,'',$section);?><a href="<?=e($scopeUrl)?>" <?=in_array($contentView,$matches,true)?'aria-current="page"':''?>><?=portal_icon($icon)?><span><?=e($label)?></span></a><?php endforeach?>
    </div></details>
    <div class="neural-update-panel" data-live-panel="update"><?php if($selectedDevice&&entitlement($u)):?><?php render_device_update($u,$selectedDevice,update_device_status($u,$selectedDevice),'',true);?><?php else:?><a class="neural-iconbutton" href="<?=e($refreshUrl)?>" title="Atualizar página" aria-label="Atualizar página"><?=portal_icon('refresh')?></a><?php endif?></div>
  </div>
</header>
<main class="neural-main">
<?php if(($error??'')!==''):?><div class="alert error neural-alert" role="alert"><?=e($error)?></div><?php endif?>
<?php if(($flash??'')!==''):?><div class="alert success neural-alert" role="status"><?=e($flash)?></div><?php endif?>
<?php try{require __DIR__.'/client-assistant.php';}catch(Throwable){?><section class="neural-problem" role="alert"><strong>Não foi possível carregar a Central agora.</strong><p>Tente atualizar ou selecione outro computador da tua conta.</p><a class="neural-secondary-link" href="<?=e($refreshUrl)?>"><?=portal_icon('refresh')?>Atualizar</a></section><?php }?>
</main>
<footer class="neural-footer"><span data-live-panel="device-version"><?=e(brand_name())?> · <?=!empty($selectedDevice['client_version'])?'v'.e(ltrim($selectedDevice['client_version'],'v')):'Central online'?></span><span class="neural-footer-end"><span data-live-panel="remote-grant" class="neural-remote-grant <?=($selectedDevice&&device_authorized($selectedDevice))?'enabled':''?>" role="img" aria-label="<?=e($selectedDevice?(device_paused($selectedDevice)?'Acesso remoto pausado':(device_authorized($selectedDevice)?'Acesso remoto autorizado':'Acesso remoto não autorizado')):'Nenhum computador selecionado')?>" title="<?=e($selectedDevice?(device_paused($selectedDevice)?'Acesso remoto pausado':(device_authorized($selectedDevice)?'Acesso remoto autorizado':'Acesso remoto não autorizado')):'Nenhum computador selecionado')?>"><?=portal_icon('shield')?></span><time class="neural-clock" data-neural-clock title="Hora de Belém" aria-label="Hora de Belém"><?=e((new DateTimeImmutable('now',new DateTimeZone('America/Belem')))->format('H:i'))?></time><span class="neural-live-status" data-live-status role="status">Sincronizando…</span><span data-live-panel="connection"><span class="connection-dot <?=$selectedDevice?(acc_online($selectedDevice)?'online':'offline'):'unselected'?>" role="img" aria-label="<?=$selectedDevice?(acc_online($selectedDevice)?'Computador online':'Computador offline').(!empty($selectedDevice['paused'])?' · acesso remoto pausado':''):'Nenhum computador selecionado'?>" title="<?=$selectedDevice?(acc_online($selectedDevice)?'Computador online':'Computador offline').(!empty($selectedDevice['paused'])?' · acesso remoto pausado':''):'Nenhum computador selecionado'?>"></span></span></span></footer>

</div>
