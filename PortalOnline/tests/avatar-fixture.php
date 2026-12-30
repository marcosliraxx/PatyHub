<?php
declare(strict_types=1);
if(PHP_SAPI!=='cli')exit;
$dir=sys_get_temp_dir().'/paty-avatar-qa-'.bin2hex(random_bytes(6));mkdir($dir,0700);
define('PORTAL_STORAGE',$dir);
require ($argv[1]??dirname(__DIR__).'/storage/avatar.php');
try{
 $png=$dir.'/synthetic.png';$im=imagecreatetruecolor(400,200);imagefill($im,0,0,imagecolorallocate($im,20,80,100));imagepng($im,$png);imagedestroy($im);
 $out=avatar_path(123,true);avatar_transform($png,$out);
 $info=getimagesize($out);if($info[0]!==256||$info[1]!==256||$info[2]!==IMAGETYPE_JPEG||!avatar_exists(123)||avatar_exists(124))throw new RuntimeException('Foto inválida ou não isolada.');
 echo "PASS: recorte JPEG 256px, armazenamento privado e isolamento\n";
 $bad=$dir.'/fake.svg';file_put_contents($bad,'<svg onload="alert(1)"></svg>');
 try{avatar_transform($bad,$dir.'/bad.jpg');throw new RuntimeException('SVG aceito');}catch(DomainException){echo "PASS: SVG recusado\n";}
 unlink($out);if(avatar_exists(123))throw new RuntimeException('Remoção falhou.');echo "PASS: remoção\n";
}finally{foreach(glob($dir.'/avatars/*')?:[] as $f)unlink($f);@rmdir($dir.'/avatars');foreach(glob($dir.'/*')?:[] as $f)unlink($f);@rmdir($dir);}
