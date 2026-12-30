"""Merge EPGShare country guides into balkan.xml.gz and english.xml.gz, and list their
channels in index.html. Standard library only.

usage: build.py OUT_DIR [IPTV_DIR] [CACHE_DIR]
IPTV_DIR: files made by iptv-org's grabber, merged into iptv.xml.gz (without them the last
published iptv.xml.gz is kept). CACHE_DIR: reuse already downloaded EPGShare files.
If any source is missing or looks broken, nothing is written and the exit code is 1,
so the last good guides stay online.
"""
import collections as C, datetime as D, gzip, html, io, os, re, sys, time, urllib.request
import concurrent.futures as F
import xml.etree.ElementTree as E

BASE = "https://epgshare01.online/epgshare01/epg_ripper_{}.xml.gz"
SITE = "https://darrioom.github.io/epg-guides/"
GUIDES = {"balkan": ["RS1", "HR1", "BA1"], "english": ["UK1", "US2", "CA2"]}
MIN_CHANNELS = 50          # fewer than this with upcoming shows = broken source
DAYS_AHEAD = 4
LONG = D.timedelta(hours=6)   # longer shows are split: Zero TV left an 8.5 h one blank
PART = D.timedelta(hours=3)
MAX_DESC = 300
FMT = "%Y%m%d%H%M%S %z"
COUNTRY = {"RS1": "Serbia", "HR1": "Croatia", "BA1": "Bosnia", "UK1": "UK", "US2": "US", "CA2": "Canada"}
PAGE = """<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>TV guide channel IDs</title><style>
:root{color-scheme:light dark}body{font:16px/1.4 system-ui,sans-serif;max-width:900px;margin:0 auto;padding:16px}
.bar{position:sticky;top:0;background:Canvas;padding:10px 0}input{font:inherit;width:100%;box-sizing:border-box;padding:10px;border:1px solid GrayText;border-radius:6px}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:7px 8px 7px 0;border-bottom:1px solid #8884;vertical-align:top}code{overflow-wrap:anywhere;user-select:all;-webkit-user-select:all}.n{color:GrayText;font-weight:400}
</style><h1>TV guide channel IDs</h1><p>Updated DATE.</p><div class="bar"><input id="q" type="search" autocomplete="off" aria-label="Search channels" placeholder="Search name or ID"></div>BODY<script>
const q=document.getElementById('q'),R=[...document.querySelectorAll('tbody tr')].map(e=>[e,e.textContent.toLowerCase()]);
q.oninput=()=>{const w=q.value.toLowerCase().split(/\\s+/).filter(Boolean);R.forEach(([e,t])=>e.hidden=!w.every(x=>t.includes(x)));document.querySelectorAll('section').forEach(s=>s.querySelector('.n').textContent=s.querySelectorAll('tbody tr:not([hidden])').length)}
</script></html>"""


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


def key(text):
    """Name or title without HD, (country) and punctuation, for comparing sources."""
    return re.sub(r"\bhd\b|\([^)]*\)|[\W_]+", "", (text or "").lower())


