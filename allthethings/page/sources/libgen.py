"""Libgen (RS, Fiction, LI) source fetching functions."""

from typing import Iterable, Any, cast
import orjson
import re
import datetime
import collections
import traceback
import urllib.parse
import pymysql.cursors

from allthethings.page.types import (
    LgrsBookDict,
    LgliFileDict,
    LgliEdition,
    LgliDescriptionsMapped,
    CommentsDict,
)
from sqlalchemy.orm import Session
from allthethings.extensions import engine
import allthethings.utils

from allthethings.page.helpers import (
    normalize_doi,
    strip_description,
    get_bcp47_lang_codes,
    combine_bcp47_lang_codes,
    add_comments_to_dict,
)

# Global cache for libgenli element descriptions
libgenli_elem_descr_output: dict[int, dict[str, Any]] | None = None


def get_lgrsnf_book_dicts(session: Session, key: str, values: list[str]) -> list[LgrsBookDict]:
    if key not in ["id", "md5"]:
        raise Exception(f"Unsupported get_lgrsnf_book_dicts key: {key}")
    if len(values) == 0:
        return []

    lgrsnf_books = []
    try:
        cursor = allthethings.utils.get_cursor_ping(session)

        # Hack: we explicitly name all the fields, because otherwise some get overwritten below due to lowercasing the column names.
        cursor.execute(
            "SELECT lu.*, ld.descr, ld.toc, lh.crc32, lh.edonkey, lh.aich, lh.sha1, lh.tth, lh.torrent, lh.btih, lh.sha256, lh.ipfs_cid, lt.topic_descr, "
            f"lu.`{key}` AS requested_value "
            "FROM libgenrs_updated lu "
            "LEFT JOIN libgenrs_description ld ON lu.MD5 = ld.md5 "
            "LEFT JOIN libgenrs_hashes lh ON lu.MD5 = lh.md5 "
            "LEFT JOIN libgenrs_topics lt ON lu.Topic = lt.topic_id AND lt.lang = 'en'"
            f"WHERE lu.`{key}` IN %(ids)s",
            {"ids": values},
        )
        lgrsnf_books = cursor.fetchall()
    except Exception as err:
        print(f"Error in get_lgrsnf_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    lgrs_book_dicts: list[LgrsBookDict] = []
    for lgrsnf_book in lgrsnf_books:
        lgrs_book_dict: LgrsBookDict = cast(
            LgrsBookDict,
            {
                "requested_func": "get_lgrsnf_book_dicts",
                "requested_key": key,
                "requested_value": lgrsnf_book["requested_value"],
                "canonical_record_url": "TODO:ALL_META_RECORDS",
                "debug_url": f"/db/source_record/get_lgrsnf_book_dicts/{key}/{lgrsnf_book['requested_value']}.json.html",
                **dict((k.lower(), v) for k, v in dict(lgrsnf_book).items()),
            },
        )

        lgrs_book_dict["file_unified_data"] = allthethings.utils.make_file_unified_data()
        lgrs_book_dict["file_unified_data"]["extension_best"] = (lgrs_book_dict["extension"] or "").strip().lower()
        filepath = (lgrs_book_dict["locator"] or "").strip()
        if (filepath != "") and (lgrs_book_dict["file_unified_data"]["extension_best"] != "") and (not filepath.lower().endswith("." + lgrs_book_dict["file_unified_data"]["extension_best"])):
            filepath += "." + lgrs_book_dict["file_unified_data"]["extension_best"]
        allthethings.utils.add_identifier_unified(
            lgrs_book_dict["file_unified_data"],
            "filepath",
            allthethings.utils.prefix_filepath("lgrsnf", filepath).encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("filepath:") - 10].decode(errors="replace"),
        )
        lgrs_book_dict["file_unified_data"]["filesize_best"] = lgrs_book_dict["filesize"] or 0
        lgrs_book_dict["file_unified_data"]["title_best"] = (lgrs_book_dict["title"] or "").strip()
        lgrs_book_dict["file_unified_data"]["author_best"] = (lgrs_book_dict["author"] or "").strip()
        lgrs_book_dict["file_unified_data"]["publisher_best"] = (lgrs_book_dict["publisher"] or "").strip()
        lgrs_book_dict["file_unified_data"]["year_best"] = (lgrs_book_dict["year"] or "").strip()
        lgrs_book_dict["file_unified_data"]["comments_multiple"] = [
            s
            for s in [
                (lgrs_book_dict["commentary"] or "").strip(),
                " -- ".join([s for s in [(lgrs_book_dict["library"] or "").strip(), (lgrs_book_dict["issue"] or "").strip()] if s]),
            ]
            if s
        ]
        lgrs_book_dict["file_unified_data"]["stripped_description_best"] = strip_description(lgrs_book_dict.get("descr") or "")
        if (toc := strip_description(lgrs_book_dict.get("toc") or "")) != "":
            lgrs_book_dict["file_unified_data"]["stripped_description_additional"].append(toc)
        lgrs_book_dict["file_unified_data"]["language_codes"] = get_bcp47_lang_codes(lgrs_book_dict.get("language") or "")
        # lgrs_book_dict['file_unified_data']['cover_url_best'] = f"https://libgen.is/covers/{lgrs_book_dict['coverurl']}" if len(lgrs_book_dict.get('coverurl') or '') > 0 else ''

        if lgrs_book_dict["timeadded"] != "0000-00-00 00:00:00":
            if not isinstance(lgrs_book_dict["timeadded"], datetime.datetime):
                raise Exception(f"Unexpected {lgrs_book_dict['timeadded']=} for {lgrs_book_dict=}")
            lgrs_book_dict["file_unified_data"]["added_date_unified"] = {"date_lgrsnf_source": lgrs_book_dict["timeadded"].isoformat().split("T", 1)[0]}

        edition_varia_normalized = []
        if len((lgrs_book_dict.get("series") or "").strip()) > 0:
            edition_varia_normalized.append(lgrs_book_dict["series"].strip())
        if len((lgrs_book_dict.get("volume") or "").strip()) > 0:
            edition_varia_normalized.append(lgrs_book_dict["volume"].strip())
        if len((lgrs_book_dict.get("edition") or "").strip()) > 0:
            edition_varia_normalized.append(lgrs_book_dict["edition"].strip())
        if len((lgrs_book_dict.get("periodical") or "").strip()) > 0:
            edition_varia_normalized.append(lgrs_book_dict["periodical"].strip())
        if len((lgrs_book_dict.get("year") or "").strip()) > 0:
            edition_varia_normalized.append(lgrs_book_dict["year"].strip())
        lgrs_book_dict["file_unified_data"]["edition_varia_best"] = ", ".join(edition_varia_normalized)

        if (lgrs_book_dict["ipfs_cid"] or "") != "":
            lgrs_book_dict["file_unified_data"]["ipfs_infos"].append({"ipfs_cid": lgrs_book_dict["ipfs_cid"], "from": "lgrsnf"})

        if (lgrs_book_dict["visible"] or "") != "":
            lgrs_book_dict["file_unified_data"]["problems"].append(
                {
                    "type": "lgrsnf_visible",
                    "descr": lgrs_book_dict["visible"],
                    "only_if_no_partner_server": False,
                    "better_aarecord_id": f"md5:{lgrs_book_dict['generic'].lower()}" if lgrs_book_dict["generic"] else "",
                }
            )

        lgrs_book_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"

        allthethings.utils.add_identifier_unified(lgrs_book_dict["file_unified_data"], "lgrsnf", lgrs_book_dict["id"])
        # .lower() on md5 is okay here, we won't miss any fetches since collation is _ci.
        allthethings.utils.add_identifier_unified(lgrs_book_dict["file_unified_data"], "md5", lgrs_book_dict["md5"].lower())
        if (sha1 := (lgrs_book_dict["sha1"] or "").strip().lower()) != "":
            allthethings.utils.add_identifier_unified(lgrs_book_dict["file_unified_data"], "sha1", sha1)
        if (sha256 := (lgrs_book_dict["sha256"] or "").strip().lower()) != "":
            allthethings.utils.add_identifier_unified(lgrs_book_dict["file_unified_data"], "sha256", sha256)
        if (crc32 := (lgrs_book_dict["crc32"] or "").strip().lower()) != "":
            allthethings.utils.add_identifier_unified(lgrs_book_dict["file_unified_data"], "crc32", crc32)
        allthethings.utils.add_isbns_unified(lgrs_book_dict["file_unified_data"], lgrsnf_book["Identifier"].split(",") + lgrsnf_book["IdentifierWODash"].split(","))
        allthethings.utils.add_isbns_unified(
            lgrs_book_dict["file_unified_data"], allthethings.utils.get_isbnlike("\n".join([lgrs_book_dict.get("descr") or "", lgrs_book_dict.get("locator") or "", lgrs_book_dict.get("toc") or ""]))
        )
        # Lowercase it, because it's not consistent in casing.
        allthethings.utils.add_classification_unified(lgrs_book_dict["file_unified_data"], "lgrsnf_topic", (lgrs_book_dict.get("topic_descr") or "").lower())
        for name, unified_name in allthethings.utils.LGRS_TO_UNIFIED_IDENTIFIERS_MAPPING.items():
            if name in lgrs_book_dict:
                allthethings.utils.add_identifier_unified(lgrs_book_dict["file_unified_data"], unified_name, lgrs_book_dict[name])
        for name, unified_name in allthethings.utils.LGRS_TO_UNIFIED_CLASSIFICATIONS_MAPPING.items():
            if name in lgrs_book_dict:
                allthethings.utils.add_classification_unified(lgrs_book_dict["file_unified_data"], unified_name, lgrs_book_dict[name])

        lgrs_book_dict_comments: CommentsDict = {
            **allthethings.utils.COMMON_DICT_COMMENTS,
            "requested_func": (
                "before",
                [
                    "This is a Libgen.rs Non-Fiction record, augmented by Anna's Archive.",
                    "More details at https://annas-archive.li/datasets/lgrs",
                    "Most of these fields are explained at https://web.archive.org/web/20250303231041/https://wiki.mhut.org/content:bibliographic_data",
                    allthethings.utils.DICT_COMMENTS_NO_API_DISCLAIMER,
                ],
            ),
        }
        lgrs_book_dicts.append(add_comments_to_dict(lgrs_book_dict, lgrs_book_dict_comments))

    return lgrs_book_dicts


