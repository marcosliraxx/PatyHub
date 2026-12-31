<?php
declare(strict_types=1);
function customer_icon(string $key): string{return portal_icon($key);}
function device_status(array $d): string {return acc_online($d)?'<span class="badge active">Online</span>':'<span class="badge closed">Offline</span>';}
function device_paused(array $d): bool{return !empty($d['paused']);}
function device_authorized(array $d): bool{return !device_paused($d)&&(!empty($d['allow_mission'])||!empty($d['allow_computer'])||!empty($d['allow_chat'])||!empty($d['allow_update']));}
function device_search_normalize(string $s):string{
 // Match the no-script fallback to the accent-insensitive client search.
 $s=strtr($s,['Á'=>'a','À'=>'a','Â'=>'a','Ã'=>'a','Ä'=>'a','á'=>'a','à'=>'a','â'=>'a','ã'=>'a','ä'=>'a','É'=>'e','È'=>'e','Ê'=>'e','Ë'=>'e','é'=>'e','è'=>'e','ê'=>'e','ë'=>'e','Í'=>'i','Ì'=>'i','Î'=>'i','Ï'=>'i','í'=>'i','ì'=>'i','î'=>'i','ï'=>'i','Ó'=>'o','Ò'=>'o','Ô'=>'o','Õ'=>'o','Ö'=>'o','ó'=>'o','ò'=>'o','ô'=>'o','õ'=>'o','ö'=>'o','Ú'=>'u','Ù'=>'u','Û'=>'u','Ü'=>'u','ú'=>'u','ù'=>'u','û'=>'u','ü'=>'u','Ç'=>'c','ç'=>'c']);
 return strtolower(trim($s));
}
function device_filter_matches(array $d,string $search,string $filter):bool{
 if($search!==''&&!str_contains(device_search_normalize((string)$d['name']),device_search_normalize($search)))return false;
 return match($filter){'online'=>acc_online($d),'offline'=>!acc_online($d),'paused'=>device_paused($d),'authorized'=>device_authorized($d),'unauthorized'=>!device_authorized($d),default=>true};
}
function device_action_form(string $action,array $d,string $label,string $icon,string $extra=''):string{
 return '<form method="post" class="device-action-form">'.csrf().'<input type="hidden" name="action" value="'.e($action).'"><input type="hidden" name="device" value="'.e($d['id']).'">'.$extra.'<button class="btn ghost" type="submit">'.customer_icon($icon).e($label).'</button></form>';
}
function client_empty(string $title,string $desc,string $icon='computer'):void{echo '<div class="client-empty">'.customer_icon($icon).'<strong>'.e($title).'</strong><p>'.e($desc).'</p></div>';}
function customer_date(int $ts): string {if(!$ts)return 'Ainda não conectado';return (new DateTimeImmutable('@'.$ts))->setTimezone(new DateTimeZone('America/Belem'))->format('d/m/Y H:i');}
function client_entitle():void {echo '<div class="panel client-empty">'.customer_icon('shield').'<strong>Ative um plano para liberar a Central</strong><p>Escolha um plano e acompanhe a aprovação na tua conta.</p><a class="btn primary" href="/?view=billing">Consultar planos</a></div>';}

// The numeric, account-owned device ID is stable across renames and restarts.
// Use separate icon families and a deterministic high-contrast hue, not an
// identity based on current list ordering or hostname.
function device_identity(array $d): array {
 $id=max(1,(int)($d['id']??1));
 $icons=['computer','laptop','server','terminal','monitor','workstation'];
 return ['icon'=>$icons[($id-1)%count($icons)],'hue'=>(int)(($id*23)%59)];
}
function device_identity_markup(array $d):string{
 $mark=device_identity($d);
 return '<span class="device-identity device-hue-'.e($mark['hue']).'" aria-hidden="true">'.portal_icon($mark['icon']).'</span>';
}

// Literal substring lookup, parameterized and scoped to the current paired
// device and generation. It returns only authorized titles, never snippets.
function conversation_search_term(mixed $raw):string {
 if(!is_string($raw)||strlen($raw)>480||!preg_match('//u',$raw))return '';
 $term=trim($raw);return strlen($term)>=2?$term:'';
}
function conversation_search(array $u,?array $device,string $term):array {
 if($term===''||!$device||($u['role']??'')!=='client'||!entitlement($u)||empty($device['allow_history']))return [];
 return q("SELECT c.chat_id,c.title,c.updated_at,c.status,c.total FROM ph_device_chats c JOIN ph_devices d ON d.id=c.device_id AND d.generation=c.generation WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND d.allow_history=1 AND (LOCATE(?,c.title)>0 OR EXISTS (SELECT 1 FROM ph_device_chat_messages m WHERE m.device_id=c.device_id AND m.generation=c.generation AND m.chat_id=c.chat_id AND LOCATE(?,m.text)>0)) ORDER BY c.updated_at DESC,c.chat_id DESC LIMIT 100",[(int)$u['id'],(int)$device['id'],$term,$term])->fetchAll();
}

