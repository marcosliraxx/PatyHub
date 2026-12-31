<?php
declare(strict_types=1);

// Read only: report scoped confirmations for this already-selected, owned
// device. Never infer a grant from a cached settings revision or version.
function settings_portal_extra_permissions(array $d):array {
 $out=['allow_work'=>'unconfirmed','allow_work_control'=>'unconfirmed','allow_power'=>'unconfirmed'];
 if(!empty($d['revoked']))return array_fill_keys(array_keys($out),'unavailable');
 if(!acc_online($d))return array_fill_keys(array_keys($out),'offline');
 if(!empty($d['paused']))return array_fill_keys(array_keys($out),'paused');
 if(function_exists('work_read')){
  try{
   $work=work_read($d);
   if(is_array($work)&&empty($work['stale'])){
    $out['allow_work']='active';
    $out['allow_work_control']=!empty($work['allow_control'])?'active':'disabled';
   }
  }catch(Throwable){$out['allow_work']=$out['allow_work_control']='unavailable';}
 }
 if(function_exists('power_state')&&function_exists('power_fresh')){
  try{
   $state=power_state($d);
   if(power_fresh($d,$state))$out['allow_power']='active';
   elseif($state===null)$out['allow_power']='unconfirmed';
  }catch(Throwable){$out['allow_power']='unavailable';}
 }
 return $out;
}
function settings_portal_permission_label(string $state):string{
 return ['active'=>'Ativo','disabled'=>'Desativado','unconfirmed'=>'Não confirmado','offline'=>'Offline','paused'=>'Pausado','unavailable'=>'Indisponível'][$state]??'Não confirmado';
}