def get_lgrsfic_book_dicts(session: Session, key: str, values: list[str]) -> list[LgrsBookDict]:
    if key not in ["id", "md5"]:
        raise Exception(f"Unsupported get_lgrsfic_book_dicts key: {key}")
    if len(values) == 0:
        return []

    lgrsfic_books = []
    try:
        cursor = allthethings.utils.get_cursor_ping(session)

        # Hack: we explicitly name all the fields, because otherwise some get overwritten below due to lowercasing the column names.
        cursor.execute(
            "SELECT lf.*, lfd.Descr, lfh.crc32, lfh.edonkey, lfh.aich, lfh.sha1, lfh.tth, lfh.btih, lfh.sha256, lfh.ipfs_cid, "
            f"lf.`{key}` AS requested_value "
            "FROM libgenrs_fiction lf "
            "LEFT JOIN libgenrs_fiction_description lfd ON lf.MD5 = lfd.MD5 "
            "LEFT JOIN libgenrs_fiction_hashes lfh ON lf.MD5 = lfh.md5 "
            f"WHERE lf.`{key}` IN %(ids)s",
            {"ids": values},
        )
        lgrsfic_books = cursor.fetchall()
    except Exception as err:
        print(f"Error in get_lgrsfic_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    lgrs_book_dicts: list[LgrsBookDict] = []

    for lgrsfic_book in lgrsfic_books:
        lgrs_book_dict: LgrsBookDict = cast(
            LgrsBookDict,
            {
                "requested_func": "get_lgrsfic_book_dicts",
                "requested_key": key,
                "requested_value": lgrsfic_book["requested_value"],
                "canonical_record_url": "TODO:ALL_META_RECORDS",
                "debug_url": f"/db/source_record/get_lgrsfic_book_dicts/{key}/{lgrsfic_book['requested_value']}.json.html",
                **dict((k.lower(), v) for k, v in dict(lgrsfic_book).items()),
            },
        )

        lgrs_book_dict["file_unified_data"] = allthethings.utils.make_file_unified_data()
        lgrs_book_dict["file_unified_data"]["extension_best"] = (lgrs_book_dict["extension"] or "").strip().lower()
        filepath = (lgrs_book_dict["locator"] or "").strip()
        if (filepath != "") and (lgrs_book_dict["file_unified_data"]["extension_best"] != "") and (not filepath.lower().endswith("." + lgrs_book_dict["file_unified_data"]["extension_best"])):
            filepath += "." + lgrs_book_dict["file_unified_data"]["extension_best"]
        allthethings.utils.add_identifier_unified(
            lgrs_book_dict["file_unified_data"],
            "filepath",
            allthethings.utils.prefix_filepath("lgrsfic", filepath).encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("filepath:") - 10].decode(errors="replace"),
        )
        lgrs_book_dict["file_unified_data"]["filesize_best"] = lgrs_book_dict["filesize"] or 0
        lgrs_book_dict["file_unified_data"]["title_best"] = (lgrs_book_dict["title"] or "").strip()
        lgrs_book_dict["file_unified_data"]["author_best"] = (lgrs_book_dict["author"] or "").strip()
        lgrs_book_dict["file_unified_data"]["publisher_best"] = (lgrs_book_dict["publisher"] or "").strip()
        lgrs_book_dict["file_unified_data"]["year_best"] = (lgrs_book_dict["year"] or "").strip()
        lgrs_book_dict["file_unified_data"]["comments_multiple"] = [
            s
            for s in [
                (lgrs_book_dict["commentary"] or "").strip(),
                " -- ".join([s for s in [(lgrs_book_dict["library"] or "").strip(), (lgrs_book_dict["issue"] or "").strip()] if s]),
            ]
            if s
        ]
        lgrs_book_dict["file_unified_data"]["stripped_description_best"] = strip_description(lgrs_book_dict.get("descr") or "")
        lgrs_book_dict["file_unified_data"]["language_codes"] = get_bcp47_lang_codes(lgrs_book_dict.get("language") or "")
        # lgrs_book_dict['file_unified_data']['cover_url_best'] = f"https://libgen.is/fictioncovers/{lgrs_book_dict['coverurl']}" if len(lgrs_book_dict.get('coverurl') or '') > 0 else ''

        if lgrs_book_dict["timeadded"] != "0000-00-00 00:00:00":
            if not isinstance(lgrs_book_dict["timeadded"], datetime.datetime):
                raise Exception(f"Unexpected {lgrs_book_dict['timeadded']=} for {lgrs_book_dict=}")
            lgrs_book_dict["file_unified_data"]["added_date_unified"] = {"date_lgrsfic_source": lgrs_book_dict["timeadded"].isoformat().split("T", 1)[0]}

        edition_varia_normalized = []
        if len((lgrs_book_dict.get("series") or "").strip()) > 0:
            edition_varia_normalized.append(lgrs_book_dict["series"].strip())
        if len((lgrs_book_dict.get("edition") or "").strip()) > 0:
            edition_varia_normalized.append(lgrs_book_dict["edition"].strip())
        if len((lgrs_book_dict.get("year") or "").strip()) > 0:
            edition_varia_normalized.append(lgrs_book_dict["year"].strip())
        lgrs_book_dict["file_unified_data"]["edition_varia_best"] = ", ".join(edition_varia_normalized)

        if (lgrs_book_dict["ipfs_cid"] or "") != "":
            lgrs_book_dict["file_unified_data"]["ipfs_infos"].append({"ipfs_cid": lgrs_book_dict["ipfs_cid"], "from": "lgrsfic"})

        if (lgrs_book_dict["visible"] or "") != "":
            lgrs_book_dict["file_unified_data"]["problems"].append(
                {
                    "type": "lgrsfic_visible",
                    "descr": lgrs_book_dict["visible"],
                    "only_if_no_partner_server": False,
                    "better_aarecord_id": f"md5:{lgrs_book_dict['generic'].lower()}" if lgrs_book_dict["generic"] else "",
                }
            )

        lgrs_book_dict["file_unified_data"]["content_type_best"] = "book_fiction"

        allthethings.utils.add_identifier_unified(lgrs_book_dict["file_unified_data"], "lgrsfic", lgrs_book_dict["id"])
        # .lower() on md5 is okay here, we won't miss any fetches since collation is _ci.
        allthethings.utils.add_identifier_unified(lgrs_book_dict["file_unified_data"], "md5", lgrs_book_dict["md5"].lower())
        if (sha1 := (lgrs_book_dict["sha1"] or "").strip().lower()) != "":
            allthethings.utils.add_identifier_unified(lgrs_book_dict["file_unified_data"], "sha1", sha1)
        if (sha256 := (lgrs_book_dict["sha256"] or "").strip().lower()) != "":
            allthethings.utils.add_identifier_unified(lgrs_book_dict["file_unified_data"], "sha256", sha256)
        if (crc32 := (lgrs_book_dict["crc32"] or "").strip().lower()) != "":
            allthethings.utils.add_identifier_unified(lgrs_book_dict["file_unified_data"], "crc32", crc32)
        allthethings.utils.add_isbns_unified(lgrs_book_dict["file_unified_data"], lgrsfic_book["Identifier"].split(","))
        allthethings.utils.add_isbns_unified(lgrs_book_dict["file_unified_data"], allthethings.utils.get_isbnlike("\n".join([lgrs_book_dict.get("descr") or "", lgrs_book_dict.get("locator") or ""])))
        for name, unified_name in allthethings.utils.LGRS_TO_UNIFIED_IDENTIFIERS_MAPPING.items():
            if name in lgrs_book_dict:
                allthethings.utils.add_identifier_unified(lgrs_book_dict["file_unified_data"], unified_name, lgrs_book_dict[name])
        for name, unified_name in allthethings.utils.LGRS_TO_UNIFIED_CLASSIFICATIONS_MAPPING.items():
            if name in lgrs_book_dict:
                allthethings.utils.add_classification_unified(lgrs_book_dict["file_unified_data"], unified_name, lgrs_book_dict[name])

        lgrs_book_dict_comments: CommentsDict = {
            **allthethings.utils.COMMON_DICT_COMMENTS,
            "requested_func": (
                "before",
                [
                    "This is a Libgen.rs Fiction record, augmented by Anna's Archive.",
                    "More details at https://annas-archive.li/datasets/lgrs",
                    "Most of these fields are explained at https://web.archive.org/web/20250303231041/https://wiki.mhut.org/content:bibliographic_data",
                    allthethings.utils.DICT_COMMENTS_NO_API_DISCLAIMER,
                ],
            ),
        }
        lgrs_book_dicts.append(add_comments_to_dict(lgrs_book_dict, lgrs_book_dict_comments))

    return lgrs_book_dicts


