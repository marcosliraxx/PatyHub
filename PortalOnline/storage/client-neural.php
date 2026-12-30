<?php
declare(strict_types=1);
// All authenticated clients enter this single neural console. The right-hand
// drawer contains account/management views; there is no second client UI.
if(!isset($u)||!is_array($u)||($u['role']??null)!=='client'){http_response_code(403);return;}
require_once __DIR__.'/customer-helpers.php';
$deviceContext=$deviceContext??portal_devices_context($u,$_GET['device']??null);
$selectedDevice=$deviceContext['selected'];$selectedDeviceId=$deviceContext['id'];
$mode=($mode??'')==='mission'?'mission':'';
$panel=is_string($_GET['panel']??null)?$_GET['panel']:'';
$panel=in_array($panel,['settings','account','overview'],true)?$panel:'';
$drawerView=in_array($view,['billing','downloads','devices','profile','support'],true)?($view==='downloads'?'devices':$view):'';
if(!$drawerView&&$panel==='overview')$drawerView='overview';
if(!$drawerView&&in_array($panel,['settings','account'],true))$drawerView=$panel;
$drawerOpen=$drawerView!=='';
$drawerTitle=['settings'=>'Configurações','account'=>'Minha conta','overview'=>'Visão geral','devices'=>'Computadores','billing'=>'Planos','profile'=>'Perfil','support'=>'Atendimento'][$drawerView]??'';
$chatSuffix='';if(!empty($selectedDevice['allow_history'])&&$mode!=='mission'){
    $requested=$_GET['chat']??'';$request=$_GET['request']??'';
    if(is_string($requested)&&($requested==='new'||preg_match('/^[a-f0-9]{32}$/D',$requested)))$chatSuffix='&chat='.rawurlencode($requested);
    elseif(is_string($request)&&preg_match('/^[a-f0-9]{32}$/D',$request))$chatSuffix='&request='.$request;
}
$home=portal_view_url('operation',$selectedDeviceId,$mode).$chatSuffix;
$settings=portal_view_url('operation',$selectedDeviceId,$mode,'settings').$chatSuffix;
$accountUrl=portal_view_url('operation',$selectedDeviceId,$mode,'account').$chatSuffix;
$contextView=$view==='downloads'?'devices':$view;
$visiblePanel=$drawerView==='overview'?'overview':(in_array($drawerView,['settings','account'],true)?$drawerView:'');
$refreshUrl=portal_view_url($contextView,$selectedDeviceId,$mode,$visiblePanel).$chatSuffix;
?>
<div class="client-shell neural-shell<?=$drawerOpen?' drawer-open':''?>" id="portal-shell" data-active-device="<?=e($selectedDeviceId)?>">
<header class="neural-topbar" <?=$drawerOpen?'inert':''?>>
  <a class="neural-brand" href="<?=e(portal_view_url('operation',$selectedDeviceId))?>" title="Central PatyHub"><img src="<?=e(brand_logo_url())?>" width="36" height="36" alt=""><span><b><?=e(brand_name())?></b><small>CENTRAL ONLINE</small></span></a>
  <form method="get" action="/" class="computer-selector neural-selector" aria-label="Computador ativo" data-live-panel="device-selector">
    <input type="hidden" name="view" value="<?=e($contextView)?>"><?php if($mode):?><input type="hidden" name="mode" value="<?=e($mode)?>"><?php endif?><?php if($visiblePanel):?><input type="hidden" name="panel" value="<?=e($visiblePanel)?>"><?php endif?>
    <label for="active-computer"><?=portal_icon('computer')?><span class="sr-only">Computador selecionado</span></label><select id="active-computer" name="device" aria-label="Selecionar computador" <?=!$deviceContext['devices']?'disabled':''?>><option value="">— Selecionar computador —</option><?php foreach($deviceContext['devices'] as $d):?><option value="<?=e($d['id'])?>" <?=((int)$d['id']===$selectedDeviceId)?'selected':''?>><?=e($d['name'])?> · <?=acc_online($d)?'Online':'Offline'?><?=!empty($d['paused'])?' · Pausado':''?></option><?php endforeach?></select>
    <button class="btn ghost select-computer-submit" type="submit">Selecionar</button>
  </form>
  <div class="neural-head-actions">
    <a class="neural-iconbutton" href="<?=e($settings)?>" title="Configurações e ferramentas" aria-label="Configurações e ferramentas"><?=portal_icon('settings')?></a>
    
    <a class="neural-iconbutton" href="<?=e($refreshUrl)?>" title="Atualizar" aria-label="Atualizar"><?=portal_icon('refresh')?></a>
    <?php if(entitlement($u)):?><a class="neural-iconbutton" href="<?=e(portal_view_url('operation',$selectedDeviceId,!empty($selectedDevice['allow_history'])?'':'mission').(!empty($selectedDevice['allow_history'])?'&chat=new':''))?>#nova-tarefa" title="<?=!empty($selectedDevice['allow_history'])?'Nova conversa':'Nova missão'?>" aria-label="<?=!empty($selectedDevice['allow_history'])?'Nova conversa':'Nova missão'?>"><?=portal_icon('plus')?></a><?php endif?>
    <a class="neural-user-button" href="<?=e($accountUrl)?>" aria-label="Menu do usuário" title="Menu do usuário"><?=avatar_markup($u,'header-avatar')?></a>
  </div>
