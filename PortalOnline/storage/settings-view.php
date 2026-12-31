<?php
declare(strict_types=1);
require_once __DIR__.'/settings-permissions-view.php';
// Shared native shell silhouettes (PatyHubPremium/web/app.js: configIcons,
// navGroups). Static SVG only; no remote markup or external images.
function sv_icon(string $key):string {
 $paths=[
  'assistente'=>'<path d="m12 2 2.7 7.3L22 12l-7.3 2.7L12 22l-2.7-7.3L2 12l7.3-2.7L12 2Z"/>',
  'aparencia'=>'<path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6Z"/><circle cx="12" cy="12" r="2.5"/>',
  'voz'=>'<rect x="9" y="3" width="6" height="12" rx="3"/><path d="M5 11v1a7 7 0 0 0 14 0v-1M12 19v3M9 22h6"/>',
  'instrucoes'=>'<path d="m14 5 5 5M4 20l5-1L20 8l-5-5L4 14l-1 6Z"/>',
  'portal'=>'<circle cx="12" cy="6" r="3"/><circle cx="5" cy="18" r="3"/><circle cx="19" cy="18" r="3"/><path d="M12 9v3m-7 3v-3h14v3"/>',
  'provedores'=>'<rect x="3" y="4" width="18" height="6" rx="1.8"/><rect x="3" y="14" width="18" height="6" rx="1.8"/><path d="M6 7h.01M6 17h.01M10 7h7M10 17h7"/>',
  'recursos'=>'<path d="M12 3v12m-5-5 5 5 5-5M4 17v4h16v-4"/>',
  'memoria'=>'<path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5"/>',
  'piloto'=>'<path d="m12 3 8 4v5c0 4-3 7-8 9-5-2-8-5-8-9V7l8-4Z"/><path d="m9 12 2 2 4-4"/>',
  'fila'=>'<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  'agentes'=>'<path d="M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M22 21v-2a4 4 0 0 0-3-3.9"/><circle cx="10" cy="7" r="4"/><path d="M16 3.3a4 4 0 0 1 0 7.4"/>',
  'windows'=>'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M6 6.5h.01M9 6.5h.01"/>',
  'seguranca'=>'<circle cx="7.5" cy="13" r="4.5"/><path d="m11 10 8-8 3 3-3 3-2-2m-1 3 2 2"/>',
  'desinstalar'=>'<path d="M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7"/>',
  'metas'=>'<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  'monitoramento'=>'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  'entrada'=>'<path d="M20 11.5a8 8 0 0 1-8 8 9.7 9.7 0 0 1-3.2-.6L4 21l1.3-4.6A8 8 0 1 1 20 11.5Z"/><path d="M8 11.5h.01M12 11.5h.01M16 11.5h.01"/>',
  'pesquisa'=>'<circle cx="10.5" cy="10.5" r="6"/><path d="m15 15 4 4"/>',
  'espacos'=>'<path d="M3 6h7l2 3h9v11H3z"/>',
  'estudio'=>'<path d="M6 3h8l4 4v14H6zM14 3v5h4M9 13h6M9 17h6"/>',
  'armazenamento'=>'<path d="M3 6h7l2 3h9v11H3z"/>',
  'aprovacoes'=>'<path d="m5 12 4 4L19 6"/>',
  'auditoria'=>'<path d="m12 3 8 4v5c0 4-3 7-8 9-5-2-8-5-8-9V7l8-4Z"/><path d="m9 12 2 2 4-4"/>',
  'plus'=>'<path d="M12 5v14M5 12h14"/>','check'=>'<path d="m5 12 4 4L19 6"/>',
  'refresh'=>'<path d="M20 7v5h-5M4 17v-5h5"/><path d="M6 8a7 7 0 0 1 11-2l3 6m-16 0 3 6a7 7 0 0 0 11-2"/>',
  'robot'=>'<rect x="4" y="7" width="16" height="13" rx="3"/><path d="M12 3v4M8 12h.01M16 12h.01M9 16h6M2 11v5M22 11v5"/>',
  'info'=>'<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>'
 ];
 $paths['modelos']=$paths['provedores'];$paths['filapermissoes']=$paths['piloto'];
 return '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'.($paths[$key]??$paths['assistente']).'</svg>';
}
function sv_input(string $name,string $label,mixed $value,string $type='text',string $extra=''):void{echo '<label>'.e($label).'<input name="'.e($name).'" type="'.e($type).'" value="'.e($value).'" '.$extra.'></label>';}
function sv_select(string $name,string $label,mixed $value,array $options,bool $nullable=false):void{echo '<label>'.e($label).'<select name="'.e($name).'"'.($nullable?' data-nullable="1"':'').'>';foreach($options as $key=>$text)echo '<option value="'.e($key).'"'.((string)$key===(string)$value?' selected':'').'>'.e($text).'</option>';echo '</select></label>';}
function sv_check(string $name,string $label,bool $value,bool $disabled=false):void{echo '<label class="toggle"><input type="checkbox" name="'.e($name).'"'.($value?' checked':'').($disabled?' disabled':'').'>'.e($label).'</label>';}
function sv_hidden(string $name,string $value):void{echo '<input type="hidden" name="'.e($name).'" value="'.e($value).'">';}
function sv_area(string $name,string $label,string $text,int $rows=4,bool $lines=false,int $max=0):void{echo '<label>'.e($label).'<textarea name="'.e($name).'" rows="'.$rows.'"'.($lines?' data-lines="1"':'').($max>0?' maxlength="'.$max.'"':'').'>'.e($text).'</textarea></label>';}
function sv_choices(string $name,string $value,array $options,string $label=''):void {
 echo '<div class="drawer-choice-list" role="group" aria-label="'.e($label?:$name).'">';
 sv_hidden($name,$value);
 foreach($options as $key=>$row){[$title,$description]=is_array($row)?array_pad($row,2,''):[$row,''];$active=$key===$value;echo '<button type="button" class="drawer-choice'.($active?' active':'').'" data-setting-choice="'.e($name).'" data-setting-value="'.e($key).'" aria-pressed="'.($active?'true':'false').'"><strong>'.e($title).'</strong>'.($description!==''?'<small>'.e($description).'</small>':'').'</button>';}
 echo '</div>';
}
function sv_colors(string $value):void {
 echo '<div class="theme-picks" role="group" aria-label="Cor da Paty">';sv_hidden('theme',$value);
 foreach(['teal'=>'Turquesa','blue'=>'Azul','violet'=>'Violeta','amber'=>'Âmbar','rose'=>'Rosa'] as $key=>$title)echo '<button type="button" class="theme-pick theme-'.e($key).'" data-setting-choice="theme" data-setting-value="'.e($key).'" title="'.e($title).'" aria-label="'.e($title).'" aria-pressed="'.($key===$value?'true':'false').'"></button>';
 echo '</div>';
}
function sv_appearance_form(array $a,array $editable):void {
 sv_form('appearance');
 foreach($a as $key=>$value)if(!in_array($key,$editable,true)){echo '<input type="hidden" name="'.e($key).'" value="'.e($value).'"'.($key==='rate'?' data-number="1"':'').'>';}
}
function sv_permission_row(string $label,string $description,string $state,bool $active,string $attr=''):void{
 echo '<div class="permission-row"><div class="permission-copy"><strong>'.e($label).'</strong>'.($description!==''?'<small>'.e($description).'</small>':'').'</div><div class="permission-actions"><span class="permission-state'.($active?' granted':'').'" '.$attr.'>'.e($state).'</span></div></div>';
}
function sv_provider_status(array $p):string{
 if(($p['connection_status']??'')==='pending')return 'Inativa · teste pendente';
 if(($p['connection_status']??'')==='tested')return 'Teste aprovado';
 return !empty($p['has_secret'])||!empty($p['model'])?'Configurada':'Não configurada';
}
function sv_provider_model(array $p):string{return $p['model_mode']==='auto'?'Automático · '.($p['model']?:'a definir'):($p['model']?:'Não definido');}
function sv_resource_label(string $state):string{
 return ['ready'=>'Pronto','available'=>'Disponível','pending'=>'Pendente','installing'=>'Instalando','not_prepared'=>'Não instalado','unsupported'=>'Não compatível','insufficient_resources'=>'Recursos insuficientes','offline'=>'Serviço offline','not_installed'=>'Não instalado','needs_model'=>'Falta o modelo','unavailable'=>'Indisponível','needs_configuration'=>'Falta configurar','verification_failed'=>'Falha no teste','needs_attention'=>'Requer revisão'][$state]??'Estado não reconhecido';
}
function sv_form(string $section):void {echo '<form class="setting-form" data-section="'.e($section).'">';}
function sv_save(bool $ready,string $label='Salvar',bool $danger=false,bool $capable=true):void {echo '<button type="submit" class="save'.($danger?' danger':'').'" data-capable="'.($capable?'1':'0').'"'.(!$ready||!$capable?' disabled':'').'>'.sv_icon('check').e($label).'</button>';}
function sv_end(bool $ready,string $label='Salvar',bool $danger=false,bool $capable=true):void {sv_save($ready,$label,$danger,$capable);echo '</form>';}
function sv_job_label(?array $j):string{if(!$j)return 'Nenhuma alteração pendente';if(in_array($j['delivery'],['pending','sent'],true))return 'Aguardando o computador';if(in_array($j['delivery'],['rejected','expired','cancelled'],true))return 'Envio não concluído';return match($j['job_status']){'completed','success','applied'=>'Alteração aplicada','failed','error'=>'Alteração não aplicada','conflict'=>'Conflito: configuração local mudou','interrupted','interrompida'=>'Alteração interrompida',default=>'Alteração em andamento'};}
$settingsEmbedded=$settingsEmbedded??false;$settingsDirectGroup=$settingsDirectGroup??'';$settingsContext=$settingsContext??($settingsDirectGroup?:'settings');$settingsTitle=['fila'=>'Fila','modelos'=>'Modelos','filapermissoes'=>'Permissões','agentes'=>'Agentes','recursos'=>'Recursos','memoria'=>'Memória','trabalho'=>'Trabalho','conhecimento'=>'Conhecimento','controle'=>'Controle'][$settingsContext]??'Configurações';$allTabs=['assistente'=>'Assistente','aparencia'=>'Aparência','voz'=>'Voz','instrucoes'=>'Instruções','provedores'=>'Provedores','recursos'=>'Recursos','memoria'=>'Memória','piloto'=>'Permissões','seguranca'=>'Segurança','desinstalar'=>'Desinstalar','fila'=>'Fila','modelos'=>'Modelos','filapermissoes'=>'Permissões','agentes'=>'Agentes','metas'=>'Metas','monitoramento'=>'Monitoramento','entrada'=>'Entrada','pesquisa'=>'Pesquisa','espacos'=>'Espaços','estudio'=>'Estúdio','armazenamento'=>'Armazenamento','aprovacoes'=>'Aprovações','auditoria'=>'Auditoria'];$contextTabs=['settings'=>['assistente','aparencia','voz','instrucoes','provedores','recursos','memoria','piloto','seguranca','desinstalar'],'fila'=>['fila','modelos','filapermissoes'],'trabalho'=>['agentes','metas','monitoramento','entrada'],'conhecimento'=>['pesquisa','espacos','estudio','armazenamento'],'controle'=>['aprovacoes','auditoria']];$shownTabs=[];foreach($contextTabs[$settingsContext]??array_keys($allTabs) as $key)$shownTabs[$key]=$allTabs[$key];
$back=($_GET['from']??'')==='mobile'?'/mobile/chat.php?device='.$id:'/?view=operation&device='.$id;$providerChoices=[''=>'Automático'];foreach($values['providers']??[] as $p)$providerChoices[$p['id']]=$p['name'];
?><?php if(!$settingsEmbedded):?><!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="theme-color" content="#07131c"><title>PatyHub · <?=e($settingsTitle)?></title><link rel="stylesheet" href="/device-settings.css?v=435"><?php if(($_GET['from']??'')==='mobile'):?><link rel="stylesheet" href="/mobile/native.css?v=432"><script src="/mobile/panel.js?v=432" defer></script><?php endif?><link rel="icon" href="/?brand=ico"><script src="/device-settings.js?v=435" defer></script></head>
<body class="settings-page<?=($_GET['from']??'')==='mobile'?' mobile-settings':''?>"><?php endif?><<?= $settingsEmbedded?'div':'main'?> id="settings-app" class="<?=$settingsEmbedded?'embedded-settings':''?>" data-direct-group="<?=e($settingsDirectGroup)?>" data-url="<?=e(settings_page_url((int)$id).(in_array($settingsContext,['trabalho','conhecimento','controle'],true)?'&group='.$settingsContext:''))?>" data-context="<?=e($settingsContext)?>" data-csrf="<?=e($_SESSION['csrf'])?>" data-revision="<?=e($cache['revision']??'')?>" data-instruction-revision="<?=e($cache['instruction_revision']??'')?>" data-ready="<?=$ready?'1':'0'?>" data-busy="<?=$busy?'1':'0'?>" data-full="<?=$full?'1':'0'?>">
<?php if(!$settingsEmbedded):?><header class="top"><a href="<?=e($back)?>" class="back" aria-label="Voltar">‹</a><img src="/?brand=192" alt="" width="40" height="40"><div><h1><?=e($settingsTitle)?></h1><p><?=e($d['name'])?> · <?=acc_online($d)?'Online':'Offline'?> · <?=e($d['client_version']?:'Versão não informada')?></p></div><?php if(($_GET['from']??'')==='mobile')mobile_settings_menu((int)$id,$settingsContext);?><a class="reload" href="<?=e(settings_page_url((int)$id).(($_GET['from']??'')==='mobile'?'&from=mobile':'').(in_array($settingsContext,['trabalho','conhecimento','controle'],true)?'&group='.$settingsContext:''))?>">Atualizar</a></header>
<?php endif?>
<?php if($settingsDirectGroup===''):?><nav class="sections settings-tabs page-tabs" aria-label="Categorias"><?php foreach($shownTabs as $key=>$label):?><button type="button" data-settings-tab="<?=e($key)?>" aria-pressed="false"><?=sv_icon($key)?><span class="page-tab-label"><?=e($label)?></span></button><?php endforeach?></nav><?php endif?>
<div class="settings-content-scroll" tabindex="0" aria-label="<?=e($settingsTitle)?>">
<section class="status <?=$job?'':'status-compact'?>" aria-live="polite"><strong id="settings-status"><?=e(sv_job_label($job?:null))?></strong><p id="settings-detail"><?=e($job?trim(implode(' · ',array_filter([$job['section']??'',$job['progress']??'',$job['message']??'',$job['error']??'',$job['result']??'']))):'As alterações são executadas pela Central deste computador e confirmadas após o retorno.')?></p><p id="settings-progress" hidden></p><button class="sv-secondary status-reload" type="button" data-settings-refresh><?=sv_icon('refresh')?>Atualizar configuração</button></section>

