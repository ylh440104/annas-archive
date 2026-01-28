import shortuuid
import datetime
import orjson
import sqlite3
from collections import OrderedDict

timestamp = datetime.datetime.utcnow().strftime("%Y%m%dT000000Z")
output_filename = f"annas_archive_meta__aacid__twlibrary_records__{timestamp}--{timestamp}.jsonl"


def dict_factory(cursor, row):
    fields = [column[0] for column in cursor.description]
    return {key: value for key, value in zip(fields, row)}


def process_record(record):
    uuid = shortuuid.uuid()
    return {
        "aacid": f"aacid__twlibrary_records__{timestamp}__{uuid}",
        "metadata": {
            "file_id": int(record["file_id"]),
            **record,
        },
    }


with open(output_filename, "wb") as outfile:
    twlib_db = sqlite3.connect("twlib.db")
    twlib_db.row_factory = dict_factory

    it = 0
    limit = 10000
    offset = limit
    while True:
        print(".")
        fetch = twlib_db.execute(f"SELECT * FROM book_metadata LIMIT {limit} OFFSET {it}")
        it += offset
        rows = fetch.fetchall()
        if len(rows) == 0:
            break
        for row in rows:
            outfile.write(orjson.dumps(process_record(row), option=orjson.OPT_APPEND_NEWLINE))
