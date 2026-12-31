"""Portal settings native controls and independently authorized work metrics."""
import hashlib,json,os,subprocess
from pathlib import Path
from playwright.sync_api import expect,sync_playwright
base=Path(__file__).resolve().parents[1]
php=os.getenv('PHP_BIN','php')
fixture=base/'tests/settings-render-fixture.php'
def render(*args):
    return subprocess.check_output([php,'-n',str(fixture),*args],text=True)
rev='e'*64
instr=hashlib.sha256('Instruções QA'.encode()).hexdigest()
with sync_playwright() as p:
    opts={'headless':True,'args':['--no-sandbox']}
    if os.getenv('CHROMIUM_BIN'):opts['executable_path']=os.environ['CHROMIUM_BIN']
    browser=p.chromium.launch(**opts)
    for width,height in [(390,844),(1440,900)]:
        page=browser.new_page(viewport={'width':width,'height':height})
        state={'authorized':True,'work_authorized':False,'work_summary':None,'work_stale':False}
        requests=[]; receipt={'label':'','ready':True,'busy':False,'revision':rev}
        html=render()
        def route(r):
            url=r.request.url
            if '.css?' in url:return r.fulfill(status=200,content_type='text/css',body=(base/'public/device-settings.css').read_text())
            if '.js?' in url:return r.fulfill(status=200,content_type='application/javascript',body=(base/'public/device-settings.js').read_text())
            if 'brand=192' in url:return r.fulfill(status=200,content_type='image/png',body=(base.parent/'PatyHubPremium/web/brand-default.png').read_bytes())
            if r.request.method=='POST':
                msg=r.request.post_data_json
                requests.append(msg)
                assert msg['expected_revision']==rev and msg['section']=='appearance'
                assert r.request.headers['x-csrf-token']=='qa-token'
                receipt.update(label='Alteração aplicada',ready=True,busy=False,revision=rev)
                return r.fulfill(status=200,content_type='application/json',body=json.dumps({'ok':True,'request_id':msg['request_id']}))
            if 'state=1' in url:
                return r.fulfill(status=200,content_type='application/json',body=json.dumps(dict(ok=True,instruction_revision=instr,received=15,total=15,full=True,detail='Confirmado',**state,**receipt)))
            return r.fulfill(status=200,content_type='text/html',body=html)
        page.route('https://portal.test/**',route)
        url='https://portal.test/device-settings.php?device=11'
        for mode,label in [('auto','Automático'),('local','Somente local'),('online','Online')]:
            page.goto(url);page.clock.install()
            btn=page.locator('#modo-assistente').locator(f'[data-setting-value="{mode}"]')
            btn.click();expect(btn).to_have_attribute('aria-pressed','true')
            page.locator('#modo-assistente').get_by_role('button',name='Salvar').click()
            expect(page.locator('#settings-status')).to_have_text('Alteração enviada')
            assert requests[-1]['payload']['brainMode']==mode
            assert requests[-1]['payload']['theme']=='teal'
            page.clock.fast_forward(2000)
            expect(page.locator('#settings-status')).to_have_text('Alteração aplicada')
            page.clock.resume()
        for group,tab,metric,n in [('trabalho','Metas','goals',3),('conhecimento','Estúdio','artifacts',8),('controle','Auditoria','audit_entries',11)]:
            html=render('',group,'grant')
            state.update(authorized=True,work_authorized=True,work_summary={metric:n})
            page.goto(url+'&group='+group)
            page.get_by_role('button',name=tab,exact=True).click()
            expect(page.locator('[data-work-metric='+metric+'] strong')).to_have_text(str(n))
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            # Independent settings revocation: work count survives; cached settings removed.
            state.update(authorized=False)
            page.clock.install();page.clock.fast_forward(5500)
            expect(page.locator('#settings-status')).to_have_text('Configuração não autorizada')
            expect(page.locator('[data-work-metric='+metric+'] strong')).to_have_text(str(n))
            assert page.locator('#provedores [name=model]').count()==0
            # No work grant: clear private metrics.
            state.update(work_authorized=False,work_summary=None)
            page.clock.fast_forward(5500)
            expect(page.locator('[data-work-metric='+metric+']')).to_have_count(0)
            page.clock.resume()
            # No initial grant should never display fabricated zeros.
            html=render('',group,'denied')
            page.goto(url+'&group='+group);page.get_by_role('button',name=tab,exact=True).click()
            assert page.locator('[data-work-metric]').count()==0
        page.close()
        print(f'PASS real Chromium {width}x{height}: all 3 native mode cards, confirmed job receipt, independently revoked work/settings, denied counts and width')
    browser.close()
