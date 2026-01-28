import shortuuid
import datetime
import orjson
from collections import OrderedDict

# cat sklib/metadata.json | jq -c '.hits[].source' | sort | uniq > sklib.jsonl

timestamp = datetime.datetime.utcnow().strftime("%Y%m%dT000000Z")
output_filename = f"annas_archive_meta__aacid__sklib_records__{timestamp}--{timestamp}.jsonl"


def process_record(record):
    uuid = shortuuid.uuid()
    return {
        "aacid": f"aacid__sklib_records__{timestamp}__{uuid}",
        "metadata": {
            "ID": int(record["ID"]),
            **record,
        },
    }


with open(output_filename, "wb") as outfile:
    with open("sklib.jsonl", "rb") as input_file_handle:
        for line in input_file_handle:
            line = line.strip()
            if line == b"":
                continue
            row = orjson.loads(line)
            outfile.write(orjson.dumps(process_record(row), option=orjson.OPT_APPEND_NEWLINE))
