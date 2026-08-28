"""User upload source fetching functions."""

from typing import Any, Callable
import orjson
import base64
import hashlib
import datetime
import collections
import traceback
import xmltodict
import pymysql.cursors

from allthethings.page.types import (
    AacUploadBookDict,
    AacUploadBookDictRaw,
    AacRecord,
    CommentsDict,
)
from sqlalchemy.orm import Session
import allthethings.utils

from allthethings.page.helpers import (
    strip_description,
    get_bcp47_lang_codes,
    combine_bcp47_lang_codes,
    add_comments_to_dict,
    sort_by_length_and_filter_subsequences_with_longest_string_and_normalize_unicode,
)


def upload_book_exiftool_append(newlist: list[str], record: AacRecord, fieldname: str, transformation: Callable[[str], str] = lambda s: s) -> None:
    field = (record["metadata"].get("exiftool_output") or {}).get(fieldname)
    if field is None:
        pass
    elif isinstance(field, str):
        field = field.strip()
        if len(field) > 0:
            newlist.append(transformation(field))
    elif isinstance(field, int) or isinstance(field, float):
        newlist.append(transformation(str(field)))
    elif isinstance(field, list):
        field = ",".join([str(item).strip() for item in field])
        if len(field) > 0:
            newlist.append(transformation(field))
    else:
        raise Exception(f"Unexpected field in upload_book_exiftool_append: {record=} {fieldname=} {field=}")


def opf_extract_text(field: Any) -> list[str]:
    if type(field) is str:
        return [field]
    elif type(field) is dict:
        return [field["#text"]]
    elif type(field) is list:
        output: list[str] = []
        for item in field:
            output += opf_extract_text(item)
        return output
    else:
        raise Exception(f"Unexpected field in opf_extract_text: {field=}")


