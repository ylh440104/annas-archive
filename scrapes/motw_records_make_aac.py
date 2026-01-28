import shortuuid
import datetime
import orjson
import sqlite3
from collections import OrderedDict

timestamp = datetime.datetime.utcnow().strftime("%Y%m%dT000000Z")
output_filename = f"annas_archive_meta__aacid__motw_records__{timestamp}--{timestamp}.jsonl"


def dict_factory(cursor, row):
    fields = [column[0] for column in cursor.description]
    return {key: value for key, value in zip(fields, row)}


def process_record(record):
    uuid = shortuuid.uuid()
    return {
        "aacid": f"aacid__motw_records__{timestamp}__{uuid}",
        "metadata": {
            "book_id": record["book_id"],
            **record,
        },
    }


with open(output_filename, "wb") as outfile:
    with open("motw_metadata.jsonl", "rb") as input_file_handle:
        for line in input_file_handle:
            line = line.strip()
            if line == b"":
                continue
            row = orjson.loads(line)
            outfile.write(orjson.dumps(process_record(row), option=orjson.OPT_APPEND_NEWLINE))
