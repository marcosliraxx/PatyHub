"""Portal embedded/standalone resource UI using real PHP + JS/CSS.
Fixture responses only; no downloads or Windows changes."""
import hashlib,json,os,subprocess
from pathlib import Path
from playwright.sync_api import expect,sync_playwright
base=Path(__file__).resolve().parents[1]
php=os.getenv('PHP_BIN','php')
def render(*args):return subprocess.check_output([php,'-n',str(base/'tests'/args[0]),*args[1:]],text=True)
full=render('device-selection-fixture.php','settings-active','page')
plain=render('settings-render-fixture.php')
rev='e'*64
instr=hashlib.sha256('Instruções QA'.encode()).hexdigest()
with sync_playwright() as p:
 opts={'headless':True,'args':['--no-sandbox']}
 if os.getenv('CHROMIUM_BIN'):opts['executable_path']=os.environ['CHROMIUM_BIN']
 browser=p.chromium.launch(**opts)
 for embedded,w,h in [(True,1440,900),(True,390,844),(False,390,844)]:
  page=browser.new_page(viewport={'width':w,'height':h});count={'poll':0,'resource':0,'post':0,'page':0}
  receipt={'id':'voice','status':'running','phase':'downloading','progress':48,'scope':'arquivo atual','downloaded_bytes':48,'total_bytes':100}
  rows=[{'id':'voice','title':'Voz local','state':'available','approx_mb':100,'can_install':True,'installed':False,'can_repair':False}]
  state=dict(ok=True,authorized=True,permissions={},ready=True,busy=False,revision=rev,instruction_revision=instr,received=15,total=15,full=True,label='',detail='')
  view=dict(available=True,fresh=True,resources=rows,activity=None)
  def route(r):
   url=r.request.url
   if r.request.method=='POST':
    count['post']+=1
    data=json.loads(r.request.post_data)
    assert data['section']=='resource_download' and data['payload']=={'id':'voice','confirmed':True}
    state['busy']=True;state['ready']=False;view['activity']=receipt
    return r.fulfill(status=200,content_type='application/json',body=json.dumps({'ok':True,'request_id':data['request_id']}))
   if 'state=1' in url:
    count['poll']+=1
    out=dict(state)
    if 'resources=1' in url:count['resource']+=1;out['resource_view']=view
    return r.fulfill(status=200,content_type='application/json',body=json.dumps(out))
   if 'brand=192' in url:return r.fulfill(status=200,content_type='image/png',body=(base.parent/'PatyHubPremium/web/brand-default.png').read_bytes())
   if 'device-settings.css' in url:return r.fulfill(status=200,content_type='text/css',body=(base/'public/device-settings.css').read_text())
   if 'device-settings.js' in url:return r.fulfill(status=200,content_type='application/javascript',body=(base/'public/device-settings.js').read_text())
   if '/?' in url or '/device-settings.php?' in url:
    count['page']+=1
    return r.fulfill(status=200,content_type='text/html',body=full if embedded else plain)
   return r.fulfill(status=404)
  page.route('https://portal.test/**',route)
  url='https://portal.test/?view=operation&device=101&panel=settings' if embedded else 'https://portal.test/device-settings.php?device=11'
  page.clock.install();page.goto(url);page.clock.fast_forward(5100)
  assert count['resource']==0 # no inventory retrieval on unrelated tabs
  page.locator('[data-settings-tab=recursos]').click()
  expect(page.locator('[data-resource-card=voice] small')).to_have_text('Não instalado')
  assert count['resource']>=1 and count['post']==0
  page.locator('[data-resource-card=voice] summary').click()
  confirm=page.locator('form[data-section=resource_download] button')
  expect(confirm).to_be_enabled()
  # The manual status check must not initiate a download or collapse the form.
  page.locator('[data-resource-refresh]').click();expect(confirm).to_be_enabled()
  assert count['post']==0
  confirm.click()
  page.clock.fast_forward(1800)
  expect(page.locator('[data-resource-job-title]')).to_have_text('Voz local · Baixando')
  expect(page.locator('[data-resource-job-detail]')).to_contain_text('48%')
  expect(page.locator('[data-resource-job] progress')).to_have_attribute('value','48')
  expect(confirm).to_be_disabled();assert count['post']==1
  receipt.update(progress=None,scope=None)
  page.clock.fast_forward(1800)
  expect(page.locator('[data-resource-job-detail]')).to_have_text('Etapa em andamento, duração não mensurada.')
  assert page.locator('[data-resource-job] progress').get_attribute('value') is None
  # State changes without CAS revision, no page reload, no action for a ready resource.
  state.update(busy=False,ready=True);receipt.update(status='success',phase='done');rows[0].update(state='ready',installed=True,can_install=False)
  page.clock.fast_forward(1800)
  expect(page.locator('[data-resource-card=voice] small')).to_have_text('Instalado')
  expect(page.locator('[data-resource-card=voice] .resource-state')).to_have_text('Pronto')
  expect(page.locator('form[data-section=resource_download]')).to_have_count(0)
  expect(page.locator('[data-resource-job-title]')).to_have_text('Voz local · Concluído')
  assert count['page']==1 and count['post']==1
  rows[0].update(state='available',installed=False,can_install=True);view['fresh']=False;state['ready']=False
  page.clock.fast_forward(5100)
  expect(page.locator('[data-resource-fresh]')).to_contain_text('Último estado')
  expect(page.locator('[data-resource-job-title]')).to_contain_text('Último estado')
  page.locator('[data-resource-card=voice] summary').click();expect(page.locator('form[data-section=resource_download] button')).to_be_disabled()
  # Revocation immediately clears private inventory and receipt.
  state['authorized']=False
  page.clock.fast_forward(5100)
  expect(page.locator('[data-resource-card]')).to_have_count(0)
  expect(page.locator('[data-resource-job]')).to_have_count(0)
  assert count['post']==1 and count['page']==1
  assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
  page.close()
  print(f'PASS resource mirror embedded={embedded} viewport={w}x{h}')
 browser.close()
