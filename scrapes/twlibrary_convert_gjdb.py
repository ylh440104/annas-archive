#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import re
import sys
import csv
import json
import glob
import sqlite3
import difflib
import zipfile
import collections
import html.parser

# twlibrary
# =========
#
# * Original name: 台湾图书馆馆藏书籍（2T）
# * Official sites:
#   - https://rbook.ncl.edu.tw/NCLSearch/
#   - https://catalog.digitalarchives.tw/Organization/Organization.jsp
#
# ## Metadata
#
# Original metadata files:
#
# * `【新】台湾特藏目录.xlsx`: The catalog that matches files and metadata.
# * `台湾特藏预览.zip`: Catalog index program. It has a encrypted metadata database `guji.dbx`.
# * `guji_decrypted.db`: `guji.dbx` decrypted.
#
# `convert_gjdb.py`: The conversion program.
#
# `twlib.db`: Processed metadata result. Combined `guji.dbx` and `【新】台湾特藏目录.xlsx`.
#
# * db_id: Primary key in `guji.dbx`
# * mlid: Original book id (原序号)
# * file_id: Number prefix in filename
# * title: Book title
# * author: Book author
# * version: Book version
# * location: Current physical location (現藏者)
# * book_id: Library book id (書號)
# * index_id: Library book index id (索書號)
# * year: Publish year
# * cover: Cover image file
# * tid2: Unknown, not needed, in `guji.dbx`
# * orig_filename: Filename in `【新】台湾特藏目录.xlsx`
# * filename: Filename of the actual file
# * pages: Page number, or image number
# * metadata: Parsed detail metadata
#
# All metadata keys:
#
# * 正題名: 17351
# * 拼音題名: 14781
# * 作者姓名: 15570
# * 四部類目: 12127
# * 版本: 16654
# * 卷數: 13156
# * 裝訂: 12617
# * 數量: 16219
# * 書號: 17351
# * 索書號: 15933
# * 現藏者: 17351
# * 序跋者: 6408
# * 序跋: 6298
# * 收藏印記: 7792
# * 版本行款: 10508
# * 出版地: 5569
# * 出版年(中曆): 10073
# * 出版年(西曆): 10673
# * 高廣: 9833
# * 其它題名: 3083
# * 現藏者國家: 3288
# * 附註項: 5408
# * 刻工: 1540
# * 共同創作者姓名: 2969
# * 題跋釋文: 1048
# * 開放頁數: 20
# * 來源: 1
#
# ## File
#
# All books are jpg in zip file.
#
# Files with long filename has been renamed to a short name.
# There is a `.{short_filename}.name` file containing the original filename.

re_name_file = re.compile(r"^\.(.+)\.name$")
re_char_sub = re.compile(r"\{([0-9A-Z]{2,8})\}", re.I)


class MetadataParser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.text = ""
        self.current_th = None
        self.metadata_items = []

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.current_th = None
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag == "th":
            self.current_th = self.text
        elif tag == "td":
            self.metadata_items.append((self.current_th, self.text))
        self.text = ""
        if self.stack[-1] == tag:
            self.stack.pop()

    def handle_data(self, data):
        self.text += data

    @classmethod
    def parse_html_string(cls, s):
        parser = cls()
        parser.feed(s)
        parser.close()
        return parser.metadata_items


def make_insert(d):
    keys, values = zip(*d.items())
    return ", ".join(keys), ", ".join("?" * len(values)), values


def make_update(d):
    keys, values = zip(*d.items())
    return ", ".join(k + "=?" for k in keys), values


def junk_fn(x):
    return x in "()[]（）;；、"


def title_similarity(a, b):
    if a is None:
        a = ""
    if b is None:
        b = ""
    if a == b:
        return 1
    return difflib.SequenceMatcher(junk_fn, a, b, False).ratio()


def init_db(output_dbfile):
    db = sqlite3.connect(output_dbfile)
    db.row_factory = sqlite3.Row
    cur = db.cursor()
    cur.execute(
        "CREATE TABLE IF NOT EXISTS book_metadata ("
        "db_id INTEGER PRIMARY KEY,"
        "mlid INTEGER,"
        "file_id INTEGER,"
        "title TEXT,"
        "author TEXT,"
        "version TEXT,"
        "location TEXT,"
        "book_id TEXT,"
        "index_id TEXT,"
        "year TEXT,"
        "cover TEXT,"
        "tid2 INTEGER,"
        "orig_filename TEXT,"
        "filename TEXT,"
        "pages INTEGER,"
        "metadata TEXT"
        ")"
    )
    cur.execute("CREATE INDEX IF NOT EXISTS idx_book_metadata_mlid ON book_metadata (mlid)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_book_metadata_file_id ON book_metadata (file_id)")
    return db


def check_long_filename(filename):
    path, basename = os.path.split(filename)
    name_file = os.path.join(path, ".%s.name" % basename)
    if os.path.isfile(name_file):
        with open(name_file, "r", encoding="utf-8") as f:
            return f.read()
    return filename


char_map = {
    "227530": "群",
    "23357E": "蒘",
    "4B6053": "類",
    "225A74": "𪼇",
    "223540": "譜",
    "222864": "塵",
    "2A363B": "(疒既)",
    "235D55": "麐",
}


