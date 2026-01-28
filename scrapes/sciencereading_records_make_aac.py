import shortuuid
import datetime
import orjson
import csv
from collections import OrderedDict

timestamp = datetime.datetime.utcnow().strftime("%Y%m%dT000000Z")
output_filename = f"annas_archive_meta__aacid__sciencereading_records__{timestamp}--{timestamp}.jsonl"


def process_record(record):
    uuid = shortuuid.uuid()
    return {
        "aacid": f"aacid__sciencereading_records__{timestamp}__{uuid}",
        "metadata": record,
    }


with open(output_filename, "wb") as outfile:
    with open("sciencereading/metadata.txt", "r") as input_file_handle:
        for index, row_arr in enumerate(csv.reader(input_file_handle)):
            if index == 0:
                continue
            row = {
                "id": row_arr[0],
                "title": row_arr[1],
                "author": row_arr[2],
                "isbn": row_arr[3],
                "publication_date": row_arr[4],
                "version": row_arr[5],
                "clc": row_arr[6],
                "discipline_classification": row_arr[7],
                "series": row_arr[8],
                "abstract": row_arr[9],
            }
            outfile.write(orjson.dumps(process_record(row), option=orjson.OPT_APPEND_NEWLINE))
