"""Actual PWA entrypoint + synthetic receipt images. Requires Python Playwright."""
import json, os, shutil, tempfile, threading
from datetime import datetime, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo
from playwright.sync_api import sync_playwright

root = Path.cwd()
base = datetime.now(ZoneInfo("Europe/Moscow")).date()
day = lambda n: str(base + timedelta(days=n))
store = "Перекрёсток"
keys = ["synthetic-qr-a", "synthetic-qr-b"]
origin_offline = threading.Event()

def run(browser, devices, url, engine, w, h):
    ctx = browser.new_context(**{**devices["iPhone 13"], "viewport":{"width":w,"height":h},
        "locale":"ru-RU", "timezone_id":"Europe/Moscow", "accept_downloads":True})
    ctx.route("https://raw.githubusercontent.com/Unextt/prizolov-pro/refs/heads/monitor-data/monitor.json",
        lambda r:r.abort() if origin_offline.is_set() else r.fulfill(json={"version":1,"updated":day(0),"entries":{}},headers={"Access-Control-Allow-Origin":"*"}))
    p = ctx.new_page()
    errors, requests = [], []
    p.on("pageerror",lambda e: errors.append(str(e)))
    p.on("request",lambda r: requests.append((r.method,r.url)))
    p.set_default_timeout(12000)
    def act(a): p.locator(f'[data-a="{a}"]:visible').last.click()
    def nav(i): p.locator("nav button").nth(i).click()
    def fits():
        assert p.evaluate('document.documentElement.scrollWidth <= innerWidth && document.querySelector("dialog").scrollWidth <= document.querySelector("dialog").clientWidth'), (engine,w)
    def shop(key):
        nav(0); act("shopping")
        row=p.locator(f'.shop-group .shop-row[data-k="{key}"]')
        group=p.locator('.shop-group').filter(has=p.locator(f'.shop-row[data-k="{key}"]'))
        if group.get_attribute('open') is None: group.locator('summary').tap()
        row.tap()
        act("scanReceipt"); fits()
    def mine(key):
        nav(2); p.locator(f'.card [data-a="detail"][data-k="{key}"]').first.tap()
    def photo(kind, value):
        assert p.locator(f'#receipt-{kind}').get_attribute('accept')=='image/*'
        if kind=='camera': assert p.locator('#receipt-camera').get_attribute('capture')=='environment'
        with p.expect_file_chooser() as picker:
            p.locator(f'[data-a="pickReceiptPhoto"][data-k="{kind}"]').tap()
        picker.value.set_files(str(root/"tests"/"fixtures"/f"fiscal-{value}.png"))
    def read(k): return p.locator(f'dialog [name="{k}"]').input_value()
    def save(): p.locator('dialog button[type="submit"]').tap()
    def ok(): p.locator('[data-qr-report]').filter(has_text='QR прочитан').wait_for()
    def pending(): p.locator('[data-a="editReceipt"]').filter(has_text='Не отправлен').wait_for()
    def open_cached():
        p.goto('about:blank')
        p.goto(url)
    try:
        p.goto(url)
        p.get_by_text("Тест QR A",exact=True).first.wait_for()
        for i in range(60):
            if p.evaluate('async () => !!navigator.serviceWorker.controller && !!await caches.match("./vendor/jsQR-1.4.0.js")'):
                break
            p.wait_for_timeout(200)
        else:
            raise AssertionError("offline scanner is not cached")
        # WPE's Playwright offline mode can reject document navigation before
        # the worker runs. Make the actual fixture origin unavailable instead.
        origin_offline.set()
        if engine == 'chromium': ctx.set_offline(True)
        open_cached()
        p.get_by_text("Тест QR A",exact=True).first.wait_for()
        requests.clear()
        shop(keys[0])
        assert read('store')==store
        photo('gallery','other')
        p.locator('[data-qr-report]').filter(has_text='Это не QR').wait_for()
        assert read('amount')=='' and read('qrfn')==''
        photo('gallery','return')
        p.locator('[data-qr-report]').filter(has_text='тип 1').wait_for()
        assert read('qrfn')==''
        photo('camera','sale'); ok()
        assert [read(v) for v in ['date','amount','qrfn','qri','qrfp','store','number','state']]==[
            '2026-12-17','549.07','0000000000000042','0007','0123456789',store,'','Не отправлен']
        fits(); act('close'); nav(2)
        assert not p.locator('.card').count(), 'cancelled scan must not create participation'
        shop(keys[0]); photo('gallery','sale'); ok()
        p.locator('dialog [name="amount"]').fill('550.07')
        p.locator('dialog [name="number"]').fill('Заявка 42')
        save(); pending(); act('close')
        shop(keys[0]); photo('gallery','sale'); ok(); save()
        p.locator('#notice').filter(has_text='фискальный чек уже записан').wait_for()
        act('close'); mine(keys[0])
        assert p.locator('[data-a="editReceipt"]').count()==1
        act('close')
        shop(keys[1]); photo('gallery','sale'); ok(); save(); pending(); act('close')
        open_cached(); mine(keys[0]); act('editReceipt')
        assert [read(v) for v in ['amount','qrfn','qri','qrfp','number']]==[
            '550.07','0000000000000042','0007','0123456789','Заявка 42']
        act('close'); nav(4)
        with p.expect_download() as downloaded: act('backup')
        encoded=downloaded.value.path().read_bytes()
        data=json.loads(encoded)
        assert len(data['items'])==2 and all(len(a['receipts'])==1 for a in data['items'])
        for a in data['items']:
            r=a['receipts'][0]
            assert r['fiscal']=={"fn":"0000000000000042","i":"0007","fp":"0123456789"}
            assert r['state']=='Не отправлен' and r['store']==store
            assert not any('photo' in k.lower() or 'image' in k.lower() for k in r)
        p.locator('#file').set_input_files({"name":"backup.json","mimeType":"application/json","buffer":encoded})
        p.once('dialog',lambda d:d.accept())
        act('replace'); p.locator('#toast').filter(has_text='Импорт завершён').wait_for()
        mine(keys[1]); act('editReceipt')
        assert read('qrfn')=='0000000000000042'
        assert not errors,errors
        assert not [r for r in requests if r[0]!='GET' or 'example.org' in r[1]],requests
        print(f'PASS {engine} {w}×{h}: local camera/gallery paths, offline, review/cancel, duplicates, reload and backup',flush=True)
    finally:
        origin_offline.clear()
        ctx.close()