<?php
// The work snapshot is independently authorized. It supplies counts only for
// these private workbench areas, never underlying paths, names or content.
$workMirror=null;
if(in_array($settingsContext,['trabalho','conhecimento','controle'],true)&&function_exists('work_read')){
 try{$workMirror=work_read($d);}catch(Throwable){}
}
$workMetrics=[
 'metas'=>['goals'=>'Metas registradas'],
 'monitoramento'=>['watches'=>'Monitoramentos registrados'],
 'entrada'=>['inbox'=>'Itens na Entrada'],
 'espacos'=>['spaces'=>'Espaços registrados'],
 'estudio'=>['artifacts'=>'Artefatos registrados'],
 'aprovacoes'=>['approvals'=>'Aprovações registradas','pending_actions'=>'Ações pendentes'],
 'auditoria'=>['audit_entries'=>'Registros de auditoria']
];
$localOnly=[
 'modelos'=>['Modelos','A seleção de provedores e modelos fica em Configurações → Provedores.','A ordem da fila e as autorizações de modelos continuam sob controle da Central instalada.'],
 'filapermissoes'=>['Permissões da fila','Na Central, abra Configurações → Permissões → Autonomia.','O portal pode acompanhar trabalhos autorizados, mas não concede trabalho autônomo nem novas pastas.'],
 'metas'=>['Metas','Na Central, use Trabalho → Metas para criar objetivos recorrentes e intervalos.','O catálogo detalhado de metas permanece local. Envie uma tarefa pontual pela Central.'],
 'monitoramento'=>['Monitoramento','Na Central, use Trabalho → Monitoramento para registrar páginas HTTPS e intervalos.','As páginas monitoradas e seus resultados permanecem no computador.'],
 'entrada'=>['Entrada','Na Central, use Trabalho → Entrada para revisar e encaminhar itens à fila.','O conteúdo da Entrada permanece local; use Tarefas para enviar uma tarefa remota.'],
 'pesquisa'=>['Pesquisa','Na Central, use Conhecimento → Pesquisa para pesquisar/analisar ou extrair dados de CSV.','As perguntas, extratores e resultados locais não são espelhados no portal.'],
 'espacos'=>['Espaços','Na Central, use Conhecimento → Espaços para notas, tarefas e convites.','Os espaços e links privados não fazem parte da sincronização remota.'],
 'estudio'=>['Estúdio','Na Central, use Conhecimento → Estúdio para gerar, editar ou baixar artefatos.','PDF, Excel, Word e apresentações podem ser produzidos em tarefas autorizadas; os arquivos do Estúdio não são expostos aqui.'],
 'armazenamento'=>['Armazenamento','Na Central, use Conhecimento → Armazenamento para analisar uma missão com leitura autorizada.','A análise de arquivos e duplicados permanece local; caminhos e conteúdo não são compartilhados pelo portal.'],
 'aprovacoes'=>['Aprovações','Na Central, abra Controle → Aprovações para analisar o conteúdo e confirmar cada ação proposta.','O portal não amplia permissões nem aprova arquivos ou ações locais sem o protocolo específico.'],
 'auditoria'=>['Auditoria','Na Central, abra Controle → Auditoria para consultar a linha do tempo e exportar os registros.','O histórico detalhado fica no computador; somente a contagem pode ser sincronizada.'],
 'desinstalar'=>['Desinstalar','Na Central, use Configurações → Desinstalar e confirme a operação no próprio Windows.','A desinstalação remota e a eliminação de dados locais não estão autorizadas neste portal.']
];
foreach($localOnly as $localTab=>[$title,$localPath,$localInfo]):?>
<section class="card settings-local-only" data-settings-group="<?=e($localTab)?>" data-work-area="1"><div class="cardtitle"><div class="sv-avatar"><?=sv_icon($localTab)?></div><div><h2><?=e($title)?></h2><span class="sv-badge">Controle local</span></div></div><?php if(isset($workMetrics[$localTab])):?><div data-work-summary>
<?php if(is_array($workMirror)&&is_array($workMirror['summary']??null)):?><div class="sv-metrics"><?php foreach($workMetrics[$localTab] as $k=>$label):if(!isset($workMirror['summary'][$k])||!is_int($workMirror['summary'][$k])||$workMirror['summary'][$k]<0)continue;?><div class="sv-metric" data-work-metric="<?=e($k)?>"><small><?=e($label)?></small><strong><?=e($workMirror['summary'][$k])?></strong></div><?php endforeach?></div><p data-work-fresh><?=!empty($workMirror['stale'])?'Último resumo recebido · Central offline ou desatualizada.':'Resumo sincronizado pela Central.'?> Os registros detalhados ficam no computador.</p>
<?php else:?><p class="settings-scope-note">Resumo ainda não sincronizado. Autorize o espelhamento do trabalho na Central Windows para consultar contagens quando disponíveis.</p><?php endif?></div>
<?php endif?><p><?=e($localPath)?></p><p><?=e($localInfo)?></p>
</section><?php endforeach?>
<section class="card permission-card" id="permissoes" data-settings-group="piloto"><h2>Portal</h2><div class="permission-panel">
<?php $permissions=['allow_chat'=>['Conversa','Enviar mensagens de texto neste computador'],'allow_history'=>['Histórico','Consultar conversas sincronizadas'],'allow_settings'=>['Configurações','Editar os ajustes sincronizados autorizados'],'allow_update'=>['Atualizações','Solicitar atualização autorizada da Central'],'allow_mission'=>['Tarefas','Enviar tarefas à Central'],'allow_computer'=>['Piloto','Executar somente no alcance autorizado'],'allow_task_control'=>['Controle de tarefas','Pausar, retomar e cancelar somente tarefas iniciadas pelo portal neste computador']];
foreach($permissions as $key=>[$label,$description])sv_permission_row($label,$description,!empty($d[$key])?'Ativo':'Desativado',!empty($d[$key]),'data-permission-state="'.e($key).'"');
$extraPermissions=['allow_work'=>['Sincronização do trabalho','Consultar o painel, tarefas, fila, modelos e equipe autorizados'],'allow_work_control'=>['Comandos do trabalho','Enviar e controlar tarefas e modelos dentro das permissões desta Central'],'allow_power'=>['Energia e sessão','Bloquear, desligar ou reiniciar este Windows pelo portal']];$extraPermissionStates=settings_portal_extra_permissions($d);
foreach($extraPermissions as $key=>[$label,$description]){$state=$extraPermissionStates[$key];sv_permission_row($label,$description,settings_portal_permission_label($state),$state==='active','data-permission-extra="'.e($key).'"');} ?>
</div><p>Autorizações vigentes informadas pelo computador, atualizadas automaticamente. “Não confirmado” não significa autorização concedida. Os controles de Energia e sessão ficam no Painel. Novas autorizações e revogações são controladas na Central<?=!empty($d['paused'])?' · acesso remoto pausado':''?>.</p></section>
<section class="card settings-local-only" data-settings-group="seguranca"><div class="cardtitle"><div class="sv-avatar"><?=sv_icon('seguranca')?></div><div><h2>Segurança</h2><span class="sv-badge">Login local</span></div></div>
<?php if($cache):sv_permission_row('Login local','Senha da Central Windows',!empty($values['security']['enabled'])?'Ativo':'Desativado',!empty($values['security']['enabled']));else:?><p>O estado do login local ainda não foi sincronizado.</p><?php endif?>
<p>Abra Configurações → Segurança na Central Windows para configurar a senha local. Nenhuma senha é enviada ao portal.</p></section>
<?php if(!$cache):?><section class="card" data-settings-group="<?=e($settingsContext==='settings'?'all':'agentes')?>"><h2>Configuração não sincronizada</h2><?php if(empty($d['client_version'])||version_compare($d['client_version'],'4.0.18','<')):?><p>Este computador ainda está na versão <?=e($d['client_version']?:'não informada')?>. Atualize a Central para 4.0.18 ou posterior para liberar todos os ajustes remotos disponíveis.</p><?php endif?><?php if(empty($d['allow_settings'])):?><p>No computador, abra <strong>Configurações → Permissões</strong>. Autorize uma vez para editar as instruções, a aparência, a voz e os demais ajustes sincronizados daqui.</p><?php else:?><p>Aguarde a Central enviar as configurações e toque em Atualizar.</p><?php endif?><p>O portal não recebe chaves de API, senhas ou credenciais.</p><a href="<?=e(($_GET['from']??'')==='mobile'?mobile_route('computers',(int)$id):'/?view=devices&device='.(int)$id)?>" class="link">Atualização do computador</a> · <a href="<?=e($back)?>" class="link">Voltar à Central</a></section>
<?php else:?>

