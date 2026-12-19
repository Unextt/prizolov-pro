"""Public official-page change checks and supported, separately attributed shelf facts."""

import argparse
import gzip
import io
import threading
import http.client
from collections import defaultdict, OrderedDict
from concurrent.futures import ThreadPoolExecutor

LOCKS = defaultdict(threading.RLock)
CACHE = OrderedDict()
GUARD = threading.Lock()
COUNTS = defaultdict(int)
import datetime as dt
import hashlib
import html.parser
import ipaddress
import json
import pathlib
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

AGENT = "PrizolovPRO/0.4"
MAX_BYTES = 8_000_000
TIMEOUT = 10
ROBOTS = {}
LAST = {}


def stamp():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def safe_url(url):
    p = urllib.parse.urlsplit(url)
    if (
        any(c.isspace() or ord(c) < 32 or c == chr(92) for c in url)
        or "@" in p.netloc
        or p.scheme != "https"
        or not p.hostname
        or p.username
        or p.password
        or p.port not in (None, 443)
    ):
        raise ValueError("not a public HTTPS URL")
    addresses = socket.getaddrinfo(p.hostname, 443, type=socket.SOCK_STREAM)
    if not addresses or any(
        not ipaddress.ip_address(a[4][0]).is_global or ipaddress.ip_address(a[4][0]).is_multicast
        for a in addresses
    ):
        raise ValueError("non-public address")
    return p


class PublicConnection(http.client.HTTPSConnection):
    # Connect to the checked numeric address, retain TLS hostname verification.
    def connect(self):
        for info in socket.getaddrinfo(self.host, self.port, type=socket.SOCK_STREAM):
            addr = ipaddress.ip_address(info[4][0])
            if not addr.is_global or addr.is_multicast:
                raise ValueError("private address")
            try:
                self.sock = socket.create_connection((str(addr), self.port), self.timeout)
            except OSError:
                continue
            self.sock = self._context.wrap_socket(self.sock, server_hostname=self.host)
            return
        raise OSError("no public connection")


class PublicHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(PublicConnection, req)


class SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old = urllib.parse.urlsplit(req.full_url)
        new = safe_url(newurl)
        if old.hostname != new.hostname:
            raise ValueError("cross-host redirect")
        if old.path != "/robots.txt":
            allowed, delay = permission(newurl)
            if not allowed:
                raise ValueError("robots denied")
            time.sleep(delay)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url, delay=2):
    host = safe_url(url).hostname
    with LOCKS[host]:
        with GUARD:
            if url in CACHE:
                return CACHE[url]
            if COUNTS[host] >= 40 or sum(COUNTS.values()) >= 420:
                raise ValueError("request limit")
            COUNTS[host] += 1
        data = request(url, delay)
        with GUARD:
            CACHE[url] = data
            while sum(len(v[0]) for v in CACHE.values()) > 48_000_000:
                CACHE.popitem(last=False)
        return data


def request(url, delay=2):
    host = safe_url(url).hostname
    wait = delay - (time.monotonic() - LAST.get(host, -10000))
    if wait > 0:
        time.sleep(wait)
    LAST[host] = time.monotonic()
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}), PublicHandler(), SameHostRedirect())
    req = urllib.request.Request(
        url, headers={"User-Agent": AGENT, "Accept": "text/html,application/pdf,text/plain;q=0.9,*/*;q=0.1"}
    )
    with op.open(req, timeout=TIMEOUT) as resp:
        data = resp.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("document too large")
        if data.startswith(b"\x1f\x8b"):
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
                data = stream.read(MAX_BYTES + 1)
        if not data or len(data) > MAX_BYTES:
            raise ValueError("bad length")
        return data, resp.headers.get_content_type(), resp.headers.get_content_charset()


def permission(url):
    p = safe_url(url)
    origin = "https://" + p.netloc
    if origin not in ROBOTS:
        parser = urllib.robotparser.RobotFileParser()
        try:
            raw, _, _ = download(origin + "/robots.txt")
            parser.parse(raw.decode("utf-8", errors="replace").splitlines())
            ROBOTS[origin] = parser
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                ROBOTS[origin] = True
            elif e.code in (401, 403):
                ROBOTS[origin] = False
            else:
                raise
    r = ROBOTS[origin]
    if isinstance(r, bool):
        return r, 2
    delay = r.crawl_delay("PrizolovPRO") or r.crawl_delay("*") or 2
    rate = r.request_rate("PrizolovPRO") or r.request_rate("*")
    if rate and rate.requests:
        delay = max(delay, rate.seconds / rate.requests)
    return r.can_fetch("PrizolovPRO", url) and delay <= 30, max(2, delay)


