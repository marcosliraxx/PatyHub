<?php
declare(strict_types=1);
$source=file_get_contents($argv[1]??dirname(__DIR__).'/public/index.php');
function brand_name():string{return 'PatyHub';}
function avatar_markup(array $u,string $c=''):string{return '<span class="qa-avatar"></span>';}
function e(mixed $v):string{return htmlspecialchars((string)$v,ENT_QUOTES|ENT_SUBSTITUTE,'UTF-8');}
$a=strpos($source,'function portal_icon(');$b=strpos($source,'$internal=',$a);eval(substr($source,$a,$b-$a));
$a=strpos($source,'<?php if($internal):?><div class="app-shell unified-shell"');$b=strpos($source,'<?php if($error):?>',$a);$nav=substr($source,$a,$b-$a);
$customer=['account','operation','devices','billing','downloads','profile','support'];$admin=['admin','admin_clients','admin_plans','admin_orders','admin_support','admin_branding'];
foreach(['owner','client'] as $role)foreach($role==='owner'?array_merge($admin,['profile']):$customer as $view){
    $u=['role'=>$role,'name'=>'QA & Navegação'];$internal=true;ob_start();eval('?>'.$nav);$html=ob_get_clean();
    foreach(($role==='owner'?array_merge($admin,['profile']):$customer) as $route)if(!str_contains($html,'href="/?view='.$route.'"'))throw new RuntimeException('Rota ausente: '.$route);
    if($role==='owner')foreach(array_diff($customer,['profile']) as $route)if(str_contains($html,'href="/?view='.$route.'"'))throw new RuntimeException('Admin recebeu menu de cliente.');
    if($role==='client')foreach($admin as $route)if(str_contains($html,'href="/?view='.$route.'"'))throw new RuntimeException('Cliente recebeu menu administrativo.');
    if(substr_count($html,'aria-current="page"')!==1||!preg_match('/href="\/\?view='.preg_quote($view,'/').'"[^>]+aria-current="page"/',$html)||str_contains($html,'app-toolbar'))throw new RuntimeException('Menu ativo incorreto');
    if(!str_contains($html,'QA &amp; Navegação'))throw new RuntimeException('Nome não escapado.');
    echo "PASS $role $view\n";
}
