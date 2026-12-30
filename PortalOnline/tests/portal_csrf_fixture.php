<?php
declare(strict_types=1);
/** Synthetic portal CSRF checks, no DB or actual login. */
require ($argv[1]??dirname(__DIR__).'/storage/portal.php');
function check_case(string $label,array $server,array $post,bool $allowed): void {
    $_SERVER=$server;$_SESSION=['csrf'=>str_repeat('c',64)];$_POST=$post;
    $ok=true;try{check_post();}catch(DomainException){$ok=false;}
    if($ok!==$allowed)throw new RuntimeException('FAIL '.$label);
    echo "PASS: ".$label."\n";
}
$token=str_repeat('c',64);
$valid=['REQUEST_METHOD'=>'POST','CONTENT_LENGTH'=>'100','HTTP_ORIGIN'=>PORTAL_ORIGIN];
check_case('same origin + exact token',$valid,['csrf'=>$token],true);
check_case('cross-origin POST rejected',array_replace($valid,['HTTP_ORIGIN'=>'https://foreign.invalid']),['csrf'=>$token],false);
check_case('missing token rejected',$valid,[],false);
check_case('wrong token rejected',$valid,['csrf'=>str_repeat('x',64)],false);
check_case('array token rejected',$valid,['csrf'=>[$token]],false);
check_case('GET cannot mutate',array_replace($valid,['REQUEST_METHOD'=>'GET']),['csrf'=>$token],false);
check_case('oversized POST rejected',array_replace($valid,['CONTENT_LENGTH'=>'99999']),['csrf'=>$token],false);
check_case('legacy browser with no Origin still needs secret token',array_diff_key($valid,['HTTP_ORIGIN'=>1]),['csrf'=>$token],true);
echo "All CSRF fixture checks passed.\n";
