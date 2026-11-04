"""OpenLibrary source fetching functions."""

from typing import Any, cast
import orjson
import re
import datetime
import collections

from allthethings.page.types import (
    FileUnifiedData,
    OlBookDict,
    OlEdition,
    OlWork,
)
from sqlalchemy.orm import Session
from allthethings.extensions import engine
import allthethings.utils

from allthethings.page.helpers import (
    ol_languages,
    strip_description,
    get_bcp47_lang_codes,
    combine_bcp47_lang_codes,
)


def extract_ol_str_field(field: Any) -> str:
    if field is None:
        return ""
    if type(field) in [str, float, int]:
        return field
    return str(field.get("value")) or ""


def extract_ol_author_field(field: Any) -> str:
    if type(field) is str:
        return field
    elif "author" in field:
        if type(field["author"]) is str:
            return field["author"]
        elif "key" in field["author"]:
            return field["author"]["key"]
    elif "key" in field:
        return field["key"]
    return ""


def process_ol_book_dict(ol_book_dict: OlBookDict) -> FileUnifiedData:
    file_unified_data = allthethings.utils.make_file_unified_data()
    allthethings.utils.init_identifiers_and_classification_unified(ol_book_dict["edition"])
    allthethings.utils.add_isbns_unified(ol_book_dict["edition"], (ol_book_dict["edition"]["json"].get("isbn_10") or []) + (ol_book_dict["edition"]["json"].get("isbn_13") or []))
    for item in ol_book_dict["edition"]["json"].get("links") or []:
        title = (item.get("title") or "").strip()
        link = f"{item['url']}###{title}" if title != "" else item["url"]
        if len(link.encode()) < allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("link:") - 5:
            allthethings.utils.add_identifier_unified(ol_book_dict["edition"], "link", link)
    for item in ol_book_dict["edition"]["json"].get("lc_classifications") or []:
        # https://openlibrary.org/books/OL52784454M
        if len(item) > 50:
            continue
        allthethings.utils.add_classification_unified(ol_book_dict["edition"], allthethings.utils.OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING["lc_classifications"], item)
    for item in ol_book_dict["edition"]["json"].get("dewey_decimal_class") or []:
        allthethings.utils.add_classification_unified(ol_book_dict["edition"], allthethings.utils.OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING["dewey_decimal_class"], item)
    for item in ol_book_dict["edition"]["json"].get("dewey_number") or []:
        allthethings.utils.add_classification_unified(ol_book_dict["edition"], allthethings.utils.OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING["dewey_number"], item)
    for classification_type, items in (ol_book_dict["edition"]["json"].get("classifications") or {}).items():
        if classification_type == "annas_archive":  # Legacy field; removed from OL now.
            continue
        if classification_type in allthethings.utils.OPENLIB_TO_UNIFIED_IDENTIFIERS_MAPPING:
            # Sometimes identifiers are incorrectly in the classifications list
            for item in items:
                allthethings.utils.add_identifier_unified(ol_book_dict["edition"], allthethings.utils.OPENLIB_TO_UNIFIED_IDENTIFIERS_MAPPING[classification_type], item)
            continue
        if classification_type not in allthethings.utils.OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING:
            # TODO: Do a scrape / review of all classification types in OL.
            print(f"Warning: missing classification_type: {classification_type}")
            continue
        for item in items:
            allthethings.utils.add_classification_unified(ol_book_dict["edition"], allthethings.utils.OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING[classification_type], item)
    if ol_book_dict["work"]:
        allthethings.utils.init_identifiers_and_classification_unified(ol_book_dict["work"])
        allthethings.utils.add_identifier_unified(ol_book_dict["work"], "ol", ol_book_dict["work"]["ol_key"].replace("/works/", ""))
        for item in ol_book_dict["work"]["json"].get("lc_classifications") or []:
            allthethings.utils.add_classification_unified(ol_book_dict["work"], allthethings.utils.OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING["lc_classifications"], item)
        for item in ol_book_dict["work"]["json"].get("dewey_decimal_class") or []:
            allthethings.utils.add_classification_unified(ol_book_dict["work"], allthethings.utils.OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING["dewey_decimal_class"], item)
        for item in ol_book_dict["work"]["json"].get("dewey_number") or []:
            allthethings.utils.add_classification_unified(ol_book_dict["work"], allthethings.utils.OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING["dewey_number"], item)
        for classification_type, items in (ol_book_dict["work"]["json"].get("classifications") or {}).items():
            if classification_type == "annas_archive":  # Legacy field; removed from OL now.
                continue
            if classification_type in allthethings.utils.OPENLIB_TO_UNIFIED_IDENTIFIERS_MAPPING:
                # Sometimes identifiers are incorrectly in the classifications list
                for item in items:
                    allthethings.utils.add_identifier_unified(ol_book_dict["work"], allthethings.utils.OPENLIB_TO_UNIFIED_IDENTIFIERS_MAPPING[classification_type], item)
                continue
            if classification_type not in allthethings.utils.OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING:
                # TODO: Do a scrape / review of all classification types in OL.
                print(f"Warning: missing classification_type: {classification_type}")
                continue
            for item in items:
                allthethings.utils.add_classification_unified(ol_book_dict["work"], allthethings.utils.OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING[classification_type], item)
    for item in ol_book_dict["edition"]["json"].get("lccn") or []:
        if item is not None:
            # For some reason there's a bunch of nulls in the raw data here.
            allthethings.utils.add_identifier_unified(ol_book_dict["edition"], allthethings.utils.OPENLIB_TO_UNIFIED_IDENTIFIERS_MAPPING["lccn"], item)
    for item in ol_book_dict["edition"]["json"].get("oclc_numbers") or []:
        allthethings.utils.add_identifier_unified(ol_book_dict["edition"], allthethings.utils.OPENLIB_TO_UNIFIED_IDENTIFIERS_MAPPING["oclc_numbers"], item)
    if "ocaid" in ol_book_dict["edition"]["json"]:
        allthethings.utils.add_identifier_unified(ol_book_dict["edition"], "ocaid", ol_book_dict["edition"]["json"]["ocaid"])
    for identifier_type, items in (ol_book_dict["edition"]["json"].get("identifiers") or {}).items():
        if identifier_type == "annas_archive":  # Legacy field; removed from OL now.
            continue
        if "isbn" in identifier_type or identifier_type == "ean":
            allthethings.utils.add_isbns_unified(ol_book_dict["edition"], items)
            continue
        if identifier_type in allthethings.utils.OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING:
            # Sometimes classifications are incorrectly in the identifiers list
            for item in items:
                allthethings.utils.add_classification_unified(ol_book_dict["edition"], allthethings.utils.OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING[identifier_type], item)
            continue
        if identifier_type not in allthethings.utils.OPENLIB_TO_UNIFIED_IDENTIFIERS_MAPPING:
            # TODO: Do a scrape / review of all identifier types in OL.
            print(f"Warning: missing identifier_type: {identifier_type}")
            continue
        for item in items:
            allthethings.utils.add_identifier_unified(ol_book_dict["edition"], allthethings.utils.OPENLIB_TO_UNIFIED_IDENTIFIERS_MAPPING[identifier_type], item)

    ol_book_dict["aa_ol_derived"] = {}

    file_unified_data["language_codes"] = combine_bcp47_lang_codes(
        [get_bcp47_lang_codes((ol_languages.get(lang["key"]) or {"name": lang["key"]})["name"]) for lang in (ol_book_dict["edition"]["json"].get("languages") or [])]
    )
    # ol_book_dict['aa_ol_derived']['translated_from_codes'] = combine_bcp47_lang_codes([get_bcp47_lang_codes((ol_languages.get(lang['key']) or {'name':lang['key']})['name']) for lang in (ol_book_dict['edition']['json'].get('translated_from') or [])])

    file_unified_data["identifiers_unified"] = allthethings.utils.merge_unified_fields(
        [ol_book_dict["edition"]["identifiers_unified"], (ol_book_dict.get("work") or {"identifiers_unified": {}})["identifiers_unified"]]
    )
    file_unified_data["classifications_unified"] = allthethings.utils.merge_unified_fields(
        [ol_book_dict["edition"]["classifications_unified"], (ol_book_dict.get("work") or {"classifications_unified": {}})["classifications_unified"]]
    )

    file_unified_data["cover_url_best"] = ""
    if len(ol_book_dict["edition"]["json"].get("covers") or []) > 0:
        file_unified_data["cover_url_best"] = f"https://covers.openlibrary.org/b/id/{extract_ol_str_field(ol_book_dict['edition']['json']['covers'][0])}-L.jpg"
    elif ol_book_dict["work"] and len(ol_book_dict["work"]["json"].get("covers") or []) > 0:
        file_unified_data["cover_url_best"] = f"https://covers.openlibrary.org/b/id/{extract_ol_str_field(ol_book_dict['work']['json']['covers'][0])}-L.jpg"

    title_stripped: str = ""
    for title in ol_book_dict["edition"]["json"].get("other_titles") or []:
        if title_stripped := extract_ol_str_field(title).strip():
            file_unified_data["title_additional"].append(title_stripped)
            file_unified_data["title_best"] = title_stripped
    for title in ol_book_dict["edition"]["json"].get("work_titles") or []:
        if title_stripped := extract_ol_str_field(title).strip():
            file_unified_data["title_additional"].append(title_stripped)
            file_unified_data["title_best"] = title_stripped
    if ol_book_dict["work"] and "title" in ol_book_dict["work"]["json"] and (title_stripped := extract_ol_str_field(ol_book_dict["work"]["json"]["title"] or "").strip()):
        file_unified_data["title_additional"].append(title_stripped)
        file_unified_data["title_best"] = title_stripped
    if ("title" in ol_book_dict["edition"]["json"]) and (title_stripped := extract_ol_str_field(ol_book_dict["edition"]["json"]["title"])):
        if "title_prefix" in ol_book_dict["edition"]["json"]:
            title_stripped = extract_ol_str_field(ol_book_dict["edition"]["json"]["title_prefix"]) + " " + title_stripped
        if "subtitle" in ol_book_dict["edition"]["json"]:
            title_stripped += ": " + extract_ol_str_field(ol_book_dict["edition"]["json"]["subtitle"])
        file_unified_data["title_additional"].append(title_stripped)
        file_unified_data["title_best"] = title_stripped
    file_unified_data["title_best"] = file_unified_data["title_best"].replace(" : ", ": ").removesuffix(".")
    file_unified_data["title_additional"] = [title.replace(" : ", ": ").removesuffix(".") for title in file_unified_data["title_additional"]]

    if (authors_list := ", ".join([extract_ol_str_field(author["json"]["name"]) for author in ol_book_dict["authors"] if "name" in author["json"]])) != "":
        file_unified_data["author_best"] = authors_list
        file_unified_data["author_additional"].append(authors_list)
    if ("by_statement" in ol_book_dict["edition"]["json"]) and (by_statement := extract_ol_str_field(ol_book_dict["edition"]["json"]["by_statement"]).strip()) != "":
        file_unified_data["author_best"] = by_statement
        file_unified_data["author_additional"].append(by_statement)

    file_unified_data["author_best"] = file_unified_data["author_best"].replace(" ; ", "; ").replace(" , ", ", ").removesuffix(".")
    file_unified_data["author_additional"] = [author.replace(" ; ", "; ").replace(" , ", ", ").removesuffix(".") for author in file_unified_data["author_additional"]]

    file_unified_data["publisher_best"] = ("; ".join([extract_ol_str_field(field) for field in ol_book_dict["edition"]["json"].get("publishers") or []])).strip()
    if len(file_unified_data["publisher_best"]) == 0:
        file_unified_data["publisher_best"] = ("; ".join([extract_ol_str_field(field) for field in ol_book_dict["edition"]["json"].get("distributors") or []])).strip()

    ol_book_dict["aa_ol_derived"]["all_dates"] = [
        item.strip()
        for item in [
            extract_ol_str_field(ol_book_dict["edition"]["json"].get("publish_date")),
            extract_ol_str_field(ol_book_dict["edition"]["json"].get("copyright_date")),
            extract_ol_str_field(((ol_book_dict.get("work") or {}).get("json") or {}).get("first_publish_date")),
        ]
        if item and item.strip() != ""
    ]
    ol_book_dict["aa_ol_derived"]["longest_date_field"] = max([""] + ol_book_dict["aa_ol_derived"]["all_dates"])

    file_unified_data["edition_varia_best"] = ", ".join(
        [
            item.strip()
            for item in [
                *([extract_ol_str_field(field) for field in ol_book_dict["edition"]["json"].get("series") or []]),
                extract_ol_str_field(ol_book_dict["edition"]["json"].get("edition_name") or ""),
                *([extract_ol_str_field(field) for field in ol_book_dict["edition"]["json"].get("publish_places") or []]),
                # TODO: translate?
                allthethings.utils.marc_country_code_to_english(extract_ol_str_field(ol_book_dict["edition"]["json"].get("publish_country") or "")),
                ol_book_dict["aa_ol_derived"]["longest_date_field"],
            ]
            if item and item.strip() != ""
        ]
    )

    for date in [ol_book_dict["aa_ol_derived"]["longest_date_field"]] + ol_book_dict["aa_ol_derived"]["all_dates"]:
        potential_year = re.search(r"(\d\d\d\d)", date)
        if potential_year is not None:
            file_unified_data["year_best"] = potential_year[0]
            break

    descr: str = ""
    if ol_book_dict["work"] and "first_sentence" in ol_book_dict["work"]["json"] and (descr := strip_description(extract_ol_str_field(ol_book_dict["work"]["json"]["first_sentence"]))) != "":
        file_unified_data["stripped_description_best"] = descr
        file_unified_data["stripped_description_additional"].append(descr)
    if "first_sentence" in ol_book_dict["edition"]["json"] and (descr := strip_description(extract_ol_str_field(ol_book_dict["edition"]["json"]["first_sentence"]))) != "":
        file_unified_data["stripped_description_best"] = descr
        file_unified_data["stripped_description_additional"].append(descr)
    if ol_book_dict["work"] and "description" in ol_book_dict["work"]["json"] and (descr := strip_description(extract_ol_str_field(ol_book_dict["work"]["json"]["description"]))) != "":
        file_unified_data["stripped_description_best"] = descr
        file_unified_data["stripped_description_additional"].append(descr)
    if "description" in ol_book_dict["edition"]["json"] and (descr := strip_description(extract_ol_str_field(ol_book_dict["edition"]["json"]["description"]))) != "":
        file_unified_data["stripped_description_best"] = descr
        file_unified_data["stripped_description_additional"].append(descr)
    file_unified_data["stripped_description_best"] = file_unified_data["stripped_description_best"]

    if (
        "table_of_contents" in ol_book_dict["edition"]["json"]
        and (
            toc := "\n".join(
                [s for s in [item.get("title") if (type(item) is dict and "title" in item) else extract_ol_str_field(item) for item in ol_book_dict["edition"]["json"]["table_of_contents"]] if s]
            )
        )
        != ""
    ):
        file_unified_data["stripped_description_additional"].append(toc)

    file_unified_data["comments_multiple"] += [
        item.strip()
        for item in [
            extract_ol_str_field(ol_book_dict["edition"]["json"].get("notes") or ""),
            extract_ol_str_field(((ol_book_dict.get("work") or {}).get("json") or {}).get("notes") or ""),
            *[extract_ol_str_field(loc) for loc in (ol_book_dict["edition"]["json"].get("location") or [])],
        ]
        if item and item.strip() != ""
    ]

    # TODO: pull non-fiction vs fiction from "subjects" in ol_book_dicts_primary_linked, and make that more leading?

    return file_unified_data


