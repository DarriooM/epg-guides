"""Write one channel list per operator for iptv-org's grabber, without duplicates, and fetch
MTS (z_mts.xml), which their code only reads the first page of.
usage: iptv_channels.py PATH_TO_IPTV_ORG_EPG OUT_DIR"""
import datetime as D, json, os, re, sys, unicodedata, urllib.parse, urllib.request
import xml.etree.ElementTree as E

# (our name, channel file, country used in our ids); earlier ones win when a channel is in several
SOURCES = [
    ("telemach_ba", "epg.telemach.ba/epg.telemach.ba_ba.channels.xml", "ba"),
    ("telemach_me", "epg.telemach.ba/epg.telemach.ba_me.channels.xml", "me"),
    ("mtel", "mtel.ba", "ba"),
    ("maxtv", "mojmaxtv.hrvatskitelekom.hr", "hr"),
]


def plain(name):
    name = unicodedata.normalize("NFKD", name.replace("đ", "dj").replace("Đ", "Dj"))
    return "".join(c for c in name if not unicodedata.combining(c))


# iptv-org's grabber never passes the country on, so Telemach refuses the Montenegrin channels.
# This adds a copy of that site which always asks as Montenegro.
TELEMACH_ME = """const c = require('../epg.telemach.ba/epg.telemach.ba.config.js')
module.exports = {
  ...c,
  site: 'epg.telemach.me',
  url: x => c.url({ ...x, country: 'me' }),
  request: { ...c.request, headers: x => c.request.headers({ ...x, country: 'me' }) }
}
"""
MTS = "https://mts.rs/hybris/ecommerce/b2c/v1/products/search?sort=pozicija-rastuce&searchQueryContext=CHANNEL_PROGRAM&pageSize=50&query="


def fetch_mts(path, days=2):
    found, shows = {}, {}
    for n in range(days):
        day = D.datetime.now(D.timezone.utc).date() + D.timedelta(days=n)
        query = urllib.parse.quote(f":pozicija-rastuce:tip-kanala-radio:TV kanali:channelProgramDates:{day}")
        page = pages = 0
        while page <= pages and page < 40:
            req = urllib.request.Request(f"{MTS}{query}&currentPage={page}", headers={"User-Agent": "Mozilla/5.0"})
            data = json.load(urllib.request.urlopen(req, timeout=40))
            pages = data["pagination"]["totalPages"] - 1
            page += 1
            for c in data["products"]:
                if c.get("name"):
                    cid = re.sub(r"[^A-Za-z0-9+]+", ".", plain(c["name"])).strip(".") + ".rs"
                    found.setdefault(cid, c["name"].strip())
                    for p in c.get("programs") or []:
                        if p.get("start") and p.get("end") and p.get("title"):
                            shows.setdefault((cid, p["start"]), p)
    tv = E.Element("tv")
    for cid, name in found.items():
        E.SubElement(E.SubElement(tv, "channel", id=cid), "display-name").text = name
    stamp = lambda t: D.datetime.fromisoformat(t.replace("Z", "+00:00")).strftime("%Y%m%d%H%M%S %z")
    for (cid, _), p in sorted(shows.items()):
        e = E.SubElement(tv, "programme", start=stamp(p["start"]), stop=stamp(p["end"]), channel=cid)
        E.SubElement(e, "title").text = p["title"]
        if p.get("description"):
            E.SubElement(e, "desc").text = p["description"]
    E.ElementTree(tv).write(path, encoding="utf-8", xml_declaration=True)
    print("mts", len(found), "channels", len(shows), "shows")


def main(repo, out):
    os.makedirs(out, exist_ok=True)
    names, sites, ids = set(), set(), set()
    for tag, where, cc in SOURCES:
        path = os.path.join(repo, "sites", where)
        files = [path] if path.endswith(".xml") else sorted(os.path.join(path, f) for f in os.listdir(path) if f.endswith(".channels.xml"))
        root = E.Element("channels")
        for f in files:
            for c in E.parse(f).getroot().iter("channel"):
                name = " ".join((c.text or "").split())
                key = re.sub(r"\bhd\b|[\W_]+", "", plain(name).lower())
                site = (c.get("site"), c.get("site_id"))
                if not key or key in names or site in sites:
                    continue
                names.add(key)
                sites.add(site)
                base = re.sub(r"[^A-Za-z0-9+]+", ".", plain(name)).strip(".") or "Channel"
                cid, n = f"{base}.{cc}", 2
                while cid.lower() in ids:
                    cid, n = f"{base}.{n}.{cc}", n + 1
                ids.add(cid.lower())
                E.SubElement(root, "channel", site="epg.telemach.me" if tag == "telemach_me" else site[0], site_id=site[1], lang=c.get("lang") or "bs", xmltv_id=cid).text = name
        E.ElementTree(root).write(os.path.join(out, tag + ".channels.xml"), encoding="utf-8", xml_declaration=True)
        print(tag, len(root))
    os.makedirs(os.path.join(repo, "sites", "epg.telemach.me"), exist_ok=True)
    with open(os.path.join(repo, "sites", "epg.telemach.me", "epg.telemach.me.config.js"), "w") as f:
        f.write(TELEMACH_ME)
    try:
        fetch_mts(os.path.join(out, "z_mts.xml"))
    except Exception as err:
        print("mts failed:", err)


if __name__ == "__main__":
    main(*sys.argv[1:])
