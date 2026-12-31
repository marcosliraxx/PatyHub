<?php
declare(strict_types=1);
// Rendering shared by desktop portal, compact header and mobile. All actions
// target only the selected owned device; the native updater pins the channel.
function update_device_status(array $u,array $d):?array {
    if(($u['role']??'')!=='client'||!entitlement($u))return null;
    // Active jobs take precedence even if another receipt shares their time.
    $r=q("SELECT j.id,j.delivery,j.job_status,j.progress,j.result,j.error,j.message,j.created FROM ph_device_jobs j JOIN ph_devices d ON d.id=j.device_id AND d.generation=j.generation WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND j.kind='update' ORDER BY (j.delivery IN ('pending','sent','accepted') AND (j.delivery<>'accepted' OR j.job_status NOT IN ('completed','success','up_to_date','failed','error','cancelled','interrupted','interrompida','rejected'))) DESC,j.created DESC,j.id DESC LIMIT 1",[(int)$u['id'],(int)$d['id']])->fetch();
    return $r?:null;
}
function update_device_busy(?array $job):bool {return $job!==null&&!acc_update_terminal($job);}
function update_device_label(array $j):string {
    if(in_array($j['delivery']??'',['rejected','expired','cancelled'],true))return match($j['delivery']){'rejected'=>'Recusada','expired'=>'Sem confirmação','cancelled'=>'Cancelada'};
    if(($j['delivery']??'')==='pending')return 'Aguardando envio';if(($j['delivery']??'')==='sent')return 'Aguardando confirmação';
    return match($j['job_status']??''){'queued'=>'Na fila','running','checking'=>'Buscando atualização','starting'=>'Preparando atualização','installing'=>'Instalando','restarting'=>'Reiniciando a Central','completed','success'=>'Concluída','up_to_date'=>'Já está atualizada','failed','error'=>'Falhou','interrupted','interrompida'=>'Interrompida','cancelled'=>'Cancelada','rejected'=>'Recusada',default=>'Recebida pela Central'};
}
function update_device_reason(array $d):string {
    if(!empty($d['paused']))return 'Acesso remoto pausado.';
    if(!acc_online($d))return 'Computador offline.';
    if(empty($d['allow_update']))return 'Atualização remota ainda não autorizada. Na Central do Windows: Configurações → Conversa pelo portal → Permitir atualização pelo portal.';
    return 'Atualização indisponível.';
}
function update_submit_fields(array $d,?array $job=null):void {
    ?><input type="hidden" name="device" value="<?=e($d['id'])?>"><?php $chat=$_GET['chat']??'';if(is_string($chat)&&$chat!==''&&($chat==='new'||history_id($chat))):?><input type="hidden" name="return_chat" value="<?=e($chat)?>"><?php endif?>
    <?php if($job):?><input type="hidden" name="action" value="device_update_cancel"><input type="hidden" name="job" value="<?=e($job['id'])?>"><?php else:?><input type="hidden" name="action" value="device_update"><input type="hidden" name="request_id" value="<?=e(bin2hex(random_bytes(16)))?>"><input type="hidden" name="confirm_update" value="1"><?php endif?><?=csrf()?><?php
}
function update_device_outcome(array $job,bool $busy):string {
    if($busy)return 'busy';
    return (($job['delivery']??'')==='accepted'&&in_array($job['job_status']??'',['completed','success','up_to_date'],true))?'success':'error';
}
function update_device_receipt(array $d,array $job,bool $busy,string $action):void {
    $outcome=update_device_outcome($job,$busy);$receiptKey=hash('sha256',serialize([$d['id'],$job['id'],$job['delivery'],$job['job_status']]));
    ?><div class="update-state" data-update-outcome="<?=e($outcome)?>" data-update-receipt="<?=e($receiptKey)?>" role="status" aria-live="polite"><?php if($busy):?><span class="update-spinner" aria-hidden="true"></span><?php endif?><b><?=e(update_device_label($job))?></b><?php foreach(['progress','message','error','result'] as $key)if(!empty($job[$key])):?><p><?=e($job[$key])?></p><?php endif?><?php if($busy&&!acc_online($d)):?><p>Aguardando o computador voltar a se conectar para confirmar o resultado.</p><?php endif?><?php if($outcome==='error'):?><button type="button" class="neural-small-button update-dismiss" data-dismiss-update aria-label="Fechar aviso de atualização">Fechar aviso</button><?php endif?></div>
    <?php if(($job['delivery']??'')==='pending'):?><form method="post" <?=($action!==''?'action="'.e($action).'"':'')?>><?php update_submit_fields($d,$job);?><button type="submit" class="neural-small-button">Cancelar envio</button></form><?php endif?><?php
}
function render_device_update(array $u,array $d,?array $job,string $action='',bool $compact=false):void {
    $allowed=entitlement($u)&&acc_online($d)&&empty($d['paused'])&&!empty($d['allow_update']);$busy=update_device_busy($job);
    // Stable across polls; CSRF and freshly generated request IDs do not cause
    // the focused/open control to be replaced without an actual state change.
    $revision=hash('sha256',serialize([$d['id'],$d['client_version']??'',$allowed,$busy,acc_online($d),$job]));
    $refresh='<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 7v5h-5M4 17v-5h5M6 8a7 7 0 0 1 11-2l3 6m-16 0 3 6a7 7 0 0 0 11-2"/></svg>';
    ?><section class="device-update<?=$compact?' device-update-compact':''?>" data-update-busy="<?=$busy?'1':'0'?>" data-update-allowed="<?=$allowed?'1':'0'?>" data-update-revision="<?=e($revision)?>">
    <?php if($compact):?>
        <?php if($allowed&&!$busy):?><form method="post" class="update-compact-form" <?=($action!==''?'action="'.e($action).'"':'')?>><?php update_submit_fields($d);?><button type="submit" class="update-trigger" aria-label="Atualizar aplicativo: <?=e($d['name'])?>" title="Atualizar aplicativo: <?=e($d['name'])?>"><?=$refresh?></button></form>
          <?php if($job):?><details class="update-compact-receipt" <?=$job['created']>time()-120?'open':''?>><summary aria-label="Resultado da atualização" title="Resultado da atualização"><?=e(update_device_label($job))?></summary><div class="update-popover"><strong><?=e($d['name'])?></strong><?php update_device_receipt($d,$job,$busy,$action);?></div></details><?php endif?>
        <?php else:?><details class="update-compact-details" <?=$busy?'open':''?>><summary class="update-trigger" aria-label="<?=e($busy?'Atualização em andamento':'Atualização indisponível')?>" title="<?=e($busy?'Atualização em andamento':update_device_reason($d))?>"><?=$refresh?></summary><div class="update-popover"><strong><?=e($d['name'])?></strong><small>Versão informada: <?=e($d['client_version']?:'—')?></small><?php if($job):update_device_receipt($d,$job,$busy,$action);endif?><?php if(!$busy):?><small><?=e(update_device_reason($d))?></small><?php endif?></div></details><?php endif?>
    <?php else:?>
        <strong>Atualização do Windows</strong><small>Versão informada: <?=e($d['client_version']?:'—')?></small>
        <?php if($job):?><details class="update-receipt-details" <?=$busy||$job['created']>time()-120?'open':''?>><summary><?=e(update_device_label($job))?></summary><?php update_device_receipt($d,$job,$busy,$action);?></details><?php endif?>
        <?php if($allowed&&!$busy):?><details class="update-confirm"><summary>Atualizar aplicativo</summary><p>A Central poderá fechar temporariamente e reiniciar. A instalação usará o atualizador oficial já configurado neste computador.</p><form method="post" <?=($action!==''?'action="'.e($action).'"':'')?>><?php update_submit_fields($d);?><button type="submit" class="neural-small-button">Confirmar atualização</button></form></details><?php elseif(!$busy):?><button type="button" class="neural-small-button" disabled>Atualizar aplicativo</button><small><?=e(update_device_reason($d))?></small><?php endif?>
    <?php endif?></section><?php
}
