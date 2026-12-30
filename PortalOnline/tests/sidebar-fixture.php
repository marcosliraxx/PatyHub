<?php
declare(strict_types=1);
// Exercise the actual rendered shell, not copied HTML.
$source=file_get_contents($argv[1]??dirname(__DIR__).'/public/index.php');
function brand_name():string{return 'PatyHub';}
function brand_logo_url():string{return '/paty-logo.svg';}
function brand_label():string{return 'Paty<span>Hub</span>';}
function avatar_markup(array $u,string $c=''):string{return '<span class="qa-avatar '.e($c).'"></span>';}
function e(mixed $v):string{return htmlspecialchars((string)$v,ENT_QUOTES|ENT_SUBSTITUTE,'UTF-8');}
function csrf():string{return '<input name="csrf" value="qa">';}
function entitlement(array $u):bool{return $u['role']==='client';}
function acc_online(array $d):bool{return (bool)$d['active']&&(int)$d['last_seen']>0;}
function q(string $sql,array $p):object{
 if(!str_contains($sql,'WHERE user_id=? AND revoked=0')||$p!==[55])throw new RuntimeException('Consulta da conta inválida.');
 return new class {function fetchAll():array{return [['id'=>101,'name'=>'QA PC & A','active'=>1,'last_seen'=>1],['id'=>102,'name'=>'QA PC B','active'=>0,'last_seen'=>0]];}};
}
$a=strpos($source,'function field(');$b=strpos($source,'$internal=',$a);eval(substr($source,$a,$b-$a));
$a=strpos($source,'<?php if($clientShell):?><div class="app-shell unified-shell client-shell"');$b=strpos($source,'<?php if($error):?>',$a);$nav=substr($source,$a,$b-$a);
$customer=['account','operation','devices','billing','profile','support'];$admin=['admin','admin_clients','admin_plans','admin_orders','admin_support','admin_branding'];
$u=['role'=>'client','name'=>'QA & Navegação','id'=>55,'email'=>'qa@example.invalid'];
foreach([101,102,999,'999',[],null,''] as $candidate){$ctx=portal_devices_context($u,$candidate);if($ctx['id']!==(in_array($candidate,[101,102],true)?$candidate:0))throw new RuntimeException('Seleção inválida');}
foreach(['owner','client'] as $role)foreach($role==='owner'?array_merge($admin,['profile']):$customer as $view){
    foreach($view==='operation'?['','mission']:[''] as $mode){
        $u=['role'=>$role,'name'=>'QA & Navegação','id'=>55,'email'=>'qa@example.invalid'];$internal=true;$clientShell=$role==='client';$deviceContext=$clientShell?portal_devices_context($u,'101'):['devices'=>[],'selected'=>null,'id'=>0];$selectedDeviceId=$deviceContext['id'];$selectedDevice=$deviceContext['selected'];$clientTitle='Teste';
        ob_start();eval('?>'.$nav);$html=ob_get_clean();
        foreach(($role==='owner'?array_merge($admin,['profile']):$customer) as $route)if(!preg_match('/href="\/\?view='.preg_quote($route,'/').'(?:&amp;[^"]*)?(?:#[^"]*)?"/',$html))throw new RuntimeException('Rota ausente: '.$route);
        if($role==='owner')foreach(array_diff($customer,['profile']) as $route)if(preg_match('/href="\/\?view='.preg_quote($route,'/').'(?:&amp;[^"]*)?"/',$html))throw new RuntimeException('Admin recebeu menu de cliente.');
        if($role==='client')foreach($admin as $route)if(str_contains($html,'href="/?view='.$route.'"'))throw new RuntimeException('Cliente recebeu menu administrativo.');
        if(substr_count($html,'aria-current="page"')!==1||str_contains($html,'app-toolbar'))throw new RuntimeException('Menu ativo incorreto '.$role.' '.$view.' '.$mode);
        if(!preg_match('/<details class="sidebar-group" name="portal-modules"\s+open>/', $html)||preg_match_all('/<details class="sidebar-group" name="portal-modules"\s+open>/', $html)!==1)throw new RuntimeException('Mais de um acordeão aberto.');
        if(!str_contains($html,'QA &amp; Navegação'))throw new RuntimeException('Nome não escapado.');
        if($clientShell){
            $sidebar=substr($html,strpos($html,'<aside class="portal-sidebar"'));
            $header=substr($html,0,strpos($html,'<aside class="portal-sidebar"'));
            foreach(['billing','downloads','profile','support'] as $route)if(str_contains($sidebar,'href="/?view='.$route))throw new RuntimeException('Ação de conta encontrada no menu lateral.');
            foreach(['billing','devices','profile','support'] as $route)if(!str_contains($header,'view='.$route.'&amp;device=101'))throw new RuntimeException('Ação de conta ausente no avatar.');
            if(!str_contains($header,'href="/?view=devices&amp;device=101"')||str_contains($header,'view=downloads')||portal_view_url('downloads',101)!=='/?view=devices&device=101')throw new RuntimeException('Downloads não aponta à página única.');
            if(!preg_match('/<option value="101" selected>QA PC &amp; A/',str_replace('  ',' ',$html))||str_contains($html,'value="999"')||!str_contains($html,'view=operation&amp;device=101&amp;mode=mission#nova-tarefa'))throw new RuntimeException('Destino ausente/incorreto no seletor.');
            if(!str_contains($html,'aria-label="Atualizar"')||!str_contains($html,'aria-label="Nova missão"')||str_contains($html,'<span>Nova tarefa</span>')||str_contains($sidebar,'sidebar-avatar'))throw new RuntimeException('Cabeçalho do aplicativo incorreto.');
        }
        echo "PASS $role $view $mode\n";
    }
}
