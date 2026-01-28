"""DuXiu/CADAL source fetching functions."""

from typing import Any, Literal, cast
import orjson
import re
import isbnlib
import datetime
import traceback
import collections
import base64
import fast_langdetect
import pymysql.cursors

from allthethings.page.types import (
    DuxiuDict,
    AacRecord,
    CommentsDict,
    LangDetectResponse,
)
from sqlalchemy.orm import Session
from allthethings.extensions import engine
import allthethings.utils

from allthethings.page.helpers import (
    strip_description,
    get_bcp47_lang_codes,
    combine_bcp47_lang_codes,
    add_comments_to_dict,
    sort_by_length_and_filter_subsequences_with_longest_string_and_normalize_unicode,
)


def duxiu_get_filename_decoded(aac_record: AacRecord) -> str:
    if "filename_decoded" in aac_record["metadata"]["record"]:
        return aac_record["metadata"]["record"]["filename_decoded"]
    else:
        decoded = base64.b64decode(aac_record["metadata"]["record"]["full_filepath_raw_base64"]).decode("utf8", "replace")
        if decoded.startswith("g7/data/dbook-data-fix_bad_decryption/"):
            return "g7/data/dbook-data-fix_bad_decryption/" + base64.b64decode(decoded[len("g7/data/dbook-data-fix_bad_decryption/") :]).decode("utf8", "replace")
        else:
            return decoded


