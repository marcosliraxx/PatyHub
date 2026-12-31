<?php
declare(strict_types=1);
require __DIR__.'/../storage/power-control.php';
require __DIR__.'/../storage/settings-permissions-view.php';
function acc_id(mixed $v):bool{return is_string($v)&&preg_match('/^[a-f0-9]{32}$/D',$v)===1;}
function acc_online(array $d):bool{return !empty($d['active'])&&empty($d['revoked']);}
$checks=0;
function permission_check(bool $ok,string $label):void{global $checks;if(!$ok)throw new RuntimeException($label);$checks++;}
$d=['id'=>11,'generation'=>str_repeat('a',32),'active'=>1,'revoked'=>0,'paused'=>0,'client_version'=>'4.0.34'];
$power=['revision'=>str_repeat('b',32),'busy'=>0,'updated'=>time()];
$work=['stale'=>false,'allow_control'=>true,'private_contents'=>'do not expose'];
$throw=false;$reads=0;
function q(string $sql,array $p):object{
 global $power,$throw,$reads;
 permission_check(str_contains($sql,'FROM ph_device_power WHERE device_id=? AND generation=?')&&$p===[11,str_repeat('a',32)],'Isolamento da consulta de energia.');$reads++;
 if($throw)throw new RuntimeException('Fixture falha SQL.');
 return new class($power){public function __construct(private ?array $value){}public function fetch():array|false{return $this->value??false;}};
}
function work_read(array $d):?array{
 global $work,$throw,$reads;
 permission_check($d['id']===11&&$d['generation']===str_repeat('a',32),'Isolamento da leitura de trabalho.');$reads++;
 if($throw)throw new RuntimeException('Fixture falha de sincronização.');
 return $work;
}
permission_check(settings_portal_extra_permissions($d)===['allow_work'=>'active','allow_work_control'=>'active','allow_power'=>'active'],'Somente estados permitidos, nenhum conteúdo privado.');
$work['allow_control']=false;
permission_check(settings_portal_extra_permissions($d)['allow_work_control']==='disabled','Controle de trabalho desligado permanece separado.');
$power['updated']=time()-POWER_FRESH;
$work['stale']=true;
permission_check(settings_portal_extra_permissions($d)===array_fill_keys(['allow_work','allow_work_control','allow_power'],'unconfirmed'),'Dados desatualizados nunca confirmam autorização.');
$power=null;$work=null;$d['client_version']='4.0.33';
permission_check(settings_portal_extra_permissions($d)['allow_power']==='unconfirmed','Cliente antigo sem registro não vira autorização.');
$prior=$reads;$offline=$d;$offline['active']=0;$paused=$d;$paused['paused']=1;$revoked=$d;$revoked['revoked']=1;
foreach([[$offline,'offline'],[$paused,'paused'],[$revoked,'unavailable']] as [$current,$expected]){
 permission_check(settings_portal_extra_permissions($current)===array_fill_keys(['allow_work','allow_work_control','allow_power'],$expected),'Condição do computador deve impedir estados ativos.');
}
permission_check($reads===$prior,'Estado indisponível não consulta dados desnecessários.');
$throw=true;
permission_check(settings_portal_extra_permissions($d)===array_fill_keys(['allow_work','allow_work_control','allow_power'],'unavailable'),'Falhas de consulta fecham estados.');
permission_check(settings_portal_permission_label('invalid')==='Não confirmado','Rótulo desconhecido não simula autorização.');
echo "PASS $checks verificações de permissão extra (somente leitura).\n";
