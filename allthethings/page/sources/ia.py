"""Internet Archive source fetching functions."""

from typing import Any, cast
import orjson
import re
import datetime
import traceback
import urllib.parse
import pymysql.cursors

from allthethings.page.types import (
    IaRecordDict,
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


def extract_list_from_ia_json_field(ia_record_dict: IaRecordDict, key: str) -> list[str]:
    val = ia_record_dict["json"].get("metadata", {}).get(key, [])
    if isinstance(val, str):
        return [val]
    return val


def get_ia_record_dicts(session: Session, key: str, values: list[str]) -> list[IaRecordDict]:
    if len(values) == 0:
        return []

    seen_ia_ids = set()
    ia_entries = []
    ia_entries2 = []
    cursor = allthethings.utils.get_cursor_ping(session)
    try:
        base_query1a = "SELECT m.*, f.*, ia2f.*"
        base_query1b = "FROM aa_ia_2023_06_metadata m " "LEFT JOIN aa_ia_2023_06_files f USING(ia_id) " "LEFT JOIN annas_archive_meta__aacid__ia2_acsmpdf_files ia2f ON m.ia_id = ia2f.primary_id "
        base_query2a = "SELECT ia2r.*, f.*, ia2f.*"
        base_query2b = (
            "FROM annas_archive_meta__aacid__ia2_records ia2r "
            "LEFT JOIN aa_ia_2023_06_files f ON f.ia_id = ia2r.primary_id "
            "LEFT JOIN annas_archive_meta__aacid__ia2_acsmpdf_files ia2f USING (primary_id) "
        )
        column_count_query1 = [4, 4, 5, 1]  # aa_ia_2023_06_metadata, aa_ia_2023_06_files, annas_archive_meta__aacid__ia2_acsmpdf_files, requested_value
        column_count_query2 = [5, 4, 5, 1]  # annas_archive_meta__aacid__ia2_records, aa_ia_2023_06_files, annas_archive_meta__aacid__ia2_acsmpdf_files, requested_value

        if key == "md5":
            # TODO: we should also consider matching on libgen_md5, but we used to do that before and it had bad SQL performance,
            # when combined in a single query, so we'd have to split it up.
            # TODO: We get extra records this way, because we might include files from both AaIa202306Files and
            # Ia2AcsmpdfFiles if they both exist. It might be better to split this up here so we don't have to filter later.

            cursor.execute(base_query1a + ", f.md5 AS requested_value " + base_query1b + "WHERE f.md5 IN %(values)s", {"values": values})
            ia_entries = list(cursor.fetchall())

            cursor.execute(base_query1a + ", ia2f.md5 AS requested_value " + base_query1b + "WHERE ia2f.md5 IN %(values)s", {"values": values})
            ia_entries += list(cursor.fetchall())

            cursor.execute(base_query2a + ", f.md5 AS requested_value " + base_query2b + "WHERE f.md5 IN %(values)s", {"values": values})
            ia_entries2 = list(cursor.fetchall())

            cursor.execute(base_query2a + ", ia2f.md5 AS requested_value " + base_query2b + "WHERE ia2f.md5 IN %(values)s", {"values": values})
            ia_entries2 += list(cursor.fetchall())

            ia_entries = allthethings.utils.split_columns(ia_entries, column_count_query1)
            ia_entries2 = allthethings.utils.split_columns(ia_entries2, column_count_query2)
        elif key == "ia_id":
            cursor.execute(base_query1a + f", m.`{key}` AS requested_value " + base_query1b + f"WHERE m.`{key}` IN %(values)s", {"values": values})
            ia_entries = allthethings.utils.split_columns(list(cursor.fetchall()), column_count_query1)

            ia2r_key_column = key.replace("ia_id", "primary_id")
            cursor.execute(base_query2a + f", ia2r.`{ia2r_key_column}` AS requested_value " + base_query2b + f"WHERE ia2r.`{ia2r_key_column}` IN %(values)s", {"values": values})
            ia_entries2 = allthethings.utils.split_columns(list(cursor.fetchall()), column_count_query2)
        else:
            raise Exception(f"Unexpected 'key' in get_ia_record_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_ia_record_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    ia_entries_combined = []
    ia2_records_indexes = []
    ia2_records_offsets_and_lengths = []
    ia2_acsmpdf_files_indexes = []
    ia2_acsmpdf_files_offsets_and_lengths = []
    # Prioritize ia_entries2 first, because their records are newer. This order matters
    # futher below.
    for ia_record_dict, ia_file_dict, ia2_acsmpdf_file_dict, requested_value_dict in ia_entries2 + ia_entries:
        # There are some rare cases where ia_file AND ia2_acsmpdf_file are set, so make
        # sure we create an entry for each.
        # TODO: We get extra records this way, because we might include files from both AaIa202306Files and
        # Ia2AcsmpdfFiles if they both exist. It might be better to split this up here so we don't have to filter later.
        if ia_file_dict is not None:
            if ia_record_dict.get("byte_offset") is not None:
                ia2_records_indexes.append(len(ia_entries_combined))
                ia2_records_offsets_and_lengths.append((ia_record_dict["byte_offset"], ia_record_dict["byte_length"]))
            ia_entries_combined.append([ia_record_dict, ia_file_dict, None, requested_value_dict["requested_value"]])
        if ia2_acsmpdf_file_dict is not None:
            if ia_record_dict.get("byte_offset") is not None:
                ia2_records_indexes.append(len(ia_entries_combined))
                ia2_records_offsets_and_lengths.append((ia_record_dict["byte_offset"], ia_record_dict["byte_length"]))
            ia2_acsmpdf_files_indexes.append(len(ia_entries_combined))
            ia2_acsmpdf_files_offsets_and_lengths.append((ia2_acsmpdf_file_dict["byte_offset"], ia2_acsmpdf_file_dict["byte_length"]))
            ia_entries_combined.append([ia_record_dict, None, ia2_acsmpdf_file_dict, requested_value_dict["requested_value"]])
        if ia_file_dict is None and ia2_acsmpdf_file_dict is None:
            if ia_record_dict.get("byte_offset") is not None:
                ia2_records_indexes.append(len(ia_entries_combined))
                ia2_records_offsets_and_lengths.append((ia_record_dict["byte_offset"], ia_record_dict["byte_length"]))
            ia_entries_combined.append([ia_record_dict, None, None, requested_value_dict["requested_value"]])

    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "ia2_records", ia2_records_offsets_and_lengths)):
        ia_entries_combined[ia2_records_indexes[index]][0] = orjson.loads(line_bytes)
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "ia2_acsmpdf_files", ia2_acsmpdf_files_offsets_and_lengths)):
        ia_entries_combined[ia2_acsmpdf_files_indexes[index]][2] = orjson.loads(line_bytes)

    # print(f"{ia_entries_combined=}")
    # print(orjson.dumps(ia_entries_combined, option=orjson.OPT_INDENT_2 | orjson.OPT_NON_STR_KEYS, default=str).decode('utf-8'))

    ia_record_dicts: list[IaRecordDict] = []
    for ia_record_dict, ia_file_dict, ia2_acsmpdf_file_dict, requested_value in ia_entries_combined:
        if "aacid" in ia_record_dict:
            # Convert from AAC.
            ia_record_dict: IaRecordDict = {
                "requested_func": "get_ia_record_dicts",
                "requested_key": key,
                "requested_value": requested_value,
                "canonical_record_url": "TODO:ALL_META_RECORDS",
                "debug_url": f"/db/source_record/get_ia_record_dicts/{key}/{requested_value}.json.html",
                "ia_id": ia_record_dict["metadata"]["ia_id"],
                "aacid": ia_record_dict["aacid"],
                # "has_thumb" # We'd need to look at both ia_entries2 and ia_entries to get this, but not worth it.
                "libgen_md5": None,
                "json": ia_record_dict["metadata"]["metadata_json"],
            }
            for external_id in extract_list_from_ia_json_field(ia_record_dict, "external-identifier"):
                if "urn:libgen:" in external_id:
                    ia_record_dict["libgen_md5"] = external_id.split("/")[-1]
                    break
        else:
            ia_record_dict: IaRecordDict = {
                "requested_func": "get_ia_record_dicts",
                "requested_key": key,
                "requested_value": requested_value,
                "canonical_record_url": "TODO:ALL_META_RECORDS",
                "debug_url": f"/db/source_record/get_ia_record_dicts/{key}/{requested_value}.json.html",
                "ia_id": ia_record_dict["ia_id"],
                # "has_thumb": ia_record_dict["has_thumb"],
                "libgen_md5": ia_record_dict["libgen_md5"],
                "json": orjson.loads(ia_record_dict["json"]),
            }

        # TODO: When querying by ia_id we can match multiple files. For now we just pick the first one.
        if key == "ia_id":
            if ia_record_dict["ia_id"] in seen_ia_ids:
                continue
            seen_ia_ids.add(ia_record_dict["ia_id"])

        ia_record_dict["aa_ia_file"] = None
        added_date_unified_file = {}
        if ia_record_dict["libgen_md5"] is None:  # If there's a Libgen MD5, then we do NOT serve our IA file.
            if ia_file_dict is not None:
                ia_record_dict["aa_ia_file"] = ia_file_dict
                ia_file_dict["extension"] = "pdf"
                added_date_unified_file = {"date_ia_file_scrape": "2023-06-28"}
            elif ia2_acsmpdf_file_dict is not None:
                ia_record_dict["aa_ia_file"] = {
                    "md5": ia2_acsmpdf_file_dict["metadata"]["md5"].lower(),
                    "type": "ia2_acsmpdf",
                    "filesize": ia2_acsmpdf_file_dict["metadata"]["filesize"],
                    "ia_id": ia2_acsmpdf_file_dict["metadata"]["ia_id"],
                    "extension": "pdf",
                    "aacid": ia2_acsmpdf_file_dict["aacid"],
                    "data_folder": ia2_acsmpdf_file_dict["data_folder"],
                }
                added_date_unified_file = {"date_ia_file_scrape": datetime.datetime.strptime(ia2_acsmpdf_file_dict["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]}

        # TODO: It might be nice to filter this earlier?
        if key == "md5":
            if ia_record_dict["aa_ia_file"] is None or ia_record_dict["aa_ia_file"]["md5"] not in values:
                continue

        ia_collections = (ia_record_dict["json"].get("metadata") or {}).get("collection") or []

        ia_record_dict["aa_ia_derived"] = {}
        ia_record_dict["file_unified_data"] = allthethings.utils.make_file_unified_data()
        ia_record_dict["aa_ia_derived"]["printdisabled_only"] = "inlibrary" not in ia_collections
        ia_record_dict["file_unified_data"]["extension_best"] = (ia_record_dict["aa_ia_file"]["extension"] or "").lower() if ia_record_dict["aa_ia_file"] is not None else ""
        ia_record_dict["file_unified_data"]["filesize_best"] = (ia_record_dict["aa_ia_file"]["filesize"] or 0) if ia_record_dict["aa_ia_file"] is not None else 0
        if ia_record_dict["aa_ia_file"] is not None:
            allthethings.utils.add_identifier_unified(
                ia_record_dict["file_unified_data"],
                "filepath",
                allthethings.utils.prefix_filepath("ia", ia_record_dict["ia_id"] + ".pdf")
                .encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("filepath:") - 10]
                .decode(errors="replace"),
            )
        ia_record_dict["file_unified_data"]["cover_url_best"] = f"https://archive.org/download/{ia_record_dict['ia_id']}/__ia_thumb.jpg"
        ia_record_dict["file_unified_data"]["title_best"] = (" ".join(extract_list_from_ia_json_field(ia_record_dict, "title"))).replace(" : ", ": ")
        ia_record_dict["file_unified_data"]["author_best"] = (
            "; ".join(extract_list_from_ia_json_field(ia_record_dict, "creator") + extract_list_from_ia_json_field(ia_record_dict, "associated-names"))
        ).replace(" : ", ": ")
        ia_record_dict["file_unified_data"]["publisher_best"] = ("; ".join(extract_list_from_ia_json_field(ia_record_dict, "publisher"))).replace(" : ", ": ")
        ia_record_dict["file_unified_data"]["comments_multiple"] = [
            strip_description(comment)
            for comment in extract_list_from_ia_json_field(ia_record_dict, "notes")
            + extract_list_from_ia_json_field(ia_record_dict, "comment")
            + extract_list_from_ia_json_field(ia_record_dict, "curation")
        ]
        ia_record_dict["aa_ia_derived"]["subjects"] = "\n\n".join(extract_list_from_ia_json_field(ia_record_dict, "subject") + extract_list_from_ia_json_field(ia_record_dict, "level_subject"))
        ia_record_dict["file_unified_data"]["stripped_description_best"] = strip_description(
            "\n\n".join(extract_list_from_ia_json_field(ia_record_dict, "description") + extract_list_from_ia_json_field(ia_record_dict, "references"))
        )
        ia_record_dict["file_unified_data"]["language_codes"] = combine_bcp47_lang_codes(
            [
                get_bcp47_lang_codes(lang)
                for lang in (
                    extract_list_from_ia_json_field(ia_record_dict, "language")
                    + [
                        script_type
                        for script_type, confidence in zip(
                            extract_list_from_ia_json_field(ia_record_dict, "ocr_detected_script"), extract_list_from_ia_json_field(ia_record_dict, "ocr_detected_script_conf")
                        )
                        if script_type.lower() != "latin" and float(confidence) > 0.7
                    ]
                    + [
                        lang
                        for lang, confidence in zip(extract_list_from_ia_json_field(ia_record_dict, "ocr_detected_lang"), extract_list_from_ia_json_field(ia_record_dict, "ocr_detected_lang_conf"))
                        if float(confidence) > 0.7
                    ]
                )
            ]
        )
        ia_record_dict["aa_ia_derived"]["all_dates"] = list(
            dict.fromkeys(extract_list_from_ia_json_field(ia_record_dict, "year") + extract_list_from_ia_json_field(ia_record_dict, "date") + extract_list_from_ia_json_field(ia_record_dict, "range"))
        )
        ia_record_dict["aa_ia_derived"]["longest_date_field"] = max([""] + ia_record_dict["aa_ia_derived"]["all_dates"])
        ia_record_dict["file_unified_data"]["year_best"] = ""
        for date in [ia_record_dict["aa_ia_derived"]["longest_date_field"]] + ia_record_dict["aa_ia_derived"]["all_dates"]:
            potential_year = re.search(r"(\d\d\d\d)", date)
            if potential_year is not None:
                ia_record_dict["file_unified_data"]["year_best"] = potential_year[0]
                break

        if (ia_record_dict["file_unified_data"]["filesize_best"] == 0) and (len(ia_record_dict["json"]["aa_shorter_files"]) > 0):
            ia_record_dict["file_unified_data"]["filesize_additional"].append(max(int(file.get("size") or "0") for file in ia_record_dict["json"]["aa_shorter_files"]))

        publicdate = extract_list_from_ia_json_field(ia_record_dict, "publicdate")
        if len(publicdate) > 0:
            if publicdate[0].encode("ascii", "ignore").decode() != publicdate[0]:
                print(f"Warning: {publicdate[0]=} is not ASCII; skipping!")
            else:
                added_date_unified_file["date_ia_source"] = datetime.datetime.strptime(publicdate[0], "%Y-%m-%d %H:%M:%S").isoformat().split("T", 1)[0]

        ia_record_dict["file_unified_data"]["content_type_best"] = ""  # So it defaults to book_unknown
        if ia_record_dict["ia_id"].split("_", 1)[0] in ["sim", "per"] or extract_list_from_ia_json_field(ia_record_dict, "pub_type") in [
            "Government Documents",
            "Historical Journals",
            "Law Journals",
            "Magazine",
            "Magazines",
            "Newspaper",
            "Scholarly Journals",
            "Trade Journals",
        ]:
            ia_record_dict["file_unified_data"]["content_type_best"] = "magazine"

        ia_record_dict["file_unified_data"]["edition_varia_best"] = ", ".join(
            [
                *extract_list_from_ia_json_field(ia_record_dict, "series"),
                *extract_list_from_ia_json_field(ia_record_dict, "series_name"),
                *[f"ISSN {issn}" for issn in extract_list_from_ia_json_field(ia_record_dict, "issn")],
                *[f"Volume {volume}" for volume in extract_list_from_ia_json_field(ia_record_dict, "volume")],
                *[f"Issue {issue}" for issue in extract_list_from_ia_json_field(ia_record_dict, "issue")],
                *extract_list_from_ia_json_field(ia_record_dict, "edition"),
                *extract_list_from_ia_json_field(ia_record_dict, "city"),
                ia_record_dict["aa_ia_derived"]["longest_date_field"],
            ]
        )

        if ia_record_dict.get("aacid") is not None:
            added_date_unified_file["date_ia_record_scrape"] = datetime.datetime.strptime(ia_record_dict["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        else:
            added_date_unified_file["date_ia_record_scrape"] = "2023-06-28"
        ia_record_dict["file_unified_data"]["added_date_unified"] = added_date_unified_file

        allthethings.utils.add_identifier_unified(ia_record_dict["file_unified_data"], "ocaid", ia_record_dict["ia_id"])
        if ia_record_dict.get("aacid") is not None:
            allthethings.utils.add_identifier_unified(ia_record_dict["file_unified_data"], "aacid", ia_record_dict["aacid"])
        if ia_record_dict["libgen_md5"] is not None:
            allthethings.utils.add_identifier_unified(ia_record_dict["file_unified_data"], "md5", ia_record_dict["libgen_md5"])
        if ia_record_dict["aa_ia_file"] is not None:
            allthethings.utils.add_identifier_unified(ia_record_dict["file_unified_data"], "md5", ia_record_dict["aa_ia_file"]["md5"])
            if ia_record_dict["aa_ia_file"].get("aacid") is not None:
                allthethings.utils.add_identifier_unified(ia_record_dict["file_unified_data"], "aacid", ia_record_dict["aa_ia_file"]["aacid"])
        for item in extract_list_from_ia_json_field(ia_record_dict, "openlibrary_edition") + extract_list_from_ia_json_field(ia_record_dict, "openlibrary_work"):
            allthethings.utils.add_identifier_unified(ia_record_dict["file_unified_data"], "ol", item)
        for item in extract_list_from_ia_json_field(ia_record_dict, "item"):
            allthethings.utils.add_identifier_unified(ia_record_dict["file_unified_data"], "lccn", item)
        for item in ia_collections:
            allthethings.utils.add_classification_unified(ia_record_dict["file_unified_data"], "ia_collection", item)
        for item in extract_list_from_ia_json_field(ia_record_dict, "issn"):
            allthethings.utils.add_issn_unified(ia_record_dict["file_unified_data"], item)

        for urn in extract_list_from_ia_json_field(ia_record_dict, "external-identifier"):
            if urn.startswith("urn:oclc:record:"):
                allthethings.utils.add_identifier_unified(ia_record_dict["file_unified_data"], "oclc", urn[len("urn:oclc:record:") :])
            elif urn.startswith("urn:oclc:"):
                allthethings.utils.add_identifier_unified(ia_record_dict["file_unified_data"], "oclc", urn[len("urn:oclc:") :])

        # Items in this collection have an insane number of ISBNs, unclear what for exactly. E.g. https://archive.org/details/240524-CL-aa
        if "specialproject_exclude_list" not in ia_collections:
            isbns = extract_list_from_ia_json_field(ia_record_dict, "isbn")
            for urn in extract_list_from_ia_json_field(ia_record_dict, "external-identifier"):
                if urn.startswith("urn:isbn:"):
                    isbns.append(urn[len("urn:isbn:") :])
            allthethings.utils.add_isbns_unified(ia_record_dict["file_unified_data"], isbns)
            allthethings.utils.add_isbns_unified(
                ia_record_dict["file_unified_data"],
                allthethings.utils.get_isbnlike(
                    "\n".join(
                        [ia_record_dict["ia_id"], ia_record_dict["file_unified_data"]["title_best"], ia_record_dict["file_unified_data"]["stripped_description_best"]]
                        + ia_record_dict["file_unified_data"]["comments_multiple"]
                    )
                ),
            )

        # Clear out title if it only contains the ISBN, but only *after* extracting ISBN from it.
        if ia_record_dict["file_unified_data"]["title_best"].strip().lower() == ia_record_dict["ia_id"].strip().lower():
            ia_record_dict["file_unified_data"]["title_best"] = ""
        condensed_title = ia_record_dict["file_unified_data"]["title_best"].strip().lower().replace(" ", "").replace("_", "")
        if condensed_title.startswith("isbn") or condensed_title.startswith("bookisbn"):
            ia_record_dict["file_unified_data"]["title_best"] = ""

        # TODO: add "reviews" array info as comments.

        aa_ia_derived_comments: CommentsDict = {
            **allthethings.utils.COMMON_DICT_COMMENTS,
            "ia_id": (
                "before",
                [
                    "This is an IA record, augmented by Anna's Archive.",
                    "More details at https://annas-archive.li/datasets/ia",
                    "A lot of these fields are explained at https://archive.org/developers/metadata-schema/index.html",
                    allthethings.utils.DICT_COMMENTS_NO_API_DISCLAIMER,
                ],
            ),
            "cover_url": ("before", "Constructed directly from ia_id."),
            "author": ("after", "From `metadata.creator` and `metadata.associated-names`."),
            "comments_multiple": ("after", "From `metadata.notes`, `metadata.comment`, and `metadata.curation`."),
            "subjects": ("after", "From `metadata.subject` and `metadata.level_subject`."),
            "stripped_description_and_references": ("after", "From `metadata.description` and `metadata.references`, stripped from HTML tags."),
            "all_dates": ("after", "All potential dates, combined from `metadata.year`, `metadata.date`, and `metadata.range`."),
            "longest_date_field": ("after", "The longest field in `all_dates`."),
            "year": ("after", "Found by applying a \\d{4} regex to `longest_date_field`."),
            "content_type_best": ("after", "Magazines determined by ia_id prefix (like 'sim_' and 'per_') and `metadata.pub_type` field."),
            "edition_varia_normalized": (
                "after",
                "From `metadata.series`, `metadata.series_name`, `metadata.volume`, `metadata.issue`, `metadata.edition`, `metadata.city`, and `longest_date_field`.",
            ),
        }
        ia_record_dict["aa_ia_derived"] = add_comments_to_dict(ia_record_dict["aa_ia_derived"], aa_ia_derived_comments)

        ia_record_dict_comments: CommentsDict = {
            **allthethings.utils.COMMON_DICT_COMMENTS,
            "requested_func": (
                "before",
                [
                    "This is an IA record, augmented by Anna's Archive.",
                    "More details at https://annas-archive.li/datasets/ia",
                    "A lot of these fields are explained at https://archive.org/developers/metadata-schema/index.html",
                    allthethings.utils.DICT_COMMENTS_NO_API_DISCLAIMER,
                ],
            ),
            "libgen_md5": ("after", "If the metadata refers to a Libgen MD5 from which IA imported, it will be filled in here."),
            # "has_thumb": ("after", "Whether Anna's Archive has stored a thumbnail (scraped from __ia_thumb.jpg)."),
            "json": (
                "before",
                [
                    "The original metadata JSON, scraped from https://archive.org/metadata/<ia_id>.",
                    "We did strip out the full file list, since it's a bit long, and replaced it with a shorter `aa_shorter_files`.",
                ],
            ),
            "aa_ia_file": ("before", "File metadata, if we have it."),
            "aa_ia_derived": ("before", "Derived metadata."),
        }
        ia_record_dicts.append(add_comments_to_dict(ia_record_dict, ia_record_dict_comments))

    return ia_record_dicts
