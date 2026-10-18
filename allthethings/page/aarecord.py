"""
Core aarecord processing functions.
This module contains functions for fetching, scoring, merging, and finalizing aarecords.
"""

from typing import Any, cast
import orjson
import re
import collections
import functools
import pymysql.cursors
import isbnlib
import fast_langdetect
import base64
import urllib.parse
import hashlib

from flask import g
from flask_babel import gettext, force_locale, get_locale
from config.settings import SLOW_DATA_IMPORTS, AACID_SMALL_DATA_IMPORTS

from allthethings.page.types import (
    Aarecord,
    AarecordWithAdditional,
    EsHit,
    EsHitSource,
    AarecordAdditional,
    SpecificSearchFieldsMapping,
    IaRecordDict,
    SourceRecordWrapper,
    SourceRecordOl,
    SourceRecordIaMetaOnly,
    SourceRecordScihubDoi,
    LangDetectResponse,
)

from sqlalchemy.orm import Session
from allthethings.extensions import engine
import allthethings.utils

from allthethings.page.helpers import (
    get_bcp47_lang_codes,
    get_bcp47_lang_codes_parse_substr,
    combine_bcp47_lang_codes,
    get_display_name_for_lang,
    is_string_subsequence,
    sort_by_length_and_filter_subsequences_with_longest_string_and_normalize_unicode,
    make_temp_anon_aac_path,
    make_temp_anon_zlib_path,
    strip_description,
)

from allthethings.page.sources import (
    get_zlib_book_dicts,
    get_aac_zlib3_book_dicts,
    get_ia_record_dicts,
    get_ol_book_dicts,
    get_lgrsnf_book_dicts,
    get_lgrsfic_book_dicts,
    get_lgli_file_dicts,
    get_isbndb_dicts,
    get_scihub_doi_dicts,
    get_oclc_dicts,
    get_aac_oclc_library_book_dicts,
    get_duxiu_dicts,
    get_aac_upload_book_dicts,
    get_aac_magzdb_book_dicts,
    get_aac_nexusstc_book_dicts,
    get_aac_edsebk_book_dicts,
    get_aac_cerlalc_book_dicts,
    get_aac_czech_oo42hcks_book_dicts,
    get_aac_gbooks_book_dicts,
    get_aac_goodreads_book_dicts,
    get_aac_isbngrp_book_dicts,
    get_aac_libby_book_dicts,
    get_aac_rgb_book_dicts,
    get_aac_trantor_book_dicts,
    get_aac_airitibooks_book_dicts,
    get_aac_bloomsbury_book_dicts,
    get_aac_chinese_architecture_book_dicts,
    get_aac_hentai_book_dicts,
    get_aac_kulturpass_book_dicts,
    get_aac_hathi_book_dicts,
    get_aac_huawen_library_book_dicts,
    get_aac_ptpress_book_dicts,
    get_aac_sciencereading_book_dicts,
    get_aac_shukui_book_dicts,
    get_aac_sklib_book_dicts,
    get_aac_twlibrary_book_dicts,
    get_aac_wanfang_book_dicts,
    get_aac_zjjd_book_dicts,
    get_aac_motw_book_dicts,
    get_aac_zhizhen_book_dicts,
)


def get_aarecords_elasticsearch(aarecord_ids: list[str]) -> list[AarecordWithAdditional] | None:
    if not allthethings.utils.validate_aarecord_ids(aarecord_ids):
        raise Exception(f"Invalid aarecord_ids {aarecord_ids=}")

    # Filter out bad data
    aarecord_ids = [val for val in aarecord_ids if val not in allthethings.utils.SEARCH_FILTERED_BAD_AARECORD_IDS]

    if len(aarecord_ids) == 0:
        return []

    # Uncomment the following lines to use MySQL directly; useful for local development.
    # with Session(engine) as session:
    #     return [add_additional_to_aarecord({ '_source': aarecord }) for aarecord in get_aarecords_internal_mysql(session, aarecord_ids)]

    docs_by_es_handle = collections.defaultdict(list)
    for aarecord_id in aarecord_ids:
        indexes = allthethings.utils.get_aarecord_search_indexes_for_id_prefix(aarecord_id.split(":", 1)[0])
        for index in indexes:
            es_handle = allthethings.utils.SEARCH_INDEX_TO_ES_MAPPING[index]
            docs_by_es_handle[es_handle].append({"_id": aarecord_id, "_index": f"{index}__{allthethings.utils.virtshard_for_aarecord_id(aarecord_id)}"})

    aarecord_ids_set = set(aarecord_ids)
    search_results_raw: list[EsHit] = []
    for es_handle, docs in docs_by_es_handle.items():
        for attempt in range(1, 100):
            try:
                search_results_raw += es_handle.mget(docs=docs)["docs"]
                break
            except Exception as err:
                error_md5 = allthethings.utils.print_and_get_secure_error_md5(err)
                print(f"Warning: another attempt during get_aarecords_elasticsearch {attempt=} {es_handle=} {aarecord_ids=} {error_md5=}")
                if attempt >= 2:
                    print(f"Fatal error during get_aarecords_elasticsearch {attempt=} {es_handle=} {aarecord_ids=} {error_md5=}")
                    raise Exception(f"Fatal error during get_aarecords_elasticsearch {es_handle=} {aarecord_ids=} {error_md5=}")
        if set([aarecord_raw["_id"] for aarecord_raw in search_results_raw if aarecord_raw.get("found")]) == aarecord_ids_set:
            break
    return [
        add_additional_to_aarecord(aarecord_raw)
        for aarecord_raw in search_results_raw
        if aarecord_raw.get("found") and (aarecord_raw["_id"] not in allthethings.utils.SEARCH_FILTERED_BAD_AARECORD_IDS)
    ]


# No filtering for bad data, since this is for debug purposes only.
def get_aarecords_mysql_debug(aarecord_ids: list[str]) -> list[AarecordWithAdditional]:
    if not allthethings.utils.validate_aarecord_ids(aarecord_ids):
        raise Exception(f"Invalid aarecord_ids {aarecord_ids=}")
    if len(aarecord_ids) == 0:
        return []
    with Session(engine) as session:
        return [add_additional_to_aarecord({"_source": aarecord}) for aarecord in get_aarecords_internal_mysql(session, aarecord_ids, include_aarecord_mysql_debug=True)]


def aarecord_score_base(aarecord: Aarecord) -> float:
    if aarecord["file_unified_data"]["has_meaningful_problems"] > 0:
        return 0.01

    score = 10000.0
    # OL linking is overriding everything else.
    if aarecord["file_unified_data"]["ol_is_primary_linked"]:
        score += 3000.0
    # Filesize of >0.2MB is overriding everything else.
    if (aarecord["file_unified_data"]["filesize_best"]) > 200000:
        score += 1000.0
    if (aarecord["file_unified_data"]["filesize_best"]) > 700000:
        score += 5.0
    if (aarecord["file_unified_data"]["filesize_best"]) > 1200000:
        score += 5.0
    # If we're not confident about the language, demote.
    if len(aarecord["file_unified_data"]["language_codes"]) == 0:
        score -= 2.0
    # Bump English a little bit regardless of the user's language
    if "en" in aarecord["search_only_fields"]["search_most_likely_language_code"]:
        score += 5.0
    if (aarecord["file_unified_data"]["extension_best"]) in ["epub", "pdf"]:
        score += 15.0
    if (aarecord["file_unified_data"]["extension_best"]) in ["cbr", "mobi", "fb2", "cbz", "azw3", "djvu", "fb2.zip"]:
        score += 5.0
    if aarecord["file_unified_data"]["cover_url_best"] != "":
        score += 3.0
    if aarecord["file_unified_data"]["has_aa_downloads"]:
        score += 5.0
    # Don't bump IA too much.
    if (aarecord["file_unified_data"]["has_aa_exclusive_downloads"] or 0) > 0:
        score += 3.0
    if aarecord["file_unified_data"]["title_best"] != "":
        score += 10.0
    if aarecord["file_unified_data"]["author_best"] != "":
        score += 2.0
    if aarecord["file_unified_data"]["publisher_best"] != "":
        score += 2.0
    if aarecord["file_unified_data"]["edition_varia_best"] != "":
        score += 2.0
    score += min(8.0, 2.0 * len(aarecord["file_unified_data"]["identifiers_unified"]))
    if aarecord["file_unified_data"]["content_type_best"] not in ["book_unknown", "book_nonfiction", "book_fiction"]:
        # For now demote non-books quite a bit, since they can drown out books.
        # People can filter for them directly.
        score -= 70.0
    record_sources = get_aarecord_sources(aarecord)
    if (record_sources == ["upload"]) or (record_sources == ["zlibzh"]) or (record_sources == ["nexusstc"]) or (record_sources == ["hathi"]):
        # Demote upload-only results below the demotion above, since there's some garbage in there.
        # Similarly demote zlibzh since we don't have direct download for them, and Zlib downloads are annoying because the require login.
        # And Nexus/STC-only results are often missing downloadable files.
        # HathiTrust because these are some very old files, and therefore usually not what people are looking for. Also they're all inconvenient .zip files.
        score -= 100.0
    if aarecord["file_unified_data"]["stripped_description_best"] != "":
        score += 3.0
    return score


def get_aarecord_sources(aarecord: Aarecord) -> list[str]:
    aarecord_id_split = aarecord["id"].split(":", 1)
    source_records_by_type = allthethings.utils.groupby(aarecord["source_records"], "source_type", "source_record")
    return list(
        dict.fromkeys(
            [
                # Should match /datasets/<aarecord_source>!!
                *(
                    ["duxiu"]
                    if (
                        (len(source_records_by_type["duxiu"]) > 0)
                        or (any(["duxiu" in filepath or "bpb9v_direct" in filepath for filepath in (aarecord["file_unified_data"]["identifiers_unified"].get("filepath") or [])]))
                    )
                    else []
                ),
                *(["edsebk"] if (aarecord_id_split[0] == "edsebk" and len(source_records_by_type["aac_edsebk"]) > 0) else []),
                *(["ia"] if len(source_records_by_type["ia_record"]) > 0 else []),
                *(["isbndb"] if (aarecord_id_split[0] == "isbndb" and len(source_records_by_type["isbndb"]) > 0) else []),
                *(["lgli"] if len(source_records_by_type["lgli_file"]) > 0 else []),
                *(["lgrs"] if len(source_records_by_type["lgrsfic_book"]) > 0 else []),
                *(["lgrs"] if len(source_records_by_type["lgrsnf_book"]) > 0 else []),
                *(["magzdb"] if len(source_records_by_type["aac_magzdb"]) > 0 else []),
                *(["nexusstc"] if len(source_records_by_type["aac_nexusstc"]) > 0 else []),
                *(["oclc"] if (aarecord_id_split[0] == "oclc" and len(source_records_by_type["oclc"]) > 0) else []),
                *(["oclc_library"] if (aarecord_id_split[0] == "oclc_library" and len(source_records_by_type["aac_oclc_library"]) > 0) else []),
                *(["ol"] if (aarecord_id_split[0] == "ol" and len(source_records_by_type["ol"]) > 0) else []),
                *(["scihub"] if len(source_records_by_type["scihub_doi"]) > 0 else []),
                *(["upload"] if len(source_records_by_type["aac_upload"]) > 0 else []),
                *(["hathi"] if len(source_records_by_type["aac_hathi"]) > 0 else []),
                # NOTE(zlibzh): Keep in sync with other zlibzh logic
                *(
                    ["zlib"]
                    if (len(source_records_by_type["aac_zlib3_book"]) > 0) and (any((source_record.get("storage") or "") != "chinese" for source_record in source_records_by_type["aac_zlib3_book"]))
                    else []
                ),
                *(["zlib"] if len(source_records_by_type["zlib_book"]) > 0 else []),
                # NOTE(zlibzh): Keep in sync with other zlibzh logic
                *(
                    ["zlibzh"]
                    if (len(source_records_by_type["aac_zlib3_book"]) > 0) and (any((source_record.get("storage") or "") == "chinese" for source_record in source_records_by_type["aac_zlib3_book"]))
                    else []
                ),
                *(["cerlalc"] if (aarecord_id_split[0] == "cerlalc" and len(source_records_by_type["aac_cerlalc"]) > 0) else []),
                *(["czech_oo42hcks"] if (aarecord_id_split[0] == "czech_oo42hcks" and len(source_records_by_type["aac_czech_oo42hcks"]) > 0) else []),
                *(["gbooks"] if (aarecord_id_split[0] == "gbooks" and len(source_records_by_type["aac_gbooks"]) > 0) else []),
                *(["goodreads"] if (aarecord_id_split[0] == "goodreads" and len(source_records_by_type["aac_goodreads"]) > 0) else []),
                *(["isbngrp"] if (aarecord_id_split[0] == "isbngrp" and len(source_records_by_type["aac_isbngrp"]) > 0) else []),
                *(["libby"] if (aarecord_id_split[0] == "libby" and len(source_records_by_type["aac_libby"]) > 0) else []),
                *(["rgb"] if (aarecord_id_split[0] == "rgb" and len(source_records_by_type["aac_rgb"]) > 0) else []),
                *(["trantor"] if (aarecord_id_split[0] == "trantor" and len(source_records_by_type["aac_trantor"]) > 0) else []),
                *(["airitibooks"] if (aarecord_id_split[0] == "airitibooks" and len(source_records_by_type["aac_airitibooks"]) > 0) else []),
                *(["bloomsbury"] if (aarecord_id_split[0] == "bloomsbury" and len(source_records_by_type["aac_bloomsbury"]) > 0) else []),
                *(["chinese_architecture"] if (aarecord_id_split[0] == "chinese_architecture" and len(source_records_by_type["aac_chinese_architecture"]) > 0) else []),
                *(["hentai"] if (aarecord_id_split[0] == "hentai" and len(source_records_by_type["aac_hentai"]) > 0) else []),
                *(["kulturpass"] if (aarecord_id_split[0] == "kulturpass" and len(source_records_by_type["aac_kulturpass"]) > 0) else []),
                *(["huawen_library"] if (aarecord_id_split[0] == "huawen_library" and len(source_records_by_type["aac_huawen_library"]) > 0) else []),
                *(["ptpress"] if (aarecord_id_split[0] == "ptpress" and len(source_records_by_type["aac_ptpress"]) > 0) else []),
                *(["sciencereading"] if (aarecord_id_split[0] == "sciencereading" and len(source_records_by_type["aac_sciencereading"]) > 0) else []),
                *(["shukui"] if (aarecord_id_split[0] == "shukui" and len(source_records_by_type["aac_shukui"]) > 0) else []),
                *(["sklib"] if (aarecord_id_split[0] == "sklib" and len(source_records_by_type["aac_sklib"]) > 0) else []),
                *(["twlibrary"] if (aarecord_id_split[0] == "twlibrary" and len(source_records_by_type["aac_twlibrary"]) > 0) else []),
                *(["wanfang"] if (aarecord_id_split[0] == "wanfang" and len(source_records_by_type["aac_wanfang"]) > 0) else []),
                *(["zjjd"] if (aarecord_id_split[0] == "zjjd" and len(source_records_by_type["aac_zjjd"]) > 0) else []),
                *(["motw"] if (aarecord_id_split[0] == "motw" and len(source_records_by_type["aac_motw"]) > 0) else []),
                *(["zhizhen"] if (aarecord_id_split[0] == "duxiu_dxid" and len(source_records_by_type["aac_zhizhen"]) > 0) else []),
                *(["wikilib"] if (any([filepath.startswith("upload/wikilib") for filepath in (aarecord["file_unified_data"]["identifiers_unified"].get("filepath") or [])])) else []),
                *(["cqvip"] if (any([filepath.startswith("upload/r_journals") for filepath in (aarecord["file_unified_data"]["identifiers_unified"].get("filepath") or [])])) else []),
                *(["academia_edu"] if (any([filepath.startswith("upload/academia_edu") for filepath in (aarecord["file_unified_data"]["identifiers_unified"].get("filepath") or [])])) else []),
            ]
        )
    )


def get_primary_source(aarecord_id_split: tuple[str, str], sources: list[str], added_date_unified: dict[str, str]) -> str | None:
    # Only set a primary source for files that are md5s which we actually have.
    if aarecord_id_split[0] != "md5":
        return None

    if "hathi" in sources:
        return "hathi"
    if "scihub" in sources:
        return "scihub"
    if "magzdb" in sources:
        return "magzdb"

    if "date_upload_file" in added_date_unified:
        return "upload"

    sorted_added_date_unified = [(date, key) for key, date in added_date_unified.items()]
    sorted_added_date_unified.sort()
    for date, key in sorted_added_date_unified:
        if key in [
            "date_duxiu_meta_scrape",
            "date_file_created",
            "date_ia_record_scrape",
            "date_ia_source",
            "date_isbndb_scrape",
            "date_oclc_scrape",
            "date_ol_source",
            "date_cerlalc_meta_scrape",
            "date_czech_oo42hcks_meta_scrape",
            "date_gbooks_meta_scrape",
            "date_goodreads_meta_scrape",
            "date_isbngrp_meta_scrape",
            "date_libby_meta_scrape",
            "date_rgb_meta_scrape",
            "date_trantor_meta_scrape",
            "date_hathi_source",
            "date_edsebk_meta_scrape",
            "date_nexusstc_source_issued_at",
            "date_nexusstc_source_update",
            "date_airitibooks_meta_scrape",
            "date_bloomsbury_meta_scrape",
            "date_chinese_architecture_meta_scrape",
            "date_hentai_meta_scrape",
            "date_kulturpass_meta_scrape",
            "date_huawen_library_meta_scrape",
            "date_ptpress_meta_scrape",
            "date_sciencereading_meta_scrape",
            "date_shukui_meta_scrape",
            "date_sklib_meta_scrape",
            "date_twlibrary_meta_scrape",
            "date_wanfang_meta_scrape",
            "date_zjjd_meta_scrape",
            "date_motw_meta_scrape",
            "date_zhizhen_meta_scrape",
            "date_upload_record",
        ]:
            continue
        if key == "date_duxiu_filegen":
            return "duxiu"
        if key == "date_ia_file_scrape":
            return "ia"
        if key == "date_lgli_source":
            return "lgli"
        if key == "date_lgrsfic_source":
            return "lgrs"
        if key == "date_lgrsnf_source":
            return "lgrs"
        if key == "date_zlib_source":
            return "zlib"
        raise Exception(f"Unexpected key in get_primary_source: {aarecord_id_split=} {key=} {sources=} {sorted_added_date_unified=}")

    if "nexusstc" in sources:
        return "nexusstc"

    raise Exception(f"No primary source found in get_primary_source: {aarecord_id_split=} {sources=} {sorted_added_date_unified=}")


# Dummy translation to keep this msgid around. TODO: fix see below.
dummy_translation_affected_files = gettext("page.md5.box.download.affected_files")


