"""OCLC/WorldCat source fetching functions."""

from typing import Any, cast
import orjson
import re
import datetime
import traceback
import isbnlib
import collections
import urllib.parse
import more_itertools
import natsort
import pymysql.cursors

from allthethings.page.types import (
    OclcDict,
    AacOclcLibraryBookDict,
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


def oclc_get_authors_from_contributors(contributors: list[dict[str, Any]]) -> str:
    has_primary = any(contributor["isPrimary"] for contributor in contributors)
    has_author_relator = any("aut" in (contributor.get("relatorCodes") or []) for contributor in contributors)
    authors = []
    for contributor in contributors:
        author = []
        if has_primary and (not contributor["isPrimary"]):
            continue
        if has_author_relator and ("aut" not in (contributor.get("relatorCodes") or [])):
            continue
        if "nonPersonName" in contributor:
            author = [contributor["nonPersonName"].get("text") or ""]
        else:
            author = [((contributor.get("firstName") or {}).get("text") or ""), ((contributor.get("secondName") or {}).get("text") or "")]

        author_full = " ".join([s for s in [re.sub(r"[ ]+", " ", s.strip(" \n\t,.;[]")) for s in author] if s])
        if len(author_full) > 0:
            authors.append(author_full)
    return "; ".join(authors)


def oclc_get_authors_from_authors(authors: list[dict[str, Any]]) -> str:
    contributors = []
    for author in authors:
        contributors.append(
            {
                "firstName": {"text": (author["firstNameObject"].get("data") or "")},
                "secondName": {"text": ", ".join([s for s in [(author["lastNameObject"].get("data") or ""), (author.get("notes") or "")] if s])},
                "isPrimary": author["primary"],
                "relatorCodes": [(relator.get("code") or "") for relator in (author.get("relatorList") or {"relators": []})["relators"]],
            }
        )
    return oclc_get_authors_from_contributors(contributors)


def oclc_string_good_enough_for_best(string: str, language_codes: list[str]) -> bool:
    string = string.strip()
    if len(string) < 6:
        return False
    if (("zh" in language_codes) or len(string) >= 20) and allthethings.utils.looks_like_pinyin(string):
        return False
    return True


def get_oclc_dicts(session: Session, key: str, values: list[str]) -> list[OclcDict]:
    if len(values) == 0:
        return []
    if key != "oclc":
        raise Exception(f"Unexpected 'key' in get_oclc_dicts: '{key}'")

    rows = []
    cursor = allthethings.utils.get_cursor_ping(session)
    for values_chunk in more_itertools.chunked(values, 40):
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        cursor.execute("SELECT primary_id, byte_offset, byte_length FROM annas_archive_meta__aacid__worldcat WHERE primary_id IN %(values)s", {"values": [str(val).zfill(13) for val in values_chunk]})
        rows += list(cursor.fetchall())

    worldcat_oclc_ids = []
    worldcat_offsets_and_lengths: list[tuple[int, int]] = []
    for row in sorted(rows, key=lambda r: r["byte_offset"]):
        worldcat_oclc_ids.append(str(int(row["primary_id"])))
        worldcat_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))

    if len(worldcat_offsets_and_lengths) == 0:
        return []

    aac_records_by_oclc_id = collections.defaultdict(list)
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "worldcat", worldcat_offsets_and_lengths)):
        aac_records_by_oclc_id[str(worldcat_oclc_ids[index])].append(orjson.loads(line_bytes))

    oclc_dicts: list[OclcDict] = []
    for oclc_id, aac_records_unsorted in aac_records_by_oclc_id.items():
        # From https://annas-archive.org/datasets/oclc: "The from_filenames format for search_holdings_summary_all_editions now contains a chronological index number, making it look like this: search_holdings_summary_all_editions/65/index/8. This index is globally unique, and is helpful in deduplicating records for the same oclc_id. Chronologically later records (with a higher index) should be preferred (we corrected a bunch of records that had suspiciously different data between the counts and holdings by re-scraping both)."
        # We use this sorting here.
        natsort_key = natsort.natsort_keygen()
        aac_records = sorted(aac_records_unsorted, key=lambda aac_record: ([natsort_key(filename) for filename in aac_record["metadata"].get("from_filenames") or []], aac_record["aacid"]))

        oclc_dict: OclcDict = {
            "requested_func": "get_oclc_dicts",
            "requested_key": key,
            "requested_value": oclc_id,
            "canonical_record_url": f"/oclc/{oclc_id}",
            "debug_url": f"/db/source_record/get_oclc_dicts/{key}/{oclc_id}.json.html",
        }
        oclc_dict["oclc_id"] = oclc_id
        oclc_dict["aa_oclc_derived"] = {}
        oclc_dict["aa_oclc_derived"]["title_additional"] = []
        oclc_dict["aa_oclc_derived"]["author_additional"] = []
        oclc_dict["aa_oclc_derived"]["publisher_additional"] = []
        oclc_dict["aa_oclc_derived"]["edition_multiple"] = []
        oclc_dict["aa_oclc_derived"]["place_multiple"] = []
        oclc_dict["aa_oclc_derived"]["date_multiple"] = []
        oclc_dict["aa_oclc_derived"]["year_multiple"] = []
        oclc_dict["aa_oclc_derived"]["series_multiple"] = []
        oclc_dict["aa_oclc_derived"]["volume_multiple"] = []
        oclc_dict["aa_oclc_derived"]["description_multiple"] = []
        oclc_dict["aa_oclc_derived"]["languages_multiple"] = []
        oclc_dict["aa_oclc_derived"]["isbn_multiple"] = []
        oclc_dict["aa_oclc_derived"]["issn_multiple"] = []
        oclc_dict["aa_oclc_derived"]["doi_multiple"] = []
        oclc_dict["aa_oclc_derived"]["general_format_multiple"] = []
        oclc_dict["aa_oclc_derived"]["specific_format_multiple"] = []
        oclc_dict["aa_oclc_derived"]["rft_multiple"] = []
        oclc_dict["aa_oclc_derived"]["total_holding_count_from_search_holdings_all_editions_response"] = []
        oclc_dict["aa_oclc_derived"]["total_edition_count_search_editions_response_multiple"] = []
        oclc_dict["aa_oclc_derived"]["total_holding_count_from_search_holdings_summary_all_editions"] = -1
        oclc_dict["aa_oclc_derived"]["total_edition_count_from_search_holdings_summary_all_editions"] = -1
        oclc_dict["aa_oclc_derived"]["library_ids_multiple"] = []
        oclc_dict["aa_oclc_derived"]["from_filenames_multiple"] = []
        oclc_dict["aac_records"] = aac_records

        for aac_record in aac_records:
            aac_metadata = aac_record["metadata"]

            if "from_filenames" in aac_metadata:
                oclc_dict["aa_oclc_derived"]["from_filenames_multiple"] += aac_metadata["from_filenames"]

            if "other_meta_type" in aac_metadata:
                if aac_metadata["other_meta_type"] == "search_editions_response":
                    oclc_dict["aa_oclc_derived"]["total_edition_count_search_editions_response_multiple"].append(aac_metadata["number_of_records"])
                else:
                    raise Exception(f"Unexpected aac_metadata.other_meta_type: {aac_metadata['other_meta_type']=} {aac_record=}")
            elif aac_metadata["type"] in "title_json":
                oclc_dict["aa_oclc_derived"]["title_additional"].append((aac_metadata["record"].get("title") or ""))
                oclc_dict["aa_oclc_derived"]["author_additional"].append(oclc_get_authors_from_contributors(aac_metadata["record"].get("contributors") or []))
                oclc_dict["aa_oclc_derived"]["publisher_additional"].append((aac_metadata["record"].get("publisher") or ""))
                oclc_dict["aa_oclc_derived"]["edition_multiple"].append((aac_metadata["record"].get("edition") or ""))
                oclc_dict["aa_oclc_derived"]["place_multiple"].append((aac_metadata["record"].get("publicationPlace") or ""))
                oclc_dict["aa_oclc_derived"]["date_multiple"].append((aac_metadata["record"].get("publicationDate") or ""))
                oclc_dict["aa_oclc_derived"]["series_multiple"].append((aac_metadata["record"].get("series") or ""))
                oclc_dict["aa_oclc_derived"]["volume_multiple"] += aac_metadata["record"].get("seriesVolumes") or []
                oclc_dict["aa_oclc_derived"]["description_multiple"].append((aac_metadata["record"].get("summary") or ""))
                oclc_dict["aa_oclc_derived"]["languages_multiple"].append(((aac_metadata["record"].get("titleInfo") or {}).get("languageCode") or "").lower())
                oclc_dict["aa_oclc_derived"]["isbn_multiple"].append((aac_metadata["record"].get("isbn13") or ""))
                oclc_dict["aa_oclc_derived"]["isbn_multiple"] += aac_metadata["record"].get("isbns") or []
                oclc_dict["aa_oclc_derived"]["issn_multiple"].append((aac_metadata["record"].get("sourceIssn") or ""))
                oclc_dict["aa_oclc_derived"]["issn_multiple"] += aac_metadata["record"].get("issns") or []
                oclc_dict["aa_oclc_derived"]["doi_multiple"].append((aac_metadata["record"].get("doi") or "").lower())
                oclc_dict["aa_oclc_derived"]["general_format_multiple"].append((aac_metadata["record"].get("generalFormat") or ""))
                oclc_dict["aa_oclc_derived"]["specific_format_multiple"].append((aac_metadata["record"].get("specificFormat") or ""))
            elif aac_metadata["type"] == "briefrecords_json":
                oclc_dict["aa_oclc_derived"]["title_additional"].append((aac_metadata["record"].get("title") or ""))
                oclc_dict["aa_oclc_derived"]["author_additional"].append(oclc_get_authors_from_contributors(aac_metadata["record"].get("contributors") or []))
                oclc_dict["aa_oclc_derived"]["publisher_additional"].append((aac_metadata["record"].get("publisher") or ""))
                oclc_dict["aa_oclc_derived"]["edition_multiple"].append((aac_metadata["record"].get("edition") or ""))
                oclc_dict["aa_oclc_derived"]["place_multiple"].append((aac_metadata["record"].get("publicationPlace") or ""))
                oclc_dict["aa_oclc_derived"]["date_multiple"].append((aac_metadata["record"].get("publicationDate") or ""))
                oclc_dict["aa_oclc_derived"]["description_multiple"].append((aac_metadata["record"].get("summary") or ""))
                oclc_dict["aa_oclc_derived"]["description_multiple"] += aac_metadata["record"].get("summaries") or []
                oclc_dict["aa_oclc_derived"]["languages_multiple"].append((aac_metadata["record"].get("language") or ""))
                oclc_dict["aa_oclc_derived"]["isbn_multiple"].append((aac_metadata["record"].get("isbn13") or ""))
                oclc_dict["aa_oclc_derived"]["isbn_multiple"] += aac_metadata["record"].get("isbns") or []
                oclc_dict["aa_oclc_derived"]["general_format_multiple"].append((aac_metadata["record"].get("generalFormat") or ""))
                oclc_dict["aa_oclc_derived"]["specific_format_multiple"].append((aac_metadata["record"].get("specificFormat") or ""))
                # TODO: unverified:
                oclc_dict["aa_oclc_derived"]["issn_multiple"].append((aac_metadata["record"].get("sourceIssn") or ""))
                oclc_dict["aa_oclc_derived"]["issn_multiple"] += aac_metadata["record"].get("issns") or []
                oclc_dict["aa_oclc_derived"]["doi_multiple"].append((aac_metadata["record"].get("doi") or "").lower())
                # TODO: series/volume?
            elif aac_metadata["type"] == "providersearchrequest_json":
                rft = urllib.parse.parse_qs((aac_metadata["record"].get("openUrlContextObject") or ""))
                oclc_dict["aa_oclc_derived"]["rft_multiple"].append(rft)

                oclc_dict["aa_oclc_derived"]["title_additional"].append((aac_metadata["record"].get("titleObject") or {}).get("data") or "")
                oclc_dict["aa_oclc_derived"]["author_additional"].append(oclc_get_authors_from_authors(aac_metadata["record"].get("authors") or []))
                oclc_dict["aa_oclc_derived"]["publisher_additional"] += rft.get("rft.pub") or []
                oclc_dict["aa_oclc_derived"]["edition_multiple"].append((aac_metadata["record"].get("edition") or ""))
                oclc_dict["aa_oclc_derived"]["place_multiple"] += rft.get("rft.place") or []
                oclc_dict["aa_oclc_derived"]["date_multiple"] += rft.get("rft.date") or []
                oclc_dict["aa_oclc_derived"]["date_multiple"].append((aac_metadata["record"].get("date") or ""))
                oclc_dict["aa_oclc_derived"]["description_multiple"] += [(summary.get("data") or "") for summary in (aac_metadata["record"].get("summariesObjectList") or [])]
                oclc_dict["aa_oclc_derived"]["languages_multiple"].append((aac_metadata["record"].get("language") or ""))
                oclc_dict["aa_oclc_derived"]["general_format_multiple"] += [orjson.loads(dat)["stdrt1"] for dat in (rft.get("rft_dat") or [])]
                oclc_dict["aa_oclc_derived"]["specific_format_multiple"] += [orjson.loads(dat)["stdrt2"] for dat in (rft.get("rft_dat") or [])]
                oclc_dict["aa_oclc_derived"]["isbn_multiple"] += aac_metadata["record"].get("isbns") or []
                oclc_dict["aa_oclc_derived"]["isbn_multiple"] += rft.get("rft.isbn") or []
                oclc_dict["aa_oclc_derived"]["issn_multiple"] += rft.get("rft.issn") or []
                oclc_dict["aa_oclc_derived"]["issn_multiple"] += rft.get("rft.eissn") or []

                # TODO: series/volume?
                # lcNumber, masterCallNumber
            elif aac_metadata["type"] == "legacysearch_html":
                rft = {}
                rft_match = re.search('url_ver=Z39.88-2004[^"]+', aac_metadata["html"])
                if rft_match is not None:
                    rft = urllib.parse.parse_qs(rft_match.group())
                oclc_dict["aa_oclc_derived"]["rft_multiple"].append(rft)

                oclc_dict["aa_oclc_derived"]["title_additional"] += rft.get("rft.title") or []
                if (len(rft.get("rft.jtitle") or []) > 0) or (len(rft.get("rft.atitle") or []) > 0) or (len(rft.get("rft.btitle") or []) > 0):
                    oclc_dict["aa_oclc_derived"]["title_additional"].append(" -- ".join((rft.get("rft.jtitle") or []) + (rft.get("rft.atitle") or []) + (rft.get("rft.btitle") or [])))
                legacy_author_match = re.search('<div class="author">([^<]+)</div>', aac_metadata["html"])
                if legacy_author_match:
                    legacy_authors = legacy_author_match.group(1)
                    if legacy_authors.startswith("by "):
                        legacy_authors = legacy_authors[len("by ") :]
                    oclc_dict["aa_oclc_derived"]["author_additional"].append(legacy_authors)
                oclc_dict["aa_oclc_derived"]["publisher_additional"] += rft.get("rft.pub") or []
                oclc_dict["aa_oclc_derived"]["edition_multiple"] += rft.get("rft.edition") or []
                oclc_dict["aa_oclc_derived"]["place_multiple"] += rft.get("rft.place") or []
                oclc_dict["aa_oclc_derived"]["date_multiple"] += rft.get("rft.date") or []
                legacy_language_match = re.search('<span class="itemLanguage">([^<]+)</span>', aac_metadata["html"])
                if legacy_language_match:
                    legacy_language = legacy_language_match.group(1)
                    oclc_dict["aa_oclc_derived"]["languages_multiple"].append(legacy_language)
                oclc_dict["aa_oclc_derived"]["general_format_multiple"] += [orjson.loads(dat)["stdrt1"] for dat in (rft.get("rft_dat") or [])]
                oclc_dict["aa_oclc_derived"]["specific_format_multiple"] += [orjson.loads(dat)["stdrt2"] for dat in (rft.get("rft_dat") or [])]
                oclc_dict["aa_oclc_derived"]["isbn_multiple"] += rft.get("rft.isbn") or []
                oclc_dict["aa_oclc_derived"]["issn_multiple"] += rft.get("rft.issn") or []
                oclc_dict["aa_oclc_derived"]["issn_multiple"] += rft.get("rft.eissn") or []
                # TODO: series/volume?
            elif aac_metadata["type"] == "search_holdings_all_editions_response":
                oclc_dict["aa_oclc_derived"]["total_holding_count_from_search_holdings_all_editions_response"].append(aac_metadata["record"]["totalHoldingCount"])
                oclc_dict["aa_oclc_derived"]["library_ids_multiple"] += aac_metadata["record"]["holdings"]
            elif aac_metadata["type"] == "search_holdings_summary_all_editions":
                # From https://annas-archive.org/datasets/oclc: "The from_filenames format for search_holdings_summary_all_editions now contains a chronological index number, making it look like this: search_holdings_summary_all_editions/65/index/8. This index is globally unique, and is helpful in deduplicating records for the same oclc_id. Chronologically later records (with a higher index) should be preferred (we corrected a bunch of records that had suspiciously different data between the counts and holdings by re-scraping both)."
                # We use this sorting here.
                oclc_dict["aa_oclc_derived"]["total_holding_count_from_search_holdings_summary_all_editions"] = aac_metadata["record"]["total_holding_count"]
                oclc_dict["aa_oclc_derived"]["total_edition_count_from_search_holdings_summary_all_editions"] = aac_metadata["record"]["total_editions"]
            elif aac_metadata["type"] == "search_holdings_all_editions_response_type":
                # TODO
                pass
            elif aac_metadata["type"] in ["not_found_title_json", "redirect_title_json"]:
                raise Exception(f"Should not encounter worldcat aac_metadata.type here (must be filtered out at AAC ingestion level): {aac_metadata['type']}")
            else:
                raise Exception(f"Unexpected aac_metadata.type: {aac_metadata['type']=} {aac_record=}")

        oclc_dict["file_unified_data"] = allthethings.utils.make_file_unified_data()
        oclc_dict["file_unified_data"]["title_additional"] = [s for s in dict.fromkeys([re.sub(r"[ ]+", " ", s.strip(" \n\t,.;[]")) for s in oclc_dict["aa_oclc_derived"]["title_additional"]]) if s]
        oclc_dict["file_unified_data"]["author_additional"] = [s for s in dict.fromkeys([re.sub(r"[ ]+", " ", s.strip(" \n\t,.;[]")) for s in oclc_dict["aa_oclc_derived"]["author_additional"]]) if s]
        oclc_dict["file_unified_data"]["publisher_additional"] = [
            s for s in dict.fromkeys([re.sub(r"[ ]+", " ", s.strip(" \n\t,.;[]")) for s in oclc_dict["aa_oclc_derived"]["publisher_additional"]]) if s
        ]
        oclc_dict["aa_oclc_derived"]["edition_multiple"] = [s for s in dict.fromkeys([re.sub(r"[ ]+", " ", s.strip(" \n\t,.;[]")) for s in oclc_dict["aa_oclc_derived"]["edition_multiple"]]) if s]
        oclc_dict["aa_oclc_derived"]["place_multiple"] = [s for s in dict.fromkeys([re.sub(r"[ ]+", " ", s.strip(" \n\t,.;[]")) for s in oclc_dict["aa_oclc_derived"]["place_multiple"]]) if s]
        oclc_dict["aa_oclc_derived"]["date_multiple"] = [s for s in dict.fromkeys([re.sub(r"[ ]+", " ", s.strip(" \n\t,.;[]")) for s in oclc_dict["aa_oclc_derived"]["date_multiple"]]) if s]
        oclc_dict["aa_oclc_derived"]["series_multiple"] = [s for s in dict.fromkeys([re.sub(r"[ ]+", " ", s.strip(" \n\t,.;[]")) for s in oclc_dict["aa_oclc_derived"]["series_multiple"]]) if s]
        oclc_dict["aa_oclc_derived"]["volume_multiple"] = [s for s in dict.fromkeys([re.sub(r"[ ]+", " ", s.strip(" \n\t,.;[]")) for s in oclc_dict["aa_oclc_derived"]["volume_multiple"]]) if s]
        oclc_dict["aa_oclc_derived"]["description_multiple"] = [s for s in dict.fromkeys(oclc_dict["aa_oclc_derived"]["description_multiple"]) if s]
        oclc_dict["aa_oclc_derived"]["languages_multiple"] = [s for s in dict.fromkeys(oclc_dict["aa_oclc_derived"]["languages_multiple"]) if s]
        oclc_dict["aa_oclc_derived"]["isbn_multiple"] = [s for s in dict.fromkeys(oclc_dict["aa_oclc_derived"]["isbn_multiple"]) if s]
        oclc_dict["aa_oclc_derived"]["issn_multiple"] = [s for s in dict.fromkeys(oclc_dict["aa_oclc_derived"]["issn_multiple"]) if s]
        oclc_dict["aa_oclc_derived"]["doi_multiple"] = [s for s in dict.fromkeys(oclc_dict["aa_oclc_derived"]["doi_multiple"]) if s]
        oclc_dict["aa_oclc_derived"]["general_format_multiple"] = [s for s in dict.fromkeys([s.lower() for s in oclc_dict["aa_oclc_derived"]["general_format_multiple"]]) if s]
        oclc_dict["aa_oclc_derived"]["specific_format_multiple"] = [s for s in dict.fromkeys([s.lower() for s in oclc_dict["aa_oclc_derived"]["specific_format_multiple"]]) if s]

        for s in oclc_dict["aa_oclc_derived"]["date_multiple"]:
            potential_year = re.search(r"(\d\d\d\d)", s)
            if potential_year is not None:
                oclc_dict["file_unified_data"]["year_additional"].append(potential_year[0])
                if oclc_dict["file_unified_data"]["year_best"] == "":
                    oclc_dict["file_unified_data"]["year_best"] = potential_year[0]

        oclc_dict["file_unified_data"]["content_type_best"] = "other"
        if "thsis" in oclc_dict["aa_oclc_derived"]["specific_format_multiple"]:
            oclc_dict["file_unified_data"]["content_type_best"] = "journal_article"
        elif "mss" in oclc_dict["aa_oclc_derived"]["specific_format_multiple"]:
            oclc_dict["file_unified_data"]["content_type_best"] = "journal_article"
        elif "book" in oclc_dict["aa_oclc_derived"]["general_format_multiple"]:
            oclc_dict["file_unified_data"]["content_type_best"] = ""  # So it defaults to book_unknown
        elif "artchap" in oclc_dict["aa_oclc_derived"]["general_format_multiple"]:
            oclc_dict["file_unified_data"]["content_type_best"] = "journal_article"
        elif "artcl" in oclc_dict["aa_oclc_derived"]["general_format_multiple"]:
            oclc_dict["file_unified_data"]["content_type_best"] = "journal_article"
        elif "news" in oclc_dict["aa_oclc_derived"]["general_format_multiple"]:
            oclc_dict["file_unified_data"]["content_type_best"] = "magazine"
        elif "jrnl" in oclc_dict["aa_oclc_derived"]["general_format_multiple"]:
            oclc_dict["file_unified_data"]["content_type_best"] = "magazine"
        elif "msscr" in oclc_dict["aa_oclc_derived"]["general_format_multiple"]:
            oclc_dict["file_unified_data"]["content_type_best"] = "musical_score"

        edition_varia_normalized = ", ".join(
            [
                s
                for s in dict.fromkeys(
                    [
                        max(["", *oclc_dict["aa_oclc_derived"]["series_multiple"]], key=len),
                        max(["", *oclc_dict["aa_oclc_derived"]["volume_multiple"]], key=len),
                        max(["", *oclc_dict["aa_oclc_derived"]["edition_multiple"]], key=len),
                        max(["", *oclc_dict["aa_oclc_derived"]["place_multiple"]], key=len),
                        max(["", *oclc_dict["aa_oclc_derived"]["date_multiple"]], key=len),
                    ]
                )
                if s
            ]
        )
        if edition_varia_normalized != "":
            oclc_dict["file_unified_data"]["edition_varia_additional"] = [edition_varia_normalized]

        oclc_dict["file_unified_data"]["stripped_description_additional"] = [strip_description(description) for description in oclc_dict["aa_oclc_derived"]["description_multiple"]]
        language_codes = combine_bcp47_lang_codes([get_bcp47_lang_codes(language) for language in oclc_dict["aa_oclc_derived"]["languages_multiple"]])
        oclc_dict["file_unified_data"]["language_codes"] = language_codes

        allthethings.utils.add_identifier_unified(oclc_dict["file_unified_data"], "oclc", oclc_id)
        allthethings.utils.add_isbns_unified(oclc_dict["file_unified_data"], oclc_dict["aa_oclc_derived"]["isbn_multiple"])
        for issn in oclc_dict["aa_oclc_derived"]["issn_multiple"]:
            allthethings.utils.add_issn_unified(oclc_dict["file_unified_data"], issn)
        for doi in oclc_dict["aa_oclc_derived"]["doi_multiple"]:
            allthethings.utils.add_identifier_unified(oclc_dict["file_unified_data"], "doi", doi.lower())
        for aac_record in aac_records:
            allthethings.utils.add_identifier_unified(oclc_dict["file_unified_data"], "aacid", aac_record["aacid"])

        oclc_dict["file_unified_data"]["title_best"] = max(
            [string for string in oclc_dict["file_unified_data"]["title_additional"] if oclc_string_good_enough_for_best(string, language_codes)] + [""], key=len
        )
        oclc_dict["file_unified_data"]["author_best"] = max(
            [string for string in oclc_dict["file_unified_data"]["author_additional"] if oclc_string_good_enough_for_best(string, language_codes)] + [""], key=len
        )
        oclc_dict["file_unified_data"]["publisher_best"] = max(
            [string for string in oclc_dict["file_unified_data"]["publisher_additional"] if oclc_string_good_enough_for_best(string, language_codes)] + [""], key=len
        )
        oclc_dict["file_unified_data"]["edition_varia_best"] = max(
            [string for string in oclc_dict["file_unified_data"]["edition_varia_additional"] if oclc_string_good_enough_for_best(string, language_codes)] + [""], key=len
        )

        if len(oclc_dict["aa_oclc_derived"]["library_ids_multiple"]) > 0 and len(oclc_dict["aa_oclc_derived"]["library_ids_multiple"]) < 20:
            allthethings.utils.add_classification_unified(oclc_dict["file_unified_data"], "oclc_holdings_from_libids", len(oclc_dict["aa_oclc_derived"]["library_ids_multiple"]))
        if (
            oclc_dict["aa_oclc_derived"]["total_holding_count_from_search_holdings_summary_all_editions"] > -1
            and oclc_dict["aa_oclc_derived"]["total_holding_count_from_search_holdings_summary_all_editions"] < 20
        ):
            allthethings.utils.add_classification_unified(
                oclc_dict["file_unified_data"], "oclc_holdings_from_shsae", oclc_dict["aa_oclc_derived"]["total_holding_count_from_search_holdings_summary_all_editions"]
            )
        for amount in oclc_dict["aa_oclc_derived"]["total_holding_count_from_search_holdings_all_editions_response"]:
            if amount < 20:
                allthethings.utils.add_classification_unified(oclc_dict["file_unified_data"], "oclc_holdings_from_shaer", amount)

        if (
            oclc_dict["aa_oclc_derived"]["total_edition_count_from_search_holdings_summary_all_editions"] > -1
            and oclc_dict["aa_oclc_derived"]["total_edition_count_from_search_holdings_summary_all_editions"] < 20
        ):
            allthethings.utils.add_classification_unified(
                oclc_dict["file_unified_data"], "oclc_editions_from_shsae", oclc_dict["aa_oclc_derived"]["total_edition_count_from_search_holdings_summary_all_editions"]
            )
        for amount in oclc_dict["aa_oclc_derived"]["total_edition_count_search_editions_response_multiple"]:
            if amount < 20:
                allthethings.utils.add_classification_unified(oclc_dict["file_unified_data"], "oclc_editions_from_shaer", amount)

        total_holding_count = max(
            [
                len(oclc_dict["aa_oclc_derived"]["library_ids_multiple"]) if len(oclc_dict["aa_oclc_derived"]["library_ids_multiple"]) > 0 else -1,
                oclc_dict["aa_oclc_derived"]["total_holding_count_from_search_holdings_summary_all_editions"],
            ]
            + oclc_dict["aa_oclc_derived"]["total_holding_count_from_search_holdings_all_editions_response"],
            default=-1,
        )
        total_edition_count = max(
            [oclc_dict["aa_oclc_derived"]["total_edition_count_from_search_holdings_summary_all_editions"]] + oclc_dict["aa_oclc_derived"]["total_edition_count_search_editions_response_multiple"],
            default=-1,
        )
        total_holding_count_str = (str(total_holding_count) if total_holding_count < 20 else None) if total_holding_count > -1 else None
        total_edition_count_str = (str(total_edition_count) if total_edition_count < 20 else None) if total_edition_count > -1 else None
        if total_holding_count_str is not None:
            allthethings.utils.add_classification_unified(oclc_dict["file_unified_data"], "oclc_holdings", total_holding_count_str)
        if total_edition_count_str is not None:
            allthethings.utils.add_classification_unified(oclc_dict["file_unified_data"], "oclc_editions", total_edition_count_str)
        if (total_holding_count_str is not None) and (total_edition_count_str is not None):
            allthethings.utils.add_classification_unified(oclc_dict["file_unified_data"], "oclc_holdings_editions", f"{total_holding_count_str}/{total_edition_count_str}")
            allthethings.utils.add_classification_unified(
                oclc_dict["file_unified_data"], "oclc_isbns_holdings_editions", f"{len(oclc_dict['aa_oclc_derived']['isbn_multiple'])}/{total_holding_count_str}/{total_edition_count_str}"
            )
        for library_id in oclc_dict["aa_oclc_derived"]["library_ids_multiple"]:
            allthethings.utils.add_identifier_unified(oclc_dict["file_unified_data"], "oclc_library", library_id)
            if (total_holding_count_str is not None) and (total_edition_count_str is not None):
                allthethings.utils.add_classification_unified(oclc_dict["file_unified_data"], "oclc_holdings_editions_library", f"{total_holding_count_str}/{total_edition_count_str}/{library_id}")
                allthethings.utils.add_classification_unified(
                    oclc_dict["file_unified_data"],
                    "oclc_isbns_holdings_editions_library",
                    f"{len(oclc_dict['aa_oclc_derived']['isbn_multiple'])}/{total_holding_count_str}/{total_edition_count_str}/{library_id}",
                )

        for filename in oclc_dict["aa_oclc_derived"]["from_filenames_multiple"]:
            allthethings.utils.add_classification_unified(oclc_dict["file_unified_data"], "oclc_from_filename", filename)

        oclc_dict["file_unified_data"]["added_date_unified"]["date_oclc_scrape"] = "2025-01-01"

        # TODO:
        # * cover_url
        # * comments
        # * other/related OCLC numbers
        # * redirects
        # * Genre for fiction detection
        # * Full audit of all fields
        # * dict comments

        oclc_dicts.append(oclc_dict)
    return oclc_dicts


