<?php
declare(strict_types=1);
// The corporate sidebar survives for the administrator only. Authenticated
// client neural/drawer pages are tested in device-selection-fixture.php.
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
$a=strpos($source,'<header class="topbar">');$b=strpos($source,'<?php if($error):?>',$a);$nav=substr($source,$a,$b-$a);
$customer=['account','operation','devices','billing','support'];$admin=['admin','admin_clients','admin_plans','admin_orders','admin_support','admin_branding','profile'];
$u=['role'=>'client','name'=>'QA & Navegação','id'=>55,'email'=>'qa@example.invalid'];
foreach([101,102,999,'999',[],null,''] as $candidate){$ctx=portal_devices_context($u,$candidate);if($ctx['id']!==(in_array($candidate,[101,102],true)?$candidate:0))throw new RuntimeException('Seleção inválida');}
if(portal_view_url('downloads',101)!=='/?view=devices&device=101'||portal_view_url('operation',101,'mission','settings')!=='/?view=operation&device=101&mode=mission&panel=settings'||str_contains(portal_view_url('operation',101,'bad','bogus'),'panel='))throw new RuntimeException('Rotas da Central incorretas.');
foreach($admin as $view){
 $u=['role'=>'owner','name'=>'QA & Navegação','id'=>55,'email'=>'qa@example.invalid'];$internal=true;$clientShell=false;
 ob_start();eval('?>'.$nav);$html=ob_get_clean();
 foreach($admin as $route)if(!str_contains($html,'href="/?view='.$route.'"'))throw new RuntimeException('Rota ausente: '.$route);
 foreach($customer as $route)if(preg_match('/href="\/\?view='.preg_quote($route,'/').'(?:&amp;[^"]*)?"/',$html))throw new RuntimeException('Admin recebeu menu de cliente.');
 if(substr_count($html,'aria-current="page"')!==1||preg_match_all('/<details class="sidebar-group" name="portal-modules"\s+open>/',$html)!==1||str_contains($html,'neural-board'))throw new RuntimeException('Menu administrativo incorreto.');
 if(!str_contains($html,'QA &amp; Navegação'))throw new RuntimeException('Nome não escapado.');
 echo "PASS owner $view\n";
}
