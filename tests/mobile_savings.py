"""Local mobile test using a monitor fixture, no production/shop requests."""
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
from playwright.sync_api import expect, sync_playwright

ROOT=Path.cwd()
MOMENT=datetime(2026,12,19,16,39,tzinfo=timezone.utc)
CHECK='2026-12-19T16:35:00Z'
FIX='https://fix-price.com/doc/pravila-provedeniya-akcii-promokod-edadil-na-400-rublei-s-01122026-po-31032027'
TOYS='https://magnit.ru/promo-product/2191340-detskie-igrushki?shopCode=992301'
VV='https://vkusvill.ru/promocodes/'
VOUCHER=dict(kind='vv-first',discount=200,basket=1000,code='1раз')
COUPON=dict(kind='coupon',code='E-FIX400',discount=400,basket=1700,minimumFinal=700,
            startAt='2026-11-30T21:01:00Z',endAt='2027-03-31T20:59:59Z')
DISCOUNT=dict(kind='discount',category='Детские игрушки',percent=30,startAt='2026-12-17T21:00:00Z',endAt='2026-12-19T20:59:59Z')
def entry(url,facts,status='ok'):
    return dict(url=url,facts=facts,status=status,checkedAt=CHECK,verifiedAt=CHECK)

RESTAURANT='https://kotelniki.setsushi.ru/promos/'
RESTAURANTS=dict(region='Котельники',checkedAt=CHECK,sources={'setsushi':{'status':'ok'},'sushipati':{'status':'ok'}},entries=[
    entry(RESTAURANT+'51',[
        dict(type='happy-hours',mode='delivery',code='3040',percent=10,**{'from':'12:00','until':'15:00'}),
        dict(type='happy-hours',mode='pickup',code='3020',percent=20,**{'from':'12:00','until':'15:00'}),
    ]),
    entry(RESTAURANT+'31',[dict(type='pickup-gift',mode='pickup',code='325',min=1400)]),
    entry(RESTAURANT+'16',[dict(type='first-gift',mode='unknown',code='888',min=1799)]),
    entry('https://sushipati.ru/actions/4328',[dict(type='delivery-gift',mode='delivery',code='ПАТИ',min=3800)],'review'),
])
challenge=Path(os.environ['RESTAURANT_LIVE_SNAPSHOT']) if os.getenv('RESTAURANT_LIVE_SNAPSHOT') else None
public_rows=json.loads(challenge.read_text()) if challenge else {}
if public_rows:
    # Use the real source conditions read by the collector, not sample prices.
    assert {e['url'] for e in public_rows['entries'] if e['status']=='ok'}=={
        'https://sushipati.ru/actions/3741','https://upsushi.ru/kotelniki/landing/promotions'}
    live_snapshot={**public_rows,'checkedAt':CHECK,
                   'entries':[{**r,'checkedAt':CHECK,'verifiedAt':CHECK} for r in public_rows['entries']]}
else:
    live_snapshot=dict(region='Котельники',checkedAt=CHECK,sources={'sushipati':{'status':'ok'},'upsushi':{'status':'ok'}},entries=[
        entry('https://sushipati.ru/actions/3741',[
            dict(type='pati-hours',mode='delivery',percent=10,**{'from':'12:00','until':'22:00'}),
        ]),
        entry('https://upsushi.ru/kotelniki/landing/promotions',[
            dict(type='up-birthday',mode='venue',percent=15,min=1790,before=7,after=7),
        ]),
    ])
