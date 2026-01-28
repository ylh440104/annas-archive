"""ISBNdb and Scihub source fetching functions."""

from typing import Any, cast
import orjson
import re
import datetime
import collections
import traceback
import isbnlib
import pymysql.cursors

from allthethings.page.types import (
    IsbndbDict,
    IsbndbBookJson,
    ScihubDoiDict,
    MysqlIsbndbIsbns,
    CommentsDict,
)
from sqlalchemy.orm import Session
from allthethings.extensions import engine
import allthethings.utils

from allthethings.page.helpers import (
    get_bcp47_lang_codes,
    combine_bcp47_lang_codes,
    add_comments_to_dict,
)


def get_isbndb_dicts(session: Session, key: str, canonical_isbn13s: list[str]) -> list[IsbndbDict]:
    if key not in ["isbn13"]:
        raise Exception(f"Unsupported get_isbndb_dicts key: {key}")
    if len(canonical_isbn13s) == 0:
        return []

    isbndb13_grouped = collections.defaultdict(list)
    cursor = allthethings.utils.get_cursor_ping(session)
    cursor.execute("SELECT * FROM isbndb_isbns WHERE isbn13 IN %(canonical_isbn13s)s", {"canonical_isbn13s": canonical_isbn13s})
    for row in cursor.fetchall():
        isbndb13_grouped[row["isbn13"]].append(row)
    isbndb10_grouped = collections.defaultdict[str, list[MysqlIsbndbIsbns]](list)
    isbn10s: list[str] = list(filter(lambda x: x is not None, [isbnlib.to_isbn10(isbn13) for isbn13 in canonical_isbn13s]))
    if len(isbn10s) > 0:
        cursor.execute("SELECT * FROM isbndb_isbns WHERE isbn10 IN %(isbn10s)s", {"isbn10s": isbn10s})
        for row in cursor.fetchall():
            # ISBNdb has a bug where they just chop off the prefix of ISBN-13, which is incorrect if the prefix is anything
            # besides "978"; so we double-check on this.
            if row["isbn13"][0:3] == "978":
                isbndb10_grouped[row["isbn10"]].append(row)

    isbndb_dicts: list[IsbndbDict] = []
    for canonical_isbn13 in canonical_isbn13s:
        isbndb_dict: IsbndbDict = {
            "requested_func": "get_isbndb_dicts",
            "requested_key": key,
            "requested_value": canonical_isbn13,
            "canonical_record_url": f"/isbndb/{canonical_isbn13}",
            "debug_url": f"/db/source_record/get_isbndb_dicts/{key}/{canonical_isbn13}.json.html",
            "ean13": isbnlib.ean13(canonical_isbn13),
            "isbn13": isbnlib.ean13(canonical_isbn13),
            "isbn10": isbnlib.to_isbn10(canonical_isbn13),
            "added_date_unified": {"date_isbndb_scrape": "2022-09-01"},
        }

        isbndb_books: dict[str, Any] = {}
        if isbndb_dict["isbn10"]:
            isbndb10_all = isbndb10_grouped[isbndb_dict["isbn10"]]
            for isbndb10 in isbndb10_all:
                isbndb_books[isbndb10["isbn13"] + "-" + isbndb10["isbn10"]] = {**isbndb10, "source_isbn": isbndb_dict["isbn10"], "matchtype": "ISBN-10"}
        isbndb13_all = isbndb13_grouped[canonical_isbn13]
        for isbndb13 in isbndb13_all:
            key = isbndb13["isbn13"] + "-" + isbndb13["isbn10"]
            if key in isbndb_books:
                isbndb_books[key]["matchtype"] = "ISBN-10 and ISBN-13"
            else:
                isbndb_books[key] = {**isbndb13, "source_isbn": canonical_isbn13, "matchtype": "ISBN-13"}

        for isbndb_book in isbndb_books.values():
            json_data: IsbndbBookJson = cast(IsbndbBookJson, orjson.loads(isbndb_book["json"]))
            json_data["subjects"] = json_data.get("subjects", None) or []
            isbndb_book["json"] = json_data

        # There seem to be a bunch of ISBNdb books with only a language, which is not very useful.
        isbndb_dict["isbndb_inner"] = [
            isbndb_book
            for isbndb_book in isbndb_books.values()
            if len(isbndb_book["json"].get("title") or "") > 0
            or len(isbndb_book["json"].get("title_long") or "") > 0
            or len(isbndb_book["json"].get("authors") or []) > 0
            or len(isbndb_book["json"].get("synopsis") or "") > 0
            or len(isbndb_book["json"].get("overview") or "") > 0
        ]

        if len(isbndb_dict["isbndb_inner"]) == 0:
            continue

        for index, isbndb_inner_dict in enumerate(isbndb_dict["isbndb_inner"]):
            isbndb_inner_dict["language_codes"] = get_bcp47_lang_codes(isbndb_inner_dict["json"].get("language") or "")
            isbndb_inner_dict["edition_varia_normalized"] = ", ".join(
                list(
                    dict.fromkeys(
                        [
                            item
                            for item in [
                                str(isbndb_inner_dict["json"].get("edition") or "").strip(),
                                str(isbndb_inner_dict["json"].get("date_published") or "").split("T")[0].strip(),
                            ]
                            if item != ""
                        ]
                    )
                )
            )
            isbndb_inner_dict["title_normalized"] = max([isbndb_inner_dict["json"].get("title") or "", isbndb_inner_dict["json"].get("title_long") or ""], key=len).strip()
            isbndb_inner_dict["year_normalized"] = ""
            potential_year = re.search(r"(\d\d\d\d)", str(isbndb_inner_dict["json"].get("date_published") or "").split("T")[0])
            if potential_year is not None:
                isbndb_inner_dict["year_normalized"] = potential_year[0]
            # There is often also isbndb_inner_dict['json']['image'], but sometimes images get added later, so we can make a guess ourselves.
            isbndb_inner_dict["cover_url_guess"] = f"https://images.isbndb.com/covers/{isbndb_inner_dict['isbn13'][-4:-2]}/{isbndb_inner_dict['isbn13'][-2:]}/{isbndb_inner_dict['isbn13']}.jpg"

            isbndb_inner_comments: CommentsDict = {
                "edition_varia_normalized": ("after", ["Anna's Archive version of the 'edition', and 'date_published' fields; combining them into a single field for display and search."]),
                "title_normalized": ("after", ["Anna's Archive version of the 'title', and 'title_long' fields; we take the longest of the two."]),
                "json": ("before", ["Raw JSON straight from the ISBNdb API."]),
                "cover_url_guess": ("after", ["Anna's Archive best guess of the cover URL, since sometimes the 'image' field is missing from the JSON."]),
                "year_normalized": ("after", ["Anna's Archive version of the year of publication, by extracting it from the 'date_published' field."]),
                "language_codes": ("before", ["Anna's Archive version of the 'language' field, where we attempted to parse them into BCP 47 tags."]),
                "matchtype": ("after", ["Whether the canonical ISBN-13 matched the API's ISBN-13, ISBN-10, or both."]),
            }
            isbndb_dict["isbndb_inner"][index] = add_comments_to_dict(isbndb_dict["isbndb_inner"][index], isbndb_inner_comments)

        isbndb_dict["file_unified_data"] = allthethings.utils.make_file_unified_data()
        allthethings.utils.add_isbns_unified(isbndb_dict["file_unified_data"], [canonical_isbn13])
        isbndb_dict["file_unified_data"]["cover_url_best"] = ""
        for isbndb_inner_dict in isbndb_dict["isbndb_inner"]:
            cover_url = (isbndb_inner_dict["json"].get("image") or "").strip().lower()
            if cover_url != "":
                isbndb_dict["file_unified_data"]["cover_url_best"] = cover_url
                break
        isbndb_dict["file_unified_data"]["cover_url_additional"] = [isbndb_inner_dict["cover_url_guess"] for isbndb_inner_dict in isbndb_dict["isbndb_inner"]]
        isbndb_dict["file_unified_data"]["title_additional"] = [isbndb_inner_dict["title_normalized"] for isbndb_inner_dict in isbndb_dict["isbndb_inner"]]
        isbndb_dict["file_unified_data"]["author_additional"] = [", ".join(isbndb_inner_dict["json"].get("authors") or []) for isbndb_inner_dict in isbndb_dict["isbndb_inner"]]
        isbndb_dict["file_unified_data"]["publisher_additional"] = [(isbndb_inner_dict["json"].get("publisher") or "").strip() for isbndb_inner_dict in isbndb_dict["isbndb_inner"]]
        isbndb_dict["file_unified_data"]["edition_varia_additional"] = [(isbndb_inner_dict.get("edition_varia_normalized") or "").strip() for isbndb_inner_dict in isbndb_dict["isbndb_inner"]]
        isbndb_dict["file_unified_data"]["year_additional"] = [(isbndb_inner_dict.get("year_normalized") or "").strip() for isbndb_inner_dict in isbndb_dict["isbndb_inner"]]
        isbndb_dict["file_unified_data"]["stripped_description_additional"] = [(isbndb_inner_dict["json"].get("synopsis") or "").strip() for isbndb_inner_dict in isbndb_dict["isbndb_inner"]] + [
            (isbndb_inner_dict["json"].get("overview") or "").strip() for isbndb_inner_dict in isbndb_dict["isbndb_inner"]
        ]
        isbndb_dict["file_unified_data"]["language_codes"] = combine_bcp47_lang_codes([isbndb_inner_dict["language_codes"] for isbndb_inner_dict in isbndb_dict["isbndb_inner"]])
        isbndb_dict["file_unified_data"]["added_date_unified"] = {"date_isbndb_scrape": "2022-09-01"}

        if isbndb_dict["file_unified_data"]["cover_url_best"] == "":
            isbndb_dict["file_unified_data"]["cover_url_best"] = max(isbndb_dict["file_unified_data"]["cover_url_additional"] + [""], key=len)
        isbndb_dict["file_unified_data"]["title_best"] = max(isbndb_dict["file_unified_data"]["title_additional"] + [""], key=len)
        isbndb_dict["file_unified_data"]["author_best"] = max(isbndb_dict["file_unified_data"]["author_additional"] + [""], key=len)
        isbndb_dict["file_unified_data"]["publisher_best"] = max(isbndb_dict["file_unified_data"]["publisher_additional"] + [""], key=len)
        isbndb_dict["file_unified_data"]["edition_varia_best"] = max(isbndb_dict["file_unified_data"]["edition_varia_additional"] + [""], key=len)
        isbndb_dict["file_unified_data"]["year_best"] = max(isbndb_dict["file_unified_data"]["year_additional"] + [""], key=len)
        isbndb_dict["file_unified_data"]["stripped_description_best"] = max(isbndb_dict["file_unified_data"]["stripped_description_additional"] + [""], key=len)

        isbndb_wrapper_comments: CommentsDict = {
            "requested_func": (
                "before",
                ["Metadata from our ISBNdb collection, augmented by Anna's Archive.", "More details at https://annas-archive.li/datasets", allthethings.utils.DICT_COMMENTS_NO_API_DISCLAIMER],
            ),
            "isbndb_inner": ("before", ["All matching records from the ISBNdb database."]),
        }
        isbndb_dicts.append(add_comments_to_dict(isbndb_dict, isbndb_wrapper_comments))

    return isbndb_dicts