def char_sub(match):
    char_id = match.group(1)
    if len(char_id) == 8:
        return bytes.fromhex(char_id).decode("utf-8")
    elif char_id in char_map:
        return char_map[char_id]
    return match.group(0)


def fix_unicode_substitutions(s):
    if not s:
        return s
    return html.unescape(re_char_sub.sub(char_sub, s))


def metadata_field_stat(db):
    cur = db.cursor()
    cur.execute("SELECT qita FROM gjshu2")
    fields = {}
    for row in cur:
        metadata = MetadataParser.parse_html_string(row[0])
        for key, value in metadata:
            if key in fields:
                fields[key] += 1
            else:
                fields[key] = 1
    return fields


# {'正題名': 17351,
#  '拼音題名': 14781,
#  '作者姓名': 15570,
#  '四部類目': 12127,
#  '版本': 16654,
#  '卷數': 13156,
#  '裝訂': 12617,
#  '數量': 16219,
#  '書號': 17351,
#  '索書號': 15933,
#  '現藏者': 17351,
#  '序跋者': 6408,
#  '序跋': 6298,
#  '收藏印記': 7792,
#  '版本行款': 10508,
#  '出版地': 5569,
#  '出版年(中曆)': 10073,
#  '出版年(西曆)': 10673,
#  '高廣': 9833,
#  '其它題名': 3083,
#  '現藏者國家': 3288,
#  '附註項': 5408,
#  '刻工': 1540,
#  '共同創作者姓名': 2969,
#  '題跋釋文': 1048,
#  '開放頁數': 20,
#  '來源': 1
#  }


def import_metadata(input_db, output_db):
    cur_in = input_db.cursor()
    cur_in.execute("""
    SELECT t1.id, t1.nr, t1.qita, t1.qita2,
      t2.mlid, t2.zj, t2.bb, t2.apic, t2.shu, t2.zz, t2.tid2
    FROM gjshu2 t1
    INNER JOIN gujishu2 t2 ON t1.id = t2.id
    """)
    cur_out = output_db.cursor()
    for row in cur_in:
        metadata = collections.OrderedDict((key.strip(), fix_unicode_substitutions(value.strip())) for key, value in MetadataParser.parse_html_string(row["qita"]))
        d = {
            "db_id": row["id"],
            "mlid": row["mlid"],
            "file_id": None,
            "title": fix_unicode_substitutions(row["shu"]),
            "author": fix_unicode_substitutions(row["zz"]) or None,
            "version": fix_unicode_substitutions(row["bb"]) or None,
            "location": metadata.get("現藏者"),
            "book_id": metadata.get("書號"),
            "index_id": metadata.get("索書號"),
            "year": metadata.get("出版年(西曆)") or metadata.get("出版年(中曆)"),
            "cover": row["apic"],
            "tid2": row["tid2"],
            "metadata": json.dumps(metadata, ensure_ascii=False),
        }
        keys, qs, values = make_insert(d)
        cur_out.execute("INSERT INTO book_metadata ({}) VALUES ({})".format(keys, qs), values)
    output_db.commit()


def import_table(csv_path, output_db):
    cur_out = output_db.cursor()
    with open(csv_path, "r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        next(reader)
        for row in reader:
            mlid = int(row[0])
            title = fix_unicode_substitutions(row[1]).replace("_", ",")
            author = fix_unicode_substitutions(row[2]).replace("_", ",") or None
            version = fix_unicode_substitutions(row[3]).replace("_", ",") or None
            filename = row[4]
            file_id = int(filename.split("·", 1)[0])
            cur_out.execute(
                """
            UPDATE book_metadata
            SET title=?, author=?, version=?, file_id=?, orig_filename=?
            WHERE mlid=?
            """,
                (title, author, version, file_id, filename, mlid),
            )
    output_db.commit()


def check_zip_content(filename):
    with zipfile.ZipFile(filename, "r") as zipf:
        img_num = 0
        other_num = 0
        for info in zipf.infolist():
            if info.is_dir():
                continue
            elif info.filename.endswith(".jpg") or info.filename.endswith(".png"):
                img_num += 1
            else:
                other_num += 1
    return (img_num, other_num)


def import_files(file_path, output_db):
    cur_out = output_db.cursor()
    for filename in sorted(glob.glob(os.path.join(file_path, "*/*.zip"))):
        basename = os.path.basename(check_long_filename(filename))
        print(basename)
        file_id = int(basename.split("·", 1)[0])
        img_num, other_num = check_zip_content(filename)
        cur_out.execute(
            """
        UPDATE book_metadata
        SET filename=?, pages=?
        WHERE file_id=?
        """,
            (basename, img_num, file_id),
        )
    output_db.commit()


def main(input_dbfile, csv_file, path, output_dbfile):
    input_db = sqlite3.connect(input_dbfile)
    input_db.row_factory = sqlite3.Row
    fields = metadata_field_stat(input_db)
    print(fields)
    output_db = init_db(output_dbfile)
    print("Importing metadata db...")
    import_metadata(input_db, output_db)
    print("Importing table...")
    import_table(csv_file, output_db)
    print("Reading files...")
    import_files(path, output_db)


if __name__ == "__main__":
    main(*sys.argv[1:])
