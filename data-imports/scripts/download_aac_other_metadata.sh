#!/bin/bash

set -Eeuxo pipefail

# Run this script by running: docker exec -it aa-data-import--web /scripts/download_aac_other_metadata.sh
# Download scripts are idempotent but will RESTART the download from scratch!

rm -rf /temp-dir/aac_other_metadata
mkdir /temp-dir/aac_other_metadata

cd /temp-dir/aac_other_metadata

# Try each 5 times.
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/airitibooks_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/airitibooks_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/airitibooks_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/airitibooks_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/airitibooks_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/bloomsbury_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/bloomsbury_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/bloomsbury_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/bloomsbury_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/bloomsbury_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/cerlalc_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/cerlalc_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/cerlalc_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/cerlalc_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/cerlalc_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/chinese_architecture_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/chinese_architecture_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/chinese_architecture_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/chinese_architecture_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/chinese_architecture_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/czech_oo42hcks_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/czech_oo42hcks_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/czech_oo42hcks_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/czech_oo42hcks_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/czech_oo42hcks_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/ebscohost_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/ebscohost_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/ebscohost_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/ebscohost_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/ebscohost_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/gbooks_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/gbooks_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/gbooks_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/gbooks_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/gbooks_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/goodreads_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/goodreads_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/goodreads_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/goodreads_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/goodreads_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/hentai_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/hentai_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/hentai_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/hentai_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/hentai_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/huawen_library_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/huawen_library_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/huawen_library_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/huawen_library_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/huawen_library_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/isbngrp_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/isbngrp_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/isbngrp_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/isbngrp_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/isbngrp_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/kulturpass_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/kulturpass_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/kulturpass_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/kulturpass_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/kulturpass_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/libby_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/libby_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/libby_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/libby_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/libby_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/newsarch_magz_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/newsarch_magz_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/newsarch_magz_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/newsarch_magz_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/newsarch_magz_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/ptpress_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/ptpress_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/ptpress_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/ptpress_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/ptpress_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/rgb_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/rgb_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/rgb_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/rgb_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/rgb_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/sciencereading_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/sciencereading_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/sciencereading_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/sciencereading_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/sciencereading_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/shukui_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/shukui_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/shukui_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/shukui_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/shukui_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/sklib_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/sklib_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/sklib_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/sklib_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/sklib_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/trantor_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/trantor_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/trantor_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/trantor_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/trantor_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/twlibrary_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/twlibrary_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/twlibrary_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/twlibrary_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/twlibrary_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/wanfang_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/wanfang_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/wanfang_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/wanfang_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/wanfang_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/zjjd_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/zjjd_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/zjjd_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/zjjd_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/zjjd_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/motw_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/motw_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/motw_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/motw_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/motw_records.torrent
curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/zhizhen_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/zhizhen_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/zhizhen_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/zhizhen_records.torrent || curl -C - -O https://annas-archive.gl/dyn/torrents/latest_aac_meta/zhizhen_records.torrent