def get_scihub_doi_dicts(session: Session, key: str, values: list[str]) -> list[ScihubDoiDict]:
    if key not in ["doi"]:
        raise Exception(f"Unexpected 'key' in get_scihub_doi_dicts: '{key}'")
    if len(values) == 0:
        return []

    scihub_dois = []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        cursor.execute("SELECT doi FROM scihub_dois WHERE doi IN %(values)s", {"values": [str(value).lower() for value in values]})
        scihub_dois = list(cursor.fetchall())
    except Exception as err:
        print(f"Error in get_scihub_doi_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    scihub_doi_dicts: list[ScihubDoiDict] = []
    for scihub_doi in scihub_dois:
        scihub_doi_dict: ScihubDoiDict = {
            "requested_func": "get_scihub_doi_dicts",
            "requested_key": key,
            "requested_value": scihub_doi["doi"],
            "canonical_record_url": "TODO:ALL_META_RECORDS",
            "debug_url": f"/db/source_record/get_scihub_doi_dicts/{key}/{scihub_doi['doi']}.json.html",
            "doi": scihub_doi["doi"].lower(),
            "file_unified_data": allthethings.utils.make_file_unified_data(),
        }
        allthethings.utils.add_identifier_unified(scihub_doi_dict["file_unified_data"], "filepath", allthethings.utils.prefix_filepath("scihub", f"{scihub_doi['doi'].lower().strip()}.pdf"))
        scihub_doi_dict["file_unified_data"]["content_type_best"] = "journal_article"
        allthethings.utils.add_identifier_unified(scihub_doi_dict["file_unified_data"], "doi", scihub_doi_dict["doi"].lower())
        scihub_doi_dict_comments: CommentsDict = {
            **allthethings.utils.COMMON_DICT_COMMENTS,
            "requested_func": (
                "before",
                [
                    "This is a file from Sci-Hub's dois-2022-02-12.7z dataset.",
                    "More details at https://annas-archive.li/datasets/scihub",
                    "The source URL is https://sci-hub.ru/datasets/dois-2022-02-12.7z",
                    allthethings.utils.DICT_COMMENTS_NO_API_DISCLAIMER,
                ],
            ),
        }
        scihub_doi_dicts.append(add_comments_to_dict(scihub_doi_dict, scihub_doi_dict_comments))
    return scihub_doi_dicts
