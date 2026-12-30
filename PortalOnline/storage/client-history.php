<?php
declare(strict_types=1);
// All queries below authenticate the account AND device AND active generation.
$historyOn=!empty($selectedDevice['allow_history'])&&$mode!=='mission'&&$entitled;
$chatCatalog=[];$chatMessages=[];$activeChat='';$activeChatInfo=null;$chatRequest='';$chatInvalid=false;$chatCount=0;$historyOlder=false;
if($historyOn){
    $requestedChat=is_string($_GET['chat']??null)?$_GET['chat']:'';
    $chatRequest=is_string($_GET['request']??null)&&preg_match('/^[a-f0-9]{32}$/D',$_GET['request'])?$_GET['request']:'';
    $chatCatalog=q('SELECT c.chat_id,c.title,c.updated_at,c.status,c.total FROM ph_device_chats c JOIN ph_devices d ON d.id=c.device_id AND d.generation=c.generation WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND d.allow_history=1 ORDER BY c.updated_at DESC,c.chat_id DESC',[$u['id'],$selectedDeviceId])->fetchAll();
    if($chatRequest!==''){
        $receipt=q("SELECT j.chat_id,j.delivery,j.message FROM ph_device_jobs j JOIN ph_devices d ON d.id=j.device_id AND d.generation=j.generation WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND d.allow_history=1 AND j.id=? AND j.kind='chat' AND j.chat_id IS NOT NULL",[$u['id'],$selectedDeviceId,$chatRequest])->fetch();
        if($receipt&&$receipt['chat_id']!=='')$requestedChat=$receipt['chat_id'];else $requestedChat='new';
        if(!$receipt)$chatInvalid=true;
        if($receipt&&in_array($receipt['delivery'],['rejected','expired','cancelled'],true))$chatInvalid=true;
    }
    if($requestedChat==='')$requestedChat=$chatCatalog[0]['chat_id']??'new';
    foreach($chatCatalog as $c)if($requestedChat===$c['chat_id']){$activeChat=$c['chat_id'];$activeChatInfo=$c;break;}
    if($requestedChat!=='new'&&!$activeChat&&$chatRequest==='')$chatInvalid=true;
    if($activeChatInfo){
        $offset=isset($_GET['before'])&&is_string($_GET['before'])?filter_var($_GET['before'],FILTER_VALIDATE_INT,['options'=>['min_range'=>0,'max_range'=>100000]]):false;
        $bound=$offset===false?100001:$offset;
        $chatMessages=q('SELECT m.position,m.id,m.role,m.text,m.time,m.provider,m.model FROM ph_device_chat_messages m JOIN ph_devices d ON d.id=m.device_id AND d.generation=m.generation WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND d.allow_history=1 AND m.chat_id=? AND m.position<? ORDER BY m.position DESC LIMIT 100',[$u['id'],$selectedDeviceId,$activeChat,$bound])->fetchAll();
        $chatCount=(int)q('SELECT COUNT(*) FROM ph_device_chat_messages m JOIN ph_devices d ON d.id=m.device_id AND d.generation=m.generation WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND d.allow_history=1 AND m.chat_id=?',[$u['id'],$selectedDeviceId,$activeChat])->fetchColumn();
        $chatMessages=array_reverse($chatMessages);$historyOlder=$chatMessages&&$chatMessages[0]['position']>0;
    }
    if($chatInvalid||($chatRequest!==''&&!$activeChat))$ready=false;
}
