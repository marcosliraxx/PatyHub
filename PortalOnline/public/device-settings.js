(()=>{'use strict';const app=document.getElementById('settings-app');if(!app)return;const status=document.getElementById('settings-status'),detail=document.getElementById('settings-detail'),progress=document.getElementById('settings-progress');let busy=app.dataset.busy==='1',sending=false,dirty=false,polling=false,timer=0;const forms=()=>[...app.querySelectorAll('.setting-form')];const randomId=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,'0')).join('');const encoder=new TextEncoder();
function lock(){for(const form of forms()){for(const b of form.querySelectorAll('button[type=submit]'))b.disabled=sending||busy||app.dataset.ready!=='1'||b.dataset.capable==='0';}}
function clearPrivate(preserveWork=false,preservePermissions=false){for(const c of app.querySelectorAll('.card,.setting-form')){if(preserveWork&&c.closest('[data-work-area]')||preservePermissions&&c.closest('.permission-card'))continue;c.replaceChildren();c.dataset.settingsCleared='1';}if(!preserveWork&&!preservePermissions)app.querySelector('.sections')?.replaceChildren();if(!preserveWork)document.querySelector('.neural-chat-index-list')?.replaceChildren();app.dataset.ready='0';app.dataset.revision='';app.dataset.instructionRevision='';app.dataset.full='0';busy=false;dirty=false;try{sessionStorage.removeItem(settingsRefreshKey());}catch{}}
const extraPermissionLabels={active:'Ativo',disabled:'Desativado',unconfirmed:'Não confirmado',offline:'Offline',paused:'Pausado',unavailable:'Indisponível'};
function updateExtraPermissions(values){for(const badge of app.querySelectorAll('[data-permission-extra]')){const state=values?.[badge.dataset.permissionExtra];if(typeof state==='string'&&Object.hasOwn(extraPermissionLabels,state)){badge.textContent=extraPermissionLabels[state];badge.classList.toggle('granted',state==='active');}}}
function unconfirmExtraPermissions(){updateExtraPermissions({allow_power:'unconfirmed',allow_work:'unconfirmed',allow_work_control:'unconfirmed'});}
function updateWork(s){if(typeof s.work_authorized!=='boolean')return;if(!s.work_authorized){for(const n of app.querySelectorAll('[data-work-summary]'))n.textContent='Resumo não autorizado ou indisponível. Atualize após autorizar na Central.';return;}for(const metric of app.querySelectorAll('[data-work-metric]')){const n=s.work_summary?.[metric.dataset.workMetric];metric.hidden=!Number.isInteger(n)||n<0;if(!metric.hidden)metric.querySelector('strong').textContent=String(n);}for(const n of app.querySelectorAll('[data-work-fresh]'))n.textContent=(s.work_stale?'Último resumo recebido · Central offline ou desatualizada.':'Resumo sincronizado pela Central.')+' Os registros detalhados ficam no computador.';}

