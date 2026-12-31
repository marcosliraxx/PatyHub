"""Actual settings dashboard PHP-rendered + real browser JS, mocked HTTP only."""
import os,subprocess,json,hashlib
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
base=Path(__file__).resolve().parents[1];php=os.getenv('PHP_BIN','php');html=subprocess.check_output([php,'-n',str(base/'tests/settings-render-fixture.php')],text=True);busy_html=subprocess.check_output([php,'-n',str(base/'tests/settings-render-fixture.php'),'busy'],text=True)
with sync_playwright() as p:
 opts={'headless':True,'args':['--no-sandbox']}
 if os.getenv('CHROMIUM_BIN'):opts['executable_path']=os.environ['CHROMIUM_BIN']
 browser=p.chromium.launch(**opts)
 for width,height in [(390,844),(1440,900)]:
  ctx=browser.new_context(viewport={'width':width,'height':height});page=ctx.new_page();sent=[];data=bytearray();busy=[False];rev='e'*64;instr=hashlib.sha256('Instruções QA'.encode()).hexdigest()
  def route(r):
   url=r.request.url
   if '.css?' in url:r.fulfill(status=200,content_type='text/css',body=(base/'public/device-settings.css').read_text());return
   if '.js?' in url:r.fulfill(status=200,content_type='application/javascript',body=(base/'public/device-settings.js').read_text());return
   if 'brand=192' in url:r.fulfill(status=200,content_type='image/png',body=(base.parent/'PatyHubPremium/web/brand-default.png').read_bytes());return
   if r.request.method=='POST':
    assert r.request.headers['x-csrf-token']=='qa-token';assert 'device=11' in url
    payload=r.request.post_data_json;sent.append(payload)
    if payload['action']=='instruction_chunk':
     part=payload['text'].encode();assert len(part)<=100000 and payload['offset']==len(data) and payload['expected_revision']==instr;data.extend(part);out={'ok':True,'received':len(data)}
    elif payload['action']=='instruction_commit':
     assert len(data)==8000000 and hashlib.sha256(data).hexdigest()==sent[-2]['sha256'];busy[0]=True;out={'ok':True,'request_id':payload['upload_id']}
    else:
     assert payload['action']=='device_settings' and payload['section']=='appearance' and payload['payload']['theme']=='blue' and payload['expected_revision']==rev;busy[0]=True;out={'ok':True,'request_id':payload['request_id']}
    r.fulfill(status=200,content_type='application/json',body=json.dumps(out));return
   if 'state=1' in url:r.fulfill(status=200,content_type='application/json',body=json.dumps({'ok':True,'authorized':True,'ready':not busy[0],'busy':busy[0],'revision':rev,'instruction_revision':instr,'received':15,'total':15,'full':True,'label':'','detail':''}));return
   r.fulfill(status=200,content_type='text/html',body=busy_html if 'qa_busy=1' in url else html)
  page.route('https://portal.test/**',route);page.goto('https://portal.test/device-settings.php?device=11')
  expect(page.get_by_role('heading',name='Configurações',exact=True)).to_be_visible();expect(page.get_by_role('button',name='Somente local')).to_be_visible();assert page.locator('#modo-assistente .drawer-choice').count()==3;assert page.locator('#modo-assistente select').count()==0;page.get_by_role('button',name='Voz',exact=True).click();expect(page.locator('[data-voice-panel=local]')).to_be_visible();page.get_by_role('button',name='Conversar em tempo real').click();expect(page.locator('[data-voice-panel=realtime]')).to_be_visible();expect(page.locator('[data-voice-panel=local]')).to_be_hidden();page.get_by_role('button',name='Aparência',exact=True).click();expect(page.locator('#aparencia')).to_be_visible();page.get_by_role('button',name='Memória',exact=True).click();expect(page.get_by_role('heading',name='Memórias')).to_be_visible();assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
  assert not page.locator('input[type=password]').count();assert 'Chaves' in page.locator('#provedores').inner_text();assert page.locator('#memoria textarea').first.get_attribute('maxlength')=='500'
  if os.getenv('QA_SCREENSHOT_DIR'):page.screenshot(path=str(Path(os.environ['QA_SCREENSHOT_DIR'])/f'paty-settings-{width}.png'))
  if width==390:
   page.goto('https://portal.test/device-settings.php?device=11&qa_busy=1');page.clock.install();recover=page.locator('form[data-section=appearance] #modo-assistente button[type=submit]');expect(recover).to_be_disabled();page.clock.fast_forward(2000);expect(recover).to_be_enabled();expect(page.locator('form[data-section=startup] button[type=submit]')).to_be_disabled();expect(page.locator('form[data-section=local_model] button[type=submit]')).to_be_disabled();print('PASS busy settings reload re-enables eligible controls only');page.goto('https://portal.test/device-settings.php?device=11');
   page.get_by_role('button',name='Aparência',exact=True).click();app=page.locator('form[data-section=appearance]').filter(has=page.locator('#aparencia'));app.get_by_role('button',name='Azul',exact=True).click();expect(app.get_by_role('button',name='Azul',exact=True)).to_have_attribute('aria-pressed','true');app.get_by_role('button',name='Salvar').click();expect(page.locator('#settings-status')).to_have_text('Alteração enviada');assert sent[-1]['payload']=={'theme':'blue','look':'orb','voiceMode':'local','localVoice':'pf_dora','realtimeVoice':'marin','voiceStyle':'natural','voiceMaturity':'neutral','rate':1,'brainMode':'local'};expect(app.get_by_role('button',name='Salvar')).to_be_disabled()
  else:
   page.get_by_role('button',name='Instruções',exact=True).click();field=page.locator('form[data-section=instructions] textarea');field.evaluate("el=>{el.value='🙂'.repeat(2000000);el.dispatchEvent(new Event('input',{bubbles:true}));}");page.locator('form[data-section=instructions]').get_by_role('button',name='Salvar instruções').click();expect(page.locator('#settings-status')).to_have_text('Alteração enviada',timeout=40000);assert len([p for p in sent if p['action']=='instruction_chunk'])==80;assert len(data)==8000000
  print(f'PASS real Chromium {width}x{height}: dashboard, forms, '+('typed appearance + CSRF' if width==390 else '2M Unicode JS upload in 80 chunks'))
  ctx.close()
 browser.close()
