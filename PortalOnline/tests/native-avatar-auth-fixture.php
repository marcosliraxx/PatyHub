<?php
declare(strict_types=1);
if(PHP_SAPI!=='cli')exit;
$testRoot=sys_get_temp_dir().'/paty-native-avatar-'.bin2hex(random_bytes(6));mkdir($testRoot,0700);
define('PORTAL_STORAGE',$testRoot);define('PORTAL_ORIGIN','https://patyhub.digital.log.br');define('AVATAR_FIXTURE_REAL',true);
require dirname(__DIR__).'/storage/avatar.php';
try{
 require __DIR__.'/account-protocol-401.php';
 $token=$new['device_token'];$generation=$new['generation'];device($token,$generation,'activate');
 $jpeg=function(int $w,int $h,int $r):string{$im=imagecreatetruecolor($w,$h);imagefill($im,0,0,imagecolorallocate($im,$r,70,90));ob_start();imagejpeg($im,null,86);$bytes=ob_get_clean();imagedestroy($im);return 'data:image/jpeg;base64,'.base64_encode($bytes);};
 $photo=$jpeg(256,128,20);$other=$jpeg(256,256,200);avatar_native_upload(2,$other);$otherSha=hash_file('sha256',avatar_path(2));
 $base=['action'=>'account_avatar_upload','generation'=>$generation,'avatar'=>$photo,'avatar_v'=>1];
 $request=acc_bearer_payload($base,'Bearer '.$token);$answer=acc_device($request);
 check($answer['avatar_changed']===true&&$answer['account']['id']===1&&isset($answer['account']['avatar'])&&$answer['plan_details']['active'],'native bearer upload returns only own normalized avatar and plan');
 $path=avatar_path(1);$info=getimagesize($path);
 check($info[0]===256&&$info[1]===256&&$info[2]===IMAGETYPE_JPEG&&(fileperms($path)&0777)===0600&&(fileperms(avatar_dir())&0777)===0700,'native image normalized to private square JPEG');
 $prior=hash_file('sha256',$path);
 foreach([
  'raw JSON token'=>fn()=>acc_bearer_payload($request,null),
  'foreign account ID'=>fn()=>acc_device(array_merge($request,['user_id'=>2])),
  'stale generation'=>fn()=>acc_device(array_merge($request,['generation'=>str_repeat('9',32)])),
  'foreign URL'=>fn()=>acc_device(array_merge($request,['avatar'=>'https://example.invalid/image.jpg'])),
  'oversize JPEG'=>fn()=>acc_device(array_merge($request,['avatar'=>'data:image/jpeg;base64,'.str_repeat('A',175000)])),
  'invalid base64'=>fn()=>acc_device(array_merge($request,['avatar'=>'data:image/jpeg;base64,@@@'])),
  'invalid JPEG'=>fn()=>acc_device(array_merge($request,['avatar'=>'data:image/jpeg;base64,'.base64_encode("\xff\xd8\xffbad\xff\xd9")])),
  'oversize dimensions'=>fn()=>acc_device(array_merge($request,['avatar'=>$jpeg(257,256,20)]))
 ] as $label=>$fn)rejects($fn,$label.' rejected');
 check(hash_file('sha256',$path)===$prior&&hash_file('sha256',avatar_path(2))===$otherSha,'rejected edits preserve own and other account bytes');
 $rem=acc_bearer_payload(['action'=>'account_avatar_remove','generation'=>$generation],'Bearer '.$token);
 $r=acc_device($rem);check($r['avatar_removed']===true&&!isset($r['account']['avatar'])&&!avatar_exists(1)&&avatar_exists(2),'native remove clears only bound account');
 check(hash_file('sha256',avatar_path(2))===$otherSha,'other avatar preserved');
 $_SESSION=['csrf'=>'fixture'];$_POST=['csrf'=>'wrong'];$_SERVER['REQUEST_METHOD']='POST';$_SERVER['HTTP_ORIGIN']=PORTAL_ORIGIN;
 rejects(fn()=>avatar_check_post(true),'browser CSRF required');
 $_POST=['csrf'=>'fixture'];$_SERVER['HTTP_ORIGIN']='https://example.invalid';
 rejects(fn()=>avatar_check_post(true),'browser foreign origin refused');
 $_SERVER['HTTP_ORIGIN']=PORTAL_ORIGIN;avatar_check_post(true);check(true,'browser own-origin session CSRF accepted');
 $fmt=avatar_supported_types();check(!in_array('image/svg+xml',$fmt,true),'active SVG never accepted');
 foreach([IMAGETYPE_GIF=>'imagegif',IMAGETYPE_BMP=>'imagebmp',IMAGETYPE_WEBP=>'imagewebp'] as $type=>$writer){
  if(!isset($fmt[$type])||!function_exists($writer))continue;$src=tempnam($testRoot,'raster-');$im=imagecreatetruecolor(3,3);$writer($im,$src);imagedestroy($im);avatar_store_source(1,$src);unlink($src);$info=getimagesize(avatar_path(1));check($info[0]===256&&$info[2]===IMAGETYPE_JPEG,'raster normalized '.$fmt[$type]);
 }
 echo "Native avatar integration passed. No live DB/Windows/customer media tested.\n";
}finally{foreach(glob($testRoot.'/avatars/*')?:[] as $file)unlink($file);@rmdir($testRoot.'/avatars');@rmdir($testRoot);}
