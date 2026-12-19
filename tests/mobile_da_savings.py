"""Mobile proof from the real parsed official Da feed (the feed transport is local)."""
import datetime as dt
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import json
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright

raw=json.loads(Path(os.environ["DA_LIVE_SNAPSHOT"]).read_text())
offer=raw["savings"]["da"]
verified=dt.datetime.fromisoformat(offer["verifiedAt"])
catalog="https://market-da.ru/actions/"
shops="https://market-da.ru/shops/"
root=Path(__file__).resolve().parents[1]
phase="fresh"

class Local(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,directory=str(root),**kwargs)
    def log_message(self,*e):
        pass

with ThreadingHTTPServer(("127.0.0.1",0),Local) as server, sync_playwright() as pw:
    Thread(target=server.serve_forever,daemon=True).start()
    url=f"http://127.0.0.1:{server.server_port}/"
    for engine in os.getenv("ENGINES","chromium").split(","):
        exe=os.getenv("CHROME") if engine=="chromium" else os.getenv("WEBKIT")
        browser=getattr(pw,engine).launch(executable_path=exe or None,
            **({"args":["--no-sandbox","--disable-dev-shm-usage"]} if engine=="chromium" else {}))
        for width,height in [(320,568),(393,852),(430,932)]:
            ctx=browser.new_context(**{**pw.devices['iPhone 13'],'viewport':dict(width=width,height=height),'locale':'ru-RU'})
            def fulfil(r):
                payload=raw
                if phase=='after-short':
                    newer='2026-12-23T21:15:00Z' # before the 30 December rows expire
                    payload={**raw,'updated':newer,'savings':{**raw['savings'],'checkedAt':newer,
                        'da':{**offer,'checkedAt':newer,'verifiedAt':newer}}}
                r.fulfill(json=payload,headers={"Access-Control-Allow-Origin":"*"})
            ctx.route("https://raw.githubusercontent.com/**/monitor.json",fulfil)
            p=ctx.new_page()
            p.set_default_timeout(10000)
            errs=[]
            p.on('pageerror',lambda e:errs.append(str(e)))
            phase='fresh'
            p.clock.set_fixed_time(verified+dt.timedelta(minutes=1))
            p.goto(url)
            p.locator('[data-a="savings"]:visible').last.tap()
            card=p.locator('.saving-da')
            card.get_by_role('heading',name='Акции «ДА!»').wait_for()
            p.wait_for_function("()=>!!navigator.serviceWorker.controller")
            if width==393 and os.getenv('DA_CAPTURE'):
                p.screenshot(path=os.environ['DA_CAPTURE'],animations="disabled")
            assert 'Хлеб Фермерский' in card.inner_text()
            bread=card.locator('.saving-da-item').filter(has_text='Хлеб Фермерский')
            assert bread.count()==1 and '44,90' in bread.inner_text() and '23 декабря' in bread.inner_text()
            card.get_by_text('Магазины в Котельниках',exact=True).tap()
            card.get_by_text('Полевой проезд, стр.1').wait_for()
            assert card.get_by_role('link',name='Каталог «ДА!»').get_attribute('href')==catalog
            assert card.get_by_role('link',name='Адреса магазинов «ДА!»').get_attribute('href')==shops
            card.get_by_text('Ещё 10 из каталога',exact=True).tap()
            herring=card.locator('.saving-da-item').filter(has_text='Филе сельди К картошке Русское море')
            assert herring.is_visible()
            assert '199,90' in herring.inner_text() and '30 декабря' in herring.inner_text()
            assert 'пока товар есть' in card.inner_text()
            assert p.evaluate('()=>document.documentElement.scrollWidth<=innerWidth && document.querySelector("dialog[open]").scrollWidth<=document.querySelector("dialog[open]").clientWidth')
            ctx.set_offline(True)
            p.clock.set_fixed_time(verified+dt.timedelta(hours=24,seconds=1))
            p.evaluate("()=>document.dispatchEvent(new Event('visibilitychange'))")
            card.wait_for(state="hidden")
            ctx.set_offline(False)
            phase='after-short'
            p.clock.set_fixed_time(dt.datetime(2026,12,23,21,16,tzinfo=dt.timezone.utc))
            p.reload()
            p.locator('[data-a="savings"]:visible').last.tap()
            card.get_by_role('heading',name='Акции «ДА!»').wait_for()
            assert not card.locator('.saving-da-item').filter(has_text='Хлеб Фермерский').count()
            assert card.locator('.saving-da-item').filter(has_text='Филе сельди К картошке Русское море').count()==1
            p.locator('[data-a="close"]:visible').last.tap()
            p.locator('[data-a="receiptLookup"]:visible').last.tap()
            p.get_by_role('heading',name='Проверить чек').wait_for()
            assert not errs,errs
            print(f'PASS {engine} {width}px: actual catalogue prices/packs/local links; individual Moscow expiry and 24h offline freshness; scanner unaffected',flush=True)
            ctx.close()
        browser.close()
    server.shutdown()