def get_ol_book_dicts(session: Session, key: str, values: list[str]) -> list[OlBookDict]:
    if key != "ol_edition":
        raise Exception(f"Unsupported get_ol_dicts key: {key}")
    if not allthethings.utils.validate_ol_editions(values):
        raise Exception(f"Unsupported get_ol_dicts ol_edition value: {values}")
    if len(values) == 0:
        return []

    with engine.connect() as conn:
        cursor = allthethings.utils.get_cursor_ping_conn(conn)

        cursor.execute("SELECT * FROM ol_base WHERE ol_key IN %(ol_key)s", {"ol_key": [f"/books/{ol_edition}" for ol_edition in values]})
        ol_books = cursor.fetchall()

        ol_book_dicts: list[OlBookDict] = []
        for ol_book in ol_books:
            ol_edition = ol_book["ol_key"].removeprefix("/books/")
            ol_book_dict: OlBookDict = {
                "requested_func": "get_ol_book_dicts",
                "requested_key": key,
                "requested_value": ol_edition,
                "canonical_record_url": f"/ol/{ol_edition}",
                "debug_url": f"/db/source_record/get_ol_book_dicts/{key}/{ol_edition}.json.html",
                "ol_edition": ol_edition,
                "edition": cast(OlEdition, dict(ol_book)),
            }
            ol_book_dict["edition"]["json"] = orjson.loads(cast(str, ol_book_dict["edition"]["json"]))
            ol_book_dicts.append(ol_book_dict)

        # Load md5 links from bookmeta.cx
        bookmeta_md5s_by_ol_edition = collections.defaultdict(list)
        if len(ol_book_dicts) > 0:
            cursor.execute(
                "SELECT primary_id, ol_edition FROM annas_archive_meta__aacid__openlib_links WHERE ol_edition IN %(ol_edition)s",
                {"ol_edition": [ol_book_dict["ol_edition"] for ol_book_dict in ol_book_dicts]},
            )
            for row in cursor.fetchall():
                bookmeta_md5s_by_ol_edition[row["ol_edition"]].append(row["primary_id"])

        # Load works
        works_ol_keys = []
        for ol_book_dict in ol_book_dicts:
            ol_book_dict["work"] = None
            if "works" in ol_book_dict["edition"]["json"] and len(ol_book_dict["edition"]["json"]["works"]) > 0:
                work_ol_key = ol_book_dict["edition"]["json"]["works"][0]["key"]
                works_ol_keys.append(work_ol_key)
        if len(works_ol_keys) > 0:
            cursor.execute("SELECT * FROM ol_base WHERE ol_key IN %(ol_key)s", {"ol_key": list(dict.fromkeys(works_ol_keys))})
            ol_works_by_key = {ol_work["ol_key"]: ol_work for ol_work in cursor.fetchall()}
            for ol_book_dict in ol_book_dicts:
                ol_book_dict["work"] = None
                if "works" in ol_book_dict["edition"]["json"] and len(ol_book_dict["edition"]["json"]["works"]) > 0:
                    work_ol_key2 = ol_book_dict["edition"]["json"]["works"][0]["key"]
                    if work_ol_key2 in ol_works_by_key:
                        ol_book_dict["work"] = cast(OlWork, dict(ol_works_by_key[work_ol_key2]))
                        ol_book_dict["work"]["json"] = orjson.loads(cast(str, ol_book_dict["work"]["json"]))  # type: ignore[index]

        # Load authors
        author_keys = []
        author_keys_by_ol_edition = collections.defaultdict(list)
        for ol_book_dict in ol_book_dicts:
            if "authors" in ol_book_dict["edition"]["json"] and len(ol_book_dict["edition"]["json"]["authors"]) > 0:
                for author in ol_book_dict["edition"]["json"]["authors"]:
                    author_str = extract_ol_author_field(author)
                    if author_str != "" and author_str not in author_keys_by_ol_edition[ol_book_dict["ol_edition"]]:
                        author_keys.append(author_str)
                        author_keys_by_ol_edition[ol_book_dict["ol_edition"]].append(author_str)
            if ol_book_dict["work"] and "authors" in ol_book_dict["work"]["json"]:
                for author in ol_book_dict["work"]["json"]["authors"]:
                    author_str = extract_ol_author_field(author)
                    if author_str != "" and author_str not in author_keys_by_ol_edition[ol_book_dict["ol_edition"]]:
                        author_keys.append(author_str)
                        author_keys_by_ol_edition[ol_book_dict["ol_edition"]].append(author_str)
            ol_book_dict["authors"] = []

        if len(author_keys) > 0:
            author_keys = list(dict.fromkeys(author_keys))
            cursor.execute("SELECT * FROM ol_base WHERE ol_key IN %(ol_key)s", {"ol_key": author_keys})
            unredirected_ol_authors = {ol_author["ol_key"]: ol_author for ol_author in cursor.fetchall()}
            author_redirect_mapping = {}
            for unredirected_ol_author in list(unredirected_ol_authors.values()):
                if unredirected_ol_author["type"] == "/type/redirect":
                    json = orjson.loads(unredirected_ol_author["json"])
                    if "location" not in json:
                        continue
                    author_redirect_mapping[unredirected_ol_author["ol_key"]] = json["location"]
            redirected_ol_authors = []
            redirected_ol_author_keys = [ol_key for ol_key in author_redirect_mapping.values() if ol_key not in author_keys]
            if len(redirected_ol_author_keys) > 0:
                cursor.execute("SELECT * FROM ol_base WHERE ol_key IN %(ol_key)s", {"ol_key": redirected_ol_author_keys})
                redirected_ol_authors = {ol_author["ol_key"]: ol_author for ol_author in cursor.fetchall()}
            for ol_book_dict in ol_book_dicts:
                ol_authors = []
                for author_ol_key in author_keys_by_ol_edition[ol_book_dict["ol_edition"]]:
                    if author_ol_key in author_redirect_mapping:
                        remapped_author_ol_key = author_redirect_mapping[author_ol_key]
                        if remapped_author_ol_key in redirected_ol_authors:
                            ol_authors.append(redirected_ol_authors[remapped_author_ol_key])
                        elif remapped_author_ol_key in unredirected_ol_authors:
                            ol_authors.append(unredirected_ol_authors[remapped_author_ol_key])
                    elif author_ol_key in unredirected_ol_authors:
                        ol_authors.append(unredirected_ol_authors[author_ol_key])
                for author in ol_authors:
                    if author["type"] == "/type/redirect":
                        # Yet another redirect.. this is too much for now, skipping.
                        continue
                    if author["type"] == "/type/delete":
                        # Deleted, not sure how to handle this, skipping.
                        continue
                    if author["type"] != "/type/author":
                        print(f"Warning: found author without /type/author: {author}")
                        continue
                    author_dict = dict(author)
                    author_dict["json"] = orjson.loads(author_dict["json"])
                    ol_book_dict["authors"].append(author_dict)

        for ol_book_dict in ol_book_dicts:
            ol_book_dict["file_unified_data"] = process_ol_book_dict(ol_book_dict)
            allthethings.utils.add_identifier_unified(ol_book_dict["file_unified_data"], "ol", ol_book_dict["ol_edition"])
            for bookmeta_md5 in bookmeta_md5s_by_ol_edition[ol_book_dict["ol_edition"]]:
                allthethings.utils.add_identifier_unified(ol_book_dict["file_unified_data"], "md5", bookmeta_md5)

            for item in ol_book_dict["edition"]["json"].get("subjects") or []:
                allthethings.utils.add_classification_unified(
                    ol_book_dict["file_unified_data"], "openlib_subject", item.encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("openlib_subject:") - 5].decode(errors="replace")
                )

            for source_record_code in ol_book_dict["edition"]["json"].get("source_records") or []:
                if source_record_code is None:
                    continue
                # Logic roughly based on https://github.com/internetarchive/openlibrary/blob/e7e8aa5b/openlibrary/templates/history/sources.html#L27
                if "/" not in source_record_code and "_meta.mrc:" in source_record_code:
                    allthethings.utils.add_identifier_unified(ol_book_dict["file_unified_data"], "openlib_source_record", "ia:" + source_record_code.split("_", 1)[0])
                else:
                    allthethings.utils.add_identifier_unified(ol_book_dict["file_unified_data"], "openlib_source_record", source_record_code.replace("marc:", ""))

            created_normalized = ""
            if len(created_normalized) == 0 and "created" in ol_book_dict["edition"]["json"]:
                created_normalized = extract_ol_str_field(ol_book_dict["edition"]["json"]["created"]).strip()
            if len(created_normalized) == 0 and ol_book_dict["work"] and "created" in ol_book_dict["work"]["json"]:
                created_normalized = extract_ol_str_field(ol_book_dict["work"]["json"]["created"]).strip()
            if len(created_normalized) > 0:
                file_unified_data = ol_book_dict["file_unified_data"]
                if "." in created_normalized:
                    file_unified_data["added_date_unified"]["date_ol_source"] = datetime.datetime.strptime(created_normalized, "%Y-%m-%dT%H:%M:%S.%f").isoformat().split("T", 1)[0]
                else:
                    file_unified_data["added_date_unified"]["date_ol_source"] = datetime.datetime.strptime(created_normalized, "%Y-%m-%dT%H:%M:%S").isoformat().split("T", 1)[0]

        return ol_book_dicts
