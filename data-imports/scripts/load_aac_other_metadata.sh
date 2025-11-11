#!/bin/bash

set -Eeuxo pipefail

# Run this script by running: docker exec -it aa-data-import--web /scripts/load_aac_other_metadata.sh
# Feel free to comment out steps in order to retry failed parts of this script, when necessary.
# Load scripts are idempotent, and can be rerun without losing too much work.

cd /temp-dir/aac_other_metadata

rm -f /file-data/annas_archive_meta__aacid__airitibooks_records*
rm -f /file-data/annas_archive_meta__aacid__bloomsbury_records*
rm -f /file-data/annas_archive_meta__aacid__cerlalc_records*
rm -f /file-data/annas_archive_meta__aacid__chinese_architecture_records*
rm -f /file-data/annas_archive_meta__aacid__czech_oo42hcks_records*
rm -f /file-data/annas_archive_meta__aacid__ebscohost_records*
rm -f /file-data/annas_archive_meta__aacid__gbooks_records*
rm -f /file-data/annas_archive_meta__aacid__goodreads_records*
rm -f /file-data/annas_archive_meta__aacid__hentai_records*
rm -f /file-data/annas_archive_meta__aacid__huawen_library_records*
rm -f /file-data/annas_archive_meta__aacid__isbngrp_records*
rm -f /file-data/annas_archive_meta__aacid__kulturpass_records*
rm -f /file-data/annas_archive_meta__aacid__libby_records*
rm -f /file-data/annas_archive_meta__aacid__newsarch_magz_records*
rm -f /file-data/annas_archive_meta__aacid__ptpress_records*
rm -f /file-data/annas_archive_meta__aacid__rgb_records*
rm -f /file-data/annas_archive_meta__aacid__sciencereading_records*
rm -f /file-data/annas_archive_meta__aacid__shukui_records*
rm -f /file-data/annas_archive_meta__aacid__sklib_records*
rm -f /file-data/annas_archive_meta__aacid__trantor_records*
rm -f /file-data/annas_archive_meta__aacid__twlibrary_records*
rm -f /file-data/annas_archive_meta__aacid__wanfang_records*
rm -f /file-data/annas_archive_meta__aacid__zjjd_records*


mv annas_archive_meta__aacid__airitibooks_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__bloomsbury_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__cerlalc_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__chinese_architecture_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__czech_oo42hcks_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__ebscohost_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__gbooks_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__goodreads_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__hentai_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__huawen_library_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__isbngrp_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__kulturpass_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__libby_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__newsarch_magz_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__ptpress_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__rgb_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__sciencereading_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__shukui_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__sklib_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__trantor_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__twlibrary_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__wanfang_records*.jsonl.seekable.zst /file-data/
mv annas_archive_meta__aacid__zjjd_records*.jsonl.seekable.zst /file-data/
