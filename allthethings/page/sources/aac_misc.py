"""Miscellaneous AAC source fetching functions."""

from typing import Any, cast
import orjson
import re
import datetime
import traceback
import string
import xmltodict
import base64
import pymysql.cursors
import collections

from allthethings.page.types import (
    FileUnifiedData,
    OlBookDict,
    OlJsonFull,
    AacMagzdbBookDict,
    AacNexusstcBookDict,
    AacEdsebkBookDict,
    AacCerlalcBookDict,
    AacGbooksBookDict,
    AacGoodreadsBookDict,
    AacIsbngrpBookDict,
    AacLibbyBookDict,
    AacRgbBookDict,
    AacTrantorBookDict,
    AacAiritibooksBookDict,
    AacBloomsburyBookDict,
    AacChineseArchitectureBookDict,
    AacHentaiBookDict,
    AacKulturpassBookDict,
    AacHathiBookDict,
    AacHuawenLibraryBookDict,
    AacPtpressBookDict,
    AacSciencereadingBookDict,
    AacShukuiBookDict,
    AacSklibBookDict,
    AacTwlibraryBookDict,
    AacWanfangBookDict,
    AacZjjdBookDict,
    AacMotwBookDict,
    AacZhizhenBookDict,
    AacCzechOo42hcksBookDict,
)
from sqlalchemy.orm import Session
import allthethings.openlibrary_marc.parse
import allthethings.marc.marc_json
import allthethings.utils

from allthethings.page.helpers import (
    strip_description,
    get_bcp47_lang_codes,
    combine_bcp47_lang_codes,
)

# Import process_ol_book_dict from ol module (same package)
from allthethings.page.sources.ol import process_ol_book_dict


def get_aac_magzdb_book_dicts(session: Session, key: str, values: list[str]) -> list[AacMagzdbBookDict]:
    if len(values) == 0:
        return []

    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "magzdb_id":
            cursor.execute(
                "SELECT byte_offset, byte_length, primary_id, SUBSTRING(primary_id, 8) AS requested_value FROM annas_archive_meta__aacid__magzdb_records WHERE primary_id IN %(values)s",
                {"values": [f"record_{value}" for value in values]},
            )
        elif key == "md5":
            cursor.execute(
                "SELECT byte_offset, byte_length, primary_id, annas_archive_meta__aacid__magzdb_records__multiple_md5.md5 as requested_value FROM annas_archive_meta__aacid__magzdb_records JOIN annas_archive_meta__aacid__magzdb_records__multiple_md5 USING (aacid) WHERE annas_archive_meta__aacid__magzdb_records__multiple_md5.md5 IN %(values)s",
                {"values": values},
            )
        else:
            raise Exception(f"Unexpected 'key' in get_aac_magzdb_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_magzdb_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    requested_values = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        requested_values.append(row["requested_value"])

    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_requested_value = {}
    publication_ids = set()
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "magzdb_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_requested_value[requested_values[index]] = aac_record
        publication_ids.add(aac_record["metadata"]["record"]["publicationId"])

    publication_offsets_and_lengths = []
    if len(publication_ids) > 0:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        cursor.execute(
            "SELECT byte_offset, byte_length FROM annas_archive_meta__aacid__magzdb_records WHERE primary_id IN %(values)s", {"values": [f"publication_{pubid}" for pubid in publication_ids]}
        )
        for row in cursor.fetchall():
            publication_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
    publication_aac_records_by_id = {}
    for line_bytes in allthethings.utils.get_lines_from_aac_file(cursor, "magzdb_records", publication_offsets_and_lengths):
        aac_record = orjson.loads(line_bytes)
        publication_aac_records_by_id[aac_record["metadata"]["record"]["id"]] = aac_record

    aac_magzdb_book_dicts: list[AacMagzdbBookDict] = []
    for requested_value, aac_record in aac_records_by_requested_value.items():
        publication_aac_record = publication_aac_records_by_id[aac_record["metadata"]["record"]["publicationId"]]

        aac_magzdb_book_dict: AacMagzdbBookDict = {
            "requested_func": "get_aac_magzdb_book_dicts",
            "requested_key": key,
            "requested_value": requested_value,
            "canonical_record_url": f"/magzdb/{aac_record['metadata']['record']['id']}",
            "debug_url": f"/db/source_record/get_aac_magzdb_book_dicts/{key}/{requested_value}.json.html",
            "id": aac_record["metadata"]["record"]["id"],
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
            "publication_aac_record": publication_aac_record,
        }
        aac_magzdb_book_dict["file_unified_data"]["added_date_unified"]["date_magzdb_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_magzdb_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_magzdb_book_dict["file_unified_data"], "aacid", publication_aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_magzdb_book_dict["file_unified_data"], "magzdb", aac_record["metadata"]["record"]["id"])
        allthethings.utils.add_classification_unified(aac_magzdb_book_dict["file_unified_data"], "magzdb_pub", publication_aac_record["metadata"]["record"]["id"])

        for keyword in (publication_aac_record["metadata"]["record"]["topic"] or "").split(";"):
            keyword_stripped = keyword.strip()
            if keyword_stripped != "":
                allthethings.utils.add_classification_unified(aac_magzdb_book_dict["file_unified_data"], "magzdb_keyword", keyword_stripped)

        issn_stripped = (publication_aac_record["metadata"]["record"]["issn"] or "").strip()
        if issn_stripped != "":
            allthethings.utils.add_issn_unified(aac_magzdb_book_dict["file_unified_data"], issn_stripped)

        aac_magzdb_book_dict["file_unified_data"]["title_best"] = (
            f"{publication_aac_record['metadata']['record']['title'].strip()} {aac_record['metadata']['record']['year'] or ''} № {(aac_record['metadata']['record']['edition'] or '').strip()}"
        )
        aac_magzdb_book_dict["file_unified_data"]["title_additional"] = []
        for aka in (publication_aac_record["metadata"]["record"]["aka"] or "").split(";"):
            aka_stripped = aka.strip()
            if aka_stripped != "":
                aac_magzdb_book_dict["file_unified_data"]["title_additional"].append(
                    f"{aka_stripped} {aac_record['metadata']['record']['year'] or ''} № {(aac_record['metadata']['record']['edition'] or '').strip()}"
                )

        if (aac_record["metadata"]["record"]["year"] or 0) != 0:
            aac_magzdb_book_dict["file_unified_data"]["year_best"] = str(aac_record["metadata"]["record"]["year"])

        aac_magzdb_book_dict["file_unified_data"]["language_codes"] = combine_bcp47_lang_codes(
            [get_bcp47_lang_codes(language.strip()) for language in publication_aac_record["metadata"]["record"]["language"].split(";")]
        )

        place_of_publication_stripped = (publication_aac_record["metadata"]["record"]["placeOfPublication"] or "").strip()
        if place_of_publication_stripped != "":
            aac_magzdb_book_dict["file_unified_data"]["edition_varia_best"] = place_of_publication_stripped

        stripped_description = strip_description(publication_aac_record["metadata"]["record"]["description"] or "")
        if stripped_description != "":
            aac_magzdb_book_dict["file_unified_data"]["stripped_description_best"] = stripped_description

        year_range_stripped = (publication_aac_record["metadata"]["record"]["yearRange"] or "").strip()
        if year_range_stripped != "":
            aac_magzdb_book_dict["file_unified_data"]["comments_multiple"].append(year_range_stripped)

        for previous_edition in publication_aac_record["metadata"]["record"]["previousEditions"] or []:
            aac_magzdb_book_dict["file_unified_data"]["comments_multiple"].append(f"Previous edition: magzdb_pub:{previous_edition}")
        for subsequent_edition in publication_aac_record["metadata"]["record"]["subsequentEditions"] or []:
            aac_magzdb_book_dict["file_unified_data"]["comments_multiple"].append(f"Subsequent edition: magzdb_pub:{subsequent_edition}")
        for supplementary_edition in publication_aac_record["metadata"]["record"]["supplementaryEditions"] or []:
            aac_magzdb_book_dict["file_unified_data"]["comments_multiple"].append(f"Supplementary edition: magzdb_pub:{supplementary_edition}")

        for upload in aac_record["metadata"]["record"]["uploads"]:
            if upload["sizeB"] < 1000:
                continue

            extension = (upload["format"] or "").rsplit("/", 1)[-1]

            if key == "md5":
                if (upload["md5"] or "").lower() != requested_value:
                    continue
                aac_magzdb_book_dict["file_unified_data"]["extension_best"] = extension.lower()
                aac_magzdb_book_dict["file_unified_data"]["filesize_best"] = upload["sizeB"] or 0
                content_type_stripped = (upload["contentType"] or "").strip()
                if content_type_stripped != "":
                    aac_magzdb_book_dict["file_unified_data"]["comments_multiple"].append(content_type_stripped)
                author_stripped = (upload["author"] or "").strip()
                if author_stripped != "":
                    aac_magzdb_book_dict["file_unified_data"]["comments_multiple"].append(f"Uploaded by: {author_stripped}")
                note_stripped = (upload["note"] or "").strip()
                if note_stripped != "":
                    aac_magzdb_book_dict["file_unified_data"]["comments_multiple"].append(note_stripped)

            extension_with_dot = f".{extension}" if extension else ""
            if (upload["md5"] or "") != "":
                allthethings.utils.add_identifier_unified(aac_magzdb_book_dict["file_unified_data"], "md5", upload["md5"].lower())
                allthethings.utils.add_identifier_unified(
                    aac_magzdb_book_dict["file_unified_data"],
                    "filepath",
                    allthethings.utils.prefix_filepath(
                        "magzdb",
                        f"{publication_aac_record['metadata']['record']['title'].strip()}/{aac_record['metadata']['record']['year']}/{(aac_record['metadata']['record']['edition'] or '').strip()}/{upload['md5'].lower()}{extension_with_dot}",
                    ),
                )
            else:
                allthethings.utils.add_identifier_unified(
                    aac_magzdb_book_dict["file_unified_data"],
                    "filepath",
                    allthethings.utils.prefix_filepath(
                        "magzdb",
                        f"{publication_aac_record['metadata']['record']['title'].strip()}/{aac_record['metadata']['record']['year']}/{(aac_record['metadata']['record']['edition'] or '').strip()}{extension_with_dot}",
                    ),
                )

            allthethings.utils.add_classification_unified(aac_magzdb_book_dict["file_unified_data"], "filesize_bytes", int(upload["sizeB"]))

        aac_magzdb_book_dict["file_unified_data"]["content_type_best"] = "magazine"
        aac_magzdb_book_dicts.append(aac_magzdb_book_dict)
    return aac_magzdb_book_dicts


def get_nexusstc_ids(ids: dict[str, Any], key: str) -> list[str]:
    if type(ids) is not dict:
        raise Exception(f"Unexpected {ids=}")
    if key not in ids:
        return []
    if ids[key] is None:
        return []
    if type(ids[key]) is list:
        return ids[key]
    if type(ids[key]) in [str, float, int]:
        return [str(ids[key])]
    raise Exception(f"Unexpected {key=} in {ids=}")


def get_aac_nexusstc_book_dicts(session: Session, key: str, values: list[str]) -> list[AacNexusstcBookDict]:
    if len(values) == 0:
        return []

    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key in ["nexusstc_id", "nexusstc_download"]:
            cursor.execute(
                "SELECT byte_offset, byte_length, primary_id, primary_id AS requested_value FROM annas_archive_meta__aacid__nexusstc_records WHERE primary_id IN %(values)s", {"values": values}
            )
        elif key == "md5":
            cursor.execute(
                "SELECT byte_offset, byte_length, primary_id, annas_archive_meta__aacid__nexusstc_records__multiple_md5.md5 as requested_value FROM annas_archive_meta__aacid__nexusstc_records JOIN annas_archive_meta__aacid__nexusstc_records__multiple_md5 USING (aacid) WHERE annas_archive_meta__aacid__nexusstc_records__multiple_md5.md5 IN %(values)s",
                {"values": values},
            )
        else:
            raise Exception(f"Unexpected 'key' in get_aac_nexusstc_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_nexusstc_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    requested_values = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        requested_values.append(row["requested_value"])

    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_requested_value = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "nexusstc_records", record_offsets_and_lengths)):
        try:
            aac_record = orjson.loads(line_bytes)
        except Exception:
            raise Exception(f"Invalid JSON in get_aac_nexusstc_book_dicts: {line_bytes=}")
        aac_records_by_requested_value[requested_values[index]] = aac_record

    aac_nexusstc_book_dicts: list[AacNexusstcBookDict] = []
    for requested_value, aac_record in aac_records_by_requested_value.items():
        aac_nexusstc_book_dict: AacNexusstcBookDict = {
            "requested_func": "get_aac_nexusstc_book_dicts",
            "requested_key": key,
            "requested_value": requested_value,
            "canonical_record_url": f"/nexusstc/{aac_record['metadata']['nexus_id']}",
            "debug_url": f"/db/source_record/get_aac_nexusstc_book_dicts/{key}/{requested_value}.json.html",
            "id": aac_record["metadata"]["nexus_id"],
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aa_nexusstc_derived": {
                "cid_only_links": [],
            },
            "aac_record": aac_record,
        }
        aac_nexusstc_book_dict["file_unified_data"]["added_date_unified"]["date_nexusstc_source_update"] = (
            datetime.datetime.fromtimestamp(aac_record["metadata"]["record"]["updated_at"][0]).isoformat().split("T", 1)[0]
        )

        metadata = {}
        if len(aac_record["metadata"]["record"]["metadata"]) == 1:
            metadata = aac_record["metadata"]["record"]["metadata"][0]
        elif len(aac_record["metadata"]["record"]["metadata"]) > 1:
            raise Exception(f"Unexpected {aac_record['metadata']['record']['metadata'][0]=}")

        allthethings.utils.add_identifier_unified(aac_nexusstc_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_nexusstc_book_dict["file_unified_data"], "nexusstc", aac_record["metadata"]["nexus_id"])

        for doi in get_nexusstc_ids(aac_record["metadata"]["record"]["id"][0], "dois"):
            allthethings.utils.add_identifier_unified(aac_nexusstc_book_dict["file_unified_data"], "doi", doi.lower())
        for zlibrary_id in get_nexusstc_ids(aac_record["metadata"]["record"]["id"][0], "zlibrary_ids"):
            allthethings.utils.add_identifier_unified(aac_nexusstc_book_dict["file_unified_data"], "zlib", zlibrary_id)
        for libgen_id in get_nexusstc_ids(aac_record["metadata"]["record"]["id"][0], "libgen_ids"):
            allthethings.utils.add_identifier_unified(aac_nexusstc_book_dict["file_unified_data"], "lgrsnf", libgen_id)
        for manualslib_id in get_nexusstc_ids(aac_record["metadata"]["record"]["id"][0], "manualslib_id"):
            allthethings.utils.add_identifier_unified(aac_nexusstc_book_dict["file_unified_data"], "manualslib", manualslib_id)
        for iso in get_nexusstc_ids(aac_record["metadata"]["record"]["id"][0], "internal_iso"):
            allthethings.utils.add_identifier_unified(aac_nexusstc_book_dict["file_unified_data"], "iso", iso)
        for british_standard in get_nexusstc_ids(aac_record["metadata"]["record"]["id"][0], "internal_bs"):
            allthethings.utils.add_identifier_unified(aac_nexusstc_book_dict["file_unified_data"], "british_standard", british_standard)
        for pubmed_id in get_nexusstc_ids(aac_record["metadata"]["record"]["id"][0], "pubmed_id"):
            allthethings.utils.add_identifier_unified(aac_nexusstc_book_dict["file_unified_data"], "pmid", pubmed_id)
        allthethings.utils.add_isbns_unified(aac_nexusstc_book_dict["file_unified_data"], get_nexusstc_ids(metadata, "isbns"))
        allthethings.utils.add_isbns_unified(aac_nexusstc_book_dict["file_unified_data"], get_nexusstc_ids(metadata, "parent_isbns"))
        for issn in get_nexusstc_ids(metadata, "issns"):
            allthethings.utils.add_issn_unified(aac_nexusstc_book_dict["file_unified_data"], issn)
        for author in aac_record["metadata"]["record"]["authors"]:
            if "orcid" in author:
                allthethings.utils.add_orcid_unified(aac_nexusstc_book_dict["file_unified_data"], author["orcid"])
        # `ark_ids` appears to never be present.

        if len(aac_record["metadata"]["record"]["issued_at"]) > 0:
            issued_at = None
            try:
                issued_at = datetime.datetime.fromtimestamp(aac_record["metadata"]["record"]["issued_at"][0])
            except Exception:
                pass
            if issued_at is not None:
                if allthethings.utils.validate_year(issued_at.year):
                    aac_nexusstc_book_dict["file_unified_data"]["added_date_unified"]["date_nexusstc_source_issued_at"] = issued_at.isoformat().split("T", 1)[0]
                    aac_nexusstc_book_dict["file_unified_data"]["year_best"] = str(issued_at.year)
        if len(((metadata.get("event") or {}).get("start") or {}).get("date-parts") or []) > 0:
            potential_year = str(metadata["event"]["start"]["date-parts"][0])
            if allthethings.utils.validate_year(potential_year):
                aac_nexusstc_book_dict["file_unified_data"]["year_best"] = potential_year

        for tag in aac_record["metadata"]["record"]["tags"] or []:
            for sub_tag in tag.split(","):
                sub_tag_stripped = sub_tag.strip()[0:50]
                if sub_tag_stripped != "":
                    allthethings.utils.add_classification_unified(aac_nexusstc_book_dict["file_unified_data"], "nexusstc_tag", sub_tag_stripped)

        title_stripped = aac_record["metadata"]["record"]["title"][0].strip() if len(aac_record["metadata"]["record"]["title"]) > 0 else ""
        if title_stripped != "":
            aac_nexusstc_book_dict["file_unified_data"]["title_best"] = title_stripped

        publisher_stripped = (metadata.get("publisher") or "").strip()
        if publisher_stripped != "":
            aac_nexusstc_book_dict["file_unified_data"]["publisher_best"] = publisher_stripped

        abstract_stripped = strip_description(aac_record["metadata"]["record"]["abstract"][0]) if len(aac_record["metadata"]["record"]["abstract"]) > 0 else ""
        if abstract_stripped != "":
            aac_nexusstc_book_dict["file_unified_data"]["stripped_description_best"] = abstract_stripped

        authors = []
        for author in aac_record["metadata"]["record"]["authors"]:
            if "name" in author:
                name_stripped = author["name"].strip()
                if name_stripped != "":
                    authors.append(name_stripped)
            elif ("family" in author) and ("given" in author):
                family_stripped = author["family"].strip()
                given_stripped = author["given"].strip()
                name = []
                if given_stripped != "":
                    name.append(given_stripped)
                if family_stripped != "":
                    name.append(family_stripped)
                if len(name) > 0:
                    authors.append(" ".join(name))
            elif "family" in author:
                family_stripped = author["family"].strip()
                if family_stripped != "":
                    authors.append(family_stripped)
            elif "given" in author:
                given_stripped = author["given"].strip()
                if given_stripped != "":
                    authors.append(given_stripped)
            elif list(author.keys()) == ["sequence"]:
                pass
            elif list(author.keys()) == []:
                pass
            else:
                raise Exception(f"Unexpected {author=}")
        if len(authors) > 0:
            aac_nexusstc_book_dict["file_unified_data"]["author_best"] = "; ".join(authors)

        edition_varia_normalized = []
        if len(str(metadata.get("container_title") or "").strip()) > 0:
            edition_varia_normalized.append(str(metadata["container_title"]).strip())
        if len(str(metadata.get("series") or "").strip()) > 0:
            edition_varia_normalized.append(str(metadata["series"]).strip())
        if len(str(metadata.get("volume") or "").strip()) > 0:
            edition_varia_normalized.append(str(metadata["volume"]).strip())
        if len(str(metadata.get("edition") or "").strip()) > 0:
            edition_varia_normalized.append(str(metadata["edition"]).strip())
        if len(str(metadata.get("brand_name") or "").strip()) > 0:
            edition_varia_normalized.append(str(metadata["brand_name"]).strip())
        if len(metadata.get("model_names") or []) > 0:
            for model_name in metadata["model_names"]:
                edition_varia_normalized.append(str(model_name).strip())
        if len(str(metadata.get("category") or "").strip()) > 0:
            edition_varia_normalized.append(str(metadata["category"]).strip())
        if len(str((metadata.get("event") or {}).get("acronym") or "").strip()) > 0:
            edition_varia_normalized.append(str(metadata["event"]["acronym"]).strip())
        if len(str((metadata.get("event") or {}).get("name") or "").strip()) > 0:
            edition_varia_normalized.append(str(metadata["event"]["name"]).strip())
        if len(str((metadata.get("event") or {}).get("location") or "").strip()) > 0:
            edition_varia_normalized.append(str(metadata["event"]["location"]).strip())
        if aac_nexusstc_book_dict["file_unified_data"]["year_best"] != "":
            edition_varia_normalized.append(aac_nexusstc_book_dict["file_unified_data"]["year_best"])
        aac_nexusstc_book_dict["file_unified_data"]["edition_varia_best"] = ", ".join(edition_varia_normalized)

        if metadata != {}:
            aac_nexusstc_book_dict["file_unified_data"]["comments_multiple"].append(orjson.dumps(metadata).decode())

        aac_nexusstc_book_dict["file_unified_data"]["language_codes"] = combine_bcp47_lang_codes([get_bcp47_lang_codes(language.strip()) for language in aac_record["metadata"]["record"]["languages"]])

        # 10609438 "journal-article"
        # 5741360 "wiki" (we filter this out)
        # 1651305 "book-chapter"
        # 917778 "posted-content"
        # 763539 "proceedings-article"
        # 168344 "book"
        # 95645 "other"
        # 84247 "component"
        # 56201 "monograph"
        # 49194 "edited-book"
        # 43758 "report"
        # 28024 "reference-entry"
        # 12789 "grant"
        # 8284 "report-component"
        # 3706 "book-section"
        # 2818 "book-part"
        # 2675 "reference-book"
        # 2356 "standard"
        # 647 "magazine"
        # 630 "database"
        # 69 null
        if len(aac_record["metadata"]["record"]["type"]) == 1:
            if aac_record["metadata"]["record"]["type"][0] == "journal-article":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "journal_article"
            elif aac_record["metadata"]["record"]["type"][0] == "journal-issue":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "magazine"
            elif aac_record["metadata"]["record"]["type"][0] == "journal-volume":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "magazine"
            elif aac_record["metadata"]["record"]["type"][0] == "journal":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "magazine"
            elif aac_record["metadata"]["record"]["type"][0] == "proceedings-article":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "journal_article"
            elif aac_record["metadata"]["record"]["type"][0] == "proceedings":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "magazine"
            elif aac_record["metadata"]["record"]["type"][0] == "proceedings-series":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "magazine"
            elif aac_record["metadata"]["record"]["type"][0] == "dataset":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "other"
            elif aac_record["metadata"]["record"]["type"][0] == "component":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "other"
            elif aac_record["metadata"]["record"]["type"][0] == "report":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "journal_article"
            elif aac_record["metadata"]["record"]["type"][0] == "report-component":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "journal_article"
            elif aac_record["metadata"]["record"]["type"][0] == "report-series":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"
            elif aac_record["metadata"]["record"]["type"][0] == "standard":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "standards_document"
            elif aac_record["metadata"]["record"]["type"][0] == "standard-series":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "standards_document"
            elif aac_record["metadata"]["record"]["type"][0] == "edited-book":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"
            elif aac_record["metadata"]["record"]["type"][0] == "monograph":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"
            elif aac_record["metadata"]["record"]["type"][0] == "reference-book":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = ""  # So it defaults to book_unknown
            elif aac_record["metadata"]["record"]["type"][0] == "book":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = ""  # So it defaults to book_unknown
            elif aac_record["metadata"]["record"]["type"][0] == "book-series":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = ""  # So it defaults to book_unknown
            elif aac_record["metadata"]["record"]["type"][0] == "book-set":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = ""  # So it defaults to book_unknown
            elif aac_record["metadata"]["record"]["type"][0] == "book-chapter":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "other"
            elif aac_record["metadata"]["record"]["type"][0] == "book-section":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "other"
            elif aac_record["metadata"]["record"]["type"][0] == "book-part":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "other"
            elif aac_record["metadata"]["record"]["type"][0] == "book-track":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "other"
            elif aac_record["metadata"]["record"]["type"][0] == "reference-entry":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "other"
            elif aac_record["metadata"]["record"]["type"][0] == "dissertation":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"
            elif aac_record["metadata"]["record"]["type"][0] == "posted-content":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "journal_article"
            elif aac_record["metadata"]["record"]["type"][0] == "peer-review":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "other"
            elif aac_record["metadata"]["record"]["type"][0] == "other":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "other"
            elif aac_record["metadata"]["record"]["type"][0] == "magazine":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "magazine"
            elif aac_record["metadata"]["record"]["type"][0] == "chapter":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "other"
            elif aac_record["metadata"]["record"]["type"][0] == "manual":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"
            elif aac_record["metadata"]["record"]["type"][0] == "wiki":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "other"
            elif aac_record["metadata"]["record"]["type"][0] == "grant":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "other"
            elif aac_record["metadata"]["record"]["type"][0] == "database":
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "other"
            elif aac_record["metadata"]["record"]["type"][0] is None:
                aac_nexusstc_book_dict["file_unified_data"]["content_type_best"] = "other"
            else:
                raise Exception(f"Unexpected {aac_record['metadata']['record']['type'][0]=}")
        elif len(aac_record["metadata"]["record"]["type"]) > 1:
            raise Exception(f"Unexpected {aac_record['metadata']['record']['type']=}")

        for link in aac_record["metadata"]["record"]["links"]:
            # print(f"{key=} {link=}")
            if key == "md5":
                if (link.get("md5") or "").lower() != requested_value:
                    continue
                if (link.get("cid") or "") != "":
                    aac_nexusstc_book_dict["file_unified_data"]["ipfs_infos"].append({"ipfs_cid": link["cid"], "from": f"nexusstc{len(aac_nexusstc_book_dict['file_unified_data']['ipfs_infos'])+1}"})
                aac_nexusstc_book_dict["file_unified_data"]["extension_best"] = (link.get("extension") or "").lower()
                aac_nexusstc_book_dict["file_unified_data"]["filesize_best"] = link.get("filesize") or 0
            elif key == "nexusstc_download":
                if (link.get("cid") or "") != "":
                    aac_nexusstc_book_dict["file_unified_data"]["ipfs_infos"].append({"ipfs_cid": link["cid"], "from": f"nexusstc{len(aac_nexusstc_book_dict['file_unified_data']['ipfs_infos'])+1}"})
                # This will overwrite/combine different link records if they exist, but that's okay.
                aac_nexusstc_book_dict["file_unified_data"]["extension_best"] = (link.get("extension") or "").lower()
                aac_nexusstc_book_dict["file_unified_data"]["filesize_best"] = link.get("filesize") or 0

            if (link.get("md5") or "") != "":
                allthethings.utils.add_identifier_unified(aac_nexusstc_book_dict["file_unified_data"], "md5", link["md5"].lower())
                extension_with_dot = f".{link['extension'].lower()}" if (link.get("extension") or "") != "" else ""
                allthethings.utils.add_identifier_unified(
                    aac_nexusstc_book_dict["file_unified_data"],
                    "filepath",
                    allthethings.utils.prefix_filepath(
                        "nexusstc",
                        f"{title_stripped.encode()[0:allthethings.utils.AARECORDS_CODES_CODE_LENGTH-len('filepath:nexusstc//d3db2b67d7c14bb100608b6a50f56ccf.pdf')-10].decode(errors='replace') + '/' if title_stripped != '' else ''}{link['md5'].lower()}{extension_with_dot}",
                    ),
                )
            if (link.get("cid") or "") != "":
                allthethings.utils.add_identifier_unified(aac_nexusstc_book_dict["file_unified_data"], "ipfs_cid", link["cid"])

            if ((link.get("cid") or "") != "") and ((link.get("md5") or "") == ""):
                aac_nexusstc_book_dict["aa_nexusstc_derived"]["cid_only_links"].append(link["cid"])

            if (link.get("filesize") or 0) != 0:
                allthethings.utils.add_classification_unified(aac_nexusstc_book_dict["file_unified_data"], "filesize_bytes", int(link["filesize"]))

            # Do something with link['iroh_hash']?

        if len(aac_record["metadata"]["record"]["references"] or []) > 0:
            references = " ".join([f"doi:{ref['doi'].lower()}" for ref in aac_record["metadata"]["record"]["references"]])
            aac_nexusstc_book_dict["file_unified_data"]["comments_multiple"].append(f"Referenced by: {references}")

        aac_nexusstc_book_dicts.append(aac_nexusstc_book_dict)
    return aac_nexusstc_book_dicts


