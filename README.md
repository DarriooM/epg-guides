# EPG guides

Three combined XMLTV TV guides, rebuilt twice a day, mostly from [EPGShare](https://epgshare01.online/).

- `balkan.xml.gz`: Serbia, Croatia, Bosnia
- `english.xml.gz`: UK, US, Canada (only the channels in `keep_english.txt`)
- `iptv.xml.gz`: Bosnia, Montenegro, Serbia, Croatia, collected from TV operators with [iptv-org/epg](https://github.com/iptv-org/epg)
- `index.html`: searchable list of all channel names and IDs; the Balkan guides are one list without duplicates
- `epgorg_channels.tsv`: channels of an iptv-epg.org guide (id, name, id of the same channel in another guide), only used for the list

Channel IDs in the first two are the same as EPGShare's. Shows over 6 hours are split into shorter blocks.
To build locally: `python build.py site`