libgenli_elem_descr_output: dict[int, dict[str, Any]] | None = None


def libgenli_elem_descr(conn: Any) -> dict[int, dict[str, Any]]:
    global libgenli_elem_descr_output
    if libgenli_elem_descr_output is None:
        cursor = allthethings.utils.get_cursor_ping_conn(conn)
        cursor.execute("SELECT * FROM libgenli_elem_descr LIMIT 10000")
        all_descr = cursor.fetchall()

        output = {}
        for descr in all_descr:
            output[descr["key"]] = dict(descr)
        libgenli_elem_descr_output = output
    return libgenli_elem_descr_output


def lgli_normalize_meta_field(field_name: str) -> str:
    return field_name.lower().replace(" ", "").replace("-", "").replace(".", "").replace("/", "").replace("(", "").replace(")", "")


def lgli_map_descriptions(descriptions: Iterable[dict[str, Any]]) -> LgliDescriptionsMapped:
    descrs_mapped: LgliDescriptionsMapped = {}
    for descr in descriptions:
        normalized_base_field = lgli_normalize_meta_field(descr["meta"]["name_en"])
        normalized_base_field_meta = "///" + normalized_base_field
        if normalized_base_field_meta not in descrs_mapped:
            meta_dict_comments: CommentsDict = {
                "link_pattern": ("after", ["Relative links are relative to the Libgen.li domains, e.g. https://libgen.li"]),
            }
            descrs_mapped[normalized_base_field_meta] = {
                "libgenli": add_comments_to_dict({k: v for k, v in descr["meta"].items() if v and v != "" and v != 0}, meta_dict_comments),
            }
            if normalized_base_field in allthethings.utils.LGLI_IDENTIFIERS:
                descrs_mapped[normalized_base_field_meta]["annas_archive"] = allthethings.utils.LGLI_IDENTIFIERS[normalized_base_field]
            # LGLI_IDENTIFIERS and LGLI_CLASSIFICATIONS are non-overlapping
            if normalized_base_field in allthethings.utils.LGLI_CLASSIFICATIONS:
                descrs_mapped[normalized_base_field_meta]["annas_archive"] = allthethings.utils.LGLI_CLASSIFICATIONS[normalized_base_field]
        if normalized_base_field in descrs_mapped:
            descrs_mapped[normalized_base_field].append(descr["value"])
        else:
            descrs_mapped[normalized_base_field] = [descr["value"]]
        for i in [1, 2, 3]:
            add_field_name = f"name_add{i}_en"
            add_field_value = f"value_add{i}"
            if len(descr["meta"][add_field_name]) > 0:
                normalized_add_field = normalized_base_field + "_" + lgli_normalize_meta_field(descr["meta"][add_field_name])
                if normalized_add_field in descrs_mapped:
                    descrs_mapped[normalized_add_field].append(descr[add_field_value])
                else:
                    descrs_mapped[normalized_add_field] = [descr[add_field_value]]
        if len(descr.get("publisher_title") or "") > 0:
            normalized_base_field = "publisher_title"
            normalized_base_field_meta = "///" + normalized_base_field
            if normalized_base_field_meta not in descrs_mapped:
                descrs_mapped[normalized_base_field_meta] = "Publisher title is a virtual field added by Anna's Archive based on the `publishers` table and the value of `publisherid`."
            if normalized_base_field in descrs_mapped:
                descrs_mapped[normalized_base_field].append(descr["publisher_title"])
            else:
                descrs_mapped[normalized_base_field] = [descr["publisher_title"]]

    return descrs_mapped