const resourceStates={ready:'Pronto',available:'Disponível',pending:'Pendente',installing:'Instalando',not_prepared:'Não instalado',unsupported:'Não compatível',insufficient_resources:'Recursos insuficientes',offline:'Serviço offline',not_installed:'Não instalado',needs_model:'Falta o modelo',unavailable:'Indisponível',needs_configuration:'Falta configurar',verification_failed:'Falha no teste',needs_attention:'Requer revisão'};
const resourceIcons={ollama:'IA','faster-whisper':'MIC',kokoro:'VOZ',vision:'VISÃO'};
const resourcePhases={checking:'Verificando',creating:'Preparando ambiente',resolving:'Consultando dependências',downloading:'Baixando',installing:'Instalando',model:'Baixando modelo',testing:'Testando',verifying:'Testando',starting:'Iniciando',running:'Preparando'};
const resourceOutcomes={success:'Concluído',failed:'Falhou',cancelled:'Cancelado'};
const resourceScopes=new Set(['arquivo atual','arquivos da voz','camada do modelo','instalador']);
const resourcePanel=()=>app.querySelector('#recursos');
const resourceViewed=()=>Boolean(resourcePanel()&&!resourcePanel().hidden);
const resourceName=r=>r.id==='faster-whisper'?'Microfone local':r.title;
let resourceSignature='',resourceReceipt=null;
function create(tag,cls='',content=''){const el=document.createElement(tag);if(cls)el.className=cls;if(content)el.textContent=content;return el;}
function resourceCard(r,opened,fresh){
 const row=create('article','resource-card');row.dataset.resourceCard=r.id;
 const identity=create('div','resource-identity'),icon=create('span','sv-avatar',Object.hasOwn(resourceIcons,r.id)?resourceIcons[r.id]:'MÓDULO');
 icon.setAttribute('aria-hidden','true');const name=create('div','resource-name');
 const installed=typeof r.installed==='boolean'?(r.installed?'Instalado':['verification_failed','needs_attention'].includes(r.state)?'Verificação pendente':'Não instalado'):(r.state==='ready'?'Instalação verificada':'Instalação não confirmada');
 name.append(create('h3','',resourceName(r)),create('small','',installed));identity.append(icon,name);
 const state=create('span','resource-state'+(r.state==='ready'?' good':''),Object.hasOwn(resourceStates,r.state)?resourceStates[r.state]:'Estado não reconhecido');
 const actions=create('div','resource-actions');
 if(r.can_install===true&&!['ready','needs_attention','verification_failed'].includes(r.state)){
  const details=create('details');details.open=opened;
  const action=['needs_configuration','offline'].includes(r.state)?'Ativar':'Baixar';
  const size=typeof r.approx_mb==='number'&&r.approx_mb>0?'~'+r.approx_mb.toLocaleString('pt-BR')+' MB':'tamanho variável';
  details.append(create('summary','',action+' · '+size),create('p','','Confirme a preparação deste recurso na Central.'));
  const form=create('form','setting-form');form.dataset.section='resource_download';
  for(const [key,value] of [['id',r.id],['confirmed','true']]){const input=create('input');input.type='hidden';input.name=key;input.value=value;form.append(input);}
  const confirm=create('button','save','Confirmar');confirm.type='submit';confirm.dataset.capable=fresh?'1':'0';confirm.disabled=true;
  form.append(confirm);details.append(form);actions.append(details);
 }else actions.append(create('span','sv-badge',r.can_repair===true?'Reparo na Central':r.state==='ready'?'—':'Sem ação remota'));
 row.append(identity,state,actions);return row;
}
function showResourceJob(receipt,fresh,resources=[]){
 const box=resourcePanel()?.querySelector('[data-resource-job]');if(!box)return;
 const title=box.querySelector('[data-resource-job-title]'),detail=box.querySelector('[data-resource-job-detail]'),bar=box.querySelector('progress');
 if(!receipt||typeof receipt.id!=='string'||!['running','pending','success','failed','cancelled'].includes(receipt.status)){box.hidden=true;title.textContent=detail.textContent='';bar.hidden=true;bar.removeAttribute('value');return;}
 const running=['running','pending'].includes(receipt.status);
 const resource=resources.find(r=>r.id===receipt.id);
 const initialName=[...resourcePanel().querySelectorAll('[data-resource-card]')].find(r=>r.dataset.resourceCard===receipt.id)?.querySelector('h3')?.textContent;
 const name=resource?resourceName(resource):initialName||'Recurso local';
 const label=running?(Object.hasOwn(resourcePhases,receipt.phase)?resourcePhases[receipt.phase]:'Preparando'):resourceOutcomes[receipt.status];
 const measured=running&&typeof receipt.progress==='number'&&Number.isFinite(receipt.progress)&&receipt.progress>=0&&receipt.progress<=100&&resourceScopes.has(receipt.scope);
 const bytes=measured&&Number.isSafeInteger(receipt.downloaded_bytes)&&Number.isSafeInteger(receipt.total_bytes)&&receipt.downloaded_bytes>=0&&receipt.total_bytes>0&&receipt.downloaded_bytes<=receipt.total_bytes;
 title.textContent=(fresh?'':'Último estado · ')+name+' · '+label;
 const size=n=>(n/1048576).toLocaleString('pt-BR',{maximumFractionDigits:1})+' MiB';
 detail.textContent=!fresh?'Aguardando confirmação atual da Central.':measured?receipt.scope+' · '+Math.floor(receipt.progress)+'%'+(bytes?' · '+size(receipt.downloaded_bytes)+' / '+size(receipt.total_bytes):''):running?'Etapa em andamento, duração não mensurada.':'Recebido da Central.';
 bar.hidden=!running||!fresh;
 if(measured&&fresh)bar.value=receipt.progress;else bar.removeAttribute('value');
 bar.setAttribute('aria-label',measured&&fresh?'Progresso de '+receipt.scope+': '+Math.floor(receipt.progress)+'%':'Etapa em andamento, duração não mensurada');
 box.hidden=false;
}
function updateResourceView(view){
 const panel=resourcePanel(),grid=panel?.querySelector('[data-resource-grid]');if(!grid)return;
 const fresh=Boolean(view?.available===true&&view.fresh===true);
 const caption=panel.querySelector('[data-resource-fresh]');
 if(!view){
  caption.textContent='Último estado recebido · sincronização indisponível.';
  for(const b of grid.querySelectorAll('button[type=submit]'))b.dataset.capable='0';
  showResourceJob(resourceReceipt,false);return;
 }
 const resources=view.available===true&&Array.isArray(view.resources)?view.resources.filter(r=>r&&typeof r.id==='string'&&typeof r.title==='string'&&typeof r.state==='string'):[];
 caption.textContent=view.available!==true?'Nenhum estado recebido da Central.':fresh?'Estados sincronizados pela Central.':'Último estado recebido · Central offline, pausada ou desatualizada.';
 const signature=JSON.stringify(resources);
 if(signature!==resourceSignature){
  const opened=new Set([...grid.querySelectorAll('[data-resource-card] details[open]')].map(d=>d.closest('[data-resource-card]').dataset.resourceCard));
  grid.replaceChildren(...resources.map(r=>resourceCard(r,opened.has(r.id),fresh)));resourceSignature=signature;
 }
 for(const b of grid.querySelectorAll('button[type=submit]'))b.dataset.capable=fresh?'1':'0';
 panel.querySelector('[data-resource-empty]').hidden=resources.length>0;
 resourceReceipt=view.available===true?view.activity:null;
 showResourceJob(resourceReceipt,fresh,resources);
}

