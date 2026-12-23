"""Verify the new offer types through the mobile app. Optional real HTTP parser output."""
from datetime import datetime, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect

metro="https://online.metro-cc.ru/promo/promocode/"
deluxe="https://deluxe.pizza/action/skidka-40"
pirogi="https://pirogi-osetinskie.ru/akczii/"
stamp="2026-12-19T17:30:00Z"

def row(url, facts):
    return dict(url=url,status="ok",verifiedAt=stamp,checkedAt=stamp,facts=facts)

fixture=dict(status="ok",checkedAt=stamp,sources={"metro":"ok"},
    entries=[row(metro,dict(kind="metro-first",code="HAPPY",percent=15,cap=1000))],
    restaurants=dict(region="Котельники",checkedAt=stamp,
        sources={"deluxe":{"status":"ok"},"pirogi":{"status":"ok"}},
        entries=[
            row(deluxe,[dict(type="deluxe-second",mode="unknown",quantity=2,percent=40,size=32,code="222")]),
            row(pirogi,[dict(type="pirogi-bundle",mode="delivery",quantity=5)]),
        ]))
if os.getenv("R12_VERIFIED"):
    fixture=json.loads(Path(os.environ["R12_VERIFIED"]).read_text())["savings"]
verified=datetime.fromisoformat(fixture["checkedAt"])
if verified.tzinfo is None:
    raise ValueError("Missing UTC evidence timestamp")

class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*args):
        pass

with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server, sync_playwright() as pw:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=pw.chromium.launch(executable_path=os.getenv("CHROME") or None,args=["--disable-dev-shm-usage"])
    url=f"http://127.0.0.1:{server.server_port}/"
    for width,height in [(320,568),(393,852),(430,932)]:
        ctx=browser.new_context(viewport=dict(width=width,height=height),is_mobile=True,has_touch=True,timezone_id="Europe/Moscow")
        feed=dict(updated=fixture["checkedAt"],version=1,entries={},savings=fixture)
        ctx.route("https://raw.githubusercontent.com/**/monitor.json",
                  lambda route:route.fulfill(json=feed,headers={"Access-Control-Allow-Origin":"*"}))
        p=ctx.new_page()
        p.set_default_timeout(9000)
        p.clock.set_fixed_time(verified+timedelta(minutes=1))
        errors=[]
        p.on("pageerror",lambda error:errors.append(str(error)))
        def act(action):
            p.locator(f'[data-a="{action}"]:visible').last.click()
        def select(label):
            p.get_by_role("button",name=label,exact=True).tap()
        def fit():
            assert p.evaluate('()=>document.documentElement.scrollWidth<=innerWidth && document.querySelector("dialog[open]").scrollWidth<=document.querySelector("dialog[open]").clientWidth')
        def shot(name):
            if os.getenv("R12_CAPTURE") and width==393:
                p.screenshot(path=Path(os.environ["R12_CAPTURE"])/name,animations="disabled")
        p.goto(url)
        expect(p.locator("nav button")).to_have_count(5, timeout=9000)
        act("savings")
        p.get_by_text("HAPPY",exact=True).wait_for()
        m=p.locator(".saving-card").filter(has_text="METRO")
        details=m.inner_text().replace(chr(160)," ").replace(chr(8239)," ")
        assert all(x in details for x in ("−15%","первую доставку","1 000 ₽","Минимум зависит от адреса","Срок не указан"))
        assert m.get_by_role("link",name="Правила METRO").get_attribute("href")==metro
        fit(); shot("r12-test-393-metro.png")
        select("Рестораны")
        p.get_by_text("Котельники",exact=True).wait_for()
        p.get_by_text("222",exact=True).wait_for()
        target=p.locator(".saving-card").filter(has_text="Deluxe Pizza")
        details=target.inner_text()
        assert all(x in details for x in ("Способ получения уточняйте","−40%","32 см","От 2 пицц","Вс–Чт"))
        assert target.get_by_role("link",name="Правила ресторана").get_attribute("href")==deluxe
        fit(); shot("r12-test-393-pizza.png")
        select("Доставка")
        target=p.locator(".saving-card").filter(has_text="Пироги родной Осетии")
        target.get_by_text("Пирог в подарок",exact=True).wait_for()
        assert p.locator(".saving-card").count()==1
        assert "При покупке 5 пирогов" in target.inner_text()
        assert "Район м. Котельники" in target.inner_text()
        assert target.get_by_role("link",name="Правила ресторана").get_attribute("href")==pirogi
        fit(); shot("r12-test-393-bakery.png")
        select("Самовывоз")
        p.get_by_text("Для этого способа заказа пока нет подтверждённых предложений.").wait_for()
        act("close");act("receiptLookup")
        p.get_by_role("heading",name="Проверить чек").wait_for();act("close")
        act("shopping");p.get_by_role("heading",name="Список покупок").wait_for();act("close")
        act("savings");select("Доставка");p.get_by_text("Пирог в подарок",exact=True).wait_for()
        p.wait_for_function("()=>!!navigator.serviceWorker.controller")
        ctx.set_offline(True)
        p.clock.set_fixed_time(verified+timedelta(hours=24,seconds=1))
        p.evaluate("()=>document.dispatchEvent(new Event('visibilitychange'))")
        p.get_by_text("Для этого способа заказа пока нет подтверждённых предложений.").wait_for()
        select("Магазины");p.get_by_text("Подтверждённых предложений пока нет").wait_for()
        assert not p.get_by_text("HAPPY",exact=True).count()
        assert not errors,errors
        print(f"PASS {width}px: mobile offers, channels and official origins; receipt/shopping untouched, offline TTL")
        ctx.close()
    browser.close()
    server.shutdown()