def get_aac_upload_book_dicts(session: Session, key: str, values: list[str]) -> list[AacUploadBookDict]:
    if len(values) == 0:
        return []
    if key == "md5":
        aac_key = "annas_archive_meta__aacid__upload_records.md5"
    else:
        raise Exception(f"Unexpected 'key' in get_aac_upload_book_dicts: '{key}'")

    aac_upload_book_dicts_raw: list[AacUploadBookDictRaw] = []
    try:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        cursor.execute(
            f"SELECT annas_archive_meta__aacid__upload_records.byte_offset AS record_byte_offset, annas_archive_meta__aacid__upload_records.byte_length AS record_byte_length, annas_archive_meta__aacid__upload_files.byte_offset AS file_byte_offset, annas_archive_meta__aacid__upload_files.byte_length AS file_byte_length, annas_archive_meta__aacid__upload_records.md5 AS md5 FROM annas_archive_meta__aacid__upload_records LEFT JOIN annas_archive_meta__aacid__upload_files ON (annas_archive_meta__aacid__upload_records.md5 = annas_archive_meta__aacid__upload_files.primary_id) WHERE {aac_key} IN %(values)s",
            {"values": [str(value) for value in values]},
        )

        upload_records_indexes = []
        upload_records_offsets_and_lengths = []
        upload_files_indexes = []
        upload_files_offsets_and_lengths = []
        records_by_md5 = collections.defaultdict(dict)
        files_by_md5 = collections.defaultdict(dict)
        for row_index, row in enumerate(list(cursor.fetchall())):
            upload_records_indexes.append(row_index)
            upload_records_offsets_and_lengths.append((row["record_byte_offset"], row["record_byte_length"]))
            if row.get("file_byte_offset") is not None:
                upload_files_indexes.append(row_index)
                upload_files_offsets_and_lengths.append((row["file_byte_offset"], row["file_byte_length"]))
        for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "upload_records", upload_records_offsets_and_lengths)):
            record = orjson.loads(line_bytes)
            records_by_md5[record["metadata"]["md5"]][record["aacid"]] = record
        for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "upload_files", upload_files_offsets_and_lengths)):
            file = orjson.loads(line_bytes)
            files_by_md5[file["metadata"]["md5"]][file["aacid"]] = file
        for md5 in list(dict.fromkeys(list(records_by_md5.keys()) + list(files_by_md5.keys()))):
            aac_upload_book_dicts_raw.append(
                {
                    "md5": md5,
                    "records": list(records_by_md5[md5].values()),
                    "files": list(files_by_md5[md5].values()),
                }
            )
    except Exception as err:
        print(f"Error in get_aac_upload_book_dicts_raw when querying {key}; {values}")
        print(repr(err))
        traceback.print_tb(err.__traceback__)
        return []

    opf_path_md5s_to_book_md5 = {}
    for aac_upload_book_dict_raw in aac_upload_book_dicts_raw:
        for record in aac_upload_book_dict_raw["records"]:
            filepath_raw = allthethings.utils.get_filepath_raw_from_upload_aac_metadata(record["metadata"])
            subcollection = record["aacid"].split("__")[1].removeprefix("upload_records_")
            # <basepath>/metadata.opf style
            metadata_opf_filepath_raw_base = subcollection.encode() + b"/" + filepath_raw.rsplit(b"/", 1)[0]
            metadata_opf_path = metadata_opf_filepath_raw_base + b"/metadata.opf"
            metadata_opf_path_md5 = hashlib.md5(metadata_opf_path).hexdigest()
            opf_path_md5s_to_book_md5[metadata_opf_path_md5] = aac_upload_book_dict_raw["md5"]
            # <basename>.opf style
            basename_opf_filepath_raw_base = subcollection.encode() + b"/" + filepath_raw.rsplit(b".", 1)[0]
            basename_opf_path = basename_opf_filepath_raw_base + b".opf"
            basename_opf_path_md5 = hashlib.md5(basename_opf_path).hexdigest()
            opf_path_md5s_to_book_md5[basename_opf_path_md5] = aac_upload_book_dict_raw["md5"]

    opf_path_md5s = list(opf_path_md5s_to_book_md5.keys())
    metadata_opf_upload_records_by_book_md5 = collections.defaultdict(list)
    if len(opf_path_md5s) > 0:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        cursor.execute("SELECT byte_offset, byte_length, filepath_raw_md5 FROM annas_archive_meta__aacid__upload_records WHERE filepath_raw_md5 IN %(opf_path_md5s)s", {"opf_path_md5s": opf_path_md5s})

        metadata_upload_records_path_md5s = []
        metadata_upload_records_offsets_and_lengths = []
        for row in list(cursor.fetchall()):
            metadata_upload_records_path_md5s.append(row["filepath_raw_md5"])
            metadata_upload_records_offsets_and_lengths.append((row["byte_offset"], row["byte_length"]))
        for index, line_bytes in enumerate(allthethings.utils.get_lines_from_aac_file(cursor, "upload_records", metadata_upload_records_offsets_and_lengths)):
            record = orjson.loads(line_bytes)
            filepath_raw_md5 = metadata_upload_records_path_md5s[index]
            book_md5 = opf_path_md5s_to_book_md5[filepath_raw_md5]
            metadata_opf_upload_records_by_book_md5[book_md5].append(record)

    aac_upload_book_dicts: list[AacUploadBookDict] = []
    for aac_upload_book_dict_raw in aac_upload_book_dicts_raw:
        aac_upload_book_dict: AacUploadBookDict = {
            "requested_func": "get_aac_upload_book_dicts",
            "requested_key": key,
            "requested_value": aac_upload_book_dict_raw["md5"],
            "canonical_record_url": "TODO:ALL_META_RECORDS",
            "debug_url": f"/db/source_record/get_aac_upload_book_dicts/{key}/{aac_upload_book_dict_raw['md5']}.json.html",
            "md5": aac_upload_book_dict_raw["md5"],
            "aa_upload_derived": {},
            "file_unified_data": allthethings.utils.make_file_unified_data(),
            "records": aac_upload_book_dict_raw["records"],
            "files": aac_upload_book_dict_raw["files"],
            "metadata_opf_upload_records": metadata_opf_upload_records_by_book_md5[aac_upload_book_dict_raw["md5"]],
        }
        aac_upload_book_dict["aa_upload_derived"]["subcollection_multiple"] = []
        aac_upload_book_dict["aa_upload_derived"]["pages_multiple"] = []
        aac_upload_book_dict["aa_upload_derived"]["source_multiple"] = []
        aac_upload_book_dict["aa_upload_derived"]["producer_multiple"] = []
        aac_upload_book_dict["aa_upload_derived"]["description_cumulative"] = []
        aac_upload_book_dict["aa_upload_derived"]["comments_cumulative"] = []
        aac_upload_book_dict["aa_upload_derived"]["original_filename_multiple"] = []
        aac_upload_book_dict["aa_upload_derived"]["potential_languages"] = []

        allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "md5", aac_upload_book_dict_raw["md5"])

        # Add .opf fields first, so they take precedence.
        for metadata_opf_upload_record in aac_upload_book_dict["metadata_opf_upload_records"]:
            allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "aacid", metadata_opf_upload_record["aacid"])
            if "serialized_files" not in metadata_opf_upload_record["metadata"]:
                subcollection = metadata_opf_upload_record["aacid"].split("__")[1].removeprefix("upload_records_")
                if (subcollection not in ["polish", "aaaaarg"]) and (
                    metadata_opf_upload_record["aacid"] not in ["aacid__upload_records_woz9ts_direct__20240627T212842Z__5953875__8hQMunSTyKk6q3TTXKA5eX"]
                ):
                    raise Exception(f"Warning: missing 'serialized_file' for .opf: {metadata_opf_upload_record['aacid']=} {subcollection=}")
                else:
                    continue
            for serialized_file in metadata_opf_upload_record["metadata"]["serialized_files"]:
                if not serialized_file["filename"].lower().endswith(".opf"):
                    continue
                opf_xml = base64.b64decode(serialized_file["data_base64"].encode()).decode(errors="backslashreplace")
                allthethings.utils.add_isbns_unified(aac_upload_book_dict["file_unified_data"], allthethings.utils.get_isbnlike(opf_xml))

                try:
                    opf_xml_dict = xmltodict.parse(opf_xml)
                except Exception:
                    if not serialized_file["filename"].startswith("badco/"):  # Known warnings
                        print(f"WARNING: opf_xml_dict couldn't be parsed in get_aac_upload_book_dicts: {metadata_opf_upload_record['aacid']=} {serialized_file['filename']=}")
                    continue
                opf_xml_dict_meta = opf_xml_dict["package"]["metadata"]

                if "dc:title" in opf_xml_dict_meta:
                    aac_upload_book_dict["file_unified_data"]["title_additional"] += opf_extract_text(opf_xml_dict_meta["dc:title"])
                if "dc:creator" in opf_xml_dict_meta:
                    aac_upload_book_dict["file_unified_data"]["author_additional"] += opf_extract_text(opf_xml_dict_meta["dc:creator"])
                if "dc:publisher" in opf_xml_dict_meta:
                    aac_upload_book_dict["file_unified_data"]["publisher_additional"] += opf_extract_text(opf_xml_dict_meta["dc:publisher"])
                if "dc:description" in opf_xml_dict_meta:
                    aac_upload_book_dict["aa_upload_derived"]["description_cumulative"] += opf_extract_text(opf_xml_dict_meta["dc:description"])
                if "dc:subject" in opf_xml_dict_meta:
                    aac_upload_book_dict["aa_upload_derived"]["description_cumulative"] += opf_extract_text(opf_xml_dict_meta["dc:subject"])
                if "dc:language" in opf_xml_dict_meta:
                    aac_upload_book_dict["aa_upload_derived"]["potential_languages"] += opf_extract_text(opf_xml_dict_meta["dc:language"])
                edition_varia_normalized = []
                edition_varia_normalized += [
                    (item.get("@content") or "").strip() for item in (opf_xml_dict_meta.get("meta") or []) if item.get("@name") == "calibre:series" and (item.get("@content") or "").strip() != ""
                ]
                edition_varia_normalized += [
                    (item.get("@content") or "").strip() for item in (opf_xml_dict_meta.get("meta") or []) if item.get("@name") == "calibre:series_index" and (item.get("@content") or "").strip() != ""
                ]
                if len(edition_varia_normalized) > 0:
                    aac_upload_book_dict["file_unified_data"]["edition_varia_additional"].append(", ".join(edition_varia_normalized))

        for file in aac_upload_book_dict["files"]:
            allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "aacid", file["aacid"])

            upload_file_date = datetime.datetime.strptime(file["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
            aac_upload_book_dict["file_unified_data"]["added_date_unified"]["date_upload_file"] = min(
                upload_file_date, aac_upload_book_dict["file_unified_data"]["added_date_unified"].get("date_upload_file") or upload_file_date
            )

        for record in aac_upload_book_dict["records"]:
            if "filesize" not in record["metadata"]:
                print(f"WARNING: filesize missing in aac_upload_record: {record=}")
                continue

            allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "aacid", record["aacid"])

            subcollection = record["aacid"].split("__")[1].removeprefix("upload_records_")
            aac_upload_book_dict["aa_upload_derived"]["subcollection_multiple"].append(subcollection)

            filepath_raw_bytes = allthethings.utils.get_filepath_raw_from_upload_aac_metadata(record["metadata"])
            filepath_raw_str = filepath_raw_bytes.decode(errors="backslashreplace")
            filepath_raw_str_lower = filepath_raw_bytes.decode(errors="backslashreplace")
            aac_upload_book_dict["aa_upload_derived"]["original_filename_multiple"].append(allthethings.utils.prefix_filepath("upload", f"{subcollection}/{filepath_raw_str}"))
            aac_upload_book_dict["file_unified_data"]["filesize_additional"].append(int(record["metadata"]["filesize"]))

            if (sha1 := (record["metadata"]["sha1"] or "").strip().lower()) != "":
                allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "sha1", sha1)
            if (sha256 := (record["metadata"]["sha256"] or "").strip().lower()) != "":
                allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "sha256", sha256)

            if "." in filepath_raw_str:
                extension = filepath_raw_str.rsplit(".", 1)[-1].lower()
                if (len(extension) <= 4) and (extension not in ["bin"]):
                    aac_upload_book_dict["file_unified_data"]["extension_additional"].append(extension)
            # Note that exiftool detects comic books as zip, so actual filename extension is still preferable in most cases.
            upload_book_exiftool_append(aac_upload_book_dict["file_unified_data"]["extension_additional"], record, "FileTypeExtension", transformation=lambda s: s.lower())

            upload_book_exiftool_append(aac_upload_book_dict["file_unified_data"]["title_additional"], record, "Title")
            if len(((record["metadata"].get("pikepdf_docinfo") or {}).get("/Title") or "").strip()) > 0:
                aac_upload_book_dict["file_unified_data"]["title_additional"].append(record["metadata"]["pikepdf_docinfo"]["/Title"].strip())

            upload_book_exiftool_append(aac_upload_book_dict["file_unified_data"]["author_additional"], record, "Author")
            if len(((record["metadata"].get("pikepdf_docinfo") or {}).get("/Author") or "").strip()) > 0:
                aac_upload_book_dict["file_unified_data"]["author_additional"].append(record["metadata"]["pikepdf_docinfo"]["/Author"].strip())
            upload_book_exiftool_append(aac_upload_book_dict["file_unified_data"]["author_additional"], record, "Creator")

            upload_book_exiftool_append(aac_upload_book_dict["file_unified_data"]["publisher_additional"], record, "Publisher")
            if len(((record["metadata"].get("pikepdf_docinfo") or {}).get("/Publisher") or "").strip()) > 0:
                aac_upload_book_dict["file_unified_data"]["publisher_additional"].append(record["metadata"]["pikepdf_docinfo"]["/Publisher"].strip())

            if (record["metadata"].get("total_pages") or 0) > 0:
                aac_upload_book_dict["aa_upload_derived"]["pages_multiple"].append(str(record["metadata"]["total_pages"]))
            upload_book_exiftool_append(aac_upload_book_dict["aa_upload_derived"]["pages_multiple"], record, "PageCount")

            upload_book_exiftool_append(aac_upload_book_dict["aa_upload_derived"]["description_cumulative"], record, "Description")
            if len(((record["metadata"].get("pikepdf_docinfo") or {}).get("/Description") or "").strip()) > 0:
                aac_upload_book_dict["aa_upload_derived"]["description_cumulative"].append(record["metadata"]["pikepdf_docinfo"]["/Description"].strip())
            if len((record["metadata"].get("pdftoc_output2_stdout") or "")) > 0:
                aac_upload_book_dict["aa_upload_derived"]["description_cumulative"].append(record["metadata"]["pdftoc_output2_stdout"].strip())
            upload_book_exiftool_append(aac_upload_book_dict["aa_upload_derived"]["description_cumulative"], record, "Keywords")
            upload_book_exiftool_append(aac_upload_book_dict["aa_upload_derived"]["description_cumulative"], record, "Subject")

            upload_book_exiftool_append(aac_upload_book_dict["aa_upload_derived"]["source_multiple"], record, "Source")

            upload_book_exiftool_append(aac_upload_book_dict["aa_upload_derived"]["producer_multiple"], record, "Producer")

            if (
                (record["metadata"].get("exiftool_failed") or False)
                and ("Wide character in print" not in ((record["metadata"].get("exiftool_output") or {}).get("error") or ""))
                and ("lit" not in aac_upload_book_dict["file_unified_data"]["extension_additional"])
                and ("txt" not in aac_upload_book_dict["file_unified_data"]["extension_additional"])
                and ("updb" not in aac_upload_book_dict["file_unified_data"]["extension_additional"])
            ):
                aac_upload_book_dict["file_unified_data"]["problems"].append({"type": "upload_exiftool_failed", "descr": "", "only_if_no_partner_server": False, "better_aarecord_id": ""})

            # Sadly metadata doesn’t often have reliable information about languages. Many tools seem to default to tagging with English when writing PDFs.
            # upload_book_exiftool_append(aac_upload_book_dict['aa_upload_derived']['potential_languages'], record, 'Language')
            # upload_book_exiftool_append(aac_upload_book_dict['aa_upload_derived']['potential_languages'], record, 'Languages')
            # if len(((record['metadata'].get('pikepdf_docinfo') or {}).get('/Language') or '').strip()) > 0:
            #     aac_upload_book_dict['aa_upload_derived']['potential_languages'].append(record['metadata']['pikepdf_docinfo']['/Language'] or '')
            # if len(((record['metadata'].get('pikepdf_docinfo') or {}).get('/Languages') or '').strip()) > 0:
            #     aac_upload_book_dict['aa_upload_derived']['potential_languages'].append(record['metadata']['pikepdf_docinfo']['/Languages'] or '')
            if "japanese_manga" in subcollection:
                aac_upload_book_dict["aa_upload_derived"]["potential_languages"].append("Japanese")
            elif "polish" in subcollection:
                aac_upload_book_dict["aa_upload_derived"]["potential_languages"].append("Polish")
            elif subcollection in ["longquan_archives"]:
                aac_upload_book_dict["aa_upload_derived"]["potential_languages"].append("Chinese")
            # elif subcollection in ['chinese_architecture']:
            #     pass # Has good ISBNs, and a diverse collection of languages, so depend on that.
            elif subcollection in ["airitibooks"]:
                pass  # Has good ISBNs, and a diverse collection of languages, so depend on that.
            if len(aac_upload_book_dict["aa_upload_derived"]["potential_languages"]) > 0:
                aac_upload_book_dict["file_unified_data"]["language_codes"] = combine_bcp47_lang_codes(
                    [get_bcp47_lang_codes(language) for language in aac_upload_book_dict["aa_upload_derived"]["potential_languages"]]
                )

            if len(str((record["metadata"].get("exiftool_output") or {}).get("Identifier") or "").strip()) > 0:
                allthethings.utils.add_isbns_unified(aac_upload_book_dict["file_unified_data"], allthethings.utils.get_isbnlike(str(record["metadata"]["exiftool_output"]["Identifier"] or "")))
            allthethings.utils.add_isbns_unified(
                aac_upload_book_dict["file_unified_data"],
                allthethings.utils.get_isbnlike(
                    "\n".join([filepath_raw_str] + aac_upload_book_dict["file_unified_data"]["title_additional"] + aac_upload_book_dict["aa_upload_derived"]["description_cumulative"])
                ),
            )

            doi_from_filepath = allthethings.utils.extract_doi_from_filepath(filepath_raw_str)
            if doi_from_filepath is not None:
                doi_from_filepath = doi_from_filepath.encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("doi:") - 10].decode(errors="replace")
                allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "doi", doi_from_filepath)
            doi_from_text = allthethings.utils.find_doi_in_text(
                "\n".join([filepath_raw_str] + aac_upload_book_dict["file_unified_data"]["title_additional"] + aac_upload_book_dict["aa_upload_derived"]["description_cumulative"])
            )
            if doi_from_text is not None:
                doi_from_text = doi_from_text.encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("doi:") - 10].decode(errors="replace")
                allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "doi", doi_from_text)

            if subcollection == "bpb9v_cadal":
                cadal_ssno_filename = allthethings.utils.extract_ssid_or_ssno_from_filepath(filepath_raw_str)
                if cadal_ssno_filename is not None:
                    allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "cadal_ssno", cadal_ssno_filename)
            if (subcollection in ["duxiu_epub", "duxiu_main", "duxiu_main2", "woz9ts_duxiu", "duxiu_main_202602"]) and (not filepath_raw_str.rsplit("/", 1)[-1].startswith("TS")):
                if ("/guji/" in filepath_raw_str_lower) or (".djvu" in filepath_raw_str_lower) or ("/djvu/" in filepath_raw_str_lower) or ("cadal" in filepath_raw_str_lower):
                    cadal_ssno_filename = allthethings.utils.extract_ssid_or_ssno_from_filepath(filepath_raw_str)
                    if cadal_ssno_filename is not None:
                        allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "cadal_ssno", cadal_ssno_filename)
                else:
                    duxiu_ssid_filename = allthethings.utils.extract_ssid_or_ssno_from_filepath(filepath_raw_str)
                    if duxiu_ssid_filename is not None:
                        allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "duxiu_ssid", duxiu_ssid_filename)
            if subcollection == "misc" and (filepath_raw_str.startswith("oo42hcksBxZYAOjqwGWu/SolenPapers/") or filepath_raw_str.startswith("oo42hcksBxZYAOjqwGWu/CCCC/")):
                normalized_filename = filepath_raw_str[len("oo42hcksBxZYAOjqwGWu/") :].replace(" (1)", "").replace(" (2)", "").replace(" (3)", "")
                allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "czech_oo42hcks_filename", normalized_filename)
            if subcollection in ["airitibooks"]:
                allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "airitibooks", filepath_raw_str.split("_", 1)[0])
            if subcollection == "chinese_2025_10" and filepath_raw_str.startswith("huawen_library/ebook/"):
                allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "huawen_library", filepath_raw_str.rsplit("/", 1)[-1])
            if subcollection == "chinese_2025_10" and filepath_raw_str.startswith("sciencereading1/"):
                allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "sciencereading", filepath_raw_str.rsplit("/", 1)[-1].rsplit(".", 1)[0])
            if subcollection == "chinese_2025_10" and filepath_raw_str.startswith("sciencereading3/"):
                allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "sciencereading", filepath_raw_str.rsplit("/", 1)[-1].rsplit(".", 1)[0])
            if subcollection == "shukui_net_cdl":
                allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "shukui", filepath_raw_str.rsplit("/", 1)[-1].rsplit(".", 1)[0])
            if subcollection == "twlibrary" and ("·" in filepath_raw_str):
                allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "twlibrary", filepath_raw_str.rsplit("/", 1)[-1].split("·", 1)[0])
            if subcollection == "hathi" and (filepath_raw_bytes in allthethings.utils.HATHI_UPLOAD_INDEX):
                allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "hathi", allthethings.utils.HATHI_UPLOAD_INDEX[filepath_raw_bytes])

            upload_record_date = datetime.datetime.strptime(record["aacid"].split("__")[2], "%Y%m%dT%H%M%SZ").isoformat().split("T", 1)[0]
            aac_upload_book_dict["file_unified_data"]["added_date_unified"]["date_upload_record"] = min(
                upload_record_date, aac_upload_book_dict["file_unified_data"]["added_date_unified"].get("date_upload_record") or upload_record_date
            )

            file_created_date = None
            create_date_field = (record["metadata"].get("exiftool_output") or {}).get("CreateDate") or ""
            if create_date_field != "":
                try:
                    file_created_date = datetime.datetime.strptime(create_date_field, "%Y:%m:%d %H:%M:%S%z").astimezone(datetime.timezone.utc).replace(tzinfo=None).isoformat().split("T", 1)[0]
                except Exception:
                    try:
                        file_created_date = datetime.datetime.strptime(create_date_field, "%Y:%m:%d %H:%M:%S").isoformat().split("T", 1)[0]
                    except Exception:
                        pass
            if file_created_date is not None:
                aac_upload_book_dict["file_unified_data"]["added_date_unified"]["date_file_created"] = min(
                    file_created_date, aac_upload_book_dict["file_unified_data"]["added_date_unified"].get("date_file_created") or file_created_date
                )

        if any([("duxiu" in subcollection) or ("chinese" in subcollection) for subcollection in aac_upload_book_dict["aa_upload_derived"]["subcollection_multiple"]]):
            # Don't do this for files since it almost always becomes garbled.
            # aac_upload_book_dict['aa_upload_derived']['original_filename_multiple'] += [allthethings.utils.attempt_fix_chinese_filepath(text) for text in aac_upload_book_dict['aa_upload_derived']['original_filename_multiple']]
            aac_upload_book_dict["file_unified_data"]["title_additional"] += [
                allthethings.utils.attempt_fix_chinese_uninterrupted_text(text) for text in aac_upload_book_dict["file_unified_data"]["title_additional"]
            ]
            aac_upload_book_dict["file_unified_data"]["author_additional"] += [
                allthethings.utils.attempt_fix_chinese_uninterrupted_text(text) for text in aac_upload_book_dict["file_unified_data"]["author_additional"]
            ]
            aac_upload_book_dict["file_unified_data"]["publisher_additional"] += [
                allthethings.utils.attempt_fix_chinese_uninterrupted_text(text) for text in aac_upload_book_dict["file_unified_data"]["publisher_additional"]
            ]
            aac_upload_book_dict["aa_upload_derived"]["source_multiple"] += [
                allthethings.utils.attempt_fix_chinese_uninterrupted_text(text) for text in aac_upload_book_dict["aa_upload_derived"]["source_multiple"]
            ]
            aac_upload_book_dict["aa_upload_derived"]["producer_multiple"] += [
                allthethings.utils.attempt_fix_chinese_uninterrupted_text(text) for text in aac_upload_book_dict["aa_upload_derived"]["producer_multiple"]
            ]
            aac_upload_book_dict["aa_upload_derived"]["description_cumulative"] += [
                allthethings.utils.attempt_fix_chinese_uninterrupted_text(text) for text in aac_upload_book_dict["aa_upload_derived"]["description_cumulative"]
            ]
            aac_upload_book_dict["aa_upload_derived"]["comments_cumulative"] += [
                allthethings.utils.attempt_fix_chinese_uninterrupted_text(text) for text in aac_upload_book_dict["aa_upload_derived"]["comments_cumulative"]
            ]

        if any(["degruyter" in subcollection for subcollection in aac_upload_book_dict["aa_upload_derived"]["subcollection_multiple"]]):
            aac_upload_book_dict["file_unified_data"]["title_additional"] = [title for title in aac_upload_book_dict["file_unified_data"]["title_additional"] if title != "Page not found"]

        aac_upload_book_dict["file_unified_data"]["filesize_best"] = next(iter(aac_upload_book_dict["file_unified_data"]["filesize_additional"]), 0)
        aac_upload_book_dict["file_unified_data"]["extension_best"] = next(iter(aac_upload_book_dict["file_unified_data"]["extension_additional"]), "")
        aac_upload_book_dict["file_unified_data"]["title_best"] = next(iter(aac_upload_book_dict["file_unified_data"]["title_additional"]), "")
        aac_upload_book_dict["file_unified_data"]["author_best"] = next(iter(aac_upload_book_dict["file_unified_data"]["author_additional"]), "")
        aac_upload_book_dict["file_unified_data"]["publisher_best"] = next(iter(aac_upload_book_dict["file_unified_data"]["publisher_additional"]), "")
        aac_upload_book_dict["aa_upload_derived"]["pages_best"] = next(iter(aac_upload_book_dict["aa_upload_derived"]["pages_multiple"]), "")
        aac_upload_book_dict["file_unified_data"]["stripped_description_best"] = strip_description(
            "\n\n".join(list(dict.fromkeys([descr for descr in aac_upload_book_dict["aa_upload_derived"]["description_cumulative"] if "Traceback (most recent call last)" not in descr])))
        )
        sources_joined = "\n".join(sort_by_length_and_filter_subsequences_with_longest_string_and_normalize_unicode(aac_upload_book_dict["aa_upload_derived"]["source_multiple"]))
        producers_joined = "\n".join(sort_by_length_and_filter_subsequences_with_longest_string_and_normalize_unicode(aac_upload_book_dict["aa_upload_derived"]["producer_multiple"]))
        aac_upload_book_dict["file_unified_data"]["comments_multiple"] = [
            s
            for s in dict.fromkeys(
                aac_upload_book_dict["aa_upload_derived"]["comments_cumulative"]
                + [
                    # TODO: pass through comments metadata in a structured way so we can add proper translations.
                    f"sources:\n{sources_joined}" if sources_joined != "" else "",
                    f"producers:\n{producers_joined}" if producers_joined != "" else "",
                ]
            )
            if s
        ]

        for ocaid in allthethings.utils.extract_ia_archive_org_from_string(aac_upload_book_dict["file_unified_data"]["stripped_description_best"]):
            allthethings.utils.add_identifier_unified(aac_upload_book_dict["file_unified_data"], "ocaid", ocaid)

        if "acm" in aac_upload_book_dict["aa_upload_derived"]["subcollection_multiple"]:
            aac_upload_book_dict["file_unified_data"]["content_type_best"] = "journal_article"
        elif "academia_edu" in aac_upload_book_dict["aa_upload_derived"]["subcollection_multiple"]:
            aac_upload_book_dict["file_unified_data"]["content_type_best"] = "journal_article"
        elif "nexus_stc_2026_03" in aac_upload_book_dict["aa_upload_derived"]["subcollection_multiple"]:
            aac_upload_book_dict["file_unified_data"]["content_type_best"] = "journal_article"
        elif "us_gov_tech_reports" in aac_upload_book_dict["aa_upload_derived"]["subcollection_multiple"]:
            aac_upload_book_dict["file_unified_data"]["content_type_best"] = "journal_article"
        elif "r_theses" in aac_upload_book_dict["aa_upload_derived"]["subcollection_multiple"]:
            aac_upload_book_dict["file_unified_data"]["content_type_best"] = "journal_article"
        elif "r_journals" in aac_upload_book_dict["aa_upload_derived"]["subcollection_multiple"]:
            aac_upload_book_dict["file_unified_data"]["content_type_best"] = "journal_article"
        elif "degruyter" in aac_upload_book_dict["aa_upload_derived"]["subcollection_multiple"]:
            if any("DeGruyter Journals" in filename for filename in aac_upload_book_dict["aa_upload_derived"]["original_filename_multiple"]):
                aac_upload_book_dict["file_unified_data"]["content_type_best"] = "journal_article"
            else:
                aac_upload_book_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"
        elif "japanese_manga" in aac_upload_book_dict["aa_upload_derived"]["subcollection_multiple"]:
            aac_upload_book_dict["file_unified_data"]["content_type_best"] = "book_comic"
        elif "magzdb" in aac_upload_book_dict["aa_upload_derived"]["subcollection_multiple"]:
            aac_upload_book_dict["file_unified_data"]["content_type_best"] = "magazine"
        elif "magazines" in aac_upload_book_dict["aa_upload_derived"]["subcollection_multiple"]:
            aac_upload_book_dict["file_unified_data"]["content_type_best"] = "magazine"
        elif "longquan_archives" in aac_upload_book_dict["aa_upload_derived"]["subcollection_multiple"]:
            aac_upload_book_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"
        elif "imslp" in aac_upload_book_dict["aa_upload_derived"]["subcollection_multiple"]:
            aac_upload_book_dict["file_unified_data"]["content_type_best"] = "musical_score"
        elif any("misc/music_books" in filename for filename in aac_upload_book_dict["aa_upload_derived"]["original_filename_multiple"]):
            aac_upload_book_dict["file_unified_data"]["content_type_best"] = "musical_score"
        elif any("misc/oo42hcksBxZYAOjqwGWu" in filename for filename in aac_upload_book_dict["aa_upload_derived"]["original_filename_multiple"]):
            aac_upload_book_dict["file_unified_data"]["content_type_best"] = "journal_article"
        elif "chinese_architecture" in aac_upload_book_dict["aa_upload_derived"]["subcollection_multiple"]:
            aac_upload_book_dict["file_unified_data"]["content_type_best"] = "book_nonfiction"

        for filename in aac_upload_book_dict["aa_upload_derived"]["original_filename_multiple"]:
            allthethings.utils.add_identifier_unified(
                aac_upload_book_dict["file_unified_data"], "filepath", filename.encode()[0 : allthethings.utils.AARECORDS_CODES_CODE_LENGTH - len("filepath:") - 10].decode(errors="replace")
            )

        aac_upload_dict_comments: CommentsDict = {
            **allthethings.utils.COMMON_DICT_COMMENTS,
            "requested_func": (
                "before",
                [
                    "This is a record of a file uploaded directly to Anna's Archive",
                    "Generated in `get_aac_upload_book_dicts`",
                    "More details at https://annas-archive.gl/datasets/upload",
                    allthethings.utils.DICT_COMMENTS_NO_API_DISCLAIMER,
                ],
            ),
            "records": ("before", ["Metadata from inspecting the file."]),
            "files": ("before", ["Short metadata on the file in our torrents."]),
            "aa_upload_derived": ("before", "Derived metadata."),
        }
        aac_upload_book_dicts.append(add_comments_to_dict(aac_upload_book_dict, aac_upload_dict_comments))

    return aac_upload_book_dicts