def get_duxiu_dicts(session: Session, key: str, values: list[str], include_deep_transitive_md5s_size_path: bool) -> list[DuxiuDict]:
    if len(values) == 0:
        return []
    if key not in ["duxiu_ssid", "cadal_ssno", "cadal_books_search_uuid", "md5", "filename_decoded_basename"]:
        raise Exception(f"Unexpected 'key' in get_duxiu_dicts: '{key}'")

    if key == "cadal_books_search_uuid":
        primary_id_prefix = "cadal_table__books_search__uuid_"
    else:
        primary_id_prefix = f"{key}_"

    aac_records_by_primary_id = collections.defaultdict(dict)
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        if key == "md5":
            cursor.execute(
                'SELECT annas_archive_meta__aacid__duxiu_records.byte_offset, annas_archive_meta__aacid__duxiu_records.byte_length, annas_archive_meta__aacid__duxiu_files.primary_id, annas_archive_meta__aacid__duxiu_files.byte_offset AS generated_file_byte_offset, annas_archive_meta__aacid__duxiu_files.byte_length AS generated_file_byte_length FROM annas_archive_meta__aacid__duxiu_records JOIN annas_archive_meta__aacid__duxiu_files ON (CONCAT("md5_", annas_archive_meta__aacid__duxiu_files.md5) = annas_archive_meta__aacid__duxiu_records.primary_id OR annas_archive_meta__aacid__duxiu_files.md5 = annas_archive_meta__aacid__duxiu_records.md5) WHERE annas_archive_meta__aacid__duxiu_files.primary_id IN %(values)s',
                {"values": values},
            )
        elif key == "filename_decoded_basename":
            cursor.execute(
                "SELECT byte_offset, byte_length, filename_decoded_basename AS primary_id FROM annas_archive_meta__aacid__duxiu_records WHERE filename_decoded_basename IN %(values)s",
                {"values": values},
            )
        else:
            cursor.execute(
                "SELECT primary_id, byte_offset, byte_length FROM annas_archive_meta__aacid__duxiu_records WHERE primary_id IN %(values)s",
                {"values": [f"{primary_id_prefix}{value}" for value in values]},
            )
    except Exception as err:
        print(f"Error in get_duxiu_dicts when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    top_level_records: list[list[AacRecord | None]] = []
    duxiu_records_indexes: list[int] = []
    duxiu_records_offsets_and_lengths: list[tuple[int, int]] = []
    duxiu_files_indexes: list[int] = []
    duxiu_files_offsets_and_lengths: list[tuple[int, int]] = []
    for row_index, row in enumerate(list(cursor.fetchall())):
        duxiu_records_indexes.append(row_index)
        duxiu_records_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        if row.get("generated_file_byte_offset") is not None:
            duxiu_files_indexes.append(row_index)
            duxiu_files_offsets_and_lengths.append((row["generated_file_byte_offset"], row["generated_file_byte_length"]))
        top_level_records.append([{"primary_id": row["primary_id"]}, None])

    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "duxiu_records", duxiu_records_offsets_and_lengths)):
        record = top_level_records[duxiu_records_indexes[index]][0]
        assert record is not None
        record["aac"] = orjson.loads(line_bytes)
    for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "duxiu_files", duxiu_files_offsets_and_lengths)):
        top_level_records[duxiu_files_indexes[index]][1] = {"aac": orjson.loads(line_bytes)}

    for duxiu_record_dict, duxiu_file_dict in top_level_records:
        assert duxiu_record_dict is not None
        assert "aac" in duxiu_record_dict
        new_aac_record: AacRecord = cast(
            AacRecord,
            {
                **duxiu_record_dict["aac"],
                "primary_id": duxiu_record_dict["primary_id"],
            },
        )
        if duxiu_file_dict is not None:
            new_aac_record["generated_file_aacid"] = duxiu_file_dict["aac"]["aacid"]
            new_aac_record["generated_file_data_folder"] = duxiu_file_dict["aac"]["data_folder"]
            new_aac_record["generated_file_metadata"] = duxiu_file_dict["aac"]["metadata"]
        if "serialized_files" in new_aac_record["metadata"]["record"]:
            for serialized_file in new_aac_record["metadata"]["record"]["serialized_files"]:
                serialized_file["aa_derived_deserialized_gbk"] = ""
                try:
                    serialized_file["aa_derived_deserialized_gbk"] = base64.b64decode(serialized_file["data_base64"]).decode("gbk")
                except Exception:
                    pass

            new_aac_record["metadata"]["record"]["aa_derived_ini_values"] = {}
            for serialized_file in new_aac_record["metadata"]["record"]["serialized_files"]:
                if "bkmk.txt" in serialized_file["filename"].lower():
                    continue
                if "downpdg.log" in serialized_file["filename"].lower():
                    continue
                for line in serialized_file["aa_derived_deserialized_gbk"].split("\n"):
                    line = line.strip()
                    if "=" in line:
                        line_key, line_value = line.split("=", 1)
                        if line_value.strip() != "":
                            if line_key not in new_aac_record["metadata"]["record"]["aa_derived_ini_values"]:
                                new_aac_record["metadata"]["record"]["aa_derived_ini_values"][line_key] = []
                            new_aac_record["metadata"]["record"]["aa_derived_ini_values"][line_key].append(
                                {
                                    "aacid": new_aac_record["aacid"],
                                    "filename": serialized_file["filename"],
                                    "key": line_key,
                                    "value": line_value,
                                }
                            )

            if "SS号" in new_aac_record["metadata"]["record"]["aa_derived_ini_values"]:
                new_aac_record["metadata"]["record"]["aa_derived_duxiu_ssid"] = new_aac_record["metadata"]["record"]["aa_derived_ini_values"]["SS号"][0]["value"]
            else:
                # TODO: Only duxiu_ssid here? Or also CADAL?
                ssid_dir = allthethings.utils.extract_ssid_or_ssno_from_filepath(new_aac_record["metadata"]["record"]["pdg_dir_name"])
                if ssid_dir is not None:
                    new_aac_record["metadata"]["record"]["aa_derived_duxiu_ssid"] = ssid_dir
                else:
                    ssid_filename = allthethings.utils.extract_ssid_or_ssno_from_filepath(duxiu_get_filename_decoded(new_aac_record))
                    if ssid_filename is not None:
                        new_aac_record["metadata"]["record"]["aa_derived_duxiu_ssid"] = ssid_filename

        aac_records_by_primary_id[new_aac_record["primary_id"]][new_aac_record["aacid"]] = new_aac_record

    if key != "filename_decoded_basename":
        aa_derived_duxiu_ssids_to_primary_ids = collections.defaultdict(list)
        for primary_id, aac_records in aac_records_by_primary_id.items():
            for aac_record in aac_records.values():
                if "aa_derived_duxiu_ssid" in aac_record["metadata"]["record"]:
                    aa_derived_duxiu_ssids_to_primary_ids[aac_record["metadata"]["record"]["aa_derived_duxiu_ssid"]].append(primary_id)
        if len(aa_derived_duxiu_ssids_to_primary_ids) > 0:
            # Careful! Make sure this recursion doesn't loop infinitely.
            for record in get_duxiu_dicts(session, "duxiu_ssid", list(aa_derived_duxiu_ssids_to_primary_ids.keys()), include_deep_transitive_md5s_size_path=include_deep_transitive_md5s_size_path):
                for primary_id in aa_derived_duxiu_ssids_to_primary_ids[record["duxiu_ssid"]]:
                    for aac_record in record["aac_records"]:
                        # NOTE: It's important that we append these aac_records at the end, since we select the "best" records
                        # first, and any data we get directly from the fields associated with the file itself should take precedence.
                        if aac_record["aacid"] not in aac_records_by_primary_id[primary_id]:
                            aac_records_by_primary_id[primary_id][aac_record["aacid"]] = {"aac_record_added_because": "duxiu_ssid", **aac_record}

        filename_decoded_basename_to_primary_ids = collections.defaultdict(list)
        for primary_id, aac_records in aac_records_by_primary_id.items():
            for aac_record in aac_records.values():
                if "filename_decoded" in aac_record["metadata"]["record"]:
                    basename = duxiu_get_filename_decoded(aac_record).rsplit(".", 1)[0][0:250]  # Same logic as in MySQL query.
                    if len(basename) >= 5:  # Skip very short basenames as they might have too many hits.
                        filename_decoded_basename_to_primary_ids[basename].append(primary_id)
        if len(filename_decoded_basename_to_primary_ids) > 0:
            # Careful! Make sure this recursion doesn't loop infinitely.
            for record in get_duxiu_dicts(
                session, "filename_decoded_basename", list(filename_decoded_basename_to_primary_ids.keys()), include_deep_transitive_md5s_size_path=include_deep_transitive_md5s_size_path
            ):
                for primary_id in filename_decoded_basename_to_primary_ids[record["filename_decoded_basename"]]:
                    for aac_record in record["aac_records"]:
                        # NOTE: It's important that we append these aac_records at the end, since we select the "best" records
                        # first, and any data we get directly from the fields associated with the file itself should take precedence.
                        if aac_record["aacid"] not in aac_records_by_primary_id[primary_id]:
                            aac_records_by_primary_id[primary_id][aac_record["aacid"]] = {"aac_record_added_because": "filename_decoded_basename", **aac_record}

    duxiu_dicts: list[DuxiuDict] = []
    for primary_id, aac_records in aac_records_by_primary_id.items():
        # print(f"{primary_id=}, {aac_records=}")

        if key == "duxiu_ssid":
            requested_value = primary_id.replace("duxiu_ssid_", "")
        elif key == "cadal_ssno":
            requested_value = primary_id.replace("cadal_ssno_", "")
        elif key == "cadal_books_search_uuid":
            requested_value = primary_id.replace("cadal_table__books_search__uuid_", "")
        elif key == "md5":
            requested_value = primary_id
        elif key == "filename_decoded_basename":
            requested_value = primary_id
        else:
            raise Exception(f"Unexpected 'key' in get_duxiu_dicts: '{key}'")
        duxiu_dict: DuxiuDict = {
            "requested_func": "get_duxiu_dicts",
            "requested_key": key,
            "requested_value": requested_value,
            "canonical_record_url": "TODO:ALL_META_RECORDS",
            "debug_url": f"/db/source_record/get_duxiu_dicts/{key}/{requested_value}.json.html",
            cast(Literal["md5"], key): requested_value,  # union literal typed dict key not supported
        }

        duxiu_dict["duxiu_file"] = None
        duxiu_dict["aa_duxiu_derived"] = {}
        duxiu_dict["aa_duxiu_derived"]["source_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["title_additional"] = []
        duxiu_dict["aa_duxiu_derived"]["author_additional"] = []
        duxiu_dict["aa_duxiu_derived"]["publisher_additional"] = []
        duxiu_dict["aa_duxiu_derived"]["year_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["series_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["pages_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["duxiu_ssid_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["cadal_ssno_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["cadal_hj_collection_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["cadal_journal_collection_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["cadal_book_collection_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["isbn_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["issn_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["ean13_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["dxid_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["md5_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["header_md5_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["sha1_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["sha256_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["crc32_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["aacid_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["filesize_additional"] = []
        duxiu_dict["aa_duxiu_derived"]["original_filename_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["ini_values_multiple"] = []
        duxiu_dict["aa_duxiu_derived"]["description_cumulative"] = []
        duxiu_dict["aa_duxiu_derived"]["comments_cumulative"] = []
        duxiu_dict["aa_duxiu_derived"]["debug_language_codes"] = {}
        duxiu_dict["aa_duxiu_derived"]["language_codes"] = []
        duxiu_dict["aa_duxiu_derived"]["added_date_unified"] = {}
        duxiu_dict["aa_duxiu_derived"]["problems_infos"] = []
        duxiu_dict["aa_duxiu_derived"]["related_files"] = []
        duxiu_dict["aa_duxiu_derived"]["content_type_multiple"] = []
        duxiu_dict["aac_records"] = list(aac_records.values())

        if key == "duxiu_ssid":
            duxiu_dict["aa_duxiu_derived"]["duxiu_ssid_multiple"].append(duxiu_dict["duxiu_ssid"])
        elif key == "cadal_ssno":
            duxiu_dict["aa_duxiu_derived"]["cadal_ssno_multiple"].append(duxiu_dict["cadal_ssno"])
        elif key == "md5":
            duxiu_dict["aa_duxiu_derived"]["md5_multiple"].append(duxiu_dict["md5"])

        for aac_record in aac_records.values():
            duxiu_dict["aa_duxiu_derived"]["aacid_multiple"].append(aac_record["aacid"])
            duxiu_dict["aa_duxiu_derived"]["added_date_unified"]["date_duxiu_meta_scrape"] = max(
                duxiu_dict["aa_duxiu_derived"]["added_date_unified"].get("date_duxiu_meta_scrape") or "",
                datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0],
            )

            if aac_record["metadata"]["type"] == "dx_20240122__books":
                # 512w_final_csv has a bunch of incorrect records from dx_20240122__books deleted, so skip these entirely.
                # if len(aac_record['metadata']['record'].get('source') or '') > 0:
                #     duxiu_dict['aa_duxiu_derived']['source_multiple'].append(f"dx_20240122__books: {aac_record['metadata']['record']['source']} {aac_record['aacid']}")
                pass
            elif aac_record["metadata"]["type"] in ["512w_final_csv", "DX_corrections240209_csv"]:
                if aac_record["metadata"]["type"] == "512w_final_csv" and any([record["metadata"]["type"] == "DX_corrections240209_csv" for record in aac_records.values()]):
                    # Skip if there is also a correction.
                    pass

                duxiu_dict["aa_duxiu_derived"]["source_multiple"].append(f"{aac_record['metadata']['type']}: {aac_record['aacid']}")

                if len(aac_record["metadata"]["record"].get("title") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["title_additional"].append(aac_record["metadata"]["record"]["title"])
                if len(aac_record["metadata"]["record"].get("author") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["author_additional"].append(aac_record["metadata"]["record"]["author"])
                if len(aac_record["metadata"]["record"].get("publisher") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["publisher_additional"].append(aac_record["metadata"]["record"]["publisher"])
                if len(aac_record["metadata"]["record"].get("year") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["year_multiple"].append(aac_record["metadata"]["record"]["year"])
                if len(aac_record["metadata"]["record"].get("pages") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["pages_multiple"].append(aac_record["metadata"]["record"]["pages"])
                if len(aac_record["metadata"]["record"].get("dx_id") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["dxid_multiple"].append(aac_record["metadata"]["record"]["dx_id"])

                if len(aac_record["metadata"]["record"].get("isbn") or "") > 0:
                    identifiers = []
                    if aac_record["metadata"]["record"]["isbn_type"].startswith("multiple("):
                        identifier_values = aac_record["metadata"]["record"]["isbn"].split("_")
                        for index, identifier_type in enumerate(aac_record["metadata"]["record"]["isbn_type"][len("multiple(") : -len(")")].split(",")):
                            identifiers.append({"type": identifier_type, "value": identifier_values[index]})
                    elif aac_record["metadata"]["record"]["isbn_type"] != "none":
                        identifiers.append({"type": aac_record["metadata"]["record"]["isbn_type"], "value": aac_record["metadata"]["record"]["isbn"]})

                    for identifier in identifiers:
                        if identifier["type"] in ["ISBN-13", "ISBN-10", "CSBN"]:
                            duxiu_dict["aa_duxiu_derived"]["isbn_multiple"].append(identifier["value"])
                        elif identifier["type"] in ["ISSN-13", "ISSN-8"]:
                            duxiu_dict["aa_duxiu_derived"]["issn_multiple"].append(identifier["value"])
                        elif identifier["type"] == "EAN-13":
                            duxiu_dict["aa_duxiu_derived"]["ean13_multiple"].append(identifier["value"])
                        elif identifier["type"] in ["unknown", "unknow"]:
                            pass
                        else:
                            raise Exception(f"Unknown type of duxiu 512w_final_csv isbn_type {identifier['type']=}")
            elif aac_record["metadata"]["type"] == "dx_20240122__remote_files":
                # Too many cases of CADAL SSNO being marked as Duxiu SSID.
                if key in ["duxiu_ssid", "cadal_ssno"]:
                    continue

                if len(aac_record["metadata"]["record"].get("source") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["source_multiple"].append(f"dx_20240122__remote_files: {aac_record['metadata']['record']['source']} {aac_record['aacid']}")
                else:
                    duxiu_dict["aa_duxiu_derived"]["source_multiple"].append(f"dx_20240122__remote_files: {aac_record['aacid']}")

                # Too many cases of CADAL SSNO being marked as Duxiu SSID.
                # if len(str(aac_record['metadata']['record'].get('ss_id') or '')) > 0:
                #     duxiu_dict['aa_duxiu_derived']['duxiu_ssid_multiple'].append(aac_record['metadata']['record']['ss_id'])
                if len(aac_record["metadata"]["record"].get("dx_id") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["dxid_multiple"].append(aac_record["metadata"]["record"]["dx_id"])
                if len(aac_record["metadata"]["record"].get("isbn") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["isbn_multiple"].append(aac_record["metadata"]["record"]["isbn"])

                remote_files_related_file = {
                    "filepath": None,
                    "md5": None,
                    "header_md5": None,
                    "sha1": None,
                    "sha256": None,
                    "crc32": None,
                    "filesize": None,
                    "from": "dx_20240122__remote_files",
                    "aacid": aac_record["aacid"],
                }
                if len(aac_record["metadata"]["record"].get("md5") or "") > 0:
                    remote_files_related_file["md5"] = aac_record["metadata"]["record"]["md5"]
                if len(aac_record["metadata"]["record"].get("header_md5") or "") > 0:
                    remote_files_related_file["header_md5"] = aac_record["metadata"]["record"]["header_md5"]
                if (aac_record["metadata"]["record"].get("size") or 0) > 0:
                    remote_files_related_file["filesize"] = aac_record["metadata"]["record"]["size"]

                remote_files_filepath_components = []
                if len(aac_record["metadata"]["record"].get("path") or "") > 0:
                    remote_files_filepath_components.append(aac_record["metadata"]["record"]["path"])
                    if not aac_record["metadata"]["record"]["path"].endswith("/"):
                        remote_files_filepath_components.append("/")
                if len(aac_record["metadata"]["record"].get("filename") or "") > 0:
                    remote_files_filepath_components.append(aac_record["metadata"]["record"]["filename"])
                if len(remote_files_filepath_components) > 0:
                    remote_files_related_file["filepath"] = "".join(remote_files_filepath_components)

                duxiu_dict["aa_duxiu_derived"]["related_files"].append(remote_files_related_file)

            elif aac_record["metadata"]["type"] == "w_baidu_csv":
                duxiu_dict["aa_duxiu_derived"]["source_multiple"].append(f"{aac_record['metadata']['type']}: {aac_record['aacid']}")

                w_baidu_csv_related_file = {
                    "filepath": None,
                    "md5": None,
                    "header_md5": None,
                    "sha1": None,
                    "sha256": None,
                    "crc32": None,
                    "filesize": None,
                    "from": "dx_20240122__remote_files",
                    "aacid": aac_record["aacid"],
                }
                if len(aac_record["metadata"]["record"].get("md5") or "") > 0:
                    w_baidu_csv_related_file["md5"] = aac_record["metadata"]["record"]["md5"]
                if int(aac_record["metadata"]["record"].get("size") or "0") > 0:
                    w_baidu_csv_related_file["filesize"] = aac_record["metadata"]["record"]["size"]

                w_baidu_csv_filepath_components = []
                if len(aac_record["metadata"]["record"].get("path") or "") > 0:
                    w_baidu_csv_filepath_components.append(aac_record["metadata"]["record"]["path"])
                    if not aac_record["metadata"]["record"]["path"].endswith("/"):
                        w_baidu_csv_filepath_components.append("/")
                if len(aac_record["metadata"]["record"].get("filename") or "") > 0:
                    w_baidu_csv_filepath_components.append(aac_record["metadata"]["record"]["filename"])
                if len(w_baidu_csv_filepath_components) > 0:
                    w_baidu_csv_related_file["filepath"] = "".join(w_baidu_csv_filepath_components)

                duxiu_dict["aa_duxiu_derived"]["related_files"].append(w_baidu_csv_related_file)

            elif aac_record["metadata"]["type"] == "dx_toc_db__dx_toc":
                duxiu_dict["aa_duxiu_derived"]["source_multiple"].append(f"dx_toc_db__dx_toc: {aac_record['aacid']}")

                # TODO: Better parsing; maintain tree structure.
                toc_xml = aac_record["metadata"]["record"].get("toc_xml") or ""
                toc_matches = re.findall(r'id="([^"]+)" Caption="([^"]+)" PageNumber="([^"]+)"', toc_xml)
                if len(toc_matches) > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append("Bookmarks: " + "\n".join([f"{match[0]} (p{match[2]}): {match[1]}" for match in toc_matches]))

            # Cadal counts:
            # 2697526 "cadal_table__books_detail"
            # 2586604 "cadal_table__books_solr"
            # 598169 "cadal_table__books_aggregation"
            # 496624 "cadal_table__sa_collection_items"
            # 488130 "cadal_table__site_book_collection_items"
            # 480827 "cadal_table__books_search"
            # 271549 "cadal_table__site_journal_items"
            # 174752 "cadal_table__sa_newspaper_items"
            # 116116 "cadal_table__site_book_collections"
            # 5791 "cadal_table__site_journals"
            elif aac_record["metadata"]["type"] == "cadal_table__books_detail":
                duxiu_dict["aa_duxiu_derived"]["source_multiple"].append(f"cadal_table__books_detail: {aac_record['aacid']}")

                if len(aac_record["metadata"]["record"].get("title") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["title_additional"].append(aac_record["metadata"]["record"]["title"])
                if len(aac_record["metadata"]["record"].get("common_title") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["title_additional"].append(aac_record["metadata"]["record"]["common_title"])
                if len(aac_record["metadata"]["record"].get("creator") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["author_additional"].append(aac_record["metadata"]["record"]["creator"])
                if len(aac_record["metadata"]["record"].get("publisher") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["publisher_additional"].append(aac_record["metadata"]["record"]["publisher"])
                if len(aac_record["metadata"]["record"].get("isbn") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["isbn_multiple"].append(aac_record["metadata"]["record"]["isbn"])
                if len(aac_record["metadata"]["record"].get("date") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["year_multiple"].append(aac_record["metadata"]["record"]["date"])
                if len(aac_record["metadata"]["record"].get("page_num") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["pages_multiple"].append(aac_record["metadata"]["record"]["page_num"])
                if len(aac_record["metadata"]["record"].get("topic") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"topic: {aac_record['metadata']['record']['topic']}")
                if len(aac_record["metadata"]["record"].get("tags") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"tags: {aac_record['metadata']['record']['tags']}")
                if len(aac_record["metadata"]["record"].get("period") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"period: {aac_record['metadata']['record']['period']}")
                if len(aac_record["metadata"]["record"].get("period_year") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"period_year: {aac_record['metadata']['record']['period_year']}")
                if len(aac_record["metadata"]["record"].get("publication_place") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"publication_place: {aac_record['metadata']['record']['publication_place']}")
                if len(aac_record["metadata"]["record"].get("type") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"Type: {aac_record['metadata']['record']['type']}")

                bookmark_data = []

                def recurse_bookmark_data(bookmark_list, ids):
                    if bookmark_list is None:
                        return
                    for bookmark_index, bookmark_item in enumerate(bookmark_list):
                        bookmark_data.append(f"{ids}{(bookmark_index+1)}. (p{bookmark_item['displaypage']}) {bookmark_item['title']}")
                        if bookmark_item["children"] is not None:
                            recurse_bookmark_data(bookmark_item["children"], f"{ids}{(bookmark_index+1)}.")

                if (bookmark_json := aac_record["metadata"]["record"].get("contents")) is not None:
                    recurse_bookmark_data(orjson.loads(bookmark_json), "")
                if len(bookmark_data) > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append("Bookmarks:\n" + "\n".join(bookmark_data))
            elif aac_record["metadata"]["type"] == "cadal_table__books_solr":
                duxiu_dict["aa_duxiu_derived"]["source_multiple"].append(f"cadal_table__books_solr: {aac_record['aacid']}")

                if len(aac_record["metadata"]["record"].get("Title") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["title_additional"].append(aac_record["metadata"]["record"]["Title"])
                if len(aac_record["metadata"]["record"].get("CreateDate") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["year_multiple"].append(aac_record["metadata"]["record"]["CreateDate"])
                if len(aac_record["metadata"]["record"].get("ISBN") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["isbn_multiple"].append(aac_record["metadata"]["record"]["ISBN"])
                if len(aac_record["metadata"]["record"].get("Creator") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["author_additional"].append(aac_record["metadata"]["record"]["Creator"])
                if len(aac_record["metadata"]["record"].get("Publisher") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["publisher_additional"].append(aac_record["metadata"]["record"]["Publisher"])
                if len(aac_record["metadata"]["record"].get("Page") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["pages_multiple"].append(aac_record["metadata"]["record"]["Page"])
                if len(aac_record["metadata"]["record"].get("Description") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["description_cumulative"].append(aac_record["metadata"]["record"]["Description"])
                if len(aac_record["metadata"]["record"].get("Subject") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"Subject: {aac_record['metadata']['record']['Subject']}")
                if len(aac_record["metadata"]["record"].get("theme") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"theme: {aac_record['metadata']['record']['theme']}")
                if len(aac_record["metadata"]["record"].get("label") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"label: {aac_record['metadata']['record']['label']}")
                if len(aac_record["metadata"]["record"].get("HostID") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"HostID: {aac_record['metadata']['record']['HostID']}")
                if len(aac_record["metadata"]["record"].get("Contributor") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"Contributor: {aac_record['metadata']['record']['Contributor']}")
                if len(aac_record["metadata"]["record"].get("Relation") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"Relation: {aac_record['metadata']['record']['Relation']}")
                if len(aac_record["metadata"]["record"].get("Rights") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"Rights: {aac_record['metadata']['record']['Rights']}")
                if len(aac_record["metadata"]["record"].get("Format") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"Format: {aac_record['metadata']['record']['Format']}")
                if len(aac_record["metadata"]["record"].get("Type") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"Type: {aac_record['metadata']['record']['Type']}")
                if len(aac_record["metadata"]["record"].get("BookType") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"Type: {aac_record['metadata']['record']['BookType']}")
                if len(aac_record["metadata"]["record"].get("Coverage") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"Coverage: {aac_record['metadata']['record']['Coverage']}")
            elif aac_record["metadata"]["type"] == "cadal_table__books_search":
                duxiu_dict["aa_duxiu_derived"]["source_multiple"].append(f"{aac_record['metadata']['type']}: {aac_record['aacid']}")

                if (title_stripped := strip_description(aac_record["metadata"]["record"].get("title") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["title_additional"].append(title_stripped)
                if (creator_stripped := strip_description(aac_record["metadata"]["record"].get("creator") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["author_additional"].append(creator_stripped)
                if (publisher_stripped := strip_description(aac_record["metadata"]["record"].get("publisher") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["publisher_additional"].append(publisher_stripped)
                if (date_old_stripped := strip_description(aac_record["metadata"]["record"].get("date_old") or "")) != "":
                    potential_year_date_old = re.search(r"(\d\d\d\d)", date_old_stripped)
                    if potential_year_date_old is not None:
                        duxiu_dict["aa_duxiu_derived"]["year_multiple"].append(potential_year_date_old[0])
                if (keyword_stripped := strip_description(aac_record["metadata"]["record"].get("tags") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"tags: {keyword_stripped}")
                if (keyword_stripped := strip_description(aac_record["metadata"]["record"].get("topic") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"topic: {keyword_stripped}")
                if (keyword_stripped := strip_description(aac_record["metadata"]["record"].get("item_type") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"item_type: {keyword_stripped}")
                if (ssno_stripped := strip_description(aac_record["metadata"]["record"].get("ssno") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["cadal_ssno_multiple"].append(ssno_stripped)

                # All possible `type` fields:
                # 侨批 -- Overseas Chinese remittances
                # 其他 -- Others
                # 图形图像 -- Graphics and images
                # 地方志 -- Local chronicles
                # 当代学位论文 -- Contemporary dissertations
                # 当代期刊 -- Contemporary periodicals
                # 报纸 -- Newspapers
                # 民国图书 -- Republican-era books
                # 民国学位论文 -- Republican-era dissertations
                # 民国期刊 -- Republican-era periodicals
                # 满铁 -- South Manchuria Railway
                # 生活资料 -- Daily necessities
                # 视频 -- Videos
                # 音视频 -- Audio and video
                # 音频 -- Audio
                if (type_stripped := strip_description(aac_record["metadata"]["record"].get("type") or "")) != "":
                    if type_stripped in ["报纸", "当代期刊", "民国期刊", "地方志"]:
                        duxiu_dict["aa_duxiu_derived"]["content_type_multiple"].append("magazine")
                    if type_stripped in ["当代学位论文", "民国学位论文", "满铁", "生活资料"]:
                        duxiu_dict["aa_duxiu_derived"]["content_type_multiple"].append("book_nonfiction")
                    if type_stripped in ["图形图像", "视频", "音视频", "音频"]:
                        duxiu_dict["aa_duxiu_derived"]["content_type_multiple"].append("other")
            elif aac_record["metadata"]["type"] == "cadal_table__books_aggregation":
                duxiu_dict["aa_duxiu_derived"]["source_multiple"].append(f"{aac_record['metadata']['type']}: {aac_record['aacid']}")

                if (title_stripped := strip_description(aac_record["metadata"]["record"].get("title") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["title_additional"].append(title_stripped)
                if (title_old_stripped := strip_description(aac_record["metadata"]["record"].get("title_old") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["title_additional"].append(title_old_stripped)
                if (title_standard_stripped := strip_description(aac_record["metadata"]["record"].get("title_standard") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["title_additional"].append(title_standard_stripped)
                if (common_title_stripped := strip_description(aac_record["metadata"]["record"].get("common_title") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["title_additional"].append(common_title_stripped)
                if (common_title_standard_stripped := strip_description(aac_record["metadata"]["record"].get("common_title_standard") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["title_additional"].append(common_title_standard_stripped)

                if (creator_stripped := strip_description(aac_record["metadata"]["record"].get("creator") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["author_additional"].append(creator_stripped)
                if (creator_old_stripped := strip_description(aac_record["metadata"]["record"].get("creator_old") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["author_additional"].append(creator_old_stripped)

                if (publisher_stripped := strip_description(aac_record["metadata"]["record"].get("publisher") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["publisher_additional"].append(publisher_stripped)
                if (publisher_old_stripped := strip_description(aac_record["metadata"]["record"].get("publisher_old") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["publisher_additional"].append(publisher_old_stripped)

                if (series_stripped := strip_description(aac_record["metadata"]["record"].get("series") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["series_multiple"].append(series_stripped)

                if (pagenum_stripped := strip_description(aac_record["metadata"]["record"].get("pagenum") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["pages_multiple"].append(pagenum_stripped)

                if (description_stripped := strip_description(aac_record["metadata"]["record"].get("description") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["description_cumulative"].append(description_stripped)
                if (description_standard_stripped := strip_description(aac_record["metadata"]["record"].get("description_standard") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["description_cumulative"].append(description_standard_stripped)
                if (description_old_stripped := strip_description(aac_record["metadata"]["record"].get("description_old") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["description_cumulative"].append(description_old_stripped)

                if (date_stripped := strip_description(aac_record["metadata"]["record"].get("date") or "")) != "":
                    potential_year_date = re.search(r"(\d\d\d\d)", date_stripped)
                    if potential_year_date is not None:
                        duxiu_dict["aa_duxiu_derived"]["year_multiple"].append(potential_year_date[0])
                if (date_standard_stripped := strip_description(aac_record["metadata"]["record"].get("date_standard") or "")) != "":
                    potential_year_date_standard = re.search(r"(\d\d\d\d)", date_standard_stripped)
                    if potential_year_date_standard is not None:
                        duxiu_dict["aa_duxiu_derived"]["year_multiple"].append(potential_year_date_standard[0])
                if (date_old_stripped := strip_description(aac_record["metadata"]["record"].get("date_old") or "")) != "":
                    potential_year_date_old = re.search(r"(\d\d\d\d)", date_old_stripped)
                    if potential_year_date_old is not None:
                        duxiu_dict["aa_duxiu_derived"]["year_multiple"].append(potential_year_date_old[0])
                if (publish_date_stripped := strip_description(aac_record["metadata"]["record"].get("publish_date") or "")) != "":
                    potential_year_publish_date = re.search(r"(\d\d\d\d)", publish_date_stripped)
                    if potential_year_publish_date is not None:
                        duxiu_dict["aa_duxiu_derived"]["year_multiple"].append(potential_year_publish_date[0])

                if (language_stripped := strip_description(aac_record["metadata"]["record"].get("language") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["language_codes"] += get_bcp47_lang_codes(language_stripped)

                if (isbn_stripped := strip_description(aac_record["metadata"]["record"].get("isbn") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["isbn_multiple"] += isbn_stripped.split("；")
                if (ssno_stripped := strip_description(aac_record["metadata"]["record"].get("ssno") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["cadal_ssno_multiple"].append(ssno_stripped)
                if (dxid_stripped := strip_description(aac_record["metadata"]["record"].get("dxid") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["dxid_multiple"].append(dxid_stripped)
                if (parent_id_stripped := strip_description(aac_record["metadata"]["record"].get("parent_id") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["cadal_hj_collection_multiple"].append(parent_id_stripped)

                # All possible `type` fields:
                # 俄文图书 -- Russian books
                # 其他 -- Others
                # 其他外文图书 -- Other foreign language books
                # 古籍 -- Ancient books
                # 图形图像 -- Graphics and images
                # 地方志 -- Local chronicles
                # 当代图书 -- Contemporary books
                # 当代学位论文 -- Contemporary dissertations
                # 当代期刊 -- Contemporary periodicals
                # 德文图书 -- German books
                # 报纸 -- Newspapers
                # 民国图书 -- Republican era books
                # 民国期刊 -- Republican era periodicals
                # 法文图书 -- French books
                # 英文图书 -- English books
                # 音视频 -- Audio and video
                if (type_stripped := strip_description(aac_record["metadata"]["record"].get("type") or "")) != "":
                    if type_stripped in ["当代期刊", "地方志", "报纸", "民国期刊"]:
                        duxiu_dict["aa_duxiu_derived"]["content_type_multiple"].append("magazine")
                    if type_stripped in ["当代学位论文"]:
                        duxiu_dict["aa_duxiu_derived"]["content_type_multiple"].append("book_nonfiction")
                    if type_stripped in ["图形图像", "音视频"]:
                        duxiu_dict["aa_duxiu_derived"]["content_type_multiple"].append("other")

                if (tag_library_stripped := strip_description(aac_record["metadata"]["record"].get("tag_library") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"tag_library: {tag_library_stripped}")
                if (subject_stripped := strip_description(aac_record["metadata"]["record"].get("subject") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"subject: {subject_stripped}")
                if (subject_old_stripped := strip_description(aac_record["metadata"]["record"].get("subject_old") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"subject: {subject_old_stripped}")
                if (contributor_stripped := strip_description(aac_record["metadata"]["record"].get("contributor") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"contributor: {contributor_stripped}")
                if (contributor_old_stripped := strip_description(aac_record["metadata"]["record"].get("contributor_old") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"contributor: {contributor_old_stripped}")
                if (format_stripped := strip_description(aac_record["metadata"]["record"].get("format") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"format: {format_stripped}")
                if (source_stripped := strip_description(aac_record["metadata"]["record"].get("source") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"source: {source_stripped}")
                if (relation_stripped := strip_description(aac_record["metadata"]["record"].get("relation") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"relation: {relation_stripped}")
                if (coverage_stripped := strip_description(aac_record["metadata"]["record"].get("coverage") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"coverage: {coverage_stripped}")
                if (rights_stripped := strip_description(aac_record["metadata"]["record"].get("rights") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"rights: {rights_stripped}")
                if (unit_name_stripped := strip_description(aac_record["metadata"]["record"].get("unit_name") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"unit_name: {unit_name_stripped}")
                if (degree_awarding_unit_stripped := strip_description(aac_record["metadata"]["record"].get("degree_awarding_unit") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"degree_awarding_unit: {degree_awarding_unit_stripped}")
                if (mentor_name_stripped := strip_description(aac_record["metadata"]["record"].get("mentor_name") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"mentor_name: {mentor_name_stripped}")
                if (degree_name_stripped := strip_description(aac_record["metadata"]["record"].get("degree_name") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"degree_name: {degree_name_stripped}")
                if (redata_stripped := strip_description(aac_record["metadata"]["record"].get("redata") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"redata: {redata_stripped}")
                if (major_stripped := strip_description(aac_record["metadata"]["record"].get("major") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"major: {major_stripped}")
                if (guancang_unit_stripped := strip_description(aac_record["metadata"]["record"].get("guancang_unit") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"guancang_unit: {guancang_unit_stripped}")
                if (period_year_stripped := strip_description(aac_record["metadata"]["record"].get("period_year") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"period_year: {period_year_stripped}")
                if (publication_place_stripped := strip_description(aac_record["metadata"]["record"].get("publication_place") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"publication_place: {publication_place_stripped}")
                if (book_category_stripped := strip_description(aac_record["metadata"]["record"].get("book_category") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"book_category: {book_category_stripped}")
                if (resource_type_stripped := strip_description(aac_record["metadata"]["record"].get("resource_type") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"resource_type: {resource_type_stripped}")
                if (publisher_code_stripped := strip_description(aac_record["metadata"]["record"].get("publisher_code") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"publisher_code: {publisher_code_stripped}")
                if (fascicule_stripped := strip_description(aac_record["metadata"]["record"].get("fascicule") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"fascicule: {fascicule_stripped}")
                if (workway_stripped := strip_description(aac_record["metadata"]["record"].get("workway") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"workway: {workway_stripped}")
                if (publishway_stripped := strip_description(aac_record["metadata"]["record"].get("publishway") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"publishway: {publishway_stripped}")
                if (keyword_stripped := strip_description(aac_record["metadata"]["record"].get("keyword") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"keyword: {keyword_stripped}")
                if (creator_unit_stripped := strip_description(aac_record["metadata"]["record"].get("creator_unit") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"creator_unit: {creator_unit_stripped}")
                if (library_name_stripped := strip_description(aac_record["metadata"]["record"].get("library_name") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"library_name: {library_name_stripped}")
                if (fenlei_stripped := strip_description(aac_record["metadata"]["record"].get("fenlei") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"fenlei: {fenlei_stripped}")
                if (cnmarc_stripped := strip_description(aac_record["metadata"]["record"].get("cnmarc") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"cnmarc: {cnmarc_stripped}")
                if (remark_stripped := strip_description(aac_record["metadata"]["record"].get("remark") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"remark: {remark_stripped}")
            elif aac_record["metadata"]["type"] == "cadal_table__site_journal_items":
                duxiu_dict["aa_duxiu_derived"]["source_multiple"].append(f"{aac_record['metadata']['type']}: {aac_record['aacid']}")

                if len(aac_record["metadata"]["record"].get("date_year") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["year_multiple"].append(aac_record["metadata"]["record"]["date_year"])
                if (ssno_stripped := strip_description(aac_record["metadata"]["record"].get("ssno") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["cadal_ssno_multiple"].append(ssno_stripped)
                if (collection_id_stripped := strip_description(str(aac_record["metadata"]["record"].get("collection_id") or ""))) != "":
                    duxiu_dict["aa_duxiu_derived"]["cadal_journal_collection_multiple"].append(collection_id_stripped)
            elif aac_record["metadata"]["type"] == "cadal_table__site_book_collection_items":
                duxiu_dict["aa_duxiu_derived"]["source_multiple"].append(f"{aac_record['metadata']['type']}: {aac_record['aacid']}")

                if (title_stripped := strip_description(aac_record["metadata"]["record"].get("title") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["title_additional"].append(title_stripped)
                if (publisher_stripped := strip_description(aac_record["metadata"]["record"].get("publisher") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["publisher_additional"].append(publisher_stripped)
                if (date_stripped := strip_description(aac_record["metadata"]["record"].get("date") or "")) != "":
                    potential_year_date = re.search(r"(\d\d\d\d)", date_stripped)
                    if potential_year_date is not None:
                        duxiu_dict["aa_duxiu_derived"]["year_multiple"].append(potential_year_date[0])
                if (collection_id_stripped := strip_description(str(aac_record["metadata"]["record"].get("collection_id") or ""))) != "":
                    duxiu_dict["aa_duxiu_derived"]["cadal_book_collection_multiple"].append(collection_id_stripped)
            elif aac_record["metadata"]["type"] == "cadal_table__sa_collection_items":
                duxiu_dict["aa_duxiu_derived"]["source_multiple"].append(f"{aac_record['metadata']['type']}: {aac_record['aacid']}")

                if (date_stripped := strip_description(aac_record["metadata"]["record"].get("date") or "")) != "":
                    potential_year_date = re.search(r"(\d\d\d\d)", date_stripped)
                    if potential_year_date is not None:
                        duxiu_dict["aa_duxiu_derived"]["year_multiple"].append(potential_year_date[0])
                if (ssno_stripped := strip_description(aac_record["metadata"]["record"].get("ssno") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["cadal_ssno_multiple"].append(ssno_stripped)
                if (collection_ssno_stripped := strip_description(str(aac_record["metadata"]["record"].get("collection_ssno") or ""))) != "":
                    duxiu_dict["aa_duxiu_derived"]["cadal_hj_collection_multiple"].append(collection_ssno_stripped)
            elif aac_record["metadata"]["type"] == "cadal_table__sa_newspaper_items":
                duxiu_dict["aa_duxiu_derived"]["source_multiple"].append(f"{aac_record['metadata']['type']}: {aac_record['aacid']}")

                if len(aac_record["metadata"]["record"].get("date_year") or "") > 0:
                    duxiu_dict["aa_duxiu_derived"]["year_multiple"].append(aac_record["metadata"]["record"]["date_year"])
                if (ssno_stripped := strip_description(aac_record["metadata"]["record"].get("ssno") or "")) != "":
                    duxiu_dict["aa_duxiu_derived"]["cadal_ssno_multiple"].append(ssno_stripped)
                if (collection_ssno_stripped := strip_description(str(aac_record["metadata"]["record"].get("collection_ssno") or ""))) != "":
                    duxiu_dict["aa_duxiu_derived"]["cadal_hj_collection_multiple"].append(collection_ssno_stripped)
            elif aac_record["metadata"]["type"] == "aa_catalog_files":
                duxiu_dict["aa_duxiu_derived"]["source_multiple"].append(f"{aac_record['metadata']['type']}: {aac_record['aacid']}")

                if len(aac_record.get("generated_file_aacid") or "") > 0:
                    duxiu_dict["duxiu_file"] = {
                        "aacid": aac_record["generated_file_aacid"],
                        "data_folder": aac_record["generated_file_data_folder"],
                        "filesize": aac_record["generated_file_metadata"]["filesize"],
                        "extension": "pdf",
                    }
                    # Make sure to prepend these, in case there is another 'aa_catalog_files' entry without a generated_file.
                    # No need to check for include_deep_transitive_md5s_size_path here, because generated_file_aacid only exists
                    # for the primary (non-transitive) md5 record.
                    duxiu_dict["aa_duxiu_derived"]["aacid_multiple"].append(aac_record["generated_file_aacid"])
                    duxiu_dict["aa_duxiu_derived"]["md5_multiple"] = [aac_record["generated_file_metadata"]["md5"], aac_record["generated_file_metadata"]["original_md5"]] + duxiu_dict[
                        "aa_duxiu_derived"
                    ]["md5_multiple"]
                    duxiu_dict["aa_duxiu_derived"]["filesize_additional"] = [int(aac_record["generated_file_metadata"]["filesize"])] + duxiu_dict["aa_duxiu_derived"]["filesize_additional"]

                    duxiu_dict["aa_duxiu_derived"]["added_date_unified"]["date_duxiu_filegen"] = (
                        datetime.datetime.strptime(aac_record["generated_file_aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
                    )

                    duxiu_filename_decoded = duxiu_get_filename_decoded(aac_record)
                    directory_prefix = ""
                    record_timestamp = datetime.datetime.strptime(aac_record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
                    if (record_timestamp < "2025-01-01") and (not duxiu_filename_decoded.startswith("g/")):
                        directory_prefix = "initial_release/"
                    duxiu_dict["aa_duxiu_derived"]["original_filename_multiple"] = [allthethings.utils.prefix_filepath("duxiu", directory_prefix + duxiu_filename_decoded)] + duxiu_dict[
                        "aa_duxiu_derived"
                    ]["original_filename_multiple"]

                    # Only check for problems when we have generated_file_aacid, since that indicates this is the main file record.
                    # TODO: actually index the final pdfs, and check if pdg_broken_files are indeed missing from the pdf (e.g. https://annas-archive.org/md5/9ee19234549c1ce47bf3cd9baeca506a is a false positive).
                    if (len(aac_record["metadata"]["record"]["pdg_broken_files"]) > 3) and ("dbook-data-fix_bad_decryption" not in duxiu_filename_decoded):
                        duxiu_dict["aa_duxiu_derived"]["problems_infos"].append(
                            {
                                "duxiu_problem_type": "pdg_broken_files",
                                "pdg_broken_files_len": len(aac_record["metadata"]["record"]["pdg_broken_files"]),
                            }
                        )
                else:
                    related_file = {
                        "filepath": duxiu_get_filename_decoded(aac_record),
                        "md5": aac_record["metadata"]["record"]["md5"],
                        "header_md5": aac_record["metadata"]["record"]["header_md5"].lower(),
                        "sha1": aac_record["metadata"]["record"]["sha1"].lower(),
                        "sha256": aac_record["metadata"]["record"]["sha256"].lower(),
                        "crc32": hex(aac_record["metadata"]["record"]["crc32"]).replace("0x", ""),
                        "filesize": int(aac_record["metadata"]["record"]["filesize"]),
                        "from": "aa_catalog_files",
                        "aacid": aac_record["aacid"],
                    }
                    duxiu_dict["aa_duxiu_derived"]["related_files"].append(related_file)

                aa_derived_ini_values = aac_record["metadata"]["record"]["aa_derived_ini_values"]
                for aa_derived_ini_values_list in aa_derived_ini_values.values():
                    duxiu_dict["aa_duxiu_derived"]["ini_values_multiple"] += aa_derived_ini_values_list
                for ini_value in aa_derived_ini_values.get("SS号") or []:  # NOTE:TITLE_SSID Important that this is above Title below, because we use it there.
                    duxiu_dict["aa_duxiu_derived"]["duxiu_ssid_multiple"].append(ini_value["value"])
                for ini_value in (aa_derived_ini_values.get("Title") or []) + (aa_derived_ini_values.get("书名") or []):
                    if ini_value["value"] not in duxiu_dict["aa_duxiu_derived"]["duxiu_ssid_multiple"]:  # NOTE:TITLE_SSID: Here.
                        duxiu_dict["aa_duxiu_derived"]["title_additional"].append(ini_value["value"])
                for ini_value in (aa_derived_ini_values.get("Author") or []) + (aa_derived_ini_values.get("作者") or []):
                    duxiu_dict["aa_duxiu_derived"]["author_additional"].append(ini_value["value"])
                for ini_value in aa_derived_ini_values.get("出版社") or []:
                    duxiu_dict["aa_duxiu_derived"]["publisher_additional"].append(ini_value["value"])
                for ini_value in aa_derived_ini_values.get("丛书名") or []:
                    duxiu_dict["aa_duxiu_derived"]["series_multiple"].append(ini_value["value"])
                for ini_value in aa_derived_ini_values.get("出版日期") or []:
                    potential_year = re.search(r"(\d\d\d\d)", ini_value["value"])
                    if potential_year is not None:
                        duxiu_dict["aa_duxiu_derived"]["year_multiple"].append(potential_year[0])
                for ini_value in aa_derived_ini_values.get("页数") or []:
                    duxiu_dict["aa_duxiu_derived"]["pages_multiple"].append(ini_value["value"])
                for ini_value in aa_derived_ini_values.get("ISBN号") or []:
                    duxiu_dict["aa_duxiu_derived"]["isbn_multiple"].append(ini_value["value"])
                for ini_value in aa_derived_ini_values.get("DX号") or []:
                    duxiu_dict["aa_duxiu_derived"]["dxid_multiple"].append(ini_value["value"])

                for ini_value in aa_derived_ini_values.get("参考文献格式") or []:  # Reference format
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"参考文献格式: {ini_value['value']}")
                for ini_value in aa_derived_ini_values.get("原书定价") or []:  # Original Book Pricing
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"原书定价: {ini_value['value']}")
                for ini_value in aa_derived_ini_values.get("中图法分类号") or []:  # CLC Classification Number # TODO: more proper handling than throwing in description
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"中图法分类号: {ini_value['value']}")
                for ini_value in aa_derived_ini_values.get("主题词") or []:  # Keywords
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"主题词: {ini_value['value']}")
                for ini_value in aa_derived_ini_values.get("Subject") or []:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"Subject: {ini_value['value']}")
                for ini_value in aa_derived_ini_values.get("Keywords") or []:
                    duxiu_dict["aa_duxiu_derived"]["comments_cumulative"].append(f"Keywords: {ini_value['value']}")

                if "aa_derived_duxiu_ssid" in aac_record["metadata"]["record"]:
                    duxiu_dict["aa_duxiu_derived"]["duxiu_ssid_multiple"].append(aac_record["metadata"]["record"]["aa_derived_duxiu_ssid"])
            else:
                raise Exception(f"Unknown type of duxiu metadata type {aac_record['metadata']['type']=}")

        duxiu_dict["file_unified_data"] = allthethings.utils.make_file_unified_data()
        duxiu_dict["file_unified_data"]["extension_best"] = (duxiu_dict["duxiu_file"]["extension"] or "").lower() if duxiu_dict.get("duxiu_file") is not None else ""
        duxiu_dict["file_unified_data"]["title_additional"] = duxiu_dict["aa_duxiu_derived"]["title_additional"]
        duxiu_dict["file_unified_data"]["author_additional"] = duxiu_dict["aa_duxiu_derived"]["author_additional"]
        duxiu_dict["file_unified_data"]["publisher_additional"] = duxiu_dict["aa_duxiu_derived"]["publisher_additional"]
        duxiu_dict["file_unified_data"]["year_additional"] = duxiu_dict["aa_duxiu_derived"]["year_multiple"]
        duxiu_dict["file_unified_data"]["filesize_additional"] = duxiu_dict["aa_duxiu_derived"]["filesize_additional"]
        duxiu_dict["file_unified_data"]["added_date_unified"] = duxiu_dict["aa_duxiu_derived"]["added_date_unified"]

        if include_deep_transitive_md5s_size_path:
            for related_file in duxiu_dict["aa_duxiu_derived"]["related_files"]:
                related_file_directory_prefix = ""
                if related_file["aacid"] is not None:
                    duxiu_dict["aa_duxiu_derived"]["aacid_multiple"].append(related_file["aacid"])

                    related_filefilegen_date = datetime.datetime.strptime(related_file["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
                    if (related_filefilegen_date < "2025-01-01") and (not related_file["filepath"].startswith("g/")):
                        related_file_directory_prefix = "/initial_release"
                if related_file["md5"] is not None:
                    duxiu_dict["aa_duxiu_derived"]["md5_multiple"].append(related_file["md5"])
                if related_file["header_md5"] is not None:
                    duxiu_dict["aa_duxiu_derived"]["header_md5_multiple"].append(related_file["header_md5"])
                if related_file["sha1"] is not None:
                    duxiu_dict["aa_duxiu_derived"]["sha1_multiple"].append(related_file["sha1"])
                if related_file["sha256"] is not None:
                    duxiu_dict["aa_duxiu_derived"]["sha256_multiple"].append(related_file["sha256"])
                if related_file["crc32"] is not None:
                    duxiu_dict["aa_duxiu_derived"]["crc32_multiple"].append(related_file["crc32"])
                if related_file["filesize"] is not None:
                    duxiu_dict["aa_duxiu_derived"]["filesize_additional"].append(related_file["filesize"])
                if related_file["filepath"] is not None:
                    if not related_file["filepath"].startswith("/"):
                        related_file_directory_prefix += "/"
                    duxiu_dict["aa_duxiu_derived"]["original_filename_multiple"].append(
                        allthethings.utils.prefix_filepath("duxiu", "related_files" + related_file_directory_prefix + related_file["filepath"])
                    )

        allthethings.utils.add_isbns_unified(duxiu_dict["file_unified_data"], duxiu_dict["aa_duxiu_derived"]["isbn_multiple"])
        allthethings.utils.add_isbns_unified(
            duxiu_dict["file_unified_data"],
            allthethings.utils.get_isbnlike(
                "\n".join(
                    duxiu_dict["aa_duxiu_derived"]["original_filename_multiple"] + duxiu_dict["aa_duxiu_derived"]["description_cumulative"] + duxiu_dict["aa_duxiu_derived"]["comments_cumulative"]
                )
            ),
        )
        for duxiu_ssid in duxiu_dict["aa_duxiu_derived"]["duxiu_ssid_multiple"]:
            allthethings.utils.add_identifier_unified(duxiu_dict["file_unified_data"], "duxiu_ssid", duxiu_ssid)
        for cadal_ssno in duxiu_dict["aa_duxiu_derived"]["cadal_ssno_multiple"]:
            allthethings.utils.add_identifier_unified(duxiu_dict["file_unified_data"], "cadal_ssno", cadal_ssno)
        for cadal_hj_collection in duxiu_dict["aa_duxiu_derived"]["cadal_hj_collection_multiple"]:
            allthethings.utils.add_classification_unified(duxiu_dict["file_unified_data"], "cadal_hj_collection", cadal_hj_collection)
        for cadal_journal_collection in duxiu_dict["aa_duxiu_derived"]["cadal_journal_collection_multiple"]:
            allthethings.utils.add_classification_unified(duxiu_dict["file_unified_data"], "cadal_journal_collection", cadal_journal_collection)
        for cadal_book_collection in duxiu_dict["aa_duxiu_derived"]["cadal_book_collection_multiple"]:
            allthethings.utils.add_classification_unified(duxiu_dict["file_unified_data"], "cadal_book_collection", cadal_book_collection)
        for issn in duxiu_dict["aa_duxiu_derived"]["issn_multiple"]:
            allthethings.utils.add_issn_unified(duxiu_dict["file_unified_data"], issn)
        for ean13 in duxiu_dict["aa_duxiu_derived"]["ean13_multiple"]:
            allthethings.utils.add_identifier_unified(duxiu_dict["file_unified_data"], "ean13", ean13)
        for dxid in duxiu_dict["aa_duxiu_derived"]["dxid_multiple"]:
            allthethings.utils.add_identifier_unified(duxiu_dict["file_unified_data"], "duxiu_dxid", dxid)
        for md5 in duxiu_dict["aa_duxiu_derived"]["md5_multiple"]:
            allthethings.utils.add_identifier_unified(duxiu_dict["file_unified_data"], "md5", md5)
        for aacid in duxiu_dict["aa_duxiu_derived"]["aacid_multiple"]:
            allthethings.utils.add_identifier_unified(duxiu_dict["file_unified_data"], "aacid", aacid)
        for filepath in duxiu_dict["aa_duxiu_derived"]["original_filename_multiple"]:
            allthethings.utils.add_identifier_unified(
                duxiu_dict["file_unified_data"], "filepath", filepath.encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("filepath:") - 10].decode(errors="replace")
            )
            if filepath.startswith("duxiu/g/data/duxiu_and_related/twlibrary/"):
                allthethings.utils.add_identifier_unified(duxiu_dict["file_unified_data"], "twlibrary", filepath.rsplit("/", 1)[-1].split("·", 1)[0])

        # We know this collection is mostly Chinese language, so mark as Chinese if any of these (lightweight) tests pass.
        identifiers_unified = duxiu_dict["file_unified_data"]["identifiers_unified"]
        if "isbn13" in identifiers_unified:
            isbnlib_info = isbnlib.info(identifiers_unified["isbn13"][0])
            if "china" in isbnlib_info.lower():
                duxiu_dict["file_unified_data"]["language_codes"] = ["zh"]
        else:  # If there is an isbn13 and it's not from China, then there's a good chance it's a foreign work, so don't do the language detect in that case.
            language_detect_string = " ".join(
                list(dict.fromkeys(duxiu_dict["aa_duxiu_derived"]["title_additional"] + duxiu_dict["aa_duxiu_derived"]["author_additional"] + duxiu_dict["aa_duxiu_derived"]["publisher_additional"]))
            )
            langdetect_response: LangDetectResponse = {}
            try:
                langdetect_response = cast(LangDetectResponse, fast_langdetect.detect(language_detect_string))
            except Exception:
                pass
            duxiu_dict["aa_duxiu_derived"]["debug_language_codes"] = {"langdetect_response": langdetect_response}

            if langdetect_response.get("lang") in ["zh", "ja", "ko"] and cast(float, langdetect_response.get("score", 0)) > 0.5:  # Somewhat arbitrary cutoff for any CJK lang.
                duxiu_dict["file_unified_data"]["language_codes"] = ["zh"]

        duxiu_dict["file_unified_data"]["title_best"] = next(iter(duxiu_dict["aa_duxiu_derived"]["title_additional"]), "")
        duxiu_dict["file_unified_data"]["author_best"] = next(iter(duxiu_dict["aa_duxiu_derived"]["author_additional"]), "")
        duxiu_dict["file_unified_data"]["publisher_best"] = next(iter(duxiu_dict["aa_duxiu_derived"]["publisher_additional"]), "")
        duxiu_dict["file_unified_data"]["year_best"] = next(iter(duxiu_dict["aa_duxiu_derived"]["year_multiple"]), "")
        duxiu_dict["file_unified_data"]["series_best"] = next(iter(duxiu_dict["aa_duxiu_derived"]["series_multiple"]), "")
        duxiu_dict["file_unified_data"]["content_type_best"] = next(iter(duxiu_dict["aa_duxiu_derived"]["content_type_multiple"]), "")
        duxiu_dict["file_unified_data"]["filesize_best"] = next(iter(duxiu_dict["aa_duxiu_derived"]["filesize_additional"]), 0)
        duxiu_dict["file_unified_data"]["stripped_description_best"] = strip_description("\n\n".join(list(dict.fromkeys(duxiu_dict["aa_duxiu_derived"]["description_cumulative"]))))
        _sources_joined = "\n".join(sort_by_length_and_filter_subsequences_with_longest_string_and_normalize_unicode(duxiu_dict["aa_duxiu_derived"]["source_multiple"]))
        related_files_joined = "\n".join(
            sort_by_length_and_filter_subsequences_with_longest_string_and_normalize_unicode(
                [
                    " — ".join([f"{key}:{related_file[key]}" for key in ["filepath", "md5", "filesize"] if related_file[key] is not None])
                    for related_file in duxiu_dict["aa_duxiu_derived"]["related_files"]
                ]
            )
        )
        duxiu_dict["file_unified_data"]["comments_multiple"] = [
            s
            for s in dict.fromkeys(
                duxiu_dict["aa_duxiu_derived"]["comments_cumulative"]
                + [
                    # TODO: pass through comments metadata in a structured way so we can add proper translations.
                    # For now remove sources, it's not useful enough and it's still in the JSON.
                    # f"sources:\n{sources_joined}" if sources_joined != "" else "",
                    f"related_files:\n{related_files_joined}" if related_files_joined != "" else "",
                ]
            )
            if s
        ]
        duxiu_dict["file_unified_data"]["edition_varia_best"] = ", ".join(
            [
                s
                for s in dict.fromkeys(
                    [
                        next(iter(duxiu_dict["aa_duxiu_derived"]["series_multiple"]), ""),
                        next(iter(duxiu_dict["aa_duxiu_derived"]["year_multiple"]), ""),
                    ]
                )
                if s
            ]
        )
        for filesize in duxiu_dict["aa_duxiu_derived"]["filesize_additional"]:
            if filesize != 0:
                allthethings.utils.add_classification_unified(duxiu_dict["file_unified_data"], "filesize_bytes", filesize)

        for duxiu_problem_info in duxiu_dict["aa_duxiu_derived"]["problems_infos"]:
            if duxiu_problem_info["duxiu_problem_type"] == "pdg_broken_files":
                # TODO:TRANSLATE bring back translation: dummy_translation_affected_files = gettext('page.md5.box.download.affected_files')
                # but later when actually rendering the page.
                # TODO: not covered by local fixtures.
                duxiu_dict["file_unified_data"]["problems"].append(
                    {"type": "duxiu_pdg_broken_files", "descr": f"{duxiu_problem_info['pdg_broken_files_len']} affected pages", "only_if_no_partner_server": False, "better_aarecord_id": ""}
                )
            else:
                raise Exception(f"Unknown duxiu_problem_type: {duxiu_problem_info=}")

        duxiu_dict_derived_comments: CommentsDict = {
            **allthethings.utils.COMMON_DICT_COMMENTS,
            "source_multiple": ("before", ["Sources of the metadata."]),
            "md5_multiple": ("before", ["Includes both our generated MD5, and the original file MD5."]),
            "filesize_additional": ("before", ["Includes both our generated file’s size, and the original filesize.", "Our generated filesize should be the first listed."]),
            "original_filename_multiple": ("before", ["Original filenames."]),
            "ini_values_multiple": ("before", ["Extracted .ini-style entries from serialized_files."]),
            "language_codes": ("before", ["Our inferred language codes (BCP 47).", "Gets set to 'zh' if the ISBN is Chinese, or if the language detection finds a CJK lang."]),
            "duxiu_ssid_multiple": ("before", ["Duxiu SSID, often extracted from .ini-style values or filename (8 digits)." "This is then used to bring in more metadata."]),
            "title_best": (
                "before",
                [
                    "For the DuXiu collection, these 'best' fields pick the first value from the '_multiple' fields."
                    "The first values are metadata taken directly from the files, followed by metadata from associated DuXiu SSID records."
                ],
            ),
        }
        duxiu_dict["aa_duxiu_derived"] = add_comments_to_dict(duxiu_dict["aa_duxiu_derived"], duxiu_dict_derived_comments)

        duxiu_dict_comments: CommentsDict = {
            **allthethings.utils.COMMON_DICT_COMMENTS,
            "requested_func": ("before", ["This is a DuXiu/related metadata record.", "More details at https://annas-archive.li/datasets/duxiu", allthethings.utils.DICT_COMMENTS_NO_API_DISCLAIMER]),
            "duxiu_file": ("before", ["Information on the actual file in our collection (see torrents)."]),
            "aa_duxiu_derived": ("before", "Derived metadata."),
            "aac_records": ("before", "Metadata records from the 'duxiu_records' file, which is a compilation of metadata from various sources."),
        }
        duxiu_dicts.append(add_comments_to_dict(duxiu_dict, duxiu_dict_comments))

    # TODO: Book covers.
    # TODO: Mostly Chinese, detect non-Chinese based on English text or chars in title?
    # TODO: Other types:
    #   - `dx_20240122__remote_files` and `w_baidu_csv` show as metadata directly. And include versions with uuids.
    #   - `07oso_duxiu_metadata` integration (didn't bother this time since too small and too much overlap).
    #   - `duxiu_meta_crawl` integration (didn't bother this time since too small and too much overlap).
    #   - `release_note_for_chinese_2024_08_csv` integration (didn't seem to add enough new information).
    #   - `release_note_for_starrysky_250127_csv` integration (didn't seem to add enough new information).
    #   - `release_note_for_pdg_files_csv` integration (didn't seem to add enough new information).
    #   - `cadal_final_list_csv` integration (didn't seem to add enough new information).

    return duxiu_dicts
