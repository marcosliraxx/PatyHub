<?php
declare(strict_types=1);
const AVATAR_MAX=3145728;
const AVATAR_NATIVE_MAX=131072;
function avatar_dir(): string {
    $dir=PORTAL_STORAGE.'/avatars';
    if(is_link($dir)||(!is_dir($dir)&&!@mkdir($dir,0700,true)&&!is_dir($dir))||!@chmod($dir,0700))throw new DomainException('Armazenamento da foto indisponível.');
    return $dir;
}
function avatar_path(int $id,bool $create=false): string {
    if($id<=0)throw new DomainException('Conta inválida.');
    $dir=$create?avatar_dir():PORTAL_STORAGE.'/avatars';
    if(is_link($dir))throw new DomainException('Armazenamento da foto indisponível.');
    return $dir.'/'.$id.'.jpg';
}
function avatar_exists(int $id): bool {
    $p=avatar_path($id);return is_file($p)&&!is_link($p);
}
// The decoder—not a filename or caller-provided MIME—determines accepted
// raster formats. Never permit SVG or any active document.
function avatar_supported_types():array {
    $types=[IMAGETYPE_JPEG=>'image/jpeg',IMAGETYPE_PNG=>'image/png'];
    foreach(['GIF'=>'image/gif','WEBP'=>'image/webp','BMP'=>'image/bmp','AVIF'=>'image/avif'] as $format=>$mime){
        if(defined('IMG_'.$format)&&defined('IMAGETYPE_'.$format)&&function_exists('imagetypes')&&(imagetypes()&constant('IMG_'.$format)))$types[constant('IMAGETYPE_'.$format)]=$mime;
    }
    return $types;
}
function avatar_accept():string {return implode(',',avatar_supported_types());}
function avatar_transform(string $source,string $destination): void {
    if(!function_exists('imagecreatefromstring')||!function_exists('imagejpeg'))throw new DomainException('A hospedagem não tem suporte a imagens.');
    $size=filesize($source);if($size===false||$size<1||$size>AVATAR_MAX)throw new DomainException('Escolha uma foto de até 3 MB.');
    $info=@getimagesize($source);
    if(!is_array($info)||!isset(avatar_supported_types()[$info[2]??0]))throw new DomainException('Escolha uma imagem raster compatível (JPG, PNG, GIF, WebP, BMP ou AVIF, conforme suporte da hospedagem).');
    [$w,$h]=$info;
    if($w<1||$h<1||$w>6000||$h>6000||$w*$h>12000000)throw new DomainException('A foto excede as dimensões permitidas.');
    $bytes=file_get_contents($source);$im=$bytes===false?false:@imagecreatefromstring($bytes);
    if(!$im)throw new DomainException('Não foi possível abrir a foto.');
    // Normalize common camera orientation without retaining EXIF metadata.
    if(($info[2]??0)===IMAGETYPE_JPEG&&function_exists('exif_read_data')){
        $exif=@exif_read_data($source,'IFD0');$orientation=(int)($exif['Orientation']??1);
        if(in_array($orientation,[2,4,5,7],true))imageflip($im,in_array($orientation,[2,5,7],true)?IMG_FLIP_HORIZONTAL:IMG_FLIP_VERTICAL);
        if(in_array($orientation,[3,5,6,7,8],true)){
            $rot=@imagerotate($im,match($orientation){3=>180,5,8=>90,default=>270},0);
            if($rot){imagedestroy($im);$im=$rot;}
        }
    }
    $w=imagesx($im);$h=imagesy($im);$side=min($w,$h);$out=imagecreatetruecolor(256,256);
    if(!$out){imagedestroy($im);throw new DomainException('Não foi possível preparar a foto.');}
    imagefill($out,0,0,imagecolorallocate($out,245,248,250));
    imagealphablending($out,true);
    $ok=imagecopyresampled($out,$im,0,0,(int)(($w-$side)/2),(int)(($h-$side)/2),256,256,$side,$side);
    if($ok)$ok=imagejpeg($out,$destination,86);
    imagedestroy($im);imagedestroy($out);
    if(!$ok)throw new DomainException('Não foi possível salvar a foto.');
}
// Both browser and native uploads use the same private atomic storage,
// same decoder/crop and normalized JPEG. Only the caller's authenticated
// account ID may reach these helpers; uploaded paths never cross the API.
function avatar_store_source(int $id,string $source):void {
    $p=avatar_path($id,true);
    if(is_link($p))throw new DomainException('Armazenamento da foto indisponível.');
    $tmp=tempnam(dirname($p),'avatar-');
    if($tmp===false)throw new DomainException('Não foi possível gravar a foto.');
    try{
        if(!chmod($tmp,0600))throw new DomainException('Não foi possível proteger a foto.');
        avatar_transform($source,$tmp);
        clearstatcache(true,$tmp);$bytes=filesize($tmp);
        if($bytes===false||$bytes<4||$bytes>AVATAR_NATIVE_MAX)throw new DomainException('Não foi possível preparar a foto.');
        if(is_link($p)||!rename($tmp,$p))throw new DomainException('Não foi possível salvar a foto.');
        clearstatcache(true,$p);
    }finally{if(is_file($tmp))@unlink($tmp);}
}
function avatar_remove_account(int $id):void {
    $p=avatar_path($id,true);
    if(is_link($p))throw new DomainException('Armazenamento da foto indisponível.');
    if(is_file($p)&&!unlink($p))throw new DomainException('Não foi possível remover a foto.');
    clearstatcache(true,$p);
}
function avatar_native_upload(int $id,mixed $value):void {
    $prefix='data:image/jpeg;base64,';
    if(!is_string($value)||!str_starts_with($value,$prefix)||strlen($value)>strlen($prefix)+4*(int)ceil(AVATAR_NATIVE_MAX/3))
        throw new DomainException('Escolha uma foto JPG válida.');
    $encoded=substr($value,strlen($prefix));$raw=base64_decode($encoded,true);
    if($raw===false||strlen($raw)<4||strlen($raw)>AVATAR_NATIVE_MAX||base64_encode($raw)!==$encoded||
       !str_starts_with($raw,"\xff\xd8\xff")||!str_ends_with($raw,"\xff\xd9"))
        throw new DomainException('Foto JPG inválida.');
    $info=@getimagesizefromstring($raw);
    if(!is_array($info)||($info[2]??0)!==IMAGETYPE_JPEG||$info[0]<1||$info[1]<1||$info[0]>256||$info[1]>256)
        throw new DomainException('A foto da Central deve ter até 256 pixels.');
    $dir=avatar_dir();$input=tempnam($dir,'avatar-input-');if($input===false)throw new DomainException('Não foi possível preparar a foto.');
    try{
        if(!chmod($input,0600)||file_put_contents($input,$raw,LOCK_EX)!==strlen($raw))throw new DomainException('Não foi possível preparar a foto.');
        avatar_store_source($id,$input);
    }finally{if(is_file($input))@unlink($input);}
}
function avatar_check_post(bool $upload): void {
    $bound=$upload?AVATAR_MAX+65536:30000;
    if(($_SERVER['REQUEST_METHOD']??'')!=='POST'||(int)($_SERVER['CONTENT_LENGTH']??0)>$bound)throw new DomainException('Solicitação inválida.');
    if(isset($_SERVER['HTTP_ORIGIN'])&&$_SERVER['HTTP_ORIGIN']!==PORTAL_ORIGIN)throw new DomainException('Origem inválida.');
    if(!is_string($_POST['csrf']??null)||!hash_equals($_SESSION['csrf'],$_POST['csrf']))throw new DomainException('Sessão expirada; recarregue a página.');
}
function avatar_action(string $action): never {
    $u=must_user();$id=(int)$u['id'];avatar_check_post($action==='avatar_upload');
    if($action==='avatar_remove'){
        avatar_remove_account($id);
        notice('Foto removida.');go('profile');
    }
    if($action!=='avatar_upload')throw new DomainException('Operação inválida.');
    throttle('avatar',(string)$id,20,3600);
    $f=$_FILES['photo']??null;
    if(!is_array($f)||($f['error']??null)!==UPLOAD_ERR_OK||!is_string($f['tmp_name']??null)||!is_uploaded_file($f['tmp_name']))throw new DomainException('Escolha uma imagem válida de até 3 MB.');
    avatar_store_source($id,$f['tmp_name']);
    notice('Foto atualizada.');go('profile');
}
function avatar_stream(): never {
    $u=user();
    if(!$u||!avatar_exists((int)$u['id'])){http_response_code(404);exit;}
    $p=avatar_path((int)$u['id']);header('Content-Type: image/jpeg');header('Content-Length: '.filesize($p));readfile($p);exit;
}
function avatar_markup(array $u,string $class=''): string {
    $inner=avatar_exists((int)$u['id'])?'<img src="/?avatar=1" alt="" width="256" height="256">':'<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M12 3a4 4 0 1 0 0 8a4 4 0 0 0 0-8z M4 21v-2a8 8 0 0 1 16 0v2"/></svg>';
    return '<span class="user-avatar '.e($class).'">'.$inner.'</span>';
}
