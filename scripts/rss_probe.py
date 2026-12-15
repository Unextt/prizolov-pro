"""Diagnostic only: no item content, URLs or descriptions are persisted."""
import json
import xml.etree.ElementTree as ET
from monitor import permission, download

FEEDS = {
    "proactions": "https://proactions.ru/rss/",
    "profprizolov": "https://profprizolov.ru/rss.xml",
}

def count_feed(raw):
    if len(raw) > 2_000_000 or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("unsupported XML")
    root = ET.fromstring(raw)
    tag = root.tag.split("}")[-1].lower()
    if tag not in ("rss","feed","rdf"):
        raise ValueError("not RSS/Atom")
    return sum(e.tag.split("}")[-1].lower() in ("item","entry") for e in root.iter())

def probe():
    rows = {}
    for key,url in FEEDS.items():
        try:
            allowed, delay = permission(url)
            if not allowed:
                rows[key] = {"status":"robots_blocked"}
                continue
            raw, mime, _ = download(url,delay)
            rows[key] = {"status":"ok","count":count_feed(raw),"mime":mime}
        except (OSError,ValueError,ET.ParseError,LookupError) as err:
            rows[key] = {"status":"unavailable","reason":type(err).__name__}
    return rows

if __name__ == "__main__":
    print(json.dumps(probe(),ensure_ascii=False,indent=2))
