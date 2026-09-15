import orjson
import orjsonl
import pathlib
import argparse
import concurrent.futures


def deep_sorted(key, obj):
    if key in ["fast_partner_urls", "slow_partner_urls"]:
        return deep_sorted(None, obj[0:2])

    if isinstance(obj, dict):
        return {k: deep_sorted(k, v) for k, v in sorted(obj.items(), key=str)}
    elif isinstance(obj, (list, tuple)):
        return obj.__class__(sorted((deep_sorted(None, e) for e in obj), key=str))
    else:
        return obj


def sort_file(file):
    print(f"Sorting {file}")
    with open(file, "rb") as f:
        file_content = f.read()
        if file_content.startswith(b"["):
            records = orjson.loads(file_content)
        else:
            records = orjsonl.load(file)

    with open(file, "wb") as f:
        f.write(orjson.dumps(deep_sorted(None, records), option=orjson.OPT_APPEND_NEWLINE | orjson.OPT_INDENT_2))


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("files", nargs="+", type=pathlib.Path)
    args = args.parse_args()

    sort_file

    with concurrent.futures.ProcessPoolExecutor() as executor:
        list(executor.map(sort_file, args.files))

    print(f"Sorted {len(args.files)} files")
