#!/bin/bash

set -Eeuxo pipefail

# Run this script by running: docker exec -it aa-data-import--web /scripts/download_aac_openlib_links.sh
# Download scripts are idempotent but will RESTART the download from scratch!

rm -rf /temp-dir/aac_openlib_links
mkdir /temp-dir/aac_openlib_links

cd /temp-dir/aac_openlib_links

# Not a torrent: md5 => OL edition links reviewed at bookmeta.cx. Filename comes from Content-Disposition.
curl -fL -OJ https://bookmeta.cx/exports/all.jsonl.zst || curl -fL -OJ https://bookmeta.cx/exports/all.jsonl.zst || curl -fL -OJ https://bookmeta.cx/exports/all.jsonl.zst
