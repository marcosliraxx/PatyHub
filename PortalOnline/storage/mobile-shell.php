<?php
declare(strict_types=1);
function mobile_request():bool {
 if(($_GET['desktop']??null)==='1'||($_SESSION['presentation']??null)==='desktop')return false;
 if(($_SESSION['presentation']??null)==='mobile')return true;
 if(($_SERVER['HTTP_SEC_CH_UA_MOBILE']??'')==='?1')return true;
 return preg_match('/Android|iPhone|iPod|iPad|Mobile|IEMobile/i',(string)($_SERVER['HTTP_USER_AGENT']??''))===1;
}
function mobile_route(string $section,int $device=0):string{return '/mobile/panel.php?section='.rawurlencode($section).($device>0?'&device='.$device:'');}
function mobile_conversation(int $device=0):string{return $device>0?'/mobile/chat.php?device='.$device:'/mobile/?open=1';}
function mobile_icon(string $name):string{
 $paths=['pause'=>'M9 5H6v14h3z M18 5h-3v14h3z','play'=>'M7 4l14 8-14 8z','clients'=>'M16 21v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2 M9 3a4 4 0 1 0 0 8a4 4 0 0 0 0-8z M18 8h4 M20 6v4','orders'=>'M6 4h12v16H6z M9 9h6 M9 13h6 M9 16h4','shield'=>'M12 3l8 3v5c0 5-3 8-8 10-5-2-8-5-8-10V6z M9 12l2 2 4-4','close'=>'M6 6l12 12 M18 6L6 18','dashboard'=>'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z','chat'=>'M4 4h16v12H9l-5 4z M8 9h8 M8 12h5','fila'=>'M3 12h4l3-8 4 16 3-8h4','tasks'=>'M5 3h14v18H5z M8 8l1 1 2-2 M13 8h3 M8 13l1 1 2-2 M13 13h3 M8 18h8','computer'=>'M3 4h18v12H3z M12 16v4 M8 20h8','settings'=>'M12 3l2 3 4 1 2 4-2 3-1 4-4 2-3-2-4-1-2-4 2-3 1-4z M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6','account'=>'M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M4 21v-2a8 8 0 0 1 16 0v2z','back'=>'M15 18l-6-6 6-6','refresh'=>'M20 12a8 8 0 1 1-2-5 M20 4v5h-5','plus'=>'M12 5v14 M5 12h14','download'=>'M12 3v12 M7 10l5 5 5-5 M4 17v4h16v-4','arrow'=>'M9 6l6 6-6 6'];return '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="'.e($paths[$name]??$paths['arrow']).'"/></svg>';
}
function mobile_nav(string $active,int $id=0):void{
 $routes=[['dashboard','Painel',mobile_route('dashboard',$id)],['chat','Conversas',mobile_conversation($id)],['tasks','Tarefas',mobile_route('tasks',$id)],['fila','Fila',mobile_route('fila',$id)],['computer','PCs',mobile_route('computers',$id)],['account','Conta',mobile_route('account',$id)]];
 echo '<nav class="mobile-bottom-nav" aria-label="Navegação principal">';foreach($routes as [$key,$label,$url])echo '<a class="'.($key===$active?'active':'').'" href="'.e($url).'"'.($key==='computer'?' aria-label="Computadores" title="Computadores"':'').($key===$active?' aria-current="page"':'').'>'.mobile_icon($key).'<span>'.e($label).'</span></a>';echo '</nav>';
}
function mobile_settings_url(int $id,string $group='settings'):string{
 if(!in_array($group,['settings','trabalho','conhecimento','controle'],true))$group='settings';
 return $id>0?'/device-settings.php?device='.$id.'&from=mobile'.($group==='settings'?'':'&group='.$group):mobile_route('settings').($group==='settings'?'':'&group='.$group);
}
function mobile_settings_menu(int $id,string $active=''):void{
 echo '<details class="mobile-settings-menu"><summary class="mobile-icon-button'.($active!==''?' active':'').'" aria-label="Menu de configurações" title="Menu de configurações">'.mobile_icon('settings').'</summary><div class="mobile-settings-popover" role="group" aria-label="Áreas de configuração">';
 foreach([['settings','Configurações','settings'],['trabalho','Trabalho','clients'],['conhecimento','Conhecimento','orders'],['controle','Controle','shield']] as [$group,$label,$icon])echo '<a href="'.e(mobile_settings_url($id,$group)).'"'.($group===$active?' aria-current="page"':'').'>'.mobile_icon($icon).'<span>'.e($label).'</span></a>';
 echo '</div></details>';
}
function mobile_has_device(array $devices,int $id):?array{foreach($devices as $d)if((int)$d['id']===$id)return $d;return null;}
function mobile_time_label(mixed $v):string{try{$dt=is_int($v)?new DateTimeImmutable('@'.$v):new DateTimeImmutable((string)$v);return $dt->setTimezone(new DateTimeZone('America/Belem'))->format('d/m H:i');}catch(Throwable){return '—';}}