// Exact remote receipts only: no links to files or execution controls that
// the portal cannot actually authorize. Pending delivery can be cancelled;
// once accepted, execution belongs to the paired Central.
function task_receipt_actions(array $job,int $deviceId,bool $mobile=false,?array $device=null):void{
 $result=(string)($job['result']??'');$error=(string)($job['error']??'');$pending=($job['delivery']??'')==='pending';
 $controls=$device&&function_exists('portal_task_controls')?portal_task_controls($device,$job):[];
 $receipt=is_string($job['evidence_json']??null)?json_decode($job['evidence_json'],true,16):null;
 $artifacts=is_array($receipt['artifacts']??null)?$receipt['artifacts']:[];$counts=is_array($receipt['counts']??null)?$receipt['counts']:[];
 if($result===''&&$error===''&&!$pending&&!$controls&&!$artifacts&&!$counts)return;
 $icon=static fn(string $name):string=>$mobile?mobile_icon($name):portal_icon($name);
 echo '<div class="task-receipt-actions">';
 if($result!==''||$error!==''||$artifacts||$counts){
  $label=$error!==''?'Detalhes do erro':'Detalhes do resultado';
  echo '<details class="task-receipt-details"><summary class="task-action-icon" title="'.e($label).'" aria-label="'.e($label).'">'.$icon('tasks').'</summary><div class="task-receipt-body">';
  if($result!=='')echo '<p>'.e($result).'</p>';
  if($error!=='')echo '<p class="task-receipt-error">'.e($error).'</p>';
  if($counts){echo '<div class="task-evidence-counts">';foreach(['concluida'=>'Concluídas','pendente'=>'Pendentes','bloqueada'=>'Bloqueadas','incerta'=>'Incertas','recusada'=>'Recusadas','agents_done'=>'Agentes concluídos','agents_total'=>'Agentes'] as $key=>$title)if(!empty($counts[$key]))echo '<span>'.e($title).': <b>'.e((int)$counts[$key]).'</b></span>';echo '</div>';}
  if($artifacts){echo '<div class="task-evidence-list"><strong>Arquivos validados na Central</strong>';foreach($artifacts as $file){if(!is_array($file)||($file['validated']??false)!==true)continue;echo '<div class="task-evidence-file"><span>'.e($file['name']??'').'</span><small>'.e($file['format']??'').' · '.e(number_format((int)($file['bytes']??0),0,',','.')).' bytes</small><code>'.e($file['sha256']??'').'</code></div>';}echo '<p class="small">Arquivos armazenados no computador. O portal recebe apenas o comprovante.</p></div>';}
  if(!empty($receipt['delivery_incomplete']))echo '<p class="task-receipt-error">Entrega incompleta confirmada pela Central.</p>';
  echo '</div></details>';
 }
 if($pending)echo '<form method="post" class="task-receipt-cancel">'.csrf().'<input type="hidden" name="action" value="device_cancel"><input type="hidden" name="device" value="'.e($deviceId).'"><input type="hidden" name="job" value="'.e($job['id']).'"><button type="submit" class="task-action-icon task-cancel-icon" title="Cancelar envio" aria-label="Cancelar envio">'.$icon('close').'</button></form>';
 foreach(['pause'=>['Pausar tarefa','pause'],'resume'=>['Retomar tarefa','play'],'cancel'=>['Cancelar tarefa','close']] as $op=>[$label,$glyph])if(in_array($op,$controls,true)){
  echo '<form method="post" class="task-receipt-control">'.csrf().'<input type="hidden" name="action" value="device_job_control"><input type="hidden" name="device" value="'.e($deviceId).'"><input type="hidden" name="job" value="'.e($job['id']).'"><input type="hidden" name="operation" value="'.e($op).'"><input type="hidden" name="request_id" value="'.e(bin2hex(random_bytes(16))).'"><button type="submit" class="task-action-icon'.($op==='cancel'?' task-cancel-icon':'').'" title="'.e($label).'" aria-label="'.e($label).'">'.$icon($glyph).'</button></form>';
 }
 echo '</div>';
}

// Only the two cosmetic fields are fetched for the selected, authorized
// device. Never read full configuration JSON or private instructions here.
function portal_orb_appearance(array $u,?array $device):array{
 $appearance=['theme'=>'teal','look'=>'orb'];if(!$device||empty($device['allow_settings'])||!entitlement($u))return $appearance;
 try{$row=q("SELECT JSON_UNQUOTE(JSON_EXTRACT(s.values_json,'$.appearance.theme')) AS theme,JSON_UNQUOTE(JSON_EXTRACT(s.values_json,'$.appearance.look')) AS `look` FROM ph_device_settings s JOIN ph_devices d ON d.id=s.device_id AND d.generation=s.generation WHERE d.user_id=? AND d.id=? AND d.revoked=0 AND d.allow_settings=1",[(int)$u['id'],(int)$device['id']])->fetch();
 if($row&&in_array($row['theme']??null,['teal','blue','violet','amber','rose'],true))$appearance['theme']=$row['theme'];
 if($row&&in_array($row['look']??null,['orb','humanoid'],true))$appearance['look']=$row['look'];
 }catch(Throwable){}return $appearance;
}

function portal_sidebar_avatar(array $u):string{
 if(avatar_exists((int)$u['id']))return avatar_markup($u,'sidebar-avatar');
 $parts=preg_split('/\s+/u',trim((string)($u['name']??'')),-1,PREG_SPLIT_NO_EMPTY)?:[];
 $initials='';foreach(array_slice($parts,0,2) as $part)if(preg_match('/^\X/u',$part,$m))$initials.=$m[0];
 if($initials==='')$initials='P';$initials=function_exists('mb_strtoupper')?mb_strtoupper($initials,'UTF-8'):strtoupper($initials);
 return '<span class="sidebar-avatar sidebar-initials" aria-hidden="true">'.e($initials).'</span>';
}
