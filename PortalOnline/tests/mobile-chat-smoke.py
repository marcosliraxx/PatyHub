"""Actual mobile PHP presentation + canonical 415 client-history.php with synthetic storage.
No production data or network. Browser exercises the same HTTP auth/CSRF/redirect shape.
"""
import os,shutil,socket,subprocess,tempfile,time,json,urllib.request,urllib.error,urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
here=Path(__file__).resolve().parents[1]; source=here/'storage';php=os.getenv('PHP_BIN','php');cid='c'*32;other='d'*32
with tempfile.TemporaryDirectory(prefix='paty-mobile-chat-') as td:
 root=Path(td);(root/'public').mkdir();(root/'storage').mkdir();shutil.copytree(here/'public/mobile',root/'public/mobile');shutil.copy(here/'public/update-receipt.js',root/'public/update-receipt.js');shutil.copy(here/'public/update-receipt.css',root/'public/update-receipt.css')
 for name in ['client-history.php','customer-helpers.php','device-update-view.php','mobile-shell.php']:shutil.copy(source/name,root/'storage'/name)
 shutil.copy(here.parent/'PatyHubPremium/web/brand-default.png',root/'public/brand.png');(root/'public/index.php').write_text("<?php if(isset($_GET['brand'])){header('Content-Type: image/png');readfile(__DIR__.'/brand.png');exit;}http_response_code(404);")
 statefile=root/'state.json';statefile.write_text(json.dumps({'offline':False,'history':True,'messages':30,'posts':[],'allow_update':True}))
 (root/'storage/portal.php').write_text('''<?php
function portal_headers(){header('Cache-Control: no-store');}
function portal_session(){}
function e($v){return htmlspecialchars((string)$v,ENT_QUOTES|ENT_SUBSTITUTE,'UTF-8');}
function csrf(){return '<input type="hidden" name="csrf" value="qa-token">';}
function user(){return ($_COOKIE['qa']??'')==='a'?['id'=>101,'role'=>'client','status'=>'active','plan_id'=>1]:(($_COOKIE['qa']??'')==='b'?['id'=>102,'role'=>'client','status'=>'active','plan_id'=>1]:null);}
function state(){return json_decode(file_get_contents(dirname(__DIR__).'/state.json'),true);}
function process($action):never{if(($_POST['csrf']??'')!=='qa-token')throw new DomainException('Sessão expirada');if($_POST['device']!=='11'||user()['id']!==101)throw new DomainException('Computador não autorizado');$s=state();if($action==='device_update'){if(($_POST['confirm_update']??'')!=='1'||!$s['allow_update'])throw new DomainException('Atualização não autorizada');$s['update_job']=['id'=>$_POST['request_id'],'delivery'=>'accepted','job_status'=>'installing','progress'=>'Instalando pacote oficial','result'=>'','message'=>'','error'=>'','created'=>time()];$s['update_posts'][]=$_POST;file_put_contents(dirname(__DIR__).'/state.json',json_encode($s));header('Location: /?view=operation&device=11',true,303);exit;}if($action!=='device_submit'||($_POST['kind']??'')!=='chat')throw new DomainException('Operação inválida');$s['posts'][]=$_POST;$s['messages']++;file_put_contents(dirname(__DIR__).'/state.json',json_encode($s));$chat=$_POST['chat_id']?:str_repeat('c',32);header('Location: /?view=operation&device=11&chat='.$chat,true,303);exit;}
function q($sql,$p){$s=state();$u=user();$rows=[];
 if(str_contains($sql,'FROM ph_devices WHERE user_id=? AND id=? AND revoked=0')){if($p!==[$u['id'],(int)$p[1]])throw new RuntimeException('tenant mismatch');if($u['id']===101&&$p[1]===11)$rows=[['id'=>11,'name'=>'Meu PC QA','generation'=>str_repeat('a',32),'active'=>!$s['offline'],'revoked'=>0,'paused'=>0,'last_seen'=>time(),'allow_chat'=>1,'allow_history'=>$s['history'],'allow_update'=>$s['allow_update'],'client_version'=>$s['version']??'4.0.17']];}
 elseif(str_contains($sql,'FROM ph_device_chats c')){if($p!==[101,11])throw new RuntimeException('tenant mismatch');$rows=[['chat_id'=>str_repeat('c',32),'title'=>'Conversa de teste','updated_at'=>'2026-12-30T04:00:00+00:00','status'=>'idle','total'=>$s['messages']],['chat_id'=>str_repeat('d',32),'title'=>'Outra conversa','updated_at'=>'2026-12-29T03:00:00+00:00','status'=>'idle','total'=>1]];}
 elseif(str_contains($sql,'FROM ph_device_chat_messages m')){if($p[0]!==101||$p[1]!==11||!in_array($p[2],[str_repeat('c',32),str_repeat('d',32)],true))throw new RuntimeException('foreign conversation');$c=$p[2]===str_repeat('c',32);$n=$c?$s['messages']:1;if(str_contains($sql,'COUNT(*)'))$rows=[[$n]];else for($i=$n-1;$i>=0;$i--){$content=$c?($i===0?'Oi, Paty!':($i===1?'Olá! Posso ajudar.':('Mensagem '.$i.' — conteúdo de teste para validar a rolagem.'))):'Outra conversa privada';if($c&&$i===$n-1&&!empty($s['posts']))$content='Resposta local sincronizada';$rows[]=['position'=>$i,'id'=>str_pad(dechex($i+1),32,'0',STR_PAD_LEFT),'role'=>$i%2===0?'user':'assistant','text'=>$content,'time'=>'2026-12-30T04:00:00+00:00','provider'=>'','model'=>''];}}
 elseif(str_contains($sql,"j.kind='update'")){if($p!==[101,11])throw new RuntimeException('tenant update');$rows=isset($s['update_job'])?[$s['update_job']]:[];}
 elseif(str_contains($sql,'FROM ph_device_jobs j')){if($p[0]!==101||$p[1]!==11)throw new RuntimeException('tenant');$rows=!empty($s['running'])?[['id'=>str_repeat('9',32),'delivery'=>'accepted','job_status'=>'running','message'=>'','error'=>'','result'=>'Texto parcial real','created'=>time()]]:[];}
 else throw new RuntimeException('unexpected query');return new class($rows){function __construct(private $r){}function fetch(){return $this->r[0]??false;}function fetchAll(){return $this->r;}function fetchColumn(){return $this->r[0][0]??false;}};
}
''')
 (root/'storage/account-devices.php').write_text('''<?php function entitlement($u){return $u&&$u['role']==='client'&&$u['plan_id']===1;}function acc_update_terminal($j){return in_array($j['job_status']??'',['completed','failed','interrupted'],true)||in_array($j['delivery']??'',['cancelled','expired','rejected'],true);}function acc_online($d){return (bool)$d['active']&&!(bool)$d['revoked']&&time()-$d['last_seen']<30;}function history_id($v){return is_string($v)&&preg_match('/^[a-f0-9]{32}$/D',$v);}function acc_str($v,$m){return substr($v,0,$m);}''')
 with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
 server=subprocess.Popen([php,'-n','-S',f'127.0.0.1:{port}','-t',str(root/'public')],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 base=f'http://127.0.0.1:{port}';url=base+'/mobile/chat.php?device=11&chat='+cid
 class NoRedirect(urllib.request.HTTPRedirectHandler):
  def redirect_request(self,*a,**kw):return None
 opener=urllib.request.build_opener(NoRedirect)
 def get(addr=url,cookie='',post=None):
  r=urllib.request.Request(addr,data=urllib.parse.urlencode(post).encode() if post is not None else None,headers={'Cookie':'qa='+cookie})
  try:r=opener.open(r,timeout=4)
  except urllib.error.HTTPError as e:r=e
  return r.status,r.headers,r.read().decode()
 def update(**fields):
  s=json.loads(statefile.read_text());s.update(fields);statefile.write_text(json.dumps(s))
 try:
  for _ in range(50):
   try:get();break
   except OSError:time.sleep(.1)
  assert get()[0]==303
  assert get(cookie='b')[0]==404
  bad=get(base+'/mobile/chat.php?device=11&chat='+'f'*32,cookie='a');assert bad[0]==200 and 'Oi, Paty!' not in bad[2] and 'disabled' in bad[2]
  bad=get(cookie='a',post={'action':'device_submit','kind':'chat','device':'11','chat_id':cid,'objective':'test','csrf':'bad'});assert bad[0]==422 and 'Sessão expirada' in bad[2]
  print('PASS mobile route auth/ownership, invalid chat and CSRF denial')
  with sync_playwright() as pw:
   opts={'headless':True,'args':['--no-sandbox']}
   if os.getenv('CHROMIUM_BIN'):opts['executable_path']=os.environ['CHROMIUM_BIN']
   browser=pw.chromium.launch(**opts)
   ctx=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True);ctx.add_cookies([{'name':'qa','value':'a','url':base}]);page=ctx.new_page();page.goto(url);page.clock.install()
   expect(page.locator('.bubble.outgoing')).to_have_count(15);expect(page.locator('.bubble.incoming')).to_have_count(15)
   expect(page.locator('.header-copy')).to_contain_text('Meu PC QA');assert page.evaluate('document.documentElement.scrollWidth<=innerWidth && document.documentElement.scrollHeight<=innerHeight')
   assert page.locator('#chat-form').bounding_box()['y']+page.locator('#chat-form').bounding_box()['height']<=844
   gear=page.locator(".mobile-settings-menu>summary");gear.click();expect(page.locator(".mobile-settings-popover")).to_be_visible();expect(page.locator(".mobile-settings-popover a")).to_have_text(["Configurações","Trabalho","Conhecimento","Controle"]);expect(page.locator(".mobile-settings-popover").get_by_role("link",name="Controle")).to_have_attribute("href","/device-settings.php?device=11&from=mobile&group=controle");page.keyboard.press("Escape");expect(page.locator(".mobile-settings-popover")).to_be_hidden();gear.click();page.locator(".header-copy").click();expect(page.locator(".mobile-settings-popover")).to_be_hidden()

   # iPhone keyboard can pan the visual viewport independently of the layout.
   # Exercise both events with a nonzero offset while retaining the real page.
   page.locator('#message').focus()
   page.evaluate('''() => {window.__qaViewport={top:210,height:390};Object.defineProperties(visualViewport,{offsetTop:{configurable:true,get:()=>window.__qaViewport.top},height:{configurable:true,get:()=>window.__qaViewport.height}});visualViewport.dispatchEvent(new Event('resize'));visualViewport.dispatchEvent(new Event('scroll'));}''')
   page.clock.fast_forward(100)
   assert page.evaluate('''()=>{const a=document.querySelector('#mobile-chat').getBoundingClientRect(),c=document.querySelector('#chat-form').getBoundingClientRect();return Math.abs(a.top-210)<2&&Math.abs(a.bottom-600)<2&&c.bottom<=601&&c.top>480&&document.querySelector('#mobile-chat').classList.contains('keyboard-open')}''')
   page.evaluate('''()=>{window.__qaViewport.top=125;visualViewport.dispatchEvent(new Event('scroll'));}''');page.clock.fast_forward(100)
   assert page.evaluate("Math.abs(document.querySelector('#mobile-chat').getBoundingClientRect().top-125)<2")
   page.locator('#message').blur()
   page.evaluate('''()=>{delete visualViewport.offsetTop;delete visualViewport.height;visualViewport.dispatchEvent(new Event('resize'));visualViewport.dispatchEvent(new Event('scroll'));}''');page.clock.fast_forward(800)
   assert page.evaluate("document.querySelector('#mobile-chat').getBoundingClientRect().top===0&&!document.querySelector('#mobile-chat').classList.contains('keyboard-open')")
   expect(page.locator('.mobile-bottom-nav')).to_be_visible()
   print('PASS keyboard viewport pan/resize: composer stays above keyboard; navigation restored')
   assert page.locator('.chat-header img').evaluate('el=>el.complete&&el.naturalWidth>0');screenshot=os.getenv('QA_SCREENSHOT');
   if screenshot:page.screenshot(path=screenshot)
   # An update uses an explicit confirmation, no request until confirmed, and
   # stays in the selected mobile conversation after the real redirect.
   page.get_by_role('button',name='Conversas',exact=True).click();expect(page.locator('.device-update')).to_be_visible();page.locator('.update-confirm summary').click();assert not json.loads(statefile.read_text()).get('update_posts');update(allow_update=False);page.clock.fast_forward(5000);expect(page.get_by_role('button',name='Confirmar atualização')).to_have_count(0);expect(page.get_by_role('button',name='Atualizar aplicativo')).to_be_disabled();update(allow_update=True);page.clock.fast_forward(5000);page.locator('.update-confirm summary').click();page.get_by_role('button',name='Confirmar atualização').click();expect(page.locator('.device-update')).to_contain_text('Instalando pacote oficial');assert 'device=11' in page.url and 'chat='+cid in page.url;assert len(json.loads(statefile.read_text())['update_posts'])==1;expect(page.get_by_role('button',name='Confirmar atualização')).to_have_count(0)
   job=json.loads(statefile.read_text())['update_job'];job.update(job_status='completed',progress='',result='Versão confirmada');update(update_job=job,version='4.0.18');page.clock.fast_forward(2000);expect(page.locator('.device-update')).to_contain_text('Concluída');expect(page.locator('.device-update')).to_contain_text('4.0.18');expect(page.locator('.update-spinner')).to_have_count(0);page.clock.fast_forward(4500);expect(page.locator('#conversation-drawer')).to_be_hidden()
   print('PASS mobile remote update: explicit confirm, real same-device POST redirect, progress, completion and actual version')
   # Select conversation then return to original real chat.
   page.get_by_role('button',name='Conversas',exact=True).click();expect(page.locator('#conversation-drawer')).to_be_visible();page.get_by_role('link',name='Outra conversa').click();expect(page.locator('.bubble')).to_contain_text('Outra conversa privada');page.get_by_role('button',name='Conversas',exact=True).click();page.get_by_role('link',name='Conversa de teste').click();expect(page.locator('.bubble')).to_have_count(30)
   message=page.locator('#message');message.fill('Oi mundo');message.evaluate('el=>el.setSelectionRange(3,3)');page.get_by_role('button',name='Emojis',exact=True).click();page.get_by_role('button',name='Inserir 😊',exact=True).click();expect(message).to_have_value('Oi 😊mundo')
   message.evaluate('el=>el.setSelectionRange(2,2)');page.locator('#chat-scroll').evaluate('el=>el.scrollTop=80');update(messages=31);page.clock.fast_forward(5000);expect(page.locator('.bubble')).to_have_count(31);expect(message).to_have_value('Oi 😊mundo');assert message.evaluate('el=>el.selectionStart')==2;assert page.locator('#chat-scroll').evaluate('el=>el.scrollTop')<250
   page.get_by_role('button',name='Enviar mensagem',exact=True).click();expect(message).to_have_value('');expect(page.locator('.bubble')).to_have_count(32);expect(page.locator('.bubble').last).to_contain_text('Resposta local sincronizada');s=json.loads(statefile.read_text());assert s['posts'][-1]['chat_id']==cid and s['posts'][-1]['csrf']=='qa-token' and s['posts'][-1]['objective']=='Oi 😊mundo';assert '/mobile/chat.php?' in page.url
   update(running=True);page.clock.fast_forward(5000);expect(page.locator('.streaming')).to_contain_text('Texto parcial real');expect(page.locator('.streaming')).to_contain_text('Resposta em andamento');update(running=False);page.clock.fast_forward(2000);expect(page.locator('.streaming')).to_have_count(0);
   message.fill('Rascunho preservado');update(offline=True);page.clock.fast_forward(5000);expect(page.get_by_role('button',name='Enviar mensagem')).to_be_disabled();expect(message).to_have_value('Rascunho preservado');update(offline=False);page.clock.fast_forward(5000);expect(page.get_by_role('button',name='Enviar mensagem')).to_be_enabled();update(history=False);page.clock.fast_forward(5000);expect(page.locator('.bubble')).to_have_count(0);expect(message).to_have_value('Rascunho preservado');expect(page.get_by_role('button',name='Enviar mensagem')).to_be_disabled()
   print('PASS Chromium 390x844: bubbles/timestamps/fixed input, history selection, emoji insertion, draft/cursor/scroll polling, actual POST redirect and reply, offline/pause of send, history revocation')
   ctx.close();browser.close()
 finally:server.terminate();server.wait(timeout=4)