function show(a,b=''){status.textContent=a;detail.textContent=b;status.closest('.status').classList.toggle('status-compact',a==='Nenhuma alteração pendente');}
async function request(payload){const response=await fetch(app.dataset.url,{method:'POST',credentials:'same-origin',cache:'no-store',headers:{'Content-Type':'application/json','X-CSRF-Token':app.dataset.csrf},body:JSON.stringify(payload)});const out=await response.json();if(!response.ok||!out.ok)throw new Error(out.error||'Não foi possível concluir.');return out;}
function read(form){const payload={};for(const el of form.elements){if(!el.name||el.type==='submit')continue;let v=el.type==='checkbox'?el.checked:el.dataset.number==='1'?Number(el.value):el.dataset.lines==='1'?el.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean):el.dataset.nullable==='1'&&!el.value?null:(el.dataset.boolean==='1'||el.name==='confirmed')?el.value==='true':el.value;payload[el.name]=v;}return payload;}
async function instructions(text,revision,upload){const bytes=encoder.encode(text);if(bytes.length>8000000||Array.from(text).length>2000000)throw new Error('Máximo de dois milhões de caracteres.');const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),x=>x.toString(16).padStart(2,'0')).join('');let offset=0;do{let end=Math.min(bytes.length,offset+100000);while(end<bytes.length&&(bytes[end]&192)===128)end--;const chunk=new TextDecoder('utf-8',{fatal:true}).decode(bytes.subarray(offset,end));const result=await request({action:'instruction_chunk',upload_id:upload,expected_revision:revision,sha256:hash,total:bytes.length,offset,text:chunk});if(result.received!==end)throw new Error('Posição de envio inválida.');offset=end;progress.hidden=false;progress.textContent=`Enviando instruções: ${offset} de ${bytes.length} bytes`;}while(offset<bytes.length);return request({action:'instruction_commit',upload_id:upload,expected_revision:revision});}
document.addEventListener('input',e=>{if(app.contains(e.target)&&e.target.closest('.setting-form')){dirty=true;if(e.target.name==='rate'){const label=e.target.closest('.setting-form').querySelector('[data-rate-label]');if(label)label.textContent=Number(e.target.value).toFixed(2)+'×';}}});document.addEventListener('submit',async e=>{const f=e.target.closest('.setting-form');if(!f||!app.contains(f))return;e.preventDefault();if(busy||sending||app.dataset.ready!=='1')return;sending=true;lock();const section=f.dataset.section,payload=read(f),rid=randomId();try{show('Enviando configuração…');if(section==='instructions')await instructions(payload.text,app.dataset.instructionRevision,rid);else await request({action:'device_settings',request_id:rid,section,expected_revision:app.dataset.revision,payload});busy=true;dirty=false;show('Alteração enviada','Aguardando a confirmação da Central deste computador.');progress.hidden=true;}catch(e){show('Não foi possível enviar',e.message);progress.hidden=true;}finally{sending=false;lock();schedule();}});
// Reload private configuration only after its confirmed revision changed,
// never as a repetitive full-page poll. Preserve tab, scroll and unsaved work.
const settingsRefreshKey=()=>`paty-settings-refresh:${location.pathname}${location.search}`;
function autoRefreshSettings(s){
 if(dirty||sending||busy||s.ready!==true||document.hidden||[...app.querySelectorAll('details[open]')].some(el=>el.getClientRects().length!==0))return false;
 const active=document.activeElement;
 if(active?.matches('input,select,textarea,[contenteditable=true]'))return false;
 const revision=JSON.stringify([s.revision,s.instruction_revision,s.full===true]);
 try{
  const key=settingsRefreshKey(),previous=JSON.parse(sessionStorage.getItem(key)||'null');
  if(previous?.revision===revision)return false; // Stale/cache failure: no reload loop.
  sessionStorage.setItem(key,JSON.stringify({revision,restore:true,page:window.scrollY,content:app.querySelector('.settings-content-scroll')?.scrollTop||0}));
 }catch{return false;}
 location.reload();return true;
}
function restoreSettingsScroll(){
 try{
  const key=settingsRefreshKey(),saved=JSON.parse(sessionStorage.getItem(key)||'null');
  if(!saved?.restore)return;
  sessionStorage.setItem(key,JSON.stringify({...saved,restore:false}));
  requestAnimationFrame(()=>{window.scrollTo(0,saved.page||0);const scroll=app.querySelector('.settings-content-scroll');if(scroll)scroll.scrollTop=saved.content||0;});
 }catch{}
}
async function poll(){if(polling||sending||document.hidden)return;polling=true;try{const wantsResources=resourceViewed();const r=await fetch(app.dataset.url+'&state=1'+(wantsResources?'&resources=1':''),{credentials:'same-origin',cache:'no-store'});if([401,403,404].includes(r.status)){clearPrivate();show('Configuração não autorizada','Entre novamente ou selecione outro computador.');return;}if(!r.ok)throw new Error();const s=await r.json();if(!s.ok)throw new Error();if(s.permissions&&typeof s.permissions==='object')for(const badge of app.querySelectorAll('[data-permission-state]')){const active=s.permissions[badge.dataset.permissionState];if(typeof active==='boolean'){badge.textContent=active?'Ativo':'Desativado';badge.classList.toggle('granted',active);}}if(s.permission_extra&&typeof s.permission_extra==='object')updateExtraPermissions(s.permission_extra);else unconfirmExtraPermissions();updateWork(s);if(!s.authorized){clearPrivate(s.work_authorized===true,true);show('Configuração não autorizada','A sincronização foi desativada no computador.');return;}if(wantsResources)updateResourceView(s.resource_view||null);const changed=app.dataset.revision!==s.revision||app.dataset.instructionRevision!==s.instruction_revision;busy=s.busy;app.dataset.ready=s.ready&&!changed?'1':'0';if(s.label)show(s.label,s.detail||'');if(changed&&!busy){if(autoRefreshSettings(s))return;show('Configuração atualizada no computador',dirty?'Recarregue para obter a revisão atual antes de salvar. Teu texto foi mantido.':'Aguarde a atualização automática ou recarregue quando terminares de consultar esta tela.');}const ip=document.getElementById('instruction-progress');if(ip)ip.textContent=`${s.received} de ${s.total} bytes sincronizados`;if(s.full&&app.dataset.full!=='1'){if(autoRefreshSettings(s))return;show('Instruções sincronizadas','Aguarde a atualização automática ou recarregue quando terminares de consultar esta tela.');}}catch{app.dataset.ready='0';updateResourceView(null);unconfirmExtraPermissions();for(const n of app.querySelectorAll('[data-work-summary]'))n.textContent='Resumo indisponível. Atualize para consultar novamente.';show('Sem conexão com a Central','Aguarde e atualize antes de enviar.');}finally{polling=false;lock();schedule();}}
function schedule(){clearTimeout(timer);if(!document.hidden)timer=setTimeout(()=>{if(sending||polling)schedule();else poll();},busy?1700:5000);}document.addEventListener('visibilitychange',()=>{clearTimeout(timer);if(!document.hidden)poll();});const tabs=[...app.querySelectorAll('[data-settings-tab]')],groups=[...app.querySelectorAll('[data-settings-group]')];
function selectTab(key){for(const tab of tabs){const active=tab.dataset.settingsTab===key;tab.setAttribute('aria-pressed',String(active));tab.classList.toggle('active',active);}for(const group of groups)group.hidden=!['all',key].includes(group.dataset.settingsGroup);const current=tabs.find(tab=>tab.dataset.settingsTab===key);if(current){const strip=current.parentElement;const a=current.getBoundingClientRect(),b=strip.getBoundingClientRect();if(a.left<b.left)strip.scrollLeft+=a.left-b.left-2;else if(a.right>b.right)strip.scrollLeft+=a.right-b.right+2;}}
for(const tab of tabs)tab.addEventListener('click',()=>{selectTab(tab.dataset.settingsTab);const url=new URL(location.href);url.searchParams.set('tab',tab.dataset.settingsTab);history.replaceState(history.state,'',url.pathname+url.search+url.hash);if(resourceViewed())void poll();});
if(app.dataset.directGroup){selectTab(app.dataset.directGroup)}else if(tabs.length){const requestedTab=new URL(location.href).searchParams.get('tab');const requested=['portal','windows'].includes(requestedTab)?'piloto':requestedTab;selectTab(tabs.some(t=>t.dataset.settingsTab===requested)?requested:tabs[0].dataset.settingsTab);}

