from pathlib import Path
import argparse,sys,json,threading,os
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from unittest.mock import patch
from playwright.sync_api import sync_playwright
sys.path.insert(0,str(Path.cwd()/"scripts"))
from discover import discover
# Optional acceptance check on the real published page captured with robots permission.
# The historical demo uses the review date on which the receipts/links were current.
args=argparse.ArgumentParser()
args.add_argument("--html",required=True,type=Path)
args.add_argument("--previous",required=True,type=Path)
args.add_argument("--browser",default=os.getenv("CHROME") or None)
opts=args.parse_args()
prev=json.loads(opts.previous.read_text())
catalog=json.load(open("catalog.json"))
raw=opts.html.read_text()
from datetime import datetime,timezone
real_datetime=datetime
class ReviewTime(real_datetime):
    @classmethod
    def now(cls,tz=None):
        value=real_datetime(2026,12,19,12,0,tzinfo=timezone.utc)
        return value.astimezone(tz) if tz else value.replace(tzinfo=None)
with patch("discover.dt.datetime",ReviewTime),patch("discover.fetch_html",return_value=raw):
    current=discover(catalog,prev,["dobry-partners"])
    again=discover(catalog,{"discovery":current},["dobry-partners"])
assert current["sources"]["dobry-partners"].get("new")==3
assert again["sources"]["dobry-partners"].get("reconfirmed")==3
monitor=dict(version=1,updated="2026-12-19T12:00:00Z",discovery=current,entries={})
class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server, sync_playwright() as pw:
    threading.Thread(target=server.serve_forever,daemon=True).start()
    b=pw.chromium.launch(executable_path=opts.browser,args=['--disable-dev-shm-usage'])
    c=b.new_context(viewport={'width':393,'height':852},is_mobile=True,has_touch=True,timezone_id="Europe/Moscow")
    c.route('https://raw.githubusercontent.com/**/monitor.json',lambda rt:rt.fulfill(json=monitor,headers={'Access-Control-Allow-Origin':'*'}))
    page=c.new_page();page.clock.set_fixed_time(ReviewTime.now(timezone.utc));errs=[];page.on('pageerror',lambda err:errs.append(str(err)));page.goto(f'http://127.0.0.1:{server.server_port}/')
    page.locator('nav button').nth(1).click()
    for title,store in [('Катайте в новом году','Перекрёсток'),('Будьте вместе в Новом году','Бристоль'),('Мечтайте в новом году','Дикси')]:
        page.locator('#query').fill(title)
        target=page.locator('.card').filter(has_text=title)
        target.first.wait_for()
        assert target.count()==1 and store in target.inner_text(),target.inner_text()
        target.locator('[data-a=detail]').first.click()
        assert '31.12.2026' in page.locator('dialog').inner_text() or '31 декабря' in page.locator('dialog').inner_text(),page.locator('dialog').inner_text()
        assert f'приложении «{store}»' in page.locator('dialog').inner_text()
        assert page.locator('dialog a[href^="https://dobrycola-promo.ru/#"]').count()
        page.locator('dialog [data-a=close]').last.click()
    assert not errs,errs
    print("Mobile Chromium 393x852: 3 distinct cards from real feed, store, purchase deadline, activation and official evidence; no page errors.")
    b.close()
