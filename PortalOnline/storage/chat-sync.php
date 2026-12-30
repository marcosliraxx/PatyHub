<?php
declare(strict_types=1);
// Authenticated device sync only; caller holds account + device row locks.
function history_id(mixed $v): bool {return is_string($v)&&preg_match('/^[a-f0-9]{32}$/D',$v)===1;}
function history_time(mixed $v): string {return is_string($v)&&preg_match('/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})?$/D',$v)?$v:'';}
function history_clear(int $id): void {
    q('DELETE FROM ph_device_chat_messages WHERE device_id=?',[$id]);
    q('DELETE FROM ph_device_chats WHERE device_id=?',[$id]);
    q("DELETE FROM ph_device_jobs WHERE device_id=? AND kind='chat' AND chat_id IS NOT NULL",[$id]);
}
function history_clear_user(int $uid): void {
    foreach(q('SELECT id FROM ph_devices WHERE user_id=?',[$uid])->fetchAll() as $d)history_clear((int)$d['id']);
}
function history_chat_exists(int $id,string $g,string $chat): bool {
    return (bool)q('SELECT chat_id FROM ph_device_chats WHERE device_id=? AND generation=? AND chat_id=?',[$id,$g,$chat])->fetchColumn();
}
function history_validate(mixed $sync):array {
    if(!is_array($sync)||!is_array($sync['catalog']??null)||!array_is_list($sync['catalog'])||count($sync['catalog'])>200||!is_bool($sync['catalog_complete']??null))throw new DomainException('Histórico inválido.');
    $deleted=$sync['deleted']??[];if(!is_array($deleted)||!array_is_list($deleted)||count($deleted)>200)throw new DomainException('Remoção inválida.');foreach($deleted as $cid)if(!history_id($cid))throw new DomainException('Remoção inválida.');
    $catalog=[];foreach($sync['catalog'] as $c){
        if(!is_array($c)||!history_id($c['id']??null)||isset($catalog[$c['id']])||in_array($c['id'],$deleted,true)||!is_int($c['total']??null)||$c['total']<0||$c['total']>100000||!is_string($c['title']??null)||!is_string($c['status']??null)||!history_time($c['updated_at']??null))throw new DomainException('Catálogo de conversas inválido.');
        $catalog[$c['id']]=['id'=>$c['id'],'title'=>acc_str($c['title'],240),'updated_at'=>history_time($c['updated_at']),'status'=>acc_str($c['status'],60),'total'=>$c['total']];
    }
    $page=$sync['page']??null;
    if($page!==null){
        if(!is_array($page)||!history_id($page['chat_id']??null)||in_array($page['chat_id'],$deleted,true)||!is_int($page['offset']??null)||$page['offset']<0||$page['offset']>100000||!is_array($page['messages']??null)||!array_is_list($page['messages'])||count($page['messages'])>60||$page['offset']+count($page['messages'])>100000)throw new DomainException('Página de conversa inválida.');
        $msgs=[];foreach($page['messages'] as $m){
            if(!is_array($m)||!history_id($m['id']??null)||!in_array($m['role']??null,['user','assistant'],true)||!is_string($m['text']??null)||!history_time($m['time']??null)||!preg_match('//u',$m['text']))throw new DomainException('Mensagem inválida.');
            $msgs[]=['id'=>$m['id'],'role'=>$m['role'],'text'=>acc_str($m['text'],256000),'time'=>history_time($m['time']),'provider'=>acc_str($m['provider']??'',120),'model'=>acc_str($m['model']??'',160)];
        }
        $page=['chat_id'=>$page['chat_id'],'offset'=>$page['offset'],'messages'=>$msgs];
    }
    return ['catalog'=>$catalog,'complete'=>$sync['catalog_complete'],'page'=>$page,'deleted'=>$deleted];
}
function history_apply(int $id,string $g,mixed $sync): void {
    $s=history_validate($sync);$catalog=$s['catalog'];$page=$s['page'];
    if($page){$cid=$page['chat_id'];if(isset($catalog[$cid]))$total=$catalog[$cid]['total'];elseif(!$s['complete'])$total=q('SELECT total FROM ph_device_chats WHERE device_id=? AND generation=? AND chat_id=?',[$id,$g,$cid])->fetchColumn();else $total=false;
        if($total===false||$page['offset']+count($page['messages'])>(int)$total)throw new DomainException('Página fora do catálogo.');}
    foreach($catalog as $c){
        q('INSERT INTO ph_device_chats (device_id,generation,chat_id,title,updated_at,status,total) VALUES (?,?,?,?,?,?,?) ON DUPLICATE KEY UPDATE title=VALUES(title),updated_at=VALUES(updated_at),status=VALUES(status),total=VALUES(total)',[$id,$g,$c['id'],$c['title'],$c['updated_at'],$c['status'],$c['total']]);
        q('DELETE FROM ph_device_chat_messages WHERE device_id=? AND generation=? AND chat_id=? AND position>=?',[$id,$g,$c['id'],$c['total']]);
    }
    $deleted=$s['deleted'];if($s['complete'])foreach(q('SELECT chat_id FROM ph_device_chats WHERE device_id=? AND generation=?',[$id,$g])->fetchAll() as $c)if(!isset($catalog[$c['chat_id']]))$deleted[]=$c['chat_id'];
    foreach(array_unique($deleted) as $cid){$c=['chat_id'=>$cid];
            q('DELETE FROM ph_device_chat_messages WHERE device_id=? AND generation=? AND chat_id=?',[$id,$g,$c['chat_id']]);
            q('DELETE FROM ph_device_chats WHERE device_id=? AND generation=? AND chat_id=?',[$id,$g,$c['chat_id']]);
            q("DELETE FROM ph_device_jobs WHERE device_id=? AND generation=? AND kind='chat' AND chat_id=?",[$id,$g,$c['chat_id']]);
    }
    if($page)foreach($page['messages'] as $i=>$m){
        q('INSERT INTO ph_device_chat_messages (device_id,generation,chat_id,position,id,role,text,time,provider,model) VALUES (?,?,?,?,?,?,?,?,?,?) ON DUPLICATE KEY UPDATE id=VALUES(id),role=VALUES(role),text=VALUES(text),time=VALUES(time),provider=VALUES(provider),model=VALUES(model)',[$id,$g,$page['chat_id'],$page['offset']+$i,$m['id'],$m['role'],$m['text'],$m['time'],$m['provider'],$m['model']]);
    }
}
