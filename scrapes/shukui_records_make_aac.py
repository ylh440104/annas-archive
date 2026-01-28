import shortuuid
import datetime
import orjson
import sqlite3
from collections import OrderedDict

timestamp = datetime.datetime.utcnow().strftime("%Y%m%dT000000Z")
output_filename = f"annas_archive_meta__aacid__shukui_records__{timestamp}--{timestamp}.jsonl"


def dict_factory(cursor, row):
    fields = [column[0] for column in cursor.description]
    return {key: value for key, value in zip(fields, row)}


def process_record(record):
    uuid = shortuuid.uuid()
    return {
        "aacid": f"aacid__shukui_records__{timestamp}__{uuid}",
        "metadata": {
            "torrent_basename": record["torrent"].rsplit("/", 1)[-1].replace(".torrent", ""),
            **record,
        },
    }


with open(output_filename, "wb") as outfile:
    shukui_db = sqlite3.connect("shukui_20230605.db")
    shukui_db.row_factory = dict_factory

    it = 0
    limit = 10000
    offset = limit
    while True:
        print(".")
        fetch = shukui_db.execute(f"SELECT * FROM meta_ebook LIMIT {limit} OFFSET {it}")
        it += offset
        rows = fetch.fetchall()
        if len(rows) == 0:
            break
        for row in rows:
            outfile.write(orjson.dumps(process_record(row), option=orjson.OPT_APPEND_NEWLINE))
