<?php
declare(strict_types=1);
// Separate from work requests; finite operations with a short, non-replayable
// delivery window. The native client rechecks the local grant and busy state.
const POWER_TTL=12;
const POWER_FRESH=10;
const POWER_OPS=['lock'=>'Bloquear','shutdown'=>'Desligar','restart'=>'Reiniciar'];

function power_state(array $d):?array{
 if(!acc_id($d['generation']??null)||empty($d['id'])||!empty($d['revoked']))return null;
 $s=q('SELECT revision,busy,updated FROM ph_device_power WHERE device_id=? AND generation=?',[(int)$d['id'],$d['generation']])->fetch();
 return $s?:null;
}
function power_fresh(array $d,?array $s):bool{
 return $s!==null&&acc_online($d)&&empty($d['paused'])&&acc_id($s['revision']??null)
   &&time()-(int)$s['updated']>=0&&time()-(int)$s['updated']<POWER_FRESH;
}
function power_invalidate(int $id,string $gen):void{
 q("UPDATE ph_device_power_requests SET status='cancelled',message='Autorização ou conexão alterada.' WHERE device_id=? AND generation=? AND status='pending'",[$id,$gen]);
}
function power_sync(array $d,mixed $enabled,mixed $sync):bool{
 $id=(int)$d['id'];$gen=$d['generation'];$old=power_state($d);
 if($enabled!==true||!is_array($sync)||count($sync)!==2||!acc_id($sync['revision']??null)||!is_bool($sync['busy']??null)){
  if($old){q('DELETE FROM ph_device_power WHERE device_id=? AND generation=?',[$id,$gen]);power_invalidate($id,$gen);}
  return false;
 }
 if($old&&($old['revision']!==$sync['revision']||!empty($d['paused'])))power_invalidate($id,$gen);
 q('INSERT INTO ph_device_power (device_id,generation,revision,busy,updated) VALUES (?,?,?,?,?) ON DUPLICATE KEY UPDATE revision=VALUES(revision),busy=VALUES(busy),updated=VALUES(updated)',
   [$id,$gen,$sync['revision'],$sync['busy']?1:0,time()]);
 return true;
}
function power_expire(int $id,string $gen):void{
 q("UPDATE ph_device_power_requests SET status='expired',message='Sem confirmação; confira o computador antes de repetir.' WHERE device_id=? AND generation=? AND status IN ('pending','sent') AND expires<=?",[$id,$gen,time()]);
}
function power_submit(array $u,int $id):void{
 if(!entitlement($u))throw new DomainException('Plano ativo necessário.');
 $rid=$_POST['request_id']??null;$op=$_POST['operation']??null;$gen=$_POST['generation']??null;$rev=$_POST['revision']??null;
 if(!acc_id($rid)||!is_string($op)||!isset(POWER_OPS[$op])||!acc_id($gen)||!acc_id($rev)||($_POST['confirm_power']??null)!==$op)
   throw new DomainException('Confirme a operação e o computador selecionado.');
 acc_tx(function()use($u,$id,$rid,$op,$gen,$rev){
  acc_lock_user((int)$u['id']);$d=acc_owned((int)$u['id'],$id,true);$s=power_state($d);
  if($d['generation']!==$gen||!power_fresh($d,$s)||$s['revision']!==$rev||!empty($s['busy']))
   throw new DomainException('Computador offline, ocupado ou sem autorização local de energia.');
  $old=q('SELECT operation,revision FROM ph_device_power_requests WHERE id=? AND device_id=? AND generation=?',[$rid,$id,$gen])->fetch();
  if($old){if($old['operation']!==$op||$old['revision']!==$rev)throw new DomainException('Identificador já utilizado.');return;}
  power_expire($id,$gen);
  if(q("SELECT id FROM ph_device_power_requests WHERE device_id=? AND generation=? AND (status IN ('pending','sent') OR (status='accepted' AND expires>?)) LIMIT 1",[$id,$gen,time()])->fetch())
   throw new DomainException('Já existe uma solicitação de energia em andamento.');
  if(q("SELECT id FROM ph_device_jobs WHERE device_id=? AND generation=? AND delivery IN ('pending','sent') LIMIT 1",[$id,$gen])->fetch())
   throw new DomainException('Aguarde os demais envios para este computador.');
  $stamp=time();
  q('INSERT INTO ph_device_power_requests (id,device_id,generation,revision,operation,created,expires) VALUES (?,?,?,?,?,?,?)',
    [$rid,$id,$gen,$rev,$op,$stamp,$stamp+POWER_TTL]);
 });
}
function power_deliver(array $d,bool $granted):?array{
 $id=(int)$d['id'];$gen=$d['generation'];power_expire($id,$gen);
 // Pending never waits for an offline device or for idleness. A previously
 // sent request is never returned again, even if its receipt is lost.
 $s=power_state($d);
 if(!$granted||!power_fresh($d,$s)||!empty($s['busy'])){power_invalidate($id,$gen);return null;}
 $j=q("SELECT id,revision,operation,expires FROM ph_device_power_requests WHERE device_id=? AND generation=? AND status='pending' ORDER BY created,id LIMIT 1",[$id,$gen])->fetch();
 if(!$j)return null;
 if($j['revision']!==$s['revision']||(int)$j['expires']<=time()||!isset(POWER_OPS[$j['operation']])){power_invalidate($id,$gen);return null;}
 q("UPDATE ph_device_power_requests SET status='sent' WHERE id=? AND device_id=? AND generation=? AND status='pending'",[$j['id'],$id,$gen]);
 return ['id'=>$j['id'],'generation'=>$gen,'kind'=>'power','objective'=>json_encode(['operation'=>$j['operation'],'revision'=>$j['revision'],'expires'=>(int)$j['expires']])];
}
function power_ack(array $d,array $ack):void{
 if(count($ack)!==4||($ack['kind']??null)!=='power'||!acc_id($ack['id']??null)||!is_bool($ack['accepted']??null)||!is_string($ack['message']??null))
  throw new DomainException('Confirmação inválida.');
 // Only the authenticated target and current generation can acknowledge a
 // previously sent request. Late confirmations do not cause any new action.
 q("UPDATE ph_device_power_requests SET status=?,message=? WHERE id=? AND device_id=? AND generation=? AND status='sent'",
   [$ack['accepted']?'accepted':'rejected',acc_str($ack['message'],500),$ack['id'],(int)$d['id'],$d['generation']]);
}
function power_receipt(array $d):?array{
 $r=q('SELECT operation,status,message,created,expires FROM ph_device_power_requests WHERE device_id=? AND generation=? ORDER BY created DESC,id DESC LIMIT 1',[(int)$d['id'],$d['generation']])->fetch();
 if(!$r)return null;
 if(in_array($r['status'],['pending','sent'],true)&&(int)$r['expires']<=time()){
   $r['status']='expired';$r['message']='Sem confirmação; confira o computador antes de repetir.';
 }
 return $r;
}
