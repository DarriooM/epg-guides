# EPG guides

Two combined XMLTV TV guides, rebuilt twice a day from [EPGShare](https://epgshare01.online/).

- `balkan.xml.gz`: Serbia, Croatia, Bosnia
- `english.xml.gz`: UK, US, Canada (only the channels in `keep_english.txt`)
- `index.html`: searchable list of all channel names and IDs

Channel IDs are the same as EPGShare's. Shows over 6 hours are split into shorter blocks.
To build locally: `python build.py site`