def get_aac_oclc_library_book_dicts(session: Session, key: str, values: list[str]) -> list[AacOclcLibraryBookDict]:
    if len(values) == 0:
        return []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "oclc_library":
            cursor.execute(
                "SELECT byte_offset, byte_length, primary_id FROM annas_archive_meta__aacid__worldcat WHERE primary_id IN %(values)s GROUP BY primary_id",
                {"values": [f"library__{int(value):013}" for value in values]},
            )
        else:
            raise Exception(f"Unexpected 'key' in get_aac_oclc_library_book_dicts: '{key}'")
    except Exception as err:
        print(f"Error in get_aac_oclc_library_book_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    record_offsets_and_lengths = []
    primary_ids = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        record_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        primary_ids.append(str(int(row["primary_id"].replace("library__", ""))))
    if len(record_offsets_and_lengths) == 0:
        return []

    aac_records_by_primary_id = {}
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "worldcat", record_offsets_and_lengths)):
        aac_record = orjson.loads(line_bytes)
        aac_records_by_primary_id[primary_ids[index]] = aac_record

    aac_oclc_library_book_dicts: list[AacOclcLibraryBookDict] = []
    for primary_id, aac_record in aac_records_by_primary_id.items():
        aac_oclc_library_book_dict: AacOclcLibraryBookDict = {
            "requested_func": "get_aac_oclc_library_book_dicts",
            "requested_key": key,
            "requested_value": primary_id,
            "canonical_record_url": f"/oclc_library/{primary_id}",
            "debug_url": f"/db/source_record/get_aac_oclc_library_book_dicts/{key}/{primary_id}.json.html",
            "oclc_library": primary_id,
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "aac_record": aac_record,
        }
        aac_oclc_library_book_dict["file_unified_data"]["added_date_unified"]["date_oclc_scrape"] = (
            datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
        )

        allthethings.utils.add_identifier_unified(aac_oclc_library_book_dict["file_unified_data"], "aacid", aac_record["aacid"])
        allthethings.utils.add_identifier_unified(aac_oclc_library_book_dict["file_unified_data"], "oclc_library", primary_id)
        allthethings.utils.add_identifier_unified(aac_oclc_library_book_dict["file_unified_data"], "oclc_library_name", aac_record["metadata"]["record"].get("institutionName") or "")
        allthethings.utils.add_identifier_unified(aac_oclc_library_book_dict["file_unified_data"], "oclc_library_code", aac_record["metadata"]["record"].get("oclcSymbol") or "")

        aac_oclc_library_book_dict["file_unified_data"]["title_best"] = aac_record["metadata"]["record"].get("institutionName") or ""

        aac_oclc_library_book_dict["file_unified_data"]["comments_multiple"].append(
            "\n".join(
                [
                    s
                    for s in dict.fromkeys(
                        [
                            aac_record["metadata"]["record"].get("institutionName") or "",
                            aac_record["metadata"]["record"].get("alsoCalled") or "",
                            aac_record["metadata"]["record"].get("institutionType") or "",
                            ", ".join(
                                [
                                    s
                                    for s in dict.fromkeys(
                                        [
                                            aac_record["metadata"]["record"].get("street1") or "",
                                            aac_record["metadata"]["record"].get("city") or "",
                                            aac_record["metadata"]["record"].get("state") or "",
                                            aac_record["metadata"]["record"].get("postalCode") or "",
                                            aac_record["metadata"]["record"].get("country") or "",
                                        ]
                                    )
                                    if s
                                ]
                            ),
                            ", ".join(
                                [
                                    s
                                    for s in dict.fromkeys(
                                        [
                                            str(aac_record["metadata"]["record"].get("latitude") or ""),
                                            str(aac_record["metadata"]["record"].get("longitude") or ""),
                                        ]
                                    )
                                    if s
                                ]
                            ),
                        ]
                    )
                    if s
                ]
            )
        )

        aac_oclc_library_book_dict["file_unified_data"]["content_type_best"] = "other"

        aac_oclc_library_book_dicts.append(aac_oclc_library_book_dict)

    return aac_oclc_library_book_dicts
