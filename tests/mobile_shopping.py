"""Run from the root with Python Playwright; set CHROME or ENGINES if needed."""
import json
import os
import shutil
import socket
import tempfile
import sys
import threading
from datetime import datetime, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo
from playwright.sync_api import sync_playwright

root = Path.cwd()
sys.path.insert(0,str(root/"scripts"))
test_time = datetime(2026,12,19,12,0,tzinfo=ZoneInfo("Europe/Moscow"))
today = test_time.date()
day = lambda n: str(today + timedelta(days=n))
title = "Тест нескольких магазинов"
with tempfile.TemporaryDirectory() as tmp:
    site = Path(tmp) / "prizolov-pro"
    site.mkdir()
    for src in root.iterdir():
        if src.is_file():
            shutil.copy(src, site)
    # Use an HTTP fixture at the test origin. WebKit service-worker reloads can
    # skip Playwright routing for cross-origin subrequests.
    monitor_url = "https://raw.githubusercontent.com/Unextt/prizolov-pro/refs/heads/monitor-data/monitor.json"
    storage = site / "storage.js"
    storage.write_text(storage.read_text().replace(monitor_url,"./monitor-fixture.json"))
    shutil.copytree(root / "vendor", site / "vendor")
    raw = json.loads((site / "catalog.json").read_text())
    row = {**raw["items"][0], "id": "mobile-multi", "kind": "Чек", "title": title,
           "start": day(-2), "end": day(12), "buyStart": day(-2), "buyEnd": day(6),
           "regStart": day(-2), "regEnd": day(9), "checked": day(0), "zone": "Europe/Moscow",
           "source": "https://example.org/mobile-multi", "store": "Магнит, Перекрёсток, Ozon Fresh",
           "brand": "Мобильный тест", "product": "Тестовый продукт", "min": "100",
           "stages": [{"id":"first", "name":"Проверка", "draw":day(10), "result":day(11)}]}
    reg = {**row, "id":"registration-only", "title":"Только регистрация", "buyEnd":day(-1),
           "source":"https://example.org/registration-only"}
    bristol = next(c for c in raw["items"] if c["id"]=="bristol-milka-26")
    universal = next(c for c in raw["items"] if c["id"]=="gp-batteries-26")
    live = {"buyStart":bristol["buyStart"],"buyEnd":bristol["buyEnd"],"minimumUnits":1,
            "products":[{"name":"Big Picnic арахис изюм карамель","size":"76 г"},
                        {"name":"Picnic грецкий орех","size":"52 г"},
                        {"name":"Picnic хрустящий арахис","size":"55 г"}]}
    if os.getenv("SHOP_RULES_PDF"):
        from shopping import facts_from_pdf
        live=facts_from_pdf(bristol,Path(os.environ["SHOP_RULES_PDF"]).read_bytes())
        assert len(live["products"])>=30
    from discover import card
    from shopping import X5_DANISSIMO, X5_DANISSIMO_PAGE, X5_MILKA_RULES, x5_brand_facts, x5_milka_card
    x5_text=Path(os.getenv("X5_RULES_TEXT") or root/"tests/fixtures/x5_brand_rules_sample.txt").read_text()
    x5_card=card("perek-danissimo","Перекрёсток",X5_DANISSIMO_PAGE,"","",today,x5_text,X5_DANISSIMO)
    x5_facts=x5_brand_facts(x5_text,X5_DANISSIMO_PAGE,x5_card)
    assert x5_card and x5_facts
    milka_text=Path(os.getenv("X5_MILKA_TEXT") or root/"tests/fixtures/x5_milka_rules_sample.txt").read_text()
    milka_card=x5_milka_card(milka_text,today)
    assert milka_card
    def monitor_response(status):
        return {"version":1,"updated":test_time.isoformat(),"entries":{},
                "discovery":{"updated":day(0),"items":[x5_card,milka_card],
                             "sources":{"x5-milka-rules":{"name":"Х5 Клуб · правила Milka","count":0,"status":"unavailable",
                                                        "pageReason":"timeout","rulesReason":"robots","parseReason":"no-rules-text"}}},
                "shopping":{x5_card["id"]:{"source":X5_DANISSIMO,"checkedAt":test_time.isoformat(),"status":"ok","facts":x5_facts},
                            bristol["id"]:{"source":bristol["rules"],"checkedAt":test_time.isoformat(),
                                          "status":status,"facts":live}}}
    shelf_status="ok"
    unknown = {**row, "id":"unknown-shop", "store":"", "source":"https://example.org/unknown", "title":"Неизвестный магазин"}
    (site / "catalog.json").write_text(json.dumps({**raw, "updated":day(0), "items":[row,reg,bristol,universal,unknown]}))
    origin_unavailable = False
    class Handler(SimpleHTTPRequestHandler):
        def do_GET(self):
            if origin_unavailable:
                self.connection.shutdown(socket.SHUT_RDWR)
                return
            if self.path == "/prizolov-pro/monitor-fixture.json":
                body=json.dumps(monitor_response(shelf_status)).encode()
                self.send_response(200)
                self.send_header("Content-Type","application/json")
                self.send_header("Content-Length",str(len(body)))
                self.send_header("Cache-Control","no-store")
                self.end_headers()
                self.wfile.write(body)
                return
            super().do_GET()
        def __init__(self,*args,**kwargs):
            super().__init__(*args,directory=tmp,**kwargs)
        def log_message(self,*args):
            pass
    server = ThreadingHTTPServer(("127.0.0.1",0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/prizolov-pro/"
    try:
        with sync_playwright() as pw:
            for engine in os.getenv("ENGINES","chromium,webkit").split(","):
                kwargs = {}
                if engine == "chromium":
                    kwargs = {"args":["--no-sandbox"]}
                    if os.getenv("CHROME"):
                        kwargs["executable_path"] = os.environ["CHROME"]
                browser = getattr(pw,engine).launch(**kwargs)
                try:
                    for w,h in [(320,568),(393,852),(430,932)]:
                        ctx = browser.new_context(**{**pw.devices["iPhone 13"],
                            "viewport":{"width":w,"height":h}, "locale":"ru-RU",
                            "timezone_id":"Europe/Moscow", "accept_downloads":True})
                        p=ctx.new_page()
                        p.clock.set_fixed_time(test_time)
                        errors=[]
                        p.on("pageerror",lambda e:errors.append(str(e)))
                        p.set_default_timeout(12000)
                        p.goto(url)
                        p.locator(".card").filter(has_text=title).wait_for()
                        def act(a):
                            p.locator(f'[data-a="{a}"]:visible').last.click()
                        def nav(i):
                            p.locator("nav button").nth(i).click()
                        def fit():
                            assert p.evaluate('document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll("dialog[open]")].every(d=>d.scrollWidth<=d.clientWidth)'), (engine,w)
                        def campaign():
                            return p.locator(".card").filter(has_text=title)
                        def details():
                            campaign().locator('[data-a="detail"]').first.click()
                        act("shopping")
                        assert p.locator(".shop-heading small").inner_text()=="6 акций"
                        assert {"Бристоль","Магнит","Перекрёсток","Ozon Fresh"}.issubset(p.locator(".shop-group summary span").all_text_contents())
                        shelf=p.locator('[name="shopStore"]')
                        search=p.get_by_role("searchbox",name="Товар или бренд")
                        shelf.select_option("Бристоль")
                        assert p.locator(".shop-heading small").inner_text()=="2 акции"
                        assert set(p.locator(".shop-group summary span").all_text_contents())=={bristol["store"],universal["store"]}
                        search.fill("Пикник")
                        assert p.locator(".shelf-card:visible").count()==1
                        assert p.locator(".shop-heading small").inner_text()=="1 акция"
                        text=p.locator(".shelf-card").inner_text()
                        for fact in ("picnic", "76 г", "грецкий орех", "52 г", "хрустящий арахис", "55 г",
                                     "участвовать", "купите от 1 шт.", "ту же карту", "чек загружать не нужно",
                                     "найдено в открытой копии правил"):
                            assert fact in text.casefold(),fact
                        assert p.locator(".shelf-automatic details[open] li").count()==3
                        search.fill("Picnic 52")
                        assert p.locator(".shelf-automatic details[open] li").count()==1
                        assert "грецкий орех" in p.locator(".shelf-automatic details[open] li").inner_text().casefold()
                        search.fill("Пикник")
                        assert p.locator(".shelf-card a").get_attribute("href")==bristol["rules"]
                        fit()
                        if os.getenv("SHELF_SCREEN") and w==393 and engine=="webkit":
                            p.screenshot(path=os.getenv("SHELF_SCREEN"))
                        act("shopDetail")
                        assert p.locator('dialog [data-a="quickReceipt"],dialog [data-a="purchaseReceipt"],dialog [data-a="scanReceipt"]').count()==0
                        act("backToShopping")
                        assert search.input_value()=="Пикник" and shelf.input_value()=="Бристоль"
                        search.fill("нет такого товара")
                        assert "ничего не найдено" in p.locator(".shop-results").inner_text()
                        search.fill("GP"); act("shopDetail")
                        assert p.locator('dialog [data-a="purchaseReceipt"]').get_attribute("data-shop-store")=="Бристоль"
                        act("backToShopping")
                        search.fill(""); shelf.select_option("Перекрёсток")
                        assert p.locator('.shop-group').filter(has_text="Неизвестный магазин").count()==0
                        search.fill(x5_facts["brand"])
                        x5=p.locator(".shelf-card:visible")
                        x5.wait_for()
                        x5_text_on_screen=x5.inner_text()
                        for fact in ('Вся продукция «'+x5_facts["brand"]+'»', 'от 2 шт. в одном чеке', 'той же картой Х5 Клуба', 'и его доставка'):
                            assert fact in x5_text_on_screen,fact
                        assert x5.locator("li").count()==0
                        assert x5.get_by_text("Источник данных").get_attribute("href")==X5_DANISSIMO
                        if os.getenv("X5_SHELF_SCREEN") and w==393 and engine=="webkit":
                            p.screenshot(path=os.getenv("X5_SHELF_SCREEN"))
                        for store,page in (("Пятёрочка",17),("Перекрёсток",19)):
                            shelf.select_option(store); search.fill("Milka")
                            milka=p.locator(".shelf-card:visible")
                            mtext=milka.inner_text()
                            assert "от 1 товара в чеке" in mtext and "3, 5 или 7" in mtext
                            assert "20 000" not in mtext and milka.locator("li").count()==0
                            pdf_link=milka.get_by_text("Список товаров: "+store)
                            assert pdf_link.get_attribute("href")==f"{X5_MILKA_RULES}#page={page}"
                            assert milka.get_by_text("Правила акции").get_attribute("href")==X5_MILKA_RULES
                            fit()
                        search.fill(""); shelf.select_option("")
                        assert not p.locator(".shop-row").filter(has_text="Только регистрация").count()
                        p.locator(".shop-group summary").filter(has_text="Перекрёсток").tap()
                        fit()
                        p.locator(".shop-row").filter(has_text=title).filter(visible=True).tap()
                        fit()
                        p.locator('[data-a="purchaseReceipt"]').tap()
                        p.locator('[data-a="editReceipt"]').filter(has_text="Не отправлен").wait_for()
                        assert "Перекрёсток" in p.locator('[data-a="editReceipt"]').inner_text()
                        assert p.locator('dialog [name="status"]').input_value()=="Планирую покупку"
                        fit()
                        act("editReceipt")
                        p.locator('dialog [name="note"]').fill("Моя заметка")
                        p.locator('dialog button[type="submit"]').tap()
                        assert p.locator('dialog [name="status"]').input_value()=="Планирую покупку"
                        act("close")
                        act("prizeCenter")
                        assert title not in p.locator("dialog").inner_text()
                        act("close")
                        p.reload()
                        nav(2)
                        assert p.locator(".card").count()==1 # Browsing the loyalty promo never creates personal data.
                        details()
                        assert "Моя заметка" in p.locator('[data-a="editReceipt"]').inner_text()
                        p.locator('[data-a="submitReceipt"]').tap()
                        p.locator('[data-a="editReceipt"]').filter(has_text="На проверке").wait_for()
                        assert p.locator('dialog [name="status"]').input_value()=="Участвую"
                        act("close")
                        nav(0)
                        act("prizeCenter")
                        p.locator("dialog").get_by_text(title,exact=False).first.wait_for()
                        act("close")
                        nav(4)
                        with p.expect_download() as downloaded:
                            act("backup")
                        file=downloaded.value.path().read_bytes()
                        backup=json.loads(file)
                        a=backup["items"][0]
                        assert a["stages"]==row["stages"] and a["buyEnd"]==row["buyEnd"] and a["regEnd"]==row["regEnd"]
                        assert a["receipts"][0]["store"]=="Перекрёсток" and a["receipts"][0]["state"]=="На проверке"
                        p.locator("#file").set_input_files({"name":"backup.json","mimeType":"application/json","buffer":file})
                        p.once("dialog",lambda d:d.accept())
                        act("replace")
                        p.locator("#toast").get_by_text("Импорт завершён").wait_for()
                        nav(2)
                        details()
                        assert "Перекрёсток" in p.locator('[data-a="editReceipt"]').inner_text()
                        fit()
                        def await_current(status):
                            with p.expect_response(lambda r:r.url.endswith("/monitor-fixture.json") and r.ok) as reply:
                                p.reload()
                            assert reply.value.json()["shopping"]["bristol-milka-26"]["status"]==status
                            nav(0); act("shopping"); shelf.select_option("Бристоль"); search.fill("picnic")
                        shelf_status="review"
                        await_current("review")
                        p.get_by_text("Автопроверка открытой копии правил требует сверки.",exact=False).wait_for()
                        assert p.locator(".shelf-automatic").count()==0
                        assert "Грецкий орех" in p.locator(".shelf-card:visible").inner_text()
                        shelf_status="ok"
                        await_current("ok")
                        p.locator(".shelf-automatic details[open] li").first.wait_for()
                        assert p.locator(".shelf-automatic details[open] li").count()==3
                        p.evaluate("navigator.serviceWorker.ready.then(()=>true)")
                        p.wait_for_function("!!navigator.serviceWorker.controller")
                        # WebKit's OS-offline emulation can abort before even consulting
                        # a service worker. Take our origin and remote feed off the network
                        # instead. Chromium also gets the browser offline switch.
                        origin_unavailable = True
                        if engine=="chromium": ctx.set_offline(True)
                        p.reload()
                        nav(0); act("shopping"); shelf.select_option("Бристоль"); search.fill("picnic")
                        assert "грецкий орех" in p.locator(".shelf-card:visible").inner_text().casefold()
                        assert p.locator(".shelf-automatic details[open] li").count()==3
                        assert p.locator(".shop-heading small").inner_text()=="1 акция"
                        fit()
                        assert not errors,errors
                        print(f"PASS {engine} {w}×{h}: Bristol/Picnic, store/search/eligibility, card vs receipts, offline, reload, backup",flush=True)
                        ctx.close()
                        origin_unavailable = False
                finally:
                    browser.close()
    finally:
        server.shutdown()