if [ -z "${AAC_SFTP_IP:-}" ] || [ -z "${AAC_SFTP_PORT:-}" ] || [ -z "${AAC_SFTP_USERNAME:-}" ] || [ -z "${AAC_SFTP_PASSWORD:-}" ] || [ -z "${AAC_SFTP_REMOTE_PATH:-}" ]; then
    echo "Environment variables not set, proceeding to download via torrent."
    # Proceed to download via webtorrent
    webtorrent --verbose download airitibooks_records.torrent || webtorrent --verbose download airitibooks_records.torrent || webtorrent --verbose download airitibooks_records.torrent
    webtorrent --verbose download bloomsbury_records.torrent || webtorrent --verbose download bloomsbury_records.torrent || webtorrent --verbose download bloomsbury_records.torrent
    webtorrent --verbose download cerlalc_records.torrent || webtorrent --verbose download cerlalc_records.torrent || webtorrent --verbose download cerlalc_records.torrent
    webtorrent --verbose download chinese_architecture_records.torrent || webtorrent --verbose download chinese_architecture_records.torrent || webtorrent --verbose download chinese_architecture_records.torrent
    webtorrent --verbose download czech_oo42hcks_records.torrent || webtorrent --verbose download czech_oo42hcks_records.torrent || webtorrent --verbose download czech_oo42hcks_records.torrent
    webtorrent --verbose download ebscohost_records.torrent || webtorrent --verbose download ebscohost_records.torrent || webtorrent --verbose download ebscohost_records.torrent
    webtorrent --verbose download gbooks_records.torrent || webtorrent --verbose download gbooks_records.torrent || webtorrent --verbose download gbooks_records.torrent
    webtorrent --verbose download goodreads_records.torrent || webtorrent --verbose download goodreads_records.torrent || webtorrent --verbose download goodreads_records.torrent
    webtorrent --verbose download hentai_records.torrent || webtorrent --verbose download hentai_records.torrent || webtorrent --verbose download hentai_records.torrent
    webtorrent --verbose download huawen_library_records.torrent || webtorrent --verbose download huawen_library_records.torrent || webtorrent --verbose download huawen_library_records.torrent
    webtorrent --verbose download isbngrp_records.torrent || webtorrent --verbose download isbngrp_records.torrent || webtorrent --verbose download isbngrp_records.torrent
    webtorrent --verbose download kulturpass_records.torrent || webtorrent --verbose download kulturpass_records.torrent || webtorrent --verbose download kulturpass_records.torrent
    webtorrent --verbose download libby_records.torrent || webtorrent --verbose download libby_records.torrent || webtorrent --verbose download libby_records.torrent
    webtorrent --verbose download newsarch_magz_records.torrent || webtorrent --verbose download newsarch_magz_records.torrent || webtorrent --verbose download newsarch_magz_records.torrent
    webtorrent --verbose download ptpress_records.torrent || webtorrent --verbose download ptpress_records.torrent || webtorrent --verbose download ptpress_records.torrent
    webtorrent --verbose download rgb_records.torrent || webtorrent --verbose download rgb_records.torrent || webtorrent --verbose download rgb_records.torrent
    webtorrent --verbose download sciencereading_records.torrent || webtorrent --verbose download sciencereading_records.torrent || webtorrent --verbose download sciencereading_records.torrent
    webtorrent --verbose download shukui_records.torrent || webtorrent --verbose download shukui_records.torrent || webtorrent --verbose download shukui_records.torrent
    webtorrent --verbose download sklib_records.torrent || webtorrent --verbose download sklib_records.torrent || webtorrent --verbose download sklib_records.torrent
    webtorrent --verbose download trantor_records.torrent || webtorrent --verbose download trantor_records.torrent || webtorrent --verbose download trantor_records.torrent
    webtorrent --verbose download twlibrary_records.torrent || webtorrent --verbose download twlibrary_records.torrent || webtorrent --verbose download twlibrary_records.torrent
    webtorrent --verbose download wanfang_records.torrent || webtorrent --verbose download wanfang_records.torrent || webtorrent --verbose download wanfang_records.torrent
    webtorrent --verbose download zjjd_records.torrent || webtorrent --verbose download zjjd_records.torrent || webtorrent --verbose download zjjd_records.torrent
    webtorrent --verbose download motw_records.torrent || webtorrent --verbose download motw_records.torrent || webtorrent --verbose download motw_records.torrent
    webtorrent --verbose download zhizhen_records.torrent || webtorrent --verbose download zhizhen_records.torrent || webtorrent --verbose download zhizhen_records.torrent
else
    echo "Environment variables are set, attempting to copy files via rclone."
    touch files_to_include.txt
    # Parse the list of files from the torrent files
    webtorrent info airitibooks_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info bloomsbury_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info cerlalc_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info chinese_architecture_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info czech_oo42hcks_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info ebscohost_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info gbooks_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info goodreads_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info hentai_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info huawen_library_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info isbngrp_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info kulturpass_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info libby_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info newsarch_magz_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info ptpress_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info rgb_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info sciencereading_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info shukui_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info sklib_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info trantor_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info twlibrary_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info wanfang_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info zjjd_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info motw_records.torrent | jq -r '.files[].path' >> files_to_include.txt
    webtorrent info zhizhen_records.torrent | jq -r '.files[].path' >> files_to_include.txt

    cat files_to_include.txt

    # Obscure the SFTP password
    SFTP_PASS_OBSCURED=$(rclone obscure "${AAC_SFTP_PASSWORD}")

    # Perform the copy using rclone
    rclone copy \
        :sftp:"${AAC_SFTP_REMOTE_PATH}" \
        . \
        --sftp-host="${AAC_SFTP_IP}" \
        --sftp-port="${AAC_SFTP_PORT}" \
        --sftp-user="${AAC_SFTP_USERNAME}" \
        --sftp-pass="${SFTP_PASS_OBSCURED}" \
        --multi-thread-streams=60 \
        --transfers=60 \
        --checksum \
        --no-unicode-normalization \
        --check-first \
        --include-from files_to_include.txt
fi