class TextOnly(html.parser.HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = []
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.hidden.append(tag)

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()

    def handle_data(self, data):
        if not self.hidden:
            s = " ".join(data.split())
            if s:
                self.parts.append(s)


def fingerprint(raw, mime, charset=None):
    if raw.startswith(b"%PDF-") or mime == "application/pdf":
        if not raw.startswith(b"%PDF-"):
            raise ValueError("invalid PDF")
        body = raw
    elif mime in ("text/html", "application/xhtml+xml"):
        parser = TextOnly()
        parser.feed(raw.decode(charset or "utf-8", errors="replace"))
        body = " ".join(parser.parts).encode("utf-8")
        if len(body) < 80:
            raise ValueError("empty or unsupported HTML")
    elif mime == "text/plain":
        body = " ".join(raw.decode(charset or "utf-8", errors="replace").split()).encode()
        if len(body) < 80:
            raise ValueError("empty text")
    else:
        raise ValueError("unsupported format")
    return hashlib.sha256(body).hexdigest()


def observation(prior, url, kind, when, status, digest=None):
    old = prior if prior.get("url") == url else {}
    row = {
        "url": url,
        "kind": kind,
        "checkedAt": when,
        "status": status,
        "digest": old.get("digest", ""),
        "changedAt": old.get("changedAt", ""),
        "lastSuccess": old.get("lastSuccess", ""),
    }
    if status == "ok" and digest:
        if row["digest"] and digest != row["digest"]:
            row["changedAt"] = when
        row["digest"] = digest
        row["lastSuccess"] = when
    return row


def watch_until(item, kind):
    """Use explicit publication dates for results even beyond participation."""
    end = item.get("end")
    if not end and item.get("regEnd"):
        end = str(dt.date.fromisoformat(item["regEnd"]) + dt.timedelta(days=90))
    elif end and item["id"].startswith("auto-"):
        end = str(dt.date.fromisoformat(end) + dt.timedelta(days=90))
    if kind == "results":
        last = max((x.get("result") or x.get("draw") or "" for x in item.get("stages", []) if not x.get("personal")), default="")
        if last:
            end = max(end or "", str(dt.date.fromisoformat(last) + dt.timedelta(days=14)))
    return end


def run(catalog, previous):
    import shopping

    when = stamp()
    out, shelf = {}, {}
    last_shelf = previous.get("shopping", {})
    seen = previous.get("entries", {})

    def check(item):
        today = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date().isoformat()
        for kind in ("rules", "results"):
            url, end = item.get(kind), watch_until(item, kind)
            if not url or end and end < today:
                continue
            key = item["id"] + ":" + kind
            status, digest = "unavailable", None
            raw = b""
            try:
                allowed, delay = permission(url)
                if allowed:
                    raw, mime, charset = download(url, delay)
                    digest = fingerprint(raw, mime, charset)
                    status = "ok"
                else:
                    status = "blocked"
            except (OSError, ValueError, EOFError, http.client.HTTPException, LookupError) as err:
                print(f"{key}: unavailable ({type(err).__name__})")
            if kind == "rules" and shopping.supported(item, url) and today <= item.get("buyEnd", ""):
                prior = last_shelf.get(item["id"], {})
                facts, state = None, status
                if status == "ok":
                    try:
                        facts = shopping.facts_from_pdf(item, raw)
                    except (OSError, ValueError, subprocess.SubprocessError) as err:
                        print(f"{key}: shelf review ({type(err).__name__})")
                    if not facts:
                        state = "review"
                shelf[item["id"]] = shopping.observation(prior, url, when, state, digest or "", facts)
            out[key] = observation(seen.get(key, {}), url, kind, when, status, digest)
            print(f"{key}: {status}")

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(check, catalog["items"]))
    return {"version": 1, "updated": when, "entries": out, "shopping": shelf}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", required=True, type=pathlib.Path)
    parser.add_argument("--output", required=True, type=pathlib.Path)
    args = parser.parse_args()
    catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
    previous = json.loads(args.output.read_text(encoding="utf-8")) if args.output.exists() else {}
    from discover import discover
    from savings import collect
    from restaurant_savings import collect as collect_restaurants

    discovery = discover(catalog, previous)
    discovered = {x["id"]: x for x in discovery.get("tracked", []) + discovery["items"]}
    data = run({**catalog, "items": catalog["items"] + list(discovered.values())}, previous)
    data["discovery"] = discovery
    old_savings=previous.get("savings") or {}
    data["savings"] = collect(old_savings, permission, download, TextOnly)
    data["savings"]["restaurants"] = collect_restaurants(old_savings.get("restaurants"), permission, download, TextOnly)
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