def get_transitive_lookup_dicts(session: Session, lookup_table_name: str, codes: list[tuple[str, str]]) -> dict[tuple[str, str], list[Any]]:
    if len(codes) == 0:
        return {}
    with engine.connect() as connection:
        connection.connection.ping(reconnect=True)
        cursor = connection.connection.cursor(pymysql.cursors.DictCursor)
        cursor.execute(f"SELECT code, aarecord_id FROM {lookup_table_name} WHERE code IN %(codes)s", {"codes": [":".join(code).encode() for code in codes]})
        rows = list(cursor.fetchall())
        codes_by_aarecord_ids = collections.defaultdict(list)
        for row in rows:
            codes_by_aarecord_ids[row["aarecord_id"].decode()].append(tuple(row["code"].decode().split(":", 1)))

        if lookup_table_name == "aarecords_codes_isbngrp_for_lookup":
            isbn13_prefixes_to_codes = collections.defaultdict(list)
            for code in codes:
                if code[0] == "isbn13":
                    for i in range(4, 13):
                        isbn13_prefixes_to_codes[code[1][0:i]].append(code)
            if len(isbn13_prefixes_to_codes) > 0:
                cursor.execute(
                    "SELECT code, aarecord_id FROM aarecords_codes_isbngrp_for_lookup WHERE code IN %(codes)s",
                    {"codes": [f"isbn13_prefix:{isbn13_prefix}".encode() for isbn13_prefix in isbn13_prefixes_to_codes]},
                )
                for row in cursor.fetchall():
                    isbn13_prefix = row["code"].decode().split(":", 1)[-1]
                    for code in isbn13_prefixes_to_codes[isbn13_prefix]:
                        codes_by_aarecord_ids[row["aarecord_id"].decode()].append(code)

        if len(codes_by_aarecord_ids) == 0:
            return {}
        split_ids = allthethings.utils.split_aarecord_ids(codes_by_aarecord_ids.keys())
        retval = collections.defaultdict(list)
        if lookup_table_name == "aarecords_codes_oclc_for_lookup":
            if len(split_ids["oclc"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_oclc_dicts(session, "oclc", split_ids["oclc"]):
                for code in codes_by_aarecord_ids[f"oclc:{return_dict['oclc_id']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_edsebk_for_lookup":
            if len(split_ids["edsebk"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_aac_edsebk_book_dicts(session, "edsebk_id", split_ids["edsebk"]):
                for code in codes_by_aarecord_ids[f"edsebk:{return_dict['edsebk_id']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_ol_for_lookup":
            if len(split_ids["ol"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_ol_book_dicts(session, "ol_edition", split_ids["ol"]):
                for code in codes_by_aarecord_ids[f"ol:{return_dict['ol_edition']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_gbooks_for_lookup":
            if len(split_ids["gbooks"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_aac_gbooks_book_dicts(session, "gbooks_id", split_ids["gbooks"]):
                for code in codes_by_aarecord_ids[f"gbooks:{return_dict['gbooks_id']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_goodreads_for_lookup":
            if len(split_ids["goodreads"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_aac_goodreads_book_dicts(session, "goodreads_id", split_ids["goodreads"]):
                for code in codes_by_aarecord_ids[f"goodreads:{return_dict['goodreads_id']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_libby_for_lookup":
            if len(split_ids["libby"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_aac_libby_book_dicts(session, "libby_id", split_ids["libby"]):
                for code in codes_by_aarecord_ids[f"libby:{return_dict['libby_id']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_trantor_for_lookup":
            if len(split_ids["trantor"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_aac_trantor_book_dicts(session, "trantor_id", split_ids["trantor"]):
                for code in codes_by_aarecord_ids[f"trantor:{return_dict['trantor_id']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_czech_oo42hcks_for_lookup":
            if len(split_ids["czech_oo42hcks"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_aac_czech_oo42hcks_book_dicts(session, "czech_oo42hcks_id", split_ids["czech_oo42hcks"]):
                for code in codes_by_aarecord_ids[f"czech_oo42hcks:{return_dict['czech_oo42hcks_id']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_cerlalc_for_lookup":
            if len(split_ids["cerlalc"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_aac_cerlalc_book_dicts(session, "cerlalc_id", split_ids["cerlalc"]):
                for code in codes_by_aarecord_ids[f"cerlalc:{return_dict['cerlalc_id']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_isbngrp_for_lookup":
            if len(split_ids["isbngrp"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_aac_isbngrp_book_dicts(session, "isbngrp_id", split_ids["isbngrp"]):
                for code in codes_by_aarecord_ids[f"isbngrp:{return_dict['isbngrp_id']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_rgb_for_lookup":
            if len(split_ids["rgb"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_aac_rgb_book_dicts(session, "rgb_id", split_ids["rgb"]):
                for code in codes_by_aarecord_ids[f"rgb:{return_dict['rgb_id']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_chinese_architecture_for_lookup":
            if len(split_ids["chinese_architecture"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_aac_chinese_architecture_book_dicts(session, "chinese_architecture_id", split_ids["chinese_architecture"]):
                for code in codes_by_aarecord_ids[f"chinese_architecture:{return_dict['chinese_architecture_id']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_bloomsbury_for_lookup":
            if len(split_ids["bloomsbury"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_aac_bloomsbury_book_dicts(session, "bloomsbury_id", split_ids["bloomsbury"]):
                for code in codes_by_aarecord_ids[f"bloomsbury:{return_dict['bloomsbury_id']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_kulturpass_for_lookup":
            if len(split_ids["kulturpass"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_aac_kulturpass_book_dicts(session, "kulturpass_id", split_ids["kulturpass"]):
                for code in codes_by_aarecord_ids[f"kulturpass:{return_dict['kulturpass_id']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_ptpress_for_lookup":
            if len(split_ids["ptpress"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_aac_ptpress_book_dicts(session, "ptpress_id", split_ids["ptpress"]):
                for code in codes_by_aarecord_ids[f"ptpress:{return_dict['ptpress_id']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_wanfang_for_lookup":
            if len(split_ids["wanfang"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_aac_wanfang_book_dicts(session, "wanfang_id", split_ids["wanfang"]):
                for code in codes_by_aarecord_ids[f"wanfang:{return_dict['wanfang_id']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_zjjd_for_lookup":
            if len(split_ids["zjjd"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_aac_zjjd_book_dicts(session, "zjjd_id", split_ids["zjjd"]):
                for code in codes_by_aarecord_ids[f"zjjd:{return_dict['zjjd_id']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_zhizhen_for_lookup":
            if len(split_ids["duxiu_dxid"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_aac_zhizhen_book_dicts(session, "duxiu_dxid", split_ids["duxiu_dxid"]):
                for code in codes_by_aarecord_ids[f"duxiu_dxid:{return_dict['duxiu_dxid']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_duxiu_ssid_for_lookup":
            if len(split_ids["duxiu_ssid"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_duxiu_dicts(session, "duxiu_ssid", split_ids["duxiu_ssid"], include_deep_transitive_md5s_size_path=False):
                for code in codes_by_aarecord_ids[f"duxiu_ssid:{return_dict['duxiu_ssid']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_cadal_ssno_for_lookup":
            if len(split_ids["cadal_ssno"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_duxiu_dicts(session, "cadal_ssno", split_ids["cadal_ssno"], include_deep_transitive_md5s_size_path=False):
                for code in codes_by_aarecord_ids[f"cadal_ssno:{return_dict['cadal_ssno']}"]:
                    retval[code].append(return_dict)
        elif lookup_table_name == "aarecords_codes_motw_for_lookup":
            if len(split_ids["motw"]) != len(codes_by_aarecord_ids):
                raise Exception(f"Unexpected empty split_ids in get_transitive_lookup_dicts: {lookup_table_name=} {codes=} {split_ids=}")
            for return_dict in get_aac_motw_book_dicts(session, "motw_id", split_ids["motw"]):
                for code in codes_by_aarecord_ids[f"motw:{return_dict['motw_id']}"]:
                    retval[code].append(return_dict)
        else:
            raise Exception(f"Unknown {lookup_table_name=} in get_transitive_lookup_dicts")
        # Sort by total data size, as a rough approximation for the usefulness of the record.
        for key in retval:
            retval[key].sort(key=lambda item: -len(orjson.dumps(item)))
        return dict(retval)


def global_string_good_enough_for_best(string: str) -> bool:
    string = string.strip().lower()
    if string.isdigit() and not allthethings.utils.validate_year(string):
        return False
    if string in ["uuuu", "undefined", "djvutoy", "user", "word", "excel", "untitled"]:
        return False
    if "adobe acrobat" in string:
        return False
    if "acrobat pro" in string:
        return False
    if "adobe indesign" in string:
        return False
    if "adobe pagemaker" in string:
        return False
    if "adobe photoshop" in string:
        return False
    if "pdg2pic" in string:
        return False
    if "pdftk" in string:
        return False
    if "pdfsam" in string:
        return False
    if "pic2pdf" in string:
        return False
    if "html2pdf" in string:
        return False
    if "administrator" in string:
        return False
    if "abbyy" in string:
        return False
    if "musescore" in string:
        return False
    if "ssreader" in string:
        return False
    return True


UNIFIED_DATA_MERGE_ALL = "___all"


def UNIFIED_DATA_MERGE_EXCEPT(excluded: list[str]) -> dict[str, list[str]]:
    return {"___excluded": excluded}


def UNIFIED_DATA_MERGE_EXCEPT_VALUES(record_types: list[str], excluded_values: list[str]) -> dict[str, Any]:
    return {"___excluded_values": {"record_types": record_types, "excluded_values": excluded_values}}


def UNIFIED_DATA_MERGE_ONLY_IF_EXCLUSIVE(record_types: list[str]) -> dict[str, list[str]]:
    return {"___only_if_exclusive": record_types}


def merge_file_unified_data_strings(source_records_by_type: dict[str, list[Any]], iterations: list[Any]) -> tuple[str, list[str], dict[str, Any]]:
    best_str = ""
    multiple_str = []
    provenance_info = []
    for iteration_index, iteration in enumerate(iterations):
        expanded_iteration = []
        for source_type, field_name in iteration:
            if source_type == UNIFIED_DATA_MERGE_ALL:
                for found_source_type in source_records_by_type:
                    expanded_iteration.append((found_source_type, field_name, []))
            elif type(source_type) is dict and "___excluded" in source_type:
                for found_source_type in source_records_by_type:
                    if found_source_type not in source_type["___excluded"]:
                        expanded_iteration.append((found_source_type, field_name, []))
            elif type(source_type) is dict and "___excluded_values" in source_type:
                for found_source_type in source_type["___excluded_values"]["record_types"]:
                    expanded_iteration.append((found_source_type, field_name, source_type["___excluded_values"]["excluded_values"]))
            elif type(source_type) is dict and "___only_if_exclusive" in source_type:
                if len([inner_source_record for inner_source_records in source_records_by_type.values() for inner_source_record in inner_source_records]) == 1:
                    for found_source_type in source_type["___only_if_exclusive"]:
                        expanded_iteration.append((found_source_type, field_name, []))
            elif type(source_type) is list:
                for found_source_type in source_type:
                    expanded_iteration.append((found_source_type, field_name, []))
            elif type(source_type) is str:
                expanded_iteration.append((source_type, field_name, []))
            else:
                raise Exception(f"Unexpected {source_type=} in merge_file_unified_data_strings")
        new_strings_this_iteration = []
        for source_type, field_name, excluded_values in expanded_iteration:
            for source_record in source_records_by_type[source_type]:
                if field_name.endswith("_best"):
                    strings_to_add = [(source_record["file_unified_data"][field_name])]
                elif field_name.endswith("_additional"):
                    strings_to_add = source_record["file_unified_data"][field_name]
                else:
                    raise Exception(f"Unsupported field_name in merge_file_unified_data_strings: {field_name}")
                for string_to_add in strings_to_add:
                    if string_to_add in excluded_values:
                        continue
                    string = string_to_add.strip()
                    multiple_str.append(string)
                    new_strings_this_iteration.append(string)
                    provenance_info.append(
                        {
                            "iteration_index": iteration_index,
                            "string": string,
                            "global_string_good_enough_for_best": global_string_good_enough_for_best(string),
                            "source_type": source_type,
                            "debug_url": source_record["debug_url"],
                            "canonical_record_url": source_record["canonical_record_url"],
                            "iteration": iteration,
                        }
                    )
        multiple_str = sort_by_length_and_filter_subsequences_with_longest_string_and_normalize_unicode(multiple_str)  # Before selecting best, since the best might otherwise get filtered.
        if best_str == "":
            best_str = max([s for s in multiple_str if global_string_good_enough_for_best(s)] + [""], key=len)
        else:
            # Find the longest new string of which best_str is a subsequence, and use that instead.
            for other_str in sorted([s for s in new_strings_this_iteration if (len(s) > len(best_str))], key=lambda s: -len(s)):
                if global_string_good_enough_for_best(other_str) and is_string_subsequence(best_str, other_str):
                    best_str = other_str
                    break
    # If still we haven't found a best_str, then proceed without checking for global_string_good_enough_for_best.
    if best_str == "":
        best_str = max(multiple_str + [""], key=len)
    multiple_str = [s for s in multiple_str if (s != best_str) and (not is_string_subsequence(s, best_str))]
    return (
        best_str,
        multiple_str,
        {
            "best_str": best_str,
            "multiple_str": multiple_str,
            "provenance_info": provenance_info,
        },
    )


TRANSITIVE_CODE_NAMES = [
    "isbn13",
    "ol",
    "doi",
    "oclc",
    "ocaid",
    "duxiu_ssid",
    "cadal_ssno",
    "sha256",
    "czech_oo42hcks_filename",
    "airitibooks",
    "filepath",
    "huawen_library",
    "sciencereading",
    "shukui",
    "twlibrary",
    "oclc_library",
    "hathi",
]
TRANSITIVE_CODE_NAMES_WITH_LEGITIMATELY_LOTS_OF_VALUES = ["oclc_library"]


def add_to_transitive_codes(identifiers_unified: dict[str, list[Any]], aarecord_id: str, transitive_codes: dict[tuple[str, str], list[str]]):
    for code_name, code_values in identifiers_unified.items():
        # Filter out obscenely long ISBN lists, e.g. https://archive.org/details/240524-CL-aa
        if (len(code_values) >= 10) and (code_name not in TRANSITIVE_CODE_NAMES_WITH_LEGITIMATELY_LOTS_OF_VALUES):
            continue
        if code_name in TRANSITIVE_CODE_NAMES:
            for code_value in code_values:
                transitive_codes[(code_name, code_value)].append(aarecord_id)


def get_aarecords_internal_mysql(session: Session, aarecord_ids: list[str], include_aarecord_mysql_debug=False) -> list[Aarecord]:
    if not allthethings.utils.validate_aarecord_ids(aarecord_ids):
        raise Exception(f"Invalid aarecord_ids {aarecord_ids=}")

    # Filter out bad data
    aarecord_ids = list(dict.fromkeys([val for val in aarecord_ids if val not in allthethings.utils.SEARCH_FILTERED_BAD_AARECORD_IDS]))

    debug_by_id: collections.defaultdict[str, dict[str, Any]] = collections.defaultdict(
        lambda: {
            "source_records_debug": [],
            "first_pass_debugs_url_by_identifiers_codes": {},
            "first_pass_debugs_url_by_classifications_codes": {},
            "1.5_pass_debugs_url_by_identifiers_codes": {},
            "second_pass_debugs_url_by_identifiers_codes": {},
            "second_pass_debugs_url_by_classifications_codes": {},
            "original_filename_provenance": None,
            "cover_url_provenance": None,
            "title_provenance": None,
            "author_provenance": None,
            "publisher_provenance": None,
            "edition_varia_provenance": None,
            "stripped_description_provenance": None,
            "content_type_provenance": None,
        }
    )

    split_ids = allthethings.utils.split_aarecord_ids(aarecord_ids)
    lgrsnf_book_dicts = {("md5:" + item["md5"].lower()): item for item in get_lgrsnf_book_dicts(session, "md5", split_ids["md5"])}
    lgrsfic_book_dicts = {("md5:" + item["md5"].lower()): item for item in get_lgrsfic_book_dicts(session, "md5", split_ids["md5"])}
    lgli_file_dicts = {("md5:" + item["md5"].lower()): item for item in get_lgli_file_dicts(session, "md5", split_ids["md5"])}
    zlib_book_dicts1 = {("md5:" + item["md5_reported"].lower()): item for item in get_zlib_book_dicts(session, "md5_reported", split_ids["md5"])}
    zlib_book_dicts2 = {("md5:" + item["md5"].lower()): item for item in get_zlib_book_dicts(session, "md5", split_ids["md5"])}
    aac_zlib3_book_dicts1 = {("md5:" + item["md5_reported"].lower()): item for item in get_aac_zlib3_book_dicts(session, "md5_reported", split_ids["md5"])}
    aac_zlib3_book_dicts2 = {("md5:" + item["md5"].lower()): item for item in get_aac_zlib3_book_dicts(session, "md5", split_ids["md5"])}
    ia_record_dicts = {("md5:" + cast(IaRecordDict, item["aa_ia_file"])["md5"].lower()): item for item in get_ia_record_dicts(session, "md5", split_ids["md5"]) if item.get("aa_ia_file") is not None}
    ia_record_dicts2 = {("ia:" + item["ia_id"]): item for item in get_ia_record_dicts(session, "ia_id", split_ids["ia"]) if item.get("aa_ia_file") is None}
    isbndb_dicts = {("isbndb:" + item["ean13"]): [item] for item in get_isbndb_dicts(session, "isbn13", split_ids["isbndb"])}
    ol_book_dicts = {("ol:" + item["ol_edition"]): [item] for item in get_ol_book_dicts(session, "ol_edition", split_ids["ol"])}
    scihub_doi_dicts = {("doi:" + item["doi"]): [item] for item in get_scihub_doi_dicts(session, "doi", split_ids["doi"])}
    oclc_dicts = {("oclc:" + item["oclc_id"]): [item] for item in get_oclc_dicts(session, "oclc", split_ids["oclc"])}
    duxiu_dicts = {("duxiu_ssid:" + item["duxiu_ssid"]): item for item in get_duxiu_dicts(session, "duxiu_ssid", split_ids["duxiu_ssid"], include_deep_transitive_md5s_size_path=True)}
    duxiu_dicts2 = {("cadal_ssno:" + item["cadal_ssno"]): item for item in get_duxiu_dicts(session, "cadal_ssno", split_ids["cadal_ssno"], include_deep_transitive_md5s_size_path=True)}
    duxiu_dicts3 = {("md5:" + item["md5"]): item for item in get_duxiu_dicts(session, "md5", split_ids["md5"], include_deep_transitive_md5s_size_path=False)}
    duxiu_dicts4 = {
        ("cadal_books_search_uuid:" + item["cadal_books_search_uuid"]): item
        for item in get_duxiu_dicts(session, "cadal_books_search_uuid", split_ids["cadal_books_search_uuid"], include_deep_transitive_md5s_size_path=True)
    }
    aac_upload_md5_dicts = {("md5:" + item["md5"]): item for item in get_aac_upload_book_dicts(session, "md5", split_ids["md5"])}
    aac_magzdb_book_dicts = {("md5:" + cast(str, item["requested_value"])): item for item in get_aac_magzdb_book_dicts(session, "md5", split_ids["md5"])}
    aac_magzdb_book_dicts2 = {("magzdb:" + cast(str, item["requested_value"])): item for item in get_aac_magzdb_book_dicts(session, "magzdb_id", split_ids["magzdb"])}
    aac_nexusstc_book_dicts = {("md5:" + cast(str, item["requested_value"])): item for item in get_aac_nexusstc_book_dicts(session, "md5", split_ids["md5"])}
    aac_nexusstc_book_dicts2 = {("nexusstc:" + cast(str, item["requested_value"])): item for item in get_aac_nexusstc_book_dicts(session, "nexusstc_id", split_ids["nexusstc"])}
    aac_nexusstc_book_dicts3 = {("nexusstc_download:" + cast(str, item["requested_value"])): item for item in get_aac_nexusstc_book_dicts(session, "nexusstc_download", split_ids["nexusstc_download"])}
    ol_book_dicts_primary_linked = get_transitive_lookup_dicts(session, "aarecords_codes_ol_for_lookup", [("md5", md5) for md5 in split_ids["md5"]])
    aac_edsebk_book_dicts = {("edsebk:" + item["edsebk_id"]): item for item in get_aac_edsebk_book_dicts(session, "edsebk_id", split_ids["edsebk"])}
    aac_cerlalc_book_dicts = {("cerlalc:" + item["cerlalc_id"]): item for item in get_aac_cerlalc_book_dicts(session, "cerlalc_id", split_ids["cerlalc"])}
    aac_czech_oo42hcks_book_dicts = {("czech_oo42hcks:" + item["czech_oo42hcks_id"]): item for item in get_aac_czech_oo42hcks_book_dicts(session, "czech_oo42hcks_id", split_ids["czech_oo42hcks"])}
    aac_gbooks_book_dicts = {("gbooks:" + item["gbooks_id"]): item for item in get_aac_gbooks_book_dicts(session, "gbooks_id", split_ids["gbooks"])}
    aac_goodreads_book_dicts = {("goodreads:" + item["goodreads_id"]): item for item in get_aac_goodreads_book_dicts(session, "goodreads_id", split_ids["goodreads"])}
    aac_isbngrp_book_dicts = {("isbngrp:" + item["isbngrp_id"]): item for item in get_aac_isbngrp_book_dicts(session, "isbngrp_id", split_ids["isbngrp"])}
    aac_libby_book_dicts = {("libby:" + item["libby_id"]): item for item in get_aac_libby_book_dicts(session, "libby_id", split_ids["libby"])}
    aac_rgb_book_dicts = {("rgb:" + item["rgb_id"]): item for item in get_aac_rgb_book_dicts(session, "rgb_id", split_ids["rgb"])}
    aac_trantor_book_dicts = {("trantor:" + item["trantor_id"]): item for item in get_aac_trantor_book_dicts(session, "trantor_id", split_ids["trantor"])}
    aac_airitibooks_book_dicts = {("airitibooks:" + item["airitibooks_id"]): item for item in get_aac_airitibooks_book_dicts(session, "airitibooks_id", split_ids["airitibooks"])}
    aac_bloomsbury_book_dicts = {("bloomsbury:" + item["bloomsbury_id"]): item for item in get_aac_bloomsbury_book_dicts(session, "bloomsbury_id", split_ids["bloomsbury"])}
    aac_chinese_architecture_book_dicts = {
        ("chinese_architecture:" + item["chinese_architecture_id"]): item for item in get_aac_chinese_architecture_book_dicts(session, "chinese_architecture_id", split_ids["chinese_architecture"])
    }
    aac_hentai_book_dicts = {("hentai:" + item["hentai_id"]): item for item in get_aac_hentai_book_dicts(session, "hentai_id", split_ids["hentai"])}
    aac_kulturpass_book_dicts = {("kulturpass:" + item["kulturpass_id"]): item for item in get_aac_kulturpass_book_dicts(session, "kulturpass_id", split_ids["kulturpass"])}
    aac_hathi_book_dicts = {("hathi:" + item["hathi_id"]): item for item in get_aac_hathi_book_dicts(session, "hathi_id", split_ids["hathi"])}
    aac_hathi_book_dicts2 = {("md5:" + cast(str, item["requested_value"])): item for item in get_aac_hathi_book_dicts(session, "md5", split_ids["md5"])}
    aac_huawen_library_book_dicts = {("huawen_library:" + item["huawen_library_id"]): item for item in get_aac_huawen_library_book_dicts(session, "huawen_library_id", split_ids["huawen_library"])}
    aac_ptpress_book_dicts = {("ptpress:" + item["ptpress_id"]): item for item in get_aac_ptpress_book_dicts(session, "ptpress_id", split_ids["ptpress"])}
    aac_sciencereading_book_dicts = {("sciencereading:" + item["sciencereading_id"]): item for item in get_aac_sciencereading_book_dicts(session, "sciencereading_id", split_ids["sciencereading"])}
    aac_shukui_book_dicts = {("shukui:" + item["shukui_id"]): item for item in get_aac_shukui_book_dicts(session, "shukui_id", split_ids["shukui"])}
    aac_sklib_book_dicts = {("sklib:" + item["sklib_id"]): item for item in get_aac_sklib_book_dicts(session, "sklib_id", split_ids["sklib"])}
    aac_twlibrary_book_dicts = {("twlibrary:" + item["twlibrary_id"]): item for item in get_aac_twlibrary_book_dicts(session, "twlibrary_id", split_ids["twlibrary"])}
    aac_wanfang_book_dicts = {("wanfang:" + item["wanfang_id"]): item for item in get_aac_wanfang_book_dicts(session, "wanfang_id", split_ids["wanfang"])}
    aac_zjjd_book_dicts = {("zjjd:" + item["zjjd_id"]): item for item in get_aac_zjjd_book_dicts(session, "zjjd_id", split_ids["zjjd"])}
    aac_motw_book_dicts = {("motw:" + item["motw_id"]): item for item in get_aac_motw_book_dicts(session, "motw_id", split_ids["motw"])}
    aac_zhizhen_book_dicts = {("duxiu_dxid:" + item["duxiu_dxid"]): item for item in get_aac_zhizhen_book_dicts(session, "duxiu_dxid", split_ids["duxiu_dxid"])}
    aac_oclc_library_book_dicts = {("oclc_library:" + item["oclc_library"]): item for item in get_aac_oclc_library_book_dicts(session, "oclc_library", split_ids["oclc_library"])}

    transitive_codes = collections.defaultdict[tuple[str, str], list[str]](list)

    # First pass, so we can fetch more dependencies.
    aarecords = []
    source_records_transitive_by_aarecord_id = {}
    source_records_first_pass_by_aarecord_id = {}
    source_records_primary_linked_meta_by_aarecord_id = {}
    for aarecord_id in aarecord_ids:
        aarecord_id_split = cast(tuple[str, str], tuple(aarecord_id.split(":", 1)))
        aarecord: Aarecord = {}
        aarecord["id"] = aarecord_id
        first_pass_source_records: list[SourceRecordWrapper] = []

        if source_record := lgrsnf_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "lgrsnf_book", "source_record": source_record, "source_why": "lgrsnf_book_dicts"})
        if source_record := lgrsfic_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "lgrsfic_book", "source_record": source_record, "source_why": "lgrsfic_book_dicts"})
        if source_record := lgli_file_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "lgli_file", "source_record": source_record, "source_why": "lgli_file_dicts"})

        if source_record := zlib_book_dicts1.get(aarecord_id):
            first_pass_source_records.append({"source_type": "zlib_book", "source_record": source_record, "source_why": "zlib_book_dicts1"})
        elif source_record := zlib_book_dicts2.get(aarecord_id):
            first_pass_source_records.append({"source_type": "zlib_book", "source_record": source_record, "source_why": "zlib_book_dicts2"})

        if source_record := aac_zlib3_book_dicts1.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_zlib3_book", "source_record": source_record, "source_why": "aac_zlib3_book_dicts1"})
        elif source_record := aac_zlib3_book_dicts2.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_zlib3_book", "source_record": source_record, "source_why": "aac_zlib3_book_dicts2"})

        if source_record := ia_record_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "ia_record", "source_record": source_record, "source_why": "ia_record_dicts"})
        elif source_record := ia_record_dicts2.get(aarecord_id):
            first_pass_source_records.append({"source_type": "ia_record", "source_record": source_record, "source_why": "ia_record_dicts2"})

        for source_record in list(isbndb_dicts.get(aarecord_id) or []):
            first_pass_source_records.append({"source_type": "isbndb", "source_record": source_record, "source_why": "isbndb_dicts"})
        for source_record in list(ol_book_dicts.get(aarecord_id) or []):
            first_pass_source_records.append({"source_type": "ol", "source_record": source_record, "source_why": "ol_book_dicts"})
        for source_record in list(scihub_doi_dicts.get(aarecord_id) or []):
            first_pass_source_records.append({"source_type": "scihub_doi", "source_record": source_record, "source_why": "scihub_doi_dicts"})
        for source_record in list(oclc_dicts.get(aarecord_id) or []):
            first_pass_source_records.append({"source_type": "oclc", "source_record": source_record, "source_why": "oclc_dicts"})

        if source_record := duxiu_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "duxiu", "source_record": source_record, "source_why": "duxiu_dicts"})
        elif source_record := duxiu_dicts2.get(aarecord_id):
            first_pass_source_records.append({"source_type": "duxiu", "source_record": source_record, "source_why": "duxiu_dicts2"})
        elif source_record := duxiu_dicts3.get(aarecord_id):
            first_pass_source_records.append({"source_type": "duxiu", "source_record": source_record, "source_why": "duxiu_dicts3"})
        elif source_record := duxiu_dicts4.get(aarecord_id):
            first_pass_source_records.append({"source_type": "duxiu", "source_record": source_record, "source_why": "duxiu_dicts4"})

        if source_record := aac_upload_md5_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_upload", "source_record": source_record, "source_why": "aac_upload_md5_dicts"})

        if source_record := aac_magzdb_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_magzdb", "source_record": source_record, "source_why": "aac_magzdb_book_dicts"})
        elif source_record := aac_magzdb_book_dicts2.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_magzdb", "source_record": source_record, "source_why": "aac_magzdb_book_dicts2"})

        if source_record := (aac_nexusstc_book_dicts.get(aarecord_id) or aac_nexusstc_book_dicts2.get(aarecord_id) or aac_nexusstc_book_dicts3.get(aarecord_id)):
            first_pass_source_records.append({"source_type": "aac_nexusstc", "source_record": source_record, "source_why": ""})
        for source_record in list(ol_book_dicts_primary_linked.get(aarecord_id_split) or []):
            first_pass_source_records.append({"source_type": "ol_book_dicts_primary_linked", "source_record": source_record, "source_why": ""})
        if source_record := aac_edsebk_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_edsebk", "source_record": source_record, "source_why": "aac_edsebk_book_dicts"})
        if source_record := aac_cerlalc_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_cerlalc", "source_record": source_record, "source_why": "aac_cerlalc_book_dicts"})
        if source_record := aac_czech_oo42hcks_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_czech_oo42hcks", "source_record": source_record, "source_why": "aac_czech_oo42hcks_book_dicts"})
        if source_record := aac_gbooks_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_gbooks", "source_record": source_record, "source_why": "aac_gbooks_book_dicts"})
        if source_record := aac_goodreads_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_goodreads", "source_record": source_record, "source_why": "aac_goodreads_book_dicts"})
        if source_record := aac_isbngrp_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_isbngrp", "source_record": source_record, "source_why": "aac_isbngrp_book_dicts"})
        if source_record := aac_libby_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_libby", "source_record": source_record, "source_why": "aac_libby_book_dicts"})
        if source_record := aac_rgb_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_rgb", "source_record": source_record, "source_why": "aac_rgb_book_dicts"})
        if source_record := aac_trantor_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_trantor", "source_record": source_record, "source_why": "aac_trantor_book_dicts"})
        if source_record := aac_airitibooks_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_airitibooks", "source_record": source_record, "source_why": "aac_airitibooks_book_dicts"})
        if source_record := aac_bloomsbury_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_bloomsbury", "source_record": source_record, "source_why": "aac_bloomsbury_book_dicts"})
        if source_record := aac_chinese_architecture_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_chinese_architecture", "source_record": source_record, "source_why": "aac_chinese_architecture_book_dicts"})
        if source_record := aac_hentai_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_hentai", "source_record": source_record, "source_why": "aac_hentai_book_dicts"})
        if source_record := aac_kulturpass_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_kulturpass", "source_record": source_record, "source_why": "aac_kulturpass_book_dicts"})

        if source_record := aac_hathi_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_hathi", "source_record": source_record, "source_why": "aac_hathi_book_dicts"})
        if source_record := aac_hathi_book_dicts2.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_hathi", "source_record": source_record, "source_why": "aac_hathi_book_dicts2"})

        if source_record := aac_huawen_library_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_huawen_library", "source_record": source_record, "source_why": "aac_huawen_library_book_dicts"})
        if source_record := aac_ptpress_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_ptpress", "source_record": source_record, "source_why": "aac_ptpress_book_dicts"})
        if source_record := aac_sciencereading_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_sciencereading", "source_record": source_record, "source_why": "aac_sciencereading_book_dicts"})
        if source_record := aac_shukui_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_shukui", "source_record": source_record, "source_why": "aac_shukui_book_dicts"})
        if source_record := aac_sklib_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_sklib", "source_record": source_record, "source_why": "aac_sklib_book_dicts"})
        if source_record := aac_twlibrary_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_twlibrary", "source_record": source_record, "source_why": "aac_twlibrary_book_dicts"})
        if source_record := aac_wanfang_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_wanfang", "source_record": source_record, "source_why": "aac_wanfang_book_dicts"})
        if source_record := aac_zjjd_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_zjjd", "source_record": source_record, "source_why": "aac_zjjd_book_dicts"})

        if source_record := aac_oclc_library_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_oclc_library", "source_record": source_record, "source_why": "aac_oclc_library_book_dicts"})

        if source_record := aac_motw_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_motw", "source_record": source_record, "source_why": "aac_motw_book_dicts"})

        if source_record := aac_zhizhen_book_dicts.get(aarecord_id):
            first_pass_source_records.append({"source_type": "aac_zhizhen", "source_record": source_record, "source_why": "aac_zhizhen_book_dicts"})

        aarecord["file_unified_data"] = allthethings.utils.make_file_unified_data()
        allthethings.utils.add_identifier_unified(aarecord["file_unified_data"], "aarecord_id", aarecord_id)
        # Duplicated below, with more fields
        first_pass_identifiers_unified, first_pass_debug_urls_by_identifiers_code_tuple = allthethings.utils.merge_unified_fields_with_provenance(
            [(source_record["source_record"]["debug_url"], source_record["source_record"]["file_unified_data"]["identifiers_unified"]) for source_record in first_pass_source_records]
        )
        debug_by_id[aarecord_id]["first_pass_debugs_url_by_identifiers_codes"] = {
            (":".join(code_tuple)): debug_urls for code_tuple, debug_urls in first_pass_debug_urls_by_identifiers_code_tuple.items()
        }
        # Classifications here purely for `first_pass_debugs_url_by_classifications_codes`, we won't use it otherwise yet.
        _first_pass_classifications_unified, first_pass_debug_urls_by_classifications_code_tuple = allthethings.utils.merge_unified_fields_with_provenance(
            [(source_record["source_record"]["debug_url"], source_record["source_record"]["file_unified_data"]["classifications_unified"]) for source_record in first_pass_source_records]
        )
        debug_by_id[aarecord_id]["first_pass_debugs_url_by_classifications_codes"] = {
            (":".join(code_tuple)): debug_urls for code_tuple, debug_urls in first_pass_debug_urls_by_classifications_code_tuple.items()
        }

        # TODO: This `if` is not necessary if we make sure that the fields of the primary records get priority.
        if allthethings.utils.get_aarecord_id_prefix_is_metadata(aarecord_id_split[0]):
            if aarecord_id_split[0] == "oclc":
                add_to_transitive_codes({"oclc_library": first_pass_identifiers_unified.get("oclc_library") or []}, aarecord_id, transitive_codes)
        else:
            add_to_transitive_codes(first_pass_identifiers_unified, aarecord_id, transitive_codes)
        source_records_transitive_by_aarecord_id[aarecord_id] = first_pass_source_records
        source_records_first_pass_by_aarecord_id[aarecord_id] = [source_record for source_record in first_pass_source_records if source_record["source_type"] != "ol_book_dicts_primary_linked"]
        source_records_primary_linked_meta_by_aarecord_id[aarecord_id] = [
            source_record for source_record in first_pass_source_records if source_record["source_type"] == "ol_book_dicts_primary_linked"
        ]
        aarecords.append(aarecord)

    # Split into two functions because of variable shadowing
    return get_aarecords_internal_mysql_finalize(
        session,
        transitive_codes,
        source_records_transitive_by_aarecord_id,
        source_records_first_pass_by_aarecord_id,
        source_records_primary_linked_meta_by_aarecord_id,
        aarecords,
        aarecord_ids,
        debug_by_id,
        include_aarecord_mysql_debug,
    )


def get_aarecords_internal_mysql_finalize(
    session: Session,
    transitive_codes: dict[tuple[str, str], list[str]],
    source_records_transitive_by_aarecord_id: dict[str, list[SourceRecordWrapper]],
    source_records_first_pass_by_aarecord_id: dict[str, list[SourceRecordWrapper]],
    source_records_primary_linked_meta_by_aarecord_id: dict[str, list[SourceRecordOl]],
    aarecords: list[Aarecord],
    aarecord_ids: list[str],
    debug_by_id: dict[str, dict[str, Any]],
    include_aarecord_mysql_debug: bool,
) -> list[Aarecord]:
    # Second-order transitive records "1.5-pass" (codes added by these records are added to `transitive_codes` for further transitivity)
    _1_5_pass_source_records_by_aarecord_id = collections.defaultdict(list)
    source_record: SourceRecordWrapper
    for airitibooks_book_dict in get_aac_airitibooks_book_dicts(session, "airitibooks_id", [code[1] for code in transitive_codes.keys() if code[0] == "airitibooks"]):
        for aarecord_id in transitive_codes[("airitibooks", airitibooks_book_dict["airitibooks_id"])]:
            if any(
                [
                    source_record["source_record"]["airitibooks_id"] == airitibooks_book_dict["airitibooks_id"]
                    for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                    if source_record["source_type"] == "aac_airitibooks"
                ]
            ):
                continue
            source_record = {
                "source_type": "aac_airitibooks",
                "source_record": airitibooks_book_dict,
                "source_why": f"get_aac_airitibooks_book_dicts('airitibooks_id') -- transitive_codes[{('airitibooks', airitibooks_book_dict['airitibooks_id'])}] -- from {' AND '.join(debug_by_id[aarecord_id]['first_pass_debugs_url_by_identifiers_codes'][':'.join(('airitibooks', airitibooks_book_dict['airitibooks_id']))])}",
            }
            source_records_transitive_by_aarecord_id[aarecord_id].append(source_record)
            _1_5_pass_source_records_by_aarecord_id[aarecord_id].append(source_record)

    for huawen_library_book_dict in get_aac_huawen_library_book_dicts(session, "huawen_library_id", [code[1] for code in transitive_codes.keys() if code[0] == "huawen_library"]):
        for aarecord_id in transitive_codes[("huawen_library", huawen_library_book_dict["huawen_library_id"])]:
            if any(
                [
                    source_record["source_record"]["huawen_library_id"] == huawen_library_book_dict["huawen_library_id"]
                    for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                    if source_record["source_type"] == "aac_huawen_library"
                ]
            ):
                continue
            source_record = {
                "source_type": "aac_huawen_library",
                "source_record": huawen_library_book_dict,
                "source_why": f"get_aac_huawen_library_book_dicts('huawen_library_id') -- transitive_codes[{('huawen_library', huawen_library_book_dict['huawen_library_id'])}] -- from {' AND '.join(debug_by_id[aarecord_id]['first_pass_debugs_url_by_identifiers_codes'][':'.join(('huawen_library', huawen_library_book_dict['huawen_library_id']))])}",
            }
            source_records_transitive_by_aarecord_id[aarecord_id].append(source_record)
            _1_5_pass_source_records_by_aarecord_id[aarecord_id].append(source_record)

    for sciencereading_book_dict in get_aac_sciencereading_book_dicts(session, "sciencereading_id", [code[1] for code in transitive_codes.keys() if code[0] == "sciencereading"]):
        for aarecord_id in transitive_codes[("sciencereading", sciencereading_book_dict["sciencereading_id"])]:
            if any(
                [
                    source_record["source_record"]["sciencereading_id"] == sciencereading_book_dict["sciencereading_id"]
                    for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                    if source_record["source_type"] == "aac_sciencereading"
                ]
            ):
                continue
            source_record = {
                "source_type": "aac_sciencereading",
                "source_record": sciencereading_book_dict,
                "source_why": f"get_aac_sciencereading_book_dicts('sciencereading_id') -- transitive_codes[{('sciencereading', sciencereading_book_dict['sciencereading_id'])}] -- from {' AND '.join(debug_by_id[aarecord_id]['first_pass_debugs_url_by_identifiers_codes'][':'.join(('sciencereading', sciencereading_book_dict['sciencereading_id']))])}",
            }
            source_records_transitive_by_aarecord_id[aarecord_id].append(source_record)
            _1_5_pass_source_records_by_aarecord_id[aarecord_id].append(source_record)

    for shukui_book_dict in get_aac_shukui_book_dicts(session, "shukui_id", [code[1] for code in transitive_codes.keys() if code[0] == "shukui"]):
        for aarecord_id in transitive_codes[("shukui", shukui_book_dict["shukui_id"])]:
            if any(
                [
                    source_record["source_record"]["shukui_id"] == shukui_book_dict["shukui_id"]
                    for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                    if source_record["source_type"] == "aac_shukui"
                ]
            ):
                continue
            source_record = {
                "source_type": "aac_shukui",
                "source_record": shukui_book_dict,
                "source_why": f"get_aac_shukui_book_dicts('shukui_id') -- transitive_codes[{('shukui', shukui_book_dict['shukui_id'])}] -- from {' AND '.join(debug_by_id[aarecord_id]['first_pass_debugs_url_by_identifiers_codes'][':'.join(('shukui', shukui_book_dict['shukui_id']))])}",
            }
            source_records_transitive_by_aarecord_id[aarecord_id].append(source_record)
            _1_5_pass_source_records_by_aarecord_id[aarecord_id].append(source_record)

    for twlibrary_book_dict in get_aac_twlibrary_book_dicts(session, "twlibrary_id", [code[1] for code in transitive_codes.keys() if code[0] == "twlibrary"]):
        for aarecord_id in transitive_codes[("twlibrary", twlibrary_book_dict["twlibrary_id"])]:
            if any(
                [
                    source_record["source_record"]["twlibrary_id"] == twlibrary_book_dict["twlibrary_id"]
                    for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                    if source_record["source_type"] == "aac_twlibrary"
                ]
            ):
                continue
            source_record = {
                "source_type": "aac_twlibrary",
                "source_record": twlibrary_book_dict,
                "source_why": f"get_aac_twlibrary_book_dicts('twlibrary_id') -- transitive_codes[{('twlibrary', twlibrary_book_dict['twlibrary_id'])}] -- from {' AND '.join(debug_by_id[aarecord_id]['first_pass_debugs_url_by_identifiers_codes'][':'.join(('twlibrary', twlibrary_book_dict['twlibrary_id']))])}",
            }
            source_records_transitive_by_aarecord_id[aarecord_id].append(source_record)
            _1_5_pass_source_records_by_aarecord_id[aarecord_id].append(source_record)

    for oclc_library_book_dict in get_aac_oclc_library_book_dicts(session, "oclc_library", [code[1] for code in transitive_codes.keys() if code[0] == "oclc_library"]):
        for aarecord_id in transitive_codes[("oclc_library", oclc_library_book_dict["oclc_library"])]:
            if any(
                [
                    source_record["source_record"]["oclc_library"] == oclc_library_book_dict["oclc_library"]
                    for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                    if source_record["source_type"] == "aac_oclc_library"
                ]
            ):
                continue
            source_record = {
                "source_type": "aac_oclc_library",
                "source_record": oclc_library_book_dict,
                "source_why": f"get_aac_oclc_library_book_dicts('oclc_library') -- transitive_codes[{('oclc_library', oclc_library_book_dict['oclc_library'])}] -- from {' AND '.join(debug_by_id[aarecord_id]['first_pass_debugs_url_by_identifiers_codes'][':'.join(('oclc_library', oclc_library_book_dict['oclc_library']))])}",
            }
            source_records_transitive_by_aarecord_id[aarecord_id].append(source_record)
            _1_5_pass_source_records_by_aarecord_id[aarecord_id].append(source_record)

    for hathi_book_dict in get_aac_hathi_book_dicts(session, "hathi_id", [code[1] for code in transitive_codes.keys() if code[0] == "hathi"]):
        for aarecord_id in transitive_codes[("hathi", hathi_book_dict["hathi_id"])]:
            if any(
                [
                    source_record["source_record"]["hathi_id"] == hathi_book_dict["hathi_id"]
                    for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                    if source_record["source_type"] == "aac_hathi"
                ]
            ):
                continue
            source_record = {
                "source_type": "aac_hathi",
                "source_record": hathi_book_dict,
                "source_why": f"get_aac_hathi_book_dicts('hathi_id') -- transitive_codes[{('hathi', hathi_book_dict['hathi_id'])}] -- from {' AND '.join(debug_by_id[aarecord_id]['first_pass_debugs_url_by_identifiers_codes'][':'.join(('hathi', hathi_book_dict['hathi_id']))])}",
            }
            source_records_transitive_by_aarecord_id[aarecord_id].append(source_record)
            _1_5_pass_source_records_by_aarecord_id[aarecord_id].append(source_record)

    for partial_code_full, chinese_architecture_book_dicts in get_transitive_lookup_dicts(
        session,
        "aarecords_codes_chinese_architecture_for_lookup",
        [(code[0], code[1][len("upload/") :]) for code in transitive_codes.keys() if code[0] in ["filepath"] and code[1].startswith("upload/chinese_architecture/")],
    ).items():
        code_full = (partial_code_full[0], f"upload/{partial_code_full[1]}")
        for aarecord_id in transitive_codes[code_full]:
            for chinese_architecture_book_dict in chinese_architecture_book_dicts:
                if any(
                    [
                        source_record["source_record"]["chinese_architecture_id"] == chinese_architecture_book_dict["chinese_architecture_id"]
                        for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                        if source_record["source_type"] == "aac_chinese_architecture"
                    ]
                ):
                    continue
                source_record = {
                    "source_type": "aac_chinese_architecture",
                    "source_record": chinese_architecture_book_dict,
                    "source_why": f"get_transitive_lookup_dicts('aarecords_codes_chinese_architecture_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(debug_by_id[aarecord_id]['first_pass_debugs_url_by_identifiers_codes'][':'.join(code_full)])}",
                }
                source_records_transitive_by_aarecord_id[aarecord_id].append(source_record)
                _1_5_pass_source_records_by_aarecord_id[aarecord_id].append(source_record)

    for partial_code_full, ptpress_book_dicts in get_transitive_lookup_dicts(
        session,
        "aarecords_codes_ptpress_for_lookup",
        [(code[0], code[1][len("upload/chinese_2025_10/") :]) for code in transitive_codes.keys() if code[0] in ["filepath"] and code[1].startswith("upload/chinese_2025_10/ptpress/")],
    ).items():
        code_full = (partial_code_full[0], f"upload/chinese_2025_10/{partial_code_full[1]}")
        for aarecord_id in transitive_codes[code_full]:
            for ptpress_book_dict in ptpress_book_dicts:
                if any(
                    [
                        source_record["source_record"]["ptpress_id"] == ptpress_book_dict["ptpress_id"]
                        for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                        if source_record["source_type"] == "aac_ptpress"
                    ]
                ):
                    continue
                source_record = {
                    "source_type": "aac_ptpress",
                    "source_record": ptpress_book_dict,
                    "source_why": f"get_transitive_lookup_dicts('aarecords_codes_ptpress_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(debug_by_id[aarecord_id]['first_pass_debugs_url_by_identifiers_codes'][':'.join(code_full)])}",
                }
                source_records_transitive_by_aarecord_id[aarecord_id].append(source_record)
                _1_5_pass_source_records_by_aarecord_id[aarecord_id].append(source_record)

    wanfang_partial_code_full_to_original_filepath = {
        (code[0], "wanfang/" + code[1].rsplit("/", 1)[-1].split(".", 1)[1]): code[1]
        for code in transitive_codes.keys()
        if code[0] in ["filepath"] and code[1].startswith("upload/duxiu_main2/万方新方志45616/")
    }
    for partial_code_full, wanfang_book_dicts in get_transitive_lookup_dicts(session, "aarecords_codes_wanfang_for_lookup", list(wanfang_partial_code_full_to_original_filepath.keys())).items():
        code_full = (partial_code_full[0], wanfang_partial_code_full_to_original_filepath[partial_code_full])
        for aarecord_id in transitive_codes[code_full]:
            for wanfang_book_dict in wanfang_book_dicts:
                if any(
                    [
                        source_record["source_record"]["wanfang_id"] == wanfang_book_dict["wanfang_id"]
                        for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                        if source_record["source_type"] == "aac_wanfang"
                    ]
                ):
                    continue
                source_record = {
                    "source_type": "aac_wanfang",
                    "source_record": wanfang_book_dict,
                    "source_why": f"get_transitive_lookup_dicts('aarecords_codes_wanfang_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(debug_by_id[aarecord_id]['first_pass_debugs_url_by_identifiers_codes'][':'.join(code_full)])}",
                }
                source_records_transitive_by_aarecord_id[aarecord_id].append(source_record)
                _1_5_pass_source_records_by_aarecord_id[aarecord_id].append(source_record)

    for partial_code_full, zjjd_book_dicts in get_transitive_lookup_dicts(
        session,
        "aarecords_codes_zjjd_for_lookup",
        [
            (code[0], code[1][len("upload/chinese_2025_10/") :].rsplit(".", 1)[0] + ".zjjd")
            for code in transitive_codes.keys()
            if code[0] in ["filepath"] and code[1].startswith("upload/chinese_2025_10/zjjd/")
        ],
    ).items():
        for code_full in [
            (partial_code_full[0], f"upload/chinese_2025_10/{partial_code_full[1].replace('.zjjd', '.pdf')}"),
            (partial_code_full[0], f"upload/chinese_2025_10/{partial_code_full[1].replace('.zjjd', '.epub')}"),
        ]:
            for aarecord_id in transitive_codes[code_full]:
                for zjjd_book_dict in zjjd_book_dicts:
                    if any(
                        [
                            source_record["source_record"]["zjjd_id"] == zjjd_book_dict["zjjd_id"]
                            for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                            if source_record["source_type"] == "aac_zjjd"
                        ]
                    ):
                        continue
                    source_record = {
                        "source_type": "aac_zjjd",
                        "source_record": zjjd_book_dict,
                        "source_why": f"get_transitive_lookup_dicts('aarecords_codes_zjjd_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(debug_by_id[aarecord_id]['first_pass_debugs_url_by_identifiers_codes'][':'.join(code_full)])}",
                    }
                    source_records_transitive_by_aarecord_id[aarecord_id].append(source_record)
                    _1_5_pass_source_records_by_aarecord_id[aarecord_id].append(source_record)

    for partial_code_full, motw_book_dicts in get_transitive_lookup_dicts(
        session,
        "aarecords_codes_motw_for_lookup",
        [(code[0], "motw/" + code[1][len("upload/motw_shc_2025_10/shc/") :]) for code in transitive_codes.keys() if code[0] in ["filepath"] and code[1].startswith("upload/motw_shc_2025_10/shc/")],
    ).items():
        code_full = (partial_code_full[0], f"upload/motw_shc_2025_10/shc/{partial_code_full[1][len('motw/'):]}")
        for aarecord_id in transitive_codes[code_full]:
            for motw_book_dict in motw_book_dicts:
                if any(
                    [
                        source_record["source_record"]["motw_id"] == motw_book_dict["motw_id"]
                        for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                        if source_record["source_type"] == "aac_motw"
                    ]
                ):
                    continue
                source_record = {
                    "source_type": "aac_motw",
                    "source_record": motw_book_dict,
                    "source_why": f"get_transitive_lookup_dicts('aarecords_codes_motw_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(debug_by_id[aarecord_id]['first_pass_debugs_url_by_identifiers_codes'][':'.join(code_full)])}",
                }
                source_records_transitive_by_aarecord_id[aarecord_id].append(source_record)
                _1_5_pass_source_records_by_aarecord_id[aarecord_id].append(source_record)

    for zhizhen_book_dict in get_aac_zhizhen_book_dicts(session, "duxiu_dxid", [code[1] for code in transitive_codes.keys() if code[0] == "duxiu_dxid"]):
        for aarecord_id in transitive_codes[("duxiu_dxid", zhizhen_book_dict["duxiu_dxid"])]:
            if any(
                [
                    source_record["source_record"]["duxiu_dxid"] == zhizhen_book_dict["duxiu_dxid"]
                    for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                    if source_record["source_type"] == "aac_zhizhen"
                ]
            ):
                continue
            source_record = {
                "source_type": "aac_zhizhen",
                "source_record": zhizhen_book_dict,
                "source_why": f"get_aac_zhizhen_book_dicts('duxiu_dxid') -- transitive_codes[{('duxiu_dxid', zhizhen_book_dict['duxiu_dxid'])}] -- from {' AND '.join(debug_by_id[aarecord_id]['first_pass_debugs_url_by_identifiers_codes'][':'.join(('duxiu_dxid', zhizhen_book_dict['duxiu_dxid']))])}",
            }
            source_records_transitive_by_aarecord_id[aarecord_id].append(source_record)
            _1_5_pass_source_records_by_aarecord_id[aarecord_id].append(source_record)
    for code_full, zhizhen_book_dicts_prefilter in get_transitive_lookup_dicts(
        session,
        "aarecords_codes_zhizhen_for_lookup",
        [code for code in transitive_codes.keys() if code[0] in ["duxiu_ssid", "isbn13", "doi"]],
    ).items():
        zhizhen_book_dicts = [zhizhen_book_dict for zhizhen_book_dict in zhizhen_book_dicts_prefilter if zhizhen_book_dict["file_unified_data"]["content_type_best"] != "other"]
        for aarecord_id in transitive_codes[code_full]:
            if len(zhizhen_book_dicts) > 4:
                print(f"WARNING: {len(zhizhen_book_dicts)=} > 4 for {aarecord_id=}")
            for zhizhen_book_dict in zhizhen_book_dicts[0:4]:  # This does happen quite a bit.. TODO: More investigation into these cases.
                if any(
                    [
                        source_record["source_record"]["duxiu_dxid"] == zhizhen_book_dict["duxiu_dxid"]
                        for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                        if source_record["source_type"] == "aac_zhizhen"
                    ]
                ):
                    continue
                source_record = {
                    "source_type": "aac_zhizhen",
                    "source_record": zhizhen_book_dict,
                    "source_why": f"get_transitive_lookup_dicts('aarecords_codes_zhizhen_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(debug_by_id[aarecord_id]['first_pass_debugs_url_by_identifiers_codes'][':'.join(code_full)])}",
                }
                source_records_transitive_by_aarecord_id[aarecord_id].append(source_record)
                _1_5_pass_source_records_by_aarecord_id[aarecord_id].append(source_record)

    # Add codes from second-order transitive records to `transitive_codes` and combine `first_and_1_5_pass_debugs_url_by_identifiers_codes` for debug purposes.
    first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id = {}
    for aarecord_id in aarecord_ids:
        _1_5_pass_identifiers_unified, _1_5_pass_debug_urls_by_identifiers_code_tuple = allthethings.utils.merge_unified_fields_with_provenance(
            [
                (source_record["source_record"]["debug_url"], source_record["source_record"]["file_unified_data"]["identifiers_unified"])
                for source_record in _1_5_pass_source_records_by_aarecord_id[aarecord_id]
            ]
        )
        add_to_transitive_codes(_1_5_pass_identifiers_unified, aarecord_id, transitive_codes)
        debug_by_id[aarecord_id]["1.5_pass_debugs_url_by_identifiers_codes"] = {(":".join(code_tuple)): debug_urls for code_tuple, debug_urls in _1_5_pass_debug_urls_by_identifiers_code_tuple.items()}
        first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id] = collections.defaultdict(list)
        for code_full, debug_urls in (debug_by_id[aarecord_id]["first_pass_debugs_url_by_identifiers_codes"] or {}).items():
            first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][code_full] += debug_urls
        for code_full, debug_urls in (debug_by_id[aarecord_id]["1.5_pass_debugs_url_by_identifiers_codes"] or {}).items():
            first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][code_full] += debug_urls

    # First-order transitive records (no additional transitivity for the added codes)
    for isbndb_dict in get_isbndb_dicts(session, "isbn13", [code[1] for code in transitive_codes.keys() if code[0] == "isbn13"]):
        for aarecord_id in transitive_codes[("isbn13", isbndb_dict["ean13"])]:
            if any(
                [source_record["source_record"]["ean13"] == isbndb_dict["ean13"] for source_record in source_records_transitive_by_aarecord_id[aarecord_id] if source_record["source_type"] == "isbndb"]
            ):
                continue
            source_records_transitive_by_aarecord_id[aarecord_id].append(
                {
                    "source_type": "isbndb",
                    "source_record": isbndb_dict,
                    "source_why": f"get_isbndb_dicts('isbn13') -- transitive_codes[{('isbn13', isbndb_dict['ean13'])}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(('isbn13', isbndb_dict['ean13']))])}",
                }
            )
    for ol_book_dict in get_ol_book_dicts(session, "ol_edition", [code[1] for code in transitive_codes.keys() if code[0] == "ol" and allthethings.utils.validate_ol_editions([code[1]])]):
        for aarecord_id in transitive_codes[("ol", ol_book_dict["ol_edition"])]:
            if any(
                [
                    source_record["source_record"]["ol_edition"] == ol_book_dict["ol_edition"]
                    for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                    if source_record["source_type"] == "ol"
                ]
            ):
                continue
            try:
                source_records_transitive_by_aarecord_id[aarecord_id].append(
                    {
                        "source_type": "ol",
                        "source_record": ol_book_dict,
                        "source_why": f"get_ol_book_dicts('ol_edition') -- transitive_codes[{('ol', ol_book_dict['ol_edition'])}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(('ol', ol_book_dict['ol_edition']))])}",
                    }
                )
            except Exception:
                # print(f"{aarecord_id=}\n\n{ol_book_dict=}\n\n{debug_by_id[aarecord_id]['first_pass_debugs_url_by_identifiers_codes']=':'.join(}\n\n{transitive_cod)es=}")
                raise
    for code_full, ol_book_dicts in get_transitive_lookup_dicts(session, "aarecords_codes_ol_for_lookup", [code for code in transitive_codes.keys() if code[0] in ["isbn13", "ocaid"]]).items():
        for aarecord_id in transitive_codes[code_full]:
            for ol_book_dict in ol_book_dicts[0:3]:  # Common enough to limit it.
                if any(
                    [
                        source_record["source_record"]["ol_edition"] == ol_book_dict["ol_edition"]
                        for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                        if source_record["source_type"] == "ol"
                    ]
                ):
                    continue
                source_records_transitive_by_aarecord_id[aarecord_id].append(
                    {
                        "source_type": "ol",
                        "source_record": ol_book_dict,
                        "source_why": f"get_transitive_lookup_dicts('aarecords_codes_ol_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(code_full)])}",
                    }
                )
    for oclc_dict in get_oclc_dicts(session, "oclc", [code[1] for code in transitive_codes.keys() if code[0] == "oclc"]):
        for aarecord_id in transitive_codes[("oclc", oclc_dict["oclc_id"])]:
            if any(
                [source_record["source_record"]["oclc_id"] == oclc_dict["oclc_id"] for source_record in source_records_transitive_by_aarecord_id[aarecord_id] if source_record["source_type"] == "oclc"]
            ):
                continue
            source_records_transitive_by_aarecord_id[aarecord_id].append(
                {
                    "source_type": "oclc",
                    "source_record": oclc_dict,
                    "source_why": f"get_oclc_dicts('oclc') -- transitive_codes[{('oclc', oclc_dict['oclc_id'])}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(('oclc', oclc_dict['oclc_id']))])}",
                }
            )
    for code_full, oclc_dicts in get_transitive_lookup_dicts(session, "aarecords_codes_oclc_for_lookup", [code for code in transitive_codes.keys() if code[0] in ["isbn13"]]).items():
        for aarecord_id in transitive_codes[code_full]:
            for oclc_dict in oclc_dicts[0:3]:  # It's very common for many OCLC records to match..
                if any(
                    [
                        source_record["source_record"]["oclc_id"] == oclc_dict["oclc_id"]
                        for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                        if source_record["source_type"] == "oclc"
                    ]
                ):
                    continue
                source_records_transitive_by_aarecord_id[aarecord_id].append(
                    {
                        "source_type": "oclc",
                        "source_record": oclc_dict,
                        "source_why": f"get_transitive_lookup_dicts('aarecords_codes_oclc_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(code_full)])}",
                    }
                )
    for code_full, edsebk_dicts in get_transitive_lookup_dicts(session, "aarecords_codes_edsebk_for_lookup", [code for code in transitive_codes.keys() if code[0] in ["isbn13"]]).items():
        for aarecord_id in transitive_codes[code_full]:
            if len(edsebk_dicts) > 10:
                print(f"WARNING: {len(edsebk_dicts)=} > 10 for {aarecord_id=}")
            for edsebk_dict in edsebk_dicts[0:3]:  # Just a precaution.
                if any(
                    [
                        source_record["source_record"]["edsebk_id"] == edsebk_dict["edsebk_id"]
                        for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                        if source_record["source_type"] == "aac_edsebk"
                    ]
                ):
                    continue
                source_records_transitive_by_aarecord_id[aarecord_id].append(
                    {
                        "source_type": "aac_edsebk",
                        "source_record": edsebk_dict,
                        "source_why": f"get_transitive_lookup_dicts('aarecords_codes_edsebk_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(code_full)])}",
                    }
                )
    for ia_record_dict in get_ia_record_dicts(session, "ia_id", [code[1] for code, aarecords in transitive_codes.items() if code[0] == "ocaid"]):
        for aarecord_id in transitive_codes[("ocaid", ia_record_dict["ia_id"])]:
            if any(
                [
                    ((source_record["source_record"]["ia_id"] == ia_record_dict["ia_id"]) or (source_record["source_record"]["aa_ia_file"] is not None))
                    for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                    if source_record["source_type"] in ["ia_record", "ia_records_meta_only"]
                ]
            ):
                continue
            source_record_doi: SourceRecordIaMetaOnly = {
                "source_type": "ia_records_meta_only",
                "source_record": ia_record_dict,
                "source_why": f"get_ia_record_dicts('ia_id') -- transitive_codes[{('ocaid', ia_record_dict['ia_id'])}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(('ocaid', ia_record_dict['ia_id']))])}",
            }
            source_records_transitive_by_aarecord_id[aarecord_id].append(source_record_doi)
    for scihub_doi_dict in get_scihub_doi_dicts(session, "doi", [code[1] for code in transitive_codes.keys() if code[0] == "doi"]):
        for aarecord_id in transitive_codes[("doi", scihub_doi_dict["doi"])]:
            if any(
                [
                    source_record["source_record"]["doi"] == scihub_doi_dict["doi"]
                    for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                    if source_record["source_type"] == "scihub_doi"
                ]
            ):
                continue
            new_source_record: SourceRecordScihubDoi = {
                "source_type": "scihub_doi",
                "source_record": scihub_doi_dict,
                "source_why": f"get_scihub_doi_dicts('doi') -- transitive_codes[{('doi', scihub_doi_dict['doi'])}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(('doi', scihub_doi_dict['doi']))])}",
            }
            source_records_transitive_by_aarecord_id[aarecord_id].append(new_source_record)
            # We consider Sci-Hub transitive connections to also be first-pass, for things like search_record_sources and filenames.
            source_records_first_pass_by_aarecord_id[aarecord_id].append(new_source_record)
    for duxiu_dict in get_duxiu_dicts(session, "duxiu_ssid", [code[1] for code in transitive_codes.keys() if code[0] == "duxiu_ssid"], include_deep_transitive_md5s_size_path=False):
        for aarecord_id in transitive_codes[("duxiu_ssid", duxiu_dict["duxiu_ssid"])]:
            if any(
                [
                    duxiu_dict["duxiu_ssid"] == duxiu_ssid
                    for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                    if source_record["source_type"] in ["duxiu", "duxius_nontransitive_meta_only"]
                    for duxiu_ssid in (source_record["source_record"]["file_unified_data"]["identifiers_unified"].get("duxiu_ssid") or [])
                ]
            ):
                continue
            source_records_transitive_by_aarecord_id[aarecord_id].append(
                {
                    "source_type": "duxius_nontransitive_meta_only",
                    "source_record": duxiu_dict,
                    "source_why": f"get_duxiu_dicts('duxiu_ssid') -- transitive_codes[{('duxiu_ssid', duxiu_dict['duxiu_ssid'])}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(('duxiu_ssid', duxiu_dict['duxiu_ssid']))])}",
                }
            )
    for duxiu_dict in get_duxiu_dicts(session, "cadal_ssno", [code[1] for code in transitive_codes.keys() if code[0] == "cadal_ssno"], include_deep_transitive_md5s_size_path=False):
        for aarecord_id in transitive_codes[("cadal_ssno", duxiu_dict["cadal_ssno"])]:
            if any(
                [
                    duxiu_dict["cadal_ssno"] == cadal_ssno
                    for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                    if source_record["source_type"] in ["duxiu", "duxius_nontransitive_meta_only"]
                    for cadal_ssno in (source_record["source_record"]["file_unified_data"]["identifiers_unified"].get("cadal_ssno") or [])
                ]
            ):
                continue
            source_records_transitive_by_aarecord_id[aarecord_id].append(
                {
                    "source_type": "duxius_nontransitive_meta_only",
                    "source_record": duxiu_dict,
                    "source_why": f"get_duxiu_dicts('cadal_ssno') -- transitive_codes[{('cadal_ssno', duxiu_dict['cadal_ssno'])}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(('cadal_ssno', duxiu_dict['cadal_ssno']))])}",
                }
            )
    for code_full, duxiu_dicts in get_transitive_lookup_dicts(session, "aarecords_codes_duxiu_ssid_for_lookup", [code for code in transitive_codes.keys() if code[0] in ["isbn13"]]).items():
        for aarecord_id in transitive_codes[code_full]:
            # if len(duxiu_dicts) > 10:
            #     sample_duxiu_dicts = [{'requested_key': duxiu_dict['requested_key'], 'requested_value': duxiu_dict['requested_value']} for duxiu_dict in duxiu_dicts]
            #     print(f"WARNING aarecords_codes_duxiu_ssid_for_lookup: {len(duxiu_dicts)=} > 10 for {aarecord_id=} {code_full=} {sample_duxiu_dicts[0:15]=}")
            for duxiu_book_dict in duxiu_dicts[0:3]:  # Common enough to limit it.
                source_records_transitive_by_aarecord_id[aarecord_id].append(
                    {
                        "source_type": "duxiu",
                        "source_record": duxiu_book_dict,
                        "source_why": f"get_transitive_lookup_dicts('aarecords_codes_duxiu_ssid_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(code_full)])}",
                    }
                )
    for code_full, duxiu_dicts in get_transitive_lookup_dicts(session, "aarecords_codes_cadal_ssno_for_lookup", [code for code in transitive_codes.keys() if code[0] in ["isbn13"]]).items():
        for aarecord_id in transitive_codes[code_full]:
            # if len(duxiu_dicts) > 10:
            #     sample_duxiu_dicts = [{'requested_key': duxiu_dict['requested_key'], 'requested_value': duxiu_dict['requested_value']} for duxiu_dict in duxiu_dicts]
            #     print(f"WARNING aarecords_codes_cadal_ssno_for_lookup: {len(duxiu_dicts)=} > 10 for {aarecord_id=} {code_full=} {sample_duxiu_dicts[0:15]=}")
            for duxiu_book_dict in duxiu_dicts[0:3]:  # Common enough to limit it.
                source_records_transitive_by_aarecord_id[aarecord_id].append(
                    {
                        "source_type": "duxiu",
                        "source_record": duxiu_book_dict,
                        "source_why": f"get_transitive_lookup_dicts('aarecords_codes_cadal_ssno_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(code_full)])}",
                    }
                )
    for code_full, trantor_book_dicts in get_transitive_lookup_dicts(session, "aarecords_codes_trantor_for_lookup", [code for code in transitive_codes.keys() if code[0] in ["sha256"]]).items():
        for aarecord_id in transitive_codes[code_full]:
            if len(trantor_book_dicts) > 10:
                print(f"WARNING: {len(trantor_book_dicts)=} > 10 for {aarecord_id=}")
            for trantor_book_dict in trantor_book_dicts[0:3]:  # Just a precaution.
                if any(
                    [
                        source_record["source_record"]["trantor_id"] == trantor_book_dict["trantor_id"]
                        for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                        if source_record["source_type"] == "aac_trantor"
                    ]
                ):
                    continue
                source_records_transitive_by_aarecord_id[aarecord_id].append(
                    {
                        "source_type": "aac_trantor",
                        "source_record": trantor_book_dict,
                        "source_why": f"get_transitive_lookup_dicts('aarecords_codes_trantor_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(code_full)])}",
                    }
                )
    for code_full, gbooks_book_dicts in get_transitive_lookup_dicts(session, "aarecords_codes_gbooks_for_lookup", [code for code in transitive_codes.keys() if code[0] in ["isbn13", "oclc"]]).items():
        for aarecord_id in transitive_codes[code_full]:
            for gbooks_book_dict in gbooks_book_dicts[0:3]:  # It's quite common for many gbooks to match (due to OCLC records scrapes maybe?)
                if any(
                    [
                        source_record["source_record"]["gbooks_id"] == gbooks_book_dict["gbooks_id"]
                        for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                        if source_record["source_type"] == "aac_gbooks"
                    ]
                ):
                    continue
                source_records_transitive_by_aarecord_id[aarecord_id].append(
                    {
                        "source_type": "aac_gbooks",
                        "source_record": gbooks_book_dict,
                        "source_why": f"get_transitive_lookup_dicts('aarecords_codes_gbooks_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(code_full)])}",
                    }
                )
    for code_full, goodreads_book_dicts in get_transitive_lookup_dicts(session, "aarecords_codes_goodreads_for_lookup", [code for code in transitive_codes.keys() if code[0] in ["isbn13"]]).items():
        for aarecord_id in transitive_codes[code_full]:
            for goodreads_book_dict in goodreads_book_dicts[0:3]:  # Common enough to limit it.
                if any(
                    [
                        source_record["source_record"]["goodreads_id"] == goodreads_book_dict["goodreads_id"]
                        for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                        if source_record["source_type"] == "aac_goodreads"
                    ]
                ):
                    continue
                source_records_transitive_by_aarecord_id[aarecord_id].append(
                    {
                        "source_type": "aac_goodreads",
                        "source_record": goodreads_book_dict,
                        "source_why": f"get_transitive_lookup_dicts('aarecords_codes_goodreads_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(code_full)])}",
                    }
                )
    for code_full, libby_book_dicts in get_transitive_lookup_dicts(session, "aarecords_codes_libby_for_lookup", [code for code in transitive_codes.keys() if code[0] in ["isbn13"]]).items():
        for aarecord_id in transitive_codes[code_full]:
            for libby_book_dict in libby_book_dicts[0:3]:  # Common enough to limit it.
                if any(
                    [
                        source_record["source_record"]["libby_id"] == libby_book_dict["libby_id"]
                        for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                        if source_record["source_type"] == "aac_libby"
                    ]
                ):
                    continue
                source_records_transitive_by_aarecord_id[aarecord_id].append(
                    {
                        "source_type": "aac_libby",
                        "source_record": libby_book_dict,
                        "source_why": f"get_transitive_lookup_dicts('aarecords_codes_libby_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(code_full)])}",
                    }
                )
    for code_full, czech_oo42hcks_book_dicts in get_transitive_lookup_dicts(
        session, "aarecords_codes_czech_oo42hcks_for_lookup", [code for code in transitive_codes.keys() if code[0] in ["czech_oo42hcks_filename"]]
    ).items():
        for aarecord_id in transitive_codes[code_full]:
            if len(czech_oo42hcks_book_dicts) > 10:
                print(f"WARNING: {len(czech_oo42hcks_book_dicts)=} > 10 for {aarecord_id=}")
            for czech_oo42hcks_book_dict in czech_oo42hcks_book_dicts[0:3]:  # Just a precaution.
                if any(
                    [
                        source_record["source_record"]["czech_oo42hcks_id"] == czech_oo42hcks_book_dict["czech_oo42hcks_id"]
                        for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                        if source_record["source_type"] == "aac_czech_oo42hcks"
                    ]
                ):
                    continue
                source_records_transitive_by_aarecord_id[aarecord_id].append(
                    {
                        "source_type": "aac_czech_oo42hcks",
                        "source_record": czech_oo42hcks_book_dict,
                        "source_why": f"get_transitive_lookup_dicts('aarecords_codes_czech_oo42hcks_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(code_full)])}",
                    }
                )
    for code_full, cerlalc_book_dicts in get_transitive_lookup_dicts(session, "aarecords_codes_cerlalc_for_lookup", [code for code in transitive_codes.keys() if code[0] in ["isbn13"]]).items():
        for aarecord_id in transitive_codes[code_full]:
            if len(cerlalc_book_dicts) > 10:
                print(f"WARNING: {len(cerlalc_book_dicts)=} > 10 for {aarecord_id=}")
            for cerlalc_book_dict in cerlalc_book_dicts[0:3]:  # Just a precaution.
                if any(
                    [
                        source_record["source_record"]["cerlalc_id"] == cerlalc_book_dict["cerlalc_id"]
                        for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                        if source_record["source_type"] == "aac_cerlalc"
                    ]
                ):
                    continue
                source_records_transitive_by_aarecord_id[aarecord_id].append(
                    {
                        "source_type": "aac_cerlalc",
                        "source_record": cerlalc_book_dict,
                        "source_why": f"get_transitive_lookup_dicts('aarecords_codes_cerlalc_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(code_full)])}",
                    }
                )
    for code_full, isbngrp_book_dicts in get_transitive_lookup_dicts(session, "aarecords_codes_isbngrp_for_lookup", [code for code in transitive_codes.keys() if code[0] in ["isbn13"]]).items():
        for aarecord_id in transitive_codes[code_full]:
            for isbngrp_book_dict in isbngrp_book_dicts[0:3]:  # Limit to 3 because there are some prefixes (like 978000) which have a crazy number of publishers.
                if any(
                    [
                        source_record["source_record"]["isbngrp_id"] == isbngrp_book_dict["isbngrp_id"]
                        for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                        if source_record["source_type"] == "aac_isbngrp"
                    ]
                ):
                    continue
                source_records_transitive_by_aarecord_id[aarecord_id].append(
                    {
                        "source_type": "aac_isbngrp",
                        "source_record": isbngrp_book_dict,
                        "source_why": f"get_transitive_lookup_dicts('aarecords_codes_isbngrp_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(code_full)])}",
                    }
                )
    for code_full, rgb_book_dicts in get_transitive_lookup_dicts(session, "aarecords_codes_rgb_for_lookup", [code for code in transitive_codes.keys() if code[0] in ["isbn13"]]).items():
        for aarecord_id in transitive_codes[code_full]:
            for rgb_book_dict in rgb_book_dicts[0:3]:  # Common enough to limit it.
                if any(
                    [
                        source_record["source_record"]["rgb_id"] == rgb_book_dict["rgb_id"]
                        for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                        if source_record["source_type"] == "aac_rgb"
                    ]
                ):
                    continue
                source_records_transitive_by_aarecord_id[aarecord_id].append(
                    {
                        "source_type": "aac_rgb",
                        "source_record": rgb_book_dict,
                        "source_why": f"get_transitive_lookup_dicts('aarecords_codes_rgb_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(code_full)])}",
                    }
                )
    md5s_with_hentai_filepath = [
        aarecord_id[len("md5:") :]
        for code, aarecord_ids in transitive_codes.items()
        if (code[0] == "filepath" and code[1].startswith("upload/hentai/"))
        for aarecord_id in aarecord_ids
        if aarecord_id.startswith("md5")
    ]
    for hentai_book_dict in get_aac_hentai_book_dicts(session, "hentai_id", md5s_with_hentai_filepath):
        md5 = hentai_book_dict["hentai_id"]
        aarecord_id = f"md5:{md5}"
        if any(
            [
                source_record["source_record"]["hentai_id"] == ia_record_dict["hentai_id"]
                for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                if source_record["source_type"] == "aac_hentai"
            ]
        ):
            continue
        source_records_transitive_by_aarecord_id[aarecord_id].append({"source_type": "aac_hentai", "source_record": hentai_book_dict, "source_why": f"get_aac_hentai_book_dicts('md5') -- {md5}"})
    for code_full, bloomsbury_book_dicts in get_transitive_lookup_dicts(session, "aarecords_codes_bloomsbury_for_lookup", [code for code in transitive_codes.keys() if code[0] in ["isbn13"]]).items():
        for aarecord_id in transitive_codes[code_full]:
            if len(bloomsbury_book_dicts) > 10:
                print(f"WARNING: {len(bloomsbury_book_dicts)=} > 10 for {aarecord_id=}")
            for bloomsbury_book_dict in bloomsbury_book_dicts[0:3]:  # Just a precaution.
                if any(
                    [
                        source_record["source_record"]["bloomsbury_id"] == bloomsbury_book_dict["bloomsbury_id"]
                        for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                        if source_record["source_type"] == "aac_bloomsbury"
                    ]
                ):
                    continue
                source_records_transitive_by_aarecord_id[aarecord_id].append(
                    {
                        "source_type": "aac_bloomsbury",
                        "source_record": bloomsbury_book_dict,
                        "source_why": f"get_transitive_lookup_dicts('aarecords_codes_bloomsbury_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(code_full)])}",
                    }
                )
    for code_full, kulturpass_book_dicts in get_transitive_lookup_dicts(session, "aarecords_codes_kulturpass_for_lookup", [code for code in transitive_codes.keys() if code[0] in ["isbn13"]]).items():
        for aarecord_id in transitive_codes[code_full]:
            if len(kulturpass_book_dicts) > 10:
                print(f"WARNING: {len(kulturpass_book_dicts)=} > 10 for {aarecord_id=}")
            for kulturpass_book_dict in kulturpass_book_dicts[0:3]:  # Just a precaution.
                if any(
                    [
                        source_record["source_record"]["kulturpass_id"] == kulturpass_book_dict["kulturpass_id"]
                        for source_record in source_records_transitive_by_aarecord_id[aarecord_id]
                        if source_record["source_type"] == "aac_kulturpass"
                    ]
                ):
                    continue
                source_records_transitive_by_aarecord_id[aarecord_id].append(
                    {
                        "source_type": "aac_kulturpass",
                        "source_record": kulturpass_book_dict,
                        "source_why": f"get_transitive_lookup_dicts('aarecords_codes_kulturpass_for_lookup') -- transitive_codes[{code_full}] -- from {' AND '.join(first_and_1_5_pass_debugs_url_by_identifiers_codes_by_aarecord_id[aarecord_id][':'.join(code_full)])}",
                    }
                )

    # Second pass
    for aarecord in aarecords:
        aarecord_id = aarecord["id"]
        aarecord_id_split = cast(tuple[str, str], tuple(aarecord_id.split(":", 1)))
        source_records_transitive = source_records_transitive_by_aarecord_id[aarecord_id]
        # source_records_transitive_by_type = allthethings.utils.groupby(source_records_transitive, "source_type", "source_record")
        source_records_first_pass = source_records_first_pass_by_aarecord_id[aarecord_id]
        source_records_first_pass_by_type = allthethings.utils.groupby(source_records_first_pass, "source_type", "source_record")
        source_records_primary_linked_meta = source_records_primary_linked_meta_by_aarecord_id[aarecord_id]
        # source_records_primary_linked_meta_by_type = allthethings.utils.groupby(source_records_primary_linked_meta, "source_type", "source_record")
        source_records_primary_linked_meta_and_first_pass = source_records_primary_linked_meta + source_records_first_pass
        source_records_primary_linked_meta_and_first_pass_by_type = allthethings.utils.groupby(source_records_primary_linked_meta_and_first_pass, "source_type", "source_record")
        if len(source_records_primary_linked_meta) > 0:
            source_records_presented_metadata = source_records_primary_linked_meta
            source_records_presented_metadata_and_first_pass = source_records_primary_linked_meta + source_records_first_pass
        else:
            source_records_presented_metadata = source_records_transitive
            source_records_presented_metadata_and_first_pass = source_records_transitive
        source_records_presented_metadata_by_type = allthethings.utils.groupby(source_records_presented_metadata, "source_type", "source_record")
        # source_records_presented_metadata_and_first_pass_by_type = allthethings.utils.groupby(source_records_presented_metadata_and_first_pass, "source_type", "source_record")

        aarecord["file_unified_data"]["ipfs_infos"] = [ipfs_info for source_record in source_records_first_pass for ipfs_info in source_record["source_record"]["file_unified_data"]["ipfs_infos"]]
        for ipfs_info in aarecord["file_unified_data"]["ipfs_infos"]:
            allthethings.utils.add_identifier_unified(aarecord["file_unified_data"], "ipfs_cid", ipfs_info["ipfs_cid"])

        # Select the cover_url_normalized in order of what is likely to be the best one.
        aarecord["file_unified_data"]["cover_url_best"], aarecord["file_unified_data"]["cover_url_additional"], debug_by_id[aarecord_id]["cover_url_provenance"] = merge_file_unified_data_strings(
            source_records_presented_metadata_by_type,
            [
                [("ol_book_dicts_primary_linked", "cover_url_best")],
                [("ia_record", "cover_url_best")],
                [("ia_records_meta_only", "cover_url_best")],
                [("lgrsnf_book", "cover_url_best")],
                [("lgrsfic_book", "cover_url_best")],
                [("lgli_file", "cover_url_best")],
                [("ol", "cover_url_best")],
                [("aac_zlib3_book", "cover_url_best")],
                [("isbndb", "cover_url_best")],
                [("libby", "cover_url_best")],
                [("aac_hathi", "cover_url_best")],
                [(UNIFIED_DATA_MERGE_ALL, "cover_url_best")],
                [(UNIFIED_DATA_MERGE_ALL, "cover_url_additional")],
            ],
        )

        extension_multiple = [(source_record["source_record"]["file_unified_data"]["extension_best"].lower()) for source_record in source_records_first_pass]
        extension_multiple += ["pdf"] if aarecord_id_split[0] == "doi" else []
        aarecord["file_unified_data"]["extension_best"] = max(extension_multiple + [""], key=len)
        for preferred_extension in ["epub", "pdf"]:
            if preferred_extension in extension_multiple:
                aarecord["file_unified_data"]["extension_best"] = preferred_extension
                break
        aarecord["file_unified_data"]["extension_additional"] = [s for s in dict.fromkeys([e for e in extension_multiple if e]) if s != aarecord["file_unified_data"]["extension_best"]]

        filesize_multiple = [(source_record["source_record"]["file_unified_data"]["filesize_best"]) for source_record in source_records_first_pass]
        aarecord["file_unified_data"]["filesize_best"] = max(filesize_multiple + [0])
        if aarecord["file_unified_data"]["filesize_best"] == 0:
            aarecord["file_unified_data"]["filesize_best"] = max(filesize_multiple + [0])
        filesize_multiple += [filesize for source_record in source_records_first_pass for filesize in (source_record["source_record"]["file_unified_data"]["filesize_additional"])]
        if aarecord["file_unified_data"]["filesize_best"] == 0:
            aarecord["file_unified_data"]["filesize_best"] = max(filesize_multiple + [0])
        aarecord["file_unified_data"]["filesize_additional"] = [s for s in dict.fromkeys(filter(lambda fz: fz > 0, filesize_multiple)) if s != aarecord["file_unified_data"]["filesize_best"]]
        for filesize in filesize_multiple:
            if filesize != 0:
                allthethings.utils.add_classification_unified(aarecord["file_unified_data"], "filesize_bytes", filesize)

        aarecord["file_unified_data"]["title_best"], aarecord["file_unified_data"]["title_additional"], debug_by_id[aarecord_id]["title_provenance"] = merge_file_unified_data_strings(
            source_records_presented_metadata_by_type,
            [
                [("ol_book_dicts_primary_linked", "title_best")],
                [(["lgrsnf_book", "lgrsfic_book", "lgli_file", "aac_zlib3_book", "aac_magzdb", "aac_nexusstc", "aac_hathi"], "title_best")],
                [(["duxiu", "aac_edsebk"], "title_best")],
                [(UNIFIED_DATA_MERGE_EXCEPT(["aac_upload", "ia_record", "aac_isbngrp", "aac_oclc_library"]), "title_best")],
                [(UNIFIED_DATA_MERGE_EXCEPT(["aac_upload", "ia_record", "aac_isbngrp", "aac_oclc_library"]), "title_additional")],
                [(UNIFIED_DATA_MERGE_ALL if aarecord_id_split[0] == "oclc_library" else UNIFIED_DATA_MERGE_EXCEPT(["aac_oclc_library"]), "title_best")],
                [(UNIFIED_DATA_MERGE_EXCEPT(["aac_oclc_library"]), "title_additional")],
            ],
        )
        aarecord["file_unified_data"]["author_best"], aarecord["file_unified_data"]["author_additional"], debug_by_id[aarecord_id]["author_provenance"] = merge_file_unified_data_strings(
            source_records_presented_metadata_by_type,
            [
                [("ol_book_dicts_primary_linked", "author_best")],
                [(["lgrsnf_book", "lgrsfic_book", "lgli_file", "aac_zlib3_book", "aac_magzdb", "aac_nexusstc", "aac_hathi"], "author_best")],
                [(["duxiu", "aac_edsebk"], "author_best")],
                [(UNIFIED_DATA_MERGE_EXCEPT(["aac_upload", "ia_record", "aac_isbngrp"]), "author_best")],
                [(UNIFIED_DATA_MERGE_EXCEPT(["aac_upload", "ia_record", "aac_isbngrp"]), "author_additional")],
                [(UNIFIED_DATA_MERGE_ALL, "author_best")],
                [(UNIFIED_DATA_MERGE_ALL, "author_additional")],
            ],
        )
        aarecord["file_unified_data"]["publisher_best"], aarecord["file_unified_data"]["publisher_additional"], debug_by_id[aarecord_id]["publisher_provenance"] = merge_file_unified_data_strings(
            source_records_presented_metadata_by_type,
            [
                [("ol_book_dicts_primary_linked", "publisher_best")],
                [(["lgrsnf_book", "lgrsfic_book", "lgli_file", "aac_zlib3_book", "aac_magzdb", "aac_nexusstc", "aac_hathi"], "publisher_best")],
                [(["duxiu", "aac_edsebk"], "publisher_best")],
                [(UNIFIED_DATA_MERGE_EXCEPT(["aac_upload", "ia_record", "aac_isbngrp"]), "publisher_best")],
                [(UNIFIED_DATA_MERGE_EXCEPT(["aac_upload", "ia_record", "aac_isbngrp"]), "publisher_additional")],
                [(UNIFIED_DATA_MERGE_ALL, "publisher_best")],
                [(UNIFIED_DATA_MERGE_ALL, "publisher_additional")],
            ],
        )
        aarecord["file_unified_data"]["edition_varia_best"], aarecord["file_unified_data"]["edition_varia_additional"], debug_by_id[aarecord_id]["edition_varia_provenance"] = (
            merge_file_unified_data_strings(
                source_records_presented_metadata_by_type,
                [
                    [("ol_book_dicts_primary_linked", "edition_varia_best")],
                    [(["lgrsnf_book", "lgrsfic_book", "lgli_file", "aac_zlib3_book", "aac_magzdb", "aac_nexusstc", "aac_hathi"], "edition_varia_best")],
                    [(["duxiu", "aac_edsebk"], "edition_varia_best")],
                    [(UNIFIED_DATA_MERGE_EXCEPT(["aac_upload", "ia_record", "aac_isbngrp"]), "edition_varia_best")],
                    [(UNIFIED_DATA_MERGE_EXCEPT(["aac_upload", "ia_record", "aac_isbngrp"]), "edition_varia_additional")],
                    [(UNIFIED_DATA_MERGE_ALL, "edition_varia_best")],
                    [(UNIFIED_DATA_MERGE_ALL, "edition_varia_additional")],
                ],
            )
        )

        year_best, year_additional, _year_provenance = merge_file_unified_data_strings(
            source_records_presented_metadata_by_type,
            [
                [("ol_book_dicts_primary_linked", "year_best")],
                [(["lgrsnf_book", "lgrsfic_book", "lgli_file", "aac_zlib3_book", "aac_magzdb", "aac_nexusstc", "aac_hathi"], "year_best")],
                [(["duxiu", "aac_edsebk"], "year_best")],
                [(UNIFIED_DATA_MERGE_EXCEPT(["aac_upload", "ia_record", "aac_isbngrp"]), "year_best")],
                [(UNIFIED_DATA_MERGE_EXCEPT(["aac_upload", "ia_record", "aac_isbngrp"]), "year_additional")],
                [(UNIFIED_DATA_MERGE_ALL, "year_best")],
                [(UNIFIED_DATA_MERGE_ALL, "year_additional")],
            ],
        )
        # Filter out years in for which we surely don't have books (famous last words..)
        year_multiple = [year for year in ([year_best] + year_additional) if allthethings.utils.validate_year(year)]
        if len(year_multiple) == 0:
            potential_years = [re.search(r"(\d\d\d\d)", year) for year in ([year_best] + year_additional)]
            year_multiple = [match[0] for match in potential_years if match is not None and allthethings.utils.validate_year(match[0]) and match[0]]
        aarecord["file_unified_data"]["year_best"] = next(iter(year_multiple), "")
        for year in year_multiple:
            # If a year appears in edition_varia_best, then use that, for consistency.
            if (year != "") and (year in aarecord["file_unified_data"]["edition_varia_best"]):
                aarecord["file_unified_data"]["year_best"] = year
                break
        aarecord["file_unified_data"]["year_additional"] = [s for s in year_multiple if s != aarecord["file_unified_data"]["year_best"]]

        for year in year_multiple:
            allthethings.utils.add_classification_unified(aarecord["file_unified_data"], "year", year)

        # Don't deduplicate these beyond just basic deduplication, since there might be duplicate information but presented in very different ways (e.g. raw MARC).
        aarecord["file_unified_data"]["comments_multiple"] = list(
            dict.fromkeys(
                [
                    comment
                    for source_record in (source_records_presented_metadata + source_records_first_pass)
                    if (source_record["source_type"] != "aac_oclc_library" or aarecord_id_split[0] == "oclc_library")
                    for comment in source_record["source_record"]["file_unified_data"]["comments_multiple"]
                ]
            )
        )

        # Make ia_record's description a very last resort here, since it's usually not very good.
        aarecord["file_unified_data"]["stripped_description_best"], aarecord["file_unified_data"]["stripped_description_additional"], debug_by_id[aarecord_id]["stripped_description_provenance"] = (
            merge_file_unified_data_strings(
                source_records_presented_metadata_by_type,
                [
                    [("ol_book_dicts_primary_linked", "stripped_description_best")],
                    [(["lgrsnf_book", "lgrsfic_book", "lgli_file", "aac_zlib3_book", "aac_magzdb", "aac_nexusstc", "aac_hathi"], "stripped_description_best")],
                    [(["duxiu", "aac_edsebk"], "stripped_description_best")],
                    [(UNIFIED_DATA_MERGE_EXCEPT(["aac_upload", "ia_record", "aac_isbngrp"]), "stripped_description_best")],
                    [(UNIFIED_DATA_MERGE_EXCEPT(["aac_upload", "ia_record", "aac_isbngrp"]), "stripped_description_additional")],
                    [(UNIFIED_DATA_MERGE_ALL, "stripped_description_best"), (UNIFIED_DATA_MERGE_ALL, "stripped_description_additional")],
                ],
            )
        )

        all_langcodes_most_common_codes = []
        all_langcodes_counter = collections.Counter(
            [langcode for source_record in source_records_presented_metadata for langcode in source_record["source_record"]["file_unified_data"]["language_codes"]]
        )
        if all_langcodes_counter.total() > 0:
            all_langcodes_most_common_count = all_langcodes_counter.most_common(1)[0][1]
            all_langcodes_most_common_codes = [langcode_count[0] for langcode_count in all_langcodes_counter.most_common() if langcode_count[1] == all_langcodes_most_common_count]
        # Bump most common langcodes to the front. We use the fact that combine_bcp47_lang_codes is stable (preserves order).
        aarecord["file_unified_data"]["most_likely_language_codes"] = aarecord["file_unified_data"]["language_codes"] = combine_bcp47_lang_codes(
            [
                all_langcodes_most_common_codes,
                *[source_record["source_record"]["file_unified_data"]["language_codes"] for source_record in source_records_primary_linked_meta_and_first_pass],
            ]
        )
        if len(aarecord["file_unified_data"]["most_likely_language_codes"]) == 0:
            # For the case where there is no primary linked meta, and first pass has no lang codes -- then we use transitive records.
            aarecord["file_unified_data"]["most_likely_language_codes"] = aarecord["file_unified_data"]["language_codes"] = combine_bcp47_lang_codes(
                [source_record["source_record"]["file_unified_data"]["language_codes"] for source_record in source_records_presented_metadata]
            )
        if len(aarecord["file_unified_data"]["most_likely_language_codes"]) == 0:
            identifiers_unified = allthethings.utils.merge_unified_fields(
                [
                    aarecord["file_unified_data"]["identifiers_unified"],
                    *[source_record["source_record"]["file_unified_data"]["identifiers_unified"] for source_record in source_records_presented_metadata],
                ]
            )
            if len(identifiers_unified.get("csbn") or []) > 0:
                aarecord["file_unified_data"]["most_likely_language_codes"] = aarecord["file_unified_data"]["language_codes"] = ["zh"]
            for canonical_isbn13 in identifiers_unified.get("isbn13") or []:
                potential_code = get_bcp47_lang_codes_parse_substr(isbnlib.info(canonical_isbn13))
                if potential_code != "":
                    aarecord["file_unified_data"]["most_likely_language_codes"] = aarecord["file_unified_data"]["language_codes"] = [potential_code]
                    break

        aarecord["file_unified_data"]["language_codes_detected"] = []
        if len(aarecord["file_unified_data"]["most_likely_language_codes"]) == 0 and len(aarecord["file_unified_data"]["stripped_description_best"]) > 20:
            language_detect_string = " ".join(
                [aarecord["file_unified_data"]["title_best"]]
                + aarecord["file_unified_data"]["title_additional"]
                + [aarecord["file_unified_data"]["stripped_description_best"]]
                + aarecord["file_unified_data"]["stripped_description_additional"]
            )
            try:
                language_detection_data = cast(LangDetectResponse, fast_langdetect.detect(language_detect_string)[0])
                if language_detection_data["score"] > 0.5:  # Somewhat arbitrary cutoff
                    language_detection = language_detection_data["lang"]
                    aarecord["file_unified_data"]["language_codes_detected"] = [get_bcp47_lang_codes(language_detection)[0]]
                    aarecord["file_unified_data"]["language_codes"] = aarecord["file_unified_data"]["language_codes_detected"]
                    aarecord["file_unified_data"]["most_likely_language_codes"] = aarecord["file_unified_data"]["language_codes"]
            except Exception:
                pass

        for lang_code in aarecord["file_unified_data"]["language_codes"]:
            allthethings.utils.add_classification_unified(aarecord["file_unified_data"], "lang", lang_code)

        # detected_language_codes_probs = []
        # for item in language_detection:
        #     for code in get_bcp47_lang_codes(item.lang):
        #         detected_language_codes_probs.append(f"{code}: {item.prob}")
        # aarecord['file_unified_data']['detected_language_codes_probs'] = ", ".join(detected_language_codes_probs)

        aarecord["file_unified_data"]["added_date_unified"] = dict(
            collections.ChainMap(*[(source_record["source_record"]["file_unified_data"]["added_date_unified"]) for source_record in source_records_presented_metadata_and_first_pass])
        )
        for prefix, date in aarecord["file_unified_data"]["added_date_unified"].items():
            allthethings.utils.add_classification_unified(aarecord["file_unified_data"], prefix, date)

        # Duplicated from above, but with more fields now.
        aarecord["file_unified_data"]["identifiers_unified"], second_pass_debug_urls_by_identifiers_code_tuple = allthethings.utils.merge_unified_fields_with_provenance(
            [
                ("direct in get_aarecords_internal_mysql", aarecord["file_unified_data"]["identifiers_unified"]),
                *[(source_record["source_record"]["debug_url"], source_record["source_record"]["file_unified_data"]["identifiers_unified"]) for source_record in source_records_first_pass],
                *[
                    (
                        source_record["source_record"]["debug_url"],
                        allthethings.utils.get_transitive_codes(source_record["source_record"]["file_unified_data"]["identifiers_unified"], source_record["source_type"]),
                    )
                    for source_record in source_records_presented_metadata
                ],
            ]
        )
        debug_by_id[aarecord_id]["second_pass_debugs_url_by_identifiers_codes"] = {
            (":".join(code_tuple)): debug_urls for code_tuple, debug_urls in second_pass_debug_urls_by_identifiers_code_tuple.items()
        }
        aarecord["file_unified_data"]["classifications_unified"], second_pass_debug_urls_by_classifications_code_tuple = allthethings.utils.merge_unified_fields_with_provenance(
            [
                ("direct in get_aarecords_internal_mysql", aarecord["file_unified_data"]["classifications_unified"]),
                *[(source_record["source_record"]["debug_url"], source_record["source_record"]["file_unified_data"]["classifications_unified"]) for source_record in source_records_first_pass],
                *[
                    (
                        source_record["source_record"]["debug_url"],
                        allthethings.utils.get_transitive_codes(source_record["source_record"]["file_unified_data"]["classifications_unified"], source_record["source_type"]),
                    )
                    for source_record in source_records_presented_metadata
                ],
            ]
        )
        debug_by_id[aarecord_id]["second_pass_debugs_url_by_classifications_codes"] = {
            (":".join(code_tuple)): debug_urls for code_tuple, debug_urls in second_pass_debug_urls_by_classifications_code_tuple.items()
        }

        aarecord["file_unified_data"]["added_date_best"] = ""
        if aarecord_id_split[0] == "md5":
            potential_dates = [
                s
                for s in [
                    (aarecord["file_unified_data"]["added_date_unified"].get("date_duxiu_filegen") or ""),
                    (aarecord["file_unified_data"]["added_date_unified"].get("date_ia_file_scrape") or ""),
                    (aarecord["file_unified_data"]["added_date_unified"].get("date_lgli_source") or ""),
                    (aarecord["file_unified_data"]["added_date_unified"].get("date_lgrsfic_source") or ""),
                    (aarecord["file_unified_data"]["added_date_unified"].get("date_lgrsnf_source") or ""),
                    (aarecord["file_unified_data"]["added_date_unified"].get("date_upload_record") or ""),
                    (aarecord["file_unified_data"]["added_date_unified"].get("date_zlib_source") or ""),
                ]
                if s
            ]
            if len(potential_dates) > 0:
                aarecord["file_unified_data"]["added_date_best"] = min(potential_dates)
        elif aarecord_id_split[0] == "ia":
            if "date_ia_source" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_ia_source"]
            elif "date_ia_record_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_ia_record_scrape"]
        elif aarecord_id_split[0] == "isbndb":
            if "date_isbndb_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_isbndb_scrape"]
        elif aarecord_id_split[0] == "ol":
            if "date_ol_source" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_ol_source"]
        elif aarecord_id_split[0] == "doi":
            pass  # We don't have the information of when this was added to scihub sadly.
        elif aarecord_id_split[0] in ["oclc", "oclc_library"]:
            if "date_oclc_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_oclc_scrape"]
        elif aarecord_id_split[0] == "duxiu_ssid":
            if "date_duxiu_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_duxiu_meta_scrape"]
        elif aarecord_id_split[0] == "cadal_ssno":
            if "date_duxiu_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_duxiu_meta_scrape"]
        elif aarecord_id_split[0] == "cadal_books_search_uuid":
            if "date_duxiu_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_duxiu_meta_scrape"]
        elif aarecord_id_split[0] == "magzdb":
            if "date_magzdb_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_magzdb_meta_scrape"]
        elif aarecord_id_split[0] == "edsebk":
            if "date_edsebk_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_edsebk_meta_scrape"]
        elif aarecord_id_split[0] == "cerlalc":
            if "date_cerlalc_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_cerlalc_meta_scrape"]
        elif aarecord_id_split[0] == "czech_oo42hcks":
            if "date_czech_oo42hcks_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_czech_oo42hcks_meta_scrape"]
        elif aarecord_id_split[0] == "gbooks":
            if "date_gbooks_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_gbooks_meta_scrape"]
        elif aarecord_id_split[0] == "goodreads":
            if "date_goodreads_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_goodreads_meta_scrape"]
        elif aarecord_id_split[0] == "isbngrp":
            if "date_isbngrp_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_isbngrp_meta_scrape"]
        elif aarecord_id_split[0] == "libby":
            if "date_libby_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_libby_meta_scrape"]
        elif aarecord_id_split[0] == "rgb":
            if "date_rgb_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_rgb_meta_scrape"]
        elif aarecord_id_split[0] == "trantor":
            if "date_trantor_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_trantor_meta_scrape"]
        elif aarecord_id_split[0] == "hathi":
            if "date_hathi_source" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_hathi_source"]
        elif aarecord_id_split[0] == "airitibooks":
            if "date_airitibooks_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_airitibooks_meta_scrape"]
        elif aarecord_id_split[0] == "bloomsbury":
            if "date_bloomsbury_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_bloomsbury_meta_scrape"]
        elif aarecord_id_split[0] == "chinese_architecture":
            if "date_chinese_architecture_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_chinese_architecture_meta_scrape"]
        elif aarecord_id_split[0] == "hentai":
            if "date_hentai_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_hentai_meta_scrape"]
        elif aarecord_id_split[0] == "kulturpass":
            if "date_kulturpass_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_kulturpass_meta_scrape"]
        elif aarecord_id_split[0] in ["nexusstc", "nexusstc_download"]:
            if "date_nexusstc_source_update" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_nexusstc_source_update"]
        elif aarecord_id_split[0] == "huawen_library":
            if "date_huawen_library_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_huawen_library_meta_scrape"]
        elif aarecord_id_split[0] == "ptpress":
            if "date_ptpress_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_ptpress_meta_scrape"]
        elif aarecord_id_split[0] == "sciencereading":
            if "date_sciencereading_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_sciencereading_meta_scrape"]
        elif aarecord_id_split[0] == "shukui":
            if "date_shukui_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_shukui_meta_scrape"]
        elif aarecord_id_split[0] == "sklib":
            if "date_sklib_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_sklib_meta_scrape"]
        elif aarecord_id_split[0] == "twlibrary":
            if "date_twlibrary_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_twlibrary_meta_scrape"]
        elif aarecord_id_split[0] == "wanfang":
            if "date_wanfang_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_wanfang_meta_scrape"]
        elif aarecord_id_split[0] == "zjjd":
            if "date_zjjd_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_zjjd_meta_scrape"]
        elif aarecord_id_split[0] == "motw":
            if "date_motw_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_motw_meta_scrape"]
        elif aarecord_id_split[0] == "duxiu_dxid":
            if "date_zhizhen_meta_scrape" in aarecord["file_unified_data"]["added_date_unified"]:
                aarecord["file_unified_data"]["added_date_best"] = aarecord["file_unified_data"]["added_date_unified"]["date_zhizhen_meta_scrape"]
        else:
            raise Exception(f"Unknown {aarecord_id_split[0]=}")

        aarecord["file_unified_data"]["problems"] = [
            problem for source_record in source_records_presented_metadata_and_first_pass for problem in source_record["source_record"]["file_unified_data"]["problems"]
        ]
        for problem in aarecord["file_unified_data"]["problems"]:
            allthethings.utils.add_classification_unified(aarecord["file_unified_data"], "file_problem", problem["type"])
            if problem["better_aarecord_id"] != "":
                allthethings.utils.add_classification_unified(aarecord["file_unified_data"], "better_aarecord_id", problem["better_aarecord_id"])

        aarecord["file_unified_data"]["content_type_best"], _content_type_additional, debug_by_id[aarecord_id]["content_type_provenance"] = merge_file_unified_data_strings(
            source_records_primary_linked_meta_and_first_pass_by_type,
            [
                # Here aac_upload is actually high quality since it's all hardcoded, except journal_articles have a bit too many false positives to completely
                # move into the separate index..
                [(UNIFIED_DATA_MERGE_EXCEPT_VALUES(["aac_upload"], ["journal_article"]), "content_type_best")],
                [("lgrsnf_book", "content_type_best")],
                [("lgrsfic_book", "content_type_best")],
                [("lgli_file", "content_type_best")],
                [("aac_zlib3_book", "content_type_best")],
                [("aac_magzdb", "content_type_best")],
                [("aac_nexusstc", "content_type_best")],
                [("ia_record", "content_type_best")],
                [("ia_records_meta_only", "content_type_best")],
                [("ol_book_dicts_primary_linked", "content_type_best")],
                [("scihub_doi", "content_type_best")],
                # `aac_hathi`: we don't get `content_type_best`.
                [(UNIFIED_DATA_MERGE_EXCEPT(["aac_upload", "oclc", "aac_libby", "aac_isbngrp", "aac_oclc_library"]), "content_type_best")],
                [(UNIFIED_DATA_MERGE_EXCEPT(["aac_upload"]), "content_type_best")],
                # For aac_upload journal_articles, only tag them as such if they don't have any other metadata whatsoever.
                [(UNIFIED_DATA_MERGE_ONLY_IF_EXCLUSIVE(["aac_upload"]), "content_type_best")],
            ],
        )
        if aarecord["file_unified_data"]["content_type_best"] == "":
            aarecord["file_unified_data"]["content_type_best"] = "book_unknown"
        allthethings.utils.add_classification_unified(aarecord["file_unified_data"], "content_type", aarecord["file_unified_data"]["content_type_best"])

        aarecord["source_records"] = []
        for source_record in source_records_presented_metadata_and_first_pass:
            debug_by_id[aarecord_id]["source_records_debug"].append(
                {
                    "debug_url": source_record["source_record"]["debug_url"],
                    "canonical_record_url": source_record["source_record"]["canonical_record_url"],
                    "source_why": source_record["source_why"],
                }
            )
            if source_record["source_type"] == "lgrsnf_book":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "id": source_record["source_record"]["id"],
                            "md5": source_record["source_record"]["md5"],
                        },
                    }
                )
            elif source_record["source_type"] == "lgrsfic_book":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "id": source_record["source_record"]["id"],
                            "md5": source_record["source_record"]["md5"],
                        },
                    }
                )
            elif source_record["source_type"] == "lgli_file":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "f_id": source_record["source_record"]["f_id"],
                            "md5": source_record["source_record"]["md5"],
                            "libgen_topic": source_record["source_record"]["libgen_topic"],
                            "libgen_id": source_record["source_record"]["libgen_id"],
                            "fiction_id": source_record["source_record"]["fiction_id"],
                            "fiction_rus_id": source_record["source_record"]["fiction_rus_id"],
                            "comics_id": source_record["source_record"]["comics_id"],
                            "scimag_id": source_record["source_record"]["scimag_id"],
                            "standarts_id": source_record["source_record"]["standarts_id"],
                            "magz_id": source_record["source_record"]["magz_id"],
                            "scimag_archive_path": source_record["source_record"]["scimag_archive_path"],
                        },
                    }
                )
            elif source_record["source_type"] == "zlib_book":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "zlibrary_id": source_record["source_record"]["zlibrary_id"],
                            "md5": source_record["source_record"]["md5"],
                            "md5_reported": source_record["source_record"]["md5_reported"],
                            "filesize": source_record["source_record"]["filesize"],
                            "filesize_reported": source_record["source_record"]["filesize_reported"],
                            "in_libgen": source_record["source_record"]["in_libgen"],
                            "pilimi_torrent": source_record["source_record"]["pilimi_torrent"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_zlib3_book":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "zlibrary_id": source_record["source_record"]["zlibrary_id"],
                            "md5": source_record["source_record"]["md5"],
                            "md5_reported": source_record["source_record"]["md5_reported"],
                            "filesize_reported": source_record["source_record"]["filesize_reported"],
                            "file_data_folder": source_record["source_record"]["file_data_folder"],
                            "record_aacid": source_record["source_record"]["record_aacid"],
                            "file_aacid": source_record["source_record"]["file_aacid"],
                            "storage": source_record["source_record"]["storage"],
                        },
                    }
                )
            elif source_record["source_type"] == "ia_record":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "ia_id": source_record["source_record"]["ia_id"],
                            # 'has_thumb': source_record['source_record']['has_thumb'],
                            "aa_ia_file": {
                                "type": source_record["source_record"]["aa_ia_file"]["type"],
                                "filesize": source_record["source_record"]["aa_ia_file"]["filesize"],
                                "extension": source_record["source_record"]["aa_ia_file"]["extension"],
                                "ia_id": source_record["source_record"]["aa_ia_file"]["ia_id"],
                                "aacid": source_record["source_record"]["aa_ia_file"].get("aacid"),
                                "data_folder": source_record["source_record"]["aa_ia_file"].get("data_folder"),
                            }
                            if (source_record["source_record"].get("aa_ia_file") is not None)
                            else None,
                            "aa_ia_derived": {
                                "printdisabled_only": source_record["source_record"]["aa_ia_derived"]["printdisabled_only"],
                            },
                        },
                    }
                )
            elif source_record["source_type"] == "ia_records_meta_only":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "ia_id": source_record["source_record"]["ia_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "isbndb":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "isbn13": source_record["source_record"]["isbn13"],
                        },
                    }
                )
            elif source_record["source_type"] == "ol_book_dicts_primary_linked":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "ol_edition": source_record["source_record"]["ol_edition"],
                        },
                    }
                )
            elif source_record["source_type"] == "ol":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "ol_edition": source_record["source_record"]["ol_edition"],
                        },
                    }
                )
            elif source_record["source_type"] == "scihub_doi":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "doi": source_record["source_record"]["doi"],
                        },
                    }
                )
            elif source_record["source_type"] == "oclc":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "oclc_id": source_record["source_record"]["oclc_id"],
                        },
                    }
                )
            elif source_record["source_type"] in ["duxiu", "duxius_nontransitive_meta_only"]:
                inner_source_record: dict[str, Any] = {
                    "requested_func": source_record["source_record"]["requested_func"],
                    "requested_key": source_record["source_record"]["requested_key"],
                    "requested_value": source_record["source_record"]["requested_value"],
                    "duxiu_ssid": source_record["source_record"].get("duxiu_ssid"),
                    "cadal_ssno": source_record["source_record"].get("cadal_ssno"),
                    "md5": source_record["source_record"].get("md5"),
                    "duxiu_file": source_record["source_record"].get("duxiu_file"),
                }
                if inner_source_record["duxiu_ssid"] is None:
                    del inner_source_record["duxiu_ssid"]
                if inner_source_record["cadal_ssno"] is None:
                    del inner_source_record["cadal_ssno"]
                new_source_record_duxiu = {
                    **source_record,
                    "source_record": inner_source_record,
                }
                aarecord["source_records"].append(new_source_record_duxiu)
            elif source_record["source_type"] == "aac_upload":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "md5": source_record["source_record"]["md5"],
                            "files": source_record["source_record"]["files"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_magzdb":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "id": source_record["source_record"]["id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_nexusstc":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "id": source_record["source_record"]["id"],
                            "aa_nexusstc_derived": {
                                "cid_only_links": source_record["source_record"]["aa_nexusstc_derived"]["cid_only_links"],
                            },
                        },
                    }
                )
            elif source_record["source_type"] == "aac_edsebk":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "edsebk_id": source_record["source_record"]["edsebk_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_cerlalc":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "cerlalc_id": source_record["source_record"]["cerlalc_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_czech_oo42hcks":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "czech_oo42hcks_id": source_record["source_record"]["czech_oo42hcks_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_gbooks":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "gbooks_id": source_record["source_record"]["gbooks_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_goodreads":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "goodreads_id": source_record["source_record"]["goodreads_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_isbngrp":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "isbngrp_id": source_record["source_record"]["isbngrp_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_libby":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "libby_id": source_record["source_record"]["libby_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_rgb":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "rgb_id": source_record["source_record"]["rgb_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_trantor":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "trantor_id": source_record["source_record"]["trantor_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_airitibooks":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "airitibooks_id": source_record["source_record"]["airitibooks_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_bloomsbury":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "bloomsbury_id": source_record["source_record"]["bloomsbury_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_chinese_architecture":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "chinese_architecture_id": source_record["source_record"]["chinese_architecture_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_hentai":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "hentai_id": source_record["source_record"]["hentai_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_kulturpass":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "kulturpass_id": source_record["source_record"]["kulturpass_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_hathi":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "hathi_id": source_record["source_record"]["hathi_id"],
                            "aac_file": {
                                "aacid": source_record["source_record"]["aac_file"]["aacid"],
                                "data_folder": source_record["source_record"]["aac_file"]["data_folder"],
                            }
                            if source_record["source_record"]["aac_file"]
                            else None,
                        },
                    }
                )
            elif source_record["source_type"] == "aac_huawen_library":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "huawen_library_id": source_record["source_record"]["huawen_library_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_ptpress":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "ptpress_id": source_record["source_record"]["ptpress_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_sciencereading":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "sciencereading_id": source_record["source_record"]["sciencereading_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_shukui":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "shukui_id": source_record["source_record"]["shukui_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_sklib":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "sklib_id": source_record["source_record"]["sklib_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_twlibrary":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "twlibrary_id": source_record["source_record"]["twlibrary_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_wanfang":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "wanfang_id": source_record["source_record"]["wanfang_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_zjjd":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "zjjd_id": source_record["source_record"]["zjjd_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_oclc_library":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "oclc_library": source_record["source_record"]["oclc_library"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_motw":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "motw_id": source_record["source_record"]["motw_id"],
                        },
                    }
                )
            elif source_record["source_type"] == "aac_zhizhen":
                aarecord["source_records"].append(
                    {
                        **source_record,
                        "source_record": {
                            "requested_func": source_record["source_record"]["requested_func"],
                            "requested_key": source_record["source_record"]["requested_key"],
                            "requested_value": source_record["source_record"]["requested_value"],
                            "duxiu_dxid": source_record["source_record"]["duxiu_dxid"],
                        },
                    }
                )
            else:
                raise Exception(f"Unknown {source_record['source_type']=}")

        search_content_type = aarecord["file_unified_data"]["content_type_best"]
        # Once we have the content type.
        aarecord["indexes"] = [allthethings.utils.get_aarecord_search_index(aarecord_id_split[0], search_content_type)]

        # Even though `additional` is only for computing real-time stuff,
        # we'd like to cache some fields for in the search results.
        with force_locale("en"):
            additional = get_additional_for_aarecord(aarecord)
            aarecord["file_unified_data"]["original_filename_best"] = additional["original_filename_best"]
            aarecord["file_unified_data"]["has_aa_downloads"] = additional["has_aa_downloads"]
            aarecord["file_unified_data"]["has_aa_exclusive_downloads"] = additional["has_aa_exclusive_downloads"]
            aarecord["file_unified_data"]["has_torrent_paths"] = 1 if (len(additional["torrent_paths"]) > 0) else 0
            aarecord["file_unified_data"]["has_scidb"] = additional["has_scidb"]
            aarecord["file_unified_data"]["ol_is_primary_linked"] = additional["ol_is_primary_linked"]
            if additional["has_aa_downloads"]:
                aarecord["file_unified_data"]["has_meaningful_problems"] = 1 if any([not problem["only_if_no_partner_server"] for problem in aarecord["file_unified_data"]["problems"]]) else 0
            else:
                aarecord["file_unified_data"]["has_meaningful_problems"] = 1 if len(aarecord["file_unified_data"]["problems"]) > 0 else 0
            for torrent_path in additional["torrent_paths"]:
                allthethings.utils.add_classification_unified(aarecord["file_unified_data"], "torrent", torrent_path["torrent_path"])
            for partner_url_path in additional["partner_url_paths"]:
                allthethings.utils.add_identifier_unified(aarecord["file_unified_data"], "server_path", partner_url_path["path"])
            if SLOW_DATA_IMPORTS:
                aarecord["additional_SLOW_DATA_IMPORTS_FOR_DUMPS"] = additional

        record_sources = get_aarecord_sources(aarecord)
        for source_name in record_sources:
            allthethings.utils.add_classification_unified(aarecord["file_unified_data"], "collection", source_name)

        # Delete extraneous identifiers at the last moment.
        if aarecord_id_split[0] != "isbngrp" and "isbn13_prefix" in aarecord["file_unified_data"]["classifications_unified"]:
            del aarecord["file_unified_data"]["classifications_unified"]["isbn13_prefix"]

        # Strip fields at the last moment.
        for key, value in aarecord["file_unified_data"].items():
            if type(value) is str:
                aarecord["file_unified_data"][key] = value[0:30000]  # type: ignore[literal-required]
            elif type(value) is list:
                aarecord["file_unified_data"][key] = [subvalue[0:30000] if type(subvalue) is str else subvalue for subvalue in value]  # type: ignore[literal-required]

        REPLACE_PUNCTUATION = r"[.:_\-/\(\)\\]"
        initial_search_text = "\n".join(
            [
                aarecord["file_unified_data"]["title_best"][:2000],
                *[item[:2000] for item in aarecord["file_unified_data"]["title_additional"]],
                aarecord["file_unified_data"]["author_best"][:2000],
                *[item[:2000] for item in aarecord["file_unified_data"]["author_additional"]],
                aarecord["file_unified_data"]["edition_varia_best"][:2000],
                *[item[:2000] for item in aarecord["file_unified_data"]["edition_varia_additional"]],
                aarecord["file_unified_data"]["publisher_best"][:2000],
                *[item[:2000] for item in aarecord["file_unified_data"]["publisher_additional"]],
                aarecord_id,
                aarecord["file_unified_data"]["extension_best"],
                *(aarecord["file_unified_data"]["extension_additional"]),
                # If we find REPLACE_PUNCTUATION in `item`, we need a separate standalone one in which punctionation is not replaced.
                # Otherwise we can rely on REPLACE_PUNCTUATION replacing the : and generating the standalone one.
                *[
                    (f"{key}:{item} {key} {item}" if bool(re.search(REPLACE_PUNCTUATION, f"{key} {item}")) else f"{key}:{item}")
                    for key, items in sorted(aarecord["file_unified_data"]["identifiers_unified"].items())
                    for item in sorted(items)
                ],
                *[
                    (f"{key}:{item} {key} {item}" if bool(re.search(REPLACE_PUNCTUATION, f"{key} {item}")) else f"{key}:{item}")
                    for key, items in sorted(aarecord["file_unified_data"]["classifications_unified"].items())
                    for item in sorted(items)
                ],
            ]
        )
        # Duplicate search terms that contain punctuation, in *addition* to the original search terms (so precise matches still work).
        split_search_text = set(initial_search_text.split())
        normalized_search_terms = re.sub(REPLACE_PUNCTUATION, " ", initial_search_text)
        filtered_normalized_search_terms = " ".join([term for term in normalized_search_terms.split() if term not in split_search_text])
        search_text = f"{initial_search_text}\n\n{filtered_normalized_search_terms}"

        aarecord["search_only_fields"] = {
            "search_filesize": aarecord["file_unified_data"]["filesize_best"],
            "search_year": aarecord["file_unified_data"]["year_best"],
            "search_extension": aarecord["file_unified_data"]["extension_best"],
            "search_content_type": search_content_type,
            "search_most_likely_language_code": aarecord["file_unified_data"]["most_likely_language_codes"],
            "search_isbn13": (aarecord["file_unified_data"]["identifiers_unified"].get("isbn13") or []),
            "search_doi": (aarecord["file_unified_data"]["identifiers_unified"].get("doi") or []),
            "search_title": aarecord["file_unified_data"]["title_best"],
            "search_author": aarecord["file_unified_data"]["author_best"],
            "search_publisher": aarecord["file_unified_data"]["publisher_best"],
            "search_edition_varia": aarecord["file_unified_data"]["edition_varia_best"],
            "search_original_filename": aarecord["file_unified_data"]["original_filename_best"],
            "search_added_date": aarecord["file_unified_data"]["added_date_best"],
            "search_description_comments": ("\n".join([aarecord["file_unified_data"]["stripped_description_best"]] + (aarecord["file_unified_data"]["comments_multiple"])))[:10000],
            "search_text": search_text,
            "search_access_types": [
                *(
                    ["external_download"]
                    if (not allthethings.utils.get_aarecord_id_prefix_is_metadata(aarecord_id_split[0]))
                    and any(
                        [
                            (len(source_records_first_pass_by_type[field]) > 0)
                            for field in ["lgrsnf_book", "lgrsfic_book", "lgli_file", "zlib_book", "aac_zlib3_book", "scihub_doi", "aac_magzdb", "aac_nexusstc", "aac_hathi"]
                        ]
                    )
                    else []
                ),
                *(
                    ["external_borrow"]
                    if (
                        (not allthethings.utils.get_aarecord_id_prefix_is_metadata(aarecord_id_split[0]))
                        and (len(source_records_first_pass_by_type["ia_record"]) > 0)
                        and (not any(source_record["aa_ia_derived"]["printdisabled_only"] for source_record in source_records_first_pass_by_type["ia_record"]))
                    )
                    else []
                ),
                *(
                    ["external_borrow_printdisabled"]
                    if (
                        (not allthethings.utils.get_aarecord_id_prefix_is_metadata(aarecord_id_split[0]))
                        and (len(source_records_first_pass_by_type["ia_record"]) > 0)
                        and (any(source_record["aa_ia_derived"]["printdisabled_only"] for source_record in source_records_first_pass_by_type["ia_record"]))
                    )
                    else []
                ),
                *(["aa_download"] if (not allthethings.utils.get_aarecord_id_prefix_is_metadata(aarecord_id_split[0])) and aarecord["file_unified_data"]["has_aa_downloads"] == 1 else []),
                *(["aa_scidb"] if (not allthethings.utils.get_aarecord_id_prefix_is_metadata(aarecord_id_split[0])) and aarecord["file_unified_data"]["has_scidb"] == 1 else []),
                *(["torrents_available"] if (not allthethings.utils.get_aarecord_id_prefix_is_metadata(aarecord_id_split[0])) and aarecord["file_unified_data"]["has_torrent_paths"] == 1 else []),
                *(["meta_explore"] if allthethings.utils.get_aarecord_id_prefix_is_metadata(aarecord_id_split[0]) else []),
            ],
            "search_record_sources": record_sources,
            "search_record_primary_source": get_primary_source(aarecord_id_split, record_sources, aarecord["file_unified_data"]["added_date_unified"]),
            # Used in external system, check before changing.
            "search_bulk_torrents": "has_bulk_torrents" if aarecord["file_unified_data"]["has_torrent_paths"] else "no_bulk_torrents",
        }

        if len(aarecord["search_only_fields"]["search_record_sources"]) == 0:
            raise Exception(f"Missing search_record_sources; phantom record? {aarecord=}")
        if len(aarecord["search_only_fields"]["search_access_types"]) == 0:
            raise Exception(f"Missing search_access_types; phantom record? {aarecord=}")

        # At the very end
        aarecord["search_only_fields"]["search_score_base_rank"] = float(aarecord_score_base(aarecord))

    # When re-enabling this, consider:
    #   * Actual calculation of size of the cache and ES indexes.
    #   * Out-of-bounds batch processing to prevent accidental external calls.
    # embeddings = get_embeddings_for_aarecords(session, aarecords)
    # for aarecord in aarecords:
    #     if aarecord['id'] not in embeddings:
    #         continue
    #     embedding = embeddings[aarecord['id']]
    #     # ES limit https://github.com/langchain-ai/langchain/issues/10218#issuecomment-1706481539
    #     # We can simply cut the embedding for ES because of Matryoshka: https://openai.com/index/new-embedding-models-and-api-updates/
    #     aarecord['search_only_fields']['search_text_embedding_3_small_100_tokens_1024_dims'] = embedding['text_embedding_3_small_100_tokens'][0:1024]

    if include_aarecord_mysql_debug:
        return [{"id": aarecord["id"], "aarecord_mysql_debug": debug_by_id[aarecord["id"]], **aarecord} for aarecord in aarecords]
    else:
        return aarecords


@functools.cache
def get_md5_problem_type_mapping(display_lang: str) -> dict[str, str]:
    with force_locale(display_lang):
        return {
            "lgrsnf_visible": gettext("common.md5_problem_type_mapping.lgrsnf_visible"),
            "lgrsfic_visible": gettext("common.md5_problem_type_mapping.lgrsfic_visible"),
            "lgli_visible": gettext("common.md5_problem_type_mapping.lgli_visible"),
            "lgli_broken": gettext("common.md5_problem_type_mapping.lgli_broken"),
            "zlib_missing": gettext("common.md5_problem_type_mapping.zlib_missing"),
            "zlib_spam": gettext("common.md5_problem_type_mapping.zlib_spam"),
            "zlib_bad_file": gettext("common.md5_problem_type_mapping.zlib_bad_file"),
            "duxiu_pdg_broken_files": gettext("common.md5_problem_type_mapping.duxiu_pdg_broken_files"),
            "upload_exiftool_failed": gettext("common.md5_problem_type_mapping.upload_exiftool_failed"),
        }


@functools.cache
def get_md5_content_type_mapping(display_lang: str) -> dict[str, str]:
    with force_locale(display_lang):
        return {
            "book_unknown": "📗\xa0" + gettext("common.md5_content_type_mapping.book_unknown"),
            "book_nonfiction": "📘\xa0" + gettext("common.md5_content_type_mapping.book_nonfiction"),
            "book_fiction": "📕\xa0" + gettext("common.md5_content_type_mapping.book_fiction"),
            "journal_article": "📄\xa0" + gettext("common.md5_content_type_mapping.journal_article"),
            "standards_document": "📝\xa0" + gettext("common.md5_content_type_mapping.standards_document"),
            "magazine": "📰\xa0" + gettext("common.md5_content_type_mapping.magazine"),
            "book_comic": "💬\xa0" + gettext("common.md5_content_type_mapping.book_comic"),
            "musical_score": "🎶\xa0" + gettext("common.md5_content_type_mapping.musical_score"),
            "audiobook": "🎧\xa0" + gettext("common.md5_content_type_mapping.audiobook"),
            "other": "🤨\xa0" + gettext("common.md5_content_type_mapping.other"),
        }


@functools.cache
def get_access_types_mapping(display_lang: str) -> dict[str, str]:
    with force_locale(display_lang):
        return {
            "aa_download": gettext("common.access_types_mapping.aa_download"),
            "aa_scidb": "🧬 " + gettext("common.access_types_mapping.aa_scidb"),
            "external_download": gettext("common.access_types_mapping.external_download"),
            "external_borrow": gettext("common.access_types_mapping.external_borrow"),
            "external_borrow_printdisabled": gettext("common.access_types_mapping.external_borrow_printdisabled"),
            "meta_explore": gettext("common.access_types_mapping.meta_explore"),
            "torrents_available": gettext("common.access_types_mapping.torrents_available"),
        }


@functools.cache
def get_record_sources_mapping(display_lang: str) -> dict[str, str]:
    with force_locale(display_lang):
        return {
            "lgrs": gettext("common.record_sources_mapping.lgrs"),
            "lgli": gettext("common.record_sources_mapping.lgli"),
            "zlib": gettext("common.record_sources_mapping.zlib"),
            "zlibzh": gettext("common.record_sources_mapping.zlibzh"),
            "ia": gettext("common.record_sources_mapping.ia"),
            "isbndb": gettext("common.record_sources_mapping.isbndb"),
            "ol": gettext("common.record_sources_mapping.ol"),
            "scihub": gettext("common.record_sources_mapping.scihub"),
            "oclc": gettext("common.record_sources_mapping.oclc"),
            "duxiu": gettext("common.record_sources_mapping.duxiu"),
            "upload": gettext("common.record_sources_mapping.uploads"),
            "magzdb": gettext("common.record_sources_mapping.magzdb"),
            "nexusstc": gettext("common.record_sources_mapping.nexusstc"),
            "edsebk": gettext("common.record_sources_mapping.edsebk"),
            "cerlalc": gettext("common.record_sources_mapping.cerlalc"),
            "czech_oo42hcks": gettext("common.record_sources_mapping.czech_oo42hcks"),
            "gbooks": gettext("common.record_sources_mapping.gbooks"),
            "goodreads": gettext("common.record_sources_mapping.goodreads"),
            "isbngrp": gettext("common.record_sources_mapping.isbngrp"),
            "libby": gettext("common.record_sources_mapping.libby"),
            "rgb": gettext("common.record_sources_mapping.rgb"),
            "trantor": gettext("common.record_sources_mapping.trantor"),
            "hathi": gettext("common.record_sources_mapping.hathi"),
            "airitibooks": "airitibooks",  # TODO:TRANSLATE
            "bloomsbury": "bloomsbury",  # TODO:TRANSLATE
            "chinese_architecture": "chinese_architecture",  # TODO:TRANSLATE
            "hentai": "hentai",  # TODO:TRANSLATE
            "kulturpass": "kulturpass",  # TODO:TRANSLATE
            "huawen_library": "huawen_library",  # TODO:TRANSLATE
            "ptpress": "ptpress",  # TODO:TRANSLATE
            "sciencereading": "sciencereading",  # TODO:TRANSLATE
            "shukui": "shukui",  # TODO:TRANSLATE
            "sklib": "sklib",  # TODO:TRANSLATE
            "twlibrary": "twlibrary",  # TODO:TRANSLATE
            "wanfang": "wanfang",  # TODO:TRANSLATE
            "zjjd": "zjjd",  # TODO:TRANSLATE
            "oclc_library": "oclc_library",  # TODO:TRANSLATE
            "motw": "motw",  # TODO:TRANSLATE
            "zhizhen": "zhizhen",  # TODO:TRANSLATE
            "wikilib": "wikilib",  # TODO:TRANSLATE
            "cqvip": "cqvip",  # TODO:TRANSLATE
            "academia_edu": "Academia.edu",  # TODO:TRANSLATE
        }


@functools.cache
def get_specific_search_fields_mapping(display_lang: str) -> SpecificSearchFieldsMapping:
    with force_locale(display_lang):
        return {
            "title": gettext("common.specific_search_fields.title"),
            "author": gettext("common.specific_search_fields.author"),
            "publisher": gettext("common.specific_search_fields.publisher"),
            "edition_varia": gettext("common.specific_search_fields.edition_varia"),
            "year": gettext("common.specific_search_fields.year"),
            "original_filename": gettext("common.specific_search_fields.original_filename"),
            "description_comments": gettext("common.specific_search_fields.description_comments"),
        }


def add_partner_servers(path: str, modifier: str, aarecord: Aarecord, additional: AarecordAdditional, temporarily_unavailable: bool = False) -> None:
    additional["has_aa_downloads"] = 1
    targeted_seconds = 30
    if modifier == "aa_exclusive":
        targeted_seconds = 45
        additional["has_aa_exclusive_downloads"] = 1
    if modifier == "scimag":
        targeted_seconds = 5
    if temporarily_unavailable:
        additional["fast_partner_urls"].append(("", "", gettext("page.md5.box.download.temporarily_unavailable"), False))
        additional["slow_partner_urls"].append(("", "", gettext("page.md5.box.download.temporarily_unavailable"), False))
        return
    # When changing the domains, don't forget to change md5_fast_download and md5_slow_download.
    for index in range(len(allthethings.utils.FAST_DOWNLOAD_DOMAINS)):
        additional["fast_partner_urls"].append(
            (
                (
                    gettext("common.md5.servers.fast_partner", number=len(additional["fast_partner_urls"]) + 1) + ((" ⭐️") if (len(additional["fast_partner_urls"]) < 6) else "")
                    # gettext("common.md5.servers.fast_partner.recommended2")
                ),
                "/fast_download/" + aarecord["id"][len("md5:") :] + "/" + str(len(additional["partner_url_paths"])) + "/" + str(index),
                gettext("common.md5.servers.no_browser_verification_or_waitlists") if len(additional["fast_partner_urls"]) == 0 else "",
                (index == 0 and len(additional["fast_partner_urls"]) > 0),
            )
        )
    for index in range(len(allthethings.utils.SLOW_DOWNLOAD_DOMAINS_SLIGHTLY_FASTER)):
        if "known_mirror_mode" in g and g.known_mirror_mode:
            if allthethings.utils.SLOW_DOWNLOAD_DOMAINS_SLIGHTLY_FASTER[index]:
                additional["slow_partner_urls"].append(
                    (
                        gettext("common.md5.servers.slow_partner", number=len(additional["slow_partner_urls"]) + 1),
                        "/slow_download/" + aarecord["id"][len("md5:") :] + "/" + str(len(additional["partner_url_paths"])) + "/" + str(index),
                        "",
                        (index == 0 and len(additional["slow_partner_urls"]) > 0),
                    )
                )
            else:
                pass
        else:
            if allthethings.utils.SLOW_DOWNLOAD_DOMAINS_SLIGHTLY_FASTER[index]:
                additional["slow_partner_urls"].append(
                    (
                        gettext("common.md5.servers.slow_partner", number=len(additional["slow_partner_urls"]) + 1),
                        "/slow_download/" + aarecord["id"][len("md5:") :] + "/" + str(len(additional["partner_url_paths"])) + "/" + str(index),
                        gettext("common.md5.servers.faster_with_waitlist"),
                        (index == 0 and len(additional["slow_partner_urls"]) > 0),
                    )
                )
            else:
                additional["slow_partner_urls"].append(
                    (
                        gettext("common.md5.servers.slow_partner", number=len(additional["slow_partner_urls"]) + 1),
                        "/slow_download/" + aarecord["id"][len("md5:") :] + "/" + str(len(additional["partner_url_paths"])) + "/" + str(index),
                        gettext("common.md5.servers.slow_no_waitlist"),
                        (index == 0 and len(additional["slow_partner_urls"]) > 0),
                    )
                )
    additional["partner_url_paths"].append({"path": path, "targeted_seconds": targeted_seconds})


def max_length_with_word_boundary(sentence: str, max_len: int) -> str:
    str_split = sentence.split(" ")
    output_index = 0
    output_total = 0
    for item in str_split:
        item = item.strip()
        len_item = len(item) + 1  # Also count a trailing space
        if output_total + len_item - 1 > max_len:  # But don't count the very last trailing space here
            break
        output_index += 1
        output_total += len_item
    if output_index == 0:
        return sentence[0:max_len].strip()
    else:
        return " ".join(str_split[0:output_index]).strip()


def bad_cover_url(cover_url):
    return "1lib" in cover_url or "libgen.is" in cover_url or "libgen.li" in cover_url


def get_additional_for_aarecord(aarecord: EsHitSource) -> AarecordAdditional:
    source_records_by_type = allthethings.utils.groupby(aarecord["source_records"], "source_type", "source_record")
    aarecord_id_split = aarecord["id"].split(":", 1)

    additional: AarecordAdditional = {}
    additional["path"] = allthethings.utils.path_for_aarecord_id(aarecord["id"])

    most_likely_language_codes = aarecord["file_unified_data"]["most_likely_language_codes"]
    additional["most_likely_language_names"] = [get_display_name_for_lang(lang_code, allthethings.utils.get_base_lang_code(get_locale())) for lang_code in most_likely_language_codes]

    additional["codes"] = []
    for key, values in aarecord["file_unified_data"]["identifiers_unified"].items():
        for value in values:
            additional["codes"].append({"key": key, "value": value})
    for key, values in aarecord["file_unified_data"]["classifications_unified"].items():
        for value in values:
            additional["codes"].append({"key": key, "value": value})
    additional["codes"].sort(
        key=lambda item: ((-1000 + allthethings.utils.CODES_HIGHLIGHT.index(item["key"])) if (item["key"] in allthethings.utils.CODES_HIGHLIGHT) else 1, item["key"], item["value"])
    )

    md5_content_type_mapping = get_md5_content_type_mapping(allthethings.utils.get_base_lang_code(get_locale()))

    cover_url = aarecord["file_unified_data"]["cover_url_best"]
    if bad_cover_url(cover_url):  # Remove old broken cover_urls.
        non_broken_covers = [url for url in aarecord["file_unified_data"]["cover_url_additional"] if not bad_cover_url(url)]
        if len(non_broken_covers) > 0:
            cover_url = non_broken_covers[0]
        else:
            cover_url = ""
    cover_url = cover_url.replace("s3proxy.cdn-zlib.sk/covers299", "covers.z-lib.gd/covers400")

    # The order of filepath matters, particularly with upload_records due to `attempt_fix_chinese_filepath` (which often results in garbled text).
    # Deprioritize `upload/duxiu_main2/国学大师资源库/guji` since it's worse than `upload/duxiu_main/v/djvu/`
    filepaths_from_codes = sorted(
        aarecord["file_unified_data"]["identifiers_unified"].get("filepath") or [""],
        key=lambda filepath: (
            (-allthethings.utils.FILEPATH_PREFIXES_TO_HOW_USEFUL_AS_CODES[filepath.split("/", 1)[0]]) if filepath != "" else 0,
            1 if ("国学大师资源库/guji" in filepath) else 0,
            -(filepath.count("/") + filepath.count("\\")),
            filepath,
        ),
    )
    additional["original_filename_best"] = filepaths_from_codes[0]
    additional["original_filename_additional"] = filepaths_from_codes[1:]

    filepath_from_codes_parts = []
    if additional["original_filename_best"] != "":
        filepath_from_codes_split = re.split(r"(/+|\\+)", additional["original_filename_best"])
        filepath_from_codes_split_pos = 0
        filepath_from_codes_split_so_far = ""
        while filepath_from_codes_split_pos < len(filepath_from_codes_split):
            if (filepath_from_codes_split_pos + 1) < len(filepath_from_codes_split):
                new_part = f"{filepath_from_codes_split[filepath_from_codes_split_pos]}{filepath_from_codes_split[filepath_from_codes_split_pos+1]}"
            else:
                new_part = filepath_from_codes_split[filepath_from_codes_split_pos]
            if len(new_part) == 0:
                break  # Sometimes paths end in "/" or "\"
            filepath_from_codes_split_so_far = f"{filepath_from_codes_split_so_far}{new_part}"
            code_base64 = base64.b64encode(f"filepath:{filepath_from_codes_split_so_far}".encode()).decode()
            filepath_from_codes_parts.append((new_part, f"/codes?prefix_b64={code_base64}"))
            filepath_from_codes_split_pos += 2

    additional["original_filename_best_name_only"] = (
        re.split(r"[\\/]", additional["original_filename_best"])[-1]
        if "/10." not in additional["original_filename_best"]
        else additional["original_filename_best"][(additional["original_filename_best"].index("/10.") + 1) :]
    )

    filename_info = [
        item
        for item in [
            max_length_with_word_boundary(aarecord["file_unified_data"]["title_best"] or additional["original_filename_best_name_only"], 60),
            max_length_with_word_boundary(aarecord["file_unified_data"]["author_best"], 60),
            max_length_with_word_boundary(aarecord["file_unified_data"]["edition_varia_best"], 60),
            max_length_with_word_boundary(aarecord["file_unified_data"]["publisher_best"], 60),
        ]
        if item != ""
    ]
    filename_slug = max_length_with_word_boundary(" -- ".join(filename_info), 150)
    if filename_slug.endswith(" --"):
        filename_slug = filename_slug[0 : -len(" --")]
    filename_extension = aarecord["file_unified_data"]["extension_best"]
    filename_code = ""
    for code in additional["codes"]:
        if code["key"] in allthethings.utils.CODES_HIGHLIGHT:
            filename_code = f" -- {code['key']} {code['value']}"
            break
    filename_base = f"{filename_slug}{filename_code} -- {aarecord['id'].split(':', 1)[1]}".replace(".", "_")
    additional["filename_without_annas_archive"] = urllib.parse.quote(f"{filename_base}.{filename_extension}", safe="")
    additional["filename"] = urllib.parse.quote(f"{filename_base} -- Anna’s Archive.{filename_extension}", safe="")
    additional["filename_short"] = urllib.parse.quote(f"annas-arch-{aarecord['id'].split(':', 1)[1][0:12]}.{filename_extension}", safe="")

    additional["download_urls"] = []
    additional["fast_partner_urls"] = []
    additional["slow_partner_urls"] = []
    additional["partner_url_paths"] = []
    additional["has_aa_downloads"] = 0
    additional["has_aa_exclusive_downloads"] = 0
    additional["torrent_paths"] = []
    additional["ipfs_urls"] = []
    shown_click_get = False
    linked_dois = set()

    torrents_json_aa_currently_seeding_by_torrent_path = allthethings.utils.get_torrents_json_aa_currently_seeding_by_torrent_path()

    for source_record in source_records_by_type["scihub_doi"]:
        doi = source_record["doi"]
        additional["download_urls"].append((gettext("page.md5.box.download.scihub", doi=doi), f"https://sci-hub.ru/{doi}", ""))
        linked_dois.add(doi)
    for source_record in source_records_by_type["ia_record"]:
        if source_record.get("aa_ia_file") is not None:
            ia_id = source_record["aa_ia_file"]["ia_id"]
            extension = source_record["aa_ia_file"]["extension"]
            ia_file_type = source_record["aa_ia_file"]["type"]
            if ia_file_type == "acsm":
                directory = "other"
                if bool(re.match(r"^[a-z]", ia_id)):
                    directory = ia_id[0]
                partner_path = f"g2/ia1acsm/{directory}/{ia_id}.{extension}"
                additional["torrent_paths"].append(
                    {
                        "collection": "ia",
                        "torrent_path": f"managed_by_aa/ia/annas-archive-ia-acsm-{directory}.tar.torrent",
                        "file_level1": f"annas-archive-ia-acsm-{directory}.tar",
                        "file_level2": f"{ia_id}.{extension}",
                    }
                )
            elif ia_file_type == "lcpdf":
                directory = "other"
                if ia_id.startswith("per_c"):
                    directory = "per_c"
                elif ia_id.startswith("per_w"):
                    directory = "per_w"
                elif ia_id.startswith("per_"):
                    directory = "per_"
                elif bool(re.match(r"^[a-z]", ia_id)):
                    directory = ia_id[0]
                partner_path = f"g2/ia1lcpdf/{directory}/{ia_id}.{extension}"
                additional["torrent_paths"].append(
                    {
                        "collection": "ia",
                        "torrent_path": f"managed_by_aa/ia/annas-archive-ia-lcpdf-{directory}.tar.torrent",
                        "file_level1": f"annas-archive-ia-lcpdf-{directory}.tar",
                        "file_level2": f"{ia_id}.{extension}",
                    }
                )
            elif ia_file_type == "ia2_acsmpdf":
                server = "g3"
                date = source_record["aa_ia_file"]["data_folder"].split("__")[3][0:8]
                # datetime = source_record["aa_ia_file"]["data_folder"].split("__")[3][0:16]
                if date in ["20241105"]:
                    server = "g6"
                partner_path = make_temp_anon_aac_path(f"{server}/ia2_acsmpdf_files", source_record["aa_ia_file"]["aacid"], source_record["aa_ia_file"]["data_folder"])
                additional["torrent_paths"].append(
                    {
                        "collection": "ia",
                        "torrent_path": f"managed_by_aa/annas_archive_data__aacid/{source_record['aa_ia_file']['data_folder']}.torrent",
                        "file_level1": source_record["aa_ia_file"]["aacid"],
                        "file_level2": "",
                    }
                )
            else:
                raise Exception(f"Unknown ia_record file type: {ia_file_type}")
            add_partner_servers(partner_path, "aa_exclusive", aarecord, additional)
    for source_record in source_records_by_type["duxiu"]:
        if source_record.get("duxiu_file") is not None:
            data_folder = source_record["duxiu_file"]["data_folder"]
            additional["torrent_paths"].append(
                {"collection": "duxiu", "torrent_path": f"managed_by_aa/annas_archive_data__aacid/{data_folder}.torrent", "file_level1": source_record["duxiu_file"]["aacid"], "file_level2": ""}
            )
            server = None
            if (
                data_folder >= "annas_archive_data__aacid__duxiu_files__20240613T170516Z--20240613T170517Z"
                and data_folder <= "annas_archive_data__aacid__duxiu_files__20240613T171624Z--20240613T171625Z"
            ):
                server = "g1"
            elif (
                data_folder >= "annas_archive_data__aacid__duxiu_files__20240613T171757Z--20240613T171758Z"
                and data_folder <= "annas_archive_data__aacid__duxiu_files__20240613T190311Z--20240613T190312Z"
            ):
                server = "g1"
            elif (
                data_folder >= "annas_archive_data__aacid__duxiu_files__20240613T190428Z--20240613T190429Z"
                and data_folder <= "annas_archive_data__aacid__duxiu_files__20240613T204954Z--20240613T204955Z"
            ):
                server = "g1"
            elif (
                data_folder >= "annas_archive_data__aacid__duxiu_files__20240613T205835Z--20240613T205836Z"
                and data_folder <= "annas_archive_data__aacid__duxiu_files__20240613T223234Z--20240613T223235Z"
            ):
                server = "g1"
            elif (
                data_folder >= "annas_archive_data__aacid__duxiu_files__20241205T043725Z--20241205T043726Z"
                and data_folder <= "annas_archive_data__aacid__duxiu_files__20241205T045410Z--20241205T045411Z"
            ):
                server = "g5"
            elif (
                data_folder >= "annas_archive_data__aacid__duxiu_files__20250127T131853Z--20250127T131854Z"
                and data_folder <= "annas_archive_data__aacid__duxiu_files__20250127T144745Z--20250127T144746Z"
            ):
                server = "g5"
            else:
                if AACID_SMALL_DATA_IMPORTS:
                    server = "g1"
                else:
                    raise Exception(f"Warning: Unknown duxiu range: {data_folder=}")
            partner_path = make_temp_anon_aac_path(f"{server}/duxiu_files", source_record["duxiu_file"]["aacid"], data_folder)
            add_partner_servers(partner_path, "aa_exclusive", aarecord, additional)
    for source_record in source_records_by_type["aac_upload"]:
        for aac_upload_file in source_record["files"]:
            additional["torrent_paths"].append(
                {
                    "collection": "upload",
                    "torrent_path": f"managed_by_aa/annas_archive_data__aacid/{aac_upload_file['data_folder']}.torrent",
                    "file_level1": aac_upload_file["aacid"],
                    "file_level2": "",
                }
            )
            data_folder_split = aac_upload_file["data_folder"].split("__")
            directory = f"{data_folder_split[2]}_{data_folder_split[3][0:8]}"  # Different than make_temp_anon_aac_path!
            server = "g5"
            if directory in [
                "upload_files_academia_edu_20260324",
                "upload_files_academia_edu_20260325",
                "upload_files_duxiu_main_202602_20260804",
                "upload_files_ipublishcenteral_20260403",
                "upload_files_jnkrjdw_20260328",
                "upload_files_r_journals_20260821",
                "upload_files_r_journals_20260822",
                "upload_files_r_journals_20260823",
                "upload_files_r_journals_20260824",
                "upload_files_r_journals_20260825",
                "upload_files_r_journals_20260826",
                "upload_files_r_journals_20260827",
                "upload_files_r_theses_20260806",
                "upload_files_us_gov_tech_reports_20260805",
                "upload_files_us_gov_tech_reports_20260806",
                "upload_files_yjbxcla_20260327",
            ]:
                server = "g7"
            if directory == "upload_files_academia_edu_20260327" and aac_upload_file["data_folder"] > "annas_archive_data__aacid__upload_files_academia_edu__20260327T022045Z--20260327T022046Z":
                server = "g7"
            elif directory in ["upload_files_wikilib_2025_01_20260328"]:
                server = "g8"
            elif directory in ["upload_files_magazines_20260404", "upload_files_magazines_20260405", "upload_files_magazines_20260412"]:
                server = "g10"
            partner_path = f"{server}/upload_files/{directory}/{aac_upload_file['data_folder']}/{aac_upload_file['aacid']}"
            add_partner_servers(partner_path, "aa_exclusive", aarecord, additional)
    for source_record in source_records_by_type["aac_hathi"]:
        hathi_id = source_record["hathi_id"]
        if aarecord_id_split[0] == "hathi":
            # TODO:TRANSLATE
            additional["download_urls"].append(("Search Anna’s Archive for HathiTrust ID", f'/search?q="hathi:{hathi_id}"', ""))
        # TODO:TRANSLATE
        additional["download_urls"].append(("View on HathiTrust website", f"http://hdl.handle.net/2027/{hathi_id}", ""))
        if source_record["aac_file"]:
            additional["torrent_paths"].append(
                {
                    "collection": "hathitrust",
                    "torrent_path": f"managed_by_aa/annas_archive_data__aacid/{source_record['aac_file']['data_folder']}.torrent",
                    "file_level1": source_record["aac_file"]["aacid"],
                    "file_level2": "",
                }
            )
            data_folder_split = source_record["aac_file"]["data_folder"].split("__")
            directory = f"{data_folder_split[2]}_{data_folder_split[3][0:8]}"  # Different than make_temp_anon_aac_path!
            partner_path = f"g5/hathitrust_files/{directory}/{source_record['aac_file']['data_folder']}/{source_record['aac_file']['aacid']}"
            add_partner_servers(partner_path, "", aarecord, additional)
    for source_record in source_records_by_type["lgrsnf_book"]:
        lgrsnf_thousands_dir = (source_record["id"] // 1000) * 1000
        lgrsnf_filename = source_record["md5"].lower()
        if lgrsnf_filename == "c34722c6cc99b5267399f6acfd25948a":
            # Weird one-off: the only file in lgrsnf we could find that has an extension!
            lgrsnf_filename = "c34722c6cc99b5267399f6acfd25948a.djvu"
        if lgrsnf_thousands_dir <= 4391000:
            lgrsnf_path = f"g4/libgenrs_nonfiction/libgenrs_nonfiction/{lgrsnf_thousands_dir}/{lgrsnf_filename}"
            add_partner_servers(lgrsnf_path, "", aarecord, additional)
        elif lgrsnf_thousands_dir <= 4529000:
            lgrsnf_path = f"ga/lgrsnf/{lgrsnf_thousands_dir}/{lgrsnf_filename}"
            add_partner_servers(lgrsnf_path, "", aarecord, additional)

        lgrsnf_torrent_path = f"external/libgen_rs_non_fic/r_{lgrsnf_thousands_dir:03}.torrent"
        if lgrsnf_torrent_path in torrents_json_aa_currently_seeding_by_torrent_path:
            additional["torrent_paths"].append({"collection": "libgen_rs_non_fic", "torrent_path": lgrsnf_torrent_path, "file_level1": lgrsnf_filename, "file_level2": ""})

        additional["download_urls"].append(
            (gettext("page.md5.box.download.lgrsnf"), f"https://libgen.is/book/index.php?md5={source_record['md5'].upper()}", "")
        )  # Old (we now link to Libgen itself, not to its download server): gettext('page.md5.box.download.extra_also_click_get') if shown_click_get else gettext('page.md5.box.download.extra_click_get')
        # shown_click_get = True
    for source_record in source_records_by_type["lgrsfic_book"]:
        lgrsfic_thousands_dir = (source_record["id"] // 1000) * 1000
        lgrsfic_filename = f"{source_record['md5'].lower()}.{aarecord['file_unified_data']['extension_best']}"
        if lgrsfic_thousands_dir <= 3039000:
            lgrsfic_path = f"g3/libgenrs_fiction/libgenrs_fiction/{lgrsfic_thousands_dir}/{lgrsfic_filename}"
            add_partner_servers(lgrsfic_path, "", aarecord, additional)
        elif lgrsfic_thousands_dir <= 3138000:
            lgrsfic_path = f"ga/lgrsfic/{lgrsfic_thousands_dir}/{lgrsfic_filename}"
            add_partner_servers(lgrsfic_path, "", aarecord, additional)

        lgrsfic_torrent_path = f"external/libgen_rs_fic/f_{lgrsfic_thousands_dir}.torrent"  # Note: no leading zeroes
        if lgrsfic_torrent_path in torrents_json_aa_currently_seeding_by_torrent_path:
            additional["torrent_paths"].append({"collection": "libgen_rs_fic", "torrent_path": lgrsfic_torrent_path, "file_level1": lgrsfic_filename, "file_level2": ""})

        additional["download_urls"].append(
            (gettext("page.md5.box.download.lgrsfic"), f"https://libgen.is/fiction/{source_record['md5'].upper()}", "")
        )  # Old (we now link to Libgen itself, not to its download server): gettext('page.md5.box.download.extra_also_click_get') if shown_click_get else gettext('page.md5.box.download.extra_click_get')
        # shown_click_get = True

    for source_record in source_records_by_type["aac_nexusstc"]:
        additional["download_urls"].append((gettext("page.md5.box.download.nexusstc"), f"https://libstc.cc/#/stc/nid:{source_record['id']}", gettext("page.md5.box.download.nexusstc_unreliable")))

    if (len(aarecord["file_unified_data"]["ipfs_infos"]) > 0) and (aarecord_id_split[0] in ["md5", "nexusstc_download"]):
        # additional['download_urls'].append((gettext('page.md5.box.download.ipfs_gateway', num=1), f"https://ipfs.eth.aragon.network/ipfs/{aarecord['file_unified_data']['ipfs_infos'][0]['ipfs_cid'].lower()}?filename={additional['filename_without_annas_archive']}", gettext('page.md5.box.download.ipfs_gateway_extra')))

        for ipfs_info in aarecord["file_unified_data"]["ipfs_infos"]:
            # https://ipfs.github.io/public-gateway-checker/

            additional["ipfs_urls"].append(
                {"name": "ipfs.filebase.io", "url": f"https://ipfs.filebase.io/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}", "from": ipfs_info["from"]}
            )
            additional["ipfs_urls"].append(
                {"name": "4everland.io", "url": f"https://4everland.io/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}", "from": ipfs_info["from"]}
            )
            additional["ipfs_urls"].append(
                {"name": "ipfs.orbitor.dev", "url": f"https://ipfs.orbitor.dev/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}", "from": ipfs_info["from"]}
            )
            additional["ipfs_urls"].append(
                {
                    "name": "trustless-gateway.link",
                    "url": f"https://trustless-gateway.link/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}",
                    "from": ipfs_info["from"],
                }
            )
            additional["ipfs_urls"].append(
                {"name": "ipfs.ecolatam.com", "url": f"https://ipfs.ecolatam.com/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}", "from": ipfs_info["from"]}
            )
            additional["ipfs_urls"].append(
                {"name": "dget.top", "url": f"https://dget.top/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}", "from": ipfs_info["from"]}
            )
            additional["ipfs_urls"].append(
                {"name": "w3s.link", "url": f"https://w3s.link/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}", "from": ipfs_info["from"]}
            )
            additional["ipfs_urls"].append(
                {"name": "cf-ipfs.com", "url": f"https://cf-ipfs.com/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}", "from": ipfs_info["from"]}
            )
            additional["ipfs_urls"].append(
                {
                    "name": "ipfs.eth.aragon.network",
                    "url": f"https://ipfs.eth.aragon.network/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}",
                    "from": ipfs_info["from"],
                }
            )
            additional["ipfs_urls"].append(
                {
                    "name": "zerolend.myfilebase.com",
                    "url": f"https://zerolend.myfilebase.com/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}",
                    "from": ipfs_info["from"],
                }
            )
            additional["ipfs_urls"].append(
                {
                    "name": "ccgateway.infura-ipfs.io",
                    "url": f"https://ccgateway.infura-ipfs.io/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}",
                    "from": ipfs_info["from"],
                }
            )
            additional["ipfs_urls"].append(
                {
                    "name": "knownorigin.mypinata.cloud",
                    "url": f"https://knownorigin.mypinata.cloud/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}",
                    "from": ipfs_info["from"],
                }
            )
            additional["ipfs_urls"].append(
                {"name": "storry.tv", "url": f"https://storry.tv/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}", "from": ipfs_info["from"]}
            )
            additional["ipfs_urls"].append(
                {"name": "ipfs-stg.fleek.co", "url": f"https://ipfs-stg.fleek.co/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}", "from": ipfs_info["from"]}
            )
            additional["ipfs_urls"].append(
                {"name": "cloudflare-ipfs.com", "url": f"https://cloudflare-ipfs.com/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}", "from": ipfs_info["from"]}
            )
            additional["ipfs_urls"].append(
                {"name": "ipfs.io", "url": f"https://ipfs.io/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}", "from": ipfs_info["from"]}
            )
            additional["ipfs_urls"].append(
                {
                    "name": "snapshot.4everland.link",
                    "url": f"https://snapshot.4everland.link/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}",
                    "from": ipfs_info["from"],
                }
            )
            additional["ipfs_urls"].append(
                {"name": "gateway.pinata.cloud", "url": f"https://gateway.pinata.cloud/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}", "from": ipfs_info["from"]}
            )
            additional["ipfs_urls"].append(
                {"name": "dweb.link", "url": f"https://dweb.link/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}", "from": ipfs_info["from"]}
            )
            additional["ipfs_urls"].append({"name": "gw3.io", "url": f"https://gw3.io/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}", "from": ipfs_info["from"]})
            additional["ipfs_urls"].append(
                {
                    "name": "public.w3ipfs.aioz.network",
                    "url": f"https://public.w3ipfs.aioz.network/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}",
                    "from": ipfs_info["from"],
                }
            )
            additional["ipfs_urls"].append(
                {"name": "ipfsgw.com", "url": f"https://ipfsgw.com/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}", "from": ipfs_info["from"]}
            )
            additional["ipfs_urls"].append(
                {
                    "name": "magic.decentralized-content.com",
                    "url": f"https://magic.decentralized-content.com/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}",
                    "from": ipfs_info["from"],
                }
            )
            additional["ipfs_urls"].append(
                {
                    "name": "ipfs.raribleuserdata.com",
                    "url": f"https://ipfs.raribleuserdata.com/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}",
                    "from": ipfs_info["from"],
                }
            )
            additional["ipfs_urls"].append(
                {
                    "name": "www.gstop-content.com",
                    "url": f"https://www.gstop-content.com/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}",
                    "from": ipfs_info["from"],
                }
            )
            additional["ipfs_urls"].append(
                {"name": "atomichub-ipfs.com", "url": f"https://atomichub-ipfs.com/ipfs/{ipfs_info['ipfs_cid']}?filename={additional['filename_without_annas_archive']}", "from": ipfs_info["from"]}
            )

        additional["download_urls"].append(("IPFS", f"/ipfs_downloads/{aarecord['id']}", ""))

    for source_record in source_records_by_type["zlib_book"]:
        if (source_record["pilimi_torrent"] or "") != "":
            zlib_path = make_temp_anon_zlib_path(source_record["zlibrary_id"], source_record["pilimi_torrent"])
            add_partner_servers(zlib_path, "aa_exclusive" if (len(additional["fast_partner_urls"]) == 0) else "", aarecord, additional)
            if "-zlib2-" in source_record["pilimi_torrent"]:
                additional["torrent_paths"].append(
                    {
                        "collection": "zlib",
                        "torrent_path": f"managed_by_aa/zlib/{source_record['pilimi_torrent']}",
                        "file_level1": source_record["pilimi_torrent"].replace(".torrent", ".tar"),
                        "file_level2": str(source_record["zlibrary_id"]),
                    }
                )
            else:
                additional["torrent_paths"].append(
                    {"collection": "zlib", "torrent_path": f"managed_by_aa/zlib/{source_record['pilimi_torrent']}", "file_level1": str(source_record["zlibrary_id"]), "file_level2": ""}
                )

    for source_record in source_records_by_type["aac_zlib3_book"]:
        if source_record["file_aacid"] is not None:
            server = "g3"
            date = source_record["file_data_folder"].split("__")[3][0:8]
            if date >= "20241105":
                server = "g6"
            zlib_path = make_temp_anon_aac_path(f"{server}/zlib3_files", source_record["file_aacid"], source_record["file_data_folder"])
            add_partner_servers(zlib_path, "aa_exclusive" if (len(additional["fast_partner_urls"]) == 0) else "", aarecord, additional)
            additional["torrent_paths"].append(
                {
                    "collection": "zlib",
                    "torrent_path": f"managed_by_aa/annas_archive_data__aacid/{source_record['file_data_folder']}.torrent",
                    "file_level1": source_record["file_aacid"],
                    "file_level2": "",
                }
            )
        additional["download_urls"].append((gettext("page.md5.box.download.zlib"), f"https://z-library.sk/md5/{source_record['md5_reported'].lower()}", ""))
        additional["download_urls"].append(
            (
                gettext("page.md5.box.download.zlib_tor"),
                f"http://bookszlibb74ugqojhzhg2a63w5i2atv5bqarulgczawnbmsb6s6qead.onion/md5/{source_record['md5_reported'].lower()}",
                gettext("page.md5.box.download.zlib_tor_extra"),
            )
        )

    # IMPORTANT: has to be after all other `add_partner_servers` calls (see below)!
    for source_record in source_records_by_type["lgli_file"]:
        lglilibgen_id = source_record["libgen_id"]
        if lglilibgen_id is not None:  # 004_lgli_upload_hardlink.sh
            lglilibgen_thousands_dir = (lglilibgen_id // 1000) * 1000
            if lglilibgen_thousands_dir in allthethings.utils.LIBGENLI_LIBGEN_THOUSAND_DIRS:
                lglilibgen_filename = source_record["md5"].lower()
                ########## has to be after all other `add_partner_servers` calls because of this (lgli has deduplicated their files against zlib and other releases):
                if len(additional["fast_partner_urls"]) == 0:
                    add_partner_servers(f"gi/lglihard/libgen/repository/{lglilibgen_thousands_dir}/{lglilibgen_filename}", "", aarecord, additional)
                    lglilibgen_torrent_path = f"external/libgen_li_non_fic/r_{lglilibgen_thousands_dir}.torrent"  # Note: no leading zeroes
                    if lglilibgen_torrent_path.replace(".torrent", "_minus_libgen.is,zlib.torrent") in torrents_json_aa_currently_seeding_by_torrent_path:
                        lglilibgen_torrent_path = lglilibgen_torrent_path.replace(".torrent", "_minus_libgen.is,zlib.torrent")
                    if lglilibgen_torrent_path in torrents_json_aa_currently_seeding_by_torrent_path:
                        additional["torrent_paths"].append({"collection": "libgen_li_non_fic", "torrent_path": lglilibgen_torrent_path, "file_level1": lglilibgen_filename, "file_level2": ""})

        lglific_id = source_record["fiction_id"]
        if lglific_id > 0 and lglific_id < 6695000:  # 004_lgli_upload_hardlink.sh
            lglific_thousands_dir = (lglific_id // 1000) * 1000
            lglific_filename = f"{source_record['md5'].lower()}.{aarecord['file_unified_data']['extension_best']}"
            if lglific_thousands_dir >= 2201000:
                ########## has to be after all other `add_partner_servers` calls because of this (lgli has deduplicated their files against zlib and other releases):
                if len(additional["fast_partner_urls"]) == 0:
                    add_partner_servers(f"g4/libgenli_fiction/libgenli_fiction/{lglific_thousands_dir}/{lglific_filename}", "", aarecord, additional)
                    lglific_torrent_path = f"external/libgen_li_fic/f_{lglific_thousands_dir}.torrent"  # Note: no leading zeroes
                    if lglific_torrent_path.replace(".torrent", "_minus_libgen.is,zlib.torrent") in torrents_json_aa_currently_seeding_by_torrent_path:
                        lglific_torrent_path = lglific_torrent_path.replace(".torrent", "_minus_libgen.is,zlib.torrent")
                    if lglific_torrent_path in torrents_json_aa_currently_seeding_by_torrent_path:
                        additional["torrent_paths"].append({"collection": "libgen_li_fic", "torrent_path": lglific_torrent_path, "file_level1": lglific_filename, "file_level2": ""})

        scimag_id = source_record["scimag_id"]
        if scimag_id > 0 and scimag_id <= 90967999:  # 004_lgli_upload_hardlink.sh
            scimag_hundredthousand_dir = scimag_id // 100000
            scimag_thousand_dir = scimag_id // 1000
            scimag_filename = urllib.parse.quote(source_record["scimag_archive_path"].replace("\\", "/"))

            if scimag_id <= 87599999:
                add_partner_servers(f"g4/scimag/{scimag_hundredthousand_dir:03}00000/{scimag_thousand_dir:05}000/{scimag_filename}", "scimag", aarecord, additional)
                scimag_torrent_path = f"external/scihub/sm_{scimag_hundredthousand_dir:03}00000-{scimag_hundredthousand_dir:03}99999.torrent"
                if scimag_torrent_path in torrents_json_aa_currently_seeding_by_torrent_path:
                    additional["torrent_paths"].append(
                        {
                            "collection": "scihub",
                            "torrent_path": scimag_torrent_path,
                            "file_level1": f"libgen.scimag{scimag_thousand_dir:05}000-{scimag_thousand_dir:05}999.zip",
                            "file_level2": scimag_filename,
                        }
                    )
            else:
                add_partner_servers(f"gi/lglihard/scimag/libgen.scimag{scimag_thousand_dir:05}000-{scimag_thousand_dir:05}999/{scimag_filename}", "scimag", aarecord, additional)
                scimag_torrent_path = f"external/scihub/sm_{scimag_thousand_dir:05}000-{scimag_thousand_dir:05}999.torrent"
                if scimag_torrent_path in torrents_json_aa_currently_seeding_by_torrent_path:
                    additional["torrent_paths"].append(
                        {
                            "collection": "scihub",
                            "torrent_path": scimag_torrent_path,
                            "file_level1": f"libgen.scimag{scimag_thousand_dir:05}000-{scimag_thousand_dir:05}999.zip",
                            "file_level2": scimag_filename,
                        }
                    )

        lglicomics_id = source_record["comics_id"]
        if lglicomics_id > 0 and lglicomics_id < 2899000:  # 004_lgli_upload_hardlink.sh
            lglicomics_thousands_dir = (lglicomics_id // 1000) * 1000
            lglicomics_filename = f"{source_record['md5'].lower()}.{aarecord['file_unified_data']['extension_best']}"
            if lglicomics_id < 2567000:
                add_partner_servers(f"g2/comics/comics/{lglicomics_thousands_dir}/{lglicomics_filename}", "", aarecord, additional)
            else:
                add_partner_servers(f"gi/lglihard/comics/{lglicomics_thousands_dir}/{lglicomics_filename}", "", aarecord, additional)

            lglicomics_torrent_path = f"external/libgen_li_comics/c_{lglicomics_thousands_dir}.torrent"
            if lglicomics_torrent_path in torrents_json_aa_currently_seeding_by_torrent_path:
                additional["torrent_paths"].append(
                    {"collection": "libgen_li_comics", "torrent_path": lglicomics_torrent_path, "file_level1": lglicomics_filename, "file_level2": ""}
                )  # Note: no leading zero

        lglimagz_id = source_record["magz_id"]
        if lglimagz_id > 0 and lglimagz_id <= 1953000:  # 004_lgli_upload_hardlink.sh
            lglimagz_thousands_dir = (lglimagz_id // 1000) * 1000
            lglimagz_filename = f"{source_record['md5'].lower()}.{aarecord['file_unified_data']['extension_best']}"
            if lglimagz_id < 1363000:
                add_partner_servers(f"g4/magz/magz/{lglimagz_thousands_dir}/{lglimagz_filename}", "", aarecord, additional)
            else:
                add_partner_servers(f"gi/lglihard/magz/{lglimagz_thousands_dir}/{lglimagz_filename}", "", aarecord, additional)

            lglimagz_torrent_path = f"external/libgen_li_magazines/m_{lglimagz_thousands_dir}.torrent"
            if lglimagz_torrent_path in torrents_json_aa_currently_seeding_by_torrent_path:
                additional["torrent_paths"].append(
                    {"collection": "libgen_li_magazines", "torrent_path": lglimagz_torrent_path, "file_level1": lglimagz_filename, "file_level2": ""}
                )  # Note: no leading zero

        lglifiction_rus_id = source_record["fiction_rus_id"]
        if lglifiction_rus_id > 0 and lglifiction_rus_id < 1715000:  # 004_lgli_upload_hardlink.sh
            lglifiction_rus_thousands_dir = (lglifiction_rus_id // 1000) * 1000
            lglifiction_rus_filename = f"{source_record['md5'].lower()}.{aarecord['file_unified_data']['extension_best']}"
            add_partner_servers(f"gi/lglihard/fiction_rus/repository/{lglifiction_rus_thousands_dir}/{lglifiction_rus_filename}", "", aarecord, additional)

        lglistandarts_id = source_record["standarts_id"]
        if lglistandarts_id > 0 and lglistandarts_id < 999000:  # 004_lgli_upload_hardlink.sh
            lglistandarts_thousands_dir = (lglistandarts_id // 1000) * 1000
            lglistandarts_filename = source_record["md5"].lower()
            add_partner_servers(f"gi/lglihard/standarts/repository/{lglistandarts_thousands_dir}/{lglistandarts_filename}", "", aarecord, additional)

            lglistandarts_torrent_path = f"external/libgen_li_standarts/s_{lglistandarts_thousands_dir}.torrent"
            if lglistandarts_torrent_path in torrents_json_aa_currently_seeding_by_torrent_path:
                additional["torrent_paths"].append(
                    {"collection": "libgen_li_standarts", "torrent_path": lglistandarts_torrent_path, "file_level1": lglistandarts_filename, "file_level2": ""}
                )  # Note: no leading zero

        additional["download_urls"].append(
            (
                gettext("page.md5.box.download.lgli"),
                f"https://libgen.li/ads.php?md5={source_record['md5'].lower()}",
                (gettext("page.md5.box.download.extra_also_click_get") if shown_click_get else gettext("page.md5.box.download.extra_click_get"))
                + ' <div style="margin-left: 24px" class="text-sm text-gray-500">'
                + gettext("page.md5.box.download.libgen_ads")
                + "</div>",
            )
        )
        additional["download_urls"].append(
            (
                "libgen.pw",
                f"https://libgen.pw/book/{source_record['md5'].lower()}",
                "",
            )
        )
        additional["download_urls"].append(
            (
                "randombook.org",
                f"https://randombook.org/book/{source_record['md5'].lower()}",
                "",
            )
        )
        shown_click_get = True

    for source_record in source_records_by_type["zlib_book"]:
        additional["download_urls"].append((gettext("page.md5.box.download.zlib"), f"https://z-library.sk/md5/{source_record['md5_reported'].lower()}", ""))
        additional["download_urls"].append(
            (
                gettext("page.md5.box.download.zlib_tor"),
                f"http://bookszlibb74ugqojhzhg2a63w5i2atv5bqarulgczawnbmsb6s6qead.onion/md5/{source_record['md5_reported'].lower()}",
                gettext("page.md5.box.download.zlib_tor_extra"),
            )
        )

    for source_record in source_records_by_type["aac_magzdb"]:
        additional["download_urls"].append((gettext("page.md5.box.download.magzdb"), f"http://magzdb.org/num/{source_record['id']}", ""))

    for source_record in source_records_by_type["ia_record"]:
        ia_id = source_record["ia_id"]
        printdisabled_only = source_record["aa_ia_derived"]["printdisabled_only"]
        additional["download_urls"].append(
            (gettext("page.md5.box.download.ia_borrow"), f"https://archive.org/details/{ia_id}", gettext("page.md5.box.download.print_disabled_only") if printdisabled_only else "")
        )

    for doi in aarecord["file_unified_data"]["identifiers_unified"].get("doi") or []:
        if doi not in linked_dois:
            additional["download_urls"].append((gettext("page.md5.box.download.scihub", doi=doi), f"https://sci-hub.ru/{doi}", gettext("page.md5.box.download.scihub_maybe")))

    for manualslib_id in aarecord["file_unified_data"]["identifiers_unified"].get("manualslib") or []:
        additional["download_urls"].append((gettext("page.md5.box.download.manualslib"), f"https://www.manualslib.com/manual/{manualslib_id}/manual.html", ""))

    for pmid in aarecord["file_unified_data"]["identifiers_unified"].get("pmid") or []:
        additional["download_urls"].append((gettext("page.md5.box.download.pubmed"), f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/", ""))

    if aarecord_id_split[0] == "md5":
        for torrent_path in additional["torrent_paths"]:
            # path = "/torrents"
            # group = torrent_group_data_from_file_path(f"torrents/{torrent_path}")['group']
            # path += f"#{group}"
            collection_text = gettext("page.md5.box.download.collection")  # Separate line
            torrent_text = gettext("page.md5.box.download.torrent")  # Separate line
            files_html = f'{collection_text} <a href="/torrents#{torrent_path["collection"]}">“{torrent_path["collection"]}”</a> → {torrent_text} <a href="/dyn/small_file/torrents/{torrent_path["torrent_path"]}">“{torrent_path["torrent_path"].rsplit("/", 1)[-1]}”</a>'
            if len(torrent_path["file_level1"]) > 0:
                files_html += f" →&nbsp;file&nbsp;“{torrent_path['file_level1']}”"
            if len(torrent_path["file_level2"]) > 0:
                files_html += f"&nbsp;(extract) →&nbsp;file&nbsp;“{torrent_path['file_level2']}”"
            additional["download_urls"].append(
                (
                    gettext("page.md5.box.download.bulk_torrents"),
                    f"/torrents#{torrent_path['collection']}",
                    gettext("page.md5.box.download.experts_only") + f' <div style="margin-left: 24px" class="text-sm text-gray-500">{files_html}</em></div>',
                )
            )
        if len(additional["torrent_paths"]) == 0:
            if additional["has_aa_downloads"] == 0:
                additional["download_urls"].append(("", "", 'Bulk torrents not yet available for this file. If you have this file, help out by <a href="/faq#upload">uploading</a>.'))
            else:
                additional["download_urls"].append(("", "", "Bulk torrents not yet available for this file."))
    if aarecord_id_split[0] == "isbndb":
        additional["download_urls"].append((gettext("page.md5.box.download.aa_isbn"), f'/search?q="isbn13:{aarecord_id_split[1]}"', ""))
        additional["download_urls"].append((gettext("page.md5.box.download.other_isbn"), f"https://en.wikipedia.org/wiki/Special:BookSources?isbn={aarecord_id_split[1]}", ""))
        additional["download_urls"].append((gettext("page.md5.box.download.original_isbndb"), f"https://isbndb.com/book/{aarecord_id_split[1]}", ""))
    if aarecord_id_split[0] == "ol":
        additional["download_urls"].append((gettext("page.md5.box.download.aa_openlib"), f'/search?q="ol:{aarecord_id_split[1]}"', ""))
        additional["download_urls"].append((gettext("page.md5.box.download.original_openlib"), f"https://openlibrary.org/books/{aarecord_id_split[1]}", ""))
    if aarecord_id_split[0] == "oclc":
        additional["download_urls"].append((gettext("page.md5.box.download.aa_oclc"), f'/search?q="oclc:{aarecord_id_split[1]}"', ""))
        additional["download_urls"].append((gettext("page.md5.box.download.original_oclc"), f"https://worldcat.org/title/{aarecord_id_split[1]}", ""))
    if aarecord_id_split[0] == "duxiu_ssid":
        additional["download_urls"].append((gettext("page.md5.box.download.aa_duxiu"), f'/search?q="duxiu_ssid:{aarecord_id_split[1]}"', ""))
        additional["download_urls"].append((gettext("page.md5.box.download.original_duxiu"), "https://www.duxiu.com/bottom/about.html", ""))
    if aarecord_id_split[0] == "cadal_ssno":
        additional["download_urls"].append((gettext("page.md5.box.download.aa_cadal"), f'/search?q="cadal_ssno:{aarecord_id_split[1]}"', ""))
        additional["download_urls"].append((gettext("page.md5.box.download.original_cadal"), f"https://cadal.edu.cn/cardpage/bookCardPage?ssno={aarecord_id_split[1]}", ""))
    if aarecord_id_split[0] == "cadal_books_search_uuid":
        additional["download_urls"].append((gettext("page.md5.box.download.aa_cadal"), f'/search?q="cadal_books_search_uuid:{aarecord_id_split[1]}"', ""))
    if aarecord_id_split[0] in ["duxiu_ssid", "cadal_ssno", "cadal_books_search_uuid"]:
        if "duxiu_dxid" in aarecord["file_unified_data"]["identifiers_unified"]:
            for duxiu_dxid in aarecord["file_unified_data"]["identifiers_unified"]["duxiu_dxid"]:
                additional["download_urls"].append((gettext("page.md5.box.download.aa_dxid"), f'/search?q="duxiu_dxid:{duxiu_dxid}"', ""))
    if aarecord_id_split[0] == "edsebk":
        for source_record in source_records_by_type["aac_edsebk"]:
            additional["download_urls"].append((gettext("page.md5.box.download.edsebk"), f"https://library.macewan.ca/full-record/edsebk/{source_record['edsebk_id']}", ""))
    if aarecord_id_split[0] == "airitibooks":
        for source_record in source_records_by_type["aac_airitibooks"]:
            # TODO:TRANSLATE
            additional["download_urls"].append(("Airitibooks", f"https://airiti.airitibooks.com/Publication/Details?publicationID={source_record['airitibooks_id']}", ""))

    additional["has_scidb"] = 0
    additional["scidb_info"] = allthethings.utils.scidb_info(aarecord, additional)
    if additional["scidb_info"] is not None:
        additional["fast_partner_urls"] = [
            (gettext("page.md5.box.download.scidb"), f"/scidb?doi={additional['scidb_info']['doi']}", gettext("common.md5.servers.no_browser_verification"), False)
        ] + additional["fast_partner_urls"]
        # Add line above the next item
        if len(additional["fast_partner_urls"]) > 1:
            additional["fast_partner_urls"][1] = (additional["fast_partner_urls"][1][0], additional["fast_partner_urls"][1][1], additional["fast_partner_urls"][1][2], True)
        additional["slow_partner_urls"] = [
            (gettext("page.md5.box.download.scidb"), f"/scidb?doi={additional['scidb_info']['doi']}", gettext("common.md5.servers.no_browser_verification"), False)
        ] + additional["slow_partner_urls"]
        # Add line above the next item
        if len(additional["slow_partner_urls"]) > 1:
            additional["slow_partner_urls"][1] = (additional["slow_partner_urls"][1][0], additional["slow_partner_urls"][1][1], additional["slow_partner_urls"][1][2], True)
        additional["has_scidb"] = 1

    additional["ol_primary_linked_source_records"] = [source_record["source_record"] for source_record in aarecord["source_records"] if source_record["source_type"] == "ol_book_dicts_primary_linked"]
    additional["ol_is_primary_linked"] = len(additional["ol_primary_linked_source_records"]) > 0

    additional["table_row"] = {
        "title": aarecord["file_unified_data"]["title_best"] or additional["original_filename_best_name_only"],
        "author": aarecord["file_unified_data"]["author_best"],
        "publisher_and_edition": ", ".join(
            item
            for item in [
                aarecord["file_unified_data"]["publisher_best"],
                aarecord["file_unified_data"]["edition_varia_best"],
            ]
            if item != ""
        ),
        "year": aarecord["file_unified_data"]["year_best"],
        "languages": ", ".join(aarecord["file_unified_data"]["most_likely_language_codes"][0:3]),
        "extension": aarecord["file_unified_data"]["extension_best"],
        "sources": "/".join([s for s in ["🧬" if additional["has_scidb"] == 1 else "", "🚀" if additional["has_aa_downloads"] == 1 else "", *get_aarecord_sources(aarecord)] if s]),
        "filesize": allthethings.utils.format_filesize(aarecord["file_unified_data"]["filesize_best"]) if aarecord["file_unified_data"]["filesize_best"] > 0 else "",
        "content_type": md5_content_type_mapping[aarecord["file_unified_data"]["content_type_best"]],
        "id_name": "".join(
            [  # Note, not actually necessary to join, should be mutually exclusive.
                aarecord_id_split[1] if aarecord_id_split[0] in ["ia", "ol"] else "",
                gettext("page.md5.top_row.isbndb", id=aarecord_id_split[1]) if aarecord_id_split[0] == "isbndb" else "",
                gettext("page.md5.top_row.oclc", id=aarecord_id_split[1]) if aarecord_id_split[0] == "oclc" else "",
                gettext("page.md5.top_row.duxiu_ssid", id=aarecord_id_split[1]) if aarecord_id_split[0] == "duxiu_ssid" else "",
                gettext("page.md5.top_row.cadal_ssno", id=aarecord_id_split[1]) if aarecord_id_split[0] == "cadal_ssno" else "",
                gettext("page.md5.top_row.magzdb", id=aarecord_id_split[1]) if aarecord_id_split[0] == "magzdb" else "",
                gettext("page.md5.top_row.nexusstc", id=aarecord_id_split[1]) if aarecord_id_split[0] == "nexusstc" else "",
                gettext("page.md5.top_row.edsebk", id=aarecord_id_split[1]) if aarecord_id_split[0] == "edsebk" else "",
                gettext("page.md5.top_row.cerlalc", id=aarecord_id_split[1]) if aarecord_id_split[0] == "cerlalc" else "",
                gettext("page.md5.top_row.czech_oo42hcks", id=aarecord_id_split[1]) if aarecord_id_split[0] == "czech_oo42hcks" else "",
                gettext("page.md5.top_row.gbooks", id=aarecord_id_split[1]) if aarecord_id_split[0] == "gbooks" else "",
                gettext("page.md5.top_row.goodreads", id=aarecord_id_split[1]) if aarecord_id_split[0] == "goodreads" else "",
                gettext("page.md5.top_row.isbngrp", id=aarecord_id_split[1]) if aarecord_id_split[0] == "isbngrp" else "",
                gettext("page.md5.top_row.libby", id=aarecord_id_split[1]) if aarecord_id_split[0] == "libby" else "",
                gettext("page.md5.top_row.rgb", id=aarecord_id_split[1]) if aarecord_id_split[0] == "rgb" else "",
                gettext("page.md5.top_row.trantor", id=aarecord_id_split[1]) if aarecord_id_split[0] == "trantor" else "",
                gettext("page.md5.top_row.hathi", id=aarecord_id_split[1]) if aarecord_id_split[0] == "hathi" else "",
                "airitibooks" if aarecord_id_split[0] == "airitibooks" else "",  # TODO:TRANSLATE
                "bloomsbury" if aarecord_id_split[0] == "bloomsbury" else "",  # TODO:TRANSLATE
                "chinese_architecture" if aarecord_id_split[0] == "chinese_architecture" else "",  # TODO:TRANSLATE
                "hentai" if aarecord_id_split[0] == "hentai" else "",  # TODO:TRANSLATE
                "kulturpass" if aarecord_id_split[0] == "kulturpass" else "",  # TODO:TRANSLATE
                "huawen_library" if aarecord_id_split[0] == "huawen_library" else "",  # TODO:TRANSLATE
                "ptpress" if aarecord_id_split[0] == "ptpress" else "",  # TODO:TRANSLATE
                "sciencereading" if aarecord_id_split[0] == "sciencereading" else "",  # TODO:TRANSLATE
                "shukui" if aarecord_id_split[0] == "shukui" else "",  # TODO:TRANSLATE
                "sklib" if aarecord_id_split[0] == "sklib" else "",  # TODO:TRANSLATE
                "twlibrary" if aarecord_id_split[0] == "twlibrary" else "",  # TODO:TRANSLATE
                "wanfang" if aarecord_id_split[0] == "wanfang" else "",  # TODO:TRANSLATE
                "zjjd" if aarecord_id_split[0] == "zjjd" else "",  # TODO:TRANSLATE
                "CADAL Book Search UUID" if aarecord_id_split[0] == "cadal_books_search_uuid" else "",  # TODO:TRANSLATE
                "oclc_library" if aarecord_id_split[0] == "oclc_library" else "",  # TODO:TRANSLATE
                "motw" if aarecord_id_split[0] == "motw" else "",  # TODO:TRANSLATE
                "zhizhen" if aarecord_id_split[0] == "zhizhen" else "",  # TODO:TRANSLATE
            ]
        ),
        "filename": additional["original_filename_best"],
        "original_filename_additional": additional["original_filename_additional"][0:5],
        "title_additional": aarecord["file_unified_data"]["title_additional"][0:5],
        "author_additional": aarecord["file_unified_data"]["author_additional"][0:5],
        "publisher_additional": aarecord["file_unified_data"]["publisher_additional"][0:5],
        "edition_varia_additional": aarecord["file_unified_data"]["edition_varia_additional"][0:5],
        "extension_additional": aarecord["file_unified_data"]["extension_additional"][0:5],
        "year_additional": aarecord["file_unified_data"]["year_additional"][0:5],
    }

    additional["is_metadata"] = allthethings.utils.get_aarecord_id_prefix_is_metadata(aarecord_id_split[0])

    additional["top_box"] = {
        "meta_information": [
            item
            for item in [
                aarecord["file_unified_data"]["title_best"],
                aarecord["file_unified_data"]["author_best"],
                (aarecord["file_unified_data"]["stripped_description_best"])[0:100],
                aarecord["file_unified_data"]["publisher_best"],
                aarecord["file_unified_data"]["edition_varia_best"],
                additional["original_filename_best"],
            ]
            if item != ""
        ],
        "cover_missing_hue_deg": int(hashlib.md5(aarecord["id"].encode()).hexdigest(), 16) % 360,
        "cover_missing_pastel_color": allthethings.utils.pastel_colors[int(hashlib.md5(aarecord["id"].encode()).hexdigest(), 16) % len(allthethings.utils.pastel_colors)],
        "cover_url": cover_url,
        "top_row": ("✅ " if additional["ol_is_primary_linked"] else "")
        + ", ".join(
            item
            for item in [
                gettext("page.datasets.sources.metadata.header") if allthethings.utils.get_aarecord_id_prefix_is_metadata(aarecord_id_split[0]) else "",
                *additional["most_likely_language_names"][0:3],
                f".{additional['table_row']['extension']}" if len(additional["table_row"]["extension"]) > 0 else "",
                additional["table_row"]["sources"],
                additional["table_row"]["filesize"],
                additional["table_row"]["content_type"],
                additional["table_row"]["id_name"],
                additional["table_row"]["filename"],
            ]
            if item != ""
        ),
        "new_bottom_row": ("✅ " if additional["ol_is_primary_linked"] else "")
        + " · ".join(
            item
            for item in [
                gettext("page.datasets.sources.metadata.header") if allthethings.utils.get_aarecord_id_prefix_is_metadata(aarecord_id_split[0]) else "",
                *additional["most_likely_language_names"][0:3],
                additional["table_row"]["extension"].upper(),
                additional["table_row"]["filesize"],
                additional["table_row"]["year"],
                additional["table_row"]["content_type"],
                additional["table_row"]["sources"],
                additional["table_row"]["id_name"],
                # additional['table_row']['filename'],
            ]
            if item != ""
        ),
        "title": additional["table_row"]["title"],
        "publisher_and_edition": additional["table_row"]["publisher_and_edition"],
        "author": additional["table_row"]["author"],
        "freeform_fields": [
            item
            for item in [
                (gettext("page.md5.box.descr_title"), strip_description(aarecord["file_unified_data"]["stripped_description_best"])),
                *[(gettext("page.md5.box.alternative_filename"), row) for row in (additional["original_filename_additional"])],
                *[(gettext("page.md5.box.alternative_title"), row) for row in (aarecord["file_unified_data"]["title_additional"])],
                *[(gettext("page.md5.box.alternative_author"), row) for row in (aarecord["file_unified_data"]["author_additional"])],
                *[(gettext("page.md5.box.alternative_publisher"), row) for row in (aarecord["file_unified_data"]["publisher_additional"])],
                *[(gettext("page.md5.box.alternative_edition"), row) for row in (aarecord["file_unified_data"]["edition_varia_additional"])],
                *[(gettext("page.md5.box.alternative_extension"), row) for row in (aarecord["file_unified_data"]["extension_additional"])],
                *[(gettext("page.md5.box.metadata_comments_title"), strip_description(comment)) for comment in (aarecord["file_unified_data"]["comments_multiple"])],
                *[(gettext("page.md5.box.alternative_description"), row) for row in (aarecord["file_unified_data"]["stripped_description_additional"])],
                (gettext("page.md5.box.date_open_sourced_title"), aarecord["file_unified_data"]["added_date_best"]),
            ]
            if item[1] != ""
        ],
        "filepath_from_codes_parts": filepath_from_codes_parts,
    }

    return additional


def add_additional_to_aarecord(aarecord: EsHit) -> AarecordWithAdditional:
    return {**aarecord["_source"], "_score": (aarecord.get("_score") or 0.0), "additional": get_additional_for_aarecord(aarecord["_source"])}
