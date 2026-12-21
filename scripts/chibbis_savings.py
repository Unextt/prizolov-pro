"""Loyalty dishes explicitly listed for delivery in Kotelniki."""
import datetime as dt
import html
import json
import re
from da_savings import EXCLUDE, stamp, trust_text

CITY = "https://chibbis.ru/kotelniki/restaurants"
MARKER = re.compile(r'<div\b[^>]*\btitle="От ([\d\s]+)\s*₽ подарок"[^>]*>\s*За баллы от ([\d\s]+)\s*₽\s*</div>',re.I)
LINK = re.compile(r'<a\b[^>]*\bhref="(/kotelniki/restaurant/([a-z0-9-]{1,60})/menu)"[^>]*>(.*?)</a>',re.I|re.S)
SCRIPT = re.compile(r'<script\b[^>]*\btype="application/ld\+json"[^>]*>(.*?)</script>',re.I|re.S)


def parse(source, now):
    event = False
    for raw in SCRIPT.findall(source):
        try:
            v = json.loads(raw)
            if (isinstance(v,dict) and v.get("@type")=="Event" and v.get("name")=="🎁 Одно блюдо в подарок к заказу"
                and v.get("organizer",{}).get("url") in ("https://chibbis.ru","https://chibbis.ru/")
                and v.get("location",{}).get("address",{}).get("addressLocality")=="Котельники"
                and dt.datetime.fromisoformat(v["startDate"])<=now<=dt.datetime.fromisoformat(v["endDate"])):
                event=True
        except (ValueError,TypeError,KeyError,AttributeError):
            continue
    if not event:
        return []
    found,conflict={},set()
    markers=list(MARKER.finditer(source))
    for i,m in enumerate(markers[:30]):
        amounts=[re.sub(r"\s","",a) for a in m.groups()]
        if amounts[0]!=amounts[1] or not re.fullmatch(r"[1-9]\d{2,4}",amounts[0]):
            continue
        stop=min(m.end()+4800,markers[i+1].start() if i+1<len(markers) else len(source))
        a=LINK.search(source[m.end():stop])
        if not a or a.start()>3200:
            continue
        name=" ".join(html.unescape(re.sub(r"<[^>]+>","",a[3])).split())
        if not trust_text(name,70) or EXCLUDE.search(name):
            continue
        row={"id":a[2],"name":name,"basket":int(amounts[0])}
        if a[2] in found and found[a[2]]!=row:
            conflict.add(a[2])
        found[a[2]]=row
    return [v for k,v in found.items() if k not in conflict][:20]


def collect(read, now):
    status,html=read(CITY)
    offers=parse(html,now) if status=="ok" else []
    if not offers and status=="ok":
        status="review"
    when=stamp(now)
    return {"region":"Котельники","status":status,"checkedAt":when,
            **({"verifiedAt":when,"offers":offers} if offers else {})}