def get_aac_edsebk_book_dicts(session: Session, key: str, values: list[str]) -> list[AacEdsebkBookDict]:
    if len(values) == 0:
        return []

    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "edsebk_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__ebscohost_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_edsebk_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_edsebk_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])

    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "ebscohost_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_edsebk_book_dicts: list[AacEdsebkBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_edsebk_book_dict: AacEdsebkBookDict = {
            "requested_func": "get_aac_edsebk_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/edsebk/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_edsebk_book_dicts/{key}/{primary_id}.json.html",
            "edsebk_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_edsebk_book_dict["file_unified_data"]["added_date_unified"]["date_edsebk_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_edsebk_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_edsebk_book_dict["file_unified_data"], "edsebk", primary_id)

        title_stripped = aac_record["metadata"]["header"]["artinfo"]["title"].strip()
        if title_stripped != "":
            aac_edsebk_book_dict["file_unified_data"]["title_best"] = title_stripped

        subtitle_stripped = (aac_record["metadata"]["header"]["artinfo"].get("subtitle") or "").strip()
        if subtitle_stripped != "":
            aac_edsebk_book_dict["file_unified_data"]["title_additional"] = [subtitle_stripped]

        aac_edsebk_book_dict["file_unified_data"]["author_best"] = "; ".join([author.strip() for author in (aac_record["metadata"]["header"]["artinfo"].get("authors") or [])])

        publisher_stripped = (aac_record["metadata"]["header"]["pubinfo"].get("publisher") or "").strip()
        if publisher_stripped != "":
            aac_edsebk_book_dict["file_unified_data"]["publisher_best"] = publisher_stripped

        edition_varia_best = []
        if len((aac_record["metadata"]["header"]["pubinfo"].get("publisher_contract") or "").strip()) > 0:
            edition_varia_best.append(aac_record["metadata"]["header"]["pubinfo"]["publisher_contract"].strip())
        if len((aac_record["metadata"]["header"]["pubinfo"].get("place") or "").strip()) > 0:
            edition_varia_best.append(aac_record["metadata"]["header"]["pubinfo"]["place"].strip())
        edition_varia_best.append(aac_record["metadata"]["header"]["pubinfo"]["date"]["year"].strip())
        aac_edsebk_book_dict["file_unified_data"]["edition_varia_best"] = ", ".join(edition_varia_best)

        aac_edsebk_book_dict["file_unified_data"]["year_best"] = aac_record["metadata"]["header"]["pubinfo"]["date"]["year"].strip()

        abstract_stripped = strip_description(aac_record["metadata"]["header"]["artinfo"]["abstract"])
        if abstract_stripped != "":
            aac_edsebk_book_dict["file_unified_data"]["stripped_description_best"] = abstract_stripped

        allthethings.utils.add_isbns_unified(
            aac_edsebk_book_dict["file_unified_data"], aac_record["metadata"]["header"]["bkinfo"]["print_isbns"] + aac_record["metadata"]["header"]["bkinfo"]["electronic_isbns"]
        )

        oclc_stripped = (aac_record["metadata"]["header"]["artinfo"]["uis"].get("oclc") or "").strip()
        if oclc_stripped != "":
            allthethings.utils.add_identifier_unified(aac_edsebk_book_dict["file_unified_data"], "oclc", oclc_stripped)

        dewey_stripped = (aac_record["metadata"]["header"]["pubinfo"]["pre_pub_group"]["dewey"].get("class") or "").strip()
        if dewey_stripped != "":
            allthethings.utils.add_classification_unified(aac_edsebk_book_dict["file_unified_data"], "ddc", dewey_stripped)

        lcc_stripped = (aac_record["metadata"]["header"]["pubinfo"]["pre_pub_group"]["lc"].get("class") or "").strip()
        if lcc_stripped != "":
            allthethings.utils.add_classification_unified(aac_edsebk_book_dict["file_unified_data"], "lcc", lcc_stripped)

        language_code_stripped = (aac_record["metadata"]["header"]["language"].get("code") or "").strip()
        if language_code_stripped != "":
            aac_edsebk_book_dict["file_unified_data"]["language_codes"] = get_bcp47_lang_codes(language_code_stripped)

        for subject in aac_record["metadata"]["header"]["artinfo"].get("subject_groups") or []:
            allthethings.utils.add_classification_unified(aac_edsebk_book_dict["file_unified_data"], "edsebk_subject", f"{subject['Type']}/{subject['Subject']}")

        aac_edsebk_book_dicts.append(aac_edsebk_book_dict)
    return aac_edsebk_book_dicts