</header>
<main class="neural-main" <?=$drawerOpen?'inert':''?>>
<?php if(!$drawerOpen&&($error??'')!==''):?><div class="alert error neural-alert" role="alert"><?=e($error)?></div><?php endif?>
<?php if(!$drawerOpen&&($flash??'')!==''):?><div class="alert success neural-alert" role="status"><?=e($flash)?></div><?php endif?>
<?php try{require __DIR__.'/client-assistant.php';}catch(Throwable){?><section class="neural-problem" role="alert"><strong>Não foi possível carregar a Central agora.</strong><p>Tente atualizar ou selecione outro computador da tua conta.</p><a class="neural-secondary-link" href="<?=e($refreshUrl)?>"><?=portal_icon('refresh')?>Atualizar</a></section><?php }?>
</main>
<footer class="neural-footer" <?=$drawerOpen?'inert':''?>><span data-live-panel="device-version"><?=e(brand_name())?> · <?=!empty($selectedDevice['client_version'])?'v'.e(ltrim($selectedDevice['client_version'],'v')):'Central online'?></span><span class="neural-footer-end"><time class="neural-clock" data-neural-clock title="Hora de Belém" aria-label="Hora de Belém"><?=e((new DateTimeImmutable('now',new DateTimeZone('America/Belem')))->format('H:i'))?></time><span class="neural-live-status" data-live-status role="status">Acompanhamento automático a cada 8 segundos.</span><span data-live-panel="connection"><span class="connection-dot <?=$selectedDevice?(acc_online($selectedDevice)?'online':'offline'):'unselected'?>" role="img" aria-label="<?=$selectedDevice?(acc_online($selectedDevice)?'Computador online':'Computador offline').(!empty($selectedDevice['paused'])?' · acesso remoto pausado':''):'Nenhum computador selecionado'?>" title="<?=$selectedDevice?(acc_online($selectedDevice)?'Computador online':'Computador offline').(!empty($selectedDevice['paused'])?' · acesso remoto pausado':''):'Nenhum computador selecionado'?>"></span></span></span></footer>

<?php if($drawerOpen):?><a class="neural-drawer-backdrop" href="<?=e($home)?>" tabindex="-1" aria-hidden="true"></a>
<section class="neural-drawer" role="dialog" aria-modal="true" aria-labelledby="neural-drawer-title" tabindex="-1">
  <header class="neural-drawer-head"><a class="neural-iconbutton" href="<?=e($settings)?>" title="Todas as configurações" aria-label="Todas as configurações"><?=portal_icon('menu')?></a><div><small>PATY · PAINEL LATERAL</small><h2 id="neural-drawer-title"><?=e($drawerTitle)?></h2></div><a class="neural-iconbutton" data-drawer-close href="<?=e($home)?>" title="Fechar painel" aria-label="Fechar painel"><?=portal_icon('close')?></a></header>
  <div class="neural-drawer-content" tabindex="-1">
    <?php if(($error??'')!==''):?><div class="alert error neural-alert" role="alert"><?=e($error)?></div><?php endif?>
    <?php if(($flash??'')!==''):?><div class="alert success neural-alert" role="status"><?=e($flash)?></div><?php endif?>
    <?php if(in_array($drawerView,['settings','account'],true)):?>
      <div class="neural-drawer-menu">
        <section class="neural-drawer-account"><?=avatar_markup($u,'header-avatar')?><div><strong><?=e($u['name'])?></strong><small><?=e($u['email'])?></small></div><span class="badge <?=$selectedDevice&&acc_online($selectedDevice)?'active':'closed'?>"><?=$selectedDevice&&acc_online($selectedDevice)?'PC online':'Central web'?></span></section>
        <section class="neural-drawer-section"><h3>CENTRAL</h3><div class="neural-drawer-grid">
        <?php foreach([['operation','Conversar','chat','', ''],['operation','Missões','tasks','mission',''],['account','Visão geral','dashboard','','overview'],['devices','Computadores','computer','','']] as [$route,$label,$icon,$m,$p]):?><a class="neural-drawer-tile" href="<?=e(portal_view_url($route,$selectedDeviceId,$m,$p))?>"><?=portal_icon($icon)?><strong><?=e($label)?></strong><?=portal_icon('arrow')?></a><?php endforeach?>
        </div></section>
        <section class="neural-drawer-section"><h3>MINHA CONTA</h3><div class="neural-drawer-grid">
        <?php foreach([['billing','Planos','plans'],['downloads','Downloads','download'],['profile','Perfil','profile'],['support','Atendimento','support']] as [$route,$label,$icon]):?><a class="neural-drawer-tile" href="<?=e(portal_view_url($route,$selectedDeviceId))?>"><?=portal_icon($icon)?><strong><?=e($label)?></strong><?=portal_icon('arrow')?></a><?php endforeach?>
        </div><?=form('logout','','Sair da conta')?></section>
        <section class="neural-drawer-section"><h3>CONFIGURAÇÕES DO COMPUTADOR</h3><?php if($selectedDevice):?><a class="neural-drawer-tile" href="/device-settings.php?device=<?=e($selectedDeviceId)?>"><?=portal_icon('settings')?><strong>Configurar Central</strong><?=portal_icon('arrow')?></a><?php else:?><p>Selecione um computador no topo.</p><?php endif?></section><section class="neural-drawer-section"><h3>CONTROLE LOCAL</h3><p>O acesso online recebe tarefas e retorna resultados limitados. Autorizações, voz, visão e ferramentas locais são configuradas e usadas diretamente no computador.</p><a class="neural-secondary-link" href="/?view=privacy"><?=portal_icon('shield')?>Privacidade e segurança</a></section>
      </div>
    <?php else:
      // Render the canonical customer views in the neural drawer, including
      // their actual POST forms, CSRF, and existing tenancy controls.
      $oldView=$view;$view=$drawerView==='overview'?'account':$drawerView;
      try{require __DIR__.'/customer-view.php';}catch(Throwable){echo '<div class="alert error" role="alert">Não foi possível carregar esta opção agora. Tente novamente.</div>';}
      $view=$oldView;
    endif?>
  </div>
</section><?php endif?>
</div>
