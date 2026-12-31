"""Actual embedded portal settings view and standalone mobile: visual parity,
live status and revision changes without overwriting in-progress drafts."""
import hashlib,json,os,subprocess
from pathlib import Path
from playwright.sync_api import expect,sync_playwright
base=Path(__file__).resolve().parents[1]
php=os.getenv('PHP_BIN','php')
def render(*args):
    return subprocess.check_output([php,'-n',str(base/'tests'/args[0]),*args[1:]],text=True)
full=render('device-selection-fixture.php','settings-active','page')
plain=render('settings-render-fixture.php')
assert 'href="/device-settings.css?v=' in (base/'public/index.php').read_text()
assert 'href="/device-settings.css?v=' in plain
rev='e'*64
instr=hashlib.sha256('Instruções QA'.encode()).hexdigest()
with sync_playwright() as p:
    opts={'headless':True,'args':['--no-sandbox']}
    if os.getenv('CHROMIUM_BIN'):opts['executable_path']=os.environ['CHROMIUM_BIN']
    browser=p.chromium.launch(**opts)
    for embedded,w,h in [(True,1440,900),(True,390,844),(False,390,844)]:
        page=browser.new_page(viewport={'width':w,'height':h})
        count={'n':0}
        state=dict(ok=True,authorized=True,permissions={},permission_extra={'allow_work':'unconfirmed','allow_work_control':'disabled','allow_power':'active'},ready=True,busy=False,revision=rev,instruction_revision=instr,received=15,total=15,full=True,label='Alteração aplicada',detail='Configuração aplicada.')
        html=[full if embedded else plain]
        def route(r):
            url=r.request.url
            if 'state=1' in url:return r.fulfill(status=200,content_type='application/json',body=json.dumps(state))
            if 'brand=192' in url:return r.fulfill(status=200,content_type='image/png',body=(base.parent/'PatyHubPremium/web/brand-default.png').read_bytes())
            if 'device-settings.css' in url:return r.fulfill(status=200,content_type='text/css',body=(base/'public/device-settings.css').read_text())
            if 'device-settings.js' in url:return r.fulfill(status=200,content_type='application/javascript',body=(base/'public/device-settings.js').read_text())
            if '/?' in url or '/device-settings.php?' in url:
                count['n']+=1
                return r.fulfill(status=200,content_type='text/html',body=html[0])
            return r.fulfill(status=404)
        page.route('https://portal.test/**',route)
        url='https://portal.test/?view=operation&device=101&panel=settings' if embedded else 'https://portal.test/device-settings.php?device=11'
        page.clock.install()
        page.goto(url)
        page.clock.fast_forward(5100)
        expect(page.locator('[data-settings-tab=assistente]')).to_have_attribute('aria-pressed','true')
        mode=page.locator('#modo-assistente .drawer-choice').first
        expect(mode).to_be_visible()
        assert mode.evaluate("e=>getComputedStyle(e).display==='grid'")
        assert mode.evaluate("e=>e.querySelector('small').getBoundingClientRect().top>=e.querySelector('strong').getBoundingClientRect().bottom")
        assert page.locator('[data-settings-refresh]').first.locator('svg').evaluate("e=>{const r=e.getBoundingClientRect();return r.width<=20&&r.height<=20}")
        assert page.locator('#modo-assistente .save svg').evaluate("e=>{const r=e.getBoundingClientRect();return r.width<=20&&r.height<=20}")
        page.locator('[data-settings-tab=piloto]').click()
        power=page.locator('[data-permission-extra=allow_power]')
        expect(power).to_have_text('Ativo')
        assert power.evaluate("e=>{const row=e.closest('.permission-row'),a=row.querySelector('strong').getBoundingClientRect(),b=row.querySelector('small').getBoundingClientRect(),c=e.getBoundingClientRect();return getComputedStyle(row).display==='grid'&&b.top>=a.bottom&&c.left>=a.right}")
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        state['permission_extra']['allow_power']='paused'
        page.clock.fast_forward(5100);expect(power).to_have_text('Pausado');expect(power).not_to_have_class('permission-state granted')
        state['permission_extra']['allow_power']='unconfirmed'
        page.clock.fast_forward(5100);expect(power).to_have_text('Não confirmado')
        # A confirmed config change reloads one clean page, retaining selected tab.
        state['revision']='f'*64
        html[0]=html[0].replace('data-revision="'+rev+'"','data-revision="'+state['revision']+'"')
        old=count['n']
        page.clock.fast_forward(5100)
        expect(page.locator('#settings-app')).to_have_attribute('data-revision','f'*64)
        assert count['n']==old+1
        expect(page.locator('[data-settings-tab=piloto]')).to_have_attribute('aria-pressed','true')
        page.clock.fast_forward(5100);assert count['n']==old+1
        # Preserve a dirty draft and conflict state even if a new revision exists.
        page.locator('[data-settings-tab=instrucoes]').click()
        field=page.locator('form[data-section=instructions] textarea')
        field.fill('Rascunho que não pode sumir')
        state['revision']='d'*64
        old=count['n']
        page.clock.fast_forward(5100)
        expect(field).to_have_value('Rascunho que não pode sumir')
        expect(page.locator('#settings-status')).to_have_text('Configuração atualizada no computador')
        expect(page.locator('form[data-section=instructions] .save')).to_be_disabled()
        assert count['n']==old
        page.close()
        print(f'PASS embedded={embedded} {w}x{h}: shared CSS, compact icons, rows, live permission states, one automatic revision refresh, dirty conflict')
    browser.close()
