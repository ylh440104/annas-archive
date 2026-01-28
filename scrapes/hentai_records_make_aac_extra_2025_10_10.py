import shortuuid
import datetime
import orjson
from collections import OrderedDict

# unzstd --keep *.seekable.zst

old_filename = "annas_archive_meta__aacid__hentai_records__20241229T110308Z--20241229T110308Z.jsonl.seekable"

new_timestamp = "20251010T000000Z"
output_filename = f"annas_archive_meta__aacid__hentai_records__20241229T110308Z--{new_timestamp}.jsonl"

input_filenames = [
    "annas_archive_meta__aacid__upload_files_erotic__20241116T040935Z--20241116T063230Z.jsonl.seekable",
    "annas_archive_meta__aacid__upload_files_erotic__20241116T070153Z--20241116T092042Z.jsonl.seekable",
]


def process_record(record):
    aacid = record["aacid"]
    metadata = record["metadata"]
    ordered_record = OrderedDict()

    # Add 'old_aacid' with value from 'aacid'
    ordered_record["old_aacid"] = aacid

    # Add 'md5' next if it exists in metadata
    if "md5" in metadata:
        ordered_record["md5"] = metadata["md5"]

    # Add 'id' first if it exists in metadata
    if "id" in metadata:
        ordered_record["id"] = metadata["id"]

    # Add the rest of the metadata keys, excluding 'id' and 'md5'
    for key in metadata:
        if key not in ("id", "md5"):
            ordered_record[key] = metadata[key]

    uuid = shortuuid.uuid()
    return {
        "aacid": f"aacid__hentai_records__{new_timestamp}__{uuid}",
        "metadata": dict(ordered_record),
    }


with open(output_filename, "wb") as outfile:
    with open(old_filename, "r", encoding="utf-8") as infile:
        for line in infile:
            line = line.strip()
            if not line:
                continue  # Skip empty lines
            outfile.write(line.encode())
            outfile.write(b"\n")
    for filename in input_filenames:
        with open(filename, "r", encoding="utf-8") as infile:
            for line in infile:
                line = line.strip()
                if not line:
                    continue  # Skip empty lines
                try:
                    record = orjson.loads(line)
                    ordered_record = process_record(record)
                    outfile.write(orjson.dumps(ordered_record, option=orjson.OPT_APPEND_NEWLINE))
                except json.JSONDecodeError as e:
                    print(f"Skipping invalid JSON line in {filename}: {e}")
                    continue
