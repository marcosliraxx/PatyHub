<?php
declare(strict_types=1);
if(PHP_SAPI!=='cli')exit;
$root=sys_get_temp_dir().'/paty-brand-qa-'.bin2hex(random_bytes(6));mkdir($root,0700);
define('PORTAL_STORAGE',$root);define('AVATAR_MAX',3145728);require ($argv[1]??dirname(__DIR__).'/storage/branding.php');
function demand(bool $value,string $name):void {if(!$value)throw new RuntimeException($name);echo "PASS: $name\n";}
try {
 $def=brand_config();demand($def['name']==='PatyHub'&&$def['asset']===null&&strlen($def['version'])===64,'identidade padrão');
 $im=brand_default_image(192);$png=brand_png($im);imagedestroy($im);$i=getimagesizefromstring($png);demand($i[0]===192&&$i[1]===192&&$i[2]===IMAGETYPE_PNG,'PNG padrão');
 $src=$root.'/sample.png';$im=imagecreatetruecolor(400,200);imagefill($im,0,0,imagecolorallocate($im,1,2,3));imagepng($im,$src);imagedestroy($im);
 $key=brand_store_assets($src);$d=$root.'/branding/'.$key;
 foreach([64,192,256,512] as $n){$i=getimagesize($d.'/'.$n.'.png');demand($i[0]===$n&&$i[1]===$n,'PNG '.$n);}
 $ico=file_get_contents($d.'/icon.ico');demand(substr($ico,0,6)==="\0\0\1\0\1\0"&&substr($ico,22,8)==="\x89PNG\r\n\x1a\n",'ICO Windows válido');
 file_put_contents($root.'/branding.json',json_encode(['name'=>'Empresa QA','asset'=>$key]));
 $c=brand_config();demand($c['name']==='Empresa QA'&&$c['asset']===$key&&$c['version']!==$def['version'],'nome e logo sincronizados');
 file_put_contents($root.'/branding.json',json_encode(['name'=>'Empresa QA','asset'=>'../outside']));demand(brand_config()['asset']===null,'caminho indevido recusado');
 echo "BRANDING_QA_OK\n";
} finally {foreach(glob($root.'/branding/*')?:[] as $d){foreach(glob($d.'/*')?:[] as $f)unlink($f);rmdir($d);}@rmdir($root.'/branding');foreach(glob($root.'/*')?:[] as $f)unlink($f);@rmdir($root);}