def measure(chans, progs, ids, others):
    """Compare channels `ids` with same-named channels in `others` [(channels, programmes)].
    Returns (minutes to add, how many comparisons agree, how many were made)."""
    def starts(items):
        out = C.defaultdict(set)
        for p in items:
            out[key(p.findtext("title"))].add(int(D.datetime.strptime(p.get("start"), FMT).timestamp()) // 60)
        return {t: min(v) for t, v in out.items() if len(v) == 1 and len(t) > 3}  # repeats give false matches

    ref = C.defaultdict(list)
    for oc, op in others:
        for i, c in oc.items():
            if i in op:
                ref[key(c.findtext("display-name"))].append(op[i])
    votes = C.Counter()
    for i in ids:
        same = ref.get(key(chans[i].findtext("display-name")), ()) if i in chans else ()
        mine = starts(progs[i]) if same else {}
        for other in map(starts, same):
            diff = C.Counter(other[t] - mine[t] for t in mine if t in other and abs(other[t] - mine[t]) <= 180)
            if diff and diff.most_common(1)[0][1] >= 4:
                votes[diff.most_common(1)[0][0]] += 1
    shift, n = votes.most_common(1)[0] if votes else (0, 0)
    return shift, n, sum(votes.values())


def move(progs, ids, minutes):
    for i in ids:
        for p in progs[i]:
            for k in ("start", "stop"):
                p.set(k, (D.datetime.strptime(p.get(k), FMT) + D.timedelta(minutes=minutes)).strftime(FMT))


def fix_serbia(src):
    """EPGShare's Serbian file has a group of channels, those written with a +01:00/+02:00
    offset instead of +00:00, that ran exactly 1 h late in Dec 2026. Measure the error against the
    same channels in the Croatian and Bosnian files on every run, and undo it."""
    chans, progs = src["RS1"]
    group = [i for i in progs if not progs[i][0].get("start").endswith("+0000")]
    if not group:
        return print("RS1: no local-time channels, nothing to correct")
    shift, n, total = measure(chans, progs, group, [src["HR1"], src["BA1"]])
    print(f"RS1: {len(group)} local-time channels, measured shift {shift} min ({n} of {total} comparisons agree)")
    if n < 8 or n < 0.8 * total:
        raise SystemExit("cannot tell the Serbian time shift, keeping the previous guides")
    move(progs, group, shift)


def build(name, blobs, now, keep):
    chans, progs, rows = {}, {}, []
    src = {code: read(blobs[code], now, keep) for code in GUIDES[name]}
    if name == "balkan":
        fix_serbia(src)
    for code in GUIDES[name]:
        c, p = src[code]
        live = [i for i in c if i in p]
        print(f"{name:8}{code}: {len(live)} channels, {sum(len(p[i]) for i in live)} entries")
        if len(live) < MIN_CHANNELS:
            raise SystemExit(f"{code} looks broken, keeping the previous guides")
        for i in live:
            if i not in chans:
                chans[i], progs[i] = c[i], p[i]
                rows.append((" ".join((c[i].findtext("display-name") or i).split()), i, COUNTRY[code]))
    return to_xml(chans, progs), rows, (chans, progs)


def to_xml(chans, progs):
    tv = E.Element("tv", {"generator-info-name": "epg-guides"})
    tv.extend(chans.values())
    for i in chans:
        tv.extend(progs[i])
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + E.tostring(tv, encoding="utf-8")


def build_iptv(folder, now, balkan):
    """Merge the grabbed operator files, checking each operator's clock against the Balkan guide."""
    chans, progs, seen = {}, {}, set()
    for f in sorted(os.listdir(folder)) if folder and os.path.isdir(folder) else []:
        if not f.endswith(".xml"):
            continue
        try:
            c, p = read(gzip.compress(open(os.path.join(folder, f), "rb").read()), now)
        except E.ParseError as err:
            print(f"iptv    {f}: unreadable, skipped ({err})")
            continue
        live = [i for i in c if i in p]
        shift, n, total = measure(c, p, live, [balkan])
        sure = n >= 8 and n >= 0.8 * total
        print(f"iptv    {f}: {len(live)} of {len(c)} channels, {sum(len(p[i]) for i in live)} entries, shift {shift} min ({n} of {total} agree){'' if sure else ', NOT SURE'}")
        if shift and not sure:
            continue    # clock looks wrong but can't be confirmed: better no listings than wrong ones
        if shift:
            move(p, live, shift)
        for i in live:
            name = key(c[i].findtext("display-name")) or i
            if i not in chans and name not in seen:
                seen.add(name)
                chans[i], progs[i] = c[i], p[i]
    if len(chans) >= MIN_CHANNELS:
        return to_xml(chans, progs)
    print("iptv    too few channels, keeping the published file")
    try:
        return gzip.decompress(urllib.request.urlopen(SITE + "iptv.xml.gz", timeout=60).read())
    except OSError:
        return None


def section(name, rows):
    h = html.escape
    rows = sorted(rows, key=lambda r: (r[0].lower(), r[1]))
    body = "".join(f"<tr><td>{h(a)}<td><code>{h(b)}</code><td>{c}" for a, b, c in rows)
    return (f'<section><h2>{name.capitalize()} <span class="n">{len(rows)}</span></h2><p><a href="{name}.xml.gz">{name}.xml.gz</a></p>'
            f"<table><thead><tr><th>Channel name<th>Channel ID<th>From</thead><tbody>{body}</tbody></table></section>")


def main(out, iptv=None, cache=None):
    now = D.datetime.now(D.timezone.utc)
    here = os.path.dirname(os.path.abspath(__file__))
    codes = [c for g in GUIDES.values() for c in g]
    with F.ThreadPoolExecutor(3) as ex:
        blobs = dict(zip(codes, ex.map(lambda c: fetch(c, cache), codes)))
    done = {}
    for name in GUIDES:
        f = os.path.join(here, f"keep_{name}.txt")
        keep = set(open(f, encoding="utf-8").read().split("\n")) - {""} if os.path.exists(f) else None
        xml, rows, parsed = build(name, blobs, now, keep)
        done[name] = xml, rows
        if name == "balkan":
            balkan = parsed
    xml = build_iptv(iptv, now, balkan)
    if xml:
        where = {"ba": "Bosnia", "me": "Montenegro", "rs": "Serbia", "hr": "Croatia"}
        rows = [(c.findtext("display-name"), c.get("id"), where[c.get("id").rsplit(".", 1)[-1]]) for c in E.fromstring(xml).iter("channel")]
        done["iptv"] = xml, rows
    os.makedirs(out, exist_ok=True)
    for name, (xml, _) in done.items():
        gz = gzip.compress(xml, 9)
        open(os.path.join(out, name + ".xml.gz"), "wb").write(gz)
        print(f"{name}.xml.gz: {len(gz)/1e6:.1f} MB ({len(xml)/1e6:.0f} MB unpacked)")
    page = PAGE.replace("DATE", now.strftime("%d %B %Y, %H:%M UTC")).replace("BODY", "".join(section(n, rows) for n, (_, rows) in done.items()))
    open(os.path.join(out, "index.html"), "w", encoding="utf-8").write(page)


if __name__ == "__main__":
    main(*sys.argv[1:])
