<?php
declare(strict_types=1);
const BRAND_DEFAULT='PatyHub';
function brand_config(): array {
    $f=PORTAL_STORAGE.'/branding.json';$v=[];
    if(is_file($f)&&!is_link($f)&&filesize($f)<4096){$v=json_decode((string)file_get_contents($f),true);if(!is_array($v))$v=[];}
    $name=is_string($v['name']??null)?trim($v['name']):BRAND_DEFAULT;
    if($name===''||strlen($name)>120||!preg_match('//u',$name))$name=BRAND_DEFAULT;
    $asset=is_string($v['asset']??null)&&preg_match('/^[a-f0-9]{64}$/D',$v['asset'])?$v['asset']:null;
    if($asset&&(!is_file(PORTAL_STORAGE.'/branding/'.$asset.'/192.png')||is_link(PORTAL_STORAGE.'/branding/'.$asset)))$asset=null;
    return ['name'=>$name,'asset'=>$asset,'version'=>hash('sha256',$name.'|'.($asset??'default-logo-1'))];
}
function brand_name(): string {return brand_config()['name'];}
function brand_logo_url(): string {return '/?brand=192&v='.brand_config()['version'];}
function brand_label(): string {$name=brand_name();return $name===BRAND_DEFAULT?'Paty<span>Hub</span>':e($name);}
function brand_json(array $v): never {header('Content-Type: application/json; charset=utf-8');echo json_encode($v,JSON_UNESCAPED_UNICODE|JSON_UNESCAPED_SLASHES|JSON_INVALID_UTF8_SUBSTITUTE);exit;}
function brand_meta(): never {$c=brand_config();brand_json(['name'=>$c['name'],'version'=>$c['version'],'custom'=>(bool)$c['asset'],'icon_url'=>PORTAL_ORIGIN.'/?brand=ico','logo_url'=>PORTAL_ORIGIN.'/?brand=192']);}
function brand_manifest(): never {
    $c=brand_config();header('Content-Type: application/manifest+json; charset=utf-8');
    echo json_encode(['id'=>'/','name'=>$c['name'],'short_name'=>$c['name'],'lang'=>'pt-BR','start_url'=>'/?view=login','scope'=>'/','display'=>'standalone','background_color'=>'#f3f5f7','theme_color'=>'#15364f','icons'=>[
        ['src'=>'/?brand=192&v='.$c['version'],'sizes'=>'192x192','type'=>'image/png','purpose'=>'any'],
        ['src'=>'/?brand=512&v='.$c['version'],'sizes'=>'512x512','type'=>'image/png','purpose'=>'any']
    ]],JSON_UNESCAPED_UNICODE|JSON_UNESCAPED_SLASHES);exit;
}
function brand_default_image(int $size): GdImage {
    // Raster version of the existing PatyHub P mark.
    $im=imagecreatetruecolor(64,64);imagealphablending($im,false);imagesavealpha($im,true);
    $clear=imagecolorallocatealpha($im,0,0,0,127);imagefill($im,0,0,$clear);
    imagealphablending($im,true);$navy=imagecolorallocate($im,21,54,79);$white=imagecolorallocate($im,255,255,255);$teal=imagecolorallocate($im,0,162,183);
    imagefilledrectangle($im,9,0,54,63,$navy);imagefilledrectangle($im,0,9,63,54,$navy);
    foreach([[9,9],[54,9],[9,54],[54,54]] as [$x,$y])imagefilledellipse($im,$x,$y,19,19,$navy);
    imagefilledrectangle($im,15,14,23,49,$white);imagefilledrectangle($im,24,14,35,35,$white);imagefilledellipse($im,35,25,22,22,$white);
    imagefilledrectangle($im,24,22,35,27,$navy);imagefilledellipse($im,35,25,6,6,$navy);imagefilledrectangle($im,40,39,48,49,$teal);
    $out=imagecreatetruecolor($size,$size);imagealphablending($out,false);imagesavealpha($out,true);imagefill($out,0,0,imagecolorallocatealpha($out,0,0,0,127));
    imagecopyresampled($out,$im,0,0,0,0,$size,$size,64,64);imagedestroy($im);return $out;
}
function brand_png(GdImage $im): string {ob_start();imagepng($im,null,7);$s=ob_get_clean();if(!is_string($s)||$s==='')throw new DomainException('Não foi possível gerar a logo.');return $s;}
function brand_ico(string $png): string {return pack('vvv',0,1,1).pack('CCCCvvVV',0,0,0,0,1,32,strlen($png),22).$png;}
function brand_asset(mixed $kind): never {
    if(!is_string($kind)||!in_array($kind,['64','192','256','512','ico'],true)){http_response_code(404);exit;}
    $c=brand_config();$name=$kind==='ico'?'icon.ico':$kind.'.png';
    $data=null;if($c['asset']){$f=PORTAL_STORAGE.'/branding/'.$c['asset'].'/'.$name;if(is_file($f)&&!is_link($f)&&filesize($f)<2000000)$data=file_get_contents($f);}
    if(!is_string($data)){
        if(!function_exists('imagecreatetruecolor')){http_response_code(503);exit;}
        $im=brand_default_image($kind==='ico'?256:(int)$kind);$png=brand_png($im);imagedestroy($im);$data=$kind==='ico'?brand_ico($png):$png;
    }
    header('Content-Type: '.($kind==='ico'?'image/x-icon':'image/png'));header('Cache-Control: public, max-age=300');header('Content-Length: '.strlen($data));echo $data;exit;
}
function brand_store_assets(string $source): string {
    if(!function_exists('imagecreatefromstring'))throw new DomainException('Suporte a imagem indisponível.');
    $s=filesize($source);$info=@getimagesize($source);
    if($s===false||$s<1||$s>AVATAR_MAX||!is_array($info)||!in_array($info[2],[IMAGETYPE_JPEG,IMAGETYPE_PNG,IMAGETYPE_WEBP],true))throw new DomainException('Escolha uma logo JPG, PNG ou WebP de até 3 MB.');
    [$w,$h]=$info;
    if($w<1||$h<1||$w>6000||$h>6000||$w*$h>12000000)throw new DomainException('Dimensões de imagem excedidas.');
    $im=@imagecreatefromstring((string)file_get_contents($source));if(!$im)throw new DomainException('Logo inválida.');
    $files=[];foreach([64,192,256,512] as $n){$out=imagecreatetruecolor($n,$n);imagealphablending($out,false);imagesavealpha($out,true);imagefill($out,0,0,imagecolorallocatealpha($out,0,0,0,127));$scale=min($n/$w,$n/$h);$tw=max(1,(int)round($w*$scale));$th=max(1,(int)round($h*$scale));imagecopyresampled($out,$im,(int)(($n-$tw)/2),(int)(($n-$th)/2),0,0,$tw,$th,$w,$h);$files[$n.'.png']=brand_png($out);imagedestroy($out);}imagedestroy($im);
    $files['icon.ico']=brand_ico($files['256.png']);$key=hash('sha256',$files['512.png']);$root=PORTAL_STORAGE.'/branding';
    if(is_link($root)||(!is_dir($root)&&!mkdir($root,0700,true)))throw new DomainException('Armazenamento da logo indisponível.');
    $dir=$root.'/'.$key;if(is_link($dir)||(!is_dir($dir)&&!mkdir($dir,0700)))throw new DomainException('Armazenamento da logo indisponível.');
    foreach($files as $name=>$bytes){$tmp=tempnam($dir,'logo-');if(!$tmp)throw new DomainException('Não foi possível salvar a logo.');try{chmod($tmp,0600);if(file_put_contents($tmp,$bytes)!==strlen($bytes)||!rename($tmp,$dir.'/'.$name))throw new DomainException('Não foi possível salvar a logo.');}finally{if(is_file($tmp))@unlink($tmp);}}
    return $key;
}
function brand_save(string $action): never {
    must_owner();avatar_check_post($action==='brand_logo');
    $lock=fopen(PORTAL_STORAGE.'/branding.lock','c+b');if(!$lock||!flock($lock,LOCK_EX))throw new DomainException('Configuração ocupada.');
    try{
        chmod(PORTAL_STORAGE.'/branding.lock',0600);$c=brand_config();$old=$c['asset'];
        if($action==='brand_name')$c['name']=txt('brand_name',120);
        elseif($action==='brand_logo'){
            $f=$_FILES['photo']??null;if(!is_array($f)||($f['error']??null)!==UPLOAD_ERR_OK||!is_string($f['tmp_name']??null)||!is_uploaded_file($f['tmp_name']))throw new DomainException('Escolha uma imagem de até 3 MB.');
            $c['asset']=brand_store_assets($f['tmp_name']);
        }elseif($action==='brand_reset')$c['asset']=null;
        else throw new DomainException('Operação inválida.');
        $tmp=tempnam(PORTAL_STORAGE,'brand-');if(!$tmp)throw new DomainException('Não foi possível salvar a configuração.');$raw=json_encode(['name'=>$c['name'],'asset'=>$c['asset']],JSON_UNESCAPED_UNICODE|JSON_THROW_ON_ERROR);
        try{chmod($tmp,0600);if(file_put_contents($tmp,$raw)!==strlen($raw)||!rename($tmp,PORTAL_STORAGE.'/branding.json'))throw new DomainException('Não foi possível salvar a configuração.');}finally{if(is_file($tmp))@unlink($tmp);}
        if($old&&$old!==$c['asset']){$dir=PORTAL_STORAGE.'/branding/'.$old;if(is_dir($dir)&&!is_link($dir)){foreach(['64.png','192.png','256.png','512.png','icon.ico'] as $f)@unlink($dir.'/'.$f);@rmdir($dir);}}
        notice('Identidade visual atualizada.');
    }finally{flock($lock,LOCK_UN);fclose($lock);}
    go('admin_branding');
}
function brand_view():void {
    must_owner();$c=brand_config();heading('ADMINISTRAÇÃO','Portal','Identidade visual da plataforma.');
    ?><div class="client-grid"><div class="panel"><h2>Identidade</h2><div class="profile-photo"><form action="/?view=admin_branding" method="post" enctype="multipart/form-data" class="photo-form"><?=csrf()?><input type="hidden" name="action" value="brand_logo"><label class="photo-picker" title="Alterar logo"><span class="user-avatar profile-avatar"><img src="<?=e(brand_logo_url())?>" alt="" width="100" height="100"></span><input type="file" name="photo" accept="image/jpeg,image/png,image/webp" aria-label="Alterar logo"></label><noscript><button class="btn primary" type="submit">Salvar</button></noscript></form>
    <?php if($c['asset']):?><form method="post" class="photo-remove"><?=csrf()?><input type="hidden" name="action" value="brand_reset"><button type="submit" title="Restaurar logo padrão" aria-label="Restaurar logo padrão"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 6h16 M9 6V3h6v3 M6 6l1 15h10l1-15 M10 10v7 M14 10v7"/></svg></button></form><?php endif?></div>
    <?=form('brand_name',field('Nome','brand_name','text',$c['name'],'required maxlength="120"'),'Salvar')?></div><div class="panel"><h2>Aplicações</h2><div class="row flex-wrap"><span class="user-avatar header-avatar"><img src="/?brand=64" alt="Ícone"></span><span class="user-avatar profile-avatar"><img src="<?=e(brand_logo_url())?>" alt="Logo"></span><strong><?=e($c['name'])?></strong></div><p class="small">Logo, favicon, PWA e Central Windows usam a mesma identidade.</p></div></div><?php
}
