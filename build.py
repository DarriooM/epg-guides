"""Merge EPGShare country guides into balkan.xml.gz and english.xml.gz. Standard library only.

usage: build.py OUT_DIR [CACHE_DIR]     (CACHE_DIR: reuse already downloaded files)
If any source is missing or looks broken, nothing is written and the exit code is 1,
so the last good guides stay online.
"""
import datetime as D, gzip, io, os, sys, time, urllib.request
import concurrent.futures as F
import xml.etree.ElementTree as E

BASE = "https://epgshare01.online/epgshare01/epg_ripper_{}.xml.gz"
GUIDES = {"balkan": ["RS1", "HR1", "BA1"], "english": ["UK1", "US2", "CA2"]}
MIN_CHANNELS = 50          # fewer than this with upcoming shows = broken source
DAYS_AHEAD = 4
LONG = D.timedelta(hours=6)   # longer shows are split: Zero TV left an 8.5 h one blank
PART = D.timedelta(hours=3)
MAX_DESC = 300
FMT = "%Y%m%d%H%M%S %z"


def fetch(code, cache=None):
    path = os.path.join(cache, code + ".xml.gz") if cache else None
    if path and os.path.exists(path):
        return open(path, "rb").read()
    for attempt in range(3):
        try:
            req = urllib.request.Request(BASE.format(code), headers={"User-Agent": "Mozilla/5.0"})
            data = urllib.request.urlopen(req, timeout=120).read()
            if path:
                open(path, "wb").write(data)
            return data
        except OSError:
            if attempt == 2:
                raise
            time.sleep(10)


def split(start, stop):
    """Return (start, stop) blocks; shows over LONG become PART-sized blocks."""
    if stop - start <= LONG:
        return [(start, stop)]
    out = []
    while stop - start > PART * 1.5:
        out.append((start, start + PART))
        start += PART
    return out + [(start, stop)]


def read(data, now, keep=None):
    """Parse one source -> (channels {id: element}, programmes {id: [element]})."""
    chans, progs = {}, {}
    it = E.iterparse(gzip.open(io.BytesIO(data)), events=("start", "end"))
    _, root = next(it)
    for ev, e in it:
        if ev != "end" or e.tag not in ("channel", "programme"):
            continue
        cid = e.get("id") if e.tag == "channel" else e.get("channel")
        if cid and (keep is None or cid in keep):
            if e.tag == "channel":
                chans[cid] = e
            else:
                a, b = (D.datetime.strptime(e.get(k), FMT) for k in ("start", "stop"))
                if b > now - D.timedelta(hours=6) and a < now + D.timedelta(days=DAYS_AHEAD) and b > a:
                    for x, y in split(a, b):
                        p = E.Element("programme", start=x.strftime(FMT), stop=y.strftime(FMT), channel=cid)
                        for tag in ("title", "sub-title", "desc", "category", "episode-num"):
                            s = e.find(tag)
                            if s is not None and s.text:
                                c = E.SubElement(p, tag, s.attrib)
                                c.text = s.text if tag != "desc" or len(s.text) <= MAX_DESC else s.text[:MAX_DESC - 1] + "…"
                        progs.setdefault(cid, []).append(p)
        root.clear()
    return chans, progs


def build(name, blobs, now, keep):
    tv = E.Element("tv", {"generator-info-name": "epg-guides, data from epgshare01.online"})
    chans, progs = {}, {}
    for code in GUIDES[name]:
        c, p = read(blobs[code], now, keep)
        live = [i for i in c if i in p]
        print(f"{name:8}{code}: {len(live)} channels, {sum(len(p[i]) for i in live)} entries")
        if len(live) < MIN_CHANNELS:
            raise SystemExit(f"{code} looks broken, keeping the previous guides")
        for i in live:
            if i not in chans:
                chans[i], progs[i] = c[i], p[i]
    tv.extend(chans.values())
    for i in chans:
        tv.extend(progs[i])
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + E.tostring(tv, encoding="utf-8")


def main(out, cache=None):
    now = D.datetime.now(D.timezone.utc)
    here = os.path.dirname(os.path.abspath(__file__))
    codes = [c for g in GUIDES.values() for c in g]
    with F.ThreadPoolExecutor(3) as ex:
        blobs = dict(zip(codes, ex.map(lambda c: fetch(c, cache), codes)))
    done = {}
    for name in GUIDES:
        f = os.path.join(here, f"keep_{name}.txt")
        keep = set(open(f, encoding="utf-8").read().split("\n")) - {""} if os.path.exists(f) else None
        done[name] = build(name, blobs, now, keep)
    os.makedirs(out, exist_ok=True)
    for name, xml in done.items():
        gz = gzip.compress(xml, 9)
        open(os.path.join(out, name + ".xml.gz"), "wb").write(gz)
        print(f"{name}.xml.gz: {len(gz)/1e6:.1f} MB ({len(xml)/1e6:.0f} MB unpacked)")


if __name__ == "__main__":
    main(*sys.argv[1:])
