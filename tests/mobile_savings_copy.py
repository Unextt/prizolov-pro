"""Verify one-tap coupon copy and a permission-denied fallback, without sending to a merchant."""
from datetime import datetime, timedelta
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import tempfile
from threading import Thread
from playwright.sync_api import sync_playwright

root = Path(os.getenv("SITE_ROOT", ".")).resolve()
stamp = "2026-12-19T17:30:00Z"
now = datetime.fromisoformat(stamp) + timedelta(minutes=1)
metro = "https://online.metro-cc.ru/promo/promocode/"
vkusvill = "https://vkusvill.ru/promocodes/"
fix = "https://fix-price.com/doc/pravila-provedeniya-akcii-promokod-edadil-na-100-rublei-s-18122026-po-29122026"
deluxe = "https://deluxe.pizza/action/skidka-40"
pirogi = "https://pirogi-osetinskie.ru/akczii/"

def row(url, facts, status="ok"):
    return dict(url=url,status=status,verifiedAt=stamp,checkedAt=stamp,facts=facts)

snapshot = dict(updated=stamp,version=1,entries={},savings=dict(status="ok",checkedAt=stamp,entries=[
    row(metro,dict(kind="metro-first",code="HAPPY",percent=15,cap=1000)),
    row(vkusvill,dict(kind="vv-first",code="ЁЛКА-2026",discount=500,basket=1500)),
    row(fix,dict(kind="coupon",code="E-FIX100",discount=100,basket=1000,minimumFinal=900,
        startAt="2026-12-17T21:00:00Z",endAt="2026-12-29T20:59:59Z")),
],restaurants=dict(region="Котельники",checkedAt=stamp,entries=[
    row(deluxe,[dict(type="deluxe-second",code="0222",mode="unknown",quantity=2,percent=40,size=32)]),
    row(pirogi,[dict(type="pirogi-bundle",mode="delivery",quantity=5)]),
])))
# Serve the same monitor contract locally; no real user data and no vendor connections.
class Host(SimpleHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        if self.path.split("?")[0]=="/monitor.json":
            body=json.dumps(snapshot).encode()
            self.send_response(200)
            self.send_header("Content-Type","application/json")
            self.end_headers(); self.wfile.write(body)
            return
        if self.path.split("?")[0]=="/storage.js":
            script=(root/"storage.js").read_text().replace(
                "https://raw.githubusercontent.com/Unextt/prizolov-pro/refs/heads/monitor-data/monitor.json","./monitor.json")
            body=script.encode()
            self.send_response(200)
            self.send_header("Content-Type","text/javascript")
            self.end_headers(); self.wfile.write(body)
            return
        super().do_GET()

with tempfile.TemporaryDirectory() as clipboard_browser_home:
    with ThreadingHTTPServer(("127.0.0.1",0),partial(Host,directory=str(root))) as server,sync_playwright() as pw:
        Thread(target=server.serve_forever,daemon=True).start()
        url=f"http://127.0.0.1:{server.server_port}/"
        for engine in os.getenv("ENGINES","chromium,webkit").split(","):
            options=dict(args=["--no-sandbox"]) if engine=="chromium" else {}
            if engine=="chromium" and os.getenv("CHROME"): options["executable_path"]=os.environ["CHROME"]
            if engine=="webkit" and os.getenv("WEBKIT"): options["executable_path"]=os.environ["WEBKIT"]
            options["env"]={**os.environ,"HOME":clipboard_browser_home}
            browser=getattr(pw,engine).launch(**options)
            for width in (320,393):
                ctx=browser.new_context(viewport=dict(width=width,height=840),is_mobile=True,has_touch=True,
                    locale="ru-RU",timezone_id="Europe/Moscow",service_workers="block")
                if engine=="chromium": ctx.grant_permissions(["clipboard-read","clipboard-write"],origin=url)
                # Prove a true native Chromium copy; WebKit clipboard-read is not
                # exposed to Playwright so assert the client contract there instead.
                p=ctx.new_page()
                p.set_default_timeout(10000); p.clock.set_fixed_time(now)
                p.add_init_script("""(() =>{
                    window.testClipboardLog=[]; window.testClipboardDeny=false;
                    const native= navigator.clipboard?.writeText?.bind(navigator.clipboard);
                    Object.defineProperty(navigator,'clipboard',{value:{writeText(value){
                        if(window.testClipboardDeny)return Promise.reject(new Error('clipboard denied by browser'));
                        window.testClipboardLog.push(value);
                        return window.useNativeClipboard && native ? native(value) : Promise.resolve();
                    },readActual: navigator.clipboard?.readText?.bind(navigator.clipboard)}});
                })()""")
                errors=[]; p.on("pageerror",lambda e:errors.append(str(e)))
                p.goto(url)
                p.evaluate("(native)=>{window.useNativeClipboard=native;}",engine=="chromium")
                p.locator('[data-a="savings"]').first.tap()
                def fit():
                    assert p.evaluate("()=>document.documentElement.scrollWidth<=innerWidth && document.querySelector('dialog').scrollWidth<=document.querySelector('dialog').clientWidth")
                def copied(code):
                    button=p.get_by_role("button",name="Скопировать промокод "+code,exact=True)
                    assert button.bounding_box()["height"]>=44
                    button.tap()
                    p.locator("#notice").get_by_text("Промокод скопирован",exact=True).wait_for()
                    assert p.evaluate("testClipboardLog.at(-1)")==code
                    if engine=="chromium": assert p.evaluate("navigator.clipboard.readActual()")==code
                p.get_by_text("HAPPY",exact=True).wait_for()
                if os.getenv("REFERENCE"):
                    assert p.locator('[data-a="copyCoupon"]').count()==0
                    if os.getenv("COPY_CAPTURE") and width==393:
                        p.get_by_text("HAPPY",exact=True).scroll_into_view_if_needed()
                        p.screenshot(path=Path(os.environ["COPY_CAPTURE"])/f"{engine}-before.png")
                    ctx.close()
                    continue
                if os.getenv("COPY_CAPTURE") and width==393:
                    p.get_by_text("HAPPY",exact=True).scroll_into_view_if_needed()
                    p.screenshot(path=Path(os.environ["COPY_CAPTURE"])/f"{engine}-after.png")
                for code in ("HAPPY","ЁЛКА-2026","E-FIX100"): copied(code)
                fit()
                p.get_by_role("button",name="Рестораны",exact=True).tap()
                p.get_by_text("Котельники",exact=True).wait_for()
                assert p.locator(".saving-card").filter(has_text="Пироги родной Осетии").locator('[data-a="copyCoupon"]').count()==0
                copied("0222"); fit()
                p.locator("#notice").evaluate("e=>e.textContent=''")
                p.evaluate("window.testClipboardDeny=true")
                p.get_by_role("button",name="Скопировать промокод 0222",exact=True).tap()
                manual=p.locator(".saving-code-fallback:not([hidden]) input")
                manual.wait_for()
                assert manual.input_value()=="0222"
                assert manual.evaluate("e=>e.readOnly && document.activeElement===e && e.selectionStart===0 && e.selectionEnd===e.value.length")
                assert not p.locator("#notice").inner_text()
                fit()
                # Undated 24h cache expires. Neither copied value stays actionable on the card.
                p.clock.set_fixed_time(now+timedelta(days=1,minutes=1))
                p.evaluate("()=>document.dispatchEvent(new Event('visibilitychange'))")
                p.get_by_text("Подтверждённых предложений ресторанов пока нет.",exact=True).wait_for()
                assert p.locator('[data-a="copyCoupon"]').count()==0
                p.get_by_role("button",name="Магазины",exact=True).tap()
                assert not p.get_by_role("button",name="Скопировать промокод HAPPY",exact=True).count()
                assert not errors,errors
                print(f"PASS {engine} {width}px: exact codes, denied clipboard selection, expiry and viewport fit")
                ctx.close()
            browser.close()
