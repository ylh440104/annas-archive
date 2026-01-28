import shortuuid
import datetime
import orjson
from collections import OrderedDict

# cat ptpress/data.txt | jq -c '.data[]' > ptpress.jsonl

timestamp = datetime.datetime.utcnow().strftime("%Y%m%dT000000Z")
output_filename = f"annas_archive_meta__aacid__ptpress_records__{timestamp}--{timestamp}.jsonl"


def process_record(record):
    uuid = shortuuid.uuid()
    return {
        "aacid": f"aacid__ptpress_records__{timestamp}__{uuid}",
        "metadata": record,
    }


with open(output_filename, "wb") as outfile:
    with open("ptpress.jsonl", "rb") as input_file_handle:
        for line in input_file_handle:
            line = line.strip()
            if line == b"":
                continue
            row = orjson.loads(line)
            outfile.write(orjson.dumps(process_record(row), option=orjson.OPT_APPEND_NEWLINE))