<?php if(!$ready):?><p class="banner">Configurações em modo de consulta enquanto o computador estiver offline, pausado ou com uma alteração pendente.</p><?php endif?>
<section class="card" id="personalidade" data-settings-group="instrucoes"><h2>Instruções da Paty</h2><p>As instruções são sincronizadas integralmente somente com tua autorização. Não inclua senhas, chaves ou dados que não queira compartilhar com o portal.</p><p id="instruction-progress"><?=e((int)$cache['instruction_received'])?> de <?=e((int)$cache['instruction_total'])?> bytes sincronizados</p><?php if($full):sv_form('instructions');sv_area('text','Escreva do seu jeito',(string)$cache['instruction_text'],14);sv_end($ready,'Salvar instruções');else:?><p class="banner">Aguarde a sincronização completa antes de editar.</p><?php endif?></section>
<?php $a=$values['appearance'];sv_appearance_form($a,['brainMode']);?>
<section class="drawer-section card" id="modo-assistente" data-settings-group="assistente"><h2>Assistente</h2><p class="muted">Escolhe como a Paty conversa contigo.</p><?php sv_choices('brainMode',$a['brainMode'],['auto'=>['Automático','IA local primeiro; online só com autorização'],'local'=>['Somente local','Usa modelos preparados no computador'],'online'=>['Online','Usa as contas que tu conectou']],'IA principal');sv_save($ready);?></section></form>
<section class="drawer-section card" id="assistente" data-settings-group="assistente"><h2>IA local</h2>
<div class="local-bootstrap"><strong>Preparação automática</strong><span><?=!empty($values['local']['auto_prepare'])?'Ativada':'Desativada'?> · <?=e($values['local']['model']?:'Nenhum modelo confirmado')?></span>
<?php sv_form('bootstrap');?><input type="hidden" name="auto_prepare" data-boolean="1" value="<?=$values['local']['auto_prepare']?'false':'true'?>"><?php sv_end($ready,$values['local']['auto_prepare']?'Desativar preparação automática':'Ativar preparação automática');?></div>
<?php sv_form('local_model');$mods=$values['local']['models'];sv_select('model','Modelo local',$values['local']['model'],$mods?array_combine($mods,$mods):[''=>'Nenhum modelo instalado']);sv_end($ready,'Salvar modelo',capable:count($mods)>0);?>
</section>
<?php sv_appearance_form($a,['look','theme']);?>
<section class="drawer-section card" id="aparencia" data-settings-group="aparencia"><h2>Aparência</h2><?php sv_choices('look',$a['look'],['orb'=>'Nuvem neural','humanoid'=>'Humanoide holográfico'],'Visual');sv_colors($a['theme']);sv_save($ready);?></section></form>
<?php sv_appearance_form($a,['voiceMode','localVoice','realtimeVoice','voiceStyle','voiceMaturity','rate']);?>
<section class="drawer-section card" id="voz" data-settings-group="voz"><h2>Voz</h2><h3>Modo de voz</h3><?php sv_choices('voiceMode',$a['voiceMode'],['local'=>['Voz local','Funciona offline; três vozes brasileiras.'],'realtime'=>['Conversar em tempo real','Voz OpenAI; exige conta API direta e autorização.']],'Modo de voz');?>
<div data-voice-panel="local" <?=$a['voiceMode']==='local'?'':'hidden'?>><?php sv_select('localVoice','Voz',$a['localVoice'],['pf_dora'=>'Dora · feminina','pm_alex'=>'Alex · masculina','pm_santa'=>'Santa · masculina']);?></div>
<div data-voice-panel="realtime" <?=$a['voiceMode']==='realtime'?'':'hidden'?>><?php $rv=array_combine($r=['marin','cedar','alloy','ash','ballad','coral','echo','sage','shimmer','verse'],array_map('ucfirst',$r));sv_select('realtimeVoice','Voz',$a['realtimeVoice'],$rv);?></div>
<?php sv_select('voiceStyle','Tom de conversa',$a['voiceStyle'],['natural'=>'Natural','warm'=>'Acolhedora','calm'=>'Calma','direct'=>'Direta','energetic'=>'Animada']);sv_select('voiceMaturity','Estilo adulto (linguagem)',$a['voiceMaturity'],['neutral'=>'Neutra','young_adult'=>'Adulto jovem','mature_adult'=>'Adulto maduro']);?>
<p>O estilo ajusta a conversa; não simula idade real nem altera o timbre escolhido.</p>
<label>Velocidade da voz <strong data-rate-label><?=e(number_format((float)$a['rate'],2,'.',''))?>×</strong><input name="rate" type="range" min="0.75" max="1.5" step="0.05" value="<?=e($a['rate'])?>" data-number="1"></label>
<p>A amostra da voz é reproduzida na Central Windows; o portal não ativa o microfone nem a câmera remotamente.</p><?php sv_save($ready);?></section></form>
<section class="card" id="windows" data-settings-group="piloto"><h2>Inicialização</h2><?php $s=$values['startup'];sv_form('startup');sv_check('enabled','Iniciar com o Windows',$s['enabled']);?><p><?=e($s['status'])?></p><?php sv_end($ready,capable:$s['available']);?></section>
<section class="card" id="provedores" data-settings-group="provedores"><div class="panel-head"><h2>Contas</h2></div><p>Chaves e novas contas ficam na Central local (Configurações → Provedores → Adicionar).</p>
<?php foreach($values['providers'] as $p):?><details class="provider-compact setting-item provider-row"><summary><div class="permission-copy"><strong><?=e($p['name'])?></strong><small><?=e(sv_provider_model($p))?></small></div><span class="sv-badge <?=($p['connection_status']??'')==='tested'?'good':'pending'?>"><?=e(sv_provider_status($p))?></span></summary>
<div class="provider-compact-body"><div class="detailrow"><span>Serviço</span><span><?=e($p['adapter'])?></span></div><div class="detailrow"><span>Credencial</span><span><?=$p['has_secret']?'Configurada':'Não configurada'?></span></div><div class="detailrow"><span>Tempo limite</span><span><?=e($p['timeout'])?> s</span></div>
<?php sv_form('provider_options');sv_hidden('id',$p['id']);?><div class="grid"><?php sv_input('model','Modelo',$p['model']);sv_select('model_mode','Modo de seleção',$p['model_mode'],['auto'=>'Automático (recomendado)','manual'=>'Manual']);sv_select('model_policy','Prioridade',$p['model_policy'],['free_first'=>'Gratuitos primeiro','free_only'=>'Somente gratuitos','value'=>'Custo-benefício']);sv_input('max_tokens','Tokens máximos',$p['max_tokens'],'number','min="1" max="65536" data-number="1"');sv_input('timeout','Tempo limite (s)',$p['timeout'],'number','min="5" max="90" data-number="1"');?></div><?php sv_end($ready,'Salvar configuração');?>
<details><summary>Testar conexão</summary><p>Executará uma chamada no provedor e poderá consumir créditos.</p><?php sv_form('provider_test');sv_hidden('id',$p['id']);sv_hidden('confirmed','true');sv_end($ready,'Confirmar teste');?></details></div></details><?php endforeach?>
<?php if(!$values['providers']):?><p>Nenhum provedor configurado.</p><?php endif?><p class="settings-scope-note">Endpoint, preços e métricas detalhadas não são sincronizados pelo protocolo atual; consulte a conta na Central.</p></section>
<section class="card" id="piloto" data-settings-group="piloto"><h2>Regras do piloto</h2><?php $p=$values['pilot'];sv_form('pilot_rules');sv_check('enabled','Manter piloto já autorizado',$p['enabled'],!$p['enabled']);sv_check('block_apps','Bloquear aplicativos',$p['block_apps']);sv_check('block_browser','Bloquear navegador',$p['block_browser']);sv_area('excluded_roots','Pastas excluídas (uma por linha)',implode("\n",$p['excluded_roots']),5,true);sv_end($ready);?><p>Novas autorizações e alterações de regras sensíveis exigem validação local.</p></section><section class="card" id="fila" data-settings-group="fila"><p><?=!empty($values['queue']['enabled'])?'Fila disponível na Central.':'Fila não habilitada na Central.'?> O portal sincroniza o controle de pausa; para acompanhar solicitações remotas, use Tarefas.</p><?php sv_form('queue_pause');sv_check('paused','Pausar fila de trabalho',$values['queue']['paused']);sv_end($ready,'Salvar fila',capable:$values['queue']['enabled']);?></section>
<section class="card" id="memoria" data-settings-group="memoria"><h2>Memórias</h2><div class="memory-toolbar"><input type="search" data-memory-search placeholder="Buscar memórias" aria-label="Buscar memórias"><small data-memory-count><?=count($values['memory'])?> memórias</small></div><details class="setting-item"><summary class="sv-secondary"><?=sv_icon('plus')?>Adicionar memória</summary><?php sv_form('memory_save');sv_area('text','Memória','',4,false,500);sv_check('enabled','Usar nas próximas conversas (pode enviar a provedores autorizados)',true);sv_check('pinned','Fixada',false);sv_end($ready,'Adicionar');?></details><div class="memory-list"><?php foreach($values['memory'] as $m):?><details class="setting-item" data-memory-row><summary class="sv-memory-title"><span class="permission-copy"><strong><?=e(mbclip_settings($m['text']))?></strong><small>Memória</small></span><span class="sv-badge <?=!empty($m['enabled'])?'good':''?>"><?=!empty($m['enabled'])?'Ativa':'Desativada'?><?=!empty($m['pinned'])?' · Fixada':''?></span></summary><?php sv_form('memory_save');sv_hidden('id',$m['id']);sv_area('text','Memória',$m['text'],4,false,500);sv_check('enabled','Usar nas próximas conversas (pode enviar a provedores autorizados)',$m['enabled']);sv_check('pinned','Fixada',$m['pinned']);sv_end($ready);?><details><summary>Excluir memória</summary><?php sv_form('memory_delete');sv_hidden('id',$m['id']);sv_hidden('confirmed','true');sv_end($ready,'Confirmar exclusão',true);?></details></details><?php endforeach?></div></section>
<section class="card" id="agentes" data-settings-group="agentes"><div class="panel-head"><h2>Agentes</h2></div><p>Defina especialistas, departamentos e provedores para cada agente.</p>
<details class="setting-item"><summary class="sv-secondary"><?=sv_icon('plus')?>Novo agente</summary><?php sv_form('agent_save');sv_input('name','Nome do agente','');sv_area('role','Função / departamento','');sv_select('provider_id','Provedor',null,$providerChoices,true);sv_check('enabled','Ativo',true);sv_end($ready,'Criar agente');?></details>
<div class="agent-hero"><div class="sv-avatar"><?=sv_icon('agentes')?></div><div><h3>Gerente de tarefa</h3><p>Planeja o trabalho, distribui tarefas aos especialistas habilitados e reúne seus resultados.</p></div></div>
<?php if($values['agents']):?><div class="agents-grid"><?php foreach($values['agents'] as $a):?><article class="setting-item agent-card"><div class="cardtitle"><div class="sv-avatar"><?=sv_icon('robot')?></div><div><h3><?=e($a['name'])?></h3><span class="sv-badge <?=!empty($a['enabled'])?'good':''?>"><?=!empty($a['enabled'])?'Ativo':'Desativado'?></span></div></div><p class="agent-role"><?=e($a['role']?:'Função não informada')?></p><div class="detailrow"><span>Provedor</span><span><?=e($providerChoices[$a['provider_id']??'']??'Não disponível')?></span></div>
<details><summary>Editar</summary><?php sv_form('agent_save');sv_hidden('id',$a['id']);sv_input('name','Nome do agente',$a['name']);sv_area('role','Função / departamento',$a['role']);sv_select('provider_id','Provedor',$a['provider_id'],$providerChoices,true);sv_check('enabled','Ativo',$a['enabled']);sv_end($ready);?></details>
<details><summary>Excluir agente</summary><?php sv_form('agent_delete');sv_hidden('id',$a['id']);sv_hidden('confirmed','true');sv_end($ready,'Confirmar exclusão',true);?></details></article><?php endforeach?></div><?php else:?><p>Nenhum especialista configurado.</p><?php endif?></section>
<?php
// The portal's resource list is a sanitized mirror, not a hardware probe.
$resourceView=function_exists('settings_resource_display')&&isset($u,$cache['updated'])
 ?settings_resource_display($u,$d,$values,(int)$cache['updated'])
 :['available'=>true,'fresh'=>acc_online($d)&&empty($d['paused']),'resources'=>$values['resources']??[],'activity'=>null];
