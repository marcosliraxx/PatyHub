"""Native mobile shell, real PHP routes with synthetic account storage; no live service."""
import os,shutil,subprocess,tempfile,socket,time,json,urllib.request,urllib.error,urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
here=Path(__file__).resolve().parents[1];php=os.getenv('PHP_BIN','php');ua='Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1'
with tempfile.TemporaryDirectory(prefix='paty-native-mobile-') as td:
 root=Path(td);(root/'public').mkdir();(root/'storage').mkdir();shutil.copytree(here/'public/mobile',root/'public/mobile');shutil.copy(here/'public/index.php',root/'public/index.php')
 for n in ['portal.css','admin-layout.css','customer-layout.css','sidebar.css','device-settings.css','device-settings.js','pwa.js','update-receipt.js','update-receipt.css','profile-photo.js','profile-photo.css','account-plan.css','workbench.css','workbench.js']:shutil.copy(here/'public'/n,root/'public'/n)
 for n in ['mobile-shell.php','mobile-panel-view.php','device-update-view.php','settings-view.php','settings-permissions-view.php','power-view.php','power-control.php','profile-photo-view.php','customer-helpers.php','workbench-view.php']:shutil.copy(here/'storage'/n,root/'storage'/n)
 shutil.copy(here.parent/'PatyHubPremium/web/brand-default.png',root/'public/brand.png');(root/'state.json').write_text(json.dumps({'posts':[]}))
 # Actual settings view render fixture with mobile nav; endpoint itself covered separately.
 view=(here/'tests/settings-render-fixture.php').read_text().replace("require __DIR__.'/../storage/settings-view.php';", "require __DIR__.'/../storage/mobile-shell.php';$settingsContext=in_array($_GET['group']??null,['trabalho','conhecimento','controle'],true)?$_GET['group']:'settings';require __DIR__.'/../storage/settings-view.php';")
 (root/'public/device-settings.php').write_text(view);shutil.copy(here/'tests/settings-render-values.php',root/'public/settings-render-values.php')
 (root/'storage/portal.php').write_text('''<?php
function portal_headers(){header('Cache-Control: no-store');}
function portal_session(){$_SESSION=['csrf'=>'qa-token'];if(isset($_COOKIE['desktop']))$_SESSION['presentation']='desktop';}
function e($v){return htmlspecialchars((string)$v,ENT_QUOTES|ENT_SUBSTITUTE,'UTF-8');}
function csrf(){return '<input type="hidden" name="csrf" value="qa-token">';}
function cfg(){return ['ok'=>true];}
function user(){return match($_COOKIE['qa']??''){ 'a'=>['id'=>101,'role'=>'client','status'=>'active','plan_id'=>1,'name'=>'Cliente QA','email'=>'qa@example.invalid'],'owner'=>['id'=>102,'role'=>'owner','status'=>'active','plan_id'=>0,'name'=>'Admin QA','email'=>'owner@example.invalid'],default=>null};}
function must_user(){return user()?:go('login');}function must_owner(){return user()?:go('login');}
function go($v='home',$d=0,$c='',$r=''):never{header('Location: /?view='.$v.($d?'&device='.$d:''),true,303);exit;}
function state(){return json_decode(file_get_contents(dirname(__DIR__).'/state.json'),true);}
function process($a):never{if(($_POST['csrf']??'')!=='qa-token')throw new DomainException('Sessão expirada');$s=state();$s['posts'][]=$_POST;file_put_contents(dirname(__DIR__).'/state.json',json_encode($s));if($a==='login')go('account');if($a==='device_work_control'&&($_POST['source']??'')==='template'){header('Location: /?view=operation&device=11&panel=fila&tab=modelos',true,303);exit;}if($a==='device_submit'||$a==='device_cancel'||$a==='device_job_control')go('operation',11);if(str_starts_with($a,'device_'))go('devices');if($a==='profile'||$a==='change_password')go('profile');if($a==='request_plan')go('billing');if($a==='ticket')go('support');if($a==='logout')go('home');go('account');}
function plans(){return [['id'=>1,'name'=>'Plano QA','description'=>'Plano de teste','price_cents'=>null]];}function money($v){return 'Sob consulta';}
function q($sql,$p){$rows=[];
 if(str_contains($sql,'FROM ph_devices WHERE user_id=? AND revoked=0')){if($p!==[101])throw new RuntimeException('tenant');$rows=[['id'=>11,'name'=>'Meu PC QA','generation'=>str_repeat('a',32),'active'=>1,'revoked'=>0,'paused'=>0,'last_seen'=>time(),'allow_chat'=>1,'allow_task_control'=>1,'task_control_revision'=>str_repeat('a',32),'allow_history'=>1,'allow_mission'=>1,'allow_computer'=>1,'allow_update'=>1,'allow_settings'=>1,'client_version'=>'4.0.18'],['id'=>12,'name'=>'PC offline','generation'=>str_repeat('b',32),'active'=>0,'revoked'=>0,'paused'=>0,'last_seen'=>0,'allow_chat'=>0,'allow_history'=>0,'allow_mission'=>0,'allow_computer'=>0,'allow_update'=>0,'allow_settings'=>0,'client_version'=>'4.0.17']];}
 elseif(str_contains($sql, "j.kind='update'")){if($p[0]!==101||!in_array($p[1],[11,12],true))throw new RuntimeException('tenant');$rows=[];}
 elseif(str_contains($sql,'FROM ph_device_jobs j')){if($p!==[101,11])throw new RuntimeException('tenant job');$rows=[['id'=>str_repeat('d',32),'kind'=>'mission','objective'=>'Relatório QA','delivery'=>'accepted','created'=>time(),'job_status'=>'running','progress'=>'Processando','result'=>'Relatório gerado <script>QA</script>','error'=>'','message'=>''],['id'=>str_repeat('e',32),'kind'=>'mission','objective'=>'Pendente QA','delivery'=>'pending','created'=>time()-1,'job_status'=>'','progress'=>'','result'=>'','error'=>'','message'=>'']];}
 elseif(str_contains($sql,'FROM ph_plans'))$rows=plans();elseif(str_contains($sql,'FROM ph_requests')||str_contains($sql,'FROM ph_tickets')){if($p!==[101])throw new RuntimeException('tenant');$rows=[];}else throw new RuntimeException($sql);
 return new class($rows){function __construct(private $r){}function fetch(){return $this->r[0]??false;}function fetchAll(){return $this->r;}function fetchColumn(){return $this->r[0]['id']??false;}};
}
''')
 (root/'storage/account-devices.php').write_text('''<?php function entitlement($u){return $u&&$u['role']==='client'&&$u['plan_id']===1;}function acc_online($d){return (bool)$d['active']&&!(bool)$d['revoked'];}function acc_id($v){return is_string($v)&&preg_match('/^[a-f0-9]{32}$/D',$v);}function acc_update_terminal($j){return in_array($j['job_status']??'',['completed','failed'],true);}''')
 actual_task=(here/'storage/account-devices.php').read_text().split('function portal_task_controls(',1)[1].split('function acc_update_terminal(',1)[0]
 with (root/'storage/account-devices.php').open('a') as f:f.write('function portal_task_controls('+actual_task)
 (root/'storage/device-auth.php').write_text('<?php function native_auth_page():never{echo "native";exit;}')
 (root/'storage/avatar.php').write_text(r'<?php function avatar_exists($id){return !empty(state()["photo"]);}function avatar_markup($u,$c=""){return "<span class=\"user-avatar ".e($c)."\">QA</span>";}function avatar_action($a):never{if(($_POST["csrf"]??null)!=="qa-token")throw new DomainException("Sessão expirada");if($a==="avatar_upload"&&(!isset($_FILES["photo"])||!is_uploaded_file($_FILES["photo"]["tmp_name"])))throw new DomainException("Foto inválida");$s=state();$s["photo"]=$a==="avatar_upload";file_put_contents(dirname(__DIR__)."/state.json",json_encode($s));go("profile");}')
 (root/'storage/branding.php').write_text('<?php function brand_name(){return "PatyHub";}function brand_config(){return ["version"=>1];}function brand_logo_url(){return "/brand.png";}function brand_label(){return "PatyHub";}function brand_asset():never{header("Content-Type: image/png");readfile(__DIR__."/../public/brand.png");exit;}')
 with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
 server=subprocess.Popen([php,'-n','-S',f'127.0.0.1:{port}','-t',str(root/'public')],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 base=f'http://127.0.0.1:{port}'
 class NoRedirect(urllib.request.HTTPRedirectHandler):
  def redirect_request(self,*a,**kw):return None
 opener=urllib.request.build_opener(NoRedirect)
 def get(path,cookie='',agent=ua):
  r=urllib.request.Request(base+path,headers={'User-Agent':agent,'Cookie':cookie})
  try:r=opener.open(r,timeout=3)
  except urllib.error.HTTPError as e:r=e
  return r.status,r.headers,r.read().decode()
 try:
  for _ in range(30):
   try:get('/?view=login');break
   except OSError:time.sleep(.1)
  assert get('/?view=login')[1]['Location']=='/mobile/'
  assert get('/?view=register')[1]['Location']=='/mobile/?register=1'
  assert get('/?view=login&desktop=1')[0]==200
  assert get('/?view=login',agent='Desktop')[0]==200
  assert get('/?view=account','qa=a')[1]['Location']=='/mobile/?open=1'
  assert get('/?view=operation&device=11&panel=overview','qa=a')[1]['Location']=='/mobile/panel.php?section=dashboard&device=11'
  assert get('/?view=operation&device=11&panel=settings&tab=fila','qa=a')[1]['Location']=='/device-settings.php?device=11&from=mobile&tab=fila'
  assert get('/mobile/panel.php?section=settings&device=11&group=trabalho','qa=a')[1]['Location']=='/device-settings.php?device=11&from=mobile&group=trabalho'
  assert 'name="group" value="conhecimento"' in get('/mobile/panel.php?section=settings&group=conhecimento','qa=a')[2]
  assert get('/?view=native_authorize')[2]=='native'
  assert get('/mobile/panel.php?section=account','qa=owner')[1]['Location']=='/?view=admin'
  # Actual mobile entry point must retain the backend's validated Modelos tab.
  payload=urllib.parse.urlencode({'action':'device_work_control','csrf':'qa-token','device':'11','source':'template','operation':'launch','target':'6'*32,'revision':'a'*32,'request_id':'3'*32,'template_revision':'7'*32}).encode()
  req=urllib.request.Request(base+'/mobile/panel.php?section=fila&device=11',data=payload,headers={'User-Agent':ua,'Cookie':'qa=a','Content-Type':'application/x-www-form-urlencoded'})
  try: resp=opener.open(req,timeout=3)
  except urllib.error.HTTPError as ex: resp=ex
  assert resp.status==303 and resp.headers['Location']=='/mobile/panel.php?section=fila&device=11&tab=modelos'

  print('PASS mobile auto route/login/register; explicit desktop and native/owner flows preserved')
  with sync_playwright() as pw:
   opts={'headless':True,'args':['--no-sandbox']}
   if os.getenv('CHROMIUM_BIN'):opts['executable_path']=os.environ['CHROMIUM_BIN']
   browser=pw.chromium.launch(**opts)
   for w,h in [(390,844),(320,740)]:
    ctx=browser.new_context(viewport={'width':w,'height':h},user_agent=ua,is_mobile=True,has_touch=True);ctx.add_cookies([{'name':'qa','value':'a','url':base}]);page=ctx.new_page();page.goto(base+'/mobile/panel.php?section=account&device=11')
    nav=page.get_by_role('navigation',name='Navegação principal');expect(nav.get_by_role('link')).to_have_count(6)
    def no_overflow():assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),page.url
    no_overflow();expect(nav.get_by_role('link',name='Conta')).to_have_attribute('aria-current','page')
    nav.get_by_role('link',name='Painel').click();expect(page.get_by_role('heading',name='Painel')).to_be_visible();expect(page.locator('.wb-stat-value')).to_have_text(['—','—','—','—']);expect(page.locator('.wb-page')).to_contain_text('Dados locais ainda não compartilhados');expect(page.locator('.wb-page a')).to_have_count(0);no_overflow();page.get_by_role('navigation').get_by_role('link',name='Fila').click();expect(page.locator('.wb-tabs a')).to_have_text(['Fila','Modelos']);no_overflow();page.get_by_role('navigation',name='Navegação principal').get_by_role('link',name='Conta').click()
    page.get_by_role('link',name='Perfil').click();expect(page.get_by_role('heading',name='Foto e dados pessoais')).to_be_visible();no_overflow();box=page.locator('.photo-picker .user-avatar').bounding_box();assert box and abs(box['width']-120)<2 and abs(box['height']-120)<2;page.locator('.photo-picker input[type=file]').set_input_files(str(root/'public/brand.png'));expect(page.get_by_role('button',name='Remover foto')).to_be_visible();page.get_by_role('button',name='Remover foto').click();expect(page.get_by_role('button',name='Remover foto')).to_have_count(0);page.locator('input[name=name]').fill('Cliente QA atualizado');page.get_by_role('button',name='Salvar dados').click();expect(page.get_by_role('heading',name='Perfil',exact=True)).to_be_visible();assert 'section=profile' in page.url
    page.get_by_role('navigation').get_by_role('link',name='Conta').click();page.get_by_role('link',name='Plano').click();expect(page.locator('.account-plan-card')).to_be_visible();assert page.locator('.account-plan-card').evaluate('e=>getComputedStyle(e).backgroundColor')=='rgb(12, 41, 52)';no_overflow();page.get_by_role('button',name='Solicitar').click();assert 'section=billing' in page.url
    page.get_by_role('navigation').get_by_role('link',name='Conta').click();page.get_by_role('link',name='Atendimento').click();expect(page.get_by_role('heading',name='Novo atendimento')).to_be_visible();page.locator('input[name=subject]').fill('Teste QA');page.locator('textarea[name=message]').fill('Mensagem QA');page.get_by_role('button',name='Enviar',exact=True).click();assert 'section=support' in page.url;no_overflow()
    page.get_by_role('navigation').get_by_role('link',name='Tarefas').click();page.get_by_role('button',name='Nova tarefa').click();expect(page.get_by_role('heading',name='Nova tarefa')).to_be_visible();expect(page.locator('select[name=kind]')).to_have_value('mission');page.locator('select[name=kind]').select_option('computer');page.locator('textarea[name=objective]').fill('Operação QA');page.get_by_role('button',name='Enviar tarefa').click();expect(page.get_by_text('Relatório QA')).to_be_visible();assert 'section=tasks' in page.url;no_overflow()
    receipt=page.locator('[data-job="'+("d"*32)+'"]');detail=receipt.locator('summary.task-action-icon');expect(detail).to_have_text("");expect(detail).to_have_attribute("aria-label","Detalhes do resultado");detail.click();body=receipt.locator(".task-receipt-body");expect(body).to_be_visible();expect(body).to_have_text("Relatório gerado <script>QA</script>");assert body.evaluate("(e)=>getComputedStyle(e).backgroundColor")=="rgb(12, 37, 48)";expect(receipt.get_by_role("button",name="Cancelar envio")).to_have_count(0);cancel=page.locator('[data-job="'+("e"*32)+'"]').get_by_role("button",name="Cancelar envio");expect(cancel).to_be_visible();expect(cancel).to_have_text("");expect(cancel.locator("svg")).to_have_count(1);detail.click();no_overflow()
    pause=receipt.get_by_role("button",name="Pausar tarefa");expect(pause).to_be_visible();expect(receipt.get_by_role("button",name="Cancelar tarefa")).to_be_visible();pause.click();assert 'section=tasks' in page.url;posts=json.loads((root/'state.json').read_text())['posts'];assert posts[-1]['action']=='device_job_control' and posts[-1]['device']=='11' and posts[-1]['job']=='d'*32 and posts[-1]['operation']=='pause'


    page.get_by_role('navigation').get_by_role('link',name='Computadores').click();expect(page.get_by_role('heading',name='Instalar PatyHub no Windows')).to_be_visible();expect(page.get_by_role('heading',name='Meu PC QA')).to_be_visible();expect(page.get_by_role('heading',name='PC offline')).to_be_visible();page.locator('.mobile-card details').first.locator(':scope > summary').click();page.locator('input[name=name]').first.fill('PC QA renomeado');page.get_by_role('button',name='Salvar nome').first.click();assert 'section=computers' in page.url;no_overflow()
    expect(page.locator('.mobile-bottom-nav a')).to_have_count(6)
    expect(page.locator('.mobile-bottom-nav').get_by_role('link',name='Ajustes')).to_have_count(0)
    for label,group,expected_tabs in [('Trabalho','trabalho',['Agentes','Metas','Monitoramento','Entrada']),('Conhecimento','conhecimento',['Pesquisa','Espaços','Estúdio','Armazenamento']),('Controle','controle',['Aprovações','Auditoria']),('Configurações','settings',None)]:
     gear=page.locator('.mobile-settings-menu>summary');gear.click();expect(page.locator('.mobile-settings-popover')).to_be_visible();expect(page.locator('.mobile-settings-popover a')).to_have_text(['Configurações','Trabalho','Conhecimento','Controle']);page.locator('.mobile-settings-popover').get_by_role('link',name=label,exact=True).click();expect(page.get_by_role('heading',name=label,exact=True)).to_be_visible();assert 'device=11' in page.url
     if expected_tabs:expect(page.locator('[data-settings-tab]')).to_have_text(expected_tabs)
     page.locator('.mobile-settings-menu>summary').click();expect(page.locator('.mobile-settings-popover').get_by_role('link',name=label,exact=True)).to_have_attribute('aria-current','page');page.keyboard.press('Escape');expect(page.locator('.mobile-settings-popover')).to_be_hidden();no_overflow()

    if os.getenv('QA_SCREENSHOT_DIR'):page.screenshot(path=str(Path(os.environ['QA_SCREENSHOT_DIR'])/f'native-settings-{w}.png'))
    page.get_by_role('navigation').get_by_role('link',name='Conta').click();expect(page.get_by_role('heading',name='Conta')).to_be_visible();no_overflow()
    if os.getenv('QA_SCREENSHOT_DIR'):page.screenshot(path=str(Path(os.environ['QA_SCREENSHOT_DIR'])/f'native-account-{w}.png'))
    print(f'PASS Chromium {w}x{h}: all native bottom tabs, account/profile/billing/support, task/pilot submit, computers/deploy, settings and no horizontal overflow')
    ctx.close()
   browser.close()
 finally:server.terminate();server.wait(timeout=4)
