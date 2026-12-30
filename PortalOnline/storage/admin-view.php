<?php
declare(strict_types=1);
// Render only after index.php has authenticated the portal owner.
if (!isset($u,$view) || !is_array($u) || ($u['role']??'') !== 'owner'
    || !function_exists('q') || !function_exists('form')
    || !in_array($view,['admin','admin_clients','admin_plans','admin_orders','admin_support'],true)) {
    http_response_code(404); return;
}
function admin_icon(string $key):string {
    $paths=[
        'dashboard'=>'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
        'clients'=>'M16 21v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2 M16 3.3a4 4 0 0 1 0 7.4 M22 21v-2a4 4 0 0 0-3-3.9 M9.5 3.5a4 4 0 1 0 0 8a4 4 0 0 0 0-8z',
        'plans'=>'M3 5h18v14H3z M3 10h18 M7 15h4',
        'orders'=>'M6 4h12v16H6z M9 9h6 M9 13h6 M9 16h4',
        'support'=>'M4 5h16v11H9l-5 4z M8 9h8 M8 12h6',
        'mobile'=>'M8 3h8a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z M10 17h4',
        'search'=>'M10.5 4a6.5 6.5 0 1 0 0 13a6.5 6.5 0 0 0 0-13z M16 16l5 5',
        'plus'=>'M12 5v14 M5 12h14',
        'arrow'=>'M5 12h14 M14 7l5 5-5 5',
        'shield'=>'M12 3l8 3v5c0 5-3 8-8 10-5-2-8-5-8-10V6z M9 12l2 2 4-4',
        'check'=>'M5 12l4 4L19 6',
        'filter'=>'M3 6h18 M6 12h12 M9 18h6',
        'inbox'=>'M4 4h16l2 13v3H2v-3z M2 17h6l2 2h4l2-2h6',
    ];
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'.e($paths[$key]??$paths['dashboard']).'"/></svg>';
}
function admin_num(mixed $value):string {return number_format(max(0,(int)$value),0,',','.');}
function admin_date(mixed $value,bool $time=false):string {
    if(!$value)return '—';
    $date=DateTimeImmutable::createFromFormat('!Y-m-d H:i:s',substr((string)$value,0,19));
    return $date ? $date->format($time?'d/m/Y · H:i':'d/m/Y') : (string)$value;
}
function admin_link(string $view,array $params=[]):string {return '/?'.http_build_query(['view'=>$view]+$params,'','&',PHP_QUERY_RFC3986);}
function admin_get(string $key,int $max=160):string {
    $value=$_GET[$key]??'';
    return is_string($value)?trim(substr($value,0,$max)):'';
}
function admin_query_filter(array $options):array {
    $search=admin_get('q');
    $status=admin_get('status',20);
    if(!array_key_exists($status,$options))$status='';
    return [$search,$status];
}
function admin_page(int $total,int $size=25):array {
    $raw=admin_get('page',8);$max=max(1,(int)ceil($total/$size));
    $page=ctype_digit($raw)?max(1,min($max,(int)$raw)):1;
    return [$page,$max,($page-1)*$size];
}
function admin_filter(string $view,string $search,string $status,array $options,string $placeholder):void { ?>
    <form class="adm-filter" method="get" action="/">
        <input type="hidden" name="view" value="<?=e($view)?>">
        <label class="adm-field-search"><span class="adm-sr-only">Buscar registros</span><?=admin_icon('search')?><input name="q" value="<?=e($search)?>" maxlength="160" placeholder="<?=e($placeholder)?>"></label>
        <label class="adm-filter-select"><span class="adm-sr-only">Filtrar situação</span><select name="status"><option value="">Todas as situações</option><?php foreach($options as $k=>$label):?><option value="<?=e($k)?>" <?=$status===$k?'selected':''?>><?=e($label)?></option><?php endforeach?></select></label>
        <button class="btn primary" type="submit"><?=admin_icon('filter')?>Filtrar</button>
        <?php if($search!==''||$status!==''):?><a class="btn ghost" href="<?=e(admin_link($view))?>">Limpar</a><?php endif?>
    </form>
<?php }
function admin_empty(string $title,string $desc,string $icon='inbox'):void { ?>
    <div class="adm-empty"><span class="adm-empty-icon"><?=admin_icon($icon)?></span><strong><?=e($title)?></strong><p><?=e($desc)?></p></div>
<?php }
function admin_pager(string $view,int $page,int $last,int $total,int $shown,string $search='',string $status=''):void {
    $params=['q'=>$search,'status'=>$status];?>
    <div class="adm-pager"><span><?=admin_num($shown)?> registro(s) nesta página · <?=admin_num($total)?> no total</span><nav aria-label="Paginação"><?php if($page>1):?><a class="btn ghost" href="<?=e(admin_link($view,$params+['page'=>$page-1]))?>">Anterior</a><?php endif?><span>Página <?=admin_num($page)?> de <?=admin_num($last)?></span><?php if($page<$last):?><a class="btn ghost" href="<?=e(admin_link($view,$params+['page'=>$page+1]))?>">Próxima</a><?php endif?></nav></div>
<?php }
function admin_stats(array $items):void { ?>
    <div class="adm-kpis"><?php foreach($items as $item):?><a class="adm-kpi" href="<?=e($item['href'])?>"><div class="adm-kpi-head"><span class="adm-icon"><?=admin_icon($item['icon'])?></span><span class="adm-chevron"><?=admin_icon('arrow')?></span></div><div class="adm-kpi-value"><?=admin_num($item['value'])?></div><div class="adm-kpi-label"><?=e($item['label'])?></div><span class="adm-kpi-detail"><?=e($item['detail'])?></span></a><?php endforeach?></div>
<?php }
function admin_actions():void { ?>
    <nav class="adm-module-nav" aria-label="Atalhos administrativos">
        <?php foreach([['admin_clients','Clientes','clients'],['admin_plans','Planos','plans'],['admin_orders','Pedidos','orders'],['admin_support','Chamados','support']] as [$route,$label,$icon]):?>
        <a href="<?=e(admin_link($route))?>"><?=admin_icon($icon)?><span><?=e($label)?></span></a>
        <?php endforeach?>
    </nav>
<?php }
function admin_plan_fields(?array $plan=null):string {
    $p=$plan??[];
    return ($plan?'<input type="hidden" name="plan" value="'.e($p['id']).'">':'')
        .'<div class="adm-form-grid">'.field('Nome','name','text',(string)($p['name']??''),'required maxlength="80"')
        .field('Preço em reais','price','text',isset($p['price_cents'])?number_format((int)$p['price_cents']/100,2,',',''):'','inputmode="decimal" placeholder="Sob consulta"').'</div>'
        .'<label>Descrição<textarea name="description" required maxlength="800" rows="3">'.e($p['description']??'').'</textarea></label>'
        .'<label class="check-label"><input type="checkbox" name="active" '.((!$plan||$p['active'])?'checked':'').'> Disponível no portal</label>';
}
?>
<section class="admin-console" aria-label="Administração da plataforma">
<?php try {
if($view==='admin'):
    $clients=q("SELECT COUNT(*) total, COALESCE(SUM(status='active'),0) active_count, COALESCE(SUM(status='blocked'),0) blocked_count, COALESCE(SUM(plan_id IS NOT NULL),0) assigned_count FROM ph_users WHERE role='client'")->fetch();
    $planStats=q("SELECT COUNT(*) total, COALESCE(SUM(active=1),0) active_count FROM ph_plans")->fetch();
    $orderStats=q("SELECT COUNT(*) total, COALESCE(SUM(status='pending'),0) pending_count, COALESCE(SUM(status='approved'),0) approved_count, COALESCE(SUM(status='declined'),0) declined_count FROM ph_requests")->fetch();
    $ticketStats=q("SELECT COUNT(*) total, COALESCE(SUM(status='open'),0) open_count, COALESCE(SUM(status='closed'),0) closed_count FROM ph_tickets")->fetch();
    $recentOrders=q("SELECT r.id,r.created_at,r.status,u.name AS client,p.name AS plan FROM ph_requests r JOIN ph_users u ON u.id=r.user_id JOIN ph_plans p ON p.id=r.plan_id ORDER BY r.id DESC LIMIT 5")->fetchAll();
    $recentTickets=q("SELECT t.id,t.subject,t.status,t.created_at,u.name AS client FROM ph_tickets t JOIN ph_users u ON u.id=t.user_id ORDER BY t.id DESC LIMIT 5")->fetchAll();
    heading('ADMINISTRAÇÃO','Visão geral','Indicadores e operações da plataforma em um único painel.');
    admin_stats([
        ['icon'=>'clients','label'=>'Clientes','value'=>$clients['total'],'detail'=>admin_num($clients['active_count']).' ativos · '.admin_num($clients['blocked_count']).' bloqueados','href'=>admin_link('admin_clients')],
        ['icon'=>'plans','label'=>'Planos ativos','value'=>$planStats['active_count'],'detail'=>admin_num($planStats['total']).' cadastrados','href'=>admin_link('admin_plans')],
        ['icon'=>'orders','label'=>'Solicitações pendentes','value'=>$orderStats['pending_count'],'detail'=>admin_num($orderStats['approved_count']).' aprovadas','href'=>admin_link('admin_orders',['status'=>'pending'])],
        ['icon'=>'support','label'=>'Atendimentos abertos','value'=>$ticketStats['open_count'],'detail'=>admin_num($ticketStats['closed_count']).' encerrados','href'=>admin_link('admin_support',['status'=>'open'])],
    ]);
?>
    <section class="adm-panel adm-shortcuts"><div class="adm-panel-head"><div><h2>Acesso rápido</h2><p>Selecione uma rotina administrativa.</p></div></div><?php admin_actions();?></section>
    <div class="adm-dashboard-grid">
        <section class="adm-panel">
            <div class="adm-panel-head"><div><h2>Solicitações recentes</h2><p>Últimos pedidos de plano registrados.</p></div><a class="adm-link" href="<?=e(admin_link('admin_orders'))?>">Ver todas <?=admin_icon('arrow')?></a></div>
            <?php if(!$recentOrders):admin_empty('Nenhuma solicitação','Os pedidos aparecerão aqui quando forem registrados.','orders');else:?>
            <div class="adm-table-scroll"><table class="adm-table adm-dense"><thead><tr><th>Cliente / Plano</th><th>Data</th><th>Status</th></tr></thead><tbody>
            <?php foreach($recentOrders as $r):?><tr><td><strong class="adm-cell-title"><?=e($r['client'])?></strong><small class="adm-cell-note"><?=e($r['plan'])?></small></td><td class="adm-nowrap"><?=e(admin_date($r['created_at']))?></td><td><?=badge($r['status'])?></td></tr><?php endforeach?>
            </tbody></table></div><?php endif?>
        </section>
        <section class="adm-panel">
            <div class="adm-panel-head"><div><h2>Atendimentos recentes</h2><p>Chamados enviados pelos usuários.</p></div><a class="adm-link" href="<?=e(admin_link('admin_support'))?>">Ver todos <?=admin_icon('arrow')?></a></div>
            <?php if(!$recentTickets):admin_empty('Nenhum atendimento','Os novos chamados aparecerão aqui.','support');else:?>
            <div class="adm-table-scroll"><table class="adm-table adm-dense"><thead><tr><th>Assunto / Cliente</th><th>Data</th><th>Status</th></tr></thead><tbody>
            <?php foreach($recentTickets as $r):?><tr><td><strong class="adm-cell-title"><?=e($r['subject'])?></strong><small class="adm-cell-note"><?=e($r['client'])?></small></td><td class="adm-nowrap"><?=e(admin_date($r['created_at']))?></td><td><?=badge($r['status'])?></td></tr><?php endforeach?>
            </tbody></table></div><?php endif?>
        </section>
    </div>
    <section class="adm-panel adm-overview-strip"><span class="adm-icon"><?=admin_icon('shield')?></span><div><h2>Controle comercial</h2><p><?=admin_num($clients['assigned_count'])?> cliente(s) com plano atribuído. As solicitações são avaliadas manualmente; não existe cobrança automática habilitada.</p></div></section>
<?php elseif($view==='admin_clients'):
    $statuses=['active'=>'Ativas','blocked'=>'Bloqueadas']; [$search,$status]=admin_query_filter($statuses);
    $where=["u.role='client'"];$params=[];
    if($search!==''){$where[]='(u.name LIKE ? OR u.email LIKE ? OR p.name LIKE ?)';$params=array_merge($params,["%$search%","%$search%","%$search%"]);}
    if($status!==''){$where[]='u.status=?';$params[]=$status;}
    $from=' FROM ph_users u LEFT JOIN ph_plans p ON p.id=u.plan_id WHERE '.implode(' AND ',$where);
    $total=(int)q('SELECT COUNT(*)'.$from,$params)->fetchColumn();[$page,$last,$offset]=admin_page($total);
    $rows=q('SELECT u.id,u.name,u.email,u.status,u.created_at,p.name AS plan'.$from.' ORDER BY u.id DESC LIMIT 25 OFFSET '.$offset,$params)->fetchAll();
    heading('ADMINISTRAÇÃO','Clientes','Gerencie contas, situação e planos vinculados.');
?>
    <section class="adm-panel adm-add-plan"><details class="adm-details">
    <summary><span class="adm-icon"><?=admin_icon('plus')?></span><span><strong>Novo cliente</strong><small>Cadastro administrativo de uma conta.</small></span></summary>
    <div class="adm-details-body"><?php $opt='<option value="">Sem plano</option>';foreach(plans() as $p)$opt.='<option value="'.e($p['id']).'">'.e($p['name']).'</option>';
    echo form('client_create','<div class="adm-form-grid">'.field('Nome','name','text','','required maxlength="120"').field('E-mail','email','email','','required autocomplete="off"').field('Senha','password','password','','required autocomplete="new-password"').field('Confirmar','confirm','password','','required autocomplete="new-password"').'</div><label>Plano<select name="plan">'.$opt.'</select></label>','Cadastrar cliente');?></div>
    </details></section>

    <section class="adm-panel">
        <div class="adm-panel-head"><div><h2>Contas cadastradas</h2><p><?=admin_num($total)?> registro(s) encontrados</p></div><span class="adm-icon"><?=admin_icon('clients')?></span></div>
        <?php admin_filter('admin_clients',$search,$status,$statuses,'Nome, e-mail ou plano');?>
        <?php if(!$rows):admin_empty('Nenhuma conta encontrada','Tente ajustar os filtros ou aguarde novos cadastros.','clients');else:?>
        <div class="adm-table-scroll"><table class="adm-table"><thead><tr><th>Cliente</th><th>Plano</th><th>Cadastro</th><th>Situação</th><th>Ação</th></tr></thead><tbody>
        <?php foreach($rows as $r):?><tr><td><strong class="adm-cell-title"><?=e($r['name'])?></strong><small class="adm-cell-note"><?=e($r['email'])?></small></td><td><?=e($r['plan']??'Sem plano')?></td><td class="adm-nowrap"><?=e(admin_date($r['created_at']))?></td><td><?=badge($r['status'])?></td><td><div class="<?=$r['status']==='active'?'adm-danger':'adm-positive'?>"><?=form('client_status','<input type="hidden" name="id" value="'.e($r['id']).'"><input type="hidden" name="status" value="'.($r['status']==='active'?'blocked':'active').'">',$r['status']==='active'?'Bloquear':'Ativar')?></div></td></tr><?php endforeach?>
        </tbody></table></div><?php endif?>
        <?php admin_pager('admin_clients',$page,$last,$total,count($rows),$search,$status);?>
    </section>
<?php elseif($view==='admin_plans'):
    $statuses=['active'=>'Disponíveis','inactive'=>'Indisponíveis'];[$search,$status]=admin_query_filter($statuses);
    $where=['1=1'];$params=[];
    if($search!==''){$where[]='name LIKE ?';$params[]="%$search%";}
    if($status!==''){$where[]='active=?';$params[]=($status==='active'?1:0);}
    $from=' FROM ph_plans WHERE '.implode(' AND ',$where);
    $total=(int)q("SELECT COUNT(*)".$from,$params)->fetchColumn();[$page,$last,$offset]=admin_page($total,12);
    $rows=q('SELECT id,name,description,price_cents,active'.$from.' ORDER BY sort_order,id LIMIT 12 OFFSET '.$offset,$params)->fetchAll();
    heading('ADMINISTRAÇÃO','Planos','Cadastre modalidades, defina valores e controle a disponibilidade.');
?>
    <section class="adm-panel adm-add-plan">
        <details class="adm-details">
            <summary><span class="adm-icon"><?=admin_icon('plus')?></span><span><strong>Cadastrar novo plano</strong><small>Defina o valor e os recursos do plano.</small></span></summary>
            <div class="adm-details-body"><?=form('plan_save',admin_plan_fields(),'Cadastrar plano')?></div>
        </details>
    </section>
    <section class="adm-panel">
        <div class="adm-panel-head"><div><h2>Planos cadastrados</h2><p><?=admin_num($total)?> registro(s) encontrados</p></div><span class="adm-icon"><?=admin_icon('plans')?></span></div>
        <?php admin_filter('admin_plans',$search,$status,$statuses,'Nome do plano');?>
        <?php if(!$rows):admin_empty('Nenhum plano encontrado','Cadastre um plano ou ajuste os filtros.','plans');else:?>
        <div class="adm-plan-grid">
        <?php foreach($rows as $p):?><article class="adm-plan">
            <div class="adm-plan-top"><span class="adm-icon"><?=admin_icon('plans')?></span><?php if($p['active']):?><span class="badge active">Disponível</span><?php else:?><span class="badge closed">Indisponível</span><?php endif?></div>
            <h3><?=e($p['name'])?></h3><p><?=e($p['description'])?></p><strong class="adm-price"><?=e(money($p['price_cents']===null?null:(string)$p['price_cents']))?></strong>
            <details class="adm-details adm-plan-edit"><summary><span><strong>Editar plano</strong></span></summary><div class="adm-details-body"><?=form('plan_save',admin_plan_fields($p),'Salvar alterações')?></div></details>
        </article><?php endforeach?>
        </div><?php endif?>
        <?php admin_pager('admin_plans',$page,$last,$total,count($rows),$search,$status);?>
    </section>
<?php elseif($view==='admin_orders'):
    $statuses=['pending'=>'Pendentes','approved'=>'Aprovadas','declined'=>'Recusadas'];[$search,$status]=admin_query_filter($statuses);
    $where=['1=1'];$params=[];
    if($search!==''){$where[]='(u.name LIKE ? OR p.name LIKE ?)';$params=["%$search%","%$search%"];}
    if($status!==''){$where[]='r.status=?';$params[]=$status;}
    $from=' FROM ph_requests r JOIN ph_users u ON u.id=r.user_id JOIN ph_plans p ON p.id=r.plan_id WHERE '.implode(' AND ',$where);
    $total=(int)q('SELECT COUNT(*)'.$from,$params)->fetchColumn();[$page,$last,$offset]=admin_page($total);
    $rows=q('SELECT r.id,r.status,r.created_at,r.decided_at,u.name AS client,p.name AS plan'.$from.' ORDER BY r.id DESC LIMIT 25 OFFSET '.$offset,$params)->fetchAll();
    heading('ADMINISTRAÇÃO','Solicitações','Avalie os pedidos de contratação. Não há cobrança automática.');
?>
    <section class="adm-panel">
        <div class="adm-panel-head"><div><h2>Pedidos de plano</h2><p><?=admin_num($total)?> registro(s) encontrados</p></div><span class="adm-icon"><?=admin_icon('orders')?></span></div>
        <?php admin_filter('admin_orders',$search,$status,$statuses,'Cliente ou plano');?>
        <?php if(!$rows):admin_empty('Nenhum pedido encontrado','Novos pedidos aparecerão aqui.','orders');else:?>
        <div class="adm-table-scroll"><table class="adm-table"><thead><tr><th>Pedido</th><th>Cliente / Plano</th><th>Data</th><th>Situação</th><th>Ações</th></tr></thead><tbody>
        <?php foreach($rows as $r):?><tr><td class="adm-id">#<?=e($r['id'])?></td><td><strong class="adm-cell-title"><?=e($r['client'])?></strong><small class="adm-cell-note"><?=e($r['plan'])?></small></td><td class="adm-nowrap"><?=e(admin_date($r['created_at']))?></td><td><?=badge($r['status'])?></td><td><?php if($r['status']==='pending'):?><div class="adm-action-row"><div class="adm-positive"><?=form('request_update','<input type="hidden" name="id" value="'.e($r['id']).'"><input type="hidden" name="decision" value="approved">','Aprovar')?></div><div class="adm-danger"><?=form('request_update','<input type="hidden" name="id" value="'.e($r['id']).'"><input type="hidden" name="decision" value="declined">','Recusar')?></div></div><?php else:?><span class="adm-cell-note">Decidido em <?=e(admin_date($r['decided_at']))?></span><?php endif?></td></tr><?php endforeach?>
        </tbody></table></div><?php endif?>
        <?php admin_pager('admin_orders',$page,$last,$total,count($rows),$search,$status);?>
    </section>
<?php elseif($view==='admin_support'):
    $statuses=['open'=>'Abertos','closed'=>'Encerrados'];[$search,$status]=admin_query_filter($statuses);
    $where=['1=1'];$params=[];
    if($search!==''){$where[]='(t.subject LIKE ? OR u.name LIKE ?)';$params=["%$search%","%$search%"];}
    if($status!==''){$where[]='t.status=?';$params[]=$status;}
    $from=' FROM ph_tickets t JOIN ph_users u ON u.id=t.user_id WHERE '.implode(' AND ',$where);
    $total=(int)q('SELECT COUNT(*)'.$from,$params)->fetchColumn();[$page,$last,$offset]=admin_page($total);
    $rows=q('SELECT t.id,t.subject,t.message,t.reply,t.status,t.created_at,t.updated_at,u.name AS client'.$from.' ORDER BY t.id DESC LIMIT 25 OFFSET '.$offset,$params)->fetchAll();
    heading('ADMINISTRAÇÃO','Atendimentos','Gerencie chamados de suporte e responda aos clientes.');
?>
    <section class="adm-panel">
        <div class="adm-panel-head"><div><h2>Central de chamados</h2><p><?=admin_num($total)?> registro(s) encontrados</p></div><span class="adm-icon"><?=admin_icon('support')?></span></div>
        <?php admin_filter('admin_support',$search,$status,$statuses,'Assunto ou cliente');?>
        <?php if(!$rows):admin_empty('Nenhum atendimento encontrado','Os chamados enviados aparecerão aqui.','support');else:?>
        <div class="adm-ticket-list">
        <?php foreach($rows as $r):?><details class="adm-details adm-ticket">
            <summary><span class="adm-icon"><?=admin_icon('support')?></span><span class="adm-ticket-title"><strong><?=e($r['subject'])?></strong><small>#<?=e($r['id'])?> · <?=e($r['client'])?> · <?=e(admin_date($r['created_at']))?></small></span><?=badge($r['status'])?></summary>
            <div class="adm-details-body"><div class="adm-message"><strong>Mensagem do atendimento</strong><p><?=nl2br(e($r['message']))?></p></div>
                <?=form('ticket_reply','<input type="hidden" name="id" value="'.e($r['id']).'"><label>Resposta<textarea name="reply" required maxlength="4000" rows="4">'.e($r['reply']??'').'</textarea></label><label>Situação<select name="status"><option value="open" '.($r['status']==='open'?'selected':'').'>Aberto</option><option value="closed" '.($r['status']==='closed'?'selected':'').'>Encerrado</option></select></label>','Salvar resposta')?>
            </div>
        </details><?php endforeach?>
        </div><?php endif?>
        <?php admin_pager('admin_support',$page,$last,$total,count($rows),$search,$status);?>
    </section>
<?php endif;
} catch(Throwable $x) { ?>
    <div class="adm-panel"><div class="adm-empty"><span class="adm-empty-icon"><?=admin_icon('inbox')?></span><strong>Não foi possível carregar esta rotina.</strong><p>Confira a configuração da plataforma e tente novamente.</p><a class="btn ghost" href="<?=e(admin_link($view))?>">Recarregar</a></div></div>
<?php } ?>
</section>