$resourceIcons=['ollama'=>'IA','faster-whisper'=>'MIC','kokoro'=>'VOZ','vision'=>'VISÃO'];
?>
<section class="card" id="recursos" data-settings-group="recursos"><div class="resource-header"><h2>Recursos locais</h2><button type="button" class="sv-secondary" data-resource-refresh><?=sv_icon('refresh')?>Atualizar estados</button></div>
<p data-resource-fresh role="status"><?=$resourceView['fresh']?'Estados sincronizados pela Central.':'Último estado recebido · Central offline, pausada ou desatualizada.'?></p>
<div class="resource-job-box" data-resource-job role="status" data-initial-fresh="<?=$resourceView['fresh']?'1':'0'?>" data-initial="<?=e(json_encode($resourceView['activity'],JSON_UNESCAPED_UNICODE|JSON_INVALID_UTF8_SUBSTITUTE))?>" hidden><strong data-resource-job-title></strong><p data-resource-job-detail></p><progress max="100" aria-label="Progresso da etapa atual" hidden></progress></div>
<div class="resource-grid" aria-label="Recursos instaláveis" data-resource-grid>
<?php foreach($resourceView['resources'] as $r):
 $title=$r['id']==='faster-whisper'?'Microfone local':$r['title'];
 $installed=isset($r['installed'])?($r['installed']?'Instalado':(in_array($r['state'],['verification_failed','needs_attention'],true)?'Verificação pendente':'Não instalado')):($r['state']==='ready'?'Instalação verificada':'Instalação não confirmada');
 $canDownload=$r['can_install']&&!in_array($r['state'],['ready','needs_attention','verification_failed'],true);
 ?><article class="resource-card" data-resource-card="<?=e($r['id'])?>"><div class="resource-identity"><span class="sv-avatar" aria-hidden="true"><?=e($resourceIcons[$r['id']]??'MÓDULO')?></span><div class="resource-name"><h3><?=e($title)?></h3><small><?=e($installed)?></small></div></div><span class="resource-state <?=$r['state']==='ready'?'good':''?>"><?=e(sv_resource_label($r['state']))?></span><div class="resource-actions">
 <?php if($canDownload):?><details><summary><?=in_array($r['state'],['needs_configuration','offline'],true)?'Ativar':'Baixar'?> · <?=$r['approx_mb']>0?'~'.e($r['approx_mb']).' MB':'tamanho variável'?></summary><p>Confirme a preparação deste recurso na Central.</p><?php sv_form('resource_download');sv_hidden('id',$r['id']);sv_hidden('confirmed','true');sv_end($ready&&$resourceView['fresh'],'Confirmar',capable:$resourceView['fresh']);?></details>
 <?php elseif(!empty($r['can_repair'])):?><span class="sv-badge">Reparo na Central</span><?php else:?><span class="sv-badge"><?=$r['state']==='ready'?'—':'Sem ação remota'?></span><?php endif?></div></article><?php endforeach?>
</div><p data-resource-empty <?=$resourceView['resources']?'hidden':''?>>Nenhum recurso sincronizado.</p>
<p>Somente preparações solicitadas pelo portal exibem progresso aqui. Para cancelar, verificar o hardware ou reparar um recurso, use a Central Windows. Consultar estados não inicia downloads.</p></section>
<?php endif?></div><?php if(!$settingsEmbedded):?><footer>PatyHub · Configurações privadas por computador. A Central local sempre valida as permissões e confirma as alterações.</footer></main><?php if(($_GET['from']??'')==='mobile')mobile_nav('settings',(int)$id);?></body></html><?php else:?></div><?php endif?>
<?php function mbclip_settings(string $s):string{return strlen($s)>100?acc_str($s,100).'…':$s;}?>
