<?php
declare(strict_types=1);
// A short, per-device staged upload avoids PHP's form limit for full instructions.
// The final job is committed only after byte count + SHA-256 verification.
function settings_upload_locked(array $u,array $d,array $p):array{
 $action=$p['action']??null;$id=(int)$d['id'];$g=$d['generation'];$upload=$p['upload_id']??null;$expected=$p['expected_revision']??null;
 if(!acc_id($upload)||!settings_hash($expected))throw new DomainException('Pedido inválido.');
 // Lost HTTP response after commit: acknowledge the exact existing job in the
 // same device/generation, never enqueue it again or reveal its payload.
 if($action==='instruction_commit'&&entitlement($u)&&!empty($d['allow_settings'])&&!empty($d['active'])&&empty($d['revoked'])){
   $done=q("SELECT j.id FROM ph_device_jobs j JOIN ph_device_settings_payloads p ON p.job_id=j.id WHERE j.id=? AND j.device_id=? AND j.generation=? AND j.kind='settings' AND p.section='instructions' AND p.expected_revision=?",[$upload,$id,$g,$expected])->fetchColumn();
   if($done)return ['ok'=>true,'request_id'=>$upload];
 }
 settings_expected($u,$d,'instructions',$expected);
 q('DELETE FROM ph_device_settings_uploads WHERE device_id=? AND created<?',[$id,time()-3600]);
 $r=q('SELECT * FROM ph_device_settings_uploads WHERE upload_id=? AND device_id=? AND generation=? FOR UPDATE',[$upload,$id,$g])->fetch();
 if($action==='instruction_chunk'){
   $sha=$p['sha256']??null;if(!settings_hash($sha))throw new DomainException('Hash inválido.');$total=settings_int($p['total']??null,0,SETTINGS_TEXT_MAX);$offset=settings_int($p['offset']??null,0,$total);$text=settings_str($p['text']??null,SETTINGS_CHUNK);if($offset+strlen($text)>$total)throw new DomainException('Parte inválida.');
   if(!$r){if($offset!==0)throw new DomainException('Reinicie o envio das instruções.');q('DELETE FROM ph_device_settings_uploads WHERE device_id=?',[$id]);q('INSERT INTO ph_device_settings_uploads (upload_id,device_id,generation,expected_revision,sha256,total,received,text,created) VALUES (?,?,?,?,?,?,0,?,?)',[$upload,$id,$g,$expected,$sha,$total,'',time()]);$r=['received'=>0,'text'=>'','expected_revision'=>$expected,'sha256'=>$sha,'total'=>$total];}
   if($r['expected_revision']!==$expected||$r['sha256']!==$sha||(int)$r['total']!==$total)throw new DomainException('Envio de instruções mudou. Reinicie.');$received=(int)$r['received'];
   if($offset!==$received){if($offset+strlen($text)<=$received&&hash_equals(substr($r['text'],$offset,strlen($text)),$text))return ['ok'=>true,'received'=>$received];throw new DomainException('Posição de envio inválida.');}
   $received+=strlen($text);q('UPDATE ph_device_settings_uploads SET received=?,text=?,created=? WHERE upload_id=? AND device_id=? AND generation=?',[$received,$r['text'].$text,time(),$upload,$id,$g]);return ['ok'=>true,'received'=>$received];
 }
 if($action==='instruction_commit'){
   if(!$r||$r['expected_revision']!==$expected||(int)$r['total']!==(int)$r['received']||!hash_equals($r['sha256'],hash('sha256',$r['text']))||!settings_text_valid($r['text']))throw new DomainException('Instruções incompletas ou inválidas.');
   settings_queue_locked($u,$d,$upload,'instructions',$expected,['text'=>$r['text']]);q('DELETE FROM ph_device_settings_uploads WHERE upload_id=? AND device_id=? AND generation=?',[$upload,$id,$g]);return ['ok'=>true,'request_id'=>$upload];
 }
 throw new DomainException('Operação inválida.');
}
