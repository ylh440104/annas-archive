"""Z-Library source fetching functions."""

from typing import cast
import orjson
import traceback
import collections

from allthethings.page.types import (
    ZlibBookDict,
    AacZlib3BookDict,
    Zlib3Row,
    Zlib3RecordData,
    Zlib3FileData,
    CommentsDict,
)
from sqlalchemy.orm import Session
import allthethings.utils

from allthethings.page.helpers import (
    add_comments_to_dict,
    strip_description,
    get_bcp47_lang_codes,
)

zlib_book_dict_comments: CommentsDict = {
    **allthethings.utils.COMMON_DICT_COMMENTS,
    "requested_func": (
        "before",
        [
            "This is a file from the Z-Library collection of Anna's Archive.",
            "More details at https://annas-archive.gl/datasets/zlib",
            "The source URL is http://bookszlibb74ugqojhzhg2a63w5i2atv5bqarulgczawnbmsb6s6qead.onion/md5/<md5_reported>",
            allthethings.utils.DICT_COMMENTS_NO_API_DISCLAIMER,
        ],
    ),
    "edition_varia_normalized": ("after", ["Anna's Archive version of the 'series', 'volume', 'edition', and 'year' fields; combining them into a single field for display and search."]),
    "in_libgen": ("after", ["Whether at the time of indexing, the book was also available in Libgen."]),
    "pilimi_torrent": ("after", ["Which torrent by Anna's Archive (formerly the Pirate Library Mirror or 'pilimi') the file belongs to."]),
    "filesize_reported": ("after", ["The file size as reported by the Z-Library metadata. Is sometimes different from the actually observed file size of the file, as determined by Anna's Archive."]),
    "md5_reported": ("after", ["The md5 as reported by the Z-Library metadata. Is sometimes different from the actually observed md5 of the file, as determined by Anna's Archive."]),
    "unavailable": ("after", ["Set when Anna's Archive was unable to download the book."]),
    "filesize": ("after", ["The actual filesize as determined by Anna's Archive. Missing for AAC zlib3 records"]),
    "category_id": ("after", ["Z-Library's own categorization system; currently only present for AAC zlib3 records (and not actually used yet)"]),
    "file_data_folder": ("after", ["The AAC data folder / torrent that contains this file"]),
    "record_aacid": ("after", ["The AACID of the corresponding metadata entry in the zlib3_records collection"]),
    "file_aacid": ("after", ["The AACID of the corresponding metadata entry in the zlib3_files collection (corresponding to the data filename)"]),
    "removed": ("after", ["Whether the file has been removed from Z-Library. We typically don't know the precise reason."]),
}


def zlib_add_edition_varia_normalized(zlib_book_dict: ZlibBookDict | AacZlib3BookDict) -> None:
    edition_varia_normalized = []
    if len((zlib_book_dict.get("series") or "").strip()) > 0:
        edition_varia_normalized.append(zlib_book_dict["series"].strip())
    if len((zlib_book_dict.get("volume") or "").strip()) > 0:
        edition_varia_normalized.append(zlib_book_dict["volume"].strip())
    if len((zlib_book_dict.get("edition") or "").strip()) > 0:
        edition_varia_normalized.append(zlib_book_dict["edition"].strip())
    if len((zlib_book_dict.get("year") or "").strip()) > 0:
        edition_varia_normalized.append(zlib_book_dict["year"].strip())
    zlib_book_dict["file_unified_data"]["edition_varia_best"] = ", ".join(edition_varia_normalized)


