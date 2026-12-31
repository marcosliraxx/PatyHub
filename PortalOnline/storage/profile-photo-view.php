<?php
declare(strict_types=1);
// Include from an authenticated profile renderer; avatar_action validates
// the account/session and CSRF server-side, never an ID from this form.
if(!isset($u,$photoAction)||!is_array($u)||!is_string($photoAction))return;
?><div class="profile-photo">
<form action="<?=e($photoAction)?>" method="post" enctype="multipart/form-data" class="photo-form"><?=csrf()?><input type="hidden" name="action" value="avatar_upload"><label title="Alterar foto" class="photo-picker"><?=avatar_markup($u,'profile-avatar')?><?php if(!avatar_exists((int)$u['id'])):?><span class="photo-placeholder-caption">Foto</span><?php endif?><input type="file" name="photo" accept="<?=e(function_exists('avatar_accept')?avatar_accept():'image/jpeg,image/png,image/webp')?>" aria-label="Alterar foto"></label><noscript><button class="btn primary" type="submit">Salvar</button></noscript></form>
<?php if(avatar_exists((int)$u['id'])):?><form action="<?=e($photoAction)?>" method="post" class="photo-remove"><?=csrf()?><input type="hidden" name="action" value="avatar_remove"><button type="submit" title="Remover foto" aria-label="Remover foto"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 6h16 M9 6V3h6v3 M6 6l1 15h10l1-15 M10 10v7 M14 10v7"/></svg></button></form><?php endif?></div>