RESTAURANTS['entries'].extend(live_snapshot['entries'])
RESTAURANTS['sources'].update(live_snapshot['sources'])
phase='blank'
with tempfile.TemporaryDirectory() as tmp:
    site=Path(tmp)/'prizolov-pro'
    site.mkdir()
    for src in ROOT.iterdir():
        if src.is_file():
            shutil.copy(src,site)
    shutil.copytree(ROOT/'vendor',site/'vendor')
    storage=site/'storage.js'
    storage.write_text(storage.read_text().replace('https://raw.githubusercontent.com/Unextt/prizolov-pro/refs/heads/monitor-data/monitor.json','./monitor-fixture.json'))
    class Server(SimpleHTTPRequestHandler):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,directory=tmp,**kwargs)
        def log_message(self,*args):
            pass
        def do_GET(self):
            if self.path.endswith('/monitor-fixture.json'):
                out={'version':1,'updated':CHECK,'entries':{}}
                if phase=='loaded':
                    out['savings']=dict(status='ok',checkedAt=CHECK,restaurants=RESTAURANTS,entries=[
                        entry(FIX,COUPON),entry(TOYS,DISCOUNT),entry(VV,VOUCHER),
                        entry('https://elsewhere.example/raffle',dict(kind='raffle',discount=1000)),
                        entry(TOYS.replace('2191340','2191345'),{**DISCOUNT,'endAt':'2026-12-18T20:59:59Z'}),
                        entry(TOYS.replace('2191340','2191360'),{**DISCOUNT,'startAt':'2026-12-20T21:00:00Z','endAt':'2026-12-21T20:59:59Z'})
                    ])
                if phase=='blocked':
                    out['savings']=dict(status='blocked',checkedAt=CHECK,entries=[
                        entry(FIX,COUPON,'review'),entry(TOYS,DISCOUNT,'closed')
                    ])
                data=json.dumps(out,ensure_ascii=False).encode()
                self.send_response(200)
                self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(data)))
                self.send_header('Cache-Control','no-store')
                self.end_headers()
                try:
                    self.wfile.write(data)
                except (BrokenPipeError,ConnectionResetError):
                    pass # Expected if the client switches offline during this response.
            else:
                try:
                    super().do_GET()
                except (BrokenPipeError,ConnectionResetError):
                    pass # The browser may switch offline after reading the response headers.
    server=ThreadingHTTPServer(('127.0.0.1',0),Server)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    url=f'http://127.0.0.1:{server.server_port}/prizolov-pro/'
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('CHROME') or None,args=['--no-sandbox'])
            for w,h in ((320,568),(393,852),(430,932)):
                phase='blank'
                ctx=browser.new_context(**{**pw.devices['iPhone 13'],'viewport':dict(width=w,height=h),
                                           'locale':'ru-RU','timezone_id':'Europe/Moscow'})
                p=ctx.new_page()
                p.clock.set_fixed_time(MOMENT)
                errors=[]
                p.on('pageerror',lambda e:errors.append(str(e)))
                p.set_default_timeout(9000)
                def act(name):
                    p.locator(f'[data-a="{name}"]:visible').last.click()
                def min_tap(group):
                    sizes=p.locator(group).evaluate_all('(nodes) => nodes.map(n => n.getBoundingClientRect().height)')
                    assert sizes and min(sizes)>=44,sizes
                def fit():
                    assert p.evaluate('()=>document.documentElement.scrollWidth<=innerWidth && (!document.querySelector("dialog[open]") || document.querySelector("dialog").scrollWidth<=document.querySelector("dialog").clientWidth)')
                p.goto(url)
                expect(p.locator('nav button')).to_have_count(5)
                act('savings')
                p.get_by_text('Подтверждённых предложений пока нет').wait_for()
                assert p.locator('.saving-card').count()==0
                assert p.get_by_role('link',name='Каталог акций Магнита').get_attribute('href')=='https://magnit.ru/promo-catalog'
                fit()
                act('close'); act('shopping')
                p.get_by_role('heading',name='Список покупок').wait_for()
                act('close'); act('receiptLookup')
                p.get_by_role('heading',name='Проверить чек').wait_for()
                act('close')
                phase='loaded'
                with p.expect_response(lambda r:r.url.endswith('/monitor-fixture.json') and r.ok):
                    p.reload()
                act('savings')
                p.get_by_text('E-FIX400').wait_for()
                assert p.locator('.saving-card').count()==3
                p.get_by_text('1раз',exact=True).wait_for()
                vv=p.locator('.saving-card').filter(has_text='ВкусВилл')
                assert 'первую доставку' in vv.inner_text() and '1 000 ₽' in vv.inner_text().replace(chr(160),' ')
                min_tap('.saving-switches button')
                p.get_by_text('−30% · Детские игрушки').wait_for()
                p.get_by_text('Как применить и ограничения').tap()
                p.get_by_text('На кассе код не работает.',exact=False).wait_for()
                assert p.get_by_role('link',name='Правила Fix Price',exact=True).get_attribute('href')==FIX
                assert p.get_by_role('link',name='Официальные условия',exact=True).get_attribute('href')==TOYS
                fit()
                p.get_by_role('button',name='Рестораны',exact=True).tap()
                p.get_by_role('heading',name='Котельники',exact=True).wait_for()
                assert p.locator('.saving-card').count()==6
                p.get_by_text('Филадельфия в подарок',exact=True).wait_for()
                p.get_by_role('button',name='Доставка',exact=True).tap()
                assert p.locator('.saving-card').count()==2
                p.get_by_text('3040',exact=True).wait_for()
                assert '12:00–15:00' in p.locator('.saving-card').first.inner_text()
                assert not p.get_by_text('ПАТИ',exact=True).count()
                p.get_by_text('Суши Пати',exact=True).wait_for()
                p.get_by_text('−10% · скидка в будни',exact=True).wait_for()
                p.get_by_text('Пн–Пт, 12:00–22:00 (МСК)',exact=True).wait_for()
                assert p.get_by_text('Ближайшее по графику: пн, 12:00',exact=True).count()==2
                min_tap('.saving-switches button')
                min_tap('.saving-card summary')
                assert not p.get_by_text('доставка бесплатная',exact=False).count()
                fit()
                if os.getenv('RESTAURANT_SCREEN') and w==393:
                    p.screenshot(path=os.environ['RESTAURANT_SCREEN'])
                p.get_by_role('button',name='Самовывоз',exact=True).tap()
                assert p.locator('.saving-card').count()==2
                p.get_by_text('325',exact=True).wait_for()
                p.get_by_role('button',name='В заведении',exact=True).tap()
                assert p.locator('.saving-card').count()==1
                p.get_by_text('−15% в день рождения',exact=True).wait_for()
                venue=p.locator('.saving-card').inner_text().replace(chr(160),' ')
                assert all(x in venue for x in ('В заведении','UP SUSHI','1 790 ₽','за 7 дн. до и 7 дн. после'))
                assert p.locator('.saving-card details').get_attribute('open') is None
                p.get_by_role('link',name='Правила ресторана').click(trial=True)
                p.get_by_role('link',name='Меню «Царь Востока»').wait_for()
                assert p.get_by_role('link',name='Правила ресторана').get_attribute('href')=='https://upsushi.ru/kotelniki/landing/promotions'
                fit()
                p.get_by_role('button',name='Магазины',exact=True).tap()
                p.get_by_text('E-FIX400').wait_for()
                if os.getenv('SAVINGS_SCREEN') and w==393:
                    p.screenshot(path=os.environ['SAVINGS_SCREEN'])
                p.wait_for_function('() => !!navigator.serviceWorker.controller')
                ctx.set_offline(True)
                p.reload()
                act('savings')
                p.get_by_text('E-FIX400').wait_for()
                assert p.locator('.saving-card').count()==3
                p.get_by_role('button',name='Рестораны',exact=True).tap()
                p.get_by_role('button',name='Доставка',exact=True).tap()
                p.get_by_text('3040',exact=True).wait_for()
                fit()
                # No user reload: overdue cards recalculate on return to the app.
                p.clock.set_fixed_time(datetime(2026,12,20,16,35,1,tzinfo=timezone.utc))
                p.evaluate("()=>document.dispatchEvent(new Event('visibilitychange'))")
                p.get_by_text('Для этого способа заказа пока нет подтверждённых предложений.').wait_for()
                assert p.locator('.saving-card').count()==0
                p.get_by_role('button',name='Магазины',exact=True).tap()
                assert p.locator('.saving-card').count()==1
                p.get_by_text('E-FIX400').wait_for()
                p.clock.set_fixed_time(datetime(2026,12,21,16,35,1,tzinfo=timezone.utc))
                p.evaluate("()=>document.dispatchEvent(new Event('visibilitychange'))")
                assert p.locator('.saving-card').count()==0
                p.clock.set_fixed_time(MOMENT)
                ctx.set_offline(False)
                phase='blocked'
                with p.expect_response(lambda r:r.url.endswith('/monitor-fixture.json') and r.ok):
                    p.reload()
                act('savings')
                p.get_by_text('Подтверждённых предложений пока нет').wait_for()
                p.get_by_text('Источник не разрешил автоматическую проверку.').wait_for()
                assert p.locator('.saving-card').count()==0
                fit()
                assert not errors,errors
                ctx.close()
                print(f'PASS {w}×{h}: stores + Kotelniki channels/unknown; offline, expiry/review rejection, five unchanged tabs')
            browser.close()
    finally:
        server.shutdown()
