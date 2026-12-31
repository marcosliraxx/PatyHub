<?php
declare(strict_types=1);
require_once __DIR__.'/power-control.php';
// All rendered forms are tied to one owner-selected computer and one grant.
function render_device_power(array $u,array $d,string $action):void {
 if(($u['role']??null)!=='client'||!entitlement($u))return;
 $state=null;$receipt=null;
 try{$state=power_state($d);if(acc_id($d['generation']??null))$receipt=power_receipt($d);}catch(Throwable){}
 $current=power_fresh($d,$state);
 $busy=$current&&!empty($state['busy']);
 // Match the submit-side check for pending portal jobs. This is display
 // only; power_submit still repeats every check transactionally.
 if($current&&!$busy){try{$busy=(bool)q("SELECT id FROM ph_device_jobs WHERE device_id=? AND generation=? AND delivery IN ('pending','sent') LIMIT 1",[(int)$d['id'],$d['generation']])->fetch();}catch(Throwable){$busy=true;}}
 $pending=$receipt&&(in_array($receipt['status'],['pending','sent'],true)||($receipt['status']==='accepted'&&(int)($receipt['expires']??0)>time()));
 $allowed=$current&&!$busy&&!$pending;
 $key=hash('sha256',serialize([$d['id'],$d['generation']??'',$state['revision']??'',$current,$busy,$pending,$receipt]));
 $labels=['pending'=>'Aguardando entrega','sent'=>'Enviada, aguardando confirmação','accepted'=>'Solicitação recebida pelo Windows; efeito não verificado','rejected'=>'Recusada ou não confirmada','expired'=>'Sem confirmação','cancelled'=>'Cancelada antes do envio'];
 ?>
 <section class="wb-panel computer-power" data-computer-power="<?=e($key)?>" data-wb-live="power">
  <header><h2>Energia e sessão</h2><small><?=e($d['name'])?> · <?=acc_online($d)?'Online':'Offline'?></small></header>
  <p><small>Última comunicação: <?=!empty($d['last_seen'])?e((new DateTimeImmutable('@'.(int)$d['last_seen']))->setTimezone(new DateTimeZone('America/Belem'))->format('d/m/Y H:i:s')):'—'?></small></p>
  <p><?=!acc_online($d)?'Computador sem comunicação. Nenhuma ação será agendada para depois.':(!empty($d['paused'])?'Acesso remoto pausado.':(!$current?'Autorize Energia e sessão em Configurações → Permissões → Portal na Central Windows.':($busy?'Há tarefas ou atualizações pendentes. Aguarde a Central ficar livre.':($pending?'Já existe uma solicitação de energia em andamento; aguarde a confirmação.':'Autorização local confirmada. Cada ação exige confirmação.'))))?></p>
  <?php if($receipt):?><p role="status"><strong><?=e(POWER_OPS[$receipt['operation']]??'Energia')?></strong> · <?=e($labels[$receipt['status']]??'Estado desconhecido')?><?php if(!empty($receipt['message'])):?> · <?=e($receipt['message'])?><?php endif?></p><?php endif?>
  <div class="wb-actions power-actions">
  <?php if($allowed):?>
   <?php foreach(POWER_OPS as $op=>$label):?><details data-power-operation="<?=e($op)?>">
    <summary class="wb-button"><?=e($label)?></summary>
    <form method="post" action="<?=e($action)?>">
     <?=csrf()?><input type="hidden" name="action" value="device_power"><input type="hidden" name="device" value="<?=e($d['id'])?>"><input type="hidden" name="generation" value="<?=e($d['generation'])?>"><input type="hidden" name="revision" value="<?=e($state['revision'])?>"><input type="hidden" name="request_id" value="<?=e(bin2hex(random_bytes(16)))?>"><input type="hidden" name="operation" value="<?=e($op)?>">
     <p><?=e($op==='lock'?'Vai bloquear a sessão do Windows; o login continua necessário para desbloquear.':($op==='shutdown'?'Solicita desligamento normal, sem forçar programas. A conexão poderá ser encerrada.':'Solicita reinício normal, sem forçar programas. A conexão poderá ficar indisponível.'))?></p>
     <label class="check"><input type="checkbox" name="confirm_power" value="<?=e($op)?>" required> Confirmo <?=e(strtolower($label))?> <?=e($d['name'])?>.</label>
     <button class="wb-button" type="submit">Confirmar <?=e(strtolower($label))?></button>
    </form>
   </details><?php endforeach?>
  <?php else:?>
   <?php foreach(POWER_OPS as $op=>$label):?><button type="button" class="wb-button" data-power-disabled="<?=e($op)?>" disabled><?=e($label)?></button><?php endforeach?>
  <?php endif?></div>
  <small>O estado de conexão não confirma bloqueio, desligamento ou reinício; somente o recebimento da solicitação pode ser confirmado.</small>
 </section>
 <?php
}
