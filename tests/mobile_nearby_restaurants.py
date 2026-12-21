"""Public nearby pickup and local delivery do not leak across filters."""
from datetime import datetime, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from threading import Thread
from playwright.sync_api import expect, sync_playwright

stamp="2026-12-21T15:40:00Z"
t=datetime.fromisoformat(stamp)

def row(url, facts):
    return dict(url=url,status="ok",checkedAt=stamp,verifiedAt=stamp,facts=[facts])

entries=[
    row("https://niyama.ru/about/bonus-program/",dict(type="niyama-pickup",mode="pickup",percent=15)),
    row("https://beliysad.com/aktsii/besplatnaya-dostavka-edy-",dict(type="sad-delivery",mode="delivery",percent=10,min=3000)),
    row("https://beliysad.com/aktsii/skidka-v-den-rozhdeniya",dict(type="sad-birthday",mode="venue",percent=10,maxPeople=9)),
]
feed=dict(updated=stamp,version=1,entries={},savings=dict(status="ok",checkedAt=stamp,entries=[],
    restaurants=dict(region="Котельники",checkedAt=stamp,entries=entries)))

class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass

with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server,sync_playwright() as pw:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=pw.chromium.launch(executable_path=os.getenv("CHROME") or None,args=["--disable-dev-shm-usage"])
    url=f"http://127.0.0.1:{server.server_port}/"
    for width in (320,393,430):
        ctx=browser.new_context(viewport=dict(width=width,height=852),is_mobile=True,has_touch=True,timezone_id="Europe/Moscow")
        ctx.route("https://raw.githubusercontent.com/**/monitor.json",
                  lambda route: route.fulfill(json=feed,headers={"Access-Control-Allow-Origin":"*"}))
        p=ctx.new_page()
        p.clock.set_fixed_time(t+timedelta(minutes=1))
        p.set_default_timeout(10000)
        errors=[]
        p.on("pageerror",lambda e: errors.append(str(e)))
        p.goto(url)
        p.locator('[data-a="savings"]:visible').last.tap()
        select=lambda name:p.get_by_role("button",name=name,exact=True).tap()
        select("Рестораны")
        expect(p.locator(".saving-card")).to_have_count(3)
        select("Самовывоз")
        expect(p.locator(".saving-card")).to_have_count(1)
        p.get_by_role("heading",name="−15% на самовывоз").wait_for()
        p.get_by_text("Люберцы, Новорязанское шоссе, 7",exact=False).wait_for()
        assert p.get_by_role("link",name="Точка у метро").get_attribute("href")=="https://niyama.ru/restaurants/lyubertsy/"
        select("Доставка")
        expect(p.locator(".saving-card")).to_have_count(1)
        p.get_by_role("heading",name="−10% на заказ с доставкой").wait_for()
        assert "3 000 ₽" in p.locator(".saving-card").inner_text().replace(chr(160)," ").replace(chr(8239)," ")
        select("В заведении")
        expect(p.locator(".saving-card")).to_have_count(1)
        p.get_by_role("heading",name="−10% имениннику").wait_for()
        p.get_by_text("Белая Дача, дом 2.",exact=True).wait_for()
        assert p.evaluate('()=>document.documentElement.scrollWidth<=innerWidth && document.querySelector("dialog[open]").scrollWidth<=document.querySelector("dialog[open]").clientWidth')
        assert not errors,errors
        print(f"PASS {width}px: nearby pickup, Kotelniki delivery and birthday in venue")
        ctx.close()
    browser.close()
    server.shutdown()
