<?php
declare(strict_types=1);
// Existing paired relay remains at the exact device API endpoint.
if(isset($_GET['api'])){require __DIR__.'/relay.php';exit;}
require dirname(__DIR__).'/storage/portal.php';
require dirname(__DIR__).'/storage/account-devices.php';
require dirname(__DIR__).'/storage/device-auth.php';
require dirname(__DIR__).'/storage/avatar.php';
require dirname(__DIR__).'/storage/branding.php';require_once dirname(__DIR__).'/storage/mobile-shell.php';
portal_headers();
if(isset($_GET['branding']))brand_meta();
if(isset($_GET['manifest']))brand_manifest();
if(isset($_GET['brand']))brand_asset($_GET['brand']);
if(isset($_GET['account_api']))account_api();
if(isset($_GET['device_authorization']))native_auth_start_http();
if(isset($_GET['device_token']))native_auth_token_http();
portal_session();
if(($_GET['view']??null)==='native_authorize')native_auth_page();
if(isset($_GET['avatar']))avatar_stream();
$view=is_string($_GET['view']??null)?$_GET['view']:'home';
$allowed=['home','solutions','resources','plans','login','register','setup','account','billing','downloads','devices','operation','profile','support','admin','admin_plans','admin_clients','admin_orders','admin_support','admin_branding','mobile','privacy'];
if(!in_array($view,$allowed,true))$view='home';
$error='';$u=null;
try{
  $u=user();
  // Only presentation changes: native authorization, API and owner admin stay in their original routes.
  $nativePending=is_string($_SESSION['native_device_request']??null)&&preg_match('/^[a-f0-9]{32}$/D',$_SESSION['native_device_request']);
  if(!$nativePending&&($_GET['desktop']??null)==='1')$_SESSION['presentation']='desktop';
  $mobileUi=!$nativePending&&mobile_request();
  if(($_SERVER['REQUEST_METHOD']??'')==='POST'&&!$nativePending){
    $loginAction=$_POST['action']??null;
    if(in_array($loginAction,['login','register'],true)){
      $desktopExplicit=($_GET['desktop']??null)==='1'||($_SESSION['presentation']??null)==='desktop';
      if($mobileUi||$desktopExplicit)header_register_callback(static function()use($mobileUi,$desktopExplicit){foreach(headers_list() as $h)if(strcasecmp($h,'Location: /?view=account')===0){header('Location: '.($desktopExplicit?'/?view=account&desktop=1':'/mobile/?open=1'),true,303);break;}});
    }
  }
  if(($_SERVER['REQUEST_METHOD']??'GET')==='GET'&&$mobileUi){
    if(!$u&&in_array($view,['login','register'],true)){header('Location: /mobile/'.($view==='register'?'?register=1':''),true,303);exit;}
    if($u&&($u['role']??null)==='client'&&in_array($view,['account','operation','billing','downloads','devices','profile','support','mobile'],true)){
      $candidate=filter_var($_GET['device']??'',FILTER_VALIDATE_INT,['options'=>['min_range'=>1]]);$target=$candidate?(int)$candidate:0;
      $panel=$_GET['panel']??'';$tab=$_GET['tab']??'';
      if($view==='operation'&&$panel==='overview')$dest=mobile_route('dashboard',$target);
      elseif($view==='operation'&&$panel==='account')$dest=mobile_route('account',$target);
      elseif($view==='operation'&&in_array($panel,['trabalho','conhecimento','controle'],true))$dest=$target?('/device-settings.php?device='.$target.'&from=mobile&group='.$panel):mobile_route('settings');
      elseif($view==='operation'&&$panel==='fila')$dest=mobile_route('fila',$target);
      elseif($view==='operation'&&in_array($panel,['agentes','recursos','memoria'],true))$dest=$target?('/device-settings.php?device='.$target.'&from=mobile&tab='.$panel):mobile_route('settings');
      elseif($view==='operation'&&$panel==='settings')$dest=$target?('/device-settings.php?device='.$target.'&from=mobile'.(is_string($tab)&&preg_match('/^[a-z]{1,20}$/D',$tab)?'&tab='.$tab:'')):mobile_route('settings');
      elseif($view==='operation'&&($_GET['mode']??null)==='mission')$dest=mobile_route('tasks',$target);
      elseif($view==='operation'&&$target){$dest=mobile_conversation($target);$chat=$_GET['chat']??'';if(is_string($chat)&&($chat==='new'||preg_match('/^[a-f0-9]{32}$/D',$chat)))$dest.='&chat='.rawurlencode($chat);}
      elseif(in_array($view,['account','mobile','operation'],true))$dest=mobile_conversation($target);
      else $dest=mobile_route(in_array($view,['downloads','devices'],true)?'computers':$view,$target);
      header('Location: '.$dest,true,303);exit;
    }
  }
  if(($_SERVER['REQUEST_METHOD']??'')==='POST'){$action=is_string($_POST['action']??null)?$_POST['action']:'';if(in_array($action,['avatar_upload','avatar_remove'],true))avatar_action($action);if(in_array($action,['brand_name','brand_logo','brand_reset'],true))brand_save($action);process($action);}
  if($view==='mobile'){must_user();go($u['role']==='owner'?'admin':'operation');}
  if(in_array($view,['account','billing','downloads','devices','operation','profile','support'],true))$u=must_user();
  if($u&&$u['role']==='owner'&&in_array($view,['account','billing','downloads','devices','operation','support'],true))go('admin');
  if($view==='downloads'&&$u&&$u['role']==='client'){
      // One canonical Computers page; retain a valid selected device only.
      $view='devices';$ctx=portal_devices_context($u,$_GET['device']??null);
      header('Location: '.portal_view_url('devices',$ctx['id']),true,303);exit;
  }
  if(str_starts_with($view,'admin'))$u=must_owner();
  if($view==='setup'&&cfg())go('login');
}catch(DomainException $x){$error=$x->getMessage();}
catch(Throwable $x){$error='Não foi possível concluir agora. Confira a configuração da plataforma.';}
if(str_starts_with($view,'admin')&&(!$u||$u['role']!=='owner')){http_response_code(403);exit('Acesso restrito à administração.');}
if(in_array($view,['account','billing','downloads','devices','operation','profile','support'],true)&&!$u)go('login');
if($u&&$u['role']==='owner'&&in_array($view,['account','billing','downloads','devices','operation','support'],true))go('admin');
$flash=$_SESSION['notice']??'';unset($_SESSION['notice']);
function field(string $label,string $name,string $type='text',string $val='',string $extra=''): string {
 return '<label>'.e($label).'<input name="'.e($name).'" type="'.e($type).'" value="'.e($val).'" '.$extra.'></label>';
}
function form(string $action,string $contents,string $label): string {
 return '<form method="post">'.csrf().'<input type="hidden" name="action" value="'.e($action).'">'.$contents.'<button class="btn primary" type="submit">'.e($label).'</button></form>';
}
function heading(string $k,string $title,string $desc=''): void {echo '<div class="pagehead"><p class="eyebrow">'.e($k).'</p><h1>'.e($title).'</h1><p>'.e($desc).'</p></div>';}
function badge(string $s): string {$labels=['pending'=>'Aguardando avaliação','approved'=>'Aprovado','declined'=>'Recusado','active'=>'Ativa','blocked'=>'Bloqueada','open'=>'Aberto','closed'=>'Encerrado'];return '<span class="badge '.e($s).'">'.e($labels[$s]??$s).'</span>';}
function portal_icon(string $key):string {
 $paths=['missions'=>'M3 7h18v14H3z M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2 M3 12h18 M10 12v2h4v-2','activity'=>'M3 12h4l3-8 4 16 3-8h4','dashboard'=>'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z','clients'=>'M16 21v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2 M9 3a4 4 0 1 0 0 8a4 4 0 0 0 0-8z M18 8h4 M20 6v4','plans'=>'M3 5h18v14H3z M3 10h18 M7 15h4','orders'=>'M6 4h12v16H6z M9 9h6 M9 13h6 M9 16h4','support'=>'M4 5h16v11H9l-5 4z M8 9h8 M8 12h6','computer'=>'M3 4h18v13H3z M12 17v4 M7 21h10','tasks'=>'M5 4h14v16H5z M8 8l1 1 2-2 M13 8h3 M8 13l1 1 2-2 M13 13h3','download'=>'M12 3v12 M7 10l5 5 5-5 M4 17v4h16v-4','profile'=>'M12 3a4 4 0 1 0 0 8a4 4 0 0 0 0-8z M4 21v-2a8 8 0 0 1 16 0v2','shield'=>'M12 3l8 3v5c0 5-3 8-8 10-5-2-8-5-8-10V6z M9 12l2 2 4-4','home'=>'M3 11l9-8 9 8v10h-6v-6H9v6H3z','plus'=>'M12 5v14 M5 12h14','refresh'=>'M20 11a8 8 0 1 0-3 6.2 M20 4v7h-7','chat'=>'M20 11.5a8 8 0 0 1-8 8 9.7 9.7 0 0 1-3.2-.6L4 21l1.3-4.6A8 8 0 1 1 20 11.5Z M8 11.5h.01 M12 11.5h.01 M16 11.5h.01','search'=>'M10.5 4a6.5 6.5 0 1 0 0 13a6.5 6.5 0 0 0 0-13z M15.4 15.4L21 21','pause'=>'M9 5H6v14h3z M18 5h-3v14h3z','play'=>'M7 4l14 8-14 8z','send'=>'M3 4l18 8-18 8 4-8z M7 12h14','menu'=>'M4 6h16 M4 12h16 M4 18h16','close'=>'M6 6l12 12 M18 6L6 18','arrow'=>'M9 6l6 6-6 6','mic'=>'M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0z M5 11v1a7 7 0 0 0 14 0v-1 M12 19v3 M8 22h8','eye'=>'M2 12s3-6 10-6 10 6 10 6-3 6-10 6S2 12 2 12z M12 9a3 3 0 1 0 0 6a3 3 0 0 0 0-6z','laptop'=>'M5 4h14v12H5z M2 18h20l-2 2H4z','server'=>'M4 4h16v7H4z M4 13h16v7H4z M7 7h1 M7 16h1','terminal'=>'M3 4h18v16H3z M7 8l4 4-4 4 M13 16h4','monitor'=>'M2 4h20v14H2z M9 22h6 M12 18v4','workstation'=>'M3 5h13v11H3z M7 20h6 M9.5 16v4 M18 5h3v15h-3z','stop'=>'M6 6h12v12H6z','speaker'=>'M3 9h4l5-4v14l-5-4H3z M16 8a6 6 0 0 1 0 8 M19 5a10 10 0 0 1 0 14','settings'=>'M12 3l2 3 4 1 1 4 2 1-2 2-1 4-4 1-2 2-2-2-4-1-1-4-2-2 2-1 1-4 4-1z M12 9a3 3 0 1 0 0 6a3 3 0 0 0 0-6z'];
 return '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="'.e($paths[$key]??$paths['dashboard']).'"/></svg>';
}
function portal_view_url(string $view,int $deviceId=0,string $mode='',string $panel=''):string{
 if($view==='downloads')$view='devices';
 return '/?view='.rawurlencode($view).($deviceId>0?'&device='.$deviceId:'').($view==='operation'&&$mode==='mission'?'&mode=mission':'').(in_array($view,['account','operation'],true)&&in_array($panel,['settings','account','overview','fila','agentes','recursos','memoria','trabalho','conhecimento','controle'],true)?'&panel='.$panel:'');
}
function portal_devices_context(array $u,mixed $requested):array{
 // The selector is a page-local context, never a session-global target.
 // Only devices from the authenticated client's own, active-entitlement list
 // can be selected. Invalid/foreign/revoked IDs never choose another computer.
 $devices=entitlement($u)?q('SELECT id,name,active,revoked,paused,last_seen,allow_mission,allow_computer,allow_chat,allow_history,allow_update,allow_settings,allow_task_control,task_control_revision,generation,client_version,created_at FROM ph_devices WHERE user_id=? AND revoked=0 ORDER BY id DESC',[$u['id']])->fetchAll():[];
 $id=(is_string($requested)||is_int($requested))?filter_var($requested,FILTER_VALIDATE_INT,['options'=>['min_range'=>1]]):false;
 $selected=null;foreach($devices as $d)if($id!==false&&(int)$d['id']===$id){$selected=$d;break;}
 return ['devices'=>$devices,'selected'=>$selected,'id'=>$selected?(int)$selected['id']:0];
}
function navlink(string $v,string $label,string $current,string $icon='dashboard',int $deviceId=0,string $mode='',string $currentMode=''): string{
 $active=$v===$current&&($v!=='operation'||$mode===$currentMode);
 return '<a class="side-link '.($active?'selected':'').'" href="'.e(portal_view_url($v,$deviceId,$mode)).'" title="'.e($label).'" '.($active?'aria-current="page"':'').'>'.portal_icon($icon).'<span>'.e($label).'</span></a>';
}
function account_menu(array $u,string $view,int $deviceId=0):void{
 $owner=$u['role']==='owner';
 echo '<details class="account-dropdown"><summary aria-label="Menu do usuário" title="Menu do usuário">'.avatar_markup($u,'header-avatar').'<svg viewBox="0 0 24 24" class="account-arrow" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M7 10l5 5 5-5"/></svg></summary><div class="account-menu"><div class="account-menu-name"><strong>'.e($u['name']).'</strong><small>'.e($u['email']).'</small></div>';
 $links=$owner?[['admin','Painel','dashboard'],['profile','Perfil','profile'],['admin_support','Atendimento','support']]:[['account','Visão geral','dashboard'],['billing','Planos','plans'],['downloads','Downloads','download'],['profile','Perfil','profile'],['support','Atendimento','support']];
 foreach($links as [$route,$label,$icon])echo '<a href="'.e(portal_view_url($route,$deviceId)).'"'.(!$owner&&$view===$route&&in_array($route,['billing','profile','support'],true)?' aria-current="page"':'').'>'.portal_icon($icon).e($label).'</a>';
 echo form('logout','','Sair').'</div></details>';
}
$internal=$u&&in_array($view,['account','billing','downloads','devices','operation','profile','support','admin','admin_plans','admin_clients','admin_orders','admin_support','admin_branding'],true);
$clientShell=$internal&&$u['role']==='client';
$deviceContext=['devices'=>[],'selected'=>null,'id'=>0];
if($clientShell)try{$deviceContext=portal_devices_context($u,$_GET['device']??null);}catch(Throwable){$error='Não foi possível consultar os computadores agora.';}
$selectedDevice=$deviceContext['selected'];$selectedDeviceId=$deviceContext['id'];
$mode=$view==='operation'&&($_GET['mode']??null)==='mission'?'mission':'';
// Browser-origin microphone only, scoped to the authenticated chat page and
// explicit local remote-conversation grant. It never opens the Windows mic.
if($clientShell&&$view==='operation'&&$mode===''&&($selectedDevice['allow_chat']??false)&&acc_online($selectedDevice)&&empty($selectedDevice['paused']))header('Permissions-Policy: camera=(), microphone=(self), geolocation=()');
?><!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title><?=e(brand_name())?> | Gestão e automação inteligente</title><meta name="description" content="<?=e(brand_name())?>: gestão de tarefas, automação do computador e trabalho inteligente em um só lugar."><link rel="stylesheet" href="/portal.css?v=4"><link rel="stylesheet" href="/admin-layout.css?v=4"><link rel="stylesheet" href="/customer-layout.css?v=6"><link rel="stylesheet" href="/sidebar.css?v=427"><link rel="stylesheet" href="/profile-photo.css?v=431"><link rel="stylesheet" href="/account-plan.css?v=427"><script src="/profile-photo.js?v=427" defer></script><link rel="icon" href="/?brand=ico&v=<?=e(brand_config()['version'])?>" type="image/x-icon"><link rel="apple-touch-icon" href="<?=e(brand_logo_url())?>"><link rel="manifest" href="/?manifest=1"><meta name="theme-color" content="<?=$clientShell?'#07131c':'#15364f'?>"><script src="/pwa.js?v=1" defer></script><?php if($clientShell):?><link rel="stylesheet" href="/neural.css?v=3843f91f9b31"><link rel="stylesheet" href="/device-settings.css?v=37c00aa1f5b6"><link rel="stylesheet" href="/workbench.css?v=45d3b4f7623f"><script src="/workbench.js?v=bc89dd046d29" defer></script><?php endif?></head>
<body class="<?=$clientShell?'internal client-app client-neural':($internal?'internal':'public-site')?>">
<?php if($clientShell):?>
<?php if(in_array($_GET['panel']??null,['settings','fila','agentes','recursos','memoria','trabalho','conhecimento','controle'],true)):?><script src="/device-settings.js?v=b30be3169c83" defer></script><?php endif?>
<link rel="stylesheet" href="/update-receipt.css?v=426"><script src="/update-receipt.js?v=426" defer></script><script src="/sidebar.js?v=427" defer></script><script src="/neural-orb.js?v=412" defer></script><script src="/neural-render.js?v=431" defer></script><script src="/neural.js?v=431" defer></script><script src="/portal-live.js?v=432" defer></script>
<?php require dirname(__DIR__).'/storage/client-neural.php';?>
</body></html><?php exit;endif?>
<?php if($internal):?><link rel="stylesheet" href="/update-receipt.css?v=426"><script src="/update-receipt.js?v=426" defer></script><script src="/sidebar.js?v=427" defer></script><?php endif?>
<header class="topbar"><div class="bar-inner"><a class="brand" href="/"><img src="<?=e(brand_logo_url())?>" alt="" width="42" height="42"><span><?=brand_label()?><small>EMPRESA DIGITAL</small></span></a>
<?php if(!$internal):?><nav class="topnav" aria-label="Menu principal"><?php foreach([["home","Início","M3 11l9-8 9 8v10h-6v-6H9v6H3z"],["solutions","Soluções","M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z"],["resources","Recursos","M6 4h12v16H6z M9 8h6 M9 12h6 M9 16h4"],["plans","Planos","M3 5h18v14H3z M3 10h18 M7 15h4"],["privacy","Segurança","M12 3l8 3v5c0 5-3 8-8 10-5-2-8-5-8-10V6z M9 12l2 2 4-4"]] as [$route,$label,$path]):?><a class="topitem <?=$view===$route?'selected':''?>" href="/?view=<?=e($route)?>" <?=$view===$route?'aria-current="page"':''?>><svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="<?=e($path)?>"/></svg><span><?=e($label)?></span></a><?php endforeach?></nav><?php endif?>
<div class="topactions"><?php if($u):account_menu($u,$view);else:?><a class="btn ghost" href="/?view=login">Entrar</a><a class="btn primary" href="/?view=register">Cadastro</a><?php endif?></div></div></header>
<?php if($internal):?><div class="app-shell unified-shell" id="portal-shell">
<div class="mobile-nav-bar"><button class="sidebar-toggle mobile-toggle" type="button" aria-controls="portal-sidebar" aria-expanded="false"><svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 6h16M4 12h16M4 18h16"/></svg><span>Menu</span></button><span>Administração</span></div>
<aside class="portal-sidebar" id="portal-sidebar" aria-label="Navegação de <?=e(brand_name())?>">
<div class="sidebar-heading"><div class="sidebar-brand"><?=avatar_markup($u,'sidebar-avatar')?><div><strong><?=e($u['name'])?></strong><small>Administrador</small></div></div><button class="sidebar-toggle desktop-toggle" type="button" aria-controls="portal-sidebar" aria-expanded="true" aria-label="Recolher menu" title="Recolher menu"><svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 4h16v16H4z M9 4v16 M15 9l-3 3 3 3"/></svg></button></div>
<nav class="sidebar-groups" aria-label="Módulos">
<?=navlink('admin','Painel',$view,'dashboard')?>
<details class="sidebar-group" name="portal-modules" <?=!in_array($view,['admin_branding','profile'],true)?'open':''?>><summary><?=portal_icon('shield')?><span>Administração</span><svg class="group-chevron" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M7 10l5 5 5-5"/></svg></summary><div class="submenu"><?php foreach([['admin_clients','Clientes','clients'],['admin_plans','Planos','plans'],['admin_orders','Pedidos','orders'],['admin_support','Chamados','support']] as [$route,$label,$icon])echo navlink($route,$label,$view,$icon);?></div></details>
<details class="sidebar-group" name="portal-modules" <?=in_array($view,['admin_branding','profile'],true)?'open':''?>><summary><?=portal_icon('settings')?><span>Configurações</span><svg class="group-chevron" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M7 10l5 5 5-5"/></svg></summary><div class="submenu"><?=navlink('admin_branding','Portal',$view,'shield')?><?=navlink('profile','Perfil',$view,'profile')?></div></details>
</nav><div class="sidebar-bottom"><a href="/" class="side-link" title="Portal"><?=portal_icon('home')?><span>Portal</span></a><small><?=e(brand_name())?> · 4.0</small></div></aside>
<main class="workspace"><?php else:?><main><?php endif?>
<?php if($error):?><div class="alert error" role="alert"><?=e($error)?></div><?php endif?>
<?php if($flash):?><div class="alert success" role="status"><?=e($flash)?></div><?php endif?>
<?php if(in_array($view,['home','solutions','resources','plans'],true)):?>
<?php if($view==='home'):?>
<section class="hero"><div class="wrap hero-grid"><div><p class="eyebrow">TECNOLOGIA PARA O TRABALHO REAL</p><h1>Inteligência que<br>coloca tua empresa<br><em>em movimento.</em></h1><p class="lead">Organize projetos, automatize tarefas e trabalhe com agentes de IA diretamente no computador. Uma Central para fazer mais, com controle sobre o que acontece.</p><div class="actions"><a class="btn primary large" href="/?view=register">Conheça a plataforma <span>→</span></a><a class="btn ghost large" href="/?view=solutions">Ver soluções</a><a class="btn ghost large" href="/patyext/?get=instalador">⬇ Baixar extensão PatyExt</a><a class="btn ghost large" href="/patyext/">Como instalar</a></div><div class="hero-note"><span class="dot"></span> Central local para Windows · Portal empresarial na web</div></div>
<div class="product-preview" aria-label="Ilustração da Central de trabalho"><div class="preview-bar"><span class="preview-brand"><?=e(strtoupper(brand_name()))?></span><span class="preview-tag">Central de trabalho</span></div><div class="preview-body"><div class="preview-nav"><strong>Central</strong><span class="active-nav">Visão geral</span><span>Conversar</span><span>Missões</span><span>Agentes</span><span>Projetos</span><span>Configurações</span></div><div class="preview-content"><div class="preview-title"><div><small>PAINEL DE OPERAÇÕES</small><h3>Meu espaço de trabalho</h3></div><span class="chip">Local</span></div><div class="metrics-preview"><div><small>Projetos</small><strong>Organize</strong></div><div><small>Missões</small><strong>Planeje</strong></div><div><small>Agentes</small><strong>Execute</strong></div></div><div class="preview-list"><strong>Fluxo de trabalho</strong><div><span class="check">✓</span> Descrever a tarefa <small>Entrada</small></div><div><span class="check">✓</span> Selecionar ferramentas <small>Permissões</small></div><div><span class="check">✓</span> Acompanhar resultados <small>Registro</small></div></div><div class="preview-input">Converse ou peça uma ação aqui... <b>Enviar →</b></div></div></div><p class="caption">Representação ilustrativa da plataforma.</p></div></div></section>
<section class="value-strip"><div class="wrap strip-grid"><div><strong>Uma única Central</strong><span>Tarefas e projetos em um lugar</span></div><div><strong>Controle local</strong><span>Permissões e execução acompanhada</span></div><div><strong>Gestão online</strong><span>Conta e planos empresariais</span></div></div></section>
<?php endif?>
<?php if(in_array($view,['home','solutions'],true)):?>
<section class="section wrap" id="solucoes"><div class="section-heading"><p class="eyebrow">SOLUÇÕES</p><h2>Ferramentas para a tua rotina.</h2><p>Da organização de documentos ao acompanhamento de tarefas no computador.</p></div><div class="solution-grid">
<?php foreach([['01','Central de IA','Converse com a Paty, organize ideias, produza documentos e planeje ações.'],['02','Automação no computador','Use tarefas visíveis e permissões locais para acompanhar a execução.'],['03','Agentes e missões','Distribua o trabalho, acompanhe a fila e revise os resultados.'],['04','Projetos e conhecimento','Mantenha teus projetos, materiais e registros organizados.'],['05','Integração de provedores','Configure e escolha os modelos disponíveis na Central, inclusive locais.'],['06','Portal empresarial','Gerencie conta, computadores, planos e tarefas pela web.'],['07','Workflows','Organize etapas reutilizáveis, agende e acompanhe sua execução.'],['08','Saúde de provedores','Acompanhe desempenho real, latência e falhas de conexão.'],['09','Armazenamento','Analise espaço e duplicados em pastas autorizadas, sem exclusão automática.']] as $item):?><article class="solution"><span class="num"><?=e($item[0])?></span><h3><?=e($item[1])?></h3><p><?=e($item[2])?></p></article><?php endforeach?></div></section>
<?php endif?>
<?php if($view==='resources'):?>
<section id="como-funciona" class="band resource-page"><div class="wrap two-col"><div><p class="eyebrow">DO PEDIDO AO RESULTADO</p><h2>Trabalhe no teu ritmo.</h2><p>A Central Windows reúne o trabalho local. O portal online reúne conta, computadores e acompanhamento de tarefas pelo celular.</p><a class="btn primary" href="/?view=register">Começar</a></div><ol class="steps"><li><b>Faça teu cadastro</b><span>Crie sua conta no portal.</span></li><li><b>Configure a Central</b><span>Defina provedores, permissões e vincule o computador uma única vez.</span></li><li><b>Acompanhe as tarefas</b><span>Entre pelo portal no celular e acompanhe tarefas permitidas.</span></li></ol></div></section>
<?php endif?>
<?php if($view==='plans'):?>
<section class="section wrap" id="planos"><div class="section-heading"><p class="eyebrow">PLANOS</p><h2>Uma solução para cada momento.</h2><p>Consulte as modalidades e solicite a contratação. Pagamentos online ainda não estão habilitados.</p></div>
<div class="plans"><?php try{$list=plans();}catch(Throwable){$list=[];}foreach($list as $p):?><article class="plan"><h3><?=e($p['name'])?></h3><p><?=e($p['description'])?></p><strong class="price"><?=e(money($p['price_cents']===null?null:(string)$p['price_cents']))?></strong><a class="btn outline" href="/?view=<?=$u?($u['role']==='owner'?'admin_plans':'billing'):'register'?>">Tenho interesse</a></article><?php endforeach?></div></section>
<?php endif?>
<section class="callout"><div class="wrap"><div><h2>Leve a <?=e(brand_name())?> para o teu trabalho.</h2><p>Uma experiência empresarial, do computador ao portal.</p></div><a class="btn light large" href="/?view=register">Criar minha conta →</a></div></section>
<?php elseif(in_array($view,['login','register','setup'],true)):?>
<section class="auth-layout"><div class="auth-info"><p class="eyebrow">PATYHUB · EMPRESA DIGITAL</p><h1><?php echo $view==='setup'?'Configuração da plataforma':($view==='login'?'Bem-vindo de volta.':'Comece a trabalhar com inteligência.');?></h1><p>Uma Central feita para organizar o trabalho, conectar pessoas e executar tarefas com controle.</p><div class="auth-lines"><span>01 · Central local</span><span>02 · Gestão de conta</span><span>03 · Planos e atendimento</span></div></div><div class="auth-form">
<?php if($view==='setup'):?><h2>Instalação inicial</h2><p>Banco: <b><?=e(PORTAL_DB)?></b><br>Usuário: <b><?=e(PORTAL_USER)?></b></p><p>Digite a chave de instalação do portal, a senha do banco e escolha tua conta administradora. A instalação é de uso único.</p>
<?=form('setup',field('Chave de instalação','setup_key','password','','required autocomplete="off"').field('Senha do banco de dados','db_password','password','','required autocomplete="off"').field('Nome do administrador','name','text','','required maxlength="120"').field('E-mail','email','email','','required autocomplete="email"').field('Senha de acesso ao portal','password','password','','required autocomplete="new-password"').field('Confirmar senha','confirm','password','','required autocomplete="new-password"'),'Instalar e entrar')?>
<?php elseif(!cfg()):?><h2>Plataforma em preparação</h2><p>O cadastro e o login serão disponibilizados assim que o administrador concluir a conexão do banco.</p><a class="btn primary" href="/?view=setup">Configurar como administrador</a>
<?php elseif($view==='login'):?><h2>Entrar na minha conta</h2><p>Acesse teu espaço de trabalho.</p><?=form('login',field('E-mail','email','email','','required autocomplete="username"').field('Senha','password','password','','required autocomplete="current-password"'),'Entrar')?><p class="form-foot">Ainda não tem conta? <a href="/?view=register">Cadastre-se</a></p>
<?php else:?><h2>Criar conta</h2><p>Cadastre-se para gerenciar tua conta e consultar os planos.</p><?=form('register',field('Nome','name','text','','required maxlength="120" autocomplete="name"').field('E-mail','email','email','','required autocomplete="email"').field('Senha','password','password','','required autocomplete="new-password"').field('Confirmar senha','confirm','password','','required autocomplete="new-password"').'<p class="small">Ao criar a conta, leia <a href="/?view=privacy">como seus dados são utilizados</a>.</p>','Criar conta')?><p class="form-foot">Já tem conta? <a href="/?view=login">Entrar</a></p><?php endif?></div></section>
<?php elseif($view==='privacy'):?><section class="section wrap narrow"><?php heading('SEGURANÇA','Privacidade e controle','Como a plataforma usa os dados necessários para operar.');?><div class="article"><h2>Conta e portal</h2><p>O portal armazena nome, e-mail, foto de perfil opcional, senha protegida por hash, solicitações de plano, atendimento e exclusivamente as tarefas enviadas pela tua conta à Central. As tarefas remotas são mantidas por até 30 dias quando o computador está conectado. O acesso à conta exige autenticação. A senha do banco não fica disponível na pasta pública.</p><h2>Central local</h2><p>O aplicativo e suas configurações permanecem no computador. O acesso remoto depende de uma ativação única do computador, permissões locais e disponibilidade da conexão. Entre na mesma conta pelo celular, sem parear o aparelho. O acesso remoto está em homologação e não compartilha automaticamente a tela, senhas ou documentos pessoais.</p><h2>Contratação</h2><p>As solicitações de planos são registradas para avaliação administrativa; não há débito automático nem processamento de cartão nesta versão.</p></div></section>
<?php elseif($u&&$view==='admin_branding'):brand_view();?>
<?php elseif($u&&str_starts_with($view,'admin')):require dirname(__DIR__).'/storage/admin-view.php';?>
<?php elseif($u&&in_array($view,['account','billing','downloads','devices','operation','profile','support'],true)):try{require dirname(__DIR__).'/storage/customer-view.php';}catch(Throwable){echo '<div class="alert error" role="alert">Não foi possível carregar tua área agora. Tente novamente.</div>';}?>
<?php elseif($error!==''):?><div class="wrap section"><h2>Não foi possível abrir esta página.</h2><a href="/">Voltar à página inicial</a></div><?php endif?>
</main><?php if($internal):?></div><?php else:?>
<footer class="footer"><div class="wrap foot-grid"><div><a class="brand" href="/"><img src="<?=e(brand_logo_url())?>" width="38" height="38" alt=""><span><?=brand_label()?><small>EMPRESA DIGITAL</small></span></a><p>Gestão e automação inteligente.</p></div><div><strong>Plataforma</strong><a href="/?view=solutions">Soluções</a><a href="/?view=plans">Planos</a><a href="/?view=privacy">Segurança e privacidade</a></div><div><strong>Minha área</strong><a href="/?view=login">Entrar</a><a href="/?view=register">Cadastro</a><?php if(!cfg()):?><a href="/?view=setup">Instalação inicial</a><?php endif?></div></div><div class="wrap foot-bottom"><span>© <?=date('Y')?> <?=e(brand_name())?> · Empresa digital</span><span>Feito para o trabalho real.</span></div></footer><?php endif?>
</body></html>