def get_zlib_book_dicts(session: Session, key: str, values: list[str]) -> list[ZlibBookDict]:
    if key not in ["zlibrary_id", "md5", "md5_reported"]:
        raise Exception(f"Unexpected 'key' in get_zlib_book_dicts: '{key}'")

    if len(values) == 0:
        return []

    cursor = allthethings.utils.get_cursor_ping(session)
    zlib_books = []
    try:
        cursor.execute(f"SELECT * FROM zlib_book WHERE `{key}` IN %(values)s", {"values": values})
        zlib_books = cursor.fetchall()

        # only fetch isbns if there are any books
        ids = [str(book["zlibrary_id"]) for book in zlib_books]

        if len(ids) > 0:
            cursor.execute("SELECT * FROM zlib_isbn WHERE zlibrary_id IN %(ids)s", {"ids": ids})
            zlib_isbns = cursor.fetchall()
        else:
            zlib_isbns = []

        for book in zlib_books:
            book["isbns"] = book.get("isbns") or []

            for isbn in zlib_isbns:
                if isbn["zlibrary_id"] == book["zlibrary_id"]:
                    book["isbns"].append(isbn)
    except Exception as err:
        print(f"Error in get_zlib_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    zlib_book_dicts: list[ZlibBookDict] = []
    for zlib_book in zlib_books:
        zlib_book_dict: ZlibBookDict = {
            "requested_func": "get_zlib_book_dicts",
            "requested_key": key,
            "requested_value": zlib_book[key],
            "canonical_record_url": "TODO:ALL_META_RECORDS",
            "debug_url": f"/db/source_record/get_zlib_book_dicts/{key}/{zlib_book[key]}.json.html",
            **zlib_book,
        }
        zlib_book_dict["file_unified_data"] = allthethings.utils.make_file_unified_data()
        zlib_book_dict["file_unified_data"]["added_date_unified"]["date_zlib_source"] = zlib_book_dict["date_added"].split("T", 1)[0]
        allthethings.utils.add_identifier_unified(zlib_book_dict["file_unified_data"], "zlib", zlib_book_dict["zlibrary_id"])
        if zlib_book_dict["md5"] is not None:
            allthethings.utils.add_identifier_unified(zlib_book_dict["file_unified_data"], "md5", zlib_book_dict["md5"])
        if zlib_book_dict["md5_reported"] is not None:
            allthethings.utils.add_identifier_unified(zlib_book_dict["file_unified_data"], "md5", zlib_book_dict["md5_reported"])
        zlib_book_dicts.append(add_comments_to_dict(zlib_book_dict, zlib_book_dict_comments))
    return zlib_book_dicts


def get_aac_zlib3_book_dicts(session: Session, key: str, values: list[str]) -> list[AacZlib3BookDict]:
    if len(values) == 0:
        return []
    if key == "zlibrary_id":
        aac_key = "annas_archive_meta__aacid__zlib3_records.primary_id"
    elif key == "md5":
        aac_key = "annas_archive_meta__aacid__zlib3_files.md5"
    elif key == "md5_reported":
        aac_key = "annas_archive_meta__aacid__zlib3_records.md5"
    else:
        raise Exception(f"Unexpected 'key' in get_aac_zlib3_book_dicts: '{key}'")
    aac_zlib3_books = []
    try:
        cursor = allthethings.utils.get_cursor_ping(session)
        cursor.execute(
            f"SELECT annas_archive_meta__aacid__zlib3_records.byte_offset AS record_byte_offset, annas_archive_meta__aacid__zlib3_records.byte_length AS record_byte_length, annas_archive_meta__aacid__zlib3_files.byte_offset AS file_byte_offset, annas_archive_meta__aacid__zlib3_files.byte_length AS file_byte_length, annas_archive_meta__aacid__zlib3_records.primary_id AS primary_id, {aac_key} AS requested_value FROM annas_archive_meta__aacid__zlib3_records LEFT JOIN annas_archive_meta__aacid__zlib3_files USING (primary_id) WHERE {aac_key} IN %(values)s",
            {"values": [str(value) for value in values]},
        )

        zlib3_rows: list[Zlib3Row] = []
        zlib3_records_indexes: list[int] = []
        zlib3_records_offsets_and_lengths: list[tuple[int, int]] = []
        zlib3_files_indexes: list[int] = []
        zlib3_files_offsets_and_lengths: list[tuple[int, int]] = []
        for row_index, row in enumerate(list(cursor.fetchall())):
            zlib3_records_indexes.append(row_index)
            zlib3_records_offsets_and_lengths.append((row["record_byte_offset"], row["record_byte_length"]))
            if row.get("file_byte_offset") is not None:
                zlib3_files_indexes.append(row_index)
                zlib3_files_offsets_and_lengths.append((row["file_byte_offset"], row["file_byte_length"]))
            zlib3_rows.append({"requested_func": "get_aac_zlib3_book_dicts", "requested_key": key, "requested_value": row["requested_value"], "primary_id": row["primary_id"]})
        for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "zlib3_records", zlib3_records_offsets_and_lengths)):
            zlib3_rows[zlib3_records_indexes[index]]["record"] = cast(Zlib3RecordData, orjson.loads(line_bytes))
        for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "zlib3_files", zlib3_files_offsets_and_lengths)):
            zlib3_rows[zlib3_files_indexes[index]]["file"] = cast(Zlib3FileData, orjson.loads(line_bytes))

        raw_aac_zlib3_books_by_primary_id: dict[str, list[Zlib3Row]] = collections.defaultdict(list)
        aac_zlib3_books_by_primary_id: dict[str, Zlib3Row] = collections.defaultdict(Zlib3Row)
        # Merge different iterations of books, so even when a book gets "missing":1 later, we still use old
        # metadata where available (note: depends on the sorting below).
        # UPDATE: We now filter out "missing":1 at the level of AAC ingestion, but we're keeping the same merging logic for now.
        for row in zlib3_rows:
            (raw_aac_zlib3_books_by_primary_id[row["primary_id"]].append(row),)
            new_row: Zlib3Row = aac_zlib3_books_by_primary_id[row["primary_id"]]
            new_row["primary_id"] = row["primary_id"]
            if "file" in row:
                new_row["file"] = row["file"]
            new_row["record"] = {
                **(new_row.get("record") or {}),
                **row["record"],
                "metadata": {
                    **((new_row.get("record") or {}).get("metadata") or {}),
                    **row["record"]["metadata"],
                },
            }
        aac_zlib3_books = list(aac_zlib3_books_by_primary_id.values())
    except Exception as err:
        print(f"Error in get_aac_zlib3_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    aac_zlib3_book_dicts: list[AacZlib3BookDict] = []
    for zlib_book in aac_zlib3_books:
        raw_aac = raw_aac_zlib3_books_by_primary_id[str(zlib_book["record"]["metadata"]["zlibrary_id"])]

        requested_values = list(set([raw_aac_record["requested_value"] for raw_aac_record in raw_aac]))
        if len(requested_values) != 1:
            raise Exception(f"Unexpected len({requested_values=}) != 1")

        aac_zlib3_book_dict: AacZlib3BookDict = {
            "requested_func": "get_aac_zlib3_book_dicts",
            "requested_key": key,
            "requested_value": requested_values[0],
            "canonical_record_url": "TODO:ALL_META_RECORDS",
            "debug_url": f"/db/source_record/get_aac_zlib3_book_dicts/{key}/{requested_values[0]}.json.html",
            **zlib_book["record"]["metadata"],
        }
        if "file" in zlib_book:
            aac_zlib3_book_dict["md5"] = zlib_book["file"]["metadata"]["md5"]
            if "filesize" in zlib_book["file"]["metadata"]:
                aac_zlib3_book_dict["filesize"] = zlib_book["file"]["metadata"]["filesize"]
            aac_zlib3_book_dict["file_aacid"] = zlib_book["file"]["aacid"]
            aac_zlib3_book_dict["file_data_folder"] = zlib_book["file"]["data_folder"]
        else:
            aac_zlib3_book_dict["md5"] = cast(str, None)  # todo: type
            aac_zlib3_book_dict["filesize"] = None
            aac_zlib3_book_dict["file_aacid"] = None
            aac_zlib3_book_dict["file_data_folder"] = None
        aac_zlib3_book_dict["record_aacid"] = zlib_book["record"]["aacid"]

        if list(zlib_book["record"]["metadata"].keys()) == ["zlibrary_id", "annabookinfo"] and len(aac_zlib3_book_dict["annabookinfo"]["errors"]) == 0:
            aac_zlib3_book_dict["title"] = aac_zlib3_book_dict["annabookinfo"]["response"]["title"]
            aac_zlib3_book_dict["author"] = aac_zlib3_book_dict["annabookinfo"]["response"]["author"]
            aac_zlib3_book_dict["volume"] = aac_zlib3_book_dict["annabookinfo"]["response"]["volume"]
            aac_zlib3_book_dict["year"] = aac_zlib3_book_dict["annabookinfo"]["response"]["year"]
            aac_zlib3_book_dict["edition"] = aac_zlib3_book_dict["annabookinfo"]["response"]["edition"]
            aac_zlib3_book_dict["publisher"] = aac_zlib3_book_dict["annabookinfo"]["response"]["publisher"]
            aac_zlib3_book_dict["language"] = aac_zlib3_book_dict["annabookinfo"]["response"]["language"]
            aac_zlib3_book_dict["pages"] = aac_zlib3_book_dict["annabookinfo"]["response"]["pages"]
            aac_zlib3_book_dict["cover_file"] = aac_zlib3_book_dict["annabookinfo"]["response"]["cover"]
            aac_zlib3_book_dict["filesize_reported"] = int(aac_zlib3_book_dict["annabookinfo"]["response"]["filesize"])
            aac_zlib3_book_dict["extension"] = aac_zlib3_book_dict["annabookinfo"]["response"]["extension"]
            aac_zlib3_book_dict["md5_reported"] = aac_zlib3_book_dict["annabookinfo"]["response"]["md5"]
            aac_zlib3_book_dict["description"] = aac_zlib3_book_dict["annabookinfo"]["response"]["description"]
            aac_zlib3_book_dict["category_id"] = ""
        else:
            if "/collections/" in (aac_zlib3_book_dict.get("cover_path") or ""):
                aac_zlib3_book_dict["cover_file"] = aac_zlib3_book_dict["cover_path"].rsplit("/", 1)[-1]
            else:
                aac_zlib3_book_dict["cover_file"] = ""

        aac_zlib3_book_dict["storage"] = ""
        zlib_deleted_comment = ""
        if "annabookinfo" in aac_zlib3_book_dict and len(aac_zlib3_book_dict["annabookinfo"]["errors"]) == 0:
            aac_zlib3_book_dict["ipfs_cid"] = aac_zlib3_book_dict["annabookinfo"]["response"]["ipfs_cid"]
            aac_zlib3_book_dict["ipfs_cid_blake2b"] = aac_zlib3_book_dict["annabookinfo"]["response"]["ipfs_cid_blake2b"]
            aac_zlib3_book_dict["storage"] = aac_zlib3_book_dict["annabookinfo"]["response"]["storage"]
            if "isbns" not in aac_zlib3_book_dict:
                aac_zlib3_book_dict["isbns"] = []
            for identifier in (aac_zlib3_book_dict["annabookinfo"]["response"].get("identifier") or "").split(","):
                aac_zlib3_book_dict["isbns"].append(identifier.strip())
            zlib_deleted_comment = aac_zlib3_book_dict["annabookinfo"]["response"]["deleted_comment"].lower()

        if aac_zlib3_book_dict["storage"] == "" and "/collections/" in (aac_zlib3_book_dict.get("cover_path") or ""):
            aac_zlib3_book_dict["storage"] = aac_zlib3_book_dict["cover_path"][aac_zlib3_book_dict["cover_path"].index("/collections/") + len("/collections/") :].split("/", 1)[0]

        zlib_file_unified_data = allthethings.utils.make_file_unified_data()
        aac_zlib3_book_dict["file_unified_data"] = zlib_file_unified_data

        zlib_file_unified_data["filesize_best"] = aac_zlib3_book_dict.get("filesize") or 0
        if zlib_file_unified_data["filesize_best"] == 0:
            zlib_file_unified_data["filesize_best"] = aac_zlib3_book_dict.get("filesize_reported") or 0
        if (aac_zlib3_book_dict.get("filesize") or 0) != 0:
            allthethings.utils.add_classification_unified(zlib_file_unified_data, "filesize_bytes", aac_zlib3_book_dict.get("filesize"))
        if (aac_zlib3_book_dict.get("filesize_reported") or 0) != 0:
            allthethings.utils.add_classification_unified(zlib_file_unified_data, "filesize_bytes", aac_zlib3_book_dict.get("filesize_reported"))
        zlib_file_unified_data["extension_best"] = (aac_zlib3_book_dict.get("extension") or "").strip().lower()
        zlib_file_unified_data["title_best"] = (aac_zlib3_book_dict.get("title") or "").strip()
        zlib_file_unified_data["author_best"] = (aac_zlib3_book_dict.get("author") or "").strip()
        zlib_file_unified_data["publisher_best"] = (aac_zlib3_book_dict.get("publisher") or "").strip()
        zlib_file_unified_data["year_best"] = (aac_zlib3_book_dict.get("year") or "").strip()
        if "description" not in aac_zlib3_book_dict:
            print(f"WARNING WARNING! missing description in aac_zlib3_book_dict: {aac_zlib3_book_dict=} {zlib_book=}")
            print("------------------")
        zlib_file_unified_data["stripped_description_best"] = strip_description(aac_zlib3_book_dict.get("description") or "")
        zlib_file_unified_data["language_codes"] = get_bcp47_lang_codes(aac_zlib3_book_dict["language"] or "")
        if "date_added" in aac_zlib3_book_dict:
            zlib_file_unified_data["added_date_unified"]["date_zlib_source"] = aac_zlib3_book_dict["date_added"].split("T", 1)[0]
        else:
            zlib_record_date_raw = aac_zlib3_book_dict["record_aacid"].split("__")[2][0:8]
            zlib_file_unified_data["added_date_unified"]["date_zlib_source"] = f"{zlib_record_date_raw[0:4]}-{zlib_record_date_raw[4:6]}-{zlib_record_date_raw[6:8]}"
        zlib_add_edition_varia_normalized(aac_zlib3_book_dict)

        if aac_zlib3_book_dict["storage"] != "" and aac_zlib3_book_dict["cover_file"] != "":
            zlib_file_unified_data["cover_url_best"] = f"https://s3proxy.cdn-zlib.sk/covers299/collections/{aac_zlib3_book_dict["storage"]}/{aac_zlib3_book_dict["cover_file"]}"

        allthethings.utils.add_identifier_unified(aac_zlib3_book_dict["file_unified_data"], "aacid", aac_zlib3_book_dict["record_aacid"])
        if aac_zlib3_book_dict["file_aacid"] is not None:
            allthethings.utils.add_identifier_unified(aac_zlib3_book_dict["file_unified_data"], "aacid", aac_zlib3_book_dict["file_aacid"])
        allthethings.utils.add_identifier_unified(aac_zlib3_book_dict["file_unified_data"], "zlib", aac_zlib3_book_dict["zlibrary_id"])
        if aac_zlib3_book_dict["md5"] is not None:
            allthethings.utils.add_identifier_unified(aac_zlib3_book_dict["file_unified_data"], "md5", aac_zlib3_book_dict["md5"])
        if aac_zlib3_book_dict["md5_reported"] is not None:
            allthethings.utils.add_identifier_unified(aac_zlib3_book_dict["file_unified_data"], "md5", aac_zlib3_book_dict["md5_reported"])
        allthethings.utils.add_isbns_unified(aac_zlib3_book_dict["file_unified_data"], aac_zlib3_book_dict["isbns"])
        allthethings.utils.add_isbns_unified(aac_zlib3_book_dict["file_unified_data"], allthethings.utils.get_isbnlike(aac_zlib3_book_dict.get("description")))

        # WARNING! If we ever use "removed" or "removalReason", make sure to check for anomalies in the data, e.g. "storage":"scimag" seems to always(?) have this set. Example: aacid__zlib3_records__20250120T080203Z__99999998__mXeZmJSgXsu5m9ADXQaNFQ

        if zlib_deleted_comment == "":
            pass
        elif zlib_deleted_comment == "dmca":
            aac_zlib3_book_dict["file_unified_data"]["problems"].append({"type": "zlib_missing", "descr": "", "only_if_no_partner_server": True, "better_aarecord_id": ""})
        elif zlib_deleted_comment == "spam":
            aac_zlib3_book_dict["file_unified_data"]["problems"].append({"type": "zlib_spam", "descr": "", "only_if_no_partner_server": False, "better_aarecord_id": ""})
        elif zlib_deleted_comment == "bad file":
            aac_zlib3_book_dict["file_unified_data"]["problems"].append({"type": "zlib_bad_file", "descr": "", "only_if_no_partner_server": False, "better_aarecord_id": ""})
        else:
            raise Exception(f"Unexpected {zlib_deleted_comment=} for {aac_zlib3_book_dict=}")

        if aac_zlib3_book_dict.get("ipfs_cid") is not None and aac_zlib3_book_dict["ipfs_cid"] != "":
            aac_zlib3_book_dict["file_unified_data"]["ipfs_infos"].append({"ipfs_cid": aac_zlib3_book_dict["ipfs_cid"], "from": "zlib_ipfs_cid"})
        if aac_zlib3_book_dict.get("ipfs_cid_blake2b") is not None and aac_zlib3_book_dict["ipfs_cid_blake2b"] != "":
            aac_zlib3_book_dict["file_unified_data"]["ipfs_infos"].append({"ipfs_cid": aac_zlib3_book_dict["ipfs_cid_blake2b"], "from": "zlib_ipfs_cid_blake2b"})

        category_name = None
        if aac_zlib3_book_dict["category_id"] != "":
            if aac_zlib3_book_dict["category_id"] not in allthethings.utils.ZLIB_CATEGORIES_NAME_BY_ID:
                # There are quite a few "hidden categories", so don't print this for now.
                # print(f"Warning: {aac_zlib3_book_dict['category_id']=} not in ZLIB_CATEGORIES_NAME_BY_ID for {aac_zlib3_book_dict=}")
                pass
            else:
                allthethings.utils.add_classification_unified(aac_zlib3_book_dict["file_unified_data"], "zlib_category_id", aac_zlib3_book_dict["category_id"])
                category_name = allthethings.utils.ZLIB_CATEGORIES_NAME_BY_ID[aac_zlib3_book_dict["category_id"]]
                allthethings.utils.add_classification_unified(aac_zlib3_book_dict["file_unified_data"], "zlib_category_name", category_name)

                # Top-level categories don't have a type, so it's possible for this to be false.
                if aac_zlib3_book_dict["category_id"] in allthethings.utils.ZLIB_CATEGORIES_TYPE_BY_ID:
                    category_type = allthethings.utils.ZLIB_CATEGORIES_TYPE_BY_ID[aac_zlib3_book_dict["category_id"]]
                    if category_type not in ["non-fiction", "fiction"]:
                        raise Exception(f"Unexpected {category_type=} for {aac_zlib3_book_dict=}")
                    if category_type == "non-fiction":
                        aac_zlib3_book_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"
                    else:
                        aac_zlib3_book_dict["file_unified_data"]["content_type_best"] = "book_fiction"

        filepath_prefix = "zlib"
        # NOTE(zlibzh): Keep in sync with other zlibzh logic
        if (aac_zlib3_book_dict.get("storage") or "") == "chinese":
            filepath_prefix = "zlibzh"
        allthethings.utils.add_identifier_unified(
            aac_zlib3_book_dict["file_unified_data"],
            "filepath",
            allthethings.utils.prefix_filepath(
                filepath_prefix,
                "/".join(
                    [
                        s
                        for s in [
                            "no-category" if category_name is None else category_name,
                            aac_zlib3_book_dict["file_unified_data"]["author_best"],
                            aac_zlib3_book_dict["file_unified_data"]["title_best"] + "_" + str(aac_zlib3_book_dict["zlibrary_id"]) + "." + aac_zlib3_book_dict["file_unified_data"]["extension_best"],
                        ]
                        if s
                    ]
                ),
            )
            .encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("filepath:") - 10]
            .decode(errors="replace"),
        )

        aac_zlib3_book_dict["raw_aac"] = raw_aac

        aac_zlib3_book_dicts.append(add_comments_to_dict(aac_zlib3_book_dict, zlib_book_dict_comments))
    return aac_zlib3_book_dicts
