"""Mobile front end reads the new source records through the regular monitor feed."""
from datetime import datetime, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import gzip
import json
import os
from pathlib import Path
import sys
from threading import Thread
from playwright.sync_api import sync_playwright

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from monitor import TextOnly
from savings import collect
from vv_bulk_savings import CATALOG, SHOP
from chibbis_savings import CITY
from magnit_delivery import INDEX

now=datetime.fromisoformat("2026-12-21T15:40:00Z")
stamp="2026-12-21T15:40:00Z"
vv=dict(id="55217",name="Горошек",pack="400 г",path="/goods/goroshek-55217/",priceKop=13600,wasKop=15600,unit="шт",
        minimum100=200,onlineOnly=True,endAt="2026-12-27T20:59:59Z")
entry=dict(url="https://magnit.ru/akcii_uslovia_2",status="ok",checkedAt=stamp,verifiedAt=stamp,
           facts=dict(kind="magnit-first",code="ДОСТАВКА25",basket=1000,cap=4000,startAt="2023-08-31T21:00:00Z",endAt="2026-12-31T20:59:59Z"))
snapshot=dict(status="ok",checkedAt=stamp,sources={},entries=[entry],
    vvBulk=dict(region="Котельники",status="ok",checkedAt=stamp,verifiedAt=stamp,address="Кузьминская, 17",offers=[vv]),
    chibbis=dict(region="Котельники",status="ok",checkedAt=stamp,verifiedAt=stamp,offers=[dict(id="tanuki",name="Тануки",basket=990)]))
if os.getenv("SOURCE_LIVE_FIXTURES"):
    names={CATALOG:"vv.html",SHOP:"vvshop.html",CITY:"chibbis.html",INDEX:"magnit-promo_rules",
           entry["url"]:"magnit-akcii_uslovia_2","https://magnit.ru/akcii_uslovia_10":"magnit-akcii_uslovia_10"}
    def download(url,delay):
        data=Path("/tmp",names[url]).read_bytes()
        return (gzip.decompress(data) if data.startswith(b"\x1f\x8b") else data),"text/html","utf-8"
    snapshot=collect({},lambda url:(url in names,2),download,TextOnly,now)
    assert len(snapshot["vvBulk"]["offers"])>=15
    assert len(snapshot["chibbis"]["offers"])>=3
    assert any(r.get("facts",{}).get("code")=="ДОСТАВКА25" for r in snapshot["entries"])
    assert any(r.get("facts",{}).get("code")=="ПРОСТО" for r in snapshot["entries"])
    Path("/tmp/prize-source-live.json").write_text(json.dumps(snapshot,ensure_ascii=False))

class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass

with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server,sync_playwright() as pw:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=pw.chromium.launch(executable_path=os.getenv("CHROME") or None,args=["--disable-dev-shm-usage"])
    url=f"http://127.0.0.1:{server.server_port}/"
    for width in (320,393,430):
        ctx=browser.new_context(viewport=dict(width=width,height=852),is_mobile=True,has_touch=True,timezone_id="Europe/Moscow")
        feed=dict(updated=stamp,version=1,entries={},savings=snapshot)
        ctx.route("https://raw.githubusercontent.com/**/monitor.json",
                  lambda route: route.fulfill(json=feed,headers={"Access-Control-Allow-Origin":"*"}))
        p=ctx.new_page()
        p.clock.set_fixed_time(now+timedelta(minutes=1))
        p.set_default_timeout(10000)
        p.add_init_script('Object.defineProperty(navigator,"clipboard",{value:{writeText:async()=>{throw new Error("deny QA")}}});')
        errors=[]
        p.on("pageerror",lambda e: errors.append(str(e)))
        p.goto(url)
        p.locator('[data-a="savings"]:visible').last.tap()
        p.get_by_role("heading",name="Больше — выгодней").wait_for()
        p.get_by_text("ДОСТАВКА25",exact=True).wait_for()
        assert p.locator('[data-saving-group="products"]').get_by_role("heading",name="Больше — выгодней").count()==1
        assert p.locator('[data-saving-group="coupons"]').get_by_text("ДОСТАВКА25",exact=True).count()==1
        p.get_by_role("button",name="Цены на товары",exact=True).tap()
        assert not p.get_by_text("ДОСТАВКА25",exact=True).count()
        p.get_by_role("button",name="Промокоды",exact=True).tap()
        assert not p.get_by_role("heading",name="Больше — выгодней").count()
        if os.getenv("SOURCE_LIVE_FIXTURES"):
            p.get_by_text("ПРОСТО",exact=True).wait_for()
            p.get_by_text("Один раз. Только «Экспресс», «Мигом» и «Косметик».",exact=False).wait_for()
        p.get_by_role("button",name="Скопировать промокод ДОСТАВКА25").tap()
        p.locator('.saving-code-fallback:not([hidden]) input').wait_for()
        assert p.locator('.saving-code-fallback:not([hidden]) input').input_value()=="ДОСТАВКА25"
        assert p.evaluate('()=>document.documentElement.scrollWidth<=innerWidth && document.querySelector("dialog[open]").scrollWidth<=document.querySelector("dialog[open]").clientWidth')
        p.get_by_role("button",name="Рестораны",exact=True).tap()
        p.get_by_role("heading",name="Блюдо за баллы к заказу").wait_for()
        p.get_by_role("button",name="Доставка",exact=True).tap()
        p.get_by_role("heading",name="Блюдо за баллы к заказу").wait_for()
        p.get_by_text("Рестораны и минимальные суммы",exact=False).tap()
        p.get_by_text("Тануки",exact=True).wait_for()
        p.get_by_role("button",name="Самовывоз",exact=True).tap()
        assert not p.get_by_role("heading",name="Блюдо за баллы к заказу").count()
        p.get_by_role("button",name="Доставка",exact=True).tap()
        p.wait_for_function("()=>!!navigator.serviceWorker.controller")
        ctx.set_offline(True)
        p.clock.set_fixed_time(now+timedelta(hours=25))
        p.evaluate("()=>document.dispatchEvent(new Event('visibilitychange'))")
        assert not p.get_by_role("heading",name="Блюдо за баллы к заказу").count()
        p.get_by_role("button",name="Магазины",exact=True).tap()
        assert p.get_by_role("button",name="Промокоды",exact=True).get_attribute("aria-pressed")=="true"
        p.get_by_role("button",name="Все",exact=True).tap()
        assert not p.get_by_role("heading",name="Больше — выгодней").count()
        assert not p.get_by_text("ДОСТАВКА25",exact=True).count()
        assert not errors,errors
        print(f"PASS {width}px: live-source rendering, copy fallback, delivery filter and offline freshness")
        ctx.close()
    browser.close()
    server.shutdown()