with tempfile.TemporaryDirectory() as tmp:
    site=Path(tmp)/"prizolov-pro"; site.mkdir()
    for item in root.iterdir():
        if item.is_file(): shutil.copy(item,site)
    shutil.copytree(root/"vendor",site/"vendor")
    raw=json.loads((site/"catalog.json").read_text())
    rows=[{**raw["items"][0],"id":k,"title":"Тест QR "+n,"kind":"Чек","start":day(-3),"end":day(10),
           "buyStart":day(-3),"buyEnd":day(8),"regStart":day(-3),"regEnd":day(10),"checked":day(0),
           "zone":"Europe/Moscow","source":"https://example.org/"+k,"store":store,
           "brand":"Тест QR","product":"Тестовый продукт","min":"100","stages":[]} for n,k in zip("AB",keys)]
    (site/"catalog.json").write_text(json.dumps({**raw,"updated":day(0),"items":rows}))
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self,*args,**kwargs): super().__init__(*args,directory=tmp,**kwargs)
        def log_message(self,*args): pass
        def do_GET(self):
            if origin_offline.is_set():
                self.close_connection = True
                return
            super().do_GET()
        def copyfile(self, source, output):
            try: super().copyfile(source, output)
            except (BrokenPipeError, ConnectionResetError): pass
    server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    url=f"http://127.0.0.1:{server.server_port}/prizolov-pro/"
    try:
        with sync_playwright() as pw:
            for engine in os.getenv("ENGINES","chromium,webkit").split(","):
                kwargs={}
                if engine=="chromium":
                    kwargs={"args":["--no-sandbox"]}
                    if os.getenv("CHROME"): kwargs["executable_path"]=os.environ["CHROME"]
                browser=getattr(pw,engine).launch(**kwargs)
                try:
                    for w,h in [(320,568),(393,852),(430,932)]: run(browser,pw.devices,url,engine,w,h)
                finally: browser.close()
    finally: server.shutdown()