def get_lgli_file_dicts_fetch_data(session: Session, key: str, values: list[str]) -> list[LgliFileDict]:
    """
    Fetches all the needed data from the DB and emulates the SQLAlchemy normalized format
    """

    if key not in ["f_id", "md5"]:
        raise Exception(f"Unsupported get_lgli_file_dicts_fetch_data key: {key}")

    cursor = allthethings.utils.get_cursor_ping(session)
    cursor.execute(
        f"SELECT *, {key} as requested_value FROM libgenli_files ls " f"WHERE `{key}` IN %(values)s",  # key is not controlled by the user, so it's fine to use fstrings here
        {"values": values},
    )
    lgli_files_c = cursor.fetchall()
    if len(lgli_files_c) > 0:
        file_ids = [file["f_id"] for file in lgli_files_c]

        # libgenli_files_add_descr 'selectin' join
        cursor.execute("SELECT `key`, value, value_add1, value_add2, value_add3, f_id FROM libgenli_files_add_descr " "WHERE f_id IN %(file_ids)s", {"file_ids": file_ids})
        file_add_descr_rows = cursor.fetchall()
        for file in lgli_files_c:
            file["add_descrs"] = []
            for add_descr in file_add_descr_rows:
                if file["f_id"] == add_descr["f_id"]:
                    file["add_descrs"].append(add_descr)

        # libgenli_editions 'selectin' join
        # series.issn_add_descrs: (LibgenliSeries.s_id == LibgenliSeriesAddDescr.s_id) & (LibgenliSeriesAddDescr.key == 501)
        cursor.execute(
            "SELECT le.*, ls.title AS ls__title, ls.publisher AS ls__publisher, ls.volume AS ls__volume, ls.volume_name AS ls__volume_name, lsad.value AS lsad__value, lef.f_id AS editions_to_file_id "
            "FROM libgenli_editions le "
            "INNER JOIN libgenli_editions_to_files lef ON le.e_id = lef.e_id "
            "LEFT JOIN libgenli_series ls ON ls.s_id = le.issue_s_id "
            "LEFT JOIN libgenli_series_add_descr lsad ON ls.s_id = lsad.s_id AND lsad.`key` = 501 "
            "WHERE lef.f_id IN %(file_ids)s",
            {"file_ids": file_ids},
        )
        editions_rows = cursor.fetchall()
        editions_ids = [edition["e_id"] for edition in editions_rows]

        file_id_to_editions = {}
        for edition in editions_rows:
            f_id = edition["editions_to_file_id"]
            if f_id not in file_id_to_editions:
                file_id_to_editions[f_id] = []
            file_id_to_editions[f_id].append(edition)

        # no need to fetch editions' add_descr if no 'editions' were found
        if len(editions_rows) <= 0:
            edition_id_to_add_descr = {}
        else:
            # ligenli_editions_add_descr 'selectin' join
            # relationship.primaryjoin: (remote(LibgenliEditionsAddDescr.value) == foreign(LibgenliPublishers.p_id)) & (LibgenliEditionsAddDescr.key == 308)
            cursor.execute(
                "SELECT `lead`.`key`, `lead`.value, `lead`.value_add1, `lead`.value_add2, `lead`.value_add3, lp.title as publisher_title, e_id "
                "FROM libgenli_editions_add_descr `lead` "
                "LEFT JOIN libgenli_publishers lp ON lp.p_id = `lead`.value "
                "WHERE e_id IN %(editions_ids)s AND `lead`.key = 308",
                {"editions_ids": editions_ids},
            )
            editions_add_descr_rows = cursor.fetchall()

            edition_id_to_add_descr = {}
            for edition_add_descr in editions_add_descr_rows:
                e_id = edition_add_descr["e_id"]
                if e_id not in edition_id_to_add_descr:
                    edition_id_to_add_descr[e_id] = []
                edition_id_to_add_descr[e_id].append(edition_add_descr)

        for edition in editions_rows:
            edition["add_descrs"] = []
            add_descrs = edition_id_to_add_descr.get(edition["e_id"]) or []
            for e_add_descr in add_descrs:
                if len(e_add_descr["publisher_title"]) > 0:
                    e_add_descr["publisher"] = [{"title": e_add_descr["publisher_title"]}]
                edition["add_descrs"].append(e_add_descr)

        # normalize all rows into dicts
        for file_row in lgli_files_c:
            for add_descr in file_row["add_descrs"]:
                # remove helper f_id field
                add_descr.pop("f_id")

            file_row["editions"] = []
            editions_for_this_file = file_id_to_editions.get(file_row["f_id"]) or []
            for edition_row in editions_for_this_file:
                edition_row_copy = {
                    "issue_s_id": edition_row["issue_s_id"],
                    "e_id": edition_row["e_id"],
                    "libgen_topic": edition_row["libgen_topic"],
                    "type": edition_row["type"],
                    "series_name": edition_row["series_name"],
                    "title": edition_row["title"],
                    "title_add": edition_row["title_add"],
                    "author": edition_row["author"],
                    "publisher": edition_row["publisher"],
                    "city": edition_row["city"],
                    "edition": edition_row["edition"],
                    "year": edition_row["year"],
                    "month": edition_row["month"],
                    "day": edition_row["day"],
                    "pages": edition_row["pages"],
                    "editions_add_info": edition_row["editions_add_info"],
                    "cover_url": edition_row["cover_url"],
                    "cover_exists": edition_row["cover_exists"],
                    "issue_number_in_year": edition_row["issue_number_in_year"],
                    "issue_year_number": edition_row["issue_year_number"],
                    "issue_number": edition_row["issue_number"],
                    "issue_volume": edition_row["issue_volume"],
                    "issue_split": edition_row["issue_split"],
                    "issue_total_number": edition_row["issue_total_number"],
                    "issue_first_page": edition_row["issue_first_page"],
                    "issue_last_page": edition_row["issue_last_page"],
                    "issue_year_end": edition_row["issue_year_end"],
                    "issue_month_end": edition_row["issue_month_end"],
                    "issue_day_end": edition_row["issue_day_end"],
                    "issue_closed": edition_row["issue_closed"],
                    "doi": edition_row["doi"],
                    # 'full_text': edition_row['full_text'],
                    "time_added": edition_row["time_added"],
                    "time_last_modified": edition_row["time_last_modified"],
                    "visible": edition_row["visible"],
                    "editable": edition_row["editable"],
                    "uid": edition_row["uid"],
                    "commentary": edition_row["commentary"],
                    "add_descrs": edition_row["add_descrs"],
                }

                if edition_row["ls__title"] is not None:
                    edition_row_copy["series"] = {
                        "title": edition_row["ls__title"],
                        "publisher": edition_row["ls__publisher"],
                        "volume": edition_row["ls__volume"],
                        "volume_name": edition_row["ls__volume_name"],
                        "issn_add_descrs": [{"value": edition_row["lsad__value"]}],
                    }
                else:
                    edition_row_copy["series"] = None

                file_row["editions"].append(edition_row_copy)
    return lgli_files_c


