"""Run from the root with Python Playwright; set CHROME or ENGINES if needed."""
import json
import os
import shutil
import tempfile
import threading
from datetime import datetime, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo
from playwright.sync_api import sync_playwright

root = Path.cwd()
today = datetime.now(ZoneInfo("Europe/Moscow")).date()
day = lambda n: str(today + timedelta(days=n))
title = "Тест нескольких магазинов"
with tempfile.TemporaryDirectory() as tmp:
    site = Path(tmp) / "prizolov-pro"
    site.mkdir()
    for src in root.iterdir():
        if src.is_file():
            shutil.copy(src, site)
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
    (site / "catalog.json").write_text(json.dumps({**raw, "updated":day(0), "items":[row,reg]}))
    class Handler(SimpleHTTPRequestHandler):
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
                        ctx.route("https://raw.githubusercontent.com/Unextt/prizolov-pro/refs/heads/monitor-data/monitor.json",
                            lambda r:r.fulfill(json={"version":1,"updated":day(0),"entries":{}},headers={"Access-Control-Allow-Origin":"*"}))
                        p=ctx.new_page()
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
                        assert p.locator(".shop-heading small").inner_text()=="1 акций"
                        assert p.locator(".shop-group summary span").all_text_contents()==["Магнит","Перекрёсток","Ozon Fresh"]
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
                        assert not errors,errors
                        print(f"PASS {engine} {w}×{h}: grouped shopping, pending/submitted, reload, reminders, backup roundtrip",flush=True)
                        ctx.close()
                finally:
                    browser.close()
    finally:
        server.shutdown()