restoreSettingsScroll();
try{const box=resourcePanel()?.querySelector('[data-resource-job]');if(box){resourceReceipt=JSON.parse(box.dataset.initial||'null');showResourceJob(resourceReceipt,box.dataset.initialFresh==='1');}}catch{}
if(resourceViewed())void poll();
app.addEventListener('click',e=>{
 const b=e.target.closest('[data-setting-choice]');
 if(b){const f=b.closest('.setting-form');if(!f)return;const name=b.dataset.settingChoice,input=f.elements.namedItem(name);if(!input)return;
 input.value=b.dataset.settingValue;for(const v of f.querySelectorAll('[data-setting-choice]'))if(v.dataset.settingChoice===name){const active=v===b;v.classList.toggle('active',active);v.setAttribute('aria-pressed',String(active));}
 if(name==='voiceMode')for(const panel of f.querySelectorAll('[data-voice-panel]'))panel.hidden=panel.dataset.voicePanel!==input.value;
 dirty=true;return;
 }
 if(e.target.closest('[data-resource-refresh]')){void poll();return;}
 if(e.target.closest('[data-settings-refresh]')){if(sending||busy){show('Alteração em andamento','Aguarde o retorno da Central.');return;}if(dirty){show('Alterações não salvas','Salve antes de atualizar ou recarregue a página para descartar as alterações.');return;}location.reload();}
});

const memorySearch=app.querySelector('[data-memory-search]');if(memorySearch)memorySearch.addEventListener('input',()=>{const norm=v=>v.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase('pt-BR');const needle=norm(memorySearch.value.trim());let n=0;for(const row of app.querySelectorAll('[data-memory-row]')){row.hidden=!norm(row.querySelector('textarea')?.value||'').includes(needle);if(!row.hidden)n++;}const count=app.querySelector('[data-memory-count]');if(count)count.textContent=n+' memórias';});lock();schedule();})();
