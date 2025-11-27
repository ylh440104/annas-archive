import shortuuid
import datetime
import orjson
import csv
from collections import OrderedDict

timestamp = datetime.datetime.utcnow().strftime("%Y%m%dT000000Z")
output_filename = f"annas_archive_meta__aacid__huawen_library_records__{timestamp}--{timestamp}.jsonl"

def process_record(record):
    uuid = shortuuid.uuid()
    return {
        "aacid": f"aacid__huawen_library_records__{timestamp}__{uuid}",
        "metadata": record,
    }
with open(output_filename, 'wb') as outfile:
    rows_by_id = {}
    ids_without_filename = set()
    with open('huawen_library/metadata.txt', 'r') as input_file_handle:
        for index, row_arr in enumerate(csv.reader(input_file_handle, dialect='excel-tab')):
            if index == 0:
                continue
            row = {
                "id": str(row_arr[0]),
                "title": row_arr[1],
                "other_title": row_arr[2],
                "author": row_arr[3],
                "publishing_place": row_arr[4],
                "press": row_arr[5],
                "publication_data": row_arr[6],
                "version": row_arr[7],
                "pagination": row_arr[8],
                "enter_i": row_arr[9],
                "isbn": row_arr[10],
                "image_source": row_arr[11],
                "collection_agency": row_arr[12],
                "type": row_arr[13],
                "url": row_arr[14],
            }
            rows_by_id[row['id']] = row
            ids_without_filename.add(row['id'])

    with open('huawen_library/filename_id.csv', 'rb') as filename_file_handle:
        # We ignore the title (which have the unicode issues), so this way of decoding is fine.
        for index, row_arr in enumerate(csv.reader([line.decode('utf8', 'backslashreplace') for line in filename_file_handle])):
            if index == 0:
                continue

            row = {
                "filename": row_arr[0],
                **rows_by_id[row_arr[1]],
            }
            outfile.write(orjson.dumps(process_record(row), option=orjson.OPT_APPEND_NEWLINE))
            ids_without_filename.discard(row_arr[1])

    print(f"{len(ids_without_filename)=}")
    
    for row_index, row_id in enumerate(ids_without_filename):
        row = {
            "filename": f"no_matching_filename_{row_index}",
            **rows_by_id[row_id],
        }
        outfile.write(orjson.dumps(process_record(row), option=orjson.OPT_APPEND_NEWLINE))
