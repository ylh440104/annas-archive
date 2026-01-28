import shortuuid
import datetime
import orjson
import csv
from collections import OrderedDict

timestamp = datetime.datetime.utcnow().strftime("%Y%m%dT000000Z")
output_filename = f"annas_archive_meta__aacid__wanfang_records__{timestamp}--{timestamp}.jsonl"


def process_record(record):
    uuid = shortuuid.uuid()
    return {
        "aacid": f"aacid__wanfang_records__{timestamp}__{uuid}",
        "metadata": record,
    }


with open(output_filename, "wb") as outfile:
    with open("wanfang metadata.csv", "r") as input_file_handle:
        for index, row_arr in enumerate(csv.reader(input_file_handle)):
            if index == 0:
                continue
            row = {
                "id": row_arr[3],
                "province": row_arr[0],
                "title1": row_arr[1],
                "cover": row_arr[2],
                "url": row_arr[4],
                "title2": row_arr[5],
                "intro": row_arr[6],
                "compiling_staff": row_arr[7],
                "compilation_unit": row_arr[8],
                "content_time_limit": row_arr[9],
                "publication_date": row_arr[10],
                "publishing_unit": row_arr[11],
                "isbn": row_arr[12],
            }
            outfile.write(orjson.dumps(process_record(row), option=orjson.OPT_APPEND_NEWLINE))
