<?php
declare(strict_types=1);
// A central view preserves the same sidebar and selected device. Existing
// account forms keep their POST handlers and CSRF checks; settings reuse the
// real synchronized settings form and its device-scoped JSON endpoint.
if(!isset($u,$contentView)||($u['role']??null)!=='client'){http_response_code(403);return;}
?><section class="neural-view-content" aria-label="<?=e($drawerTitle??'Central')?>">
<?php if($contentView==='settings'):?>
  <?php if(!$selectedDevice||!entitlement($u)):?><div class="neural-view-heading"><h1>Configurações</h1></div><p class="neural-view-note">Selecione um computador vinculado para configurar a Central.</p><a class="neural-secondary-link" href="<?=e(portal_view_url('devices',$selectedDeviceId))?>"><?=portal_icon('computer')?>Computadores</a>
  <?php else:
    $settingsEmbedded=true;$id=$selectedDeviceId;$d=$selectedDevice;
    try{
      ['cache'=>$cache,'values'=>$values,'full'=>$full,'job'=>$job,'busy'=>$busy,'ready'=>$ready]=settings_page_read($u,$d);
      require __DIR__.'/settings-view.php';
    }catch(Throwable){?><div class="neural-view-heading"><h1>Configurações</h1></div><p class="neural-view-note" role="alert">Configurações indisponíveis neste computador. Atualize e tente novamente.</p><?php }
  endif;?>
<?php else:
    $previousView=$view;
    $view=($contentView==='overview'||$contentView==='account')?'account':$contentView;
    try{require __DIR__.'/customer-view.php';}catch(Throwable){?><p class="neural-view-note" role="alert">Não foi possível carregar esta área.</p><?php } finally {$view=$previousView;}
    if($contentView==='account'):?><nav class="neural-account-links" aria-label="Minha conta"><a class="neural-secondary-link" href="<?=e(portal_view_url('profile',$selectedDeviceId))?>"><?=portal_icon('profile')?>Perfil</a><a class="neural-secondary-link" href="<?=e(portal_view_url('billing',$selectedDeviceId))?>"><?=portal_icon('plans')?>Planos</a><a class="neural-secondary-link" href="<?=e(portal_view_url('support',$selectedDeviceId))?>"><?=portal_icon('support')?>Atendimento</a></nav><?php endif;
endif?>
</section>
