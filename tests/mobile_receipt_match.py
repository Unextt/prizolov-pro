"""Mobile UI check for the curated receipt-text workflow; Python Playwright."""
import json, os, shutil, tempfile, threading
from datetime import datetime, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo
from playwright.sync_api import sync_playwright

root = Path.cwd()
no_origin = threading.Event()
day = datetime.now(ZoneInfo("Europe/Moscow")).date()
receipt = f"ЛЕНТА\n{day:%d.%m.%Y}\nШОК RITTЕR SPORT МОЛ 100Г 159.99\nБАТАР GP ALK AA 2ШТ 129.90\nИТОГ 289.89"

with tempfile.TemporaryDirectory() as tmp:
    site = Path(tmp)/"prizolov-pro"; site.mkdir()
    for path in root.glob("*"):
        if path.is_file(): shutil.copy(path,site)
    shutil.copytree(root/"vendor",site/"vendor")
    raw=json.loads((site/"catalog.json").read_text())
    raw["items"]=[a for a in raw["items"] if a["id"] in {"ritter-sport-lenta-26","gp-batteries-26"}]
    for a in raw["items"]:
        for k in ["start","buyStart","regStart"]: a[k]=(day-timedelta(days=1)).isoformat()
        for k in ["end","buyEnd","regEnd"]: a[k]=(day+timedelta(days=2)).isoformat()
        a["checked"]=day.isoformat()
    raw["updated"]=day.isoformat()
    (site/"catalog.json").write_text(json.dumps(raw))
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self,*args,**kwargs): super().__init__(*args,directory=tmp,**kwargs)
        def log_message(self,*args): pass
        def do_GET(self):
            if no_origin.is_set():
                self.close_connection=True
                return
            super().do_GET()
    server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            for engine in os.getenv("ENGINES","chromium,webkit").split(","):
                kwargs={"executable_path":os.environ["CHROME"]} if engine=="chromium" and os.getenv("CHROME") else {}
                browser=getattr(pw,engine).launch(**kwargs)
                try:
                    for w in [320,393,430]:
                        ctx=browser.new_context(**{**pw.devices["iPhone 13"],"viewport":{"width":w,"height":852},
                                                   "timezone_id":"Europe/Moscow"})
                        ctx.route("https://raw.githubusercontent.com/Unextt/prizolov-pro/refs/heads/monitor-data/monitor.json",
                                  lambda route: route.fulfill(json={"version":1,"updated":day.isoformat(),"entries":{}}))
                        p=ctx.new_page()
                        errors=[]; request_methods=[]
                        p.on("pageerror",lambda e: errors.append(str(e)))
                        p.on("request",lambda r: request_methods.append(r.method))
                        p.goto(f"http://127.0.0.1:{server.server_port}/prizolov-pro/")
                        p.get_by_text("Ritter Sport",exact=False).first.wait_for()
                        launch=p.get_by_role("button",name="Проверить чек")
                        launch.tap()
                        if w==393 and os.getenv("OCR_PHOTO"):
                            def scan(kind):
                                with p.expect_file_chooser() as picker:
                                    p.locator(f'[data-a="pickLookupPhoto"][data-k="{kind}"]').tap()
                                picker.value.set_files(os.environ["OCR_PHOTO"])
                                p.locator("[data-lookup-status]").filter(has_text="Проверьте распознанный текст").wait_for(timeout=90000)
                                assert "GP" in p.locator("[data-lookup-text]").input_value()
                            for i in range(60):
                                if p.evaluate("() => !!navigator.serviceWorker.controller"): break
                                p.wait_for_timeout(200)
                            scan("gallery")
                            assets=p.evaluate("async () => (await (await caches.open('prizolov-pro-ocr-v1')).keys()).map(r=>r.url)")
                            assert all(any(url.endswith(path) for url in assets) for path in [
                                "receipt-ocr.js","worker.min.js","tesseract-core-lstm.js",
                                "tesseract-core-lstm.wasm","rus.traineddata.gz","eng.traineddata.gz"]),assets
                            if engine=='chromium': ctx.set_offline(True)
                            else: no_origin.set()
                            try:
                                scan("camera")
                                p.get_by_role("button",name="Найти акции").tap()
                                assert p.locator("[data-lookup-results] section").count()==2
                                print(f"PASS {engine} 393px: real bundled OCR online and warm-offline",flush=True)
                            finally:
                                if engine=='chromium': ctx.set_offline(False)
                                no_origin.clear()
                        photo=p.locator("#lookup-camera")
                        assert photo.get_attribute("capture")=="environment"
                        area=p.locator("[data-lookup-text]")
                        area.fill(receipt)
                        p.get_by_role("button",name="Найти акции").tap()
                        result=p.locator("[data-lookup-results]")
                        assert result.locator("section").count()==2
                        assert result.get_by_role("link",name="Правила организатора").count()==2
                        assert "ИТОГ 289.89" not in result.inner_text()
                        assert p.evaluate("() => document.documentElement.scrollWidth <= innerWidth && document.querySelector('dialog').scrollWidth <= document.querySelector('dialog').clientWidth")
                        area.fill(receipt.replace("ЛЕНТА","Магнит"))
                        p.get_by_role("button",name="Найти акции").tap()
                        assert result.locator("section").count()==1
                        assert "GP" in result.inner_text()
                        p.get_by_role("button",name="Закрыть").tap()
                        launch.tap()
                        assert area.input_value()==""
                        p.get_by_role("button",name="Закрыть").tap()
                        p.locator("nav button").nth(2).tap()
                        assert not p.locator(".card").count()
                        assert set(request_methods)=={"GET"} and not errors,errors
                        print(f"PASS {engine} {w}px: app entry, possible rules matches, store disagreement and no record",flush=True)
                        ctx.close()
                finally: browser.close()
    finally: server.shutdown()
