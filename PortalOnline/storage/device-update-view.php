<?php
declare(strict_types=1);
// Rendering shared by desktop portal and the mobile conversation drawer. No
// writable URLs or command parameters: only explicit update/cancel requests.
function update_device_status(array $u,array $d):?array {
    if(($u['role']??'')!=='client'||!entitlement($u))return null;
    $r=q("SELECT j.id,j.delivery,j.job_status,j.progress,j.result,j.error,j.message,j.created FROM ph_device_jobs j JOIN ph_devices d ON d.id=j.device_id AND d.generation=j.generation WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND j.kind='update' ORDER BY j.created DESC,j.id DESC LIMIT 1",[(int)$u['id'],(int)$d['id']])->fetch();
    return $r?:null;
}
function update_device_busy(?array $job):bool {return $job!==null&&!acc_update_terminal($job);}
function update_device_label(array $j):string {
    if(in_array($j['delivery']??'',['rejected','expired','cancelled'],true))return match($j['delivery']){'rejected'=>'Recusada','expired'=>'Sem confirmação','cancelled'=>'Cancelada'};
    if(($j['delivery']??'')==='pending')return 'Aguardando envio';if(($j['delivery']??'')==='sent')return 'Aguardando confirmação';
    return match($j['job_status']??''){'queued'=>'Na fila','running','checking'=>'Buscando atualização','starting'=>'Preparando atualização','installing'=>'Instalando','restarting'=>'Reiniciando a Central','completed','success'=>'Concluída','up_to_date'=>'Já está atualizada','failed','error'=>'Falhou','interrupted','interrompida'=>'Interrompida','cancelled'=>'Cancelada','rejected'=>'Recusada',default=>'Recebida pela Central'};
}
function render_device_update(array $u,array $d,?array $job,string $action=''):void {
    $allowed=entitlement($u)&&acc_online($d)&&empty($d['paused'])&&!empty($d['allow_update']);$busy=update_device_busy($job);
    ?><section class="device-update" data-update-busy="<?=$busy?'1':'0'?>" data-update-allowed="<?=$allowed?'1':'0'?>"><strong>Atualização do Windows</strong><small>Versão informada: <?=e($d['client_version']?:'—')?></small>
    <?php if($job):?><div class="update-state" role="status"><b><?=e(update_device_label($job))?></b><?php foreach(['progress','message','error','result'] as $key)if(!empty($job[$key])):?><p><?=e($job[$key])?></p><?php endif?><?php if($busy&&!acc_online($d)):?><p>Aguardando o computador voltar a se conectar para confirmar o resultado.</p><?php endif?></div><?php endif?>
    <?php if($job&&($job['delivery']??'')==='pending'):?><form method="post" <?=($action!==''?'action="'.e($action).'"':'')?>><?=csrf()?><input type="hidden" name="action" value="device_update_cancel"><input type="hidden" name="device" value="<?=e($d['id'])?>"><input type="hidden" name="job" value="<?=e($job['id'])?>"><button type="submit" class="neural-small-button">Cancelar envio</button></form><?php endif?>
    <?php if($allowed&&!$busy):?><details class="update-confirm"><summary>Atualizar aplicativo</summary><p>A Central poderá fechar temporariamente e reiniciar. A instalação usará o atualizador oficial já configurado neste computador.</p><form method="post" <?=($action!==''?'action="'.e($action).'"':'')?>><?=csrf()?><input type="hidden" name="action" value="device_update"><input type="hidden" name="device" value="<?=e($d['id'])?>"><input type="hidden" name="request_id" value="<?=e(bin2hex(random_bytes(16)))?>"><input type="hidden" name="confirm_update" value="1"><button type="submit" class="neural-small-button">Confirmar atualização</button></form></details><?php elseif(!$busy):?><button type="button" class="neural-small-button" disabled>Atualizar aplicativo</button><small><?=!empty($d['paused'])?'Acesso remoto pausado.':(!acc_online($d)?'Computador offline.':(empty($d['allow_update'])?'No computador, abra Configurações → Conversa pelo portal → Permitir atualização pelo portal. Basta ativar uma vez.':'Atualização indisponível.'))?></small><?php endif?></section><?php
}