def get_aac_cerlalc_book_dicts(session: Session, key: str, values: list[str]) -> list[AacCerlalcBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "cerlalc_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__cerlalc_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_cerlalc_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_cerlalc_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "cerlalc_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_cerlalc_book_dicts: list[AacCerlalcBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_cerlalc_book_dict: AacCerlalcBookDict = {
            "requested_func": "get_aac_cerlalc_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/cerlalc/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_cerlalc_book_dicts/{key}/{primary_id}.json.html",
            "cerlalc_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_cerlalc_book_dict["file_unified_data"]["added_date_unified"]["date_cerlalc_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_cerlalc_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_cerlalc_book_dict["file_unified_data"], "cerlalc", primary_id)

        if (isbn_stripped := (aac_record["metadata"]["record"]["titulos"]["isbn"] or "").strip()) != "":
            # 740648 "aprobado"
            # 11008 "rechazada"
            # 2668 "solicitado"
            # 845 "pendiente"
            # 583 "rechazado"
            # 403 "anulado"
            # 8 "en_proceso"
            # 7 ""
            status_stripped = (aac_record["metadata"]["record"]["titulos"]["estado"] or "").strip()
            if status_stripped in ["rechazada", "rechazado", "anulado"]:
                allthethings.utils.add_identifier_unified(aac_cerlalc_book_dict["file_unified_data"], "isbn_cancelled", isbn_stripped.replace("-", ""))
            elif status_stripped in ["aprobado", "solicitado", "pendiente", "en_proceso", ""]:
                allthethings.utils.add_isbns_unified(aac_cerlalc_book_dict["file_unified_data"], [isbn_stripped])
            else:
                raise Exception(f"Unexpected {status_stripped=} in get_aac_cerlalc_book_dicts")

        if (title_stripped := (aac_record["metadata"]["record"]["titulos"]["titulo"] or "").strip()) != "":
            aac_cerlalc_book_dict["file_unified_data"]["title_best"] = title_stripped
        if (subtitle_stripped := (aac_record["metadata"]["record"]["titulos"]["subtitulo"] or "").strip()) != "":
            aac_cerlalc_book_dict["file_unified_data"]["title_additional"].append(subtitle_stripped)
        if (trad_title_stripped := (aac_record["metadata"]["record"]["titulos"]["trad_titulo"] or "").strip()) != "":
            aac_cerlalc_book_dict["file_unified_data"]["title_additional"].append(trad_title_stripped)

        if (collection_stripped := (aac_record["metadata"]["record"]["titulos"]["coleccion"] or "").strip()) != "":
            aac_cerlalc_book_dict["file_unified_data"]["comments_multiple"].append(f"Collection: {collection_stripped}")
        if (review_stripped := strip_description(aac_record["metadata"]["record"]["titulos"]["resena"] or "")) != "":
            aac_cerlalc_book_dict["file_unified_data"]["comments_multiple"].append(f"Review: {review_stripped}")

        authors = [author["colaboradores_rows"][0]["nombre"] for author in (aac_record["metadata"]["record"]["titulos_autores_rows"] or []) if author["roles_rows"][0]["nombre"] == "Autor"]
        aac_cerlalc_book_dict["file_unified_data"]["author_best"] = "; ".join(authors)
        aac_cerlalc_book_dict["file_unified_data"]["author_additional"] = [
            "; ".join(
                authors
                + [
                    f"{author['colaboradores_rows'][0]['nombre']} ({author['roles_rows'][0]['nombre']})"
                    for author in (aac_record["metadata"]["record"]["titulos_autores_rows"] or [])
                    if author["roles_rows"][0]["nombre"] != "Autor"
                ]
            )
        ]

        city_stripped = ""
        if len(aac_record["metadata"]["record"]["editores_rows"] or []) > 0:
            if (publisher_stripped := (aac_record["metadata"]["record"]["editores_rows"][0]["nombre"] or "").strip()) != "":
                aac_cerlalc_book_dict["file_unified_data"]["publisher_best"] = publisher_stripped
            if (acronym_stripped := (aac_record["metadata"]["record"]["editores_rows"][0]["sigla"] or "").strip()) != "":
                aac_cerlalc_book_dict["file_unified_data"]["publisher_best"] += f" ({acronym_stripped})"
            if (publishing_group_stripped := (aac_record["metadata"]["record"]["editores_rows"][0]["grupo_editorial"] or "").strip()) != "":
                aac_cerlalc_book_dict["file_unified_data"]["publisher_best"] += f", {publishing_group_stripped}"
            if len(aac_record["metadata"]["record"]["editores_rows"][0]["ciudades_rows"] or []) > 0:
                city_stripped = (aac_record["metadata"]["record"]["editores_rows"][0]["ciudades_rows"][0]["nombre"] or "").strip()

        if (coeditor_stripped := (aac_record["metadata"]["record"]["titulos"].get("coeditor") or "").strip()) != "":
            aac_cerlalc_book_dict["file_unified_data"]["publisher_additional"].append(coeditor_stripped)

        edition_varia_normalized = []
        if (series_stripped := (aac_record["metadata"]["record"]["titulos"]["serie"] or "").strip()) not in ["", "0"]:
            edition_varia_normalized.append(series_stripped)
        if (volume_stripped := str(aac_record["metadata"]["record"]["titulos"]["volumen"] or "").strip()) not in ["", "0"]:
            edition_varia_normalized.append(volume_stripped)
        if (volume2_stripped := str(aac_record["metadata"]["record"]["titulos"]["volumenes"] or "").strip()) not in ["", "0"]:
            edition_varia_normalized.append(volume2_stripped)
        if city_stripped != "":
            edition_varia_normalized.append(city_stripped)
        if (date_appearance_stripped := (aac_record["metadata"]["record"]["titulos"]["fecha_aparicion"] or "").strip()) != "":
            edition_varia_normalized.append(date_appearance_stripped)
            potential_year = re.search(r"(\d\d\d\d)", date_appearance_stripped)
            if potential_year is not None:
                aac_cerlalc_book_dict["file_unified_data"]["year_best"] = potential_year[0]
        aac_cerlalc_book_dict["file_unified_data"]["edition_varia_best"] = ", ".join(edition_varia_normalized)

        aac_cerlalc_book_dict["file_unified_data"]["language_codes"] = combine_bcp47_lang_codes(
            [
                get_bcp47_lang_codes(lang_row.get("onix") or lang_row.get("nombre") or "")
                for lang_root in aac_record["metadata"]["record"]["titulos_idiomas_rows"]
                for lang_row in lang_root["idiomas_rows"]
            ]
        )

        if len(aac_record["metadata"]["record"]["tipocontenidodig_rows"] or []) > 0:
            book_type = aac_record["metadata"]["record"]["tipocontenidodig_rows"][0]["nombre"] or ""
            if book_type in ["Imágenes fijas / gráficos", "Imágenes en movimiento", "Películas, vídeos, etc.", "Mapas u otros contenidos cartográficos"]:
                aac_cerlalc_book_dict["file_unified_data"]["content_type_best"] = "other"
            elif book_type == "Audiolibro":
                aac_cerlalc_book_dict["file_unified_data"]["content_type_best"] = "audiobook"
            elif book_type == "Texto (legible a simple vista)":
                aac_cerlalc_book_dict["file_unified_data"]["content_type_best"] = ""  # So it defaults to book_unknown
            else:
                raise Exception(f"Unexpected {book_type=} in get_aac_cerlalc_book_dicts")

        aac_cerlalc_book_dicts.append(aac_cerlalc_book_dict)
    return aac_cerlalc_book_dicts


def get_aac_czech_oo42hcks_book_dicts(session: Session, key: str, values: list[str]) -> list[AacCzechOo42hcksBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "czech_oo42hcks_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__czech_oo42hcks_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_czech_oo42hcks_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_czech_oo42hcks_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    line_bytes_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "czech_oo42hcks_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record
        line_bytes_by_primary_id[primary_ids[index]] = line_bytes

    aac_czech_oo42hcks_book_dicts: list[AacCzechOo42hcksBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_czech_oo42hcks_book_dict: AacCzechOo42hcksBookDict = {
            "requested_func": "get_aac_czech_oo42hcks_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/czech_oo42hcks/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_czech_oo42hcks_book_dicts/{key}/{primary_id}.json.html",
            "czech_oo42hcks_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_czech_oo42hcks_book_dict["file_unified_data"]["added_date_unified"]["date_czech_oo42hcks_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_czech_oo42hcks_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_czech_oo42hcks_book_dict["file_unified_data"], "czech_oo42hcks", primary_id)

        aac_czech_oo42hcks_book_dict["file_unified_data"]["content_type_best"] = "journal_article"

        id_prefix = aac_record["metadata"]["id"].rsplit("_", 1)[0]
        if id_prefix == "solen_papers":
            allthethings.utils.add_identifier_unified(aac_czech_oo42hcks_book_dict["file_unified_data"], "czech_oo42hcks_filename", f"SolenPapers/{aac_record['metadata']['filename']}")

            if (title_cz_stripped := aac_record["metadata"]["record"]["Title_CZ"].strip()) != "":
                aac_czech_oo42hcks_book_dict["file_unified_data"]["title_additional"].append(title_cz_stripped)
                aac_czech_oo42hcks_book_dict["file_unified_data"]["title_best"] = title_cz_stripped
            if (title_en_stripped := aac_record["metadata"]["record"]["Title_EN"].strip()) != "":
                aac_czech_oo42hcks_book_dict["file_unified_data"]["title_additional"].append(title_en_stripped)
                aac_czech_oo42hcks_book_dict["file_unified_data"]["title_best"] = title_en_stripped

            if (abstract_other_stripped := strip_description(aac_record["metadata"]["record"]["Abstact"])) != "":
                aac_czech_oo42hcks_book_dict["file_unified_data"]["stripped_description_additional"].append(abstract_other_stripped)
                aac_czech_oo42hcks_book_dict["file_unified_data"]["stripped_description_best"] = abstract_other_stripped
            if (abstract_cz_stripped := strip_description(aac_record["metadata"]["record"]["Abstract_CZ"])) != "":
                aac_czech_oo42hcks_book_dict["file_unified_data"]["stripped_description_additional"].append(abstract_cz_stripped)
                aac_czech_oo42hcks_book_dict["file_unified_data"]["stripped_description_best"] = abstract_cz_stripped
            if (abstract_en_stripped := strip_description(aac_record["metadata"]["record"]["Abstract_EN"])) != "":
                aac_czech_oo42hcks_book_dict["file_unified_data"]["stripped_description_additional"].append(abstract_en_stripped)
                aac_czech_oo42hcks_book_dict["file_unified_data"]["stripped_description_best"] = abstract_en_stripped

            if (authors_stripped := aac_record["metadata"]["record"]["Authors"].strip()) != "":
                aac_czech_oo42hcks_book_dict["file_unified_data"]["author_best"] = authors_stripped

            if (article_href_stripped := aac_record["metadata"]["record"]["Článek-href"].strip()) != "":
                aac_czech_oo42hcks_book_dict["file_unified_data"]["comments_multiple"].append(article_href_stripped)

            edition_varia_normalized = []
            if (magazine_stripped := (aac_record["metadata"]["record"].get("Časopis") or aac_record["metadata"]["record"]["\ufeffČasopis"]).strip()) != "":
                edition_varia_normalized.append(magazine_stripped)
            if (edition_stripped := aac_record["metadata"]["record"]["Číslo"].strip()) != "":
                edition_varia_normalized.append(edition_stripped)
            if (ids_stripped := aac_record["metadata"]["record"]["IDs"].strip()) != "":
                edition_varia_normalized.append(ids_stripped)
            aac_czech_oo42hcks_book_dict["file_unified_data"]["edition_varia_best"] = ", ".join(edition_varia_normalized)

            if (
                doi_from_text := allthethings.utils.find_doi_in_text(
                    "\n".join([aac_czech_oo42hcks_book_dict["file_unified_data"]["edition_varia_best"]] + aac_czech_oo42hcks_book_dict["file_unified_data"]["stripped_description_additional"])
                )
            ) is not None:
                allthethings.utils.add_identifier_unified(aac_czech_oo42hcks_book_dict["file_unified_data"], "doi", doi_from_text)

            if (date_stripped := aac_record["metadata"]["record"]["Date"].strip()) != "":
                potential_year = re.search(r"(\d\d\d\d)", date_stripped)
                if potential_year is not None:
                    aac_czech_oo42hcks_book_dict["file_unified_data"]["year_best"] = potential_year[0]
        elif id_prefix == "archive_cccc":
            allthethings.utils.add_identifier_unified(aac_czech_oo42hcks_book_dict["file_unified_data"], "czech_oo42hcks_filename", f"CCCC/{aac_record['metadata']['filename']}")

            if (authors_stripped := aac_record["metadata"]["record"]["Authors"].strip()) != "":
                aac_czech_oo42hcks_book_dict["file_unified_data"]["author_best"] = authors_stripped

            if (title_en_stripped := aac_record["metadata"]["record"]["Article"].strip()) != "":
                aac_czech_oo42hcks_book_dict["file_unified_data"]["title_best"] = title_en_stripped

            if (abstract_en_stripped := strip_description(aac_record["metadata"]["record"]["Abstract"])) != "":
                aac_czech_oo42hcks_book_dict["file_unified_data"]["stripped_description_best"] = abstract_en_stripped

            if (article_href_stripped := aac_record["metadata"]["record"]["Link to repository"].strip()) != "":
                aac_czech_oo42hcks_book_dict["file_unified_data"]["comments_multiple"].append(article_href_stripped)

            edition_varia_normalized = []
            if (year_vol_stripped := aac_record["metadata"]["record"]["Year"].strip()) != "":
                edition_varia_normalized.append(year_vol_stripped)
                potential_year = re.search(r"(\d\d\d\d)", year_vol_stripped)
                if potential_year is not None:
                    aac_czech_oo42hcks_book_dict["file_unified_data"]["year_best"] = potential_year[0]
            if (volume_stripped := aac_record["metadata"]["record"]["Volume"].strip()) != "":
                edition_varia_normalized.append(volume_stripped)
            if (issue_stripped := aac_record["metadata"]["record"]["Issue"].strip()) != "":
                edition_varia_normalized.append(issue_stripped)
            if (reference_stripped := aac_record["metadata"]["record"]["Reference"].strip()) != "":
                edition_varia_normalized.append(reference_stripped)
            if (doi_stripped := aac_record["metadata"]["record"]["DOI"].lower().strip()) != "":
                edition_varia_normalized.append(doi_stripped)
            aac_czech_oo42hcks_book_dict["file_unified_data"]["edition_varia_best"] = ", ".join(edition_varia_normalized)

            if (doi_from_text := allthethings.utils.find_doi_in_text(aac_czech_oo42hcks_book_dict["file_unified_data"]["edition_varia_best"])) is not None:
                allthethings.utils.add_identifier_unified(aac_czech_oo42hcks_book_dict["file_unified_data"], "doi", doi_from_text)
        elif id_prefix == "cccc_csv":
            allthethings.utils.add_identifier_unified(aac_czech_oo42hcks_book_dict["file_unified_data"], "czech_oo42hcks_filename", f"CCCC/{aac_record['metadata']['filename']}")

            if (authors_stripped := aac_record["metadata"]["record"]["Authors"].strip()) != "":
                aac_czech_oo42hcks_book_dict["file_unified_data"]["author_best"] = authors_stripped

            if (title_en_stripped := aac_record["metadata"]["record"]["Article title"].strip()) != "":
                aac_czech_oo42hcks_book_dict["file_unified_data"]["title_best"] = title_en_stripped

            if (article_href_stripped := aac_record["metadata"]["record"]["Articles-href"].strip()) != "":
                aac_czech_oo42hcks_book_dict["file_unified_data"]["comments_multiple"].append(article_href_stripped)

            edition_varia_normalized = []
            try:
                if (year_vol_stripped := (aac_record["metadata"]["record"].get("Year, vol") or aac_record["metadata"]["record"]["\ufeffYear, vol"]).strip()) != "":
                    edition_varia_normalized.append(year_vol_stripped)
                    potential_year = re.search(r"(\d\d\d\d)", year_vol_stripped)
                    if potential_year is not None:
                        aac_czech_oo42hcks_book_dict["file_unified_data"]["year_best"] = potential_year[0]
            except Exception:
                print(f"{aac_record=}")
                raise
            if (id_stripped := aac_record["metadata"]["record"]["identificator"].strip()) != "":
                edition_varia_normalized.append(id_stripped)
            aac_czech_oo42hcks_book_dict["file_unified_data"]["edition_varia_best"] = ", ".join(edition_varia_normalized)

            if (doi_from_text := allthethings.utils.find_doi_in_text(aac_czech_oo42hcks_book_dict["file_unified_data"]["edition_varia_best"])) is not None:
                allthethings.utils.add_identifier_unified(aac_czech_oo42hcks_book_dict["file_unified_data"], "doi", doi_from_text)
        elif id_prefix in [
            "fottea",
            "veterinarni_medicina",
            "research_in_agricultural_engineering",
            "soil_and_water_research",
            "agricult_econ",
            "biomed_papers_olomouc",
            "czech_j_food_sci",
            "czech_j_of_genetics_and_plant_breeding",
            "czech_journal_of_animal_science",
            "horticultural_science",
            "j_forrest_sci",
            "plant_protection_science",
            "plant_soil_environment",
        ]:
            # TODO: process these fields.
            # Only solen_papers, archive_cccc, and cccc_csv appear to be relevant (not open access), so low priority.

            full_json_text = line_bytes_by_primary_id[primary_id].decode()
            if (doi_from_text := allthethings.utils.find_doi_in_text(full_json_text)) is not None:
                allthethings.utils.add_identifier_unified(aac_czech_oo42hcks_book_dict["file_unified_data"], "doi", doi_from_text)
            aac_czech_oo42hcks_book_dict["file_unified_data"]["comments_multiple"].append(full_json_text)
        else:
            raise Exception(f"Unexpected {id_prefix=} in get_aac_czech_oo42hcks_book_dicts")

        aac_czech_oo42hcks_book_dicts.append(aac_czech_oo42hcks_book_dict)
    return aac_czech_oo42hcks_book_dicts


def get_aac_gbooks_book_dicts(session: Session, key: str, values: list[str]) -> list[AacGbooksBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "gbooks_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__gbooks_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_gbooks_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_gbooks_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "gbooks_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_gbooks_book_dicts: list[AacGbooksBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_gbooks_book_dict: AacGbooksBookDict = {
            "requested_func": "get_aac_gbooks_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/gbooks/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_gbooks_book_dicts/{key}/{primary_id}.json.html",
            "gbooks_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_gbooks_book_dict["file_unified_data"]["added_date_unified"]["date_gbooks_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_gbooks_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_gbooks_book_dict["file_unified_data"], "gbooks", primary_id)

        # https://developers.google.com/books/docs/v1/reference/volumes

        if (title_stripped := (aac_record["metadata"].get("title") or "").strip()) != "":
            aac_gbooks_book_dict["file_unified_data"]["title_best"] = title_stripped
        if (subtitle_stripped := (aac_record["metadata"].get("subtitle") or "").strip()) != "":
            aac_gbooks_book_dict["file_unified_data"]["title_additional"] = [subtitle_stripped]
        aac_gbooks_book_dict["file_unified_data"]["author_best"] = "; ".join([author.strip() for author in (aac_record["metadata"].get("authors") or [])])
        if (publisher_stripped := (aac_record["metadata"].get("publisher") or "").strip()) != "":
            aac_gbooks_book_dict["file_unified_data"]["publisher_best"] = publisher_stripped
        if (published_date_stripped := (aac_record["metadata"].get("published_date") or "").strip()) != "":
            aac_gbooks_book_dict["file_unified_data"]["edition_varia_best"] = published_date_stripped
            potential_year = re.search(r"(\d\d\d\d)", published_date_stripped)
            if potential_year is not None:
                aac_gbooks_book_dict["file_unified_data"]["year_best"] = potential_year[0]
        if (description_stripped := strip_description(aac_record["metadata"].get("description") or "")) != "":
            aac_gbooks_book_dict["file_unified_data"]["stripped_description_best"] = description_stripped

        aac_gbooks_book_dict["file_unified_data"]["language_codes"] = get_bcp47_lang_codes(aac_record["metadata"].get("language") or "")

        # TODO: check priority on this
        print_type = aac_record["metadata"].get("printType") or ""
        if print_type == "BOOK":
            aac_gbooks_book_dict["file_unified_data"]["content_type_best"] = ""  # So it defaults to book_unknown
        elif print_type == "MAGAZINE":
            aac_gbooks_book_dict["file_unified_data"]["content_type_best"] = "magazine"
        elif print_type == "":
            pass
        else:
            raise Exception(f"Unexpected {print_type} in get_aac_gbooks_book_dicts for {aac_record=}")

        for identifier in aac_record["metadata"].get("industryIdentifiers") or []:
            if identifier["type"] == "ISBN_10":
                allthethings.utils.add_isbns_unified(aac_gbooks_book_dict["file_unified_data"], [identifier["identifier"]])
            elif identifier["type"] == "ISBN_13":
                allthethings.utils.add_isbns_unified(aac_gbooks_book_dict["file_unified_data"], [identifier["identifier"]])
            elif identifier["type"] == "ISSN":
                allthethings.utils.add_issn_unified(aac_gbooks_book_dict["file_unified_data"], identifier["identifier"])
            elif identifier["type"] == "OTHER":
                allthethings.utils.add_identifier_unified(aac_gbooks_book_dict["file_unified_data"], "gbooks_other", identifier["identifier"])
                internal_type, value = identifier["identifier"].split(":", 1)
                # 42399475 OCLC, 3414355 UOM, 2156710 STANFORD, 1972699 UCAL, 1528733 LCCN, 1209193 BSB, 808401 PKEY, 706554 HARVARD, 629718 UIUC, 627191 IND, 585869 MINN, 548735 ONB, 546117 BL, 545280 WISC, 457767 UVA, 453623 UTEXAS, 433478 KBNL, 398862 CORNELL, 363405 NYPL, 362982 UCSD, 311532 BML, 305042 OSU, 297715 PSU, 272807 OXFORD, 217194 CHI, 198333 PRNC, 176952 NKP, 173740 GENT, 167098 UCBK, 150845 NWU, 144428 UCLA, 143952 UCSC, 141379 IBNR, 114321 UCM, 112424 IOWA, 109638 UCR, 108098 EAN, 105571 SRLF, 104403 IBNF, 102856 LALL, 90388 COLUMBIA, 85301 IBNN, 85253 MSU, 83704 BCUL, 79141 EHC, 70334 NLI, 69415 UBBE, 67599 ZBZH, 62433 UBBS, 61822 UGA, 58923 PURD, 58218 ZHBL, 56507 WSULL, 55227 UILAW, 54136 CUB, 49629 UFL, 44791 BNC, 44158 LOC, 44037 RMS, 43242 IBSC, 42792 UCD, 42695 IBNT, 41419 RUTGERS, 39869 DMM, 39137 NLS, 35582 KEIO, 29323 LLMC, 25804 IBCR, 25372 NASA, 25011 KUL, 23655 IBSR, 22055 IBUR, 18259 BDM, 15900 UOMDLP, 15864 YALE, 12634 ERDC, 12168 IBSI, 10526 KBR, 10361 IBSS, 9574 UCI, 8714 MPM, 7400 SEM, 6585 TBRC, 6357 IBAR, 6115 BAB, 3868 UCSB, 3482 NAP, 1622 UCSF, 1506 YONSEI, 666 CEC, 345 RML, 256 PSUL, 93 ICDL, 39 GCCC, 4 LEGAL, 4 GEISBN, 4 GBC
                if internal_type == "OCLC":
                    allthethings.utils.add_identifier_unified(aac_gbooks_book_dict["file_unified_data"], "oclc", value)
                elif internal_type == "LCCN":
                    allthethings.utils.add_identifier_unified(aac_gbooks_book_dict["file_unified_data"], "lccn", value)
            else:
                raise Exception(f"Unexpected {identifier['type']} in get_aac_gbooks_book_dicts for {aac_record=}")

        # Can't use this, since we don't know whether the image is valid or not.
        # aac_gbooks_book_dict['file_unified_data']['cover_url_best'] = f"https://books.google.com/books/content?id={primary_id}&printsec=frontcover&img=1&zoom=1&source=gbs_api&fife=w360"
        # Same for:
        # https://play.google.com/books/publisher/content/images/frontcover/{primary_id}?fife=w360

        aac_gbooks_book_dicts.append(aac_gbooks_book_dict)
    return aac_gbooks_book_dicts


def get_aac_goodreads_book_dicts(session: Session, key: str, values: list[str]) -> list[AacGoodreadsBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "goodreads_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__goodreads_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_goodreads_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_goodreads_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "goodreads_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_goodreads_book_dicts: list[AacGoodreadsBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_goodreads_book_dict: AacGoodreadsBookDict = {
            "requested_func": "get_aac_goodreads_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/goodreads/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_goodreads_book_dicts/{key}/{primary_id}.json.html",
            "goodreads_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_goodreads_book_dict["file_unified_data"]["added_date_unified"]["date_goodreads_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_goodreads_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_goodreads_book_dict["file_unified_data"], "goodreads", primary_id)

        filtered_record_str = "".join([char for char in aac_record["metadata"]["record"] if char in string.printable and char not in ["\x0b", "\x0c"]])
        try:
            record = xmltodict.parse(filtered_record_str)
        except Exception as err:
            print(f"Error in get_aac_goodreads_book_dicts for: {primary_id=} {aac_record=}")
            print(repr(err))
            traceback.print_tb(err.__traceback__)
            raise err
        # print(orjson.dumps(record, option=orjson.OPT_INDENT_2).decode())

        if (title_stripped := (record["GoodreadsResponse"]["book"].get("title") or "").strip()) != "":
            aac_goodreads_book_dict["file_unified_data"]["title_best"] = title_stripped
        if (original_title_stripped := (record["GoodreadsResponse"]["book"].get("original_title") or "").strip()) != "":
            aac_goodreads_book_dict["file_unified_data"]["title_additional"] = [original_title_stripped]
        if (publisher_stripped := (record["GoodreadsResponse"]["book"].get("publisher") or "").strip()) != "":
            aac_goodreads_book_dict["file_unified_data"]["publisher_best"] = publisher_stripped
        if (publication_year_stripped := (record["GoodreadsResponse"]["book"].get("publication_year") or "").strip()) != "":
            aac_goodreads_book_dict["file_unified_data"]["year_best"] = publication_year_stripped
        if (description_stripped := strip_description(record["GoodreadsResponse"]["book"].get("description") or "")) != "":
            aac_goodreads_book_dict["file_unified_data"]["stripped_description_best"] = description_stripped

        authors = (record["GoodreadsResponse"]["book"].get("authors") or {}).get("author") or []
        if type(authors) in [dict, str]:
            authors = [authors]
        aac_goodreads_book_dict["file_unified_data"]["author_best"] = "; ".join(
            [author.strip() if type(author) is str else cast(Any, author)["name"].strip() for author in authors if type(author) is str or cast(Any, author)["name"] is not None]
        )

        aac_goodreads_book_dict["file_unified_data"]["language_codes"] = get_bcp47_lang_codes(record["GoodreadsResponse"]["book"].get("language_code") or "")

        edition_varia_normalized = []
        if (edition_information_stripped := (record["GoodreadsResponse"]["book"].get("edition_information") or "").strip()) != "":
            edition_varia_normalized.append(edition_information_stripped)
        if (country_code_stripped := (record["GoodreadsResponse"]["book"].get("country_code") or "").strip()) != "":
            edition_varia_normalized.append(country_code_stripped)
        if (publication_year_stripped := (record["GoodreadsResponse"]["book"].get("publication_year") or "").strip()) != "":
            edition_varia_normalized.append(publication_year_stripped)
        aac_goodreads_book_dict["file_unified_data"]["edition_varia_best"] = ", ".join(edition_varia_normalized)

        if (isbn_stripped := (record["GoodreadsResponse"]["book"].get("isbn") or "").strip()) != "":
            allthethings.utils.add_isbns_unified(aac_goodreads_book_dict["file_unified_data"], [isbn_stripped])
        if (isbn13_stripped := (record["GoodreadsResponse"]["book"].get("isbn13") or "").strip()) != "":
            allthethings.utils.add_isbns_unified(aac_goodreads_book_dict["file_unified_data"], [isbn13_stripped])
        if (asin_stripped := (record["GoodreadsResponse"]["book"].get("asin") or "").strip()) != "":
            allthethings.utils.add_identifier_unified(aac_goodreads_book_dict["file_unified_data"], "asin", asin_stripped)
        if (kindle_asin_stripped := (record["GoodreadsResponse"]["book"].get("kindle_asin") or "").strip()) != "":
            allthethings.utils.add_identifier_unified(aac_goodreads_book_dict["file_unified_data"], "asin", kindle_asin_stripped)

        aac_goodreads_book_dicts.append(aac_goodreads_book_dict)
    return aac_goodreads_book_dicts


def get_aac_isbngrp_book_dicts(session: Session, key: str, values: list[str]) -> list[AacIsbngrpBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "isbngrp_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__isbngrp_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_isbngrp_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_isbngrp_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "isbngrp_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_isbngrp_book_dicts: list[AacIsbngrpBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_isbngrp_book_dict: AacIsbngrpBookDict = {
            "requested_func": "get_aac_isbngrp_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/isbngrp/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_isbngrp_book_dicts/{key}/{primary_id}.json.html",
            "isbngrp_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_isbngrp_book_dict["file_unified_data"]["added_date_unified"]["date_isbngrp_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_isbngrp_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_isbngrp_book_dict["file_unified_data"], "isbngrp", primary_id)

        # Use _additional for lower priority, since this isn't very complete.
        if registrant_name := (aac_record["metadata"]["record"]["registrant_name"] or "").strip():
            aac_isbngrp_book_dict["file_unified_data"]["publisher_best"] = registrant_name

        edition_varia_normalized = []
        if agency_name := (aac_record["metadata"]["record"]["agency_name"] or "").strip():
            edition_varia_normalized.append(agency_name)
        if country_name := (aac_record["metadata"]["record"]["country_name"] or "").strip():
            edition_varia_normalized.append(country_name)
        if len(edition_varia_normalized) > 0:
            aac_isbngrp_book_dict["file_unified_data"]["edition_varia_best"] = ", ".join(edition_varia_normalized)

        for isbn_entry in aac_record["metadata"]["record"]["isbns"]:
            if isbn_entry["isbn_type"] == "prefix":
                allthethings.utils.add_classification_unified(aac_isbngrp_book_dict["file_unified_data"], "isbn13_prefix", isbn_entry["isbn"].replace("-", ""))
            else:
                allthethings.utils.add_isbns_unified(aac_isbngrp_book_dict["file_unified_data"], [isbn_entry["isbn"]])

        aac_isbngrp_book_dict["file_unified_data"]["content_type_best"] = "other"

        aac_isbngrp_book_dicts.append(aac_isbngrp_book_dict)
    return aac_isbngrp_book_dicts


def get_aac_libby_book_dicts(session: Session, key: str, values: list[str]) -> list[AacLibbyBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "libby_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__libby_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_libby_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_libby_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "libby_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_libby_book_dicts: list[AacLibbyBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_libby_book_dict: AacLibbyBookDict = {
            "requested_func": "get_aac_libby_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/libby/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_libby_book_dicts/{key}/{primary_id}.json.html",
            "libby_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_libby_book_dict["file_unified_data"]["added_date_unified"]["date_libby_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_libby_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_libby_book_dict["file_unified_data"], "libby", primary_id)

        if (title_stripped := (aac_record["metadata"].get("title") or "").strip()) != "":
            aac_libby_book_dict["file_unified_data"]["title_best"] = title_stripped
        if (sort_title_stripped := (aac_record["metadata"].get("sort_title") or "").strip()) != "":
            aac_libby_book_dict["file_unified_data"]["title_additional"] = [sort_title_stripped]
        aac_libby_book_dict["file_unified_data"]["author_best"] = "; ".join(
            [author["name"].strip() for author in (aac_record["metadata"].get("creators") or []) if author["role"].strip().lower() == "author"]
        )
        aac_libby_book_dict["file_unified_data"]["author_additional"] = [
            "; ".join([author["name"].strip() for author in (aac_record["metadata"].get("creators") or [])]),
            "; ".join([author["sortName"].strip() for author in (aac_record["metadata"].get("creators") or [])]),
        ]
        if (publisher_stripped := ((aac_record["metadata"].get("publisher") or {}).get("name") or "").strip()) != "":
            aac_libby_book_dict["file_unified_data"]["publisher_best"] = publisher_stripped
        if (published_date_stripped := (aac_record["metadata"].get("publishDateText") or "").strip()) != "":
            potential_year = re.search(r"(\d\d\d\d)", published_date_stripped)
            if potential_year is not None:
                aac_libby_book_dict["file_unified_data"]["year_best"] = potential_year[0]
        if (
            description_stripped := strip_description(
                aac_record["metadata"].get("fullDescription") or aac_record["metadata"].get("description") or aac_record["metadata"].get("shortDescription") or ""
            )
        ) != "":
            aac_libby_book_dict["file_unified_data"]["stripped_description_best"] = description_stripped

        edition_varia_normalized = []
        if (series_stripped := (aac_record["metadata"].get("series") or "").strip()) != "":
            edition_varia_normalized.append(series_stripped)
        if (edition_stripped := (aac_record["metadata"].get("edition") or "").strip()) != "":
            edition_varia_normalized.append(edition_stripped)
        if (year_best := aac_libby_book_dict["file_unified_data"]["year_best"]) != "":
            edition_varia_normalized.append(year_best)
        aac_libby_book_dict["file_unified_data"]["edition_varia_best"] = ", ".join(edition_varia_normalized)

        aac_libby_book_dict["file_unified_data"]["language_codes"] = combine_bcp47_lang_codes([get_bcp47_lang_codes(lang["id"]) for lang in (aac_record["metadata"].get("languages") or [])])

        if len(covers := list((aac_record["metadata"].get("covers") or {}).values())) > 0:
            # TODO: can get the cover from the key if 'width' is not set.
            aac_libby_book_dict["file_unified_data"]["cover_url_best"] = max(covers, key=lambda cover: int(cover.get("width") or "0"))["href"]

        # 7383764 ebook, 751587 audiobook, 165064 magazine, 94174 video, 79195 music, 1548 disney online ebook, 22 external service
        book_type = ((aac_record["metadata"].get("type") or {}).get("id") or "").lower().strip()
        if book_type == "ebook":
            aac_libby_book_dict["file_unified_data"]["content_type_best"] = ""  # So it defaults to book_unknown
        elif book_type == "magazine":
            aac_libby_book_dict["file_unified_data"]["content_type_best"] = "magazine"
        elif book_type == "audiobook":
            aac_libby_book_dict["file_unified_data"]["content_type_best"] = "audiobook"
        elif book_type in ["video", "music", "disney online ebook", "external service"]:
            aac_libby_book_dict["file_unified_data"]["content_type_best"] = "other"
        elif book_type == "":
            continue
        else:
            raise Exception(f"Unexpected {book_type=} in get_aac_libby_book_dicts for {aac_record=}")

        for fmt in aac_record["metadata"].get("formats") or []:
            for identifier in fmt.get("identifiers") or []:
                # 10325731 ISBN, 3559932 KoboBookID, 1812854 PublisherCatalogNumber, 1139620 UPC, 1138006 ASIN, 270568 8, 190988 LibraryISBN, 16585 DOI, 267 ISSN, 21 9
                if identifier["type"] in ["ISBN", "LibraryISBN"]:
                    allthethings.utils.add_isbns_unified(aac_libby_book_dict["file_unified_data"], [identifier["value"]])
                elif identifier["type"] == "ISSN":
                    allthethings.utils.add_issn_unified(aac_libby_book_dict["file_unified_data"], identifier["value"])
                elif identifier["type"] == "ASIN":
                    allthethings.utils.add_identifier_unified(aac_libby_book_dict["file_unified_data"], "asin", identifier["value"])
                elif identifier["type"] in ["KoboBookID", "PublisherCatalogNumber", "UPC", "8", "9", "DOI"]:
                    # DOI values seem to be quite bad.
                    pass
                else:
                    raise Exception(f"Unexpected {identifier['type']} in get_aac_libby_book_dicts for {aac_record=}")

        aac_libby_book_dicts.append(aac_libby_book_dict)
    return aac_libby_book_dicts


def marc_parse_into_file_unified_data(json: dict[str, Any]) -> tuple[FileUnifiedData, OlBookDict]:
    marc_json = allthethings.marc.marc_json.MarcJson(json)
    openlib_edition = cast(OlJsonFull, allthethings.openlibrary_marc.parse.read_edition(marc_json))
    ol_book_dict: OlBookDict = {
        "edition": {
            "json": {
                **openlib_edition,
                "languages": [{"key": lang} for lang in (openlib_edition.get("languages") or [])],
            },
        },
        "authors": [{"json": author} for author in (openlib_edition.get("authors") or []) if author is not None],
        "work": None,
    }
    file_unified_data = process_ol_book_dict(ol_book_dict)

    marc_content_type = json["leader"][6:7]
    if marc_content_type in ["c", "d"]:
        file_unified_data["content_type_best"] = "musical_score"
    elif marc_content_type in ["a", "t"]:
        # marc_content_level = json['leader'][7:8] # TODO: use this to refine?
        # 9750309 "am"
        # 136937 "as"
        # 60197 "aa"
        # 7620 "ac"
        # 1 "ab"
        file_unified_data["content_type_best"] = ""  # So it defaults to book_unknown
    else:
        file_unified_data["content_type_best"] = "other"

    # Based on pymarc but with more whitespace.
    marc_lines = ["Russian State Library [rgb] MARC:"]
    for field in json["fields"]:
        for tag, field_contents in field.items():
            if type(field_contents) is str:
                _cont = field_contents.replace(" ", "\\")
                marc_lines.append(f"={tag}  {_cont}")
            else:
                _ind = []
                _subf = []
                for indicator in [field_contents["ind1"], field_contents["ind2"]]:
                    if indicator in (" ", "\\"):
                        _ind.append("\\")
                    else:
                        _ind.append(f"{indicator}")
                for subfield in field_contents["subfields"]:
                    for code, value in subfield.items():
                        _subf.append(f"${code} {value}")
                marc_lines.append(f"={tag}  {''.join(_ind)} {' '.join(_subf)}")
    marc_readable_searchable = "\n".join(marc_lines)
    file_unified_data["comments_multiple"].append(marc_readable_searchable)
    allthethings.utils.add_isbns_unified(file_unified_data, allthethings.utils.get_isbnlike(marc_readable_searchable))

    return file_unified_data, ol_book_dict


def get_aac_rgb_book_dicts(session: Session, key: str, values: list[str]) -> list[AacRgbBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "rgb_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__rgb_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_rgb_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_rgb_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "rgb_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_rgb_book_dicts: list[AacRgbBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_rgb_book_dict: AacRgbBookDict = {
            "requested_func": "get_aac_rgb_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/rgb/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_rgb_book_dicts/{key}/{primary_id}.json.html",
            "rgb_id": primary_id,
            "ol_book_dict": None,
            "aac_record": aac_record,
        }

        # MARC counts
        # 15902135 "852", 10606372 "001", 10605628 "008", 10605333 "245", 10557446 "040", 10470757 "260", 10469346 "005", 10362733 "300", 10170797 "041", 9495158 "017", 8809822 "979", 8628771 "084", 7646809 "650", 6595867 "100", 6299382 "003", 6000816 "035", 4306977 "044", 3888421 "700", 3432177 "020", 3086006 "504", 2682496 "653", 2681749 "500", 2153114 "080", 2018713 "787", 1988958 "072", 1906132 "336", 1905981 "337", 1809929 "490", 1657564 "773", 1476720 "856", 1132215 "338", 1051889 "720", 1019658 "710", 622259 "246", 503353 "250", 431353 "505", 402532 "533", 390989 "007", 375592 "600", 371348 "546", 365262 "520", 322442 "110", 236478 "651", 212491 "880", 208942 "242", 181865 "048", 180451 "541", 167325 "015", 123145 "510", 110125 "130", 108082 "550", 102624 "440", 98818 "362", 95544 "534", 89250 "555", 80026 "561", 75513 "111", 75354 "240", 74982 "580", 72145 "034", 64872 "751", 64279 "256", 61945 "028", 57645 "610", 57413 "538", 56406 "255", 52477 "730", 51017 "501", 46412 "047", 43797 "254", 41114 "774", 39715 "830", 39515 "711", 36295 "022", 32705 "740", 31379 "340", 30316 "506", 29867 "563", 26008 "306", 19402 "247", 17951 "530", 16898 "310", 13852 "024", 13726 "043", 11726 "515", 9478 "525", 8658 "777", 5068 "006", 4635 "630", 4060 "016", 3791 "765", 3755 "780", 3380 "502", 3335 "581", 3281 "545", 2896 "785", 2623 "772", 1694 "786", 1589 "611", 1415 "770", 1395 "547", 1300 "321", 1134 "762", 803 "511", 761 "521", 616 "850", 530 "082", 435 "010", 422 "775", 417 "060", 374 "648", 374 "050", 289 "585", 273 "042", 266 "243", 217 "536", 205 "357", 190 "045", 119 "508", 82 "263", 42 "544", 29 "522", 27 "583", 18 "540", 15 "086", 15 "055", 13 "264", 8 "535", 5 "514", 5 "037", 3 "800", 3 "753", 2 "090", 1 "760", 1 "752", 1 "656", 1 "586", 1 "562", 1 "556", 1 "258", 1 "210", 1 "092", 1 "026", 1 "002"
        aac_rgb_book_dict["file_unified_data"], aac_rgb_book_dict["ol_book_dict"] = marc_parse_into_file_unified_data(aac_record["metadata"]["record"])

        aac_rgb_book_dict["file_unified_data"]["added_date_unified"]["date_rgb_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_rgb_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_rgb_book_dict["file_unified_data"], "rgb", primary_id)

        for item in aac_rgb_book_dict["ol_book_dict"]["edition"]["json"].get("subjects") or []:
            if item is None or not isinstance(item, str):
                continue
            for subitem in item.split("--"):
                allthethings.utils.add_classification_unified(
                    aac_rgb_book_dict["file_unified_data"],
                    "rgb_subject",
                    subitem.strip().encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("rgb_subject:") - 5].decode(errors="replace"),
                )

        aac_rgb_book_dicts.append(aac_rgb_book_dict)
    return aac_rgb_book_dicts


def get_aac_trantor_book_dicts(session: Session, key: str, values: list[str]) -> list[AacTrantorBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "trantor_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__trantor_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_trantor_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_trantor_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "trantor_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_trantor_book_dicts: list[AacTrantorBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_trantor_book_dict: AacTrantorBookDict = {
            "requested_func": "get_aac_trantor_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/trantor/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_trantor_book_dicts/{key}/{primary_id}.json.html",
            "trantor_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_trantor_book_dict["file_unified_data"]["added_date_unified"]["date_trantor_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_trantor_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_trantor_book_dict["file_unified_data"], "trantor", primary_id)

        if (title_stripped := (aac_record["metadata"].get("Title") or "").strip()) != "":
            aac_trantor_book_dict["file_unified_data"]["title_best"] = title_stripped
        aac_trantor_book_dict["file_unified_data"]["author_best"] = "; ".join([author.strip() for author in (aac_record["metadata"].get("Authors") or [])])
        if (publisher_stripped := (aac_record["metadata"].get("Publisher") or "").strip()) != "":
            aac_trantor_book_dict["file_unified_data"]["publisher_best"] = publisher_stripped
        if (description_stripped := strip_description(aac_record["metadata"].get("Description") or "")) != "":
            aac_trantor_book_dict["file_unified_data"]["stripped_description_best"] = description_stripped

        aac_trantor_book_dict["file_unified_data"]["language_codes"] = get_bcp47_lang_codes(aac_record["metadata"].get("Lang") or "")

        if (isbn_stripped := (aac_record["metadata"].get("Isbn") or "").strip()) != "":
            allthethings.utils.add_isbns_unified(aac_trantor_book_dict["file_unified_data"], [isbn_stripped])
        if (sha256_stripped := (aac_record["metadata"].get("Sha256") or "").strip()) != "":
            allthethings.utils.add_identifier_unified(aac_trantor_book_dict["file_unified_data"], "sha256", base64.b64decode(sha256_stripped.encode()).hex())

        if (local_file_path_stripped := (aac_record["metadata"].get("LocalFilePath") or "").strip()) != "":
            allthethings.utils.add_identifier_unified(
                aac_trantor_book_dict["file_unified_data"],
                "filepath",
                allthethings.utils.prefix_filepath("trantor", local_file_path_stripped.replace("\\", "/"))
                .encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("filepath:") - 10]
                .decode(errors="replace"),
            )
            aac_trantor_book_dict["file_unified_data"]["extension_best"] = local_file_path_stripped.rsplit(".", 1)[-1].lower() if ("." in local_file_path_stripped) else ""

        if (size_stripped := ((aac_record["metadata"].get("Size") or {}).get("$numberLong") or "").strip()) != "":
            aac_trantor_book_dict["file_unified_data"]["filesize_best"] = int(size_stripped)

        aac_trantor_book_dicts.append(aac_trantor_book_dict)
    return aac_trantor_book_dicts


def get_aac_airitibooks_book_dicts(session: Session, key: str, values: list[str]) -> list[AacAiritibooksBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "airitibooks_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__airitibooks_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_airitibooks_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_airitibooks_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "airitibooks_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_airitibooks_book_dicts: list[AacAiritibooksBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_airitibooks_book_dict: AacAiritibooksBookDict = {
            "requested_func": "get_aac_airitibooks_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/airitibooks/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_airitibooks_book_dicts/{key}/{primary_id}.json.html",
            "airitibooks_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_airitibooks_book_dict["file_unified_data"]["added_date_unified"]["date_airitibooks_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_airitibooks_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_airitibooks_book_dict["file_unified_data"], "airitibooks", primary_id)

        if (title_stripped := (aac_record["metadata"].get("bookname") or "").strip()) != "":
            aac_airitibooks_book_dict["file_unified_data"]["title_best"] = title_stripped
        if (year_stripped := (aac_record["metadata"].get("year") or "").strip()) != "":
            aac_airitibooks_book_dict["file_unified_data"]["year_best"] = year_stripped

        main_authors = []
        other_authors = []
        for author in aac_record["metadata"]["authors"]:
            if author["type"] == "著":
                main_authors.append(author["name"].strip())
            else:
                other_authors.append(f"{author['name'].strip()} ({author['type'].strip()})")
        aac_airitibooks_book_dict["file_unified_data"]["author_best"] = "; ".join(main_authors + other_authors)

        bookmark_data = []

        def recurse_bookmark_data(bookmark_list, ids):
            if bookmark_list is None:
                return
            for bookmark_index, bookmark_item in enumerate(bookmark_list):
                bookmark_data.append(f"{ids}{(bookmark_index+1)}. (p{bookmark_item['page']}) {bookmark_item['Title']}")
                if bookmark_item["BookMarkData"] is not None:
                    recurse_bookmark_data(bookmark_item["BookMarkData"], f"{ids}{(bookmark_index+1)}.")

        if (bookmark_json := aac_record["metadata"].get("bookmark_json")) is not None:
            recurse_bookmark_data(bookmark_json.get("BookMarkData"), "")
        if len(bookmark_data) > 0:
            aac_airitibooks_book_dict["file_unified_data"]["comments_multiple"].append("Bookmarks:\n" + "\n".join(bookmark_data))

        if (isbn_stripped := (aac_record["metadata"].get("isbn") or "").strip()) != "":
            allthethings.utils.add_isbns_unified(aac_airitibooks_book_dict["file_unified_data"], [isbn_stripped])

        aac_airitibooks_book_dicts.append(aac_airitibooks_book_dict)
    return aac_airitibooks_book_dicts


def get_aac_bloomsbury_book_dicts(session: Session, key: str, values: list[str]) -> list[AacBloomsburyBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "bloomsbury_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__bloomsbury_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_bloomsbury_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_bloomsbury_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "bloomsbury_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_bloomsbury_book_dicts: list[AacBloomsburyBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_bloomsbury_book_dict: AacBloomsburyBookDict = {
            "requested_func": "get_aac_bloomsbury_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/bloomsbury/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_bloomsbury_book_dicts/{key}/{primary_id}.json.html",
            "bloomsbury_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_bloomsbury_book_dict["file_unified_data"]["added_date_unified"]["date_bloomsbury_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_bloomsbury_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_bloomsbury_book_dict["file_unified_data"], "bloomsbury", primary_id)

        if (title_stripped := (aac_record["metadata"].get("Title") or "").strip()) != "":
            aac_bloomsbury_book_dict["file_unified_data"]["title_best"] = title_stripped
        if (subtitle_stripped := (aac_record["metadata"].get("Subtitle") or "").strip()) != "":
            aac_bloomsbury_book_dict["file_unified_data"]["title_additional"].append(subtitle_stripped)
        if (author_stripped := (aac_record["metadata"].get("Author") or "").strip()) != "":
            aac_bloomsbury_book_dict["file_unified_data"]["author_best"] = author_stripped
        if (series_stripped := (aac_record["metadata"].get("Series") or "").strip()) != "":
            aac_bloomsbury_book_dict["file_unified_data"]["edition_varia_best"] = series_stripped
        if (publication_date_stripped := (aac_record["metadata"].get("Publication date") or "").strip()) != "":
            aac_bloomsbury_book_dict["file_unified_data"]["year_best"] = publication_date_stripped.split("-", 1)[0]
        if (editor_stripped := (aac_record["metadata"].get("Editor") or "").strip()) != "":
            aac_bloomsbury_book_dict["file_unified_data"]["publisher_additional"].append(editor_stripped)

        if (imprint_stripped := (aac_record["metadata"].get("Imprint") or "").strip()) != "":
            aac_bloomsbury_book_dict["file_unified_data"]["publisher_best"] = f"{imprint_stripped}; Bloomsbury"
        else:
            aac_bloomsbury_book_dict["file_unified_data"]["publisher_best"] = "Bloomsbury"

        if (online_isbn_stripped := (aac_record["metadata"].get("ONLINE ISBN") or "").strip()) != "":
            allthethings.utils.add_isbns_unified(aac_bloomsbury_book_dict["file_unified_data"], [online_isbn_stripped])

        if (hb_isbn_stripped := (aac_record["metadata"].get("HB ISBN") or "").strip()) != "":
            allthethings.utils.add_isbns_unified(aac_bloomsbury_book_dict["file_unified_data"], [hb_isbn_stripped])
        if (pb_isbn_stripped := (aac_record["metadata"].get("PB ISBN") or "").strip()) != "":
            allthethings.utils.add_isbns_unified(aac_bloomsbury_book_dict["file_unified_data"], [pb_isbn_stripped])
        if (epub_isbn_stripped := (aac_record["metadata"].get("EPUB ISBN") or "").strip()) != "":
            allthethings.utils.add_isbns_unified(aac_bloomsbury_book_dict["file_unified_data"], [epub_isbn_stripped])
        if (pdf_isbn_stripped := (aac_record["metadata"].get("PDF EBOOK ISBN") or "").strip()) != "":
            allthethings.utils.add_isbns_unified(aac_bloomsbury_book_dict["file_unified_data"], [pdf_isbn_stripped])

        if (doi_stripped := (aac_record["metadata"].get("DOI") or "").strip()) != "":
            allthethings.utils.add_identifier_unified(aac_bloomsbury_book_dict["file_unified_data"], "doi", doi_stripped)

        aac_bloomsbury_book_dicts.append(aac_bloomsbury_book_dict)
    return aac_bloomsbury_book_dicts


def get_aac_chinese_architecture_book_dicts(session: Session, key: str, values: list[str]) -> list[AacChineseArchitectureBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "chinese_architecture_id":
            cursor.execute(
                "SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__chinese_architecture_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values}
            )
        else:
            raise Exception(f"Unexpected 'key' in get_aac_chinese_architecture_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_chinese_architecture_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "chinese_architecture_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_chinese_architecture_book_dicts: list[AacChineseArchitectureBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_chinese_architecture_book_dict: AacChineseArchitectureBookDict = {
            "requested_func": "get_aac_chinese_architecture_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/chinese_architecture/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_chinese_architecture_book_dicts/{key}/{primary_id}.json.html",
            "chinese_architecture_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_chinese_architecture_book_dict["file_unified_data"]["added_date_unified"]["date_chinese_architecture_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_chinese_architecture_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_chinese_architecture_book_dict["file_unified_data"], "chinese_architecture", primary_id)

        if (title_stripped := (aac_record["metadata"].get("Book Name") or "").strip()) != "":
            aac_chinese_architecture_book_dict["file_unified_data"]["title_best"] = title_stripped
        if (author_stripped := (aac_record["metadata"].get("Author") or "").strip()) != "":
            if "dlib.cabplink" not in author_stripped:  # Some weird records with the link in the Author field.
                aac_chinese_architecture_book_dict["file_unified_data"]["author_best"] = author_stripped
        if (publisher_stripped := (aac_record["metadata"].get("Publisher") or "").strip()) != "":
            aac_chinese_architecture_book_dict["file_unified_data"]["publisher_best"] = publisher_stripped
        if (publication_date_stripped := (aac_record["metadata"].get("Publication date") or "").strip()) != "":
            publication_date_split = publication_date_stripped.split("/")
            aac_chinese_architecture_book_dict["file_unified_data"]["edition_varia_best"] = f"{publication_date_split[0]}-{publication_date_split[1]}"
            aac_chinese_architecture_book_dict["file_unified_data"]["year_best"] = publication_date_split[0]

        if (isbn_stripped := (aac_record["metadata"].get("ISBN") or "").strip()) != "":
            allthethings.utils.add_isbns_unified(aac_chinese_architecture_book_dict["file_unified_data"], [isbn_stripped])
        if (relative_path_stripped := (aac_record["metadata"].get("Relative Path") or "").strip()) != "":
            allthethings.utils.add_identifier_unified(
                aac_chinese_architecture_book_dict["file_unified_data"], "filepath", allthethings.utils.prefix_filepath("chinese_architecture", relative_path_stripped)
            )

        # 一级分类 and 二级分类 are already present in the path, not bothering adding them separately.

        aac_chinese_architecture_book_dicts.append(aac_chinese_architecture_book_dict)
    return aac_chinese_architecture_book_dicts


def get_aac_hentai_book_dicts(session: Session, key: str, values: list[str]) -> list[AacHentaiBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "hentai_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__hentai_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_hentai_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_hentai_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "hentai_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_hentai_book_dicts: list[AacHentaiBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_hentai_book_dict: AacHentaiBookDict = {
            "requested_func": "get_aac_hentai_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/hentai/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_hentai_book_dicts/{key}/{primary_id}.json.html",
            "hentai_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_hentai_book_dict["file_unified_data"]["added_date_unified"]["date_hentai_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_hentai_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_hentai_book_dict["file_unified_data"], "hentai", primary_id)

        if (title_stripped := (aac_record["metadata"].get("title") or "").strip()) != "":
            aac_hentai_book_dict["file_unified_data"]["title_best"] = title_stripped
        if (title_jp_stripped := (aac_record["metadata"].get("title_jp") or "").strip()) != "":
            aac_hentai_book_dict["file_unified_data"]["title_additional"].append(title_jp_stripped)
        if (title_en_stripped := (aac_record["metadata"].get("title_en") or "").strip()) != "":
            aac_hentai_book_dict["file_unified_data"]["title_additional"].append(title_en_stripped)
        if (author_stripped := (aac_record["metadata"].get("author") or "").strip()) != "":
            aac_hentai_book_dict["file_unified_data"]["author_best"] = author_stripped
        if (translator_stripped := (aac_record["metadata"].get("translator") or "").strip()) != "":
            aac_hentai_book_dict["file_unified_data"]["author_additional"].append(f"{translator_stripped} (translator)")
        if (publisher_stripped := (aac_record["metadata"].get("publisher") or "").strip()) != "":
            aac_hentai_book_dict["file_unified_data"]["publisher_best"] = publisher_stripped
        if (year_stripped := (aac_record["metadata"].get("year") or "").strip()) != "":
            aac_hentai_book_dict["file_unified_data"]["year_best"] = year_stripped
        if (description_stripped := strip_description(aac_record["metadata"].get("description") or "")) != "":
            aac_hentai_book_dict["file_unified_data"]["stripped_description_best"] = description_stripped
        if (sourceurl_stripped := (aac_record["metadata"].get("sourceurl") or "").strip()) != "":
            allthethings.utils.add_identifier_unified(aac_hentai_book_dict["file_unified_data"], "link", sourceurl_stripped)
        if (filename_stripped := (aac_record["metadata"].get("filename") or "").strip()) != "":
            allthethings.utils.add_identifier_unified(aac_hentai_book_dict["file_unified_data"], "filepath", allthethings.utils.prefix_filepath("hentai", filename_stripped))

        if len(keywords := (aac_record["metadata"].get("keywords") or [])) > 0:
            aac_hentai_book_dict["file_unified_data"]["comments_multiple"].append("Keywords: " + " ; ".join(keywords))

        if (series_stripped := (aac_record["metadata"].get("series") or "").strip()) != "":
            aac_hentai_book_dict["file_unified_data"]["edition_varia_best"] = series_stripped

        aac_hentai_book_dict["file_unified_data"]["language_codes"] = get_bcp47_lang_codes(aac_record["metadata"].get("language") or "")

        # TODO: edition/series_sequence are never present in the data, but might be in the new dataset

        aac_hentai_book_dicts.append(aac_hentai_book_dict)
    return aac_hentai_book_dicts


KULTURPASS_LANGUAGE_MAPPING = {
    "abchasisch": "",
    "afrikaans": "af",
    "alb": "sq",
    "albanisch": "sq",
    "amh": "am",
    "amharisch": "am",
    "ara": "ar",
    "arabisch": "ar",
    "armenisch": "hy",
    "aserbaidschanisch": "az",
    "awestisch": "",
    "bambara": "bm",
    "baskisch": "eu",
    "bengalisch": "bn",
    "birmanisch": "my",
    "bokmål": "nb",
    "bos": "bs",
    "bosnisch": "bs",
    "bretonisch": "",
    "bul": "bg",
    "bulgarisch": "bg",
    "cat": "ca",
    "chi": "zh",
    "chinesisch": "zh",
    "chn": "zh",
    "cree": "",
    "cze": "cs",
    "dan": "da",
    "de": "de",
    "detsch": "de",
    "deu": "de",
    "deutsch": "de",
    "dänisch": "da",
    "egy": "egy",
    "eng": "en",
    "englisch": "en",
    "esperanto": "eo",
    "est": "et",
    "estnisch": "et",
    "ewe": "ee",
    "fanzösisch": "",
    "fas": "fa",
    "fin": "fi",
    "finnisch": "fi",
    "fra": "fr",
    "französisch": "fr",
    "fre": "fr",
    "fro": "",
    "fur": "fvr",
    "galicisch": "gl",
    "georgisch": "ka",
    "ger": "de",
    "gle": "ga",
    "gmh": "",
    "got": "got",
    "grc": "grc",
    "gre": "el",
    "griechisch": "el",
    "gujarati": "gu",
    "gälisch": "",
    "hausa": "ha",
    "heb": "he",
    "hebräisch": "he",
    "hin": "hi",
    "hindi": "hi",
    "holländisch": "nl",
    "hornjoserbsce": "",
    "hrv": "hr",
    "hun": "hu",
    "ice": "is",
    "ind": "id",
    "indonesisch": "id",
    "irisch": "ga",
    "isizulu": "zu",
    "isländisch": "is",
    "ita": "it",
    "italienisch": "it",
    "japanisch": "ja",
    "jiddisch": "yi",
    "jpn": "ja",
    "kambodschanisch": "km",
    "kasachisch": "kk",
    "kat": "ka",
    "katalanisch": "ca",
    "kikongo": "kg",
    "kikuyu": "ki",
    "kirchenslawisch": "",
    "kirgisisch": "ky",
    "komi": "",
    "kor": "ko",
    "koreanisch": "ko",
    "kornisch": "",
    "kroatisch": "hr",
    "kurdisch": "ku",
    "laotisch": "lo",
    "lat": "la",
    "latein": "la",
    "lateinisch": "la",
    "lav": "lv",
    "lettisch": "lv",
    "lit": "lt",
    "litauisch": "lt",
    "ltz": "",
    "luxemburgisch": "lb",
    "lva": "lva",
    "malagassi": "mg",
    "malaiisch": "ms",
    "maltesisch": "",
    "may": "ms",
    "mazedonisch": "mk",
    "mlg": "mg",
    "mon": "mn",
    "mongolisch": "mn",
    "mul": "",
    "ndebele": "",
    "nds": "nds",
    "niederländisch": "nl",
    "niedersorbisch": "",
    "nld": "nl",
    "nor": "no",
    "nord": "",
    "norwegisch": "no",
    "němsce": "",
    "obersorbisch": "",
    "okzitanisch": "",
    "paschtunisch": "ps",
    "per": "fa",
    "persisch": "fa",
    "pol": "pl",
    "polnisch": "pl",
    "por": "pt",
    "portugiesisch": "pt",
    "portugisisch": "pt",
    "ruandisch": "rw",
    "rum": "ro",
    "rumänisch": "ro",
    "rus": "ru",
    "russisch": "ru",
    "rätoromanisch": "",
    "san": "shn",
    "sanskrit": "sa",
    "scc": "sr",
    "schottisch": "sco",
    "schwedisch": "sv",
    "scr": "hr",
    "serbisch": "sr",
    "sesotho": "st",
    "shona": "sn",
    "slo": "sk",
    "slowakisch": "sk",
    "slowenisch": "sl",
    "slv": "sl",
    "somali": "so",
    "spa": "es",
    "spanisch": "es",
    "srp": "sr",
    "swa": "sw",
    "swahili": "sw",
    "swe": "sv",
    "syc": "syc",
    "t:dut": "nl",
    "t:eng": "en",
    "t:ger": "de",
    "tadschikisch": "tg",
    "tagalog": "tl",
    "tai": "th",
    "tamil": "ta",
    "tha": "th",
    "thailändisch": "th",
    "tibetisch": "bo",
    "tigrinya": "ti",
    "tongaisch": "",
    "tschechisch": "cs",
    "tschetschenisch": "ce",
    "tse": "",
    "tuk": "tk",
    "tur": "tr",
    "tür": "tr",
    "türkisch": "tr",
    "ukr": "uk",
    "ukrainisch": "uk",
    "und": "",
    "ungarisch": "hu",
    "urd": "ur",
    "urdu": "ur",
    "usbekisch": "uz",
    "vie": "vi",
    "vietnamesisch": "vi",
    "wal": "wal",
    "walisisch": "cy",
    "wallonisch": "",
    "weißrussisch": "",
    "wel": "cy",
    "westfriesisch": "fy",
    "wolof": "wo",
    "zweisprachig": "",
}


def get_aac_kulturpass_book_dicts(session: Session, key: str, values: list[str]) -> list[AacKulturpassBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "kulturpass_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__kulturpass_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_kulturpass_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_kulturpass_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "kulturpass_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_kulturpass_book_dicts: list[AacKulturpassBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_kulturpass_book_dict: AacKulturpassBookDict = {
            "requested_func": "get_aac_kulturpass_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/kulturpass/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_kulturpass_book_dicts/{key}/{primary_id}.json.html",
            "kulturpass_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_kulturpass_book_dict["file_unified_data"]["added_date_unified"]["date_kulturpass_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_kulturpass_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_kulturpass_book_dict["file_unified_data"], "kulturpass", primary_id)

        if (title_stripped := (aac_record["metadata"].get("name") or "").strip()) != "":
            aac_kulturpass_book_dict["file_unified_data"]["title_best"] = title_stripped
        if (author_stripped := (aac_record["metadata"].get("author") or "").strip()) != "":
            aac_kulturpass_book_dict["file_unified_data"]["author_best"] = author_stripped
        if (publisher_stripped := (aac_record["metadata"].get("publisher") or "").strip()) != "":
            aac_kulturpass_book_dict["file_unified_data"]["publisher_best"] = publisher_stripped
        if (description_stripped := strip_description(aac_record["metadata"].get("description") or "")) != "":
            aac_kulturpass_book_dict["file_unified_data"]["stripped_description_best"] = description_stripped

        if (isbn_stripped := (aac_record["metadata"].get("isbn") or "").strip()) != "":
            allthethings.utils.add_isbns_unified(aac_kulturpass_book_dict["file_unified_data"], [isbn_stripped])

        if len(categories := (aac_record["metadata"].get("categories") or [])) > 0:
            if (code_stripped := (categories[0].get("code") or "").strip()) != "":
                if code_stripped in ["nonfictionBook", "naturalScienceBook", "artsBook", "counselorBook", "socialScienceBook", "travelBook", "couponsBooks", "library", "museumsMueseum"]:
                    aac_kulturpass_book_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"
                elif code_stripped in ["fictionBook"]:
                    aac_kulturpass_book_dict["file_unified_data"]["content_type_best"] = "book_fiction"
                elif code_stripped in ["childrenBook"]:
                    pass
                else:
                    raise Exception(f"Unexpected {code_stripped=} for {primary_id=}")

        if (language_stripped := (aac_record["metadata"].get("language") or "").strip()) != "":
            aac_kulturpass_book_dict["file_unified_data"]["language_codes"] = combine_bcp47_lang_codes(
                [[KULTURPASS_LANGUAGE_MAPPING[lang.lower()]] for lang in list(re.split(r"[ ]*[-_,;/ ][ ]*", language_stripped))]
            )

        aac_kulturpass_book_dicts.append(aac_kulturpass_book_dict)
    return aac_kulturpass_book_dicts


def get_aac_hathi_book_dicts(session: Session, key: str, values: list[str]) -> list[AacHathiBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "hathi_id":
            cursor.execute(
                "SELECT byte_offset, byte_length, primary_id AS requested_value FROM annas_archive_meta__aacid__hathitrust_records WHERE primary_id IN %(values)s GROUP BY primary_id",
                {"values": values},
            )
        elif key == "md5":
            cursor.execute(
                "SELECT annas_archive_meta__aacid__hathitrust_records.byte_offset, annas_archive_meta__aacid__hathitrust_records.byte_length, annas_archive_meta__aacid__hathitrust_files.byte_offset AS byte_offset_file, annas_archive_meta__aacid__hathitrust_files.byte_length AS byte_length_file, annas_archive_meta__aacid__hathitrust_files.primary_id AS requested_value FROM annas_archive_meta__aacid__hathitrust_records JOIN annas_archive_meta__aacid__hathitrust_files USING (pairtree_filename) WHERE annas_archive_meta__aacid__hathitrust_files.primary_id IN %(values)s GROUP BY annas_archive_meta__aacid__hathitrust_files.primary_id",
                {"values": values},
            )
        else:
            raise Exception(f"Unexpected 'key' in get_aac_hathi_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_hathi_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    file_offsets_and_lengths = []
    requested_values = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        if key == "md5":
            file_offsets_and_lengths.append((row["byte_offset_file"], row["byte_length_file"]))
        requested_values.append(row["requested_value"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_requested_value = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "hathitrust_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_requested_value[requested_values[index]] = aac_record

    aac_files_by_requested_value = {}
    if key == "md5":
        for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "hathitrust_files", file_offsets_and_lengths)):
            aac_file = orjson.loads(line_bytes)
            aac_files_by_requested_value[requested_values[index]] = aac_file

    aac_hathi_book_dicts = []
    for requested_value, aac_record in aac_records_by_requested_value.items():
        aac_file = None
        if key == "md5":
            aac_file = aac_files_by_requested_value[requested_value]

        aac_hathi_book_dict: AacHathiBookDict = {
            "requested_func": "get_aac_hathi_book_dicts",
            "requested_key": key,
            "requested_value": requested_value,
            "canonical_record_url": f"/hathi/{aac_record['metadata']['htid']}",
            "debug_url": f"/db/source_record/get_aac_hathi_book_dicts/{key}/{aac_record['metadata']['htid']}.json.html",
            "hathi_id": aac_record["metadata"]["htid"],
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
            "aac_file": aac_file,
        }
        rights_timestamp = datetime.datetime.strptime(aac_record["metadata"]["rights_timestamp"], "%Y-%m-%d %H:%M:%S")
        aac_hathi_book_dict["file_unified_data"]["added_date_unified"]["date_hathi_source"] = rights_timestamp.isoformat().split("T", 1)[0]

        allthethings.utils.add_identifier_unified(aac_hathi_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_hathi_book_dict["file_unified_data"], "hathi", aac_record["metadata"]["htid"])

        aac_hathi_book_dict["file_unified_data"]["cover_url_best"] = f"https://babel.hathitrust.org/cgi/imgsrv/cover?id={aac_record['metadata']['htid']};width=250"

        if key == "md5":
            assert aac_file is not None
            allthethings.utils.add_identifier_unified(aac_hathi_book_dict["file_unified_data"], "filepath", allthethings.utils.prefix_filepath("hathi", aac_file["metadata"]["filepath"]))
            aac_hathi_book_dict["file_unified_data"]["extension_best"] = "zip"
            aac_hathi_book_dict["file_unified_data"]["filesize_best"] = aac_file["metadata"]["filesize"]

        # "The title of the work. May include an author if provided in the MARC field 245 $c. Includes all subfields of the 245 MARC field."
        if (title_stripped := aac_record["metadata"]["title"].strip()) != "":
            aac_hathi_book_dict["file_unified_data"]["title_best"] = title_stripped
        # "The name of the person, company or meeting that created the work. Author names are typically in authorized format, meaning that the name is provided in a standardized form used across multiple catalogs and databases. Includes the following fields from the MARC record: 100 $a $b $c $d - Name of the person who authored the work 110 $a $b $c $d - Name of a corporation or organization that authored the work 111 $a $c $d - Name of a meeting or conference that is responsible for creating the work"
        if (author_stripped := aac_record["metadata"]["author"].strip()) != "":
            aac_hathi_book_dict["file_unified_data"]["author_best"] = author_stripped
        # "The name of the publisher and the date of publication. Includes subfieds b and c of the 260 MARC field."
        if (imprint_stripped := aac_record["metadata"]["imprint"].strip()) != "":  # TODO: Also includes publication date.
            aac_hathi_book_dict["file_unified_data"]["publisher_best"] = imprint_stripped
        # "Enumeration (e.g., “vol.1”) and chronology (e.g., “1883”, “Jun-Oct 1927”) data for this item."
        if (description_stripped := aac_record["metadata"]["description"].strip()) != "":
            aac_hathi_book_dict["file_unified_data"]["comments_multiple"] = [description_stripped]
        # "ISBN(s) for the bibliographic record. Multiple values are separated by a comma."
        allthethings.utils.add_isbns_unified(aac_hathi_book_dict["file_unified_data"], aac_record["metadata"]["isbn"].split(","))
        # "ISSN(s) for the bibliographic record. Multiple values are separated by a comma."
        for issn in aac_record["metadata"]["issn"].split(","):
            allthethings.utils.add_issn_unified(aac_hathi_book_dict["file_unified_data"], issn)
        # "LCCN(s) for the bibliographic record. Multiple values are separated by a comma."
        for lccn in aac_record["metadata"]["lccn"].split(","):
            allthethings.utils.add_identifier_unified(aac_hathi_book_dict["file_unified_data"], "lccn", lccn)
        # "OCLC number(s) for the bibliographic record. Multiple values are separated by a comma."
        for oclc_num in aac_record["metadata"]["oclc_num"].split(","):
            allthethings.utils.add_identifier_unified(aac_hathi_book_dict["file_unified_data"], "oclc", oclc_num)

        # "Derived publication date of the item. The date is derived from data provided in the 008 field of the MARC record and the enumeration/chronology data for the item. In cases where the date of the item could not be easily determined by HathiTrust processes, the date will be listed in the hathifiles as 9999."
        potential_year = re.search(r"(\d\d\d\d)", aac_record["metadata"]["rights_date_used"])
        if potential_year is not None and allthethings.utils.validate_year(potential_year[0]):
            aac_hathi_book_dict["file_unified_data"]["year_best"] = potential_year[0]

        aac_hathi_book_dict["file_unified_data"]["edition_varia_best"] = ", ".join(
            [
                s
                for s in dict.fromkeys(
                    [
                        allthethings.utils.marc_country_code_to_english(aac_record["metadata"]["pub_place"]),
                        aac_hathi_book_dict["file_unified_data"]["year_best"],
                    ]
                )
                if s
            ]
        )

        # "The primary language of the work. The codes included in this data element were originally provided in bytes 35-37 of the 008 MARC field. See the full list of language codes in the “MARC code list for Languages.”"
        aac_hathi_book_dict["file_unified_data"]["language_codes"] = combine_bcp47_lang_codes([get_bcp47_lang_codes(lang) for lang in aac_record["metadata"]["lang"].split(",")])

        for name, unified_name in allthethings.utils.HATHITRUST_TO_UNIFIED_CLASSIFICATIONS_MAPPING.items():
            for value in aac_record["metadata"][name].split(","):
                allthethings.utils.add_classification_unified(aac_hathi_book_dict["file_unified_data"], unified_name, value)

        aac_hathi_book_dicts.append(aac_hathi_book_dict)
    return aac_hathi_book_dicts


def get_aac_huawen_library_book_dicts(session: Session, key: str, values: list[str]) -> list[AacHuawenLibraryBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "huawen_library_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__huawen_library_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_huawen_library_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_huawen_library_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "huawen_library_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_huawen_library_book_dicts: list[AacHuawenLibraryBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_huawen_library_book_dict: AacHuawenLibraryBookDict = {
            "requested_func": "get_aac_huawen_library_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/huawen_library/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_huawen_library_book_dicts/{key}/{primary_id}.json.html",
            "huawen_library_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_huawen_library_book_dict["file_unified_data"]["added_date_unified"]["date_huawen_library_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_huawen_library_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_huawen_library_book_dict["file_unified_data"], "huawen_library", primary_id)

        if (title_stripped := (aac_record["metadata"].get("title") or "").strip()) != "":
            aac_huawen_library_book_dict["file_unified_data"]["title_best"] = title_stripped
        if (other_title_stripped := (aac_record["metadata"].get("other_title") or "").strip()) != "":
            aac_huawen_library_book_dict["file_unified_data"]["title_additional"].append(other_title_stripped)
        if (author_stripped := (aac_record["metadata"].get("author") or "").strip()) != "":
            aac_huawen_library_book_dict["file_unified_data"]["author_best"] = author_stripped
        if (publisher_stripped := (aac_record["metadata"].get("press") or "").strip()) != "":
            aac_huawen_library_book_dict["file_unified_data"]["publisher_best"] = publisher_stripped
        if (collection_agency_stripped := (aac_record["metadata"].get("collection_agency") or "").strip()) != "":
            aac_huawen_library_book_dict["file_unified_data"]["comments_multiple"].append(f"Collection institution: {collection_agency_stripped}")

        potential_year = re.search(r"(\d\d\d\d)", aac_record["metadata"]["publication_data"])
        if (potential_year is not None) and allthethings.utils.validate_year(potential_year[0]):
            aac_huawen_library_book_dict["file_unified_data"]["year_best"] = potential_year[0]

        aac_huawen_library_book_dict["file_unified_data"]["edition_varia_best"] = ", ".join(
            [
                s
                for s in dict.fromkeys(
                    [
                        aac_record["metadata"]["publishing_place"],
                        aac_huawen_library_book_dict["file_unified_data"]["year_best"],
                    ]
                )
                if s
            ]
        )

        allthethings.utils.add_isbns_unified(aac_huawen_library_book_dict["file_unified_data"], aac_record["metadata"]["isbn"].split(","))
        allthethings.utils.add_identifier_unified(aac_huawen_library_book_dict["file_unified_data"], "huawen_acc", aac_record["metadata"]["enter_i"])
        allthethings.utils.add_classification_unified(aac_huawen_library_book_dict["file_unified_data"], "huawen_category", aac_record["metadata"]["type"])

        if (filename_stripped := (aac_record["metadata"].get("filename") or "").strip()) != "":
            allthethings.utils.add_identifier_unified(aac_huawen_library_book_dict["file_unified_data"], "filepath", allthethings.utils.prefix_filepath("huawen_library", filename_stripped))
            aac_huawen_library_book_dict["file_unified_data"]["extension_best"] = filename_stripped.rsplit(".", 1)[-1].lower()
            # Make sure to include the original filename in the title, since multiple files point to the same metadata but are different parts (part 1,2,..)
            aac_huawen_library_book_dict["file_unified_data"]["title_best"] += " " + filename_stripped.rsplit("/", 1)[-1].rsplit(".", 1)[0]

        # Appears to only work with correct `Referer` header.
        # huawen_basename = primary_id.split('.', 1)[0]
        # aac_huawen_library_book_dict['file_unified_data']['cover_url_best'] = f"https://taiwanebook.ncl.edu.tw/ebkFiles/{huawen_basename}/{huawen_basename}-C.JPG"

        aac_huawen_library_book_dict["file_unified_data"]["language_codes"] = ["zh-Hant"]
        aac_huawen_library_book_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"

        aac_huawen_library_book_dicts.append(aac_huawen_library_book_dict)
    return aac_huawen_library_book_dicts


def get_aac_ptpress_book_dicts(session: Session, key: str, values: list[str]) -> list[AacPtpressBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "ptpress_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__ptpress_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_ptpress_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_ptpress_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "ptpress_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_ptpress_book_dicts: list[AacPtpressBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_ptpress_book_dict: AacPtpressBookDict = {
            "requested_func": "get_aac_ptpress_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/ptpress/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_ptpress_book_dicts/{key}/{primary_id}.json.html",
            "ptpress_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_ptpress_book_dict["file_unified_data"]["added_date_unified"]["date_ptpress_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_ptpress_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_ptpress_book_dict["file_unified_data"], "ptpress", primary_id)

        if (title_stripped := (aac_record["metadata"].get("name") or "").strip()) != "":
            aac_ptpress_book_dict["file_unified_data"]["title_best"] = title_stripped
        if (description_stripped := strip_description(aac_record["metadata"].get("description") or "")) != "":
            aac_ptpress_book_dict["file_unified_data"]["stripped_description_best"] = description_stripped

        authors = []
        for author in aac_record["metadata"].get("author") or []:
            if author is None:
                continue
            if (author_stripped := (author.get("name") or "").strip()) != "":
                authors.append(author_stripped)
            if (memo_stripped := (author.get("memo") or "").strip()) != "":
                aac_ptpress_book_dict["file_unified_data"]["comments_multiple"].append(f'Author memo for {author.get("name") or ""}: {memo_stripped}')
            allthethings.utils.add_classification_unified(aac_ptpress_book_dict["file_unified_data"], "ptpress_author_id", author["id"])
        if len(authors) > 0:
            aac_ptpress_book_dict["file_unified_data"]["author_best"] = "; ".join(authors)

        allthethings.utils.add_isbns_unified(aac_ptpress_book_dict["file_unified_data"], allthethings.utils.get_isbnlike(aac_record["metadata"]["cover"]))

        if (link_stripped := (aac_record["metadata"].get("link") or "").strip()) != "":
            filename = link_stripped.rsplit("/", 1)[-1]
            allthethings.utils.add_identifier_unified(aac_ptpress_book_dict["file_unified_data"], "filepath", allthethings.utils.prefix_filepath("ptpress", filename))
            aac_ptpress_book_dict["file_unified_data"]["extension_best"] = filename.rsplit(".", 1)[-1].lower()

        aac_ptpress_book_dict["file_unified_data"]["language_codes"] = ["zh"]
        aac_ptpress_book_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"

        aac_ptpress_book_dicts.append(aac_ptpress_book_dict)
    return aac_ptpress_book_dicts


def get_aac_sciencereading_book_dicts(session: Session, key: str, values: list[str]) -> list[AacSciencereadingBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "sciencereading_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__sciencereading_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_sciencereading_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_sciencereading_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "sciencereading_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_sciencereading_book_dicts: list[AacSciencereadingBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_sciencereading_book_dict: AacSciencereadingBookDict = {
            "requested_func": "get_aac_sciencereading_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/sciencereading/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_sciencereading_book_dicts/{key}/{primary_id}.json.html",
            "sciencereading_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_sciencereading_book_dict["file_unified_data"]["added_date_unified"]["date_sciencereading_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_sciencereading_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_sciencereading_book_dict["file_unified_data"], "sciencereading", primary_id)

        if (title_stripped := (aac_record["metadata"].get("title") or "").strip()) != "":
            aac_sciencereading_book_dict["file_unified_data"]["title_best"] = title_stripped
        if (author_stripped := (aac_record["metadata"].get("author") or "").strip()) != "":
            aac_sciencereading_book_dict["file_unified_data"]["author_best"] = author_stripped
        if (description_stripped := strip_description(aac_record["metadata"].get("abstract") or "")) != "":
            aac_sciencereading_book_dict["file_unified_data"]["stripped_description_best"] = description_stripped

        allthethings.utils.add_isbns_unified(aac_sciencereading_book_dict["file_unified_data"], aac_record["metadata"]["isbn"].split(","))

        potential_year = re.search(r"(\d\d\d\d)", aac_record["metadata"]["publication_date"])
        if (potential_year is not None) and allthethings.utils.validate_year(potential_year[0]):
            aac_sciencereading_book_dict["file_unified_data"]["year_best"] = potential_year[0]

        aac_sciencereading_book_dict["file_unified_data"]["edition_varia_best"] = ", ".join(
            [
                s
                for s in dict.fromkeys(
                    [
                        aac_record["metadata"]["version"],
                        aac_record["metadata"]["series"],
                        aac_record["metadata"]["publication_date"],
                    ]
                )
                if s
            ]
        )

        allthethings.utils.add_classification_unified(aac_sciencereading_book_dict["file_unified_data"], "clc", aac_record["metadata"]["clc"])
        allthethings.utils.add_classification_unified(aac_sciencereading_book_dict["file_unified_data"], "sciencereading_category", aac_record["metadata"]["discipline_classification"])

        aac_sciencereading_book_dict["file_unified_data"]["language_codes"] = ["zh"]
        aac_sciencereading_book_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"

        aac_sciencereading_book_dicts.append(aac_sciencereading_book_dict)
    return aac_sciencereading_book_dicts


def get_aac_shukui_book_dicts(session: Session, key: str, values: list[str]) -> list[AacShukuiBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "shukui_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__shukui_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_shukui_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_shukui_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "shukui_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_shukui_book_dicts: list[AacShukuiBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_shukui_book_dict: AacShukuiBookDict = {
            "requested_func": "get_aac_shukui_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/shukui/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_shukui_book_dicts/{key}/{primary_id}.json.html",
            "shukui_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_shukui_book_dict["file_unified_data"]["added_date_unified"]["date_shukui_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_shukui_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_shukui_book_dict["file_unified_data"], "shukui", primary_id)

        if (title_stripped := (aac_record["metadata"].get("title") or "").strip()) != "":
            aac_shukui_book_dict["file_unified_data"]["title_best"] = title_stripped
        if (author_stripped := (aac_record["metadata"].get("author") or "").strip()) != "":
            aac_shukui_book_dict["file_unified_data"]["author_best"] = author_stripped
        if (publisher_stripped := (aac_record["metadata"].get("publisher") or "").strip()) != "":
            aac_shukui_book_dict["file_unified_data"]["publisher_best"] = publisher_stripped
        if (filesize_stripped := (aac_record["metadata"].get("file_size") or "").strip()) != "":
            aac_shukui_book_dict["file_unified_data"]["filesize_best"] = int(filesize_stripped)

        # Never set.
        # potential_year = re.search(r"(\d\d\d\d)", aac_record['metadata']["year"])
        # if (potential_year is not None) and allthethings.utils.validate_year(potential_year[0]):
        #     aac_shukui_book_dict['file_unified_data']['year_best'] = potential_year[0]

        allthethings.utils.add_isbns_unified(aac_shukui_book_dict["file_unified_data"], str(aac_record["metadata"]["isbn"] or "").split(","))
        allthethings.utils.add_identifier_unified(aac_shukui_book_dict["file_unified_data"], "md5", aac_record["metadata"]["md5"])
        allthethings.utils.add_identifier_unified(aac_shukui_book_dict["file_unified_data"], "shukui_acc", aac_record["metadata"]["id"])

        aac_shukui_book_dict["file_unified_data"]["language_codes"] = ["zh"]
        aac_shukui_book_dict["file_unified_data"]["content_type_best"] = "book_unknown"

        aac_shukui_book_dicts.append(aac_shukui_book_dict)
    return aac_shukui_book_dicts


def get_aac_sklib_book_dicts(session: Session, key: str, values: list[str]) -> list[AacSklibBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "sklib_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__sklib_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_sklib_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_sklib_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "sklib_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_sklib_book_dicts: list[AacSklibBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_sklib_book_dict: AacSklibBookDict = {
            "requested_func": "get_aac_sklib_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/sklib/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_sklib_book_dicts/{key}/{primary_id}.json.html",
            "sklib_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_sklib_book_dict["file_unified_data"]["added_date_unified"]["date_sklib_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_sklib_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_sklib_book_dict["file_unified_data"], "sklib", primary_id)

        if (title_stripped := (aac_record["metadata"].get("title") or "").strip()) != "":
            aac_sklib_book_dict["file_unified_data"]["title_best"] = title_stripped
        if (search_title_stripped := (aac_record["metadata"].get("searchTitle") or "").strip()) != "":
            aac_sklib_book_dict["file_unified_data"]["title_additional"].append(search_title_stripped)
        if (en_title_stripped := (aac_record["metadata"].get("enTitle") or "").strip()) != "":
            aac_sklib_book_dict["file_unified_data"]["title_additional"].append(en_title_stripped)
        if (author_stripped := (aac_record["metadata"].get("authorInfo") or "").strip()) != "":
            aac_sklib_book_dict["file_unified_data"]["author_best"] = author_stripped.replace(";", "; ")
        if len(publisher_list := (aac_record["metadata"].get("publisher") or [])) > 0:
            aac_sklib_book_dict["file_unified_data"]["publisher_best"] = "; ".join(publisher_list)
        if (description_stripped := strip_description(aac_record["metadata"].get("summary") or "")) != "":
            aac_sklib_book_dict["file_unified_data"]["stripped_description_best"] = description_stripped
        if (awards_stripped := (aac_record["metadata"].get("awards") or "").strip()) != "":
            aac_sklib_book_dict["file_unified_data"]["comments_multiple"].append(f"Awards: {awards_stripped}")

        potential_year = re.search(r"(\d\d\d\d)", aac_record["metadata"]["publishDate"])
        if (potential_year is not None) and allthethings.utils.validate_year(potential_year[0]):
            aac_sklib_book_dict["file_unified_data"]["year_best"] = potential_year[0]

        allthethings.utils.add_isbns_unified(aac_sklib_book_dict["file_unified_data"], str(aac_record["metadata"]["ISBN"] or "").split(","))

        for keyword in (aac_record["metadata"].get("keyWords") or "").split(";"):
            allthethings.utils.add_classification_unified(aac_sklib_book_dict["file_unified_data"], "sklib_keyword", keyword.strip())

        aac_sklib_book_dict["file_unified_data"]["language_codes"] = ["zh"]
        aac_sklib_book_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"

        # `indexType` is always "Book"

        aac_sklib_book_dicts.append(aac_sklib_book_dict)
    return aac_sklib_book_dicts


def get_aac_twlibrary_book_dicts(session: Session, key: str, values: list[str]) -> list[AacTwlibraryBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "twlibrary_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__twlibrary_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_twlibrary_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_twlibrary_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "twlibrary_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_twlibrary_book_dicts: list[AacTwlibraryBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_twlibrary_book_dict: AacTwlibraryBookDict = {
            "requested_func": "get_aac_twlibrary_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/twlibrary/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_twlibrary_book_dicts/{key}/{primary_id}.json.html",
            "twlibrary_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        metadata_json = orjson.loads(aac_record["metadata"]["metadata"])

        aac_twlibrary_book_dict["file_unified_data"]["added_date_unified"]["date_twlibrary_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_twlibrary_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_twlibrary_book_dict["file_unified_data"], "twlibrary", primary_id)

        if (title_stripped := (aac_record["metadata"].get("title") or "").strip()) != "":
            aac_twlibrary_book_dict["file_unified_data"]["title_best"] = title_stripped
        if (pinyin_title_stripped := (metadata_json.get("拼音題名") or "").strip()) != "":  # Pinyin Title
            aac_twlibrary_book_dict["file_unified_data"]["title_additional"].append(pinyin_title_stripped)
        if (other_titles_stripped := (metadata_json.get("其它題名") or "").strip()) != "":  # Other Titles
            aac_twlibrary_book_dict["file_unified_data"]["title_additional"].append(other_titles_stripped)
        if (author_stripped := (aac_record["metadata"].get("author") or "").strip()) != "":
            aac_twlibrary_book_dict["file_unified_data"]["author_best"] = author_stripped
        if (meta_author_stripped := (metadata_json.get("作者姓名") or "").strip()) != "":  # Author
            aac_twlibrary_book_dict["file_unified_data"]["author_additional"].append(meta_author_stripped)
        if (meta_author2_stripped := (metadata_json.get("序跋者") or "").strip()) != "":  # Authors
            aac_twlibrary_book_dict["file_unified_data"]["author_additional"].append(meta_author2_stripped)
        if (meta_author3_stripped := (metadata_json.get("序跋") or "").strip()) != "":  # Authors
            aac_twlibrary_book_dict["file_unified_data"]["author_additional"].append(meta_author3_stripped)
        if (meta_co_creator_stripped := (metadata_json.get("共同創作者姓名") or "").strip()) != "":  # Co-creator
            aac_twlibrary_book_dict["file_unified_data"]["author_additional"].append(meta_co_creator_stripped)
        if (description_stripped := strip_description(metadata_json.get("題跋釋文") or "")) != "":  # Colophon
            aac_twlibrary_book_dict["file_unified_data"]["stripped_description_best"] = description_stripped

        potential_year = re.search(r"(\d\d\d\d)", aac_record["metadata"]["year"] or "")
        if (potential_year is not None) and allthethings.utils.validate_year(potential_year[0]):
            aac_twlibrary_book_dict["file_unified_data"]["year_best"] = potential_year[0]

        aac_twlibrary_book_dict["file_unified_data"]["edition_varia_best"] = ", ".join(
            [
                s
                for s in dict.fromkeys(
                    [
                        aac_record["metadata"]["version"] or "",
                        metadata_json.get("卷數") or "",  # Number of Volumes
                        metadata_json.get("數量") or "",  # Quantity
                        metadata_json.get("出版地") or "",  # Place of Publication
                        metadata_json.get("出版年(中曆)") or "",  # Publication Year (Chinese Calendar)
                        aac_record["metadata"]["year"] or "",
                    ]
                )
                if s
            ]
        )

        allthethings.utils.add_identifier_unified(aac_twlibrary_book_dict["file_unified_data"], "twlib_mlid", aac_record["metadata"]["mlid"])
        allthethings.utils.add_identifier_unified(aac_twlibrary_book_dict["file_unified_data"], "twlib_book_id", aac_record["metadata"]["book_id"])
        if aac_record["metadata"]["index_id"] is not None:
            allthethings.utils.add_identifier_unified(aac_twlibrary_book_dict["file_unified_data"], "twlib_index_id", aac_record["metadata"]["index_id"])
        allthethings.utils.add_classification_unified(aac_twlibrary_book_dict["file_unified_data"], "twlib_class", metadata_json.get("四部類目") or "")  # Classification

        if (filename_stripped := (aac_record["metadata"].get("filename") or "").strip()) != "":
            allthethings.utils.add_identifier_unified(aac_twlibrary_book_dict["file_unified_data"], "filepath", allthethings.utils.prefix_filepath("twlibrary", filename_stripped))
            aac_twlibrary_book_dict["file_unified_data"]["extension_best"] = filename_stripped.rsplit(".", 1)[-1].lower()

        aac_twlibrary_book_dict["file_unified_data"]["language_codes"] = ["zh-Hant"]
        aac_twlibrary_book_dict["file_unified_data"]["content_type_best"] = "book_unknown"

        aac_twlibrary_book_dict["file_unified_data"]["comments_multiple"] += [
            s
            for s in dict.fromkeys(
                [
                    f"現藏者 (Current Holder): {aac_record['metadata']['現藏者']}" if "現藏者" in aac_record["metadata"] else "",
                    f"收藏印記 (Collector’s Marks): {aac_record['metadata']['收藏印記']}" if "收藏印記" in aac_record["metadata"] else "",
                    f"版本行款 (Print Layout): {aac_record['metadata']['版本行款']}" if "版本行款" in aac_record["metadata"] else "",
                    f"高廣 (Height): {aac_record['metadata']['高廣']}" if "高廣" in aac_record["metadata"] else "",
                    f"現藏者國家 (Current Holder’s Country): {aac_record['metadata']['現藏者國家']}" if "現藏者國家" in aac_record["metadata"] else "",
                    f"附註項 (Notes): {aac_record['metadata']['附註項']}" if "附註項" in aac_record["metadata"] else "",
                    f"刻工 (Engraver): {aac_record['metadata']['刻工']}" if "刻工" in aac_record["metadata"] else "",
                    f"開放頁數 (Open Pages): {aac_record['metadata']['開放頁數']}" if "開放頁數" in aac_record["metadata"] else "",
                    f"來源 (Source): {aac_record['metadata']['來源']}" if "來源" in aac_record["metadata"] else "",
                ]
            )
            if s
        ]

        # From README.md:
        # * db_id: Primary key in `guji.dbx`
        # * mlid: Original book id (原序号)
        # * file_id: Number prefix in filename
        # * title: Book title
        # * author: Book author
        # * version: Book version
        # * location: Current physical location (現藏者)
        # * book_id: Library book id (書號)
        # * index_id: Library book index id (索書號)
        # * year: Publish year
        # * cover: Cover image file
        # * tid2: Unknown, not needed, in `guji.dbx`
        # * orig_filename: Filename in `【新】台湾特藏目录.xlsx`
        # * filename: Filename of the actual file
        # * pages: Page number, or image number
        # * metadata: Parsed detail metadata
        # All metadata keys:
        # * 正題名 (Title): 17351 -- same as `title`
        # * 拼音題名 (Pinyin Title): 14781
        # * 作者姓名 (Author): 15570 -- slightly different than `author`
        # * 四部類目 (Classification): 12127
        # * 版本 (Edition): 16654 -- same as `version`
        # * 卷數 (Number of Volumes): 13156
        # * 裝訂 (Binding): 12617
        # * 數量 (Quantity): 16219
        # * 書號 (Book ID): 17351 -- same as `book_id`
        # * 索書號 (Call Number): 15933 -- same as `index_id`
        # * 現藏者 (Current Holder): 17351 -- same as `location`
        # * 序跋者 (Authors): 6408
        # * 序跋 (Authors): 6298
        # * 收藏印記 (Collector's Marks): 7792
        # * 版本行款 (Print Layout): 10508
        # * 出版地 (Place of Publication): 5569
        # * 出版年(中曆) (Publication Year (Chinese Calendar)): 10073
        # * 出版年(西曆) (Publication Year (Western Calendar)): 10673 -- same as `year`
        # * 高廣 (Height): 9833
        # * 其它題名 (Other Titles): 3083
        # * 現藏者國家 (Current Holder's Country): 3288
        # * 附註項 (Notes): 5408
        # * 刻工 (Engraver): 1540
        # * 共同創作者姓名 (Co-creator): 2969
        # * 題跋釋文 (Colophon): 1048
        # * 開放頁數 (Open Pages): 20
        # * 來源 (Source): 1

        aac_twlibrary_book_dicts.append(aac_twlibrary_book_dict)
    return aac_twlibrary_book_dicts


def get_aac_wanfang_book_dicts(session: Session, key: str, values: list[str]) -> list[AacWanfangBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "wanfang_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__wanfang_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_wanfang_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_wanfang_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "wanfang_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_wanfang_book_dicts: list[AacWanfangBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_wanfang_book_dict: AacWanfangBookDict = {
            "requested_func": "get_aac_wanfang_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/wanfang/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_wanfang_book_dicts/{key}/{primary_id}.json.html",
            "wanfang_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_wanfang_book_dict["file_unified_data"]["added_date_unified"]["date_wanfang_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_wanfang_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_wanfang_book_dict["file_unified_data"], "wanfang", primary_id)

        if (title1_stripped := (aac_record["metadata"].get("title1") or "").strip()) != "":
            aac_wanfang_book_dict["file_unified_data"]["title_best"] = title1_stripped
        if (title2_stripped := (aac_record["metadata"].get("title2") or "").strip()) != "":
            aac_wanfang_book_dict["file_unified_data"]["title_additional"].append(title2_stripped)
        aac_wanfang_book_dict["file_unified_data"]["author_best"] = ", ".join(
            [
                s
                for s in dict.fromkeys(
                    [
                        aac_record["metadata"]["compiling_staff"] or "",
                        aac_record["metadata"]["compilation_unit"] or "",
                    ]
                )
                if s
            ]
        )
        if (description_stripped := strip_description(aac_record["metadata"].get("intro") or "")) != "":
            aac_wanfang_book_dict["file_unified_data"]["stripped_description_best"] = description_stripped

        potential_year = re.search(r"(\d\d\d\d)", aac_record["metadata"]["publication_date"] or "")
        if (potential_year is not None) and allthethings.utils.validate_year(potential_year[0]):
            aac_wanfang_book_dict["file_unified_data"]["year_best"] = potential_year[0]

        aac_wanfang_book_dict["file_unified_data"]["edition_varia_best"] = ", ".join(
            [
                s
                for s in dict.fromkeys(
                    [
                        aac_record["metadata"]["content_time_limit"] or "",
                        aac_record["metadata"]["publishing_unit"] or "",
                        aac_record["metadata"]["province"] or "",
                        aac_record["metadata"]["publication_date"] or "",
                    ]
                )
                if s
            ]
        )

        allthethings.utils.add_isbns_unified(aac_wanfang_book_dict["file_unified_data"], str(aac_record["metadata"]["isbn"] or "").split(","))

        if (title1_stripped := (aac_record["metadata"].get("title1") or "").strip()) != "":
            allthethings.utils.add_identifier_unified(aac_wanfang_book_dict["file_unified_data"], "filepath", allthethings.utils.prefix_filepath("wanfang", title1_stripped + ".pdf"))
            aac_wanfang_book_dict["file_unified_data"]["extension_best"] = "pdf"

        aac_wanfang_book_dict["file_unified_data"]["language_codes"] = ["zh"]
        aac_wanfang_book_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"

        aac_wanfang_book_dicts.append(aac_wanfang_book_dict)
    return aac_wanfang_book_dicts


def get_aac_zjjd_book_dicts(session: Session, key: str, values: list[str]) -> list[AacZjjdBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "zjjd_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__zjjd_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_zjjd_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_zjjd_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "zjjd_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_zjjd_book_dicts: list[AacZjjdBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_zjjd_book_dict: AacZjjdBookDict = {
            "requested_func": "get_aac_zjjd_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/zjjd/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_zjjd_book_dicts/{key}/{primary_id}.json.html",
            "zjjd_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_zjjd_book_dict["file_unified_data"]["added_date_unified"]["date_zjjd_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_zjjd_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_zjjd_book_dict["file_unified_data"], "zjjd", primary_id)

        if (title_stripped := (aac_record["metadata"].get("title") or "").strip()) != "":
            aac_zjjd_book_dict["file_unified_data"]["title_best"] = title_stripped
        if (author_stripped := (aac_record["metadata"].get("author") or "").strip()) != "":
            aac_zjjd_book_dict["file_unified_data"]["author_best"] = author_stripped
        if (publisher_stripped := (aac_record["metadata"].get("publisherName") or "").strip()) != "":
            aac_zjjd_book_dict["file_unified_data"]["publisher_best"] = publisher_stripped
        if (description_stripped := strip_description(aac_record["metadata"].get("description") or "")) != "":
            aac_zjjd_book_dict["file_unified_data"]["stripped_description_best"] = description_stripped

        potential_year = re.search(r"(\d\d\d\d)", aac_record["metadata"]["publishDate"] or "")
        if (potential_year is not None) and allthethings.utils.validate_year(potential_year[0]):
            aac_zjjd_book_dict["file_unified_data"]["year_best"] = potential_year[0]

        allthethings.utils.add_isbns_unified(aac_zjjd_book_dict["file_unified_data"], str(aac_record["metadata"]["isbn"] or "").split(","))

        if (pdfUrl_stripped := (aac_record["metadata"].get("pdfUrl") or "").strip()) != "":
            allthethings.utils.add_identifier_unified(aac_zjjd_book_dict["file_unified_data"], "filepath", allthethings.utils.prefix_filepath("zjjd", pdfUrl_stripped.rsplit("/", 1)[-1]))
            aac_zjjd_book_dict["file_unified_data"]["extension_additional"].append("pdf")
        if (epubUrl_stripped := (aac_record["metadata"].get("epubUrl") or "").strip()) != "":
            allthethings.utils.add_identifier_unified(aac_zjjd_book_dict["file_unified_data"], "filepath", allthethings.utils.prefix_filepath("zjjd", epubUrl_stripped.rsplit("/", 1)[-1]))
            aac_zjjd_book_dict["file_unified_data"]["extension_additional"].append("epub")
        if (probationPdfUrl_stripped := (aac_record["metadata"].get("probationPdfUrl") or "").strip()) != "":
            allthethings.utils.add_identifier_unified(aac_zjjd_book_dict["file_unified_data"], "filepath", allthethings.utils.prefix_filepath("zjjd", probationPdfUrl_stripped.rsplit("/", 1)[-1]))
            aac_zjjd_book_dict["file_unified_data"]["extension_additional"].append("pdf")
        if (probationEpubUrl_stripped := (aac_record["metadata"].get("probationEpubUrl") or "").strip()) != "":
            allthethings.utils.add_identifier_unified(aac_zjjd_book_dict["file_unified_data"], "filepath", allthethings.utils.prefix_filepath("zjjd", probationEpubUrl_stripped.rsplit("/", 1)[-1]))
            aac_zjjd_book_dict["file_unified_data"]["extension_additional"].append("epub")
        aac_zjjd_book_dict["file_unified_data"]["extension_best"] = next(iter(aac_zjjd_book_dict["file_unified_data"]["extension_additional"]), "")

        aac_zjjd_book_dict["file_unified_data"]["language_codes"] = ["zh"]
        aac_zjjd_book_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"

        aac_zjjd_book_dicts.append(aac_zjjd_book_dict)
    return aac_zjjd_book_dicts


def get_aac_motw_book_dicts(session: Session, key: str, values: list[str]) -> list[AacMotwBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "motw_id":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__motw_records WHERE primary_id IN %(values)s GROUP BY primary_id", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_motw_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_motw_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "motw_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_motw_book_dicts: list[AacMotwBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_motw_book_dict: AacMotwBookDict = {
            "requested_func": "get_aac_motw_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/motw/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_motw_book_dicts/{key}/{primary_id}.json.html",
            "motw_id": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_motw_book_dict["file_unified_data"]["added_date_unified"]["date_motw_meta_scrape"] = "2025-02-18"

        allthethings.utils.add_identifier_unified(aac_motw_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_motw_book_dict["file_unified_data"], "motw", primary_id)

        if (title_stripped := (aac_record["metadata"].get("title") or "").strip()) != "":
            aac_motw_book_dict["file_unified_data"]["title_best"] = title_stripped
        if len(authors := (aac_record["metadata"].get("authors") or [])) > 0:
            aac_motw_book_dict["file_unified_data"]["author_best"] = "; ".join([author.strip() for author in authors if author.strip() != ""])
        if (publisher_stripped := (aac_record["metadata"].get("publisher") or "").strip()) != "":
            aac_motw_book_dict["file_unified_data"]["publisher_best"] = publisher_stripped
        if (pubdate_stripped := (aac_record["metadata"].get("pubdate") or "").strip()) != "":
            aac_motw_book_dict["file_unified_data"]["year_best"] = pubdate_stripped.split("-", 1)[0]
        if (description_stripped := strip_description(aac_record["metadata"].get("description") or "")) != "":
            aac_motw_book_dict["file_unified_data"]["stripped_description_best"] = description_stripped

        if (series_stripped := (aac_record["metadata"].get("series") or "").strip()) != "":
            aac_motw_book_dict["file_unified_data"]["edition_varia_best"] = ", ".join(
                [
                    s
                    for s in dict.fromkeys(
                        [
                            series_stripped,
                            aac_motw_book_dict["file_unified_data"]["year_best"],
                        ]
                    )
                    if s
                ]
            )

        for format_dict in aac_record["metadata"].get("formats") or []:
            allthethings.utils.add_identifier_unified(aac_motw_book_dict["file_unified_data"], "filepath", allthethings.utils.prefix_filepath("motw", format_dict["url"].strip().rsplit("/", 1)[-1]))

        for identifier in aac_record["metadata"].get("identifiers") or []:
            # identifier schemes with >1000 occurrences:
            #   1553 "barnesnoble"
            #   3298 "goodreads"
            #   4028 "mobi-asin"
            #   4838 "loc_lccn"
            #  11843 "oclc"
            #  68839 "isni"
            #  77875 "google"
            #  78251 "lccn"
            #  79156 "lc_authority_name" -- TODO
            #  81548 "viaf_author_id" -- TODO
            #  82362 "amazon"
            #  83393 "oclc-owi" -- TODO
            # 138771 "isbn"
            if "isbn" in identifier["scheme"]:
                allthethings.utils.add_isbns_unified(aac_motw_book_dict["file_unified_data"], [identifier["code"]])
            elif identifier["scheme"] in ["goodreads"]:
                allthethings.utils.add_identifier_unified(aac_motw_book_dict["file_unified_data"], "goodreads", identifier["code"])
            elif identifier["scheme"] in ["mobi-asin", "amazon", "asin", "oasin"]:
                allthethings.utils.add_identifier_unified(aac_motw_book_dict["file_unified_data"], "asin", identifier["code"])
            elif identifier["scheme"] in ["oclc"]:
                allthethings.utils.add_identifier_unified(aac_motw_book_dict["file_unified_data"], "oclc", identifier["code"])
            elif identifier["scheme"] in ["google"]:
                allthethings.utils.add_identifier_unified(aac_motw_book_dict["file_unified_data"], "gbooks", identifier["code"])
            elif identifier["scheme"] in ["lccn"]:
                allthethings.utils.add_identifier_unified(aac_motw_book_dict["file_unified_data"], "lccn", identifier["code"])

        if (librarian_stripped := (aac_record["metadata"].get("librarian") or "").strip()) != "":
            aac_motw_book_dict["file_unified_data"]["comments_multiple"].append(f"Memory of the World Librarian: {librarian_stripped}")

        aac_motw_book_dict["file_unified_data"]["language_codes"] = combine_bcp47_lang_codes([get_bcp47_lang_codes(lang) for lang in aac_record["metadata"]["languages"]])

        # TODO: tags?

        aac_motw_book_dicts.append(aac_motw_book_dict)
    return aac_motw_book_dicts


# "I used multi-threading to crawl metadata from the Chaoxing Discovery System—China's largest closed-source metadata platform, which contains approximately over one billion metadata entries and literature records. The Chaoxing Discovery System covers 17 types of literature, and I crawled the following fields:
#            "类型": source_type,
#                     "zhizhen_title_url": obj.get("zhizhen_title_url", ""),
#                     "proc_dxid": obj.get("proc_dxid", ""),
#                     "proc_doi_id": obj.get("proc_doi_id", ""),
#                     "proc_source_name_id": obj.get("proc_source_name_id", ""),
#                     "basic_link_url": obj.get("basic_link_url", ""),
#                     "basic_cover_url": obj.get("basic_cover_url", ""),
#                     "proc_ssid": obj.get("proc_ssid", ""),
#                     "proc_class_id": obj.get("proc_class_id", ""),
#
#
#                 if source_type == "期刊":
#                     record.update({
#                         "标题": clean_text(obj.get("basic_title")),
#                         "作者及作者单位": clean_text(obj.get("basic_creator")),
#                         "英文作者": clean_text(obj.get("basic_enauthor", "")),
#                         "期刊名": clean_text(obj.get("basic_sourcename", "")),
#                         "英文期刊名": clean_text(obj.get("basic_ensource_name", "")),
#                         "年份": obj.get("basic_date", ""),
#                         "卷号": clean_text(obj.get("basic_source_vo", "")),
#                         "期号": clean_text(obj.get("basic_source_no", "")),
#                         "页码": f"P{clean_text(obj.get('basic_page', ''))}" if obj.get("basic_page") else "",
#                         "ISSN": clean_text(obj.get("basic_identifier_1", "")),
#                         "关键词": clean_text(obj.get("basic_keyword")),
#                         "外文关键词": clean_text(obj.get("basic_enkeyword", "")),
#                         "分类号": clean_text(obj.get("basic_category_no", "")),
#                         "本科生分类": clean_text(obj.get("proc_subject_id", "")),
#                         "研究生分类": clean_text(obj.get("proc_gsubject_id", "")),
#                         "摘要": clean_text(obj.get("basic_description")),
#                         "外文摘要": clean_text(obj.get("basic_endescription", "")),
#                         "基金": clean_text(obj.get("special_complex_1", "")),
#                         "重要收录": get_important_inclusions(clean_text(obj.get("icons_new", ""))),
#                         "分类编号": clean_text(obj.get("proc_class_id", "")),
#                         "语言": clean_text(obj.get("basic_language", "")),
#                         "出版商": clean_text(obj.get("basic_publisher", "")),
#                         "发表日期": clean_text(obj.get("date_public", "")),
#                         "覆盖学科": clean_text(obj.get("basic_coverage_subject", ""))
#                     })
#                 elif source_type == "图书":
#                     record.update({
#                         "标题": clean_text(obj.get("basic_title")),
#                         "丛书名": clean_text(obj.get("basic_sourcename", "")),
#                         "出版日期": clean_text(obj.get("basic_date_time", "")),
#                         "出版社": clean_text(obj.get("basic_publisher", "")),
#                         "页码": clean_text(obj.get("basic_page", "")),
#                         "ISBN": clean_text(obj.get("basic_identifier_1", "")),
#                         "主题词": clean_text(obj.get("basic_keyword")),
#                         "中图分类号": clean_text(obj.get("basic_category_no", "")),
#                         "本科生分类": clean_text(obj.get("proc_subject_id", "")),
#                         "研究生分类": clean_text(obj.get("proc_gsubject_id", "")),
#                         "摘要": clean_text(obj.get("basic_description")),
#                         "开本": clean_text(obj.get("special_complex_2", "")),
#                         "价格": clean_text(obj.get("special_complex_3", ""))
#                     })
#                 elif source_type == "报纸":
#                     record.update({
#                         "标题": clean_text(obj.get("basic_title")),
#                         "作者": clean_text(obj.get("basic_creator")),
#                         "副篇名": clean_text(obj.get("special_subtitle")),
#                         "报纸名称": clean_text(obj.get("basic_sourcename", "")),
#                         "出版日期": clean_text(obj.get("basic_date_time", "")),
#                         "版次": clean_text(obj.get("basic_source_no", "")),
#                         "关键词": clean_text(obj.get("basic_keyword"))
#                     })
#                 elif source_type == "学位论文":
#                     record.update({
#                         "标题": clean_text(obj.get("basic_title")),
#                         "作者": clean_text(obj.get("basic_creator")),
#                         "学位名称": clean_text(obj.get("basic_sourcename", "")),
#                         "学位年度": clean_text(obj.get("basic_date_time", "")),
#                         "学位授予单位": clean_text(obj.get("basic_publisher", "")),
#                         "导师姓名": clean_text(obj.get("basic_contributor", "")),
#                         "关键词": clean_text(obj.get("basic_keyword")),
#                         "分类号": clean_text(obj.get("basic_category_no", "")),
#                         "本科生分类": clean_text(obj.get("proc_subject_id", "")),
#                         "研究生分类": clean_text(obj.get("proc_gsubject_id", "")),
#                         "摘要": clean_text(obj.get("basic_description"))
#                     })
#                 elif source_type == "会议论文":
#                     record.update({
#                         "标题": clean_text(obj.get("basic_title")),
#                         "作者及作者单位": clean_text(obj.get("basic_creator")),
#                         "会议名称": clean_text(obj.get("basic_sourcename", "")),
#                         "召开年": clean_text(obj.get("basic_date_time", "")),
#                         "会议录": clean_text(obj.get("basic_source_no", "")),
#                         "关键词": clean_text(obj.get("basic_keyword")),
#                         "分类号": clean_text(obj.get("basic_category_no", "")),
#                         "研究生分类": clean_text(obj.get("proc_gsubject_id", "")),
#                         "摘要": clean_text(obj.get("basic_description")),
#                         "special_organization": clean_text(obj.get("special_organization", "")),
#                         "会议地点1": clean_text(obj.get("special_complex_1", "")),
#                         "会议地点2": clean_text(obj.get("special_complex_2", ""))
#                     })
#                 elif source_type == "标准":
#                     record.update({
#                         "标题": clean_text(obj.get("basic_title")),
#                         "英文题名": clean_text(obj.get("basic_parallel_title", "")),
#                         "起草单位": clean_text(obj.get("basic_contact", "")),
#                         "发布日期": clean_text(obj.get("basic_date_time", "")),
#                         "实施日期": clean_text(obj.get("date_public", "")),
#                         "标准号": clean_text(obj.get("basic_identifier_1", "")),
#                         "标准类型": clean_text(obj.get("basic_coverage_subject", "")),
#                         "标准状态": clean_text(obj.get("special_execution_scope", "")),
#                         "标准简介": clean_text(obj.get("basic_description")),
#                         "标准详细说明": clean_text(obj.get("special_complex_3", ""))
#                     })
#                 elif source_type == "专利":
#                     record.update({
#                         "标题": clean_text(obj.get("basic_title")),
#                         "发明人": clean_text(obj.get("basic_creator")),
#                         "申请日期": clean_text(obj.get("basic_date_time", "")),
#                         "公开日期": clean_text(obj.get("date_public", "")),
#                         "分类号": clean_text(obj.get("proc_ipc_id", "")),
#                         "申请号": clean_text(obj.get("basic_identifier_1", "")),
#                         "申请人": clean_text(obj.get("basic_contributor", "")),
#                         "公开号": clean_text(obj.get("basic_identifier_2", "")),
#                         "专利类型": clean_text(obj.get("patent_type", "")),
#                         "国省代码": clean_text(obj.get("special_organization", "")),
#                         "摘要": clean_text(obj.get("basic_description")),
#                         "地址": clean_text(obj.get("basic_contact", ""))
#                     })
#                 elif source_type == "音视频":
#                     record.update({
#                         "标题": clean_text(obj.get("basic_title")),
#                         "作者及主讲人单位": clean_text(obj.get("basic_creator")),
#                         "分类号": clean_text(obj.get("basic_category_no", "")),
#                         "系列名称": clean_text(obj.get("basic_sourcename", "")),
#                         "关键词": clean_text(obj.get("basic_keyword")),
#                         "摘要": clean_text(obj.get("basic_description")),
#                         "发布日期": clean_text(obj.get("basic_date", ""))
#                     })
#                 elif source_type == "科技成果":
#                     record.update({
#                         "标题": clean_text(obj.get("basic_title")),
#                         "完成人及完成单位": clean_text(obj.get("basic_creator")),
#                         "公布年份": clean_text(obj.get("basic_date_time", "")),
#                         "项目年度编号": clean_text(obj.get("basic_identifier_1", "")),
#                         "关键词": clean_text(obj.get("basic_keyword")),
#                         "成果简介": clean_text(obj.get("basic_description"))
#                     })
#                 elif source_type == "报告":
#                     record.update({
#                         "标题": clean_text(obj.get("basic_title")),
#                         "作者": clean_text(obj.get("basic_creator")),
#                         "日期": clean_text(obj.get("basic_date_time", "")),
#                         "关键词": clean_text(obj.get("basic_keyword")),
#                         "摘要": clean_text(obj.get("basic_description"))
#                     })
#                 elif source_type == "年鉴":
#                     record.update({
#                         "标题": clean_text(obj.get("basic_title")),
#                         "年鉴名称": clean_text(obj.get("basic_sourcename", "")),
#                         "年份": clean_text(obj.get("basic_date_time", "")),
#                         "页码": clean_text(obj.get("basic_page", "")),
#                         "内容提要": clean_text(obj.get("basic_description"))
#                     })
#                 elif source_type == "法律法规":
#                     record.update({
#                         "标题": clean_text(obj.get("basic_title")),
#                         "颁布日期": clean_text(obj.get("basic_date_time", "")),
#                         "实施日期": clean_text(obj.get("date_public", "")),
#                         "颁布单位": clean_text(obj.get("special_organization_2", "")),
#                         "效力范围": clean_text(obj.get("special_complex_2", "")) or "地方工作文件",
#                         "文号": clean_text(obj.get("basic_identifier_1", "")),
#                         "时效性": clean_text(obj.get("special_execution_scope", ""))
#                     })
#                 elif source_type == "案例":
#                     record.update({
#                         "标题": clean_text(obj.get("basic_title")),
#                         "文号": clean_text(obj.get("basic_identifier_1", "")),
#                         "案由": clean_text(obj.get("special_complex_2", "")),
#                         "审理法院": clean_text(obj.get("special_organization", "")),
#                         "审判程序": clean_text(obj.get("special_execution_scope", "")) or "一审"
#                     })
#                 elif source_type == "信息资讯":
#                     record.update({
#                         "标题": clean_text(obj.get("basic_title")),
#                         "作者": clean_text(obj.get("basic_creator")),
#                         "日期": clean_text(obj.get("basic_date_time", "")),
#                         "关键词": clean_text(obj.get("basic_keyword")),
#                         "摘要": clean_text(obj.get("basic_description"))
#                     })
#                 elif source_type == "特色库":
#                     record.update({
#                         "标题": clean_text(obj.get("basic_title")),
#                         "作者": clean_text(obj.get("basic_creator")),
#                         "日期": clean_text(obj.get("basic_date_time", "")),
#                     })
#                 elif source_type == "图片":
#                     record.update({
#                         "标题": clean_text(obj.get("basic_title")),
#                         "当前页码": f"第{clean_text(obj.get('basic_page', ''))}页" if obj.get("basic_page") else "",
#                         "图书来源": clean_text(obj.get("basic_sourcename", "")),
#                         "关键词": clean_text(obj.get("basic_keyword")),
#                         "所属学科": clean_text(obj.get("basic_coverage_subject", "")),
#                         "图片上下文": clean_text(obj.get("basic_description")),
#                         "special_organization": clean_text(obj.get("special_organization", "")),
#                         "basic_category_no": clean_text(obj.get("basic_category_no", ""))
#                     })
#                 elif source_type == "政府信息":
#                     record.update({
#                         "标题": clean_text(obj.get("basic_title")),
#                         "发布机构": clean_text(obj.get("basic_creator")),
#                         "发布日期": clean_text(obj.get("basic_date_time", "")),
#                         "关键词": clean_text(obj.get("basic_keyword"))
#                     })
# For data processing, the fields of Chinese Library Classification (CLC) Number, Undergraduate Classification, and Postgraduate Classification require further field mapping later. Examples of the mapping requirements are as follows:
#
# Undergraduate Classification: Convert "080910" to "080910 (Engineering -> Computer Science -> Data Science and Big Data Technology)".
# Postgraduate Classification: Convert "081002" to "081002 (Engineering -> Information and Communication Engineering -> Signal and Information Processing)".
# Chinese Library Classification (CLC) Number: Convert "B031" to "B031 (Philosophy, Religion -> Philosophical Theory -> Historical Materialism (Materialist Conception of History) -> Social Material Living Conditions)".
#
# In fact, you do not need to perform this processing now. My plan is to write every 15 million metadata entries into one JSON Lines (JSONL) file.
# These represent the **vast majority of the metadata**. There is still a portion of metadata (including **abstracts and foreign language abstracts**) as well as **national collection record metadata** that I have not yet crawled.
# This remaining portion of metadata needs to be **merged with the aforementioned metadata** during the subsequent crawling process.
# 下面我用中文阐述一下：
# "zhizhen_title_url": obj.get("zhizhen_title_url", ""),
#                     "proc_dxid": obj.get("proc_dxid", ""),
#                     "proc_doi_id": obj.get("proc_doi_id", ""),
#                     "proc_source_name_id": obj.get("proc_source_name_id", ""),
#                     "basic_link_url": obj.get("basic_link_url", ""),
#                     "basic_cover_url": obj.get("basic_cover_url", ""),
#                     "proc_ssid": obj.get("proc_ssid", ""),
#                     "proc_class_id": obj.get("proc_class_id", ""),
# 第一行：zhizhen_title_url：超星发现唯一标识数字
#        "proc_dxid": obj.get("proc_dxid", ""),duxiu ID
#        "proc_doi_id": obj.get("proc_doi_id", ""), DOI Number
#        "basic_link_url": obj.get("basic_link_url", ""),这个是读秀的链接（通常需要机构访问权限）
#        "basic_cover_url": obj.get("basic_cover_url", ""),这个是文献封面（cover links）的链接，只要有的我已经全量抓取
#        "proc_ssid": obj.get("proc_ssid", ""),SSID号
#        "proc_class_id": obj.get("proc_class_id", ""),这个是分类号
# 所有的元数据字段将会完成全量抓取。"
ZHIZHEN_SPLIT = re.compile(r";\||；|;|,|，|、| ")


def get_aac_zhizhen_book_dicts(session: Session, key: str, values: list[str]) -> list[AacZhizhenBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "duxiu_dxid":
            cursor.execute("SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__zhizhen_records WHERE primary_id IN %(values)s", {"values": values})
        else:
            raise Exception(f"Unexpected 'key' in get_aac_zhizhen_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_zhizhen_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row in sorted(list(cursor.fetchall()), key=lambda r: r["byte_offset"]):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(row["primary_id"])
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = collections.defaultdict(list)
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "zhizhen_records", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]].append(aac_record)

    aac_zhizhen_book_dicts: list[AacZhizhenBookDict] = []
    for primary_id, aac_records in aac_records_by_primary_id.items():
        aac_records_without_missing_id = [
            aac_record_without_missing_id
            for aac_record_without_missing_id in aac_records
            if "missing_id_" not in aac_record_without_missing_id["metadata"]["title_id"]
            and aac_record_without_missing_id["metadata"]["title_id"]
            != "38502727e7500f2603ffb88ca818350fdaa9edbf02537b071921b0a3ea255101e580949000984f4ba5c7884e7c8082709db63b711a2368ffa98e8d7db5c11a26867c5704c517f129da68ef1448d10ecb"
        ]
        assert len(aac_records_without_missing_id) <= 1, f"Unexpected number of title_ids without missing_id_ for {primary_id=}"
        if len(aac_records_without_missing_id) == 0:
            aac_record = aac_records[0]
        else:
            aac_record = aac_records_without_missing_id[0]

        aac_zhizhen_book_dict: AacZhizhenBookDict = {
            "requested_func": "get_aac_zhizhen_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/duxiu_dxid/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_zhizhen_book_dicts/{key}/{primary_id}.json.html",
            "duxiu_dxid": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_zhizhen_book_dict["file_unified_data"]["added_date_unified"]["date_zhizhen_meta_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_zhizhen_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_zhizhen_book_dict["file_unified_data"], "duxiu_dxid", primary_id)

        # 564197355: "title_id" — "Title ID"
        # 564197355: "proc_dxid" — "Processing DXID" (540457433 unique ones, so we can't use this as primary id.. or do we merge them?)
        # 564197355: "basic_link_url" — "Link URL"
        # 564193714: "类型" — "Type"
        # 564193714: "basic_cover_url" — "Cover URL"
        # 564193589: "标题" — "Title"
        # ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^ (Almost) all
        # 377879592: "proc_source_name_id" — "Processing source name ID"
        # 332855077: "摘要" — "Abstract"
        # 295299368: "年份" — "Year"
        # 291593726: "proc_class_id" — "Processing class ID"
        # 286058722: "本科生分类" — "Undergraduate category"
        # 276604390: "研究生分类" — "Graduate category"
        # 274661822: "页码" — "Page numbers"
        # 272342292: "期刊名" — "Journal name"
        # 266759092: "作者及作者单位" — "Authors and affiliations"
        # 244449187: "ISSN" — "ISSN"
        # 236962433: "期号" — "Issue number"
        # 207210896: "关键词" — "Keywords"
        # 175545122: "卷号" — "Volume number"
        # 150000910: "分类号" — "Classification number"
        # 141386826: "重要收录" — "Major indexing"
        # 116423789: "proc_doi_id" — "Processing DOI ID"
        # 106128502: "出版日期" — "Publication date"
        # 105525403: "proc_ssid" — "Processing SSID"
        # ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^ 100 million
        # 96079397: "报纸名称" — "Newspaper name"
        # 95688904: "版次" — "Edition (page/section)"
        # 71673587: "作者" — "Author(s)"
        # 61759539: "申请号" — "Application number"
        # 61713069: "申请日期" — "Application date"
        # 61683172: "申请人" — "Applicant"
        # 61573759: "发明人" — "Inventor(s)"
        # 57154343: "公开日期" — "Publication date (patent)"
        # 53502831: "公开号" — "Publication number"
        # 46186493: "英文期刊名" — "English journal name"
        # 44716378: "覆盖学科" — "Covered disciplines"
        # 40814564: "发表日期" — "Publication date"
        # ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^ 40 million
        # 26423852: "专利类型" — "Patent type"
        # 26159068: "地址" — "Address"
        # 24030949: "日期" — "Date"
        # 23999098: "基金" — "Funding"
        # 23763464: "国省代码" — "Country/Province code"
        # 20943091: "年鉴名称" — "Yearbook name"
        # 17359245: "学位授予单位" — "Degree-awarding institution"
        # 17263244: "学位年度" — "Degree year"
        # 16862600: "外文摘要" — "Foreign-language abstract"
        # 16515462: "副篇名" — "Subtitle"
        # 15867333: "外文关键词" — "Foreign-language keywords"
        # 15604120: "学位名称" — "Degree name"
        # 15436645: "导师姓名" — "Advisor name"
        # 15334708: "英文作者" — "English author(s)"
        # 14697678: "会议名称" — "Conference name"
        # 14484475: "召开年" — "Year held"
        # 13803953: "发布日期" — "Release date"
        # 13583944: "文号" — "Document number"
        # 13090458: "内容提要" — "Summary"
        # 12155890: "审判程序" — "Trial procedure"
        # 11841863: "审理法院" — "Court"
        # 11758038: "案由" — "Cause of action"
        # ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^ 10 million
        # 9974408: "出版社" — "Publisher"
        # 9683636: "会议地点2" — "Conference location 2"
        # 9644996: "会议地点1" — "Conference location 1"
        # 8900631: "会议录" — "Proceedings"
        # 8872499: "ISBN" — "ISBN"
        # 6589436: "中图分类号" — "Chinese Library Classification (CLC) number"
        # 6556455: "发布机构" — "Issuing organization"
        # 6238746: "价格" — "Price"
        # 5839753: "special_organization" — "Special organization"
        # 4963128: "开本" — "Book format/size"
        # 4934878: "主题词" — "Subject terms"
        # 3254930: "标准号" — "Standard number"
        # 3017542: "项目年度编号" — "Project annual number"
        # 2973620: "完成人及完成单位" — "Contributors and their institutions"
        # 2889722: "作者及主讲人单位" — "Authors' and presenters' institutions"
        # 2791476: "成果简介" — "Achievement summary"
        # 2545159: "实施日期" — "Implementation date"
        # 2322202: "丛书名" — "Series title"
        # 1968155: "分类编号" — "Classification code"
        # 1679824: "效力范围" — "Scope of validity"
        # 1679043: "颁布日期" — "Promulgation date"
        # 1668135: "时效性" — "Validity period (timeliness)"
        # 1652843: "颁布单位" — "Promulgating authority"
        # 1530073: "标准状态" — "Standard status"
        # 1506455: "当前页码" — "Current page number"
        # 1506455: "图片上下文" — "Image context"
        # 1470532: "图书来源" — "Book source"
        # 1218979: "系列名称" — "Series name"
        # 983236: "公布年份" — "Year announced"
        # 971342: "标准简介" — "Standard summary"
        # 948791: "英文题名" — "English title"
        # 863135: "basic_category_no" — "Category number"
        # 628532: "标准类型" — "Standard type"
        # 414621: "起草单位" — "Drafting organization"
        # 199489: "标准详细说明" — "Detailed standard description"
        # 2827: "来源名称" — "Source name"

        if (title_stripped := (aac_record["metadata"].get("标题") or "").strip()) != "":  # Title
            aac_zhizhen_book_dict["file_unified_data"]["title_additional"].append(title_stripped)
        if (english_title_stripped := (aac_record["metadata"].get("英文题名") or "").strip()) != "":  # English Title
            aac_zhizhen_book_dict["file_unified_data"]["title_additional"].append(english_title_stripped)

        if (author_stripped := (aac_record["metadata"].get("作者") or "").strip()) != "":  # Author
            aac_zhizhen_book_dict["file_unified_data"]["author_additional"].append(author_stripped)
        if (authors_and_affiliations_stripped := (aac_record["metadata"].get("作者及作者单位") or "").strip()) != "":  # Authors and affiliations
            aac_zhizhen_book_dict["file_unified_data"]["author_additional"].append(authors_and_affiliations_stripped)
        if (english_authors_stripped := (aac_record["metadata"].get("英文作者") or "").strip()) != "":  # English author(s)
            aac_zhizhen_book_dict["file_unified_data"]["author_additional"].append(english_authors_stripped)
        if (inventors_stripped := (aac_record["metadata"].get("发明人") or "").strip()) != "":  # Inventor(s)
            aac_zhizhen_book_dict["file_unified_data"]["author_additional"].append(inventors_stripped)
        if (applicant_stripped := (aac_record["metadata"].get("申请人") or "").strip()) != "":  # Applicant
            aac_zhizhen_book_dict["file_unified_data"]["author_additional"].append(applicant_stripped)
        if (applicant_stripped := (aac_record["metadata"].get("作者及主讲人单位") or "").strip()) != "":  # Authors' and presenters' institutions
            aac_zhizhen_book_dict["file_unified_data"]["author_additional"].append(applicant_stripped)
        if (applicant_stripped := (aac_record["metadata"].get("完成人及完成单位") or "").strip()) != "":  # Contributors and their institutions
            aac_zhizhen_book_dict["file_unified_data"]["author_additional"].append(applicant_stripped)

        if (abstract_stripped := strip_description(aac_record["metadata"].get("摘要") or "")) != "":  # Summary
            aac_zhizhen_book_dict["file_unified_data"]["stripped_description_additional"].append(abstract_stripped)
        if (foreign_language_abstract_stripped := strip_description(aac_record["metadata"].get("外文摘要") or "")) != "":  # Foreign-language abstract
            aac_zhizhen_book_dict["file_unified_data"]["stripped_description_additional"].append(foreign_language_abstract_stripped)
        if (detailed_standard_description_stripped := strip_description(aac_record["metadata"].get("标准详细说明") or "")) != "":  # Detailed standard description
            aac_zhizhen_book_dict["file_unified_data"]["stripped_description_additional"].append(detailed_standard_description_stripped)
        if (detailed_standard_description_stripped := strip_description(aac_record["metadata"].get("内容提要") or "")) != "":  # Summary of content
            aac_zhizhen_book_dict["file_unified_data"]["stripped_description_additional"].append(detailed_standard_description_stripped)
        if (detailed_standard_description_stripped := strip_description(aac_record["metadata"].get("图片上下文") or "")) != "":  # Image context
            aac_zhizhen_book_dict["file_unified_data"]["stripped_description_additional"].append(detailed_standard_description_stripped)
        if (detailed_standard_description_stripped := strip_description(aac_record["metadata"].get("标准简介") or "")) != "":  # Standard summary
            aac_zhizhen_book_dict["file_unified_data"]["stripped_description_additional"].append(detailed_standard_description_stripped)
        if (detailed_standard_description_stripped := strip_description(aac_record["metadata"].get("成果简介") or "")) != "":  # Achievement summary
            aac_zhizhen_book_dict["file_unified_data"]["stripped_description_additional"].append(detailed_standard_description_stripped)

        if (journal_name_stripped := (aac_record["metadata"].get("期刊名") or "").strip()) != "":  # Journal name
            aac_zhizhen_book_dict["file_unified_data"]["publisher_additional"].append(journal_name_stripped)
        if (journal_name_stripped := (aac_record["metadata"].get("英文期刊名") or "").strip()) != "":  # English journal name
            aac_zhizhen_book_dict["file_unified_data"]["publisher_additional"].append(journal_name_stripped)
        if (publisher_stripped := (aac_record["metadata"].get("出版社") or "").strip()) != "":  # Publisher
            aac_zhizhen_book_dict["file_unified_data"]["publisher_additional"].append(publisher_stripped)
        if (degree_institution_stripped := (aac_record["metadata"].get("学位授予单位") or "").strip()) != "":  # Degree-awarding institution
            aac_zhizhen_book_dict["file_unified_data"]["publisher_additional"].append(degree_institution_stripped)
        if (newspaper_name_stripped := (aac_record["metadata"].get("报纸名称") or "").strip()) != "":  # Newspaper name
            aac_zhizhen_book_dict["file_unified_data"]["publisher_additional"].append(newspaper_name_stripped)
        if (drafting_org_stripped := (aac_record["metadata"].get("起草单位") or "").strip()) != "":  # Drafting organization(s)
            aac_zhizhen_book_dict["file_unified_data"]["publisher_additional"].append(drafting_org_stripped)
        if (court_stripped := (aac_record["metadata"].get("审理法院") or "").strip()) != "":  # Court
            aac_zhizhen_book_dict["file_unified_data"]["publisher_additional"].append(court_stripped)
        if (publishing_org_stripped := (aac_record["metadata"].get("发布机构") or "").strip()) != "":  # Publishing organization
            aac_zhizhen_book_dict["file_unified_data"]["publisher_additional"].append(publishing_org_stripped)

        for date_key in [
            "年份",  # (295299368; "year")
            "出版日期",  # (106128502; "Publication date")
            "申请日期",  # (61713069; "Application date")
            "公开日期",  # (57154343; "publication date")
            "发表日期",  # (40814564; "Published date")
            "日期",  # (24030949; "date")
            "学位年度",  # (17263244; "Degree Year")
            "召开年",  # (14484475; "Convening year")
            "发布日期",  # (13803953; "release date")
            "项目年度编号",  # (3017542; "Project Year Number")
            "实施日期",  # (2545159; "implementation date")
            "公布年份",  # (983236; "announcement year")
        ]:
            potential_year = re.search(r"(\d\d\d\d)", aac_record["metadata"].get(date_key) or "")
            if (potential_year is not None) and allthethings.utils.validate_year(potential_year[0]):
                aac_zhizhen_book_dict["file_unified_data"]["year_additional"].append(potential_year[0])
                break

        edition_varia = ", ".join(
            [
                s
                for s in dict.fromkeys(
                    [
                        aac_record["metadata"].get("期号") or "",  # Issue number
                        aac_record["metadata"].get("卷号") or "",  # Volume number
                        aac_record["metadata"].get("版次") or "",  # Edition
                        aac_record["metadata"].get("丛书名") or "",  # Series title
                        aac_record["metadata"].get("会议名称") or "",  # Conference name
                        aac_record["metadata"].get("会议地点2") or "",  # Conference location 2
                        aac_record["metadata"].get("会议录") or "",  # Proceedings
                        aac_record["metadata"].get("系列名称") or "",  # Series name
                    ]
                )
                if s
            ]
        )
        if edition_varia != "":
            aac_zhizhen_book_dict["file_unified_data"]["edition_varia_additional"].append(edition_varia)

        if (basic_cover_url_stripped := (aac_record["metadata"].get("basic_cover_url") or "").strip()) != "":
            if basic_cover_url_stripped.startswith("//"):
                basic_cover_url_stripped = f"https:{basic_cover_url_stripped}"
            elif basic_cover_url_stripped.startswith("/"):
                basic_cover_url_stripped = f"https://zhizhen.com{basic_cover_url_stripped}"
            aac_zhizhen_book_dict["file_unified_data"]["cover_url_best"] = basic_cover_url_stripped

        if "missing_id_" not in aac_record["metadata"]["title_id"]:
            allthethings.utils.add_identifier_unified(aac_zhizhen_book_dict["file_unified_data"], "zhizhen_title_id", aac_record["metadata"]["title_id"])

        if (issn_stripped := (aac_record["metadata"].get("ISSN") or "").strip()) != "":
            allthethings.utils.add_issn_unified(aac_zhizhen_book_dict["file_unified_data"], issn_stripped)
        if (isbn_stripped := (aac_record["metadata"].get("ISBN") or "").strip()) != "":
            allthethings.utils.add_isbns_unified(aac_zhizhen_book_dict["file_unified_data"], [isbn_stripped])
        if (doi_stripped := (aac_record["metadata"].get("proc_doi_id") or "").strip()) not in ["", "0", 0]:
            allthethings.utils.add_identifier_unified(aac_zhizhen_book_dict["file_unified_data"], "doi", doi_stripped.lower())
        if (proc_ssid_stripped := (aac_record["metadata"].get("proc_ssid") or "").strip()) not in ["", "0", 0]:
            allthethings.utils.add_identifier_unified(aac_zhizhen_book_dict["file_unified_data"], "duxiu_ssid", proc_ssid_stripped)

        if (zhizhen_class_stripped := (aac_record["metadata"].get("分类号") or "").strip()) != "":  # Classification number
            for zhizhen_class_stripped_item in ZHIZHEN_SPLIT.split(zhizhen_class_stripped):
                allthethings.utils.add_classification_unified(
                    aac_zhizhen_book_dict["file_unified_data"],
                    "zhizhen_class",
                    zhizhen_class_stripped_item.encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("zhizhen_class:") - 5].decode(errors="replace"),
                )

        if (zhizhen_proc_class_id_stripped := (aac_record["metadata"].get("proc_class_id") or "").strip()) != "":
            for zhizhen_proc_class_id_stripped_item in ZHIZHEN_SPLIT.split(zhizhen_proc_class_id_stripped):
                allthethings.utils.add_classification_unified(
                    aac_zhizhen_book_dict["file_unified_data"],
                    "zhizhen_proc_class_id",
                    zhizhen_proc_class_id_stripped_item.encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("zhizhen_proc_class_id:") - 5].decode(errors="replace"),
                )

        if (zhizhen_proc_source_name_id_stripped := (aac_record["metadata"].get("proc_source_name_id") or "").strip()) != "":
            for zhizhen_proc_source_name_id_stripped_item in ZHIZHEN_SPLIT.split(zhizhen_proc_source_name_id_stripped):
                allthethings.utils.add_classification_unified(
                    aac_zhizhen_book_dict["file_unified_data"],
                    "zhizhen_proc_source_name_id",
                    zhizhen_proc_source_name_id_stripped_item.encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("zhizhen_proc_source_name_id:") - 5].decode(errors="replace"),
                )

        if (zhizhen_undergrad_class_stripped := (aac_record["metadata"].get("本科生分类") or "").strip()) != "":  # Undergraduate classification
            for zhizhen_undergrad_class_stripped_item in ZHIZHEN_SPLIT.split(zhizhen_undergrad_class_stripped):
                allthethings.utils.add_classification_unified(
                    aac_zhizhen_book_dict["file_unified_data"],
                    "zhizhen_undergrad_class",
                    zhizhen_undergrad_class_stripped_item.encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("zhizhen_undergrad_class:") - 5].decode(errors="replace"),
                )

        if (zhizhen_grad_class_stripped := (aac_record["metadata"].get("研究生分类") or "").strip()) != "":  # Graduate classification
            for zhizhen_grad_class_stripped_item in ZHIZHEN_SPLIT.split(zhizhen_grad_class_stripped):
                allthethings.utils.add_classification_unified(
                    aac_zhizhen_book_dict["file_unified_data"],
                    "zhizhen_grad_class",
                    zhizhen_grad_class_stripped_item.encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("zhizhen_grad_class:") - 5].decode(errors="replace"),
                )

        if (zhizhen_keywords_stripped := (aac_record["metadata"].get("关键词") or "").strip()) != "":  # Keywords
            for zhizhen_keywords_stripped_item in ZHIZHEN_SPLIT.split(zhizhen_keywords_stripped):
                allthethings.utils.add_classification_unified(
                    aac_zhizhen_book_dict["file_unified_data"],
                    "zhizhen_keywords",
                    zhizhen_keywords_stripped_item.encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("zhizhen_keywords:") - 5].decode(errors="replace"),
                )

        if (zhizhen_forlang_keywords_stripped := (aac_record["metadata"].get("外文关键词") or "").strip()) != "":  # Foreign-language keywords
            for zhizhen_forlang_keywords_stripped_item in ZHIZHEN_SPLIT.split(zhizhen_forlang_keywords_stripped):
                allthethings.utils.add_classification_unified(
                    aac_zhizhen_book_dict["file_unified_data"],
                    "zhizhen_forlang_keywords",
                    zhizhen_forlang_keywords_stripped_item.encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("zhizhen_forlang_keywords:") - 5].decode(errors="replace"),
                )

        if (zhizhen_country_province_code_stripped := (aac_record["metadata"].get("国省代码") or "").strip()) != "":  # Country/province code
            for zhizhen_country_province_code_stripped_item in ZHIZHEN_SPLIT.split(zhizhen_country_province_code_stripped):
                allthethings.utils.add_classification_unified(
                    aac_zhizhen_book_dict["file_unified_data"],
                    "zhizhen_country_province_code",
                    zhizhen_country_province_code_stripped_item.encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("zhizhen_country_province_code:") - 5].decode(errors="replace"),
                )

        if (zhizhen_subject_terms_stripped := (aac_record["metadata"].get("主题词") or "").strip()) != "":  # Subject terms
            for zhizhen_subject_terms_stripped_item in ZHIZHEN_SPLIT.split(zhizhen_subject_terms_stripped):
                allthethings.utils.add_classification_unified(
                    aac_zhizhen_book_dict["file_unified_data"],
                    "zhizhen_subject_terms",
                    zhizhen_subject_terms_stripped_item.encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("zhizhen_subject_terms:") - 5].decode(errors="replace"),
                )

        if (zhizhen_chin_lib_class_stripped := (aac_record["metadata"].get("中图分类号") or "").strip()) != "":  # Chinese Library Classification number
            for zhizhen_chin_lib_class_stripped_item in ZHIZHEN_SPLIT.split(zhizhen_chin_lib_class_stripped):
                allthethings.utils.add_classification_unified(
                    aac_zhizhen_book_dict["file_unified_data"],
                    "zhizhen_chin_lib_class",
                    zhizhen_chin_lib_class_stripped_item.encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("zhizhen_chin_lib_class:") - 5].decode(errors="replace"),
                )

        if (zhizhen_major_indexing_stripped := (aac_record["metadata"].get("重要收录") or "").strip()) != "":  # Major indexing
            for zhizhen_major_indexing_stripped_item in ZHIZHEN_SPLIT.split(zhizhen_major_indexing_stripped):
                allthethings.utils.add_classification_unified(
                    aac_zhizhen_book_dict["file_unified_data"],
                    "zhizhen_major_indexing",
                    zhizhen_major_indexing_stripped_item.encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("zhizhen_major_indexing:") - 5].decode(errors="replace"),
                )

        if (zhizhen_basic_category_no_stripped := (aac_record["metadata"].get("basic_category_no") or "").strip()) != "":
            for zhizhen_basic_category_no_stripped_item in ZHIZHEN_SPLIT.split(zhizhen_basic_category_no_stripped):
                allthethings.utils.add_classification_unified(
                    aac_zhizhen_book_dict["file_unified_data"],
                    "zhizhen_basic_category_no",
                    zhizhen_basic_category_no_stripped_item.encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("zhizhen_basic_category_no:") - 5].decode(errors="replace"),
                )

        # cat annas_archive_meta__aacid__zhizhen_records__20260215T000000Z--20260215T000000Z.jsonl | jq -r '.metadata["类型"]' | head -1000000 | sort | uniq -c | sort -n
        #   1347 标准 (Standards)
        #   2114 法律法规 (Laws and Regulations)
        #   2893 特色库 (Featured Databases)
        #   3059 图片 (Images)
        #   3305 科技成果 (Scientific and Technological Achievements)
        #   7765 音视频 (Audio and Video)
        #   8587 政府信息 (Government Information)
        #  11029 会议论文 (Conference Papers)
        #  11986 案例 (Case Studies)
        #  22414 图书 (Books)
        #  24714 报告 (Reports)
        #  26546 年鉴 (Yearbooks)
        #  30689 信息资讯 (Information and News)
        #  71516 专利 (Patents)
        # 129822 学位论文 (Dissertations)
        # 130523 报纸 (Newspapers)
        # 511691 期刊 (Journals)
        if (type_stripped := (aac_record["metadata"].get("类型") or "").strip()) != "":  # Type
            if type_stripped in ["期刊", "学位论文", "专利", "案例", "会议论文"]:
                aac_zhizhen_book_dict["file_unified_data"]["content_type_best"] = "journal_article"
            elif type_stripped in ["报纸", "信息资讯"]:
                aac_zhizhen_book_dict["file_unified_data"]["content_type_best"] = "magazine"
            elif type_stripped in ["年鉴", "报告", "政府信息", "科技成果", "法律法规"]:
                aac_zhizhen_book_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"
            elif type_stripped in ["图书"]:
                aac_zhizhen_book_dict["file_unified_data"]["content_type_best"] = "book_unknown"
            elif type_stripped in ["音视频", "图片", "特色库"]:
                aac_zhizhen_book_dict["file_unified_data"]["content_type_best"] = "other"
            elif type_stripped in ["标准"]:
                aac_zhizhen_book_dict["file_unified_data"]["content_type_best"] = "standards_document"

        aac_zhizhen_book_dict["file_unified_data"]["comments_multiple"] += [
            s
            for s in dict.fromkeys(
                [
                    f"{key}: {aac_record['metadata'][key]}" if aac_record["metadata"][key] != "" else ""
                    for key in aac_record["metadata"].keys()
                    if key
                    not in [
                        "标题",
                        "作者",
                        "title_id",
                        "basic_link_url",
                        "basic_cover_url",
                        "proc_class_id",
                        "proc_dxid",
                        "proc_source_name_id",
                        "proc_ssid",
                        "proc_doi_id",
                        "ISSN",
                        "ISBN",
                        "分类号",
                        "本科生分类",
                        "研究生分类",
                        "关键词",
                        "外文关键词",
                        "国省代码",
                        "主题词",
                        "中图分类号",
                        "重要收录",
                        "basic_category_no",
                    ]
                ]
            )
            if s
        ]

        # Combine descriptions of the other records with `missing_id` in the title
        for aac_record_child in aac_records:
            if aac_record_child == aac_record:
                continue
            if (abstract_stripped := strip_description(aac_record_child["metadata"].get("摘要") or "")) != "":  # Summary
                aac_zhizhen_book_dict["file_unified_data"]["stripped_description_additional"].append(abstract_stripped)
            if (foreign_language_abstract_stripped := strip_description(aac_record_child["metadata"].get("外文摘要") or "")) != "":  # Foreign-language abstract
                aac_zhizhen_book_dict["file_unified_data"]["stripped_description_additional"].append(foreign_language_abstract_stripped)
            if (detailed_standard_description_stripped := strip_description(aac_record_child["metadata"].get("标准详细说明") or "")) != "":  # Detailed standard description
                aac_zhizhen_book_dict["file_unified_data"]["stripped_description_additional"].append(detailed_standard_description_stripped)
            if (detailed_standard_description_stripped := strip_description(aac_record_child["metadata"].get("内容提要") or "")) != "":  # Summary of content
                aac_zhizhen_book_dict["file_unified_data"]["stripped_description_additional"].append(detailed_standard_description_stripped)
            if (detailed_standard_description_stripped := strip_description(aac_record_child["metadata"].get("图片上下文") or "")) != "":  # Image context
                aac_zhizhen_book_dict["file_unified_data"]["stripped_description_additional"].append(detailed_standard_description_stripped)
            if (detailed_standard_description_stripped := strip_description(aac_record_child["metadata"].get("标准简介") or "")) != "":  # Standard summary
                aac_zhizhen_book_dict["file_unified_data"]["stripped_description_additional"].append(detailed_standard_description_stripped)
            if (detailed_standard_description_stripped := strip_description(aac_record_child["metadata"].get("成果简介") or "")) != "":  # Achievement summary
                aac_zhizhen_book_dict["file_unified_data"]["stripped_description_additional"].append(detailed_standard_description_stripped)

        aac_zhizhen_book_dicts.append(aac_zhizhen_book_dict)
    return aac_zhizhen_book_dicts


# def get_embeddings_for_aarecords(session, aarecords):
#     filtered_aarecord_ids = [aarecord['id'] for aarecord in aarecords if aarecord['id'].startswith('md5:')]
#     if len(filtered_aarecord_ids) == 0:
#         return {}

#     embedding_text_text_embedding_3_small_100_tokens_by_aarecord_id = {}
#     tokens_text_embedding_3_small_100_tokens_by_aarecord_id = {}
#     tiktoken_encoder = get_tiktoken_text_embedding_3_small()
#     for aarecord in aarecords:
#         if aarecord['id'] not in filtered_aarecord_ids:
#             continue
#         embedding_text = []
#         if aarecord['file_unified_data']['original_filename_best'] != '':
#             embedding_text.append(f"file:{aarecord['file_unified_data']['original_filename_best'][:300]}")
#         if aarecord['file_unified_data']['title_best'] != '':
#             embedding_text.append(f"title:{aarecord['file_unified_data']['title_best'][:100]}")
#         if aarecord['file_unified_data']['author_best'] != '':
#             embedding_text.append(f"author:{aarecord['file_unified_data']['author_best'][:100]}")
#         if aarecord['file_unified_data']['edition_varia_best'] != '':
#             embedding_text.append(f"edition:{aarecord['file_unified_data']['edition_varia_best'][:100]}")
#         if aarecord['file_unified_data']['publisher_best'] != '':
#             embedding_text.append(f"publisher:{aarecord['file_unified_data']['publisher_best'][:100]}")
#         for item in aarecord['file_unified_data'].get('title_additional') or []:
#             if item != '':
#                 embedding_text.append(f"alt_title:{item[:100]}")
#         for item in aarecord['file_unified_data'].get('author_additional') or []:
#             if item != '':
#                 embedding_text.append(f"alt_author:{item[:100]}")
#         if len(embedding_text) > 0:
#             tokens = tiktoken_encoder.encode('\n'.join(embedding_text))[:100]
#             tokens_text_embedding_3_small_100_tokens_by_aarecord_id[aarecord['id']] = tokens
#             embedding_text_text_embedding_3_small_100_tokens_by_aarecord_id[aarecord['id']] = tiktoken_encoder.decode(tokens)
#     # print(f"{embedding_text_text_embedding_3_small_100_tokens_by_aarecord_id=}")

#     # session.connection().connection.ping(reconnect=True)
#     # cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
#     # cursor.execute(f'SELECT * FROM model_cache WHERE model_name = "e5_small_query" AND hashed_aarecord_id IN %(hashed_aarecord_ids)s', { "hashed_aarecord_ids": hashed_aarecord_ids })
#     # rows_by_aarecord_id = { row['aarecord_id']: row for row in list(cursor.fetchall()) }

#     # embeddings = []
#     # insert_data_e5_small_query = []
#     # for aarecord_id in aarecord_ids:
#     #     embedding_text = embedding_text_by_aarecord_id[aarecord_id]
#     #     if aarecord_id in rows_by_aarecord_id:
#     #         if rows_by_aarecord_id[aarecord_id]['embedding_text'] != embedding_text:
#     #             print(f"WARNING! embedding_text has changed for e5_small_query: {aarecord_id=} {rows_by_aarecord_id[aarecord_id]['embedding_text']=} {embedding_text=}")
#     #         embeddings.append({ 'e5_small_query': list(struct.unpack(f"{len(rows_by_aarecord_id[aarecord_id]['embedding'])//4}f", rows_by_aarecord_id[aarecord_id]['embedding'])) })
#     #     else:
#     #         e5_small_query = list(map(float, get_e5_small_model().encode(f"query: {embedding_text}", normalize_embeddings=True)))
#     #         embeddings.append({ 'e5_small_query': e5_small_query })
#     #         insert_data_e5_small_query.append({
#     #             'hashed_aarecord_id': hashlib.md5(aarecord_id.encode()).digest(),
#     #             'aarecord_id': aarecord_id,
#     #             'model_name': 'e5_small_query',
#     #             'embedding_text': embedding_text,
#     #             'embedding': struct.pack(f'{len(e5_small_query)}f', *e5_small_query),
#     #         })

#     # if len(insert_data_e5_small_query) > 0:
#     #     session.connection().connection.ping(reconnect=True)
#     #     cursor.executemany(f"REPLACE INTO model_cache (hashed_aarecord_id, aarecord_id, model_name, embedding_text, embedding) VALUES (%(hashed_aarecord_id)s, %(aarecord_id)s, %(model_name)s, %(embedding_text)s, %(embedding)s)", insert_data_e5_small_query)
#     #     cursor.execute("COMMIT")

#     session.connection().connection.ping(reconnect=True)
#     cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
#     hashed_aarecord_ids = [hashlib.md5(aarecord_id.encode()).digest() for aarecord_id in filtered_aarecord_ids]
#     cursor.execute('SELECT * FROM model_cache_text_embedding_3_small_100_tokens WHERE hashed_aarecord_id IN %(hashed_aarecord_ids)s', { "hashed_aarecord_ids": hashed_aarecord_ids })
#     rows_by_aarecord_id = { row['aarecord_id']: row for row in list(cursor.fetchall()) }

#     embeddings = {}
#     embeddings_to_fetch_aarecord_id = []
#     embeddings_to_fetch_text = []
#     embeddings_to_fetch_tokens = []
#     for aarecord_id in embedding_text_text_embedding_3_small_100_tokens_by_aarecord_id.keys():
#         embedding_text = embedding_text_text_embedding_3_small_100_tokens_by_aarecord_id[aarecord_id]
#         if aarecord_id in rows_by_aarecord_id:
#             if rows_by_aarecord_id[aarecord_id]['embedding_text'] != embedding_text:
#                 if AACID_SMALL_DATA_IMPORTS or SLOW_DATA_IMPORTS:
#                     raise Exception(f"WARNING! embedding_text has changed for text_embedding_3_small_100_tokens. Only raising this when AACID_SMALL_DATA_IMPORTS or SLOW_DATA_IMPORTS is set, to make sure this is expected. Wipe the database table to remove this error, after carefully checking that this is indeed expected. {aarecord_id=} {rows_by_aarecord_id[aarecord_id]['embedding_text']=} {embedding_text=}")
#             embedding = rows_by_aarecord_id[aarecord_id]['embedding']
#             embeddings[aarecord_id] = { 'text_embedding_3_small_100_tokens': list(struct.unpack(f"{len(embedding)//4}f", embedding)) }
#         else:
#             embeddings_to_fetch_aarecord_id.append(aarecord_id)
#             embeddings_to_fetch_text.append(embedding_text)
#             embeddings_to_fetch_tokens.append(tokens_text_embedding_3_small_100_tokens_by_aarecord_id[aarecord_id])

#     insert_data_text_embedding_3_small_100_tokens = []
#     if len(embeddings_to_fetch_text) > 0:
#         embedding_response = None
#         for attempt in range(1,500):
#             try:
#                 embedding_response = openai.OpenAI().embeddings.create(
#                     model="text-embedding-3-small",
#                     input=embeddings_to_fetch_tokens,
#                 )
#                 break
#             except openai.RateLimitError:
#                 time.sleep(3+random.randint(0,5))
#             except Exception as e:
#                 if attempt > 50:
#                     print(f"Warning! Lots of attempts for OpenAI! {attempt=} {e=}")
#                 if attempt > 400:
#                     raise
#                 time.sleep(3+random.randint(0,5))
#         for index, aarecord_id in enumerate(embeddings_to_fetch_aarecord_id):
#             embedding_text = embeddings_to_fetch_text[index]
#             text_embedding_3_small_100_tokens = embedding_response.data[index].embedding
#             embeddings[aarecord_id] = { 'text_embedding_3_small_100_tokens': text_embedding_3_small_100_tokens }
#             insert_data_text_embedding_3_small_100_tokens.append({
#                 'hashed_aarecord_id': hashlib.md5(aarecord_id.encode()).digest(),
#                 'aarecord_id': aarecord_id,
#                 'embedding_text': embedding_text,
#                 'embedding': struct.pack(f'{len(text_embedding_3_small_100_tokens)}f', *text_embedding_3_small_100_tokens),
#             })

#     if len(insert_data_text_embedding_3_small_100_tokens) > 0:
#         session.connection().connection.ping(reconnect=True)
#         cursor.executemany(f"REPLACE INTO model_cache_text_embedding_3_small_100_tokens (hashed_aarecord_id, aarecord_id, embedding_text, embedding) VALUES (%(hashed_aarecord_id)s, %(aarecord_id)s, %(embedding_text)s, %(embedding)s)", insert_data_text_embedding_3_small_100_tokens)
#         cursor.execute("COMMIT")

#     return embeddings
