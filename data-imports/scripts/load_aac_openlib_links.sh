#!/bin/bash

set -Eeuxo pipefail

# Run this script by running: docker exec -it aa-data-import--web /scripts/load_aac_openlib_links.sh
# Feel free to comment out steps in order to retry failed parts of this script, when necessary.
# Load scripts are idempotent, and can be rerun without losing too much work.

cd /temp-dir/aac_openlib_links

rm -f /file-data/annas_archive_meta__aacid__openlib_links__*
for f in annas_archive_meta__aacid__openlib_links__*.jsonl.zst; do
    zstd -d -f "$f" -o "${f%.zst}"
    t2sz "${f%.zst}" -l 22 -s 10M -T 32 -o "/file-data/${f%.zst}.seekable.zst"
done
