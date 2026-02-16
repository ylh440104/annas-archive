import shortuuid
import orjson
import uuid
import collections
from urllib.parse import urlparse, parse_qs, unquote

timestamp = "20260215T000000Z"
output_filename = f"annas_archive_meta__aacid__zhizhen_records__{timestamp}--{timestamp}.jsonl"

namespace = uuid.UUID("f8f99b31-50a8-4a6b-b0ee-e0c0f2a434f2")


def clean_url(full_url):
    """
    从完整的登录重定向 URL 中提取并解码 successurl 参数，返回简洁的实际 URL。
    如果不是登录重定向形式，直接返回原 URL。
    """
    if not isinstance(full_url, str) or not full_url.strip():
        return ""
    if "successurl=" not in full_url:
        return full_url.strip()

    try:
        parsed = urlparse(full_url)
        query = parse_qs(parsed.query)
        successurl = query.get("successurl", [None])[0]
        if successurl:
            return unquote(successurl).strip()
    except Exception as e:
        # 如果解析失败，记录错误并返回原 URL
        print(f"URL 清理失败: {full_url} - 错误: {e}")

    return full_url.strip()


def dict_factory(cursor, row):
    fields = [column[0] for column in cursor.description]
    return {key: value for key, value in zip(fields, row)}


TITLE_PREFIX = "http://ss.zhizhen.com/detail_"

seen_title_ids = set()
key_counts = collections.defaultdict(int)


def process_record(record):
    record_uuid = shortuuid.uuid()

    title_url = clean_url(record["zhizhen_title_url"])
    if not title_url.startswith(TITLE_PREFIX):
        # print(f"Invalid {title_url=} {record=}")
        title_id = "missing_id_" + shortuuid.encode(uuid.uuid5(namespace, orjson.dumps(row).decode()))
    else:
        title_id = title_url[len(TITLE_PREFIX) :]

    if hash(title_id) in seen_title_ids:
        return None
    seen_title_ids.add(hash(title_id))

    new_record = {
        "aacid": f"aacid__zhizhen_records__{timestamp}__{record_uuid}",
        "metadata": {
            "title_id": title_id,
            # "file_id": int(record['file_id']),
            **record,
        },
    }
    del new_record["metadata"]["zhizhen_title_url"]

    for key in list(new_record["metadata"].keys()):
        if new_record["metadata"][key] is None or new_record["metadata"][key] == "":
            del new_record["metadata"][key]
        else:
            key_counts[key] += 1

    return new_record


INPUT_FILENAMES = [
    "zhizhen_data42.jsonl",
    "zhizhen_data6.jsonl",
    "zhizhen_data34.jsonl",
    "zhizhen_data57.jsonl",
    "zhizhen_data56.jsonl",
    "zhizhen_data26.jsonl",
    "zhizhen_data18.jsonl",
    "zhizhen_data46.jsonl",
    "zhizhen_data13.jsonl",
    "other_server_synced/zhizhen_data46.jsonl",
    "other_server_synced/zhizhen_data47.jsonl",
    "other_server_synced/zhizhen_data49.jsonl",
    "other_server_synced/zhizhen_data50.jsonl",
    "other_server_synced/zhizhen_data52.jsonl",
    "other_server_synced/zhizhen_data53.jsonl",
    "other_server_synced/zhizhen_data48.jsonl",
    "zhizhen_data60.jsonl",
    "zhizhen_data36.jsonl",
    "zhizhen_data65.jsonl",
    "zhizhen_data43.jsonl",
    "zhizhen_data7.jsonl",
    "zhizhen_data62.jsonl",
    "zhizhen_data40.jsonl",
    "zhizhen_data20.jsonl",
    "zhizhen_data51.jsonl",
    "zhizhen_data59.jsonl",
    "zhizhen_data14.jsonl",
    "zhizhen_data19.jsonl",
    "zhizhen_data41.jsonl",
    "zhizhen_data2.jsonl",
    "zhizhen_data37.jsonl",
    "zhizhen_data38.jsonl",
    "zhizhen_data44.jsonl",
    "zhizhen_data27.jsonl",
    "zhizhen_data31.jsonl",
    "zhizhen_data9.jsonl",
    "zhizhen_data16.jsonl",
    "zhizhen_data22.jsonl",
    "zhizhen_data35.jsonl",
    "zhizhen_data3.jsonl",
    "zhizhen_data39.jsonl",
    "zhizhen_data4.jsonl",
    "zhizhen_data54.jsonl",
    "zhizhen_data30.jsonl",
    "zhizhen_data33.jsonl",
    "zhizhen_data15.jsonl",
    "zhizhen_data32.jsonl",
    "zhizhen_data28.jsonl",
    "zhizhen_data21.jsonl",
    "zhizhen_data55.jsonl",
    "zhizhen_data64.jsonl",
    "zhizhen_data45.jsonl",
    "zhizhen_data23.jsonl",
    "zhizhen_data63.jsonl",
    "zhizhen_data1.jsonl",
    "zhizhen_data12.jsonl",
    "zhizhen_data17.jsonl",
    "zhizhen_data25.jsonl",
    "zhizhen_data10.jsonl",
    "zhizhen_data61.jsonl",
    "zhizhen_data29.jsonl",
    "zhizhen_data5.jsonl",
    "zhizhen_data8.jsonl",
    "zhizhen_data24.jsonl",
    "zhizhen_data58.jsonl",
    "zhizhen_data11.jsonl",
]

with open(output_filename, "wb") as outfile:
    for input_filename in INPUT_FILENAMES:
        print(f"{input_filename=}")
        with open(input_filename, "rb") as input_file_handle:
            lines_in_file = 0
            for line in input_file_handle:
                lines_in_file += 1
                line = line.strip()
                if line == b"":
                    continue
                try:
                    row = orjson.loads(line)
                except Exception:
                    print(f"Invalid line: {line=}")
                    continue
                record = process_record(row)
                if record is None:
                    continue

                if len(seen_title_ids) % 1000000 == 0:
                    print(f"{len(seen_title_ids)=}")

                outfile.write(orjson.dumps(record, option=orjson.OPT_APPEND_NEWLINE))
            print(f"{lines_in_file=}")

print(f"Done! {key_counts.items()=}")
