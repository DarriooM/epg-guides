"""Write one channel list per operator for iptv-org's grabber, without duplicates.
usage: iptv_channels.py PATH_TO_IPTV_ORG_EPG OUT_DIR"""
import os, re, sys, unicodedata
import xml.etree.ElementTree as E

# (our name, channel file, country used in our ids); earlier ones win when a channel is in several
SOURCES = [
    ("telemach_ba", "epg.telemach.ba/epg.telemach.ba_ba.channels.xml", "ba"),
    ("telemach_me", "epg.telemach.ba/epg.telemach.ba_me.channels.xml", "me"),
    ("mtel", "mtel.ba", "ba"),
    ("mts", "mts.rs", "rs"),
    ("maxtv", "mojmaxtv.hrvatskitelekom.hr", "hr"),
]


def plain(name):
    name = unicodedata.normalize("NFKD", name.replace("đ", "dj").replace("Đ", "Dj"))
    return "".join(c for c in name if not unicodedata.combining(c))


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
                E.SubElement(root, "channel", site=site[0], site_id=site[1], lang=c.get("lang") or "bs", xmltv_id=cid).text = name
        E.ElementTree(root).write(os.path.join(out, tag + ".channels.xml"), encoding="utf-8", xml_declaration=True)
        print(tag, len(root))


if __name__ == "__main__":
    main(*sys.argv[1:])