# See https://libgen.li/community/app.php/article/new-database-structure-published-o%CF%80y6%D0%BB%D0%B8%C4%B8o%D0%B2a%D0%BDa-%D0%BDo%D0%B2a%D1%8F-c%D1%82py%C4%B8%D1%82ypa-6a%D0%B7%C6%85i-%D0%B4a%D0%BD%D0%BD%C6%85ix
def get_lgli_file_dicts(session: Session, key: str, values: list[str]) -> list[LgliFileDict]:
    if key not in ["f_id", "md5"]:
        raise Exception(f"Unsupported get_lgli_file_dicts key: {key}")
    if len(values) == 0:
        return []

    description_metadata = libgenli_elem_descr(session.connection())
    lgli_files = get_lgli_file_dicts_fetch_data(session, key, values)

    lgli_file_dicts: list[LgliFileDict] = []
    for lgli_file in lgli_files:
        lgli_file_dict: LgliFileDict = {
            "requested_func": "get_lgli_file_dicts",
            "requested_key": key,
            "requested_value": lgli_file["requested_value"],
            "canonical_record_url": "TODO:ALL_META_RECORDS",
            "debug_url": f"/db/source_record/get_lgli_file_dicts/{key}/{lgli_file['requested_value']}.json.html",
            **cast(Any, lgli_file),
        }

        lgli_file_descriptions_dict = [{**descr, "meta": description_metadata[descr["key"]]} for descr in lgli_file["add_descrs"]]
        lgli_file_dict["descriptions_mapped"] = lgli_map_descriptions(lgli_file_descriptions_dict)

        allthethings.utils.init_identifiers_and_classification_unified(lgli_file_dict)
        allthethings.utils.add_identifier_unified(lgli_file_dict, "lgli", lgli_file_dict["f_id"])
        allthethings.utils.add_identifier_unified(lgli_file_dict, "md5", lgli_file_dict["md5"].lower())
        allthethings.utils.add_isbns_unified(lgli_file_dict, allthethings.utils.get_isbnlike(lgli_file_dict["locator"]))
        lgli_file_dict["scimag_archive_path_decoded"] = urllib.parse.unquote(lgli_file_dict["scimag_archive_path"].replace("\\", "/"))
        potential_doi_scimag_archive_path = lgli_file_dict["scimag_archive_path_decoded"]
        if potential_doi_scimag_archive_path.endswith(".pdf"):
            potential_doi_scimag_archive_path = potential_doi_scimag_archive_path[: -len(".pdf")]
        potential_doi_scimag_archive_path = normalize_doi(potential_doi_scimag_archive_path)
        if potential_doi_scimag_archive_path != "":
            allthethings.utils.add_identifier_unified(lgli_file_dict, "doi", potential_doi_scimag_archive_path)

        if lgli_file_dict["libgen_id"] > 0:
            allthethings.utils.add_identifier_unified(lgli_file_dict, "lgli_libgen_id", lgli_file_dict["libgen_id"])
        if lgli_file_dict["fiction_id"] > 0:
            allthethings.utils.add_identifier_unified(lgli_file_dict, "lgli_fiction_id", lgli_file_dict["fiction_id"])
        if lgli_file_dict["fiction_rus_id"] > 0:
            allthethings.utils.add_identifier_unified(lgli_file_dict, "lgli_fiction_rus_id", lgli_file_dict["fiction_rus_id"])
        if lgli_file_dict["comics_id"] > 0:
            allthethings.utils.add_identifier_unified(lgli_file_dict, "lgli_comics_id", lgli_file_dict["comics_id"])
        if lgli_file_dict["scimag_id"] > 0:
            allthethings.utils.add_identifier_unified(lgli_file_dict, "lgli_scimag_id", lgli_file_dict["scimag_id"])
        if lgli_file_dict["standarts_id"] > 0:
            allthethings.utils.add_identifier_unified(lgli_file_dict, "lgli_standarts_id", lgli_file_dict["standarts_id"])
        if lgli_file_dict["magz_id"] > 0:
            allthethings.utils.add_identifier_unified(lgli_file_dict, "lgli_magz_id", lgli_file_dict["magz_id"])

        lgli_file_dict["file_unified_data"] = allthethings.utils.make_file_unified_data()
        lgli_file_dict["file_unified_data"]["extension_best"] = (lgli_file_dict.get("extension") or "").strip().lower()
        locator_filepath = (lgli_file_dict["locator"] or "").strip()
        if (
            (locator_filepath != "")
            and (lgli_file_dict["file_unified_data"]["extension_best"] != "")
            and (not locator_filepath.lower().endswith("." + lgli_file_dict["file_unified_data"]["extension_best"]))
        ):
            locator_filepath += "." + lgli_file_dict["file_unified_data"]["extension_best"]
        for filepath in [
            s
            for s in [
                *[allthethings.utils.prefix_filepath("lgli", locator_filepath)],
                *[allthethings.utils.prefix_filepath("lgli", filename.strip()) for filename in ((lgli_file_dict["descriptions_mapped"] or {}).get("library_filename") or [])],
            ]
            if s
        ]:
            allthethings.utils.add_identifier_unified(
                lgli_file_dict, "filepath", filepath.encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("filepath:") - 10].decode(errors="replace")
            )

        lgli_file_dict["editions_all"] = []
        for edition in lgli_file["editions"]:
            edition_dict: LgliEdition = {
                **edition,  # originally: **edition.to_dict()
                "issue_series_title": edition["series"]["title"] if edition["series"] else "",
                "issue_series_publisher": edition["series"]["publisher"] if edition["series"] else "",
                "issue_series_volume_number": edition["series"]["volume"] if edition["series"] else "",
                "issue_series_volume_name": edition["series"]["volume_name"] if edition["series"] else "",
                "issue_series_issn": edition["series"]["issn_add_descrs"][0]["value"] if edition["series"] and edition["series"]["issn_add_descrs"] else "",
            }

            # These would not be included in the SQLAlchemy to_dict()
            # these fields were used to build the normalized (nested) dicts
            del edition_dict["add_descrs"]
            del edition_dict["series"]

            edition_dict["descriptions_mapped"] = lgli_map_descriptions(
                {
                    **descr,
                    "meta": description_metadata[descr["key"]],
                    "publisher_title": descr["publisher"][0]["title"] if len(descr["publisher"]) > 0 else "",
                }
                for descr in edition["add_descrs"]
            )
            edition_dict["authors_normalized"] = edition_dict["author"].strip()
            if len(edition_dict["authors_normalized"]) == 0 and len(edition_dict["descriptions_mapped"].get("author") or []) > 0:
                edition_dict["authors_normalized"] = ", ".join(author.strip() for author in edition_dict["descriptions_mapped"]["author"])

            edition_dict["cover_url_guess"] = edition_dict["cover_url"]
            coverurls = edition_dict["descriptions_mapped"].get("coverurl") or []
            if (len(coverurls) > 0) and (len(coverurls[0]) > 0):
                edition_dict["cover_url_guess"] = coverurls[0]
            if edition_dict["cover_exists"] > 0:
                edition_dict["cover_url_guess"] = f"https://libgen.li/editioncovers/{(edition_dict['e_id'] // 1000) * 1000}/{edition_dict['e_id']}.jpg"

            issue_other_fields = dict((key, edition_dict[key]) for key in allthethings.utils.LGLI_ISSUE_OTHER_FIELDS if edition_dict[key] not in ["", "0", 0, None])
            if len(issue_other_fields) > 0:
                edition_dict["issue_other_fields_json"] = allthethings.utils.nice_json(issue_other_fields)
            standard_info_fields = dict(
                (key, edition_dict["descriptions_mapped"][key]) for key in allthethings.utils.LGLI_STANDARD_INFO_FIELDS if edition_dict["descriptions_mapped"].get(key) not in ["", "0", 0, None]
            )
            if len(standard_info_fields) > 0:
                edition_dict["standard_info_fields_json"] = allthethings.utils.nice_json(standard_info_fields)
            date_info_fields = dict(
                (key, edition_dict["descriptions_mapped"][key]) for key in allthethings.utils.LGLI_DATE_INFO_FIELDS if edition_dict["descriptions_mapped"].get(key) not in ["", "0", 0, None]
            )
            if len(date_info_fields) > 0:
                edition_dict["date_info_fields_json"] = allthethings.utils.nice_json(date_info_fields)

            issue_series_title_normalized = []
            if len((edition_dict["issue_series_title"] or "").strip()) > 0:
                issue_series_title_normalized.append(edition_dict["issue_series_title"].strip())
            if len((edition_dict["issue_series_volume_name"] or "").strip()) > 0:
                issue_series_title_normalized.append(edition_dict["issue_series_volume_name"].strip())
            if len((edition_dict["issue_series_volume_number"] or "").strip()) > 0:
                issue_series_title_normalized.append("Volume " + edition_dict["issue_series_volume_number"].strip())
            elif len((issue_other_fields.get("issue_year_number") or "").strip()) > 0:
                issue_series_title_normalized.append("#" + issue_other_fields["issue_year_number"].strip())
            edition_dict["issue_series_title_normalized"] = ", ".join(issue_series_title_normalized) if len(issue_series_title_normalized) > 0 else ""

            publisher_titles = edition_dict["descriptions_mapped"].get("publisher_title") or []
            edition_dict["publisher_normalized"] = ""
            if len((edition_dict["publisher"] or "").strip()) > 0:
                edition_dict["publisher_normalized"] = edition_dict["publisher"].strip()
            elif len(publisher_titles) > 0 and len(publisher_titles[0].strip()) > 0:
                edition_dict["publisher_normalized"] = publisher_titles[0].strip()
            elif len((edition_dict["issue_series_publisher"] or "").strip()) > 0:
                edition_dict["publisher_normalized"] = edition_dict["issue_series_publisher"].strip()
                if len((edition_dict["issue_series_issn"] or "").strip()) > 0:
                    edition_dict["publisher_normalized"] += " (ISSN " + edition_dict["issue_series_issn"].strip() + ")"

            date_normalized = []
            if len((edition_dict["year"] or "").strip()) > 0:
                date_normalized.append(edition_dict["year"].strip())
            if len((edition_dict["month"] or "").strip()) > 0:
                date_normalized.append(edition_dict["month"].strip())
            if len((edition_dict["day"] or "").strip()) > 0:
                date_normalized.append(edition_dict["day"].strip())
            edition_dict["date_normalized"] = " ".join(date_normalized)

            edition_varia_normalized = []
            if len((edition_dict["issue_series_title_normalized"] or "").strip()) > 0:
                edition_varia_normalized.append(edition_dict["issue_series_title_normalized"].strip())
            if len((edition_dict["issue_number"] or "").strip()) > 0:
                edition_varia_normalized.append("#" + edition_dict["issue_number"].strip())
            if len((edition_dict["issue_year_number"] or "").strip()) > 0:
                edition_varia_normalized.append("#" + edition_dict["issue_year_number"].strip())
            if len((edition_dict["issue_volume"] or "").strip()) > 0:
                edition_varia_normalized.append(edition_dict["issue_volume"].strip())
            if (len((edition_dict["issue_first_page"] or "").strip()) > 0) or (len((edition_dict["issue_last_page"] or "").strip()) > 0):
                edition_varia_normalized.append("pages " + (edition_dict["issue_first_page"] or "").strip() + "-" + (edition_dict["issue_last_page"] or "").strip())
            if len((edition_dict["series_name"] or "").strip()) > 0:
                edition_varia_normalized.append(edition_dict["series_name"].strip())
            if len((edition_dict["edition"] or "").strip()) > 0:
                edition_varia_normalized.append(edition_dict["edition"].strip())
            if len((edition_dict["date_normalized"] or "").strip()) > 0:
                edition_varia_normalized.append(edition_dict["date_normalized"].strip())
            edition_dict["edition_varia_normalized"] = ", ".join(edition_varia_normalized)

            language_codes = [get_bcp47_lang_codes(language_code) for language_code in (edition_dict["descriptions_mapped"].get("language") or [])]
            edition_dict["language_codes"] = combine_bcp47_lang_codes(language_codes)
            languageoriginal_codes = [get_bcp47_lang_codes(language_code) for language_code in (edition_dict["descriptions_mapped"].get("languageoriginal") or [])]
            edition_dict["languageoriginal_codes"] = combine_bcp47_lang_codes(languageoriginal_codes)

            allthethings.utils.init_identifiers_and_classification_unified(edition_dict)
            allthethings.utils.add_identifier_unified(edition_dict, "doi", edition_dict["doi"].lower())
            for key, values in edition_dict["descriptions_mapped"].items():
                if key in allthethings.utils.LGLI_IDENTIFIERS:
                    for value in values:
                        allthethings.utils.add_identifier_unified(edition_dict, allthethings.utils.LGLI_IDENTIFIERS_MAPPING.get(key, key), value)
            for key, values in edition_dict["descriptions_mapped"].items():
                if key in allthethings.utils.LGLI_CLASSIFICATIONS:
                    for value in values:
                        allthethings.utils.add_classification_unified(edition_dict, allthethings.utils.LGLI_CLASSIFICATIONS_MAPPING.get(key, key), value)
            allthethings.utils.add_isbns_unified(edition_dict, edition_dict["descriptions_mapped"].get("isbn") or [])
            allthethings.utils.add_isbns_unified(edition_dict, allthethings.utils.get_isbnlike("\n".join(edition_dict["descriptions_mapped"].get("description") or [])))
            if len((edition_dict["issue_series_issn"] or "").strip()) > 0:
                allthethings.utils.add_issn_unified(edition_dict, edition_dict["issue_series_issn"].strip())

            edition_dict["stripped_description_normalized"] = ""
            if len(edition_dict["descriptions_mapped"].get("description") or []) > 0:
                edition_dict["stripped_description_normalized"] = strip_description("\n\n".join(edition_dict["descriptions_mapped"]["description"]))

            edition_dict["edition_type_full"] = allthethings.utils.LGLI_EDITION_TYPE_MAPPING.get(edition_dict["type"], "")

            edition_dict_comments: CommentsDict = {
                **allthethings.utils.COMMON_DICT_COMMENTS,
                "editions": (
                    "before",
                    [
                        "Files can be associated with zero or more editions."
                        "Sometimes it corresponds to a particular physical version of a book (similar to ISBN records, or 'editions' in Open Library), but it may also represent a chapter in a periodical (more specific than a single book), or a collection of multiple books (more general than a single book). However, in practice, in most cases files only have a single edition.",
                        "Note that while usually there is only one 'edition' associated with a file, it is common to have multiple files associated with an edition. For example, different people might have scanned a book.",
                    ],
                ),
                "issue_series_title": ("before", ["The `issue_series_*` fields were loaded from the `series` table using `issue_s_id`."]),
                "authors_normalized": ("before", ["Anna's Archive best guess at the authors, based on the regular `author` field and `author` from `descriptions_mapped`."]),
                "cover_url_guess": ("before", ["Anna's Archive best guess at the full URL to the cover image on libgen.li, for this specific edition."]),
                "issue_series_title_normalized": (
                    "before",
                    [
                        "Anna's Archive version of the 'issue_series_title', 'issue_series_volume_name', 'issue_series_volume_number', and 'issue_year_number' fields; combining them into a single field for display and search."
                    ],
                ),
                "publisher_normalized": (
                    "before",
                    [
                        "Anna's Archive version of the 'publisher', 'publisher_title_first', 'issue_series_publisher', and 'issue_series_issn' fields; combining them into a single field for display and search."
                    ],
                ),
                "date_normalized": ("before", ["Anna's Archive combined version of the 'year', 'month', and 'day' fields."]),
                "edition_varia_normalized": (
                    "before",
                    [
                        "Anna's Archive version of the 'issue_series_title_normalized', 'issue_number', 'issue_year_number', 'issue_volume', 'issue_first_page', 'issue_last_page', 'series_name', 'edition', and 'date_normalized' fields; combining them into a single field for display and search."
                    ],
                ),
                "language_codes": ("before", ["Anna's Archive version of the 'language' field, where we attempted to parse them into BCP 47 tags."]),
                "languageoriginal_codes": ("before", ["Same as 'language_codes' but for the 'languageoriginal' field, which contains the original language if the work is a translation."]),
                "edition_type_full": ("after", ["Anna's Archive expansion of the `type` field in the edition, based on the `descr_elems` table."]),
            }
            lgli_file_dict["editions_all"].append(add_comments_to_dict(edition_dict, edition_dict_comments))

        lgli_file_dict["editions"] = lgli_file_dict["editions_all"][0:5]

        lgli_file_dict["file_unified_data"]["filesize_best"] = lgli_file_dict.get("filesize") or 0

        lgli_file_dict["file_unified_data"]["title_best"] = (lgli_file_dict["editions"][0]["title"] or "").strip() if len(lgli_file_dict["editions"]) == 1 else ""
        lgli_file_dict["file_unified_data"]["title_additional"] = [(edition["title"] or "").strip() for edition in lgli_file_dict["editions"]]
        lgli_file_dict["file_unified_data"]["title_additional"] = [
            title.strip() for edition in lgli_file_dict["editions"] for title in (edition["descriptions_mapped"].get("maintitleonoriginallanguage") or [])
        ]
        lgli_file_dict["file_unified_data"]["title_additional"] = [
            title.strip() for edition in lgli_file_dict["editions"] for title in (edition["descriptions_mapped"].get("maintitleonenglishtranslate") or [])
        ]

        lgli_file_dict["file_unified_data"]["author_best"] = lgli_file_dict["editions"][0]["authors_normalized"] if len(lgli_file_dict["editions"]) == 1 else ""
        lgli_file_dict["file_unified_data"]["author_additional"] = [edition["authors_normalized"] for edition in lgli_file_dict["editions"]]

        lgli_file_dict["file_unified_data"]["publisher_best"] = lgli_file_dict["editions"][0]["publisher_normalized"] if len(lgli_file_dict["editions"]) == 1 else ""
        lgli_file_dict["file_unified_data"]["publisher_additional"] = [edition["publisher_normalized"] for edition in lgli_file_dict["editions"]]

        lgli_file_dict["file_unified_data"]["edition_varia_best"] = lgli_file_dict["editions"][0]["edition_varia_normalized"] if len(lgli_file_dict["editions"]) == 1 else ""
        lgli_file_dict["file_unified_data"]["edition_varia_additional"] = [edition["edition_varia_normalized"] for edition in lgli_file_dict["editions"]]

        lgli_file_dict["file_unified_data"]["year_best"] = (lgli_file_dict["editions"][0]["year"] or "").strip() if len(lgli_file_dict["editions"]) == 1 else ""
        if lgli_file_dict["file_unified_data"]["year_best"] == "":
            lgli_file_dict["file_unified_data"]["year_best"] = (lgli_file_dict["editions"][0]["issue_year_number"] or "").strip() if len(lgli_file_dict["editions"]) == 1 else ""
        lgli_file_dict["file_unified_data"]["year_additional"] = [(edition["year"] or "").strip() for edition in lgli_file_dict["editions"]] + [
            (edition["issue_year_number"] or "").strip() for edition in lgli_file_dict["editions"]
        ]

        lgli_file_dict["file_unified_data"]["stripped_description_best"] = lgli_file_dict["editions"][0]["stripped_description_normalized"] if len(lgli_file_dict["editions"]) == 1 else ""
        lgli_file_dict["file_unified_data"]["stripped_description_additional"] = [edition["stripped_description_normalized"] for edition in lgli_file_dict["editions"]]

        lgli_file_dict["file_unified_data"]["comments_multiple"] = [
            s
            for s in [
                " -- ".join(
                    [
                        s
                        for s in [
                            *(lgli_file_dict.get("descriptions_mapped") or {}).get("descriptions_mapped.library", []),
                            *lgli_file_dict.get("descriptions_mapped", {}).get("descriptions_mapped.library_issue", []),
                        ]
                        if s
                    ]
                ),
                *[(edition.get("editions_add_info") or "").strip() for edition in lgli_file_dict["editions"]],
                *[(edition.get("commentary") or "").strip() for edition in lgli_file_dict["editions"]],
                *[note.strip() for edition in lgli_file_dict["editions"] for note in (((lgli_file_dict or {}).get("descriptions_mapped") or {}).get("descriptions_mapped.notes") or [])],
            ]
            if s
        ]

        lgli_file_dict["file_unified_data"]["language_codes"] = combine_bcp47_lang_codes([edition["language_codes"] for edition in lgli_file_dict["editions"]])

        lgli_file_dict["cover_url_guess"] = ""
        if lgli_file_dict["cover_exists"] > 0:
            lgli_file_dict["cover_url_guess"] = f"https://libgen.li/comicscovers/{lgli_file_dict['md5'].lower()}.jpg"
            if lgli_file_dict["libgen_id"] and lgli_file_dict["libgen_id"] > 0:
                lgli_file_dict["cover_url_guess"] = f"https://libgen.li/covers/{(lgli_file_dict['libgen_id'] // 1000) * 1000}/{lgli_file_dict['md5'].lower()}.jpg"
            if lgli_file_dict["comics_id"] and lgli_file_dict["comics_id"] > 0:
                lgli_file_dict["cover_url_guess"] = f"https://libgen.li/comicscovers_repository/{(lgli_file_dict['comics_id'] // 1000) * 1000}/{lgli_file_dict['md5'].lower()}.jpg"
            if lgli_file_dict["fiction_id"] and lgli_file_dict["fiction_id"] > 0:
                lgli_file_dict["cover_url_guess"] = f"https://libgen.li/fictioncovers/{(lgli_file_dict['fiction_id'] // 1000) * 1000}/{lgli_file_dict['md5'].lower()}.jpg"
            if lgli_file_dict["fiction_rus_id"] and lgli_file_dict["fiction_rus_id"] > 0:
                lgli_file_dict["cover_url_guess"] = f"https://libgen.li/fictionruscovers/{(lgli_file_dict['fiction_rus_id'] // 1000) * 1000}/{lgli_file_dict['md5'].lower()}.jpg"
            if lgli_file_dict["magz_id"] and lgli_file_dict["magz_id"] > 0:
                lgli_file_dict["cover_url_guess"] = f"https://libgen.li/magzcovers/{(lgli_file_dict['magz_id'] // 1000) * 1000}/{lgli_file_dict['md5'].lower()}.jpg"

        if len(lgli_file_dict["cover_url_guess"]) > 0:
            lgli_file_dict["file_unified_data"]["cover_url_best"] = lgli_file_dict["cover_url_guess"]
        else:
            for edition_dict in lgli_file_dict["editions"]:
                if len(edition_dict["cover_url_guess"]) > 0:
                    lgli_file_dict["file_unified_data"]["cover_url_best"] = edition_dict["cover_url_guess"]
                    break

        # TODO: Unused
        lgli_file_dict["scimag_url_guess"] = ""
        if len(lgli_file_dict["scimag_archive_path"]) > 0:
            lgli_file_dict["scimag_url_guess"] = lgli_file_dict["scimag_archive_path"].replace("\\", "/")
            if lgli_file_dict["scimag_url_guess"].endswith("." + lgli_file_dict["extension"]):
                lgli_file_dict["scimag_url_guess"] = lgli_file_dict["scimag_url_guess"][0 : -len("." + lgli_file_dict["extension"])]
            if lgli_file_dict["scimag_url_guess"].startswith("10.0000/") and "%2F" in lgli_file_dict["scimag_url_guess"]:
                lgli_file_dict["scimag_url_guess"] = "http://" + lgli_file_dict["scimag_url_guess"][len("10.0000/") :].replace("%2F", "/")
            else:
                lgli_file_dict["scimag_url_guess"] = "https://doi.org/" + lgli_file_dict["scimag_url_guess"]

        lgli_file_dict["file_unified_data"]["identifiers_unified"] = allthethings.utils.merge_unified_fields(
            [lgli_file_dict["identifiers_unified"]] + [edition["identifiers_unified"] for edition in lgli_file_dict["editions"]]
        )
        lgli_file_dict["file_unified_data"]["classifications_unified"] = allthethings.utils.merge_unified_fields(
            [lgli_file_dict["classifications_unified"]] + [edition["classifications_unified"] for edition in lgli_file_dict["editions"]]
        )

        if lgli_file_dict["time_added"] != "0000-00-00 00:00:00":
            if not isinstance(lgli_file_dict["time_added"], datetime.datetime):
                raise Exception(f"Unexpected {lgli_file_dict['time_added']=} for {lgli_file_dict=}")
            lgli_file_dict["file_unified_data"]["added_date_unified"] = {"date_lgli_source": lgli_file_dict["time_added"].isoformat().split("T", 1)[0]}

        if (lgli_file_dict["visible"] or "") != "":
            lgli_file_dict["file_unified_data"]["problems"].append(
                {
                    "type": "lgli_visible",
                    "descr": (lgli_file_dict["visible"] or ""),
                    "only_if_no_partner_server": ((lgli_file_dict["visible"] or "").strip().lower() == "cpr"),
                    "better_aarecord_id": f"md5:{lgli_file_dict['generic'].lower()}" if lgli_file_dict["generic"] else "",
                }
            )
        if (lgli_file_dict["broken"] or "") in [1, "1", "y", "Y"]:
            lgli_file_dict["file_unified_data"]["problems"].append(
                {
                    "type": "lgli_broken",
                    "descr": (lgli_file_dict["broken"] or ""),
                    "only_if_no_partner_server": False,
                    "better_aarecord_id": f"md5:{lgli_file_dict['generic'].lower()}" if lgli_file_dict["generic"] else "",
                }
            )

        if lgli_file_dict["libgen_topic"] == "l":
            lgli_file_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"
        if lgli_file_dict["libgen_topic"] == "f":
            lgli_file_dict["file_unified_data"]["content_type_best"] = "book_fiction"
        if lgli_file_dict["libgen_topic"] == "r":
            lgli_file_dict["file_unified_data"]["content_type_best"] = "book_fiction"
        if lgli_file_dict["libgen_topic"] == "a":
            lgli_file_dict["file_unified_data"]["content_type_best"] = "journal_article"
        if lgli_file_dict["libgen_topic"] == "s":
            lgli_file_dict["file_unified_data"]["content_type_best"] = "standards_document"
        if lgli_file_dict["libgen_topic"] == "m":
            lgli_file_dict["file_unified_data"]["content_type_best"] = "magazine"
        if lgli_file_dict["libgen_topic"] == "c":
            lgli_file_dict["file_unified_data"]["content_type_best"] = "book_comic"

        lgli_file_dict_comments: CommentsDict = {
            **allthethings.utils.COMMON_DICT_COMMENTS,
            "requested_func": (
                "before",
                [
                    "This is a Libgen.li file record, augmented by Anna's Archive.",
                    "More details at https://annas-archive.li/datasets/lgli",
                    "Most of these fields are explained at https://libgen.li/community/app.php/article/new-database-structure-published-o%CF%80y6%D0%BB%D0%B8%C4%B8o%D0%B2a%D0%BDa-%D0%BDo%D0%B2a%D1%8F-c%D1%82py%C4%B8%D1%82ypa-6a%D0%B7%C6%85i-%D0%B4a%D0%BD%D0%BD%C6%85ix",
                    "The source URL is https://libgen.li/file.php?id=<f_id>",
                    allthethings.utils.DICT_COMMENTS_NO_API_DISCLAIMER,
                ],
            ),
            "cover_url_guess": ("after", ["Anna's Archive best guess at the full URL to the cover image on libgen.li, for this specific file (not taking into account editions)."]),
            "cover_url_guess_normalized": (
                "after",
                ["Anna's Archive best guess at the full URL to the cover image on libgen.li, using the guess from the first edition that has a non-empty guess, if the file-specific guess is empty."],
            ),
            "scimag_url_guess": ("after", ["Anna's Archive best guess at the canonical URL for journal articles."]),
            "scimag_archive_path_decoded": ("after", ["scimag_archive_path but with URL decoded"]),
            "libgen_topic": (
                "after",
                [
                    "The primary subcollection this file belongs to: l=Non-fiction ('libgen'), s=Standards document, m=Magazine, c=Comic, f=Fiction, r=Russian Fiction, a=Journal article (Sci-Hub/scimag)"
                ],
            ),
        }
        lgli_file_dicts.append(add_comments_to_dict(lgli_file_dict, lgli_file_dict_comments))

    return lgli_file_dicts
