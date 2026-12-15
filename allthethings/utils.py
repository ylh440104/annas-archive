from typing import Literal
from email.message import Message
from typing import cast
from typing import Iterable
from allthethings.page.types import AarecordWithAdditional
from allthethings.page.types import AarecordAdditional
from allthethings.page.types import ScidbInfo
from allthethings.page.types import CommentsDict
import collections
import jwt
import re
import ipaddress
import flask
import functools
import datetime
import cachetools
import babel.numbers
import babel
import os
import base64
import base58
import hashlib
import urllib.parse
import orjson
import isbnlib
import math
import shortuuid
import pymysql
import httpx
import indexed_zstd  # type: ignore[import-untyped]
import threading
import traceback
import time
import email
import email.policy
import py_pinyin_split
import natsort
import random
import string
from sqlalchemy.orm import Session

from flask_babel import gettext, get_babel, force_locale

from allthethings.extensions import es, es_aux, engine
from allthethings.page.types import FileUnifiedData
from config.settings import (
    SECRET_KEY,
    DOWNLOADS_SECRET_KEY,
    MEMBERS_TELEGRAM_URL,
    PAYMENT2_URL,
    PAYMENT2_API_KEY,
    PAYMENT2_PROXIES,
    FAST_PARTNER_SERVER1,
    FAST_PARTNER_SERVER1_IP,
    PAYMENT3_DOMAIN,
    PAYMENT3_KEY,
    AACID_SMALL_DATA_IMPORTS,
)

FEATURE_FLAGS = {}

FAST_DOWNLOAD_DOMAINS = [
    # Fast servers "f"
    ("wtgadtq.org", "f", "http://179.43.143.162:6060"),
    (FAST_PARTNER_SERVER1, "f", "http://" + FAST_PARTNER_SERVER1_IP),
    ("yqrii5.org", "f", "http://45.151.91.208:6060"),
    # Fast servers "f2"
    ("wtgadtq.org", "f2", "http://179.43.143.162:6060"),
    (FAST_PARTNER_SERVER1, "f2", "http://" + FAST_PARTNER_SERVER1_IP),
    ("yqrii5.org", "f2", "http://45.151.91.208:6060"),
    # Hybrid servers "f"/"f2"/"s"
    ("momot.rs", "f", "http://181.214.125.12:6060"),
    ("momot.rs", "f2", "http://181.214.125.12:6060"),
    ("momot.rs", "s", "http://181.214.125.12:6060"),
    # Fast servers "s"
    ("wtgadtq.org", "s", "http://179.43.143.162:6060"),
    (FAST_PARTNER_SERVER1, "s", "http://" + FAST_PARTNER_SERVER1_IP),
    ("yqrii5.org", "s", "http://45.151.91.208:6060"),
    # Slow servers "f"
    ("wbsg8v.xyz", "f", "http://45.3.63.28:6060"),
    ("b4mcx2ml.net", "f", "http://181.214.125.11:6060"),
    ("asuycdg6.org", "f", "http://45.3.63.27:6060"),
    # Slow servers "f2"
    ("wbsg8v.xyz", "f2", "http://45.3.63.28:6060"),
    ("b4mcx2ml.net", "f2", "http://181.214.125.11:6060"),
    ("asuycdg6.org", "f2", "http://45.3.63.27:6060"),
    # Slow servers "s"
    ("wbsg8v.xyz", "s", "http://45.3.63.28:6060"),
    ("b4mcx2ml.net", "s", "http://181.214.125.11:6060"),
    ("asuycdg6.org", "s", "http://45.3.63.27:6060"),
]  # KEEP SAME LENGTH (1)

FAST_DOWNLOAD_DOMAINS2 = [
    # Fast+Slow servers "f"
    ("yqrii5.org", "f", "http://45.151.91.208:6060"),
    ("wbsg8v.xyz", "f", "http://45.151.91.208:6060"),
    ("b4mcx2ml.net", "f", "http://45.151.91.208:6060"),
    # Fast+Slow servers "f2"
    ("yqrii5.org", "f2", "http://45.151.91.208:6060"),
    ("wbsg8v.xyz", "f2", "http://45.151.91.208:6060"),
    ("b4mcx2ml.net", "f2", "http://45.151.91.208:6060"),
    # Hybrid servers "f"/"f2"/"s"
    ("momot.rs", "f", "http://181.214.125.12:6060"),
    ("momot.rs", "f2", "http://181.214.125.12:6060"),
    ("momot.rs", "s", "http://181.214.125.12:6060"),
    # Fast+Slow servers "s"
    ("yqrii5.org", "s", "http://45.151.91.208:6060"),
    ("wbsg8v.xyz", "s", "http://45.151.91.208:6060"),
    ("b4mcx2ml.net", "s", "http://45.151.91.208:6060"),
    # Slow servers "f"
    ("wbsg8v.xyz", "f", "http://45.3.63.28:6060"),
    ("b4mcx2ml.net", "f", "http://181.214.125.11:6060"),
    ("asuycdg6.org", "f", "http://45.3.63.27:6060"),
    # Slow servers "f2"
    ("wbsg8v.xyz", "f2", "http://45.3.63.28:6060"),
    ("b4mcx2ml.net", "f2", "http://181.214.125.11:6060"),
    ("asuycdg6.org", "f2", "http://45.3.63.27:6060"),
    # Slow servers "s"
    ("wbsg8v.xyz", "s", "http://45.3.63.28:6060"),
    ("b4mcx2ml.net", "s", "http://181.214.125.11:6060"),
    ("asuycdg6.org", "s", "http://45.3.63.27:6060"),
]  # KEEP SAME LENGTH (1)

FAST_DOWNLOAD_DOMAINS3 = [
    # Fast+Slow servers "f2"
    ("yqrii5.org", "f2", "http://45.151.91.208:6060"),
    ("wbsg8v.xyz", "f2", "http://45.151.91.208:6060"),
    ("b4mcx2ml.net", "f2", "http://45.151.91.208:6060"),
    # Fast+Slow servers "f2"
    ("yqrii5.org", "f2", "http://45.151.91.208:6060"),
    ("wbsg8v.xyz", "f2", "http://45.151.91.208:6060"),
    ("b4mcx2ml.net", "f2", "http://45.151.91.208:6060"),
    # Hybrid servers "f2"/"f2"/"s"
    ("momot.rs", "f2", "http://181.214.125.12:6060"),
    ("momot.rs", "f2", "http://181.214.125.12:6060"),
    ("momot.rs", "s", "http://181.214.125.12:6060"),
    # Fast+Slow servers "s"
    ("yqrii5.org", "s", "http://45.151.91.208:6060"),
    ("wbsg8v.xyz", "s", "http://45.151.91.208:6060"),
    ("b4mcx2ml.net", "s", "http://45.151.91.208:6060"),
    # Slow servers "f2"
    ("wbsg8v.xyz", "f2", "http://45.3.63.28:6060"),
    ("b4mcx2ml.net", "f2", "http://181.214.125.11:6060"),
    ("asuycdg6.org", "f2", "http://45.3.63.27:6060"),
    # Slow servers "f2"
    ("wbsg8v.xyz", "f2", "http://45.3.63.28:6060"),
    ("b4mcx2ml.net", "f2", "http://181.214.125.11:6060"),
    ("asuycdg6.org", "f2", "http://45.3.63.27:6060"),
    # Slow servers "s"
    ("wbsg8v.xyz", "s", "http://45.3.63.28:6060"),
    ("b4mcx2ml.net", "s", "http://181.214.125.11:6060"),
    ("asuycdg6.org", "s", "http://45.3.63.27:6060"),
]  # KEEP SAME LENGTH (1)


assert len(FAST_DOWNLOAD_DOMAINS) == len(FAST_DOWNLOAD_DOMAINS2)
assert len(FAST_DOWNLOAD_DOMAINS) == len(FAST_DOWNLOAD_DOMAINS3)

SECURE_LINK_DOMAIN_MAP = {
    FAST_PARTNER_SERVER1_IP: FAST_PARTNER_SERVER1,
    "http://181.214.125.11:6060": "b4mcx2ml.net",
    "http://181.214.125.12:6060": "momot.rs",
    "http://62.182.80.139:6060": "asuycdg5.org",
    "http://45.3.63.27:6060": "asuycdg6.org",
    "http://45.3.63.28:6060": "wbsg8v.xyz",
    "http://179.43.143.162:6060": "wtgadtq.org",
    "http://45.151.91.208": "yqrii5.org",
}
SLOW_DOWNLOAD_DOMAINS_SLIGHTLY_FASTER = [True, True, True, True, True, True, True, True, False, False, False, False, False, False, False, False]  # KEEP SAME LENGTH (2)


def get_slow_download_domains(data_ip, domain_index):
    return [
        ("wbsg8v.xyz", "s"),
        ("http://45.3.63.28:6060", "s"),
        ("momot.rs", "s"),
        ("http://181.214.125.12:6060", "s"),
        ("wbsg8v.xyz", "f2"),
        ("http://45.3.63.28:6060", "f2"),
        ("momot.rs", "f2"),
        ("http://181.214.125.12:6060", "f2"),
        ("wbsg8v.xyz", "s"),
        ("http://45.3.63.28:6060", "s"),
        ("asuycdg6.org", "s"),
        ("http://45.3.63.27:6060", "s"),
        ("wbsg8v.xyz", "f2"),
        ("http://45.3.63.28:6060", "f2"),
        ("asuycdg6.org", "f2"),
        ("http://45.3.63.27:6060", "f2"),
    ][domain_index]  # KEEP SAME LENGTH (2)


def get_slowest_download_domains(data_ip, domain_index):
    return [
        ("b4mcx2ml.net", "s"),
        ("http://181.214.125.11:6060", "s"),
        ("asuycdg6.org", "s"),
        ("http://45.3.63.27:6060", "s"),
        ("b4mcx2ml.net", "s"),
        ("http://181.214.125.11:6060", "s"),
        ("asuycdg6.org", "s"),
        ("http://45.3.63.27:6060", "s"),
        ("b4mcx2ml.net", "s"),
        ("http://181.214.125.11:6060", "s"),
        ("asuycdg6.org", "s"),
        ("http://45.3.63.27:6060", "s"),
        ("b4mcx2ml.net", "s"),
        ("http://181.214.125.11:6060", "s"),
        ("asuycdg6.org", "s"),
        ("http://45.3.63.27:6060", "s"),
    ][domain_index]  # KEEP SAME LENGTH (2)


def download_variant(data_ip):
    return ((datetime.datetime.now(tz=datetime.timezone.utc).minute // 10) + int.from_bytes(data_ip, byteorder="big", signed=False)) % 2


SCIDB_SLOW_DOWNLOAD_DOMAINS = [("wbsg8v.xyz", "s")]
SCIDB_FAST_DOWNLOAD_DOMAINS = [(FAST_PARTNER_SERVER1, "f") if FAST_PARTNER_SERVER1 != "example.org" else ("wtgadtq.org", "f")]

DOWN_FOR_MAINTENANCE = False

AARECORDS_CODES_CODE_LENGTH = 680
AARECORDS_CODES_AARECORD_ID_LENGTH = 300
AARECORDS_CODES_AARECORD_ID_PREFIX_LENGTH = 20

# Per https://software.annas-archive.gl/AnnaArchivist/annas-archive/-/issues/37
SEARCH_FILTERED_BAD_AARECORD_IDS = [
    "md5:d41d8cd98f00b204e9800998ecf8427e",  # md5("")
    "md5:5058f1af8388633f609cadb75a75dc9d",  # md5(".")
    "md5:04d2f05ddc229e1134f360248306e679",  # DuXiu pdown.htm (nothing in it, but huge aarecord data)
    "md5:059de0e42971756d21194417ae43a3d6",  # DuXiu down.htm
    "md5:b019f4a7aa9f65b7ba835bb02affbea9",  # DuXiu title.htm
    "md5:069059c849fe2d702c773e926dbb2e8f",  # DuXiu pright.htm
    "md5:1bcaed70c5bd6be8d55757d0759fab5b",  # DuXiu page.htm
    "md5:862173bc197ea6b0f8dd6be8a991ecd8",  # DuXiu note.htm
    "md5:c7750c1e03cd7e81e46b95b46e06f6d5",  # DuXiu media.htm
    "md5:1fb2be5d75cb6922aacd830a7a581db3",  # DuXiu log.htm
    "md5:c84149ff3e818c2b99861c304a106e7f",  # DuXiu left.htm
    "md5:d1b79bbedba139796c52c3b6f2ea38f8",  # DuXiu jsq.htm
    "md5:8f6594696afe4d5e1cdeec2a0d348e7e",  # DuXiu help.htm
    "md5:48e65b117cf7ee5e35c63380589b229e",  # DuXiu down.htm
    "md5:8e3beff85bf9239ce0ff9fb73c95f471",  # DuXiu content.htm
    "md5:f78a6df1bd03c3cbf6b9d850bbf77083",  # DuXiu preload.htm
    "md5:c118085067fef07ffcdb4e16e6e6daad",  # DuXiu right2.htm
    "md5:f25beda1b913835967e439569e7ca957",  # DuXiu top.htm
    "md5:be0b48c69b41a40df335d9b4d816ef4d",  # DuXiu frame.htm
    "md5:ab467b234901a7a1cb496eefadfa8601",  # DuXiu bz.htm
    "md5:aac2367aa5c95f5d28241f5312626304",  # DuXiu dh.htm
    "md5:287fa081689c664c56edc78d88b90485",  # DuXiu index.htm
    "md5:0828f07dae4d9cadb501379312ef4f1e",  # DuXiu source seller .txt file
    "md5:b0647953a182171074873b61200c71dd",
    "md5:820a4f8961ae0a76ad265f1678b7dfa5",
    # Bad/corrupted files
    "md5:66ae173a13618676eab9d717b9c89bee",
    "md5:f9b8e754eb0c1b506210b9098714cc47",
    "md5:f23501a25cfa99772b5d5e3452936fe1",
    "md5:8323739c166a9ce4ed003bd7a35bd379",
    # Reported broken
    "md5:84bb897c703a8f6c7ad8924a00e8ac61",
    "md5:a51b8d3f9306eb19939064370b23265f",
    # Virus
    "md5:6db2dad0ea407337007bee6b1064e791",
    "md5:2b877cc867f47c1e2ddfdc5d3848b1e4",
    "md5:4f1a618439f68950eb748274e2a5a1ff",
    # HathiTrust deletions (no matching record)
    "md5:fbc6ecb25c78bcb62dca6a03ba550ea0",
    # Likely CSAM
    "md5:d897ffc4e64cbaeae53a6005b6f155cc",
    "md5:8ae28a86719e3a4400145ac18b621efd",
    "md5:285171dbb2d1d56aa405ad3f5e1bc718",
    "md5:8ac4facd6562c28d7583d251aa2c9020",
    "md5:6c1b1ea486960a1ad548cd5c02c465a1",
    "md5:414e8f3a8bc0f63de37cd52bd6d8701e",
    "md5:c6cddcf83c558b758094e06b97067c89",
    "md5:5457b152ef9a91ca3e2d8b3a2309a106",
    "md5:02973f6d111c140510fcdf84b1d00c35",
    "md5:d4c01f9370c5ac93eb5ee5c2037ac794",
    "md5:08499f336fbf8d31f8e7fadaaa517477",
    "md5:351024f9b101ac7797c648ff43dcf76e",
    "md5:ffdbec06986b84f24fc786d89ce46528",
    "md5:ca10d6b2ee5c758955ff468591ad67d9",
    "md5:203ff713230e1dc19e2d09c1c04d2749",
    # More likely CSAM
    "md5:1655fb8bf8eae6256f1b2187e3c4a8aa",
    "md5:edcb56001c8c846b66cbea5fa4bf17f2",
    "md5:cc8cb1a8a476494541ea77a986664c93",
    "md5:82b3adc33a32ae146cff9af2b42162f3",
    "md5:787c10515f56dc694f19c8af5b3da64e",
    "md5:dc1a7a71b1aa569defbe0142a2e8eafd",
    "md5:046fc85720a2d58dccf1d6d1a284f697",
    "md5:02bba26504ffc85ad1e02a37345abfac",
    "md5:516f446a31806ee25ad9a60c75dc9e5f",
    "md5:d066ba6bec0ac0c8e04a0f89030c2b8c",
    "md5:79ab4bfc7a6c306f64780f4c924def88",
    "md5:627f9a576b2e34f5df9ad27860d19753",
    "md5:a773dd4b1976cee76a363429fd47ebe6",
    "md5:eb706041eeda5f4c00b12fe4add8382c",
    "md5:210c1a67792e6b8c336ca425b0ee10fd",
    "md5:777cd618692bd38a89343ba31d9dc42c",
    "md5:a7d24d08006822468945a3c9d4b914da",
    "md5:84dc128f48305d822d82791fdd6cebe2",
    "md5:e3d615aa116c3bd940c077c525e5aa88",
    "md5:111433fa13c441fa7821429475892781",
    "md5:f2d8568fd0ce44b863d1b538c9fbfba8",
    "md5:780d0fe9aa255881b269928a73c01350",
    "md5:e61a9389c5988a4ed3f6b0fa6b9a28ed",
    "md5:02ad00b2cbcc800c6b4650385c28d0c6",
    "md5:a51aea01f4b0224ea571138ae2f056e0",
    "md5:e89ccca238045deded85f128a93908af",
    "md5:b5cc0113285ee5ade50d14c723f63739",
    "md5:56c6110cdcde5958c3c2c1a0e6006871",
    "md5:1be8fccf76f0b5960a880c2a23ddb1ab",
    "md5:126636c0d8aa55c05ac243ba3f3a62c4",
    "md5:4c6a9f4c083f54cc83af24e20f041ebd",
    "md5:945885163f4580d25a6dcadf6193a85f",
    "md5:647fb6f98f8064c7ff7a891b75353628",
    "md5:b7e19747c9458784472db693ca46e6fb",
    "md5:d089ee15d7cc5b250013e02db4bf7dbf",
    "md5:31ce1d3d63232f3f79e959056279393c",
    "md5:26205ef49103a9eb5db04cbb283a1d8d",
    "md5:198e7da2eb245acaaabe5bab63ed8c35",
    "md5:15b04721bd8f5024109067187aaacb44",
    "md5:8caa08208a055ebcca713fd8baf75147",
    "md5:473202c9bcae46aaca6b0c39adc4510f",
    "md5:d565431e3888ee8887f2ccc002af8997",
    "md5:6e9594c84bce6ba990e863a406ed4175",
    "md5:3efbd5275150d2a27b864df6ba50612b",
    "md5:156931254fa4aae889154178798a592b",
    "md5:11ff8283f8801dc0f31031f4817503f2",
    "md5:25c64308b5cdb243ec49afe5c8837178",
    "md5:1108929eef9889eb743c2ac04e3560a0",
    "md5:bce3c43ea82530655abc4a66b36601ec",
    "md5:d4c302ccbfef24743814505593f7f70a",
    "md5:371ebd0a50e76186ae75a62d48a34df2",
    "md5:895a83d2141326655e4671ee154250bb",
    "md5:f794bf650c65dad5388a873ac72a8a26",
    "md5:0654215a0c1f2c19c32484c8771a07ef",
    "md5:986b92c7e36f934cbe223809dc10a7f8",
    "md5:d4bd8a2b43351cc2c04a49f3c7b38036",
    "md5:ffb0b144e495c55eb4408c0738b9baeb",
    "md5:aa0f3501df942d7ec314a01c93993d53",
    "md5:114e144916f80ef4394502248e42b6b4",
    "md5:f4a4d5032134a26e4c895c7f2a9ab050",
    "md5:1719458c028ce8ce08515954d4e396be",
    "md5:3e1060eb37e15ec3a41e898bfc9dc035",
    "md5:85dcb8a0631082e1544f83f7e9626a52",
    "md5:9661d46e257da1acaf711b095dc8c7a4",
    "md5:91ddf087050488b868835e178c88c724",
    "md5:f6d9de8b87ccee51e84d9d593449b803",
    "md5:c1e7f88e4569c7d7ff0fbf33b6eb4859",
    "md5:a9fa5e4b677265ad15fe71b329c2fdf7",
    "md5:5105ce10823273d6b802696141453be2",
    "md5:3f16441a61dc2bfdd06d580d3f517d90",
    "md5:fec24bee0852e542f282cc15f679053b",
    "md5:0cb5c608865efb39c6b41240172e6092",
    "md5:ddeff40708b6d74b629fa2990c655dea",
    "md5:8b29094ea3386e11edbdb1df4d77e303",
    "md5:7a8c982e1f21ee1b746930bc963402dc",
    "md5:ea927db283decad5082c39347548d6c9",
    "md5:ac7ecfa2f87833e1f993382a39171d32",
    "md5:8b88355866675e0bbd37d6f3b5f4899d",
    "md5:35f1c101f014be2607fd7efd906c2bf3",
    "md5:70838c0eb8717ed3c95ba0437d208b77",
    "md5:9ea29c8260f21deeb5d5713164ca8f52",
    "md5:75396624c5089494bc3a4b0d3c1604a9",
    "md5:42736be1d0b97bf081887fdf5d27bc8c",
    "md5:c9bdcef6880fe080ba3bfa16bbb09c52",
    "md5:bb83c801109919c64203cd1e9e0cebfe",
    "md5:913b5cb0182fe66234edcca132e0f24b",
    "md5:ed2dd25ae12c3226698b0f9ca49e6f23",
    "md5:2c02a39191322c147f0a3ea2a1d7e254",
    "md5:4e65e1f07d5762b413711a1e8a9e587f",
    "md5:f463857c20aa1c31f610e9b98ef5e12e",
    "md5:2b7aae03f137815c4e895e562a061aa1",
    "md5:eba2c9b66c28b366c26af82675fca906",
    "md5:79e315381bece2352fce45f712fe9c29",
    "md5:b60f7cdd9d8b5e0c151c27f5488dd245",
    "md5:234460c87d877fafffcca9655b8684f9",
    "md5:75c909647fe631702b637bd0b991c4eb",
    "md5:385d72672fa6ac5fd717139d06b59da4",
    "md5:7d54fecaa240a154176b2d1f9ff5a57c",
    "md5:a3b220befcaa9f5d9f1e19d8532f68c8",
    "md5:c6458741dd74e5c082cf3e137f09c6ab",
    "md5:a9e91edab0fd25a82626a1c8644e29e4",
    "md5:774fc6c08461b15434ab70494a1dca08",
    "md5:3723fbd14ca52fd5102e651e7a3e3ae3",
    "md5:8dd882667f8ed60de2d7ab0073747112",
    "md5:6461141a6a668fbe907a8b50649f4ad2",
    "md5:134b398b43b65aafbec1c812154a9dc7",
    "md5:4e1dbbc13deb71641e3aaac20b691dae",
    "md5:8cafe893a122965516775eeb039ec1a7",
    "md5:27a4b46a6f243aedbcab0a66b75c72de",
    "md5:ed0599ce63ec64d0e6c2d6bc7ac544f5",
    "md5:ea4e24770fbd20ac78efc30fed39a290",
    "md5:4f6e07687a5c43de1819e96105a76b60",
    "md5:43fefa14c31eaa5c692edcf2488d8984",
    "md5:abac09077d4d7fc4b970080e54790db1",
    "md5:5988dadf29a4d5d8dd87bb74f947025b",
    "md5:b90a2ac7fafe8e1508cc9b401a0074ba",
    "md5:542f82c33186229c5bee9ffdf2e3ccba",
    "md5:66c5569b3527aa1a094a58dd1a211112",
    "md5:6c07d1f021c2eb52d0a089321c7d4b3b",
    "md5:e800f9391be212680ab809b09be1744e",
    "md5:6477d57a4c566e2a0a0c5b6c8a7ec321",
    "md5:e45f25a02315a91865cde24b61c5d3e7",
    "md5:04cd6e31f696499c2b649b45c68973f7",
    "md5:6d200801eadba79ca60e24e770ad8c5c",
    "md5:07755c5a901ed2a72059131c0ce3a2af",
    "md5:2cffd2ebd0ba3cb927c6b9c32e70a9d3",
    "md5:815e413a6e06227a44e411a693d62542",
    "md5:20095fce470afad37ee264cf68b46749",
    "md5:f10293e13e5cb021e61931878d55aeb4",
    "md5:77dc0c4cabeef7ae4491be8ba0defc1f",
    "md5:2885329b946449f1f0827a1f89d880f0",
    "md5:85a1142d08aa1360d88ef850438b27fd",
    "md5:a71eee8f6186dbeca62bac77fe18e732",
    "md5:2faf0047dbd558ce39b40a86973a3eb4",
    "md5:b742cf81c3f0b5d4f96c3ed05ea95ad1",
    "md5:2c2a463dd7e619f6ffe1ea047f420c31",
    "md5:afb3441736eea27e4c58b11e69aa3656",
    "md5:6988b84d126511ad8d85d74c0b883bb2",
    "md5:0a6e8207e111fab35176c5ad455fe220",
    "md5:425ec01454002ed9f2c9471daaa741a1",
    "md5:b531b4417918ccaeccce14c338231195",
    "md5:85a616125727da9272e4cb46d679c9b9",
    "md5:e22c5566e1f08c2af72746dc9af901c8",
    "md5:d4f6f4ef824d1454b4d2c160ca2c9584",
    "md5:24effdfd547d246da2cf50ca68c74d2f",
    "md5:6dcbc729557167915f3739cdc91484a3",
    "md5:dceb5c1785758d7cd58259899f5a995e",
    "md5:c9ebb3356835d37e1ffbf50c7235a62b",
    "md5:d8540734fd41c93c42079a6e8066beb1",
    "md5:04fc3b0c778ff0ab25ebbf7b4a70bc50",
    "md5:b182e80eea04a44969607692f1a6304e",
    "md5:f6cbb446c66546d2a69164373aac5a23",
    "md5:39c1e8987bf118cbcdf23288ac87d2b5",
    "md5:45871dd443cfce7c7c907525aff9039f",
    "md5:707b689ba23e704704881072d09e140d",
    "md5:80055dfc41f45676d6b35a82ec4c42ab",
    "md5:a6a76f58a8fb9d30a8e567da801318b8",
    "md5:f2cbfe58628aef6d4d6ef6e1dc718c12",
    "md5:1094e443c7b73f3c33df92c9d1c2b48b",
    "md5:d230345c48fe5463cbb6419bb81b6236",
    "md5:8b5913661fba187fefdca95ce93270ec",
    "md5:5ca7bfec4f3e001b2aca78cf4b800e29",
    "md5:9ab47052bdea88968f16500bb1e1f9da",
    "md5:a3995c21e8263a9da96c9ed8c6d1da0d",
    "md5:da8e0ee4b85e9ce3b7a3e25cffb2cae9",
    "md5:e39e22f3cd26400df2f4d999cc41a271",
    "md5:904aaa57ab4a2f169e80af004e29006a",
    "md5:799fef63e59c9b9ca9def2dbdc450ac2",
    "md5:1701f129d40e07679c386fbc1aa69ea6",
    "md5:e4525a080bf8c75584c9339d07f7ea37",
    "md5:f3189955129a3cf234b01a347a1b67c3",
    "md5:b60a71e7f3b6168b33461f99c4aa8deb",
    "md5:8c170a75d0ba132e4fca6cc6cca0090c",
    "md5:2bce6d857d02d93b1f7854f74060d111",
    "md5:fefccc039818cda16054f9c6080712d8",
    "md5:07e7bcbaa19adf9b5af290ccef083036",
    "md5:9f3c5acd03df13e0e802b0ec8abdba87",
    "md5:487f6b2612d5e1970e7c99863c2d34b3",
    "md5:1346ed4766c6ce4ba567bd503ab1d5f2",
    "md5:7e92bccf47644613f93a86f8a5ac3fe3",
    "md5:88bd8a8921436b7a5f27db1b003b7950",
    "md5:540f82948a4553e6711a3958c49af4d4",
    "md5:f6ef5a3fee63490f1eef9459f8fc7074",
    "md5:df8cff9983ca5768b76077ccf5033bd9",
    "md5:61b79e409935a09d7261575f48d44cf2",
    "md5:a4fae46015f663c73b2f8e6ae4d157a1",
    # Unconfirmed CSAM but suspicious enough to remove (were removed from zlib)
    "md5:455e2478e64413b3634f07478a78e466",
    "md5:73578bd2f3f076097d9b3be9caea5b20",
    "md5:392977b460472deb4de4ddedc47c2d89",
    "md5:583dfd7ee6cb5e7748790f179400ad1f",
    "md5:b05c7f7cf7873d1778b9b34c6bf835fb",
    "md5:0291262adb8678cfd1770b1e80d67269",
    "md5:6bad0af1d0711cff8674b0ed68df87c2",
    "md5:958c55fb84f2d07aaf0168c5652d9886",
    "md5:9be591a696de93285415464447da9f68",
    "md5:61db106e3a7008f0ff01c6e98df62c06",
    "md5:05b903a4a5e8f863306ba337e95d08d9",
]

DB_EXAMPLE_PAGES = [
    "/db/aarecord_elasticsearch/md5:8336332bf5877e3adbfb60ac70720cd5.json",
    "/db/source_record/get_aac_cerlalc/cerlalc_id/cerlalc_bolivia__titulos__1.json",
    "/db/source_record/get_aac_czech_oo42hcks/czech_oo42hcks_id/cccc_csv_1.json",
    "/db/source_record/get_aac_edsebk/edsebk_id/1509715.json",
    "/db/source_record/get_aac_gbooks/gbooks_id/dNC07lyONssC.json",
    "/db/source_record/get_aac_goodreads/goodreads_id/1115623.json",
    "/db/source_record/get_aac_isbngrp/isbngrp_id/613c6db6bfe2375c452b2fe7ae380658.json",
    "/db/source_record/get_aac_libby/libby_id/10371786.json",
    "/db/source_record/get_aac_magzdb_book_dicts/magzdb_id/3810648.json",
    "/db/source_record/get_aac_nexusstc_book_dicts/nexusstc_id/1aq6gcl3bo1yxavod8lpw1t7h.json",
    "/db/source_record/get_aac_rgb/rgb_id/000000012.json",
    "/db/source_record/get_aac_trantor/trantor_id/mw1J0sHU4nPYlVkS.json",
    "/db/source_record/get_aac_upload_book_dicts/md5/b6b884b30179add94c388e72d077cdb0.json",
    "/db/source_record/get_aac_zlib3_book_dicts/zlibrary_id/27250246.json",
    "/db/source_record/get_duxiu_dicts/cadal_ssno/33206336.json",
    "/db/source_record/get_duxiu_dicts/duxiu_ssid/10436577.json",
    "/db/source_record/get_duxiu_dicts/md5/1636dce8b1030f193cb15528af75f1b6.json",
    "/db/source_record/get_ia_record_dicts/ia_id/100insightslesso0000maie.json",
    "/db/source_record/get_isbndb_dicts/isbn13/9780060512804.json",
    "/db/source_record/get_lgli_file_dicts/f_id/4663167.json",
    "/db/source_record/get_lgrsfic_book_dicts/id/617509.json",
    "/db/source_record/get_oclc_dicts/oclc/1.json",
    "/db/source_record/get_ol_book_dicts/ol_edition/OL27280121M.json",
    "/db/source_record/get_scihub_doi_dicts/doi/10.5822/978-1-61091-843-5_15.json",
    "/db/source_record/get_zlib_book_dicts/zlibrary_id/1837947.json",
    "/db/source_record/get_aac_hathi_book_dicts/hathi_id/aeu.ark:/13960/t3tt5cr6j.json.html",
    "/db/aac_record/aacid__hathitrust_records__20230505T141431Z__WB2SiCfx5q4DJETuByMSd4.json.html",
    "/db/aac_record/aacid__hathitrust_files__20250227T120812Z__22GT7yrb3SpiFbNagtGGv8.json.html",
]


def sign_in_first_message():
    # TODO:TRANSLATE
    return "Please sign in first."


def validate_canonical_md5s(canonical_md5s):
    return all([bool(re.match(r"^[a-f\d]{32}$", canonical_md5)) for canonical_md5 in canonical_md5s])


def validate_ol_editions(ol_editions):
    return all([bool(re.match(r"^OL[\d]+M$", ol_edition)) for ol_edition in ol_editions])


def validate_oclc_ids(oclc_ids):
    return all([str(oclc_id).isdigit() for oclc_id in oclc_ids])


def validate_duxiu_ssids(duxiu_ssids):
    return all([(str(duxiu_ssid).isdigit() and int(duxiu_ssid) > 0) for duxiu_ssid in duxiu_ssids])


def validate_magzdb_ids(magzdb_ids):
    return all([str(magzdb_id).isdigit() for magzdb_id in magzdb_ids])


def validate_nexusstc_ids(nexusstc_ids):
    return all([bool(re.match(r"^[a-z\d]+$", nexusstc_id)) for nexusstc_id in nexusstc_ids])


def validate_edsebk_ids(edsebk_ids):
    return all([str(edsebk_id).isdigit() for edsebk_id in edsebk_ids])


def validate_aarecord_ids(aarecord_ids: list[str]):
    try:
        split_ids = split_aarecord_ids(aarecord_ids)
    except Exception:
        return False
    return (
        validate_canonical_md5s(split_ids["md5"])
        and validate_ol_editions(split_ids["ol"])
        and validate_oclc_ids(split_ids["oclc"])
        and validate_duxiu_ssids(split_ids["duxiu_ssid"])
        and validate_magzdb_ids(split_ids["magzdb"])
        and validate_nexusstc_ids(split_ids["nexusstc"])
        and validate_nexusstc_ids(split_ids["nexusstc_download"])
        and validate_edsebk_ids(split_ids["edsebk"])
    )


def split_aarecord_ids(aarecord_ids: Iterable[str]):
    ret = {
        "md5": [],
        "ia": [],
        "isbndb": [],
        "ol": [],
        "doi": [],
        "oclc": [],
        "oclc_library": [],
        "duxiu_ssid": [],
        "cadal_ssno": [],
        "cadal_books_search_uuid": [],
        "magzdb": [],
        "nexusstc": [],
        "nexusstc_download": [],
        "edsebk": [],
        "cerlalc": [],
        "czech_oo42hcks": [],
        "gbooks": [],
        "goodreads": [],
        "isbngrp": [],
        "libby": [],
        "rgb": [],
        "trantor": [],
        "hathi": [],
        "airitibooks": [],
        "bloomsbury": [],
        "chinese_architecture": [],
        "hentai": [],
        "kulturpass": [],
        "huawen_library": [],
        "ptpress": [],
        "sciencereading": [],
        "shukui": [],
        "sklib": [],
        "twlibrary": [],
        "wanfang": [],
        "zjjd": [],
        "motw": [],
        "duxiu_dxid": [],
    }
    for aarecord_id in aarecord_ids:
        split_aarecord_id = aarecord_id.split(":", 1)
        ret[split_aarecord_id[0]].append(split_aarecord_id[1])
    return ret


def path_for_aarecord_id(aarecord_id):
    aarecord_id_split = aarecord_id.split(":", 1)
    return "/" + aarecord_id_split[0] + "/" + aarecord_id_split[1]


def validate_year(year):
    if year is None:
        return False
    year_str = str(year)
    if year_str.isdigit():
        try:  # There are some weird cases such as "58¹⁰"
            year_int = int(year_str)
        except Exception:
            return False
        return year_int >= 1600 and year_int < 2100
    return False


def doi_is_isbn(doi):
    return doi.startswith("10.978.") or doi.startswith("10.979.")


def make_file_unified_data() -> FileUnifiedData:
    output: FileUnifiedData = {
        "cover_url_best": "",
        "cover_url_additional": [],
        "extension_best": "",
        "extension_additional": [],
        "filesize_best": 0,
        "filesize_additional": [],
        "title_best": "",
        "title_additional": [],
        "author_best": "",
        "author_additional": [],
        "publisher_best": "",
        "publisher_additional": [],
        "edition_varia_best": "",
        "edition_varia_additional": [],
        "year_best": "",
        "year_additional": [],
        "comments_multiple": [],
        "stripped_description_best": "",
        "stripped_description_additional": [],
        "language_codes": [],
        "added_date_unified": {},
        "problems": [],
        "content_type_best": "",
        "ipfs_infos": [],
    }
    init_identifiers_and_classification_unified(output)
    return output


def scidb_info(aarecord: AarecordWithAdditional, additional: AarecordAdditional | None = None) -> ScidbInfo | None:
    if additional is None:
        additional = aarecord["additional"]

    if aarecord["indexes"] != ["aarecords_journals"]:
        return None

    valid_dois = [doi for doi in aarecord["file_unified_data"]["identifiers_unified"].get("doi") or [] if not doi_is_isbn(doi)]
    if len(valid_dois) == 0:
        return None
    if aarecord["file_unified_data"]["extension_best"] != "pdf":
        return None

    scihub_link = None
    scihub_dois = [source_record["source_record"] for source_record in aarecord["source_records"] if source_record["source_type"] == "scihub_doi"]
    if len(scihub_dois) > 0:
        scihub_link = f"https://sci-hub.ru/{scihub_dois[0]['doi'].lower()}"

    if (aarecord["file_unified_data"]["content_type_best"] != "journal_article") and (scihub_link is None):
        return None

    path_info = None
    if len(additional["partner_url_paths"]) > 0:
        path_info = additional["partner_url_paths"][0]

    ipfs_url = None
    if len(additional["ipfs_urls"]) > 0:
        ipfs_url = additional["ipfs_urls"][0]["url"]

    nexusstc_id = None
    # TODO: re-enable when Nexus/STC is more reliable
    # aac_nexusstcs = [source_record['source_record'] for source_record in aarecord['source_records'] if source_record['source_type'] == 'aac_nexusstc']
    # if len(aac_nexusstcs) > 0:
    #     nexusstc_id = aac_nexusstcs[0]['id']

    if path_info:
        priority = 1
    elif scihub_link:
        priority = 2
    elif ipfs_url:
        priority = 3
    else:
        return None

    return {"priority": priority, "doi": valid_dois[0].lower(), "path_info": path_info, "scihub_link": scihub_link, "ipfs_url": ipfs_url, "nexusstc_id": nexusstc_id}


JWT_PREFIX = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."

ACCOUNT_COOKIE_NAME = "aa_account_id2"


def strip_jwt_prefix(jwt_payload):
    if not jwt_payload.startswith(JWT_PREFIX):
        raise Exception("Invalid jwt_payload; wrong prefix")
    return jwt_payload[len(JWT_PREFIX) :]


def secret_key_from_account_id(account_id):
    if len(account_id) < 7:
        raise Exception("Invalid account_id")
    hashkey = base58.b58encode(hashlib.md5(f"{SECRET_KEY}{account_id}".encode("utf-8")).digest()).decode("utf-8")
    return f"{account_id}{hashkey}"


def account_id_from_secret_key(secret_key):
    if len(secret_key) < 20:
        return None
    account_id = secret_key[0:7]
    correct_secret_key = secret_key_from_account_id(account_id)
    if secret_key != correct_secret_key:
        return None
    return account_id


def account_has_special_apis(mariapersist_session, account_id):
    mariapersist_session.connection().connection.ping(reconnect=True)
    cursor = mariapersist_session.connection().connection.cursor(pymysql.cursors.DictCursor)
    cursor.execute(
        "SELECT special_apis FROM mariapersist_accounts WHERE account_id = %(account_id)s AND status = 0 LIMIT 1",
        {"account_id": account_id},
    )
    account = cursor.fetchone()
    if account is None:
        return False
    return account["special_apis"] == 1


@functools.cache
def get_domain_lang_code(locale):
    if locale.script == "Hant":
        return "tw"
    elif str(locale) == "nb_NO":
        return "no"
    elif str(locale) == "pt_BR":
        return "br"
    elif str(locale) == "pt_PT":
        return "pt"
    elif str(locale) == "ku_TR":
        return "kmr"
    else:
        return str(locale)


@functools.cache
def domain_lang_code_to_full_lang_code(domain_lang_code):
    if domain_lang_code == "tw":
        return "zh_Hant"
    elif domain_lang_code == "no":
        return "nb_NO"
    elif domain_lang_code == "br":
        return "pt_BR"
    elif domain_lang_code == "pt":
        return "pt_PT"
    elif domain_lang_code == "kmr":
        return "ku_TR"
    else:
        return domain_lang_code


@functools.cache
def get_domain_lang_code_display_name(locale):
    if str(locale) == "nb_NO":
        return "norsk bokmål"
    elif str(locale) == "pt_BR":
        return "Brasil: português"
    elif str(locale) == "pt_PT":
        return "Portugal: português"
    elif str(locale) == "ku_TR":
        return "Kurdish (Northern)"
    else:
        return locale.get_display_name()


@functools.cache
def get_full_lang_code(locale):
    return str(locale)


@functools.cache
def get_base_lang_code(locale):
    return locale.language


# Adapted from https://github.com/python-babel/flask-babel/blob/69d3340cd0ff52f3e23a47518285a7e6d8f8c640/flask_babel/__init__.py#L175
@functools.cache
def list_translations():
    # return [locale for locale in babel.list_translations() if is_locale(locale)]
    result = {}
    for dirname in get_babel().translation_directories:
        if not os.path.isdir(dirname):
            continue
        for folder in os.listdir(dirname):
            locale_dir = os.path.join(dirname, folder, "LC_MESSAGES")
            if not os.path.isdir(locale_dir):
                continue
            if any(x.endswith(".mo") for x in os.listdir(locale_dir)) and any(x.endswith(".po") for x in os.listdir(locale_dir)):
                if folder in result:
                    raise Exception("Duplicate {folder=}")
                try:
                    result[folder] = babel.Locale.parse(folder)
                except babel.UnknownLocaleError:
                    example_code = "[print(row) for row in sorted([{ 'code': code, 'name': babel.Locale.parse(code).get_display_name('en'), 'writing_population': langcodes.get(code).writing_population() } for code in babel.localedata.locale_identifiers()], key=lambda a: -a['writing_population']) if row['writing_population']>1000000]"
                    raise Exception(f"WARNING unknown language code: {folder=}. Be sure to use a language code that works with this: {example_code=}")
                if get_domain_lang_code(result[folder]) != folder and folder not in ["pt_BR", "pt_PT", "nb_NO", "zh_Hant"]:
                    raise Exception(f"get_domain_lang_code does not roundtrip to folder: {result[folder]=} {folder=} {get_domain_lang_code(result[folder])}")
    return result


# Example to convert back from MySQL to IPv4:
# import ipaddress
# ipaddress.ip_address(0x2002AC16000100000000000000000000).sixtofour
# ipaddress.ip_address().sixtofour
def canonical_ip_bytes(ip):
    # Canonicalize to IPv6
    ipv6 = ipaddress.ip_address(ip)
    if ipv6.version == 4:
        # https://stackoverflow.com/a/19853184
        prefix = int(ipaddress.IPv6Address("2002::"))
        ipv6 = ipaddress.ip_address(prefix | (int(ipv6) << 80))
    return ipv6.packed


def pseudo_ipv4_bytes(ip):
    ipv4orv6 = ipaddress.ip_address(ip)
    if ipv4orv6.version == 4:
        output = ipv4orv6.packed
    else:
        # Pseudo ipv4 algorithm from https://blog.cloudflare.com/eliminating-the-last-reasons-to-not-enable-ipv6/
        last_4_bytes_of_md5 = hashlib.md5(ipv4orv6.packed[0:8]).digest()[-4:]
        output = bytes([0xF0 | (last_4_bytes_of_md5[0] & 0x0F)]) + last_4_bytes_of_md5[1:]
    if len(output) != 4:
        raise Exception(f"Unexpected output length in pseudo_ipv4_bytes: {output=}")
    return output


# Hardcoded for now from https://www.cloudflare.com/ips/
CLOUDFLARE_NETWORKS = [
    ipaddress.ip_network(row)
    for row in [
        "173.245.48.0/20",
        "103.21.244.0/22",
        "103.22.200.0/22",
        "103.31.4.0/22",
        "141.101.64.0/18",
        "108.162.192.0/18",
        "190.93.240.0/20",
        "188.114.96.0/20",
        "197.234.240.0/22",
        "198.41.128.0/17",
        "162.158.0.0/15",
        "104.16.0.0/13",
        "104.24.0.0/14",
        "172.64.0.0/13",
        "131.0.72.0/22",
        "2400:cb00::/32",
        "2606:4700::/32",
        "2803:f800::/32",
        "2405:b500::/32",
        "2405:8100::/32",
        "2a06:98c0::/29",
        "2c0f:f248::/32",
    ]
]


def is_canonical_ip_cloudflare(canonical_ip_bytes):
    if not isinstance(canonical_ip_bytes, bytes):
        raise Exception("Bad instance in is_canonical_ip_cloudflare")
    ipv6 = ipaddress.ip_address(canonical_ip_bytes)
    if ipv6.version != 6:
        raise Exception("Bad ipv6.version in is_canonical_ip_cloudflare")
    if ipv6.sixtofour is not None:
        for network in CLOUDFLARE_NETWORKS:
            if ipv6.sixtofour in network:
                return True
    for network in CLOUDFLARE_NETWORKS:
        if ipv6 in network:
            return True
    return False


def public_cache(cloudflare_minutes=0, minutes=0):
    def fwrap(f):
        @functools.wraps(f)
        def wrapped_f(*args, **kwargs):
            r = flask.make_response(f(*args, **kwargs))
            if ACCOUNT_COOKIE_NAME in flask.request.cookies:
                add_nocache_to_headers(r.headers)
                r.headers.add("Vary", "Cookie")
                return r
            if r.headers.get("Cache-Control") is not None:
                r.headers.add("X-AA-Debug-Cache-Control", r.headers.get("Cache-Control"))
                r.headers.add("Cloudflare-CDN-Cache-Control", r.headers.get("Cache-Control"))
                r.headers.add("X-AA-Debug-Cloudflare-CDN-Cache-Control", r.headers.get("Cache-Control"))
            elif r.status_code <= 299:
                r.headers.add("Cache-Control", f"public, max-age={int(60 * minutes)}, s-maxage={int(60 * cloudflare_minutes)}, immutable")
                r.headers.add("X-AA-Debug-Cache-Control", f"public, max-age={int(60 * minutes)}, s-maxage={int(60 * cloudflare_minutes)}, immutable")
                r.headers.add("Cloudflare-CDN-Cache-Control", f"public, max-age={int(60 * cloudflare_minutes)}, s-maxage={int(60 * cloudflare_minutes)}, immutable")
                r.headers.add("X-AA-Debug-Cloudflare-CDN-Cache-Control", f"public, max-age={int(60 * cloudflare_minutes)}, s-maxage={int(60 * cloudflare_minutes)}, immutable")
            else:
                add_nocache_to_headers(r.headers)
            return r

        return wrapped_f

    return fwrap


def no_cache():
    def fwrap(f):
        @functools.wraps(f)
        def wrapped_f(*args, **kwargs):
            r = flask.make_response(f(*args, **kwargs))
            add_nocache_to_headers(r.headers)
            return r

        return wrapped_f

    return fwrap


def add_nocache_to_headers(headers):
    headers.add("Cache-Control", "no-cache,must-revalidate,max-age=0,s-maxage=0,stale-if-error=0")
    headers.add("X-AA-Debug-Cache-Control", "no-cache,must-revalidate,max-age=0,s-maxage=0,stale-if-error=0")
    headers.add("Cloudflare-CDN-Cache-Control", "no-cache,must-revalidate,max-age=0,s-maxage=0,stale-if-error=0")
    headers.add("X-AA-Debug-Cloudflare-CDN-Cache-Control", "no-cache,must-revalidate,max-age=0,s-maxage=0,stale-if-error=0")


DDG_CHECK_COOKIE_NAME = "aa_ddg_check"
DDG_CHECK_DEFAULT_MINUTES = 15


def check_for_recent_ddg_cookie(minutes=None):
    assert SECRET_KEY

    ddg_check = None
    if DDG_CHECK_COOKIE_NAME in flask.request.cookies:
        try:
            ddg_check = jwt.decode(
                jwt=JWT_PREFIX + flask.request.cookies[DDG_CHECK_COOKIE_NAME], key=SECRET_KEY, algorithms=["HS256"], options={"verify_signature": True, "require": ["iat"], "verify_iat": True}
            )
        except jwt.exceptions.InvalidTokenError:
            pass

    if (
        (ddg_check is None)
        or (ddg_check["iat"] < (int(time.time()) - 60 * (minutes or DDG_CHECK_DEFAULT_MINUTES)))
        or ((flask.request.cookies.get("__ddg5_") or "_INVALID_") != (ddg_check.get("ddg5") or "_INVALID2_"))
    ):
        ddg5 = "".join(random.choices(string.ascii_letters + string.digits, k=16))
        ddg_check_token_expires = datetime.datetime.now(tz=datetime.timezone.utc) + datetime.timedelta(days=90)
        ddg_check_token = jwt.encode(payload={"iat": datetime.datetime.now(tz=datetime.timezone.utc), "exp": ddg_check_token_expires, "ddg5": ddg5}, key=SECRET_KEY, algorithm="HS256")
        resp = flask.make_response(flask.redirect(flask.request.full_path))
        resp.set_cookie(
            key=DDG_CHECK_COOKIE_NAME,
            value=strip_jwt_prefix(ddg_check_token),
            expires=ddg_check_token_expires,
            httponly=True,
            secure=flask.g.secure_domain,
            domain=flask.g.base_domain,
            samesite="Lax",
        )
        for cookie_name in flask.request.cookies:
            if cookie_name.startswith("__ddg") or cookie_name.startswith("ddg"):
                resp.delete_cookie(cookie_name, path="/", domain=flask.g.base_domain)
        # This is undocumented in DDOS-Guard, but changing ddg5 forces a recheck, and they will keep our new value, so we can verify it against our signed JWT.
        resp.set_cookie(
            key="__ddg5_",
            value=ddg5,
            expires=None,
            httponly=True,
            secure=False,
            domain=flask.g.base_domain,
        )
        return resp
    return None


MEMBER_PROTECTED_PAGE_TYPES = {
    "search": 0,
    "aarecord": 1,
    "codes": 2,
    "scidb": 3,
}


def check_for_recent_ddg_cookie_or_membership(mariapersist_engine, minutes=None, member_protected_page_type=None, member_max_per_hour_per_type=None):
    if flask.request.args.get("check") in [1, "1"]:
        if (ddg_cookie_resp := check_for_recent_ddg_cookie(minutes=minutes)) is not None:
            return ddg_cookie_resp
        return None

    if (account_id_and_skip_browser_checks_factor := check_skip_browser_checks_and_get_account_id(flask.request.cookies, mariapersist_engine)) is not None:
        account_id, skip_browser_checks_factor = account_id_and_skip_browser_checks_factor

        print(f"Member accessing protected url: {account_id=} {member_protected_page_type=} {flask.request.url=}")

        if member_protected_page_type is not None:
            with mariapersist_engine.connect() as connection:
                cursor = get_cursor_ping_conn(connection)
                hour_since_epoch = int(time.time() / 3600)
                cursor.execute(
                    "INSERT INTO mariapersist_member_protected_page_hourly (account_id, hour_since_epoch, page_type, count) VALUES (%(account_id)s, %(hour_since_epoch)s, %(page_type)s, 1) ON DUPLICATE KEY UPDATE count = count + 1 RETURNING count",
                    {"account_id": account_id, "hour_since_epoch": hour_since_epoch, "page_type": MEMBER_PROTECTED_PAGE_TYPES[member_protected_page_type]},
                )
                count_for_account_and_hour_and_type = fetch_one_field(cursor)
                cursor.execute("COMMIT")

                if (member_max_per_hour_per_type is not None) and (count_for_account_and_hour_and_type > (member_max_per_hour_per_type * skip_browser_checks_factor)):
                    print(
                        f"Member exceeded hourly protected page count; giving captcha {account_id=} {member_protected_page_type=} {count_for_account_and_hour_and_type=} {member_max_per_hour_per_type=} {flask.request.url=}"
                    )
                else:
                    return None
        else:
            return None

    if flask.request.full_path.endswith("&check=1"):
        return flask.redirect(flask.request.full_path)
    else:
        return flask.redirect(flask.request.full_path + "&check=1")

    raise Exception("Unreachable in check_for_recent_ddg_cookie_or_membership")


@functools.cache
def get_md5_report_type_mapping(display_lang):
    with force_locale(display_lang):
        return {
            "metadata": gettext("common.md5_report_type_mapping.metadata"),
            "download": gettext("common.md5_report_type_mapping.download"),
            "broken": gettext("common.md5_report_type_mapping.broken"),
            "pages": gettext("common.md5_report_type_mapping.pages"),
            "spam": gettext("common.md5_report_type_mapping.spam"),
            "copyright": gettext("common.md5_report_type_mapping.copyright"),
            "other": gettext("common.md5_report_type_mapping.other"),
        }


def nice_json(some_dict):
    json_str = orjson.dumps(some_dict, option=orjson.OPT_INDENT_2 | orjson.OPT_NON_STR_KEYS, default=str).decode("utf-8")
    # Triple-slashes means it shouldn't be put on the previous line.
    return re.sub(r'[ \n]*"//(?!/)', ' "//', json_str, flags=re.MULTILINE)


def convert_to_jsonc_str(item, indent_level=0):
    indent = "  " * indent_level
    inner_indent = "  " * (indent_level + 1)

    def json_str(value):
        return orjson.dumps(value, option=orjson.OPT_NON_STR_KEYS, default=str).decode("utf-8")

    def jsonc_comment(value):
        return str(value).replace("\r", " ").replace("\n", " ")

    if isinstance(item, dict):
        if len(item) == 0:
            return "{}"
        output = []
        keys = list(item.keys())
        index = 0
        block_comments = []
        inline_comments = {}
        while index < len(keys):
            key = keys[index]
            value = item[key]
            if isinstance(key, str) and key.startswith("///"):
                # Block comment for the next key
                if isinstance(value, list):
                    block_comments.extend(value)
                else:
                    block_comments.append(value)
                index += 1
                continue
            elif isinstance(key, str) and key.startswith("//"):
                # Inline comment for the key without slashes
                actual_key = key.lstrip("/")
                inline_comments[actual_key] = value
                index += 1
                continue
            else:
                # Output block comments if any
                if block_comments:
                    for comment_line in block_comments:
                        output.append(f"{inner_indent}// {jsonc_comment(comment_line)}")
                    block_comments = []
                # Process the value
                if isinstance(value, dict) or isinstance(value, list):
                    # Recursively process nested structures
                    value_str = convert_to_jsonc_str(value, indent_level + 1)
                    line = f"{inner_indent}{json_str(key)}: {value_str}"
                else:
                    # Simple value
                    json_value = json_str(value)
                    line = f"{inner_indent}{json_str(key)}: {json_value}"
                # Append inline comment if any
                if key in inline_comments:
                    line += f" // {jsonc_comment(inline_comments[key])}"
                output.append(f"{line},")
                index += 1
        return "{\n" + "\n".join(output) + f"\n{indent}}}"
    elif isinstance(item, list):
        if len(item) == 0:
            return "[]"
        elif len(item) == 1:
            return "[" + convert_to_jsonc_str(item[0], indent_level) + "]"
        else:
            output = []
            for elem in item:
                value_str = convert_to_jsonc_str(elem, indent_level + 1)
                output.append(f"{inner_indent}{value_str}")
            return "[\n" + ",\n".join(output) + f",\n{indent}]"
    else:
        # Leaf node
        json_value = json_str(item)
        return json_value


def donation_id_to_receipt_id(donation_id):
    return shortuuid.ShortUUID(alphabet="23456789abcdefghijkmnopqrstuvwxyz").encode(shortuuid.decode(donation_id))


def receipt_id_to_donation_id(receipt_id):
    try:
        return shortuuid.encode(shortuuid.ShortUUID(alphabet="23456789abcdefghijkmnopqrstuvwxyz").decode(receipt_id))
    except Exception:
        return None


# @cachetools.cached(cache=cachetools.TTLCache(maxsize=1024, ttl=6*60*60), condition=threading.Condition())
def usd_currency_rates_cached():
    # try:
    #     return forex_python.converter.CurrencyRates().get_rates('USD')
    # except forex_python.converter.RatesNotAvailableError:
    #     print("RatesNotAvailableError -- using fallback!")
    #     # 2023-05-04 fallback
    return {
        "EUR": 0.9161704076958315,
        "JPY": 131.46129180027486,
        "BGN": 1.7918460833715073,
        "CZK": 21.44663307375172,
        "DKK": 6.8263857077416406,
        "GBP": 0.8016032982134678,
        "HUF": 344.57169033440226,
        "PLN": 4.293449381584975,
        "RON": 4.52304168575355,
        "SEK": 10.432890517636281,
        "CHF": 0.9049931287219424,
        "ISK": 137.15071003206597,
        "NOK": 10.43105817682089,
        "TRY": 19.25744388456253,
        "AUD": 1.4944571690334403,
        "BRL": 5.047732478240953,
        "CAD": 1.3471369674759506,
        "CNY": 6.8725606962895105,
        "HKD": 7.849931287219422,
        "IDR": 14924.993128721942,
        "INR": 81.87402656894183,
        "KRW": 1318.1951442968393,
        "MXN": 18.288960146587264,
        "MYR": 4.398992212551534,
        "NZD": 1.592945487860742,
        "PHP": 54.56894182317912,
        "SGD": 1.3290884104443428,
        "THB": 34.054970224461755,
        "ZAR": 18.225286303252407,
    }


def check_is_signed_in(cookies, mariapersist_engine):
    with Session(mariapersist_engine) as mariapersist_session:
        cursor = get_cursor_ping(mariapersist_session)
        account_id = get_active_account_id_from_cookies(cursor, cookies)
        if account_id is not None:
            return True
        return False


def check_is_member(cookies, mariapersist_engine):
    with Session(mariapersist_engine) as mariapersist_session:
        cursor = get_cursor_ping(mariapersist_session)
        account_id = get_active_account_id_from_cookies(cursor, cookies)
        if account_id is not None:
            account_fast_download_info = get_account_fast_download_info(mariapersist_session, account_id)
            if account_fast_download_info is not None:
                return True
        return False


def has_ever_been_member_sql(account_id_sql):
    return f"EXISTS (SELECT 1 FROM mariapersist_accounts INNER JOIN mariapersist_memberships USING (account_id) WHERE mariapersist_accounts.account_id = {account_id_sql} AND (mariapersist_memberships.membership_start <= CURDATE() OR mariapersist_memberships.membership_start IS NULL) AND mariapersist_accounts.status = 0)"


def check_has_ever_been_member(cursor, account_id):
    cursor.execute(f"SELECT {has_ever_been_member_sql('%(account_id)s')}", {"account_id": account_id})
    return fetch_one_field(cursor) == 1


def check_skip_browser_checks_and_get_account_id(cookies, mariapersist_engine):
    with Session(mariapersist_engine) as mariapersist_session:
        cursor = get_cursor_ping(mariapersist_session)
        account_id = get_active_account_id_from_cookies(cursor, cookies)
        if account_id is not None:
            account_fast_download_info = get_account_fast_download_info(mariapersist_session, account_id)
            if account_fast_download_info is not None:
                if account_fast_download_info["skip_browser_checks_factor"] > 0:
                    return account_id, account_fast_download_info["skip_browser_checks_factor"]
        return None


@functools.cache
def membership_tier_names(display_lang):
    with force_locale(display_lang):
        return {
            "1": gettext("common.membership.tier_name.bonus"),
            "2": gettext("common.membership.tier_name.2"),
            "3": gettext("common.membership.tier_name.3"),
            "4": gettext("common.membership.tier_name.4"),
            "5": gettext("common.membership.tier_name.5"),
        }


MEMBERSHIP_TIER_COSTS = {
    "2": 7,
    "3": 10,
    "4": 30,
    "5": 120,
}
MEMBERSHIP_METHOD_DISCOUNTS = {
    # Note: keep manually in sync with HTML.
    # "crypto": 20,
    # "payment2": 20,
    # # "cc":     20,
    # "binance": 20,
    # "paypal": 20,
    # "payment2paypal": 20,
    # "payment2cc": 20,
    # "payment2cashapp": 20,
    "crypto": 0,
    "payment2": 30,
    # "cc":     0,
    "binance": 0,
    "paypal": 0,
    "payment2paypal": 0,
    "payment2cc": 0,
    "payment2cashapp": 30,
    "payment2revolut": 30,
    "paypalreg": 0,
    "amazon": 0,
    "amazon_co_uk": 0,
    "amazon_fr": 0,
    "amazon_it": 0,
    "amazon_ca": 0,
    "amazon_de": 0,
    "amazon_es": 0,
    "amazon_au": 0,
    "amazon_jp": 0,
    # "bmc":    0,
    # "alipay": 0,
    # "pix":    0,
    "payment1b_alipay": 0,
    "payment1b_alipay_cc": 0,
    "payment1b_wechat": 0,
    "payment1c_alipay": 0,
    "payment1c_alipay_cc": 0,
    "payment1c_wechat": 0,
    # "payment1d_alipay": 0,
    # "payment1d_alipay_cc": 0,
    # "payment1d_wechat": 0,
    "payment3a": 0,
    "payment3a_cc": 0,
    "payment3b": 0,
    "givebutter": 0,
    "hoodpay": 0,
    "ccexp": 0,
}
MEMBERSHIP_DURATION_DISCOUNTS = {
    # Note: keep manually in sync with HTML.
    "1": 0,
    "3": 5,
    "6": 10,
    "12": 20,
    "24": 25,
    "48": 30,
    "96": 35,
}
MEMBERSHIP_DOWNLOADS_PER_DAY = {
    "1": 0,
    "2": 25,
    "3": 50,
    "4": 200,
    "5": 1000,
}
# Keep in sync.
MEMBERSHIP_BONUSDOWNLOADS_PER_DAY = {
    "1": 0,
    "2": 10,
    "3": 25,
    "4": 50,
    "5": 500,
}
MEMBERSHIP_TELEGRAM_URL = {
    "1": "",
    "2": "",
    "3": "",
    "4": MEMBERS_TELEGRAM_URL,
    "5": MEMBERS_TELEGRAM_URL,
}
MEMBERSHIP_SKIP_BROWSER_CHECKS_FACTOR = {
    "1": 0,
    "2": 0.2,
    "3": 1,
    "4": 1,
    "5": 1,
}
MEMBERSHIP_EXCHANGE_RATE_RMB = 6.8
MEMBERSHIP_EXCHANGE_RATE_JPY = 150.0
MEMBERSHIP_METHOD_MINIMUM_CENTS_USD = {
    "crypto": 0,
    "payment2": 0,
    # "cc":     20,
    "binance": 0,
    "paypal": 3500,
    "payment2paypal": 2500,
    "payment2cashapp": 2500,
    "payment2revolut": 2500,
    "payment2cc": 0,
    "paypalreg": 0,
    "amazon": 1000,
    "amazon_co_uk": 1000,
    "amazon_fr": 1000,
    "amazon_it": 1000,
    "amazon_ca": 1000,
    "amazon_de": 1000,
    "amazon_es": 1000,
    "amazon_au": 1000,
    "amazon_jp": 1000,
    # "bmc":    0,
    # "alipay": 0,
    # "pix":    0,
    "payment1b_alipay": 0,
    "payment1b_alipay_cc": 0,
    "payment1b_wechat": 0,
    "payment1c_alipay": 0,
    "payment1c_alipay_cc": 0,
    "payment1c_wechat": 0,
    # "payment1d_alipay": 0,
    # "payment1d_alipay_cc": 0,
    # "payment1d_wechat": 0,
    "payment3a": 0,
    "payment3a_cc": 0,
    "payment3b": 0,
    "givebutter": 500,
    "hoodpay": 1000,
    "ccexp": 99999999,
}
MEMBERSHIP_METHOD_MAXIMUM_CENTS_NATIVE = {
    # Can actually do 100000 for all of these, but we don't want to incur fees for high donations in RMB.
    # "payment1b_alipay": 100000,
    # "payment1b_alipay_cc": round(100000/MEMBERSHIP_EXCHANGE_RATE_RMB), # Actual number in USD!
    # "payment1b_wechat": 100000,
    # "payment1c_alipay": 100000,
    # "payment1c_alipay_cc": round(100000/MEMBERSHIP_EXCHANGE_RATE_RMB), # Actual number in USD!
    # "payment1c_wechat": 100000,
    # "payment1d_alipay": 100000,
    # "payment1d_alipay_cc": round(100000/MEMBERSHIP_EXCHANGE_RATE_RMB), # Actual number in USD!
    # "payment1d_wechat": 100000,
    "payment1b_alipay": 70000,
    "payment1b_alipay_cc": round(70000 / MEMBERSHIP_EXCHANGE_RATE_RMB),  # Actual number in USD!
    "payment1b_wechat": 70000,
    "payment1c_alipay": 70000,
    "payment1c_alipay_cc": round(70000 / MEMBERSHIP_EXCHANGE_RATE_RMB),  # Actual number in USD!
    "payment1c_wechat": 70000,
    # "payment1d_alipay": 70000,
    # "payment1d_alipay_cc": round(70000/MEMBERSHIP_EXCHANGE_RATE_RMB), # Actual number in USD!
    # "payment1d_wechat": 70000,
    # "payment3a": 500000,
    # "payment3a_cc": round(500000/MEMBERSHIP_EXCHANGE_RATE_RMB), # Actual number in USD!
    "payment3a": 50000,
    "payment3a_cc": round(50000 / MEMBERSHIP_EXCHANGE_RATE_RMB),  # Actual number in USD!
    "payment3b": 50000,
    "amazon": 20000,  # 60000,
    "amazon_co_uk": 10000,  # 30000,
    "amazon_fr": 12000,  # 30000,
    "amazon_it": 12000,  # 30000,
    "amazon_ca": 17000,  # 60000,
    "amazon_de": 12000,  # 30000,
    "amazon_es": 12000,  # 30000,
    "amazon_au": 17000,  # 60000,
    "amazon_jp": 500000,  # round(500000 / MEMBERSHIP_EXCHANGE_RATE_JPY), # Actual number in USD!
}
MEMBERSHIP_MAX_BONUS_DOWNLOADS = 10000


def get_is_membership_double():
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    return now.strftime("%Y-%m") in ["2026-09"]  # Remember to set to ONE MONTH LATER a few lines below


def get_is_membership_double_with_leeway():
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    return get_is_membership_double() or (now.strftime("%Y-%m") == "2026-10" and now.day <= 2)


def get_is_membership_extra_month():
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    return now.strftime("%Y-%m") in ["2026-11"]  # Remember to set to ONE MONTH LATER a few lines below


def get_is_membership_extra_month_with_leeway():
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    return get_is_membership_extra_month() or (now.strftime("%Y-%m") == "2026-12" and now.day <= 2)


def get_account_fast_download_info(mariapersist_session, account_id):
    mariapersist_session.connection().connection.ping(reconnect=True)
    cursor = mariapersist_session.connection().connection.cursor(pymysql.cursors.DictCursor)
    cursor.execute(
        "SELECT mariapersist_memberships.membership_tier AS membership_tier, mariapersist_memberships.bonus_downloads AS bonus_downloads, mariapersist_accounts.skip_memberships_limit AS skip_memberships_limit FROM mariapersist_accounts INNER JOIN mariapersist_memberships USING (account_id) WHERE mariapersist_accounts.account_id = %(account_id)s AND mariapersist_memberships.membership_expiration >= CURDATE() AND (mariapersist_memberships.membership_start <= CURDATE() OR mariapersist_memberships.membership_start IS NULL) AND mariapersist_accounts.status = 0",
        {"account_id": account_id},
    )
    memberships = cursor.fetchall()
    if len(memberships) == 0:
        return None

    downloads_per_day = 0
    bonus_downloads = 0
    skip_memberships_limit = False
    for membership in memberships:
        downloads_per_day += MEMBERSHIP_DOWNLOADS_PER_DAY[membership["membership_tier"]]
        bonus_downloads += membership["bonus_downloads"]
        if membership["skip_memberships_limit"] == 1:
            skip_memberships_limit = True

    if bonus_downloads > MEMBERSHIP_MAX_BONUS_DOWNLOADS:
        bonus_downloads = MEMBERSHIP_MAX_BONUS_DOWNLOADS
    downloads_per_day += bonus_downloads

    hours_window = 24
    if downloads_per_day < 450:  # More leeway for smaller accounts, so people are less likely to get confused
        hours_window = 18

    cursor.execute(
        "SELECT COUNT(md5) FROM mariapersist_fast_download_access " "WHERE timestamp >= %(timestamp)s AND account_id = %(account_id)s " "LIMIT 1",
        {"timestamp": datetime.datetime.now(tz=datetime.timezone.utc) - datetime.timedelta(hours=hours_window), "account_id": account_id},
    )
    downloads_done_today = fetch_one_field(cursor) or 0

    cursor.execute(
        "SELECT md5 FROM mariapersist_fast_download_access " "WHERE timestamp >= %(timestamp)s AND account_id = %(account_id)s " "ORDER BY timestamp DESC " "LIMIT 10000",
        {"timestamp": datetime.datetime.now(tz=datetime.timezone.utc) - datetime.timedelta(hours=hours_window), "account_id": account_id},
    )
    recently_downloaded_md5s = [md5.hex() for md5 in fetch_scalars(cursor)]

    max_tier = str(max([int(membership["membership_tier"]) for membership in memberships]))

    return {
        "downloads_left": max(0, downloads_per_day - downloads_done_today),
        "recently_downloaded_md5s": recently_downloaded_md5s,
        "downloads_per_day": downloads_per_day,
        "telegram_url": MEMBERSHIP_TELEGRAM_URL[max_tier],
        "skip_browser_checks_factor": MEMBERSHIP_SKIP_BROWSER_CHECKS_FACTOR[max_tier],
        "downloads_done_today": downloads_done_today,
        # Warning: this only turns True when a user has at least one membership:
        "skip_memberships_limit": skip_memberships_limit,
    }


def validate_ref_id(ref_id):
    if not ref_id:
        return False
    return re.fullmatch(r"[A-Za-z0-9]+", ref_id) and len(ref_id) < 20


# def get_referral_account_id(mariapersist_session, potential_ref_account_id, current_account_id):
#     if potential_ref_account_id is None:
#         return None
#     if potential_ref_account_id == current_account_id:
#         return None
#     if account_can_make_referrals(mariapersist_session, current_account_id):
#         return potential_ref_account_id
#     else:
#         return None

# def account_can_make_referrals(mariapersist_session, account_id):
#     mariapersist_session.connection().connection.ping(reconnect=True)
#     cursor = mariapersist_session.connection().connection.cursor(pymysql.cursors.DictCursor)
#     # Note the mariapersist_memberships.membership_tier >= 2 so we don't count bonus memberships.
#     cursor.execute('SELECT COUNT(*) AS count FROM mariapersist_accounts INNER JOIN mariapersist_memberships USING (account_id) WHERE mariapersist_accounts.account_id = %(account_id)s AND mariapersist_memberships.membership_expiration >= CURDATE() AND mariapersist_memberships.membership_tier >= 2', { 'account_id': account_id })
#     return (cursor.fetchone()['count'] > 0)


def cents_to_usd_str(cents):
    return str(cents)[:-2] + "." + str(cents)[-2:]


def format_currency(cost_cents_native_currency, native_currency_code, locale):
    output = babel.numbers.format_currency(cost_cents_native_currency / 100, native_currency_code, locale=locale)
    if output.endswith(".00") or output.endswith(",00"):
        output = output[0:-3]
    return output


def membership_format_native_currency(locale, native_currency_code, cost_cents_native_currency, cost_cents_usd):
    with force_locale(locale):
        if native_currency_code in ["USD", "CAD", "EUR", "GBP", "AUD", "JPY"]:  # Don't show USD comparison for these.
            return {
                "cost_cents_native_currency_str_calculator": gettext("common.membership.format_currency.total", amount=format_currency(cost_cents_native_currency, native_currency_code, locale)),
                "cost_cents_native_currency_str_button": f"{format_currency(cost_cents_native_currency, native_currency_code, locale)}",
                "cost_cents_native_currency_str_donation_page_formal": f"{format_currency(cost_cents_native_currency, native_currency_code, locale)}",
                "cost_cents_native_currency_str_donation_page_instructions": f"{format_currency(cost_cents_native_currency, native_currency_code, locale)}",
            }
        else:
            return {
                "cost_cents_native_currency_str_calculator": gettext(
                    "common.membership.format_currency.total_with_usd",
                    amount=format_currency(cost_cents_native_currency, native_currency_code, locale),
                    amount_usd=format_currency(cost_cents_usd, "USD", locale),
                ),
                "cost_cents_native_currency_str_button": f"{format_currency(cost_cents_native_currency, native_currency_code, locale)}",
                "cost_cents_native_currency_str_donation_page_formal": gettext(
                    "common.membership.format_currency.amount_with_usd",
                    amount=format_currency(cost_cents_native_currency, native_currency_code, locale),
                    amount_usd=format_currency(cost_cents_usd, "USD", locale),
                ),
                "cost_cents_native_currency_str_donation_page_instructions": gettext(
                    "common.membership.format_currency.amount_with_usd",
                    amount=format_currency(cost_cents_native_currency, native_currency_code, locale),
                    amount_usd=format_currency(cost_cents_usd, "USD", locale),
                ),
            }
        # elif native_currency_code == 'COFFEE':
        #     return {
        #         'cost_cents_native_currency_str_calculator': f"{format_currency(cost_cents_native_currency * 5, 'USD', locale)} ({cost_cents_native_currency} ☕️) total",
        #         'cost_cents_native_currency_str_button': f"{format_currency(cost_cents_native_currency * 5, 'USD', locale)}",
        #         'cost_cents_native_currency_str_donation_page_formal': f"{format_currency(cost_cents_native_currency * 5, 'USD', locale)} ({cost_cents_native_currency} ☕️)",
        #         'cost_cents_native_currency_str_donation_page_instructions': f"{cost_cents_native_currency} “coffee” ({format_currency(cost_cents_native_currency * 5, 'USD', locale)})",
        #     }


@cachetools.cached(cache=cachetools.TTLCache(maxsize=1024, ttl=60 * 60), condition=threading.Condition())
def membership_costs_data(locale):
    usd_currency_rates = usd_currency_rates_cached()

    def calculate_membership_costs(inputs):
        tier = inputs["tier"]
        method = inputs["method"]
        duration = inputs["duration"]
        if (tier not in MEMBERSHIP_TIER_COSTS.keys()) or (method not in MEMBERSHIP_METHOD_DISCOUNTS.keys()) or (duration not in MEMBERSHIP_DURATION_DISCOUNTS.keys()):
            raise Exception("Invalid fields")

        discounts = MEMBERSHIP_METHOD_DISCOUNTS[method] + MEMBERSHIP_DURATION_DISCOUNTS[duration]
        monthly_cents = round(MEMBERSHIP_TIER_COSTS[tier] * (100 - discounts))
        cost_cents_usd = monthly_cents * int(duration)
        monthly_cents_no_discounts = round(MEMBERSHIP_TIER_COSTS[tier] * 100)
        cost_cents_usd_no_discounts = monthly_cents_no_discounts * int(duration)

        native_currency_code = "USD"
        cost_cents_native_currency = cost_cents_usd
        cost_cents_native_currency_no_discounts = cost_cents_usd_no_discounts
        if method in ["alipay", "payment1b_alipay", "payment1b_wechat", "payment1c_alipay", "payment1c_wechat", "payment3a", "payment3b"]:
            native_currency_code = "CNY"
            cost_cents_native_currency = math.floor(cost_cents_usd * MEMBERSHIP_EXCHANGE_RATE_RMB / 100) * 100
            cost_cents_native_currency_no_discounts = math.floor(cost_cents_usd_no_discounts * MEMBERSHIP_EXCHANGE_RATE_RMB / 100) * 100

            # Get just over 700RMB to 700RMB, since that's the maximum for several of our providers.
            if cost_cents_native_currency >= 70000 and cost_cents_native_currency <= 73500:
                cost_cents_native_currency = 70000
        # elif method == 'bmc':
        #     native_currency_code = 'COFFEE'
        #     cost_cents_native_currency = round(cost_cents_usd / 500)
        elif method in ["amazon_jp"]:
            native_currency_code = "JPY"
            cost_cents_native_currency = math.floor(cost_cents_usd * MEMBERSHIP_EXCHANGE_RATE_JPY / 100) * 100
            cost_cents_native_currency_no_discounts = math.floor(cost_cents_usd_no_discounts * MEMBERSHIP_EXCHANGE_RATE_JPY / 100) * 100

            if cost_cents_native_currency <= 50000:
                cost_cents_native_currency = 50000
            elif cost_cents_native_currency <= 140000:
                cost_cents_native_currency = 100000
            elif cost_cents_native_currency <= 240000:
                cost_cents_native_currency = 200000
            elif cost_cents_native_currency <= 340000:
                cost_cents_native_currency = 300000
            elif cost_cents_native_currency <= 600000:
                cost_cents_native_currency = 500000

            cost_cents_usd = round(cost_cents_native_currency / MEMBERSHIP_EXCHANGE_RATE_JPY)
        elif method in ["amazon", "amazon_co_uk", "amazon_fr", "amazon_it", "amazon_ca", "amazon_de", "amazon_es", "amazon_au"]:
            if method in ["amazon_co_uk"]:
                cost_cents_native_currency = math.ceil(cost_cents_usd * 0.8)
                cost_cents_native_currency_no_discounts = math.ceil(cost_cents_usd_no_discounts * 0.8)
                if cost_cents_usd > 2300 and cost_cents_usd < 3000:
                    cost_cents_native_currency = 2000
                native_currency_code = "GBP"
            elif method in ["amazon_ca", "amazon_au"]:
                cost_cents_native_currency = math.ceil(cost_cents_usd * 1.4)
                cost_cents_native_currency_no_discounts = math.ceil(cost_cents_usd_no_discounts * 1.4)
                if cost_cents_usd > 1800 and cost_cents_usd < 2300:
                    cost_cents_native_currency = 3000
                if method == "amazon_ca":
                    native_currency_code = "CAD"
                elif method == "amazon_au":
                    native_currency_code = "AUD"
                else:
                    raise Exception(f"Unexpected {method=} HGDDFJMZDJ")
            elif method in ["amazon_fr", "amazon_it", "amazon_de", "amazon_es"]:
                cost_cents_native_currency = cost_cents_usd
                cost_cents_native_currency_no_discounts = cost_cents_usd_no_discounts
                native_currency_code = "EUR"
            else:
                cost_cents_native_currency = cost_cents_usd
                cost_cents_native_currency_no_discounts = cost_cents_usd_no_discounts
            if cost_cents_native_currency <= 500:
                cost_cents_native_currency = 500
            elif cost_cents_native_currency <= 700:
                cost_cents_native_currency = 700
            elif cost_cents_native_currency <= 1000:
                cost_cents_native_currency = 1000
            elif cost_cents_native_currency <= 1500:
                cost_cents_native_currency = 1500
            elif cost_cents_native_currency <= 2200:
                cost_cents_native_currency = 2000
            elif cost_cents_native_currency <= 2700:
                cost_cents_native_currency = 2500
            elif (cost_cents_native_currency <= 10000) and (method in ["amazon"]):  # The others don't support increments of 5
                cost_cents_native_currency = (cost_cents_native_currency // 500) * 500
            elif cost_cents_native_currency <= 20200:
                cost_cents_native_currency = round(cost_cents_native_currency / 1000) * 1000
            elif cost_cents_native_currency <= 200000:
                cost_cents_native_currency = math.ceil(cost_cents_native_currency / 5000) * 5000
            else:
                cost_cents_native_currency = math.ceil(cost_cents_native_currency / 10000) * 10000
            if method in ["amazon_co_uk"]:
                cost_cents_usd = round(cost_cents_native_currency / 0.8)
            elif method in ["amazon_ca", "amazon_au"]:
                cost_cents_usd = round(cost_cents_native_currency / 1.4)
            else:
                cost_cents_usd = cost_cents_native_currency
        elif method == "pix":
            native_currency_code = "BRL"
            cost_cents_native_currency = round(cost_cents_usd * usd_currency_rates["BRL"] / 100) * 100
            cost_cents_native_currency_no_discounts = round(cost_cents_usd_no_discounts * usd_currency_rates["BRL"] / 100) * 100

        formatted_native_currency = membership_format_native_currency(locale, native_currency_code, cost_cents_native_currency, cost_cents_usd)
        formatted_native_currency_no_discounts = membership_format_native_currency(locale, native_currency_code, cost_cents_native_currency_no_discounts, cost_cents_usd_no_discounts)

        return {
            "cost_cents_usd": cost_cents_usd,
            "cost_cents_usd_str": babel.numbers.format_currency(cost_cents_usd / 100.0, "USD", locale=locale),
            "cost_cents_native_currency": cost_cents_native_currency,
            "cost_cents_native_currency_str_calculator": formatted_native_currency["cost_cents_native_currency_str_calculator"],
            "cost_cents_native_currency_str_calculator_no_discounts": formatted_native_currency_no_discounts["cost_cents_native_currency_str_calculator"]
            if (cost_cents_native_currency_no_discounts > cost_cents_native_currency)
            else "",
            "cost_cents_native_currency_str_button": formatted_native_currency["cost_cents_native_currency_str_button"],
            "native_currency_code": native_currency_code,
            "monthly_cents": monthly_cents,
            "monthly_cents_str": babel.numbers.format_currency(monthly_cents / 100.0, "USD", locale=locale),
            "discounts": discounts,
            "duration": duration,
            "tier_name": membership_tier_names(locale)[tier],
        }

    data = {}
    for tier in MEMBERSHIP_TIER_COSTS.keys():
        for method in MEMBERSHIP_METHOD_DISCOUNTS.keys():
            for duration in MEMBERSHIP_DURATION_DISCOUNTS.keys():
                inputs = {"tier": tier, "method": method, "duration": duration}
                data[f"{tier},{method},{duration}"] = calculate_membership_costs(inputs)
    return data


def get_cursor_noping(session):
    return session.connection().connection.cursor(pymysql.cursors.DictCursor)


def get_cursor_ping(session):
    session.connection().connection.ping(reconnect=True)
    return session.connection().connection.cursor(pymysql.cursors.DictCursor)


def get_cursor_ping_conn(connection):
    connection.connection.ping(reconnect=True)
    return connection.connection.cursor(pymysql.cursors.DictCursor)


def fetch_one_field(cursor):
    row = cursor.fetchone()
    if row is None:
        return None
    return row[next(iter(row))]


def fetch_scalars(cursor) -> list:
    """
    Fetches value of the first column from all the rows using the cursor
    :return: A list of values of the first column.
    """
    rows = cursor.fetchall()
    if rows is None or len(rows) <= 0:
        return []
    scalars = []
    for row in rows:
        scalars.append(row[next(iter(row))])
    return scalars


def split_columns_row(row: dict | None, column_count: list[int]) -> tuple | None:
    """Splits separate table columns into tuple values
    Example: SELECT * FROM table1.*, table2.* JOIN table2 USING (id)
    Returns: tuple( {table1 dict}, {table2 dict} )
    """
    if row is None:
        return None

    column_count_index = 0
    column_index = 0
    tuple_values: list[dict | None] = [dict() for _ in column_count]
    for column in iter(row):
        # Remove any table name prefixes
        # These appear if two columns with the same name appear in a single SQL query (e.g. table1.id and table2.id)
        # Columns with the same name cannot appear in a single table so it's safe to just trim out the prefix here
        dict_column_name = column[(column.find(".") + 1) :]

        cast(dict, tuple_values[column_count_index])[dict_column_name] = row[column]
        column_index += 1

        if column_count[column_count_index] <= column_index:
            found_non_none = False
            for column_value in cast(dict, tuple_values[column_count_index]).values():
                if column_value is not None:
                    found_non_none = True
                    break

            if not found_non_none:
                # Set tuple value to None if the entire list was just containing Nones
                tuple_values[column_count_index] = None

            column_count_index += 1
            column_index = 0

    return tuple(tuple_values)


def split_columns(rows: list[dict], column_count: list[int]) -> list[tuple]:
    """Splits separate table columns into tuple values
    Example: SELECT * FROM table1.*, table2.* JOIN table2 USING (id)
    Returns: tuple( {table1 dict}, {table2 dict} )
    """
    tuples = []
    for row in rows:
        tuples.append(cast(tuple, split_columns_row(row, column_count)))
    return tuples


def get_UNCHECKED_account_id(cookies):
    if len(cookies.get(ACCOUNT_COOKIE_NAME, "")) > 0:
        try:
            assert SECRET_KEY
            account_data = jwt.decode(jwt=JWT_PREFIX + cookies[ACCOUNT_COOKIE_NAME], key=SECRET_KEY, algorithms=["HS256"], options={"verify_signature": True, "require": ["iat"], "verify_iat": True})
        except jwt.exceptions.InvalidTokenError:
            return None
        return account_data["a"]
    return None


def get_active_account_by_id(cursor, account_id: str) -> dict | None:
    cursor.execute("SELECT * FROM mariapersist_accounts WHERE account_id = %(account_id)s AND status=0 LIMIT 1", {"account_id": account_id})
    return cursor.fetchone()


def get_active_account_from_cookies(cursor, cookies) -> dict | None:
    account_id = get_UNCHECKED_account_id(cookies)
    if account_id is None:
        return None
    return get_active_account_by_id(cursor, account_id)


def get_active_account_id_from_cookies(cursor, cookies):
    account = get_active_account_from_cookies(cursor, cookies)
    if account is None:
        return None
    return account["account_id"]


def get_active_or_inactive_account_by_id(cursor, account_id: str) -> dict | tuple | None:
    cursor.execute("SELECT * FROM mariapersist_accounts WHERE account_id = %(account_id)s AND status=0 LIMIT 1", {"account_id": account_id})
    return cursor.fetchone()


def gc_notify(cursor, request_data, dont_store_errors=False):
    message = email.message_from_bytes(request_data, policy=email.policy.default)

    to_split = message["X-Original-To"].replace("+", "@").split("@")
    if len(to_split) != 3:
        print(f"Warning: gc_notify message '{message['X-Original-To']}' with wrong X-Original-To: {message['X-Original-To']}")
        return "", 404
    donation_id = receipt_id_to_donation_id(to_split[1])

    donation = None
    if donation_id is not None:
        cursor.execute("SELECT * FROM mariapersist_donations WHERE donation_id=%(donation_id)s LIMIT 1", {"donation_id": donation_id})
        donation = cursor.fetchone()

    if donation is None:
        print(f"Warning: gc_notify message '{message['X-Original-To']}' donation_id not found {donation_id}")

    # Don't bail out yet, because confirm_membership handles this case properly, and if we
    # bail out here we don't handle multiple gift cards sent to the same address.
    # if int(donation['processing_status']) == 1:
    #     # Already confirmed.
    #     return "", 404

    message_body = "\n\n".join([cast(bytes, cast(Message, item).get_payload(decode=True)).decode() for item in message.get_payload() if item is not None])

    def exec_err(error_txt):
        if (not dont_store_errors) and (donation is not None):
            donation_json = orjson.loads(donation["json"])
            donation_json["gc_notify_debug"] = donation_json.get("gc_notify_debug") or []
            donation_json["gc_notify_debug"].append({"error": error_txt, "message_body": message_body, "email_data": request_data.decode()})
            cursor.execute("UPDATE mariapersist_donations SET json=%(json)s WHERE donation_id = %(donation_id)s LIMIT 1", {"donation_id": donation_id, "json": orjson.dumps(donation_json)})
            cursor.execute("COMMIT")
        print(error_txt)
        return "", 404

    if message["Subject"] is None:
        return exec_err("Warning: gc_notify missing Subject")

    auth_results = "\n\n".join(message.get_all("Authentication-Results") or [])
    if "dkim=pass" not in auth_results:
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' with wrong auth_results: {auth_results}")

    if (re.search(r"<gc-orders@gc\.email\.amazon\.(com|co\.uk|fr|it|ca|de|es|com\.au|co\.jp)>$", message["From"].strip()) is None) and (
        re.search(r"<do-not-reply@(gift-cards\.)?amazon\.(com|co\.uk|fr|it|ca|de|es|com\.au|co\.jp)>$", message["From"].strip()) is None
    ):
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' with wrong From: {message['From']}")

    suffixes = [
        "sent you an Amazon Gift Card!",
        "sent you an Amazon.com.au Gift Card!",
        "is waiting",
        "une carte cadeau Amazon !",
        "vous attend",
        "un buono regalo Amazon!",
        "ti aspetta",
        "Amazon Geschenkgutschein geschickt!",
        "wartet auf Sie.",
        "Tarjeta regalo de Amazon.",
        "esperando",
        "ません",
        "きました！",
    ]
    subject_stripped = message["Subject"].strip()
    if not any([subject_stripped.lower().endswith(suffix.lower()) for suffix in suffixes]):
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' with wrong Subject: {message['Subject']}")

    potential_money = re.findall(r"\n[$€£][ \xa0]?([0123456789]+[.,][0123456789]{2})", message_body)
    if len(potential_money) == 0:
        potential_money = re.findall(r"\n([0123456789]+[.,][0123456789]{2})[ \xa0]?[$€£]", message_body)
    if len(potential_money) == 0:
        potential_money = re.findall(r"\n([￥][ \xa0]?[0123456789]+,000)", message_body)
    if len(potential_money) == 0:
        potential_money = re.findall(r"\n([￥][ \xa0]?[0123456789]+)", message_body)
    if len(potential_money) == 0:
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' with no matches for potential_money")

    links = [str(link[0]) for link in re.findall(r'(https://www.amazon.(com|co\.uk|fr|it|ca|de|es|com\.au|co\.jp)/gp/r.html?[^\n)>"]+)', message_body)]
    if len(links) == 0:
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' with no matches for links")

    # Keep in sync!
    main_link = None
    domain = None
    for potential_link in links:
        if "%2Fg%2F" in potential_link:
            main_link = potential_link
            break
    if main_link is not None:
        domain = re.findall(r"amazon.(com/|co\.uk/|fr/|it/|ca/|de/|es/|com\.au/|co\.jp/)gp", main_link)[0].removesuffix("/")
        main_link = main_link.split("%2Fg%2F", 1)[1]
        main_link = main_link.split("%3F", 1)[0]
        main_link = f"https://www.amazon.{domain}/g/{main_link}"
    cursor.execute(
        "INSERT IGNORE INTO mariapersist_giftcards (donation_id, link, email_data) VALUES (%(donation_id)s, %(link)s, %(email_data)s)",
        {"donation_id": (donation_id if (donation_id is not None) else "unknown_none"), "link": main_link, "email_data": request_data},
    )
    cursor.execute("COMMIT")

    if main_link is None:
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' with no matches for main_link")
    if domain is None:
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' with no matches for domain")

    if donation is None:
        print(f"Warning: gc_notify bailing because donation is None {donation_id=}")
        return "", 404

    # Allow currencies with equal or higher exchange rate.
    allowed_domains_for_currency = {
        "USD": ["com", "co.uk", "fr", "it", "de", "es"],
        "GBP": ["co.uk"],
        "EUR": ["com", "co.uk", "fr", "it", "de", "es"],
        # 'CAD': ['ca', 'com.au', 'com', 'co.uk', 'fr', 'it', 'de', 'es'],
        "CAD": ["ca", "com", "co.uk", "fr", "it", "de", "es"],
        "AUD": ["ca", "com.au", "com", "co.uk", "fr", "it", "de", "es"],
        "JPY": ["co.jp"],
    }[donation["native_currency_code"]]
    if domain not in allowed_domains_for_currency:
        return exec_err(
            f"Warning: gc_notify message '{message['X-Original-To']}' with invalid domain for current currency {domain=} {donation['native_currency_code']=} {allowed_domains_for_currency=}"
        )

    # Keep in sync!
    if "￥" in potential_money[-1]:
        money = float(potential_money[-1].replace("￥", "").replace(" ", "").replace(",", ""))
    else:
        money = float(potential_money[-1].replace(",", "."))
    # Allow for 5% margin
    if money * 105 < int(donation["cost_cents_native_currency"]):
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' with too small amount gift card {money*110} < {donation['cost_cents_native_currency']}")

    data_value = {"links": links, "money": money}
    if not confirm_membership(cursor, donation_id, "amazon_gc_done", data_value):
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' confirm_membership failed")

    return ""


# To test:
# ./run flask shell
# import allthethings.utils
# import pymysql
# from allthethings.extensions import es, all_ex_handles, engine, mariapersist_engine
# cursor = mariapersist_engine.connect().connection.cursor(pymysql.cursors.DictCursor)
# allthethings.utils.confirm_membership(cursor, "DONATION_ID_FROM_URL", "payment2_status", {})
def confirm_membership(cursor, donation_id, data_key, data_value):
    for attempt in range(1, 10000):
        cursor.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
        cursor.execute("START TRANSACTION")
        try:
            retval = confirm_membership_inner(cursor, donation_id, data_key, data_value)
            cursor.execute("COMMIT")
            return retval
        except Exception:
            if attempt >= 3:
                raise
            cursor.execute("ROLLBACK")
            # Retry clashing transactions with a random delay.
            time.sleep(random.random() * 2.0)
    return False


# Keep in sync.
def confirm_membership_inner(cursor, donation_id, data_key, data_value):
    cursor.execute("SELECT * FROM mariapersist_donations WHERE donation_id=%(donation_id)s LIMIT 1", {"donation_id": donation_id})
    donation = cursor.fetchone()
    if donation is None:
        print(f"Warning: failed {data_key} request because of donation not found: {donation_id}")
        return False
    if donation["processing_status"] in [1, 6]:
        # Already confirmed
        return True
    if donation["processing_status"] not in [0, 2, 4]:
        print(f"Warning: failed {data_key} request because processing_status != 0,2,4: {donation_id}")
        return False
    # # Allow for 10% margin
    # if float(data['money']) * 110 < donation['cost_cents_native_currency']:
    #     print(f"Warning: failed {data_key} request of 'money' being too small: {data}")
    #     return False

    donation_json = orjson.loads(donation["json"])
    if donation_json["method"] not in [
        "payment1b_alipay",
        "payment1b_alipay_cc",
        "payment1b_wechat",
        "payment1c_alipay",
        "payment1c_alipay_cc",
        "payment1c_wechat",
        "payment2",
        "payment2paypal",
        "payment2cashapp",
        "payment2revolut",
        "payment2cc",
        "amazon",
        "amazon_co_uk",
        "amazon_fr",
        "amazon_it",
        "amazon_ca",
        "amazon_de",
        "amazon_es",
        "amazon_au",
        "amazon_jp",
        "hoodpay",
        "payment3a",
        "payment3a_cc",
        "payment3b",
    ]:
        print(f"Warning: failed {data_key} request because method is not valid: {donation_id}")
        return False

    cursor.execute("SELECT * FROM mariapersist_accounts WHERE account_id=%(account_id)s AND status=0 LIMIT 1", {"account_id": donation["account_id"]})
    account = cursor.fetchone()
    if account is None:
        print(f"Warning: failed {data_key} request because of account not found: {donation_id}")
        return False

    new_tier = int(donation_json["tier"])
    datetime_today = datetime.datetime.combine(datetime.datetime.now(tz=datetime.timezone.utc).date(), datetime.datetime.min.time())
    new_membership_expiration = datetime_today + datetime.timedelta(days=3) + datetime.timedelta(days=31 * int(donation_json["duration"]))
    if get_is_membership_extra_month_with_leeway() and int(donation_json["duration"]) > 1:
        new_membership_expiration += datetime.timedelta(days=31)

    bonus_downloads = 0
    # ref_account_id = donation_json.get('ref_account_id')
    # ref_account_dict = None
    # if ref_account_id is not None:
    #     cursor.execute('SELECT * FROM mariapersist_accounts WHERE account_id=%(account_id)s AND status=0 LIMIT 1', { 'account_id': ref_account_id })
    #     ref_account_dict = cursor.fetchone()
    #     if ref_account_dict is None:
    #         print(f"Warning: failed {data_key} request because of ref_account_dict not found: {donation_id}")
    #         return False
    #     bonus_downloads = MEMBERSHIP_BONUSDOWNLOADS_PER_DAY[str(new_tier)]

    donation_json[data_key] = data_value
    for inserts in [1, 2] if get_is_membership_double_with_leeway() else [1]:
        cursor.execute(
            "INSERT INTO mariapersist_memberships (account_id, membership_tier, membership_expiration, from_donation_id, bonus_downloads) VALUES (%(account_id)s, %(membership_tier)s, %(membership_expiration)s, %(donation_id)s, %(bonus_downloads)s)",
            {"membership_tier": new_tier, "membership_expiration": new_membership_expiration, "account_id": donation["account_id"], "donation_id": donation_id, "bonus_downloads": bonus_downloads},
        )
    # if (ref_account_dict is not None) and (bonus_downloads > 0):
    #     cursor.execute('INSERT INTO mariapersist_memberships (account_id, membership_tier, membership_expiration, from_donation_id, bonus_downloads) VALUES (%(account_id)s, 1, %(membership_expiration)s, %(donation_id)s, %(bonus_downloads)s)', { 'membership_expiration': new_membership_expiration, 'account_id': ref_account_dict['account_id'], 'donation_id': donation_id, 'bonus_downloads': bonus_downloads })
    cursor.execute(
        "UPDATE mariapersist_donations SET json=%(json)s, processing_status=1, paid_timestamp=NOW() WHERE donation_id = %(donation_id)s LIMIT 1",
        {"donation_id": donation_id, "json": orjson.dumps(donation_json)},
    )
    return True


def is_safe_payment2_id(payment_id):
    if not isinstance(payment_id, str):
        return False
    if not (1 <= len(payment_id) <= 128):
        return False
    return all((char.isalnum() or char in "-_") for char in payment_id)


def payment2_check(get_cursor, payment_id, depth=0, seen=None):
    assert PAYMENT2_API_KEY
    if not is_safe_payment2_id(payment_id):
        raise Exception(f"Unexpected unsafe payment2 id! {payment_id=}")
    if seen is None:
        seen = set()
    if depth > 3 or payment_id in seen:
        return (None, False, False)
    seen.add(payment_id)
    payment2_status = None
    for attempt in [1, 2, 3, 4, 5]:
        try:
            payment2_request = httpx.get(f"{PAYMENT2_URL}{payment_id}", headers={"x-api-key": PAYMENT2_API_KEY}, proxy=PAYMENT2_PROXIES, timeout=10.0)
            payment2_request.raise_for_status()
            payment2_status = payment2_request.json()
            break
        except Exception:
            if attempt == 5:
                return (None, False, False)
            time.sleep(0.5)
    assert payment2_status is not None
    assert PAYMENT3_KEY
    if payment2_status["payment_status"] in ["confirmed", "sending", "finished"]:
        if confirm_membership(get_cursor(), payment2_status["order_id"], "payment2_status", payment2_status):
            return (payment2_status, True, True)
        else:
            return (payment2_status, False, False)
    for extra_id in payment2_status.get("payment_extra_ids") or []:
        new_payment2_status, new_success, new_confirmed = payment2_check(get_cursor, str(extra_id), depth + 1, seen)
        if new_confirmed:
            return (new_payment2_status, new_success, new_confirmed)
    return (payment2_status, True, False)


def payment3_check(cursor, donation_id):
    assert PAYMENT3_KEY
    payment3_status = None
    for attempt in range(1, 100):
        try:
            data = {
                # Note that these are sorted by key.
                "mchId": 20000007,
                "mchOrderId": donation_id,
                "time": int(time.time()),
            }
            sign_str = "&".join([f"{k}={v}" for k, v in data.items()]) + "&key=" + PAYMENT3_KEY
            sign = hashlib.md5((sign_str).encode()).hexdigest()
            response = httpx.post(f"https://{PAYMENT3_DOMAIN}/api/deposit/order-info", data={**data, "sign": sign}, proxy=PAYMENT2_PROXIES, timeout=10.0)
            response.raise_for_status()
            payment3_status = response.json()
            if str(payment3_status["code"]) != "1":
                raise Exception(f"Invalid payment3_status {donation_id=}: {payment3_status}")
            break
        except Exception:
            if attempt == 5:
                raise
            time.sleep(1)
    assert payment3_status is not None
    if str(payment3_status["data"]["status"]) in ["2", "3"]:
        if confirm_membership(cursor, donation_id, "payment3_status", payment3_status):
            return (payment3_status, True)
        else:
            return (payment3_status, False)
    return (payment3_status, True)


# def hoodpay_check(cursor, hoodpay_id, donation_id):
#     assert HOODPAY_URL
#     hoodpay_status = httpx.get(
#         HOODPAY_URL.split("/v1/businesses/", 1)[0] + "/v1/public/payments/hosted-page/" + hoodpay_id, headers={"Authorization": f"Bearer {HOODPAY_AUTH}"}, proxy=PAYMENT2_PROXIES, timeout=10.0
#     ).json()["data"]
#     if hoodpay_status["status"] in ["COMPLETED"]:
#         if confirm_membership(cursor, donation_id, "hoodpay_status", hoodpay_status):
#             return (hoodpay_status, True)
#         else:
#             return (hoodpay_status, False)
#     return (hoodpay_status, True)


# Keep in sync.
def make_anon_download_uri(mode_letter, speed_kbps, path, filename, domain, subserver, account_id):
    expiry = int((datetime.datetime.now(tz=datetime.timezone.utc) + datetime.timedelta(hours=2)).timestamp())
    mapped_domain = SECURE_LINK_DOMAIN_MAP.get(domain, domain)
    if (account_id or "") == "":
        account_id = "anon"
    single_quoted_path = urllib.parse.quote(path)
    double_quoted_path = urllib.parse.quote(single_quoted_path)
    secure_str = f"{mapped_domain}/{mode_letter}/{account_id}/{subserver}/{expiry}/{speed_kbps}/{single_quoted_path},{DOWNLOADS_SECRET_KEY}"
    md5 = base64.urlsafe_b64encode(hashlib.md5(secure_str.encode("utf-8")).digest()).decode("utf-8").rstrip("=")
    return f"d4/{mode_letter}/{account_id}/{subserver}/{expiry}/{speed_kbps}/{double_quoted_path}~/{md5}/{filename}"


def get_filepath_raw_from_upload_aac_metadata(upload_aac_metadata):
    if "filepath_raw_base64" in upload_aac_metadata:
        filepath_raw_base64 = upload_aac_metadata["filepath_raw_base64"]
        return base64.b64decode(filepath_raw_base64.encode())
    else:
        return upload_aac_metadata["filepath"].encode()


# From running this on https://z-lib.gs/categories:
# copy(JSON.stringify([...document.querySelectorAll('.subcategories-container')].map(div=>{const cat=div.querySelector('.category-name');return{category:cat.querySelector('a').textContent.trim(),id:cat.dataset.id,subcategories:[...div.querySelectorAll('.subcategory-name')].map(s=>{const link=s.querySelector('a');return{name:link.childNodes[0].textContent.trim(),id:link.getAttribute('href').match(/\/category\/(\d+)\//)?.[1],type:s.dataset.type,count:s.querySelector('.books-count')?.textContent.match(/\d+/)?.[0]}})}}),null,2));
ZLIB_CATEGORIES_JSON = orjson.loads(open(os.path.dirname(os.path.realpath(__file__)) + "/page/zlib_categories.json").read())
ZLIB_CATEGORIES_NAME_BY_ID = {
    **{cat["id"]: cat["category"] for cat in ZLIB_CATEGORIES_JSON},
    **{sub["id"]: f"{cat['category']}/{sub['name']}" for cat in ZLIB_CATEGORIES_JSON for sub in cat["subcategories"]},
}
ZLIB_CATEGORIES_TYPE_BY_ID = {sub["id"]: sub["type"] for cat in ZLIB_CATEGORIES_JSON for sub in cat["subcategories"]}
# If all the subcategories have the same type, assume the parent has that type too.
for category in ZLIB_CATEGORIES_JSON:
    if (len(category["subcategories"]) > 0) and all(subcategory["type"] == category["subcategories"][0]["type"] for subcategory in category["subcategories"]):
        ZLIB_CATEGORIES_TYPE_BY_ID[category["id"]] = category["subcategories"][0]["type"]

DICT_COMMENTS_NO_API_DISCLAIMER = "This page is *not* intended as an API. If you need programmatic access to this JSON, please mirror our code ( https://software.annas-archive.gl/ ) and data ( https://annas-archive.gl/torrents#aa_derived_mirror_metadata ) locally. For more resources, check out https://annas-archive.gl/datasets and https://software.annas-archive.gl/AnnaArchivist/annas-archive/-/tree/main/data-imports"

COMMON_DICT_COMMENTS: CommentsDict = {
    "identifier": ("after", ["Typically ISBN-10 or ISBN-13."]),
    "identifierwodash": ("after", ["Same as 'identifier' but without dashes."]),
    "locator": ("after", ["Original filename or path on the Library Genesis servers."]),
    "stripped_description": ("before", ["Anna's Archive version of the 'descr' or 'description' field, with HTML tags removed or replaced with regular whitespace."]),
    "language_codes": ("before", ["Anna's Archive version of the 'language' field, where we attempted to parse it into BCP 47 tags."]),
    "cover_url_normalized": ("after", ["Anna's Archive version of the 'coverurl' field, where we attempted to turn it into a full URL."]),
    "edition_varia_normalized": ("after", ["Anna's Archive version of the 'series', 'volume', 'edition', 'periodical', and 'year' fields; combining them into a single field for display and search."]),
    "topic_descr": (
        "after",
        [
            "A description of the 'topic' field using the 'topics' database table, which seems to have its roots in the Kolxo3 library that Libgen was originally based on.",
            "https://web.archive.org/web/20250303231041/https://wiki.mhut.org/content:bibliographic_data says that this field will be deprecated in favor of Dewey Decimal.",
        ],
    ),
    "topic": ("after", ["See 'topic_descr' below."]),
    "searchable": ("after", ["This seems to indicate that the book has been OCR'ed."]),
    "generic": ("after", ["If this is set to a different md5, then that version is preferred over this one, and should be shown in search results instead."]),
    "visible": ("after", ["If this is set, the book is in fact *not* visible in Libgen, and this string describes the reason."]),
    "commentary": ("after", ["Comments left by the uploader, an admin, or an automated process."]),
    "toc": ("before", ["Table of contents. May contain HTML."]),
    "ddc": ("after", ["See also https://libgen.li/biblioservice.php?type=ddc"]),
    "udc": ("after", ["See also https://libgen.li/biblioservice.php?type=udc"]),
    "lbc": ("after", ["See also https://libgen.li/biblioservice.php?type=bbc and https://www.isko.org/cyclo/lbc"]),
    "descriptions_mapped": (
        "before",
        [
            "Normalized fields by Anna's Archive, taken from the various `*_add_descr` Libgen.li tables, with comments taken from the `elem_descr` table which contain metadata about these fields, as well as sometimes our own metadata.",
            "The names themselves are taken from `name_en` in the corresponding `elem_descr` entry (lowercased, whitespace removed), with `name_add{1,2,3}_en` to create the compound keys, such as `isbn_isbnnotes`.",
        ],
    ),
    "identifiers_unified": ("before", ["Anna's Archive version of various identity-related fields."]),
    "classifications_unified": ("before", ["Anna's Archive version of various classification-related fields."]),
    "added_date_unified": ("before", ["Anna's Archive notion of when records were added to the source library, or when they were scraped."]),
}

# Hardcoded from the `descr_elems` table.
LGLI_EDITION_TYPE_MAPPING = {
    "b": "book",
    "ch": "book-chapter",
    "bpart": "book-part",
    "bsect": "book-section",
    "bs": "book-series",
    "bset": "book-set",
    "btrack": "book-track",
    "component": "component",
    "dataset": "dataset",
    "diss": "dissertation",
    "j": "journal",
    "a": "journal-article",
    "ji": "journal-issue",
    "jv": "journal-volume",
    "mon": "monograph",
    "oth": "other",
    "peer-review": "peer-review",
    "posted-content": "posted-content",
    "proc": "proceedings",
    "proca": "proceedings-article",
    "ref": "reference-book",
    "refent": "reference-entry",
    "rep": "report",
    "repser": "report-series",
    "s": "standard",
    "fnz": "Fanzine",
    "m": "Magazine issue",
    "col": "Collection",
    "chb": "Chapbook",
    "nonfict": "Nonfiction",
    "omni": "Omnibus",
    "nov": "Novel",
    "ant": "Anthology",
    "c": "Comics issue",
}
LGLI_ISSUE_OTHER_FIELDS = (
    "issue_number_in_year",
    "issue_year_number",
    "issue_number",
    "issue_volume",
    "issue_split",
    "issue_total_number",
    "issue_first_page",
    "issue_last_page",
    "issue_year_end",
    "issue_month_end",
    "issue_day_end",
    "issue_closed",
)
LGLI_STANDARD_INFO_FIELDS = [
    "standardtype",
    "standardtype_standartnumber",
    "standardtype_standartdate",
    "standartnumber",
    "standartstatus",
    "standartstatus_additionalstandartstatus",
]
LGLI_DATE_INFO_FIELDS = [
    "datepublication",
    "dateintroduction",
    "dateactualizationtext",
    "dateregistration",
    "dateactualizationdescr",
    "dateexpiration",
    "datelastedition",
]
# Hardcoded from the `libgenli_elem_descr` table.
LGLI_IDENTIFIERS = {
    "asin": {"label": "ASIN", "url": "https://www.amazon.com/dp/%s", "description": "Amazon Standard Identification Number"},
    "audibleasin": {"label": "Audible-ASIN", "url": "https://www.audible.com/pd/%s", "description": "Audible ASIN"},
    "bl": {"label": "BL", "url": "http://explore.bl.uk/primo_library/libweb/action/dlDisplay.do?vid=BLVU1&amp;docId=BLL01%s", "description": "The British Library"},
    "bleilerearlyyears": {
        "label": "Bleiler Early Years",
        "url": "",
        "description": "Richard Bleiler, Everett F. Bleiler. Science-Fiction: The Early Years. Kent State University Press, 1991, xxiii+998 p.",
    },
    "bleilergernsback": {
        "label": "Bleiler Gernsback",
        "url": "",
        "description": "Everett F. Bleiler, Richard Bleiler. Science-Fiction: The Gernsback Years. Kent State University Press, 1998, xxxii+730pp",
    },
    "bleilersupernatural": {"label": "Bleiler Supernatural", "url": "", "description": "Everett F. Bleiler. The Guide to Supernatural Fiction. Kent State University Press, 1983, xii+723 p."},
    "bn": {"label": "BN", "url": "http://www.barnesandnoble.com/s/%s", "description": "Barnes and Noble"},
    "bnb": {"label": "BNB", "url": "http://search.bl.uk/primo_library/libweb/action/search.do?fn=search&vl(freeText0)=%s", "description": "The British National Bibliography"},
    "bnf": {"label": "BNF", "url": "http://catalogue.bnf.fr/ark:/12148/%s", "description": "Bibliotheque nationale de France"},
    "coollibbookid": {"label": "Coollib", "url": "https://coollib.ru/b/%s", "description": ""},
    "copac": {"label": "COPAC", "url": "http://copac.jisc.ac.uk/id/%s?style=html", "description": "UK/Irish union catalog"},
    "crossrefbookid": {"label": "Crossref", "url": "https://data.crossref.org/depositorreport?pubid=%s", "description": ""},
    "dnb": {"label": "DNB", "url": "http://d-nb.info/%s", "description": "Deutsche Nationalbibliothek"},
    "fantlabeditionid": {"label": "FantLab Edition ID", "url": "https://fantlab.ru/edition%s", "description": "Лаболатория фантастики"},
    "flibustabookid": {"label": "Flibusta", "url": "https://flibusta.is/b/%s", "description": ""},
    "goodreads": {"label": "Goodreads", "url": "http://www.goodreads.com/book/show/%s", "description": "Goodreads social cataloging site", "website": "/datasets/goodreads"},
    "googlebookid": {"label": "Google Books", "url": "https://books.google.com/books?id=%s", "description": "", "website": "/datasets/gbooks"},
    "isfdbpubideditions": {"label": "ISFDB (editions)", "url": "http://www.isfdb.org/cgi-bin/pl.cgi?%s", "description": ""},
    "issn": {"label": "ISSN", "url": "https://urn.issn.org/urn:issn:%s", "description": "International Standard Serial Number"},
    "jnbjpno": {"label": "JNB/JPNO", "url": "https://iss.ndl.go.jp/api/openurl?ndl_jpno=%s&amp;locale=en", "description": "The Japanese National Bibliography"},
    "jstorstableid": {"label": "JSTOR Stable", "url": "https://www.jstor.org/stable/%s", "description": ""},
    "kbr": {"label": "KBR", "url": "https://opac.kbr.be/Library/doc/SYRACUSE/%s/", "description": "De Belgische Bibliografie/La Bibliographie de Belgique"},
    "lccn": {"label": "LCCN", "url": "http://lccn.loc.gov/%s", "description": "Library of Congress Control Number"},
    "librusecbookid": {"label": "Librusec", "url": "https://lib.rus.ec/b/%s", "description": ""},
    "litmirbookid": {"label": "Litmir", "url": "https://www.litmir.me/bd/?b=%s", "description": ""},
    "ltf": {"label": "LTF", "url": "http://www.tercerafundacion.net/biblioteca/ver/libro/%s", "description": "La Tercera Fundaci&#243;n"},
    "maximabookid": {"label": "Maxima", "url": "http://maxima-library.org/mob/b/%s", "description": ""},
    "ndl": {"label": "NDL", "url": "http://id.ndl.go.jp/bib/%s/eng", "description": "National Diet Library"},
    "nilf": {"label": "NILF", "url": "http://nilf.it/%s/", "description": "Numero Identificativo della Letteratura Fantastica / Fantascienza"},
    "nla": {"label": "NLA", "url": "https://nla.gov.au/nla.cat-vn%s", "description": "National Library of Australia"},
    "noosfere": {"label": "NooSFere", "url": "https://www.noosfere.org/livres/niourf.asp?numlivre=%s", "description": "NooSFere"},
    "oclcworldcat": {"label": "OCLC", "url": "https://www.worldcat.org/oclc/%s", "description": "OCLC/WorldCat ID.", "website": "/datasets/oclc"},
    "openlibrary": {"label": "Open Library", "url": "https://openlibrary.org/books/%s", "description": ""},
    "pii": {"label": "PII", "url": "", "description": "Publisher Item Identifier", "website": "https://en.wikipedia.org/wiki/Publisher_Item_Identifier"},
    "pmcid": {"label": "PMC ID", "url": "https://www.ncbi.nlm.nih.gov/pmc/articles/%s/", "description": "PubMed Central ID"},
    "pmid": {"label": "PMID", "url": "https://pubmed.ncbi.nlm.nih.gov/%s/", "description": "PubMed ID"},
    "porbase": {"label": "PORBASE", "url": "http://id.bnportugal.gov.pt/bib/porbase/%s", "description": "Biblioteca Nacional de Portugal"},
    "ppn": {"label": "PPN", "url": "http://picarta.pica.nl/xslt/DB=3.9/XMLPRS=Y/PPN?PPN=%s", "description": "De Nederlandse Bibliografie Pica Productie Nummer"},
    "reginald1": {
        "label": "Reginald-1",
        "url": "",
        "description": "R. Reginald. Science Fiction and Fantasy Literature: A Checklist, 1700-1974, with Contemporary Science Fiction Authors II. Gale Research Co., 1979, 1141p.",
    },
    "reginald3": {
        "label": "Reginald-3",
        "url": "",
        "description": "Robert Reginald. Science Fiction and Fantasy Literature, 1975-1991: A Bibliography of Science Fiction, Fantasy, and Horror Fiction Books and Nonfiction Monographs. Gale Research Inc., 1992, 1512 p.",
    },
    "sfbg": {"label": "SFBG", "url": "http://www.sfbg.us/book/%s", "description": "Catalog of books published in Bulgaria"},
    "sfleihbuch": {"label": "SF-Leihbuch", "url": "http://www.sf-leihbuch.de/index.cfm?bid=%s", "description": "Science Fiction-Leihbuch-Datenbank"},
}
# Hardcoded from the `libgenli_elem_descr` table.
LGLI_CLASSIFICATIONS = {
    "classification": {"label": "Classification", "url": "", "description": ""},
    "classificationokp": {"label": "OKP", "url": "https://classifikators.ru/okp/%s", "description": ""},
    "classificationgostgroup": {"label": "GOST group", "url": "", "description": "", "website": "https://en.wikipedia.org/wiki/GOST"},
    "classificationoks": {"label": "OKS", "url": "", "description": ""},
    "libraryofcongressclassification": {
        "label": "LCC",
        "url": "https://catalog.loc.gov/vwebv/search?searchCode=CALL%2B&searchArg=%s&searchType=1&limitTo=none&fromYear=&toYear=&limitTo=LOCA%3Dall&limitTo=PLAC%3Dall&limitTo=TYPE%3Dall&limitTo=LANG%3Dall&recCount=25",
        "description": "Library of Congress Classification",
        "website": "https://en.wikipedia.org/wiki/Library_of_Congress_Classification",
    },
    "udc": {
        "label": "UDC",
        "url": "https://libgen.li/biblioservice.php?value=%s&type=udc",
        "description": "Universal Decimal Classification",
        "website": "https://en.wikipedia.org/wiki/Universal_Decimal_Classification",
    },
    "ddc": {"label": "DDC", "url": "https://libgen.li/biblioservice.php?value=%s&type=ddc", "description": "Dewey Decimal", "website": "https://en.wikipedia.org/wiki/List_of_Dewey_Decimal_classes"},
    "lbc": {"label": "LBC", "url": "https://libgen.li/biblioservice.php?value=%s&type=bbc", "description": "Library-Bibliographical Classification", "website": "https://www.isko.org/cyclo/lbc"},
}
LGLI_IDENTIFIERS_MAPPING = {
    "oclcworldcat": "oclc",
    "openlibrary": "ol",
    "googlebookid": "gbooks",
}
LGLI_CLASSIFICATIONS_MAPPING = {
    "classification": "class",
    "classificationokp": "okp",
    "classificationgostgroup": "gost",
    "classificationoks": "oks",
    "libraryofcongressclassification": "lcc",
}

LGRS_TO_UNIFIED_IDENTIFIERS_MAPPING: dict[Literal["asin", "googlebookid", "openlibraryid", "doi", "issn"], Literal["asin", "gbooks", "ol", "doi", "issn"]] = {
    "asin": "asin",
    "googlebookid": "gbooks",
    "openlibraryid": "ol",
    "doi": "doi",
    "issn": "issn",
}
LGRS_TO_UNIFIED_CLASSIFICATIONS_MAPPING: dict[Literal["udc", "ddc", "lbc", "lcc"], str] = {
    "udc": "udc",
    "ddc": "ddc",
    "lbc": "lbc",
    "lcc": "lcc",
}
HATHITRUST_TO_UNIFIED_CLASSIFICATIONS_MAPPING = {
    # "An access code that describes whether or not users can view the item. The access code is derived from the rights attribute. Permitted values include: allow - end users can view the item deny - end users cannot view the item Notes: Items with a copyright status of “public domain in the United States” (i.e., only users within the United States can view the item) have the value of “allow”. Items with a copyright status of “in-copyright in the United Status” (i.e., only users outside the United States can view the item) have the value of “allow”. Also see “Rights” and “Access Profile” data elements below."
    "access": "hathi_access",
    # "A code (also referred to as “rights attribute”) that describes the copyright status, license or access. See the full list of codes: https://www.hathitrust.org/the-collection/preservation/rights-database/#attributes"
    "rights": "hathi_rights",
    # "HathiTrust's record number for the associated bibliographic record. HathiTrust record numbers are not permanent and can change over time. URLs to HathiTrust catalog records can be constructed as follows: https://catalog.hathitrust.org/Record/record_number For example: https://catalog.hathitrust.org/Record/001285647"
    "ht_bib_key": "hathi_ht_bib_key",
    # "Code identifying the source of the bibliographic record. Currently, the NUC code of the originating library is used for the code."
    "source": "hathi_source",
    # "Local bibliographic record number used in the catalog of the library that contributed the item."
    "source_bib_num": "hathi_source_bib_num",
    # "This code describes how the “Rights” code was set. See the full list of Reason Codes."
    "rights_reason_code": "hathi_rights_reason_code",
    # "United States federal government document indicator. Permitted values include: 1- the item is a US federal government document 0 - the item is not a US federal government document"
    "us_gov_doc_flag": "hathi_us_gov_doc_flag",
    # "The place of publication for the work. The codes included in this data element were originally provided in bytes 15-17 of the 008 MARC field. See the full list of country codes in the “MARC Code List for Countries.”"
    "pub_place": "hathi_pub_place",
    # "Bibliographic format of the work. Definitions of format values can be found on the Library of Congress website Permitted values include: BK - monographic book SE - serial, continuing resources (e.g., journals, newspapers, periodicals) CF - computer files and electronic resources MP - maps, including atlases and sheet maps MU - music, including sheet music VM - visual material MX - mixed materials"
    "bib_fmt": "hathi_bib_fmt",
    # "An administrative code used to share information between Zephir and HathiTrust repository.*"
    "collection_code": "hathi_collection_code",
    # "The institution that originally contributed the content. Codes used are listed at https://www.hathitrust.org/institution_identifiers.*"
    "content_provider_code": "hathi_content_provider_code",
    # "The institution that took responsibility for accessioning the content into HathiTrust, in cases where the content provider was not a member of HathiTrust. Codes used are listed at https://www.hathitrust.org/institution_identifiers.*"
    "responsible_entity_code": "hathi_responsible_entity_code",
    # "The organization that digitized the content. Codes used are listed at https://www.hathitrust.org/rights_database#Sources.*"
    "digitization_agent_code": "hathi_digitization_agent_code",
    # "Access profiles indicate whether an item has view or download restrictions. They work in combination with the rights codes (included in the hathifiles in data element “rights”) to determine user access. Permitted values include: open - Items with this value do not have any download restrictions. google - Items with this value have some download restrictions. Any user anywhere can download one page at a time. Member-affiliated users can download the full pdf. page - Items with this value can be viewed on the HathiTrust website. Users can download individual pages but cannot download the full pdf, regardless of member affiliation. page+lowres - Users can download the item in a lower resolution with a watermark only."
    "access_profile_code": "hathi_access_profile_code",
}

UNIFIED_IDENTIFIERS = {
    "md5": {"shortenvalue": True, "label": "MD5", "website": "https://en.wikipedia.org/wiki/MD5", "description": ""},
    "header_md5": {
        "shortenvalue": True,
        "label": "Header MD5",
        "website": "https://en.wikipedia.org/wiki/MD5",
        "description": "The MD5 of the first 256KiB. Used by some Chinese file storage systems such as Baidu Netdisk. Also known as 'Slice MD5'.",
    },
    "sha1": {"shortenvalue": True, "label": "SHA-1", "website": "https://en.wikipedia.org/wiki/SHA-1", "description": ""},
    "sha256": {"shortenvalue": True, "label": "SHA-256", "website": "https://en.wikipedia.org/wiki/SHA-2", "description": ""},
    "crc32": {"shortenvalue": True, "label": "SHA-256", "website": "https://en.wikipedia.org/wiki/CRC32", "description": ""},
    "aarecord_id": {"shortenvalue": True, "label": "AA Record ID", "website": "", "description": "Anna’s Archive record ID."},
    "openlib_source_record": {
        "shortenvalue": True,
        "label": "Open Library Source Record",
        "url": "https://openlibrary.org/show-records/%s",
        "description": "The code for a source record that Open Library imported from.",
        "website": "/datasets/ol",
    },
    "link": {"label": "Link", "url": "%s", "description": "Arbitrary external link, optionally suffixed with a description (after ###)."},
    "isbn10": {"label": "ISBN-10", "url": "https://en.wikipedia.org/wiki/Special:BookSources?isbn=%s", "description": "", "website": "https://en.wikipedia.org/wiki/ISBN"},
    "isbn13": {"label": "ISBN-13", "url": "https://en.wikipedia.org/wiki/Special:BookSources?isbn=%s", "description": "", "website": "https://en.wikipedia.org/wiki/ISBN"},
    "isbn_invalid": {"label": "ISBN Invalid", "url": "", "description": "Marked as ISBN value, but has a bad check digit or is otherwise invalid.", "website": "https://en.wikipedia.org/wiki/ISBN"},
    "isbn_cancelled": {"label": "ISBN Cancelled", "url": "", "description": "ISBN value known to be cancelled (as indicated by the source metadata).", "website": "https://en.wikipedia.org/wiki/ISBN"},
    "doi": {"label": "DOI", "url": "https://doi.org/%s", "description": "Digital Object Identifier", "website": "https://en.wikipedia.org/wiki/Digital_object_identifier"},
    "lgrsnf": {
        "label": "Libgen.rs Non-Fiction",
        "url": "https://libgen.is/json.php?fields=*&ids=%s",
        "description": "Repository ID for the non-fiction ('libgen') repository in Libgen.rs. Directly taken from the 'id' field in the 'updated' table. Corresponds to the 'thousands folder' torrents.",
        "website": "/datasets/lgrs",
    },
    "lgrsfic": {
        "label": "Libgen.rs Fiction",
        "url": "https://libgen.is/fiction/",
        "description": "Repository ID for the fiction repository in Libgen.rs. Directly taken from the 'id' field in the 'fiction' table. Corresponds to the 'thousands folder' torrents.",
        "website": "/datasets/lgrs",
    },
    "lgli": {
        "label": "Libgen.li File",
        "url": "https://libgen.li/file.php?id=%s",
        "description": "Global file ID in Libgen.li. Directly taken from the 'f_id' field in the 'files' table.",
        "website": "/datasets/lgli",
    },
    "zlib": {"label": "Z-Library", "url": "https://z-library.sk/", "description": "ID in Z-Library.", "website": "/datasets/zlib"},
    "csbn": {"label": "CSBN", "url": "", "description": "China Standard Book Number, predecessor of ISBN in China", "website": "https://zh.wikipedia.org/zh-cn/%E7%BB%9F%E4%B8%80%E4%B9%A6%E5%8F%B7"},
    "ean13": {"label": "EAN-13", "url": "", "description": "", "website": "https://en.wikipedia.org/wiki/International_Article_Number"},
    "duxiu_ssid": {"label": "DuXiu SSID", "url": "", "description": "", "website": "/datasets/duxiu"},
    "duxiu_dxid": {"label": "DuXiu DXID", "url": "/duxiu_dxid/%s", "description": "Metadata from Zhizhen.", "website": "/datasets/duxiu"},
    "cadal_ssno": {"label": "CADAL SSNO", "url": "https://cadal.edu.cn/cardpage/bookCardPage?ssno=%s", "description": "", "website": "/datasets/duxiu"},
    "cadal_books_search_uuid": {
        "label": "CADAL Books Search UUID",
        "url": "",
        "description": "Record in our CADAL books_search table, which is missing a typical cadal_ssno, so we use this ephemeral identifier instead.",
        "website": "/datasets/duxiu",
    },
    "lgli_libgen_id": {
        "label": "Libgen.li libgen_id",
        "description": "Repository ID for the 'libgen' repository in Libgen.li. Directly taken from the 'libgen_id' field in the 'files' table. Corresponds to the 'thousands folder' torrents.",
        "website": "/datasets/lgli",
    },
    "lgli_fiction_id": {
        "label": "Libgen.li fiction_id",
        "description": "Repository ID for the 'fiction' repository in Libgen.li. Directly taken from the 'fiction_id' field in the 'files' table. Corresponds to the 'thousands folder' torrents.",
        "website": "/datasets/lgli",
    },
    "lgli_fiction_rus_id": {
        "label": "Libgen.li fiction_rus_id",
        "description": "Repository ID for the 'fiction_rus' repository in Libgen.li. Directly taken from the 'fiction_rus_id' field in the 'files' table. Corresponds to the 'thousands folder' torrents.",
        "website": "/datasets/lgli",
    },
    "lgli_comics_id": {
        "label": "Libgen.li comics_id",
        "description": "Repository ID for the 'comics' repository in Libgen.li. Directly taken from the 'comics_id' field in the 'files' table. Corresponds to the 'thousands folder' torrents.",
        "website": "/datasets/lgli",
    },
    "lgli_scimag_id": {
        "label": "Libgen.li scimag_id",
        "description": "Repository ID for the 'scimag' repository in Libgen.li. Directly taken from the 'scimag_id' field in the 'files' table. Corresponds to the 'thousands folder' torrents.",
        "website": "/datasets/lgli",
    },
    "lgli_standarts_id": {
        "label": "Libgen.li standarts_id",
        "description": "Repository ID for the 'standarts' repository in Libgen.li. Directly taken from the 'standarts_id' field in the 'files' table. Corresponds to the 'thousands folder' torrents.",
        "website": "/datasets/lgli",
    },
    "lgli_magz_id": {
        "label": "Libgen.li magz_id",
        "description": "Repository ID for the 'magz' repository in Libgen.li. Directly taken from the 'magz_id' field in the 'files' table. Corresponds to the 'thousands folder' torrents.",
        "website": "/datasets/lgli",
    },
    "filepath": {"label": "Filepath", "description": "Browse collections using their original file paths (particularly 'upload' is interesting)"},
    "server_path": {"label": "Server Path", "description": "Path on Anna’s Archive partner servers."},
    "aacid": {"shortenvalue": True, "label": "AacId", "url": "/db/aac_record/%s.json.html", "website": "/blog/annas-archive-containers.html", "description": "Anna’s Archive Container identifier."},
    "magzdb": {"label": "MagzDB Edition ID", "url": "http://magzdb.org/num/%s", "description": "ID of an individual edition of a magazine in MagzDB.", "website": "/datasets/magzdb"},
    "nexusstc": {
        "shortenvalue": True,
        "label": "Nexus/STC",
        "url": "https://libstc.cc/#/stc/nid:%s",
        "description": "ID of an individual edition of a file in Nexus/STC.",
        "website": "/datasets/nexusstc",
    },
    "ipfs_cid": {"shortenvalue": True, "label": "IPFS CID", "url": "ipfs://%s", "description": "Content Identifier (CID) of the InterPlanetary File System (IPFS).", "website": "https://ipfs.tech/"},
    "manualslib": {"label": "ManualsLib", "url": "https://www.manualslib.com/manual/%s/manual.html", "description": "File ID in ManualsLib", "website": "https://www.manualslib.com/"},
    "iso": {"label": "ISO", "url": "https://iso.org/standard/%s.html", "description": "ISO standard number.", "website": "https://iso.org/"},
    "british_standard": {
        "label": "British Standard",
        "url": "",
        "description": "British Standards (BS) are the standards produced by the BSI Group.",
        "website": "https://en.wikipedia.org/wiki/British_Standards",
    },
    "edsebk": {
        "label": "EBSCOhost eBook Index Accession Number",
        "url": "https://library.macewan.ca/full-record/edsebk/%s",
        "description": "ID in the EBSCOhost eBook Index (edsebk).",
        "website": "/datasets/edsebk",
    },
    "cerlalc": {"label": "Cerlalc ID", "url": "/cerlalc/%s", "description": "Cerlalc ID.", "website": "/datasets/cerlalc"},
    "czech_oo42hcks": {"label": "Czech Metadata ID", "url": "/czech_oo42hcks/%s", "description": "Czech metadata ID.", "website": "/datasets/czech_oo42hcks"},
    "isbngrp": {"label": "ISBN GRP ID", "url": "/isbngrp/%s", "description": "ISBN GRP ID.", "website": "/datasets/isbngrp"},
    "libby": {"label": "Libby ID", "url": "/libby/%s", "description": "Libby ID.", "website": "/datasets/libby"},
    "rgb": {"label": "Russian State Library ID", "url": "/rgb/%s", "description": "Russian State Library ID.", "website": "/datasets/rgb"},
    "trantor": {"label": "Trantor ID", "url": "/trantor/%s", "description": "Trantor ID.", "website": "/datasets/trantor"},
    "hathi": {"label": "HathiTrust ID", "url": "/hathi/%s", "description": "HathiTrust ID, or 'htid' in their metadata files.", "website": "/datasets/hathitrust"},
    "airitibooks": {"label": "Airitibooks ID", "url": "/airitibooks/%s", "description": "Airitibooks ID.", "website": "/datasets/airitibooks"},
    "bloomsbury": {"label": "Bloomsbury ID", "url": "/bloomsbury/%s", "description": "Bloomsbury ID.", "website": "/datasets/bloomsbury"},
    "chinese_architecture": {"label": "Ch_arch ID", "url": "/chinese_architecture/%s", "description": "chinese_architecture metadata ID.", "website": "/datasets/chinese_architecture"},
    "hentai": {"label": "Hentai ID", "url": "/hentai/%s", "description": "Hentai metadata ID.", "website": "/datasets/hentai"},
    "kulturpass": {"label": "Kulturpass ID", "url": "/kulturpass/%s", "description": "Kulturpass ID.", "website": "/datasets/kulturpass"},
    "czech_oo42hcks_filename": {"label": "Czech Metadata Filename", "url": "", "description": "Czech metadata canonical filename.", "website": "/datasets/czech_oo42hcks"},
    "oclc_library": {
        "label": "OCLC Library ID",
        "url": "https://worldcat.org/libraries/%s",
        "description": "OCLC/WorldCat partner library, from which they ingest metadata. Only added for records with less than 10 total holdings.",
        "website": "/datasets/oclc",
    },
    "oclc_library_name": {
        "label": "OCLC Library Name",
        "url": "",
        "description": "OCLC/WorldCat partner library, from which they ingest metadata. Only added for records with less than 10 total holdings.",
        "website": "/datasets/oclc",
    },
    "oclc_library_code": {
        "label": "OCLC Library Code",
        "url": "",
        "description": "OCLC/WorldCat partner library, from which they ingest metadata. Only added for records with less than 10 total holdings.",
        "website": "/datasets/oclc",
    },
    "gbooks_other": {"label": "Google Books 'OTHER' ID", "description": "Google Books 'industryIdentifiers' field with 'OTHER' type.", "website": "/datasets/gbooks"},
    "huawen_library": {"label": "Huawen ID", "url": "/huawen_library/%s", "description": "huawen_library ID.", "website": "/datasets/huawen_library"},
    "ptpress": {"label": "ptpress ID", "url": "/ptpress/%s", "description": "ptpress ID.", "website": "/datasets/ptpress"},
    "sciencereading": {"label": "sciencereading ID", "url": "/sciencereading/%s", "description": "sciencereading ID.", "website": "/datasets/sciencereading"},
    "shukui": {"label": "shukui ID", "url": "/shukui/%s", "description": "shukui ID.", "website": "/datasets/shukui"},
    "sklib": {"label": "sklib ID", "url": "/sklib/%s", "description": "sklib ID.", "website": "/datasets/sklib"},
    "twlibrary": {"label": "twlibrary ID", "url": "/twlibrary/%s", "description": "twlibrary ID.", "website": "/datasets/twlibrary"},
    "wanfang": {"label": "wanfang ID", "url": "/wanfang/%s", "description": "wanfang ID.", "website": "/datasets/wanfang"},
    "zjjd": {"label": "zjjd ID", "url": "/zjjd/%s", "description": "zjjd ID.", "website": "/datasets/zjjd"},
    "motw": {"label": "MotW ID", "url": "/motw/%s", "description": "Memory of the World ID.", "website": "/datasets/motw"},
    "huawen_acc": {"label": "Huawen Acc.", "url": "", "description": "Huawen accession number (登錄號)", "website": "/datasets/huawen_library"},
    "shukui_acc": {
        "label": "Shukui Acc.",
        "url": "https://www.shukui.net/ebook/%s.html",
        "description": "Shukui 'ebook' accession number ('/ebook/', NOT '/book/')",
        "website": "/datasets/huawen_library",
    },
    "twlib_mlid": {"label": "Twlibrary mlid", "url": "", "description": "", "website": "/datasets/twlibrary"},
    "twlib_book_id": {"label": "Twlibrary book_id", "url": "", "description": "", "website": "/datasets/twlibrary"},
    "twlib_index_id": {"label": "Twlibrary index_id", "url": "", "description": "", "website": "/datasets/twlibrary"},
    "isni": {"label": "ISNI", "url": "https://isni.org/isni/%s.html", "description": "International Standard Name Identifier.", "website": "https://isni.org/"},
    "zhizhen_title_id": {"shortenvalue": True, "label": "Zhizhen Title ID", "url": "", "description": "", "website": "/datasets/zhizhen"},
    **{LGLI_IDENTIFIERS_MAPPING.get(key, key): value for key, value in LGLI_IDENTIFIERS.items()},
    # Plus more added below!
}
UNIFIED_CLASSIFICATIONS = {
    "isbn13_prefix": {"label": "ISBN-13 Prefix", "url": "", "description": "ISBN-13 range, associated with a country or agency.", "website": "https://en.wikipedia.org/wiki/ISBN"},
    "lgrsnf_topic": {
        "label": "Libgen.rs Non-Fiction Topic",
        "description": "Libgen’s own classification system of 'topics' for non-fiction books. Obtained from the 'topic' metadata field, using the 'topics' database table, which seems to have its roots in the Kolxo3 library that Libgen was originally based on. https://web.archive.org/web/20250303231041/https://wiki.mhut.org/content:bibliographic_data says that this field will be deprecated in favor of Dewey Decimal.",
        "website": "/datasets/lgrs",
    },
    "torrent": {"label": "Torrent", "url": "/dyn/small_file/torrents/%s", "description": "Bulk torrent for long-term preservation.", "website": "/torrents"},
    "collection": {"label": "Collection", "url": "/datasets/%s", "description": "The collection on Anna’s Archive that provided data for this record.", "website": "/datasets"},
    "ia_collection": {
        "label": "IA Collection",
        "url": "https://archive.org/details/%s",
        "description": "Internet Archive collection which this file is part of.",
        "website": "https://help.archive.org/help/collections-a-basic-guide/",
    },
    "lang": {"label": "Language", "website": "https://en.wikipedia.org/wiki/IETF_language_tag", "description": "IETF language tag."},
    "year": {"label": "Year", "description": "Publication year."},
    "date_duxiu_filegen": {"label": "DuXiu File Generated", "website": "/datasets/duxiu", "description": "Date Anna’s Archive generated the file in the DuXiu collection."},
    "date_duxiu_meta_scrape": {"label": "DuXiu Source Scrape Date", "website": "/datasets/duxiu", "description": "Date Anna’s Archive scraped the DuXiu collection."},
    "date_file_created": {"label": "File Exiftool Created Date", "website": "/datasets/upload", "description": "Date of creation from the file’s own metadata."},
    "date_ia_file_scrape": {"label": "IA File Scraped", "website": "/datasets/ia", "description": "Date Anna’s Archive scraped the file from the Internet Archive."},
    "date_ia_record_scrape": {"label": "IA Record Scraped", "website": "/datasets/ia", "description": "Date Anna’s Archive scraped the record from the Internet Archive."},
    "date_ia_source": {
        "label": "IA 'publicdate' Date",
        "website": "/datasets/ia",
        "description": "The 'publicdate' metadata field on the Internet Archive website, which usually indicates when they published the file, usually shortly after scanning.",
    },
    "date_isbndb_scrape": {"label": "ISBNdb Scrape Date", "website": "/datasets/isbndb", "description": "The date that Anna’s Archive scraped this ISBNdb record."},
    "date_lgli_source": {"label": "Libgen.li Source Date", "website": "/datasets/lgli", "description": "Date Libgen.li published this file."},
    "date_lgrsfic_source": {"label": "Libgen.rs Fiction Date", "website": "/datasets/lgrs", "description": "Date Libgen.rs Fiction published this file."},
    "date_lgrsnf_source": {"label": "Libgen.rs Non-Fiction Date", "website": "/datasets/lgrs", "description": "Date Libgen.rs Non_Fiction published this file."},
    "date_oclc_scrape": {"label": "OCLC Scrape Date", "website": "/datasets/oclc", "description": "The date that Anna’s Archive scraped this OCLC/WorldCat record."},
    "date_ol_source": {
        "label": "OpenLib 'created' Date",
        "website": "/datasets/ol",
        "description": "The 'created' metadata field on the Open Library, indicating when the first version of this record was created.",
    },
    "date_upload_record": {"label": "Upload Collection Record Date", "website": "/datasets/upload", "description": "Date Anna’s Archive indexed this file in our 'upload' collection."},
    "date_upload_file": {"label": "Upload Collection File Date", "website": "/datasets/upload", "description": "Date Anna’s Archive included the file itself in our 'upload' collection."},
    "date_zlib_source": {"label": "Z-Library Source Date", "website": "/datasets/zlib", "description": "Date Z-Library published this file."},
    "magzdb_pub": {"label": "MagzDB Publication ID", "url": "http://magzdb.org/j/%s", "description": "ID of a publication in MagzDB.", "website": "/datasets/magzdb"},
    "date_magzdb_meta_scrape": {"label": "MagzDB Source Scrape Date", "website": "/datasets/magzdb", "description": "Date Anna’s Archive scraped the MagzDB metadata."},
    "magzdb_keyword": {"label": "MagzDB Keyword", "url": "", "description": "Publication keyword in MagzDB (in Russian).", "website": "/datasets/magzdb"},
    "date_nexusstc_source_issued_at": {
        "label": "Nexus/STC Source issued_at Date",
        "website": "/datasets/nexusstc",
        "description": "Date Nexus/STC reports in their issued_at field, which is the “issuing time of the item described by record.”",
    },
    "date_nexusstc_source_update": {"label": "Nexus/STC Source Updated Date", "website": "/datasets/nexusstc", "description": "Date Nexus/STC last updated this record."},
    "nexusstc_tag": {"label": "Nexus/STC Tag", "url": "", "description": "Tag in Nexus/STC.", "website": "/datasets/nexusstc"},
    "orcid": {"label": "ORCID", "url": "https://orcid.org/%s", "description": "Open Researcher and Contributor ID.", "website": "https://orcid.org/"},
    "date_edsebk_meta_scrape": {"label": "EBSCOhost eBook Index Source Scrape Date", "website": "/datasets/edsebk", "description": "Date Anna’s Archive scraped the EBSCOhost metadata."},
    "edsebk_subject": {"label": "EBSCOhost eBook Index Subject", "url": "", "description": "Tag in EBSCOhost eBook Index.", "website": "/datasets/edsebk"},
    "openlib_subject": {"label": "Open Library Subject", "url": "", "description": "Tag in Open Library.", "website": "/datasets/ol"},
    "rgb_subject": {"label": "Russian State Library Subject", "url": "", "description": "Tag in Russian State Library.", "website": "/datasets/rgb"},
    "file_problem": {"label": "File Problem", "url": "", "description": "Problem type indicated by a source library.", "website": ""},
    "better_aarecord_id": {"label": "Better AA Record ID", "shortenvalue": True, "url": "", "description": "Source library has indicated this record to be better.", "website": ""},
    "content_type": {"label": "Content Type", "url": "", "description": "Content type, determined by Anna’s Archive.", "website": ""},
    "date_cerlalc_meta_scrape": {"label": "Cerlalc Source Scrape Date", "website": "/datasets/cerlalc", "description": "Date Anna’s Archive scraped the Cerlalc collection."},
    "date_czech_oo42hcks_meta_scrape": {
        "label": "Czech Metadata Source Scrape Date",
        "website": "/datasets/czech_oo42hcks",
        "description": "Date Anna’s Archive scraped the Czech metadata collection.",
    },
    "date_gbooks_meta_scrape": {"label": "Google Books Source Scrape Date", "website": "/datasets/gbooks", "description": "Date Anna’s Archive scraped the Google Books collection."},
    "date_goodreads_meta_scrape": {"label": "Goodreads Source Scrape Date", "website": "/datasets/goodreads", "description": "Date Anna’s Archive scraped the Goodreads collection."},
    "date_isbngrp_meta_scrape": {"label": "ISBN GRP Source Scrape Date", "website": "/datasets/isbngrp", "description": "Date Anna’s Archive scraped the ISBN GRP collection."},
    "date_libby_meta_scrape": {"label": "Libby Source Scrape Date", "website": "/datasets/libby", "description": "Date Anna’s Archive scraped the Libby collection."},
    "date_rgb_meta_scrape": {"label": "Russian State Library Source Scrape Date", "website": "/datasets/rgb", "description": "Date Anna’s Archive scraped the Russian State Library collection."},
    "date_trantor_meta_scrape": {"label": "Trantor Source Scrape Date", "website": "/datasets/trantor", "description": "Date Anna’s Archive scraped the Trantor collection."},
    "date_hathi_source": {
        "label": "HathiTrust Date of Last Update",
        "website": "/datasets/hathitrust",
        "description": "The 'rights_timestamp' metadata field from HathiTrust, indicating 'Date of last update'.",
    },
    "date_airitibooks_meta_scrape": {"label": "airitibooks Source Scrape Date", "website": "/datasets/airitibooks", "description": "Date Anna’s Archive scraped the airitibooks collection."},
    "date_bloomsbury_meta_scrape": {"label": "bloomsbury Source Scrape Date", "website": "/datasets/bloomsbury", "description": "Date Anna’s Archive scraped the bloomsbury collection."},
    "date_chinese_architecture_meta_scrape": {
        "label": "chinese_architecture Source Scrape Date",
        "website": "/datasets/chinese_architecture",
        "description": "Date Anna’s Archive scraped the chinese_architecture collection.",
    },
    "date_hentai_meta_scrape": {"label": "hentai Source Scrape Date", "website": "/datasets/hentai", "description": "Date Anna’s Archive scraped the hentai collection."},
    "date_kulturpass_meta_scrape": {"label": "kulturpass Source Scrape Date", "website": "/datasets/kulturpass", "description": "Date Anna’s Archive scraped the kulturpass collection."},
    "date_huawen_library_meta_scrape": {
        "label": "huawen_library Source Scrape Date",
        "website": "/datasets/huawen_library",
        "description": "Date Anna’s Archive scraped the huawen_library collection.",
    },
    "date_ptpress_meta_scrape": {"label": "ptpress Source Scrape Date", "website": "/datasets/ptpress", "description": "Date Anna’s Archive scraped the ptpress collection."},
    "date_sciencereading_meta_scrape": {
        "label": "sciencereading Source Scrape Date",
        "website": "/datasets/sciencereading",
        "description": "Date Anna’s Archive scraped the sciencereading collection.",
    },
    "date_shukui_meta_scrape": {"label": "shukui Source Scrape Date", "website": "/datasets/shukui", "description": "Date Anna’s Archive scraped the shukui collection."},
    "date_sklib_meta_scrape": {"label": "sklib Source Scrape Date", "website": "/datasets/sklib", "description": "Date Anna’s Archive scraped the sklib collection."},
    "date_twlibrary_meta_scrape": {"label": "twlibrary Source Scrape Date", "website": "/datasets/twlibrary", "description": "Date Anna’s Archive scraped the twlibrary collection."},
    "date_wanfang_meta_scrape": {"label": "wanfang Source Scrape Date", "website": "/datasets/wanfang", "description": "Date Anna’s Archive scraped the wanfang collection."},
    "date_zjjd_meta_scrape": {"label": "zjjd Source Scrape Date", "website": "/datasets/zjjd", "description": "Date Anna’s Archive scraped the zjjd collection."},
    "date_motw_meta_scrape": {"label": "MotW Source Scrape Date", "website": "/datasets/motw", "description": "Date Anna’s Archive scraped the MotW collection."},
    "date_zhizhen_meta_scrape": {"label": "Zhizhen Source Scrape Date", "website": "/datasets/zhizhen", "description": "Date Anna’s Archive scraped the Zhizhen collection."},
    "oclc_holdings": {
        "label": "OCLC Holdings",
        "url": "",
        "description": "Number of library holdings (for all editions) reported by OCLC/WorldCat metadata. 'many' means 20 or more.",
        "website": "/datasets/oclc",
    },
    "oclc_editions": {
        "label": "OCLC Editions",
        "url": "",
        "description": "Number of editions (unique OCLC IDs) reported by OCLC/WorldCat metadata. 'many' means 20 or more.",
        "website": "/datasets/oclc",
    },
    "oclc_holdings_editions": {
        "label": "OCLC Holdings+Editions (to find rare books)",
        "shortenvalue": True,
        "url": "",
        "description": "<number of oclc_holdings>/<number of oclc_editions>. If both numbers are low (but not zero) this might be a rare book.",
        "website": "/datasets/oclc",
    },
    "oclc_isbns_holdings_editions": {"label": "OCLC ISBNs+Holdings+Editions (to find rare books)", "shortenvalue": True, "url": "", "description": "", "website": "/datasets/oclc"},
    "oclc_holdings_editions_library": {"label": "OCLC Holdings+Editions+LibraryID (to find rare books)", "shortenvalue": True, "url": "", "description": "", "website": "/datasets/oclc"},
    "oclc_isbns_holdings_editions_library": {"label": "OCLC ISBNs+Holdings+Editions+LibraryID (to find rare books)", "shortenvalue": True, "url": "", "description": "", "website": "/datasets/oclc"},
    "oclc_holdings_from_libids": {"label": "OCLC Holdings (from library_ids)", "shortenvalue": True, "url": "", "description": "", "website": "/datasets/oclc"},
    "oclc_holdings_from_shsae": {"label": "OCLC Holdings (from search_holdings_summary_all_editions)", "shortenvalue": True, "url": "", "description": "", "website": "/datasets/oclc"},
    "oclc_holdings_from_shaer": {"label": "OCLC Holdings (from search_holdings_all_editions_response)", "shortenvalue": True, "url": "", "description": "", "website": "/datasets/oclc"},
    "oclc_editions_from_shsae": {"label": "OCLC Editions (from search_holdings_summary_all_editions)", "shortenvalue": True, "url": "", "description": "", "website": "/datasets/oclc"},
    "oclc_editions_from_shaer": {"label": "OCLC Editions (from search_holdings_all_editions_response)", "shortenvalue": True, "url": "", "description": "", "website": "/datasets/oclc"},
    "oclc_from_filename": {"label": "OCLC 'From Filename'", "shortenvalue": True, "url": "", "description": "", "website": "/datasets/oclc"},
    "zlib_category_id": {"label": "Zlib Category ID", "url": "https://z-library.sk/category/%s", "description": "Category ID on the Z-Library website.", "website": "https://z-lib.gs/categories"},
    "zlib_category_name": {"label": "Zlib Category Name", "url": "", "description": "Name for the zlib_category_id (category ID on the Z-Library website).", "website": "https://z-lib.gs/categories"},
    "hathi_access": {"label": "HathiTrust 'access'", "website": "/datasets/hathi", "description": "The 'access' field from the Hathifile."},
    "hathi_rights": {"label": "HathiTrust 'rights'", "website": "/datasets/hathi", "description": "The 'rights' field from the Hathifile."},
    "hathi_ht_bib_key": {
        "label": "HathiTrust 'ht_bib_key'",
        "website": "/datasets/hathi",
        "description": "The 'ht_bib_key' field from the Hathifile.",
        "url": "https://catalog.hathitrust.org/Record/%s",
    },
    "hathi_source": {"label": "HathiTrust 'source'", "website": "/datasets/hathi", "description": "The 'source' field from the Hathifile."},
    "hathi_source_bib_num": {"label": "HathiTrust 'source_bib_num'", "website": "/datasets/hathi", "description": "The 'source_bib_num' field from the Hathifile."},
    "hathi_rights_reason_code": {"label": "HathiTrust 'rights_reason_code'", "website": "/datasets/hathi", "description": "The 'rights_reason_code' field from the Hathifile."},
    "hathi_us_gov_doc_flag": {"label": "HathiTrust 'us_gov_doc_flag'", "website": "/datasets/hathi", "description": "The 'us_gov_doc_flag' field from the Hathifile."},
    "hathi_pub_place": {"label": "HathiTrust 'pub_place'", "website": "/datasets/hathi", "description": "The 'pub_place' field from the Hathifile."},
    "hathi_bib_fmt": {"label": "HathiTrust 'bib_fmt'", "website": "/datasets/hathi", "description": "The 'bib_fmt' field from the Hathifile."},
    "hathi_collection_code": {"label": "HathiTrust 'collection_code'", "website": "/datasets/hathi", "description": "The 'collection_code' field from the Hathifile."},
    "hathi_content_provider_code": {"label": "HathiTrust 'content_provider_code'", "website": "/datasets/hathi", "description": "The 'content_provider_code' field from the Hathifile."},
    "hathi_responsible_entity_code": {"label": "HathiTrust 'responsible_entity_code'", "website": "/datasets/hathi", "description": "The 'responsible_entity_code' field from the Hathifile."},
    "hathi_digitization_agent_code": {"label": "HathiTrust 'digitization_agent_code'", "website": "/datasets/hathi", "description": "The 'digitization_agent_code' field from the Hathifile."},
    "hathi_access_profile_code": {"label": "HathiTrust 'access_profile_code'", "website": "/datasets/hathi", "description": "The 'access_profile_code' field from the Hathifile."},
    "filesize_bytes": {"label": "Filesize", "description": "Filesize in bytes."},
    "huawen_category": {"label": "Huawen Category", "website": "/datasets/huawen_library", "description": ""},
    "ptpress_author_id": {"label": "Ptpress Author ID", "website": "/datasets/ptpress", "description": ""},
    "clc": {"label": "CLC", "url": "", "description": "Chinese Library Classification.", "website": "https://en.wikipedia.org/wiki/Chinese_Library_Classification"},
    "sciencereading_category": {"label": "ScienceReading Category", "website": "/datasets/sciencereading", "description": ""},
    "sklib_keyword": {"label": "Sklib Keyword", "website": "/datasets/sklib", "description": ""},
    "twlib_class": {"label": "Twlibrary Classification", "website": "/datasets/twlibrary", "description": ""},
    "cadal_hj_collection": {"label": "CADAL HJ 合集", "url": "", "description": "CADAL “hj*” collection (lit: “heji” 合集, “collection”)", "website": "/datasets/duxiu"},
    "cadal_journal_collection": {"label": "CADAL Journal Collection", "url": "", "description": "CADAL Journal collection ID", "website": "/datasets/duxiu"},
    "cadal_book_collection": {"label": "CADAL Book Collection", "url": "", "description": "CADAL Book collection ID", "website": "/datasets/duxiu"},
    "zhizhen_class": {"label": "zhizhen_class", "website": "/datasets/zhizhen", "description": ""},
    "zhizhen_proc_class_id": {"label": "zhizhen_proc_class_id", "website": "/datasets/zhizhen", "description": ""},
    "zhizhen_proc_source_name_id": {"label": "zhizhen_proc_source_name_id", "website": "/datasets/zhizhen", "description": ""},
    "zhizhen_undergrad_class": {"label": "zhizhen_undergrad_class", "website": "/datasets/zhizhen", "description": ""},
    "zhizhen_grad_class": {"label": "zhizhen_grad_class", "website": "/datasets/zhizhen", "description": ""},
    "zhizhen_keywords": {"label": "zhizhen_keywords", "website": "/datasets/zhizhen", "description": ""},
    "zhizhen_forlang_keywords": {"label": "zhizhen_forlang_keywords", "website": "/datasets/zhizhen", "description": ""},
    "zhizhen_country_province_code": {"label": "zhizhen_country_province_code", "website": "/datasets/zhizhen", "description": ""},
    "zhizhen_subject_terms": {"label": "zhizhen_subject_terms", "website": "/datasets/zhizhen", "description": ""},
    "zhizhen_chin_lib_class": {"label": "zhizhen_chin_lib_class", "website": "/datasets/zhizhen", "description": ""},
    "zhizhen_major_indexing": {"label": "zhizhen_major_indexing", "website": "/datasets/zhizhen", "description": ""},
    "zhizhen_basic_category_no": {"label": "zhizhen_basic_category_no", "website": "/datasets/zhizhen", "description": ""},
    **{LGLI_CLASSIFICATIONS_MAPPING.get(key, key): value for key, value in LGLI_CLASSIFICATIONS.items()},
    # Plus more added below!
}

OPENLIB_TO_UNIFIED_IDENTIFIERS_MAPPING = {
    "abebooks,de": "abebooks.de",
    "amazon": "asin",
    "amazon.ca_asin": "asin",
    "amazon.co.jp": "asin",
    "amazon.co.jp_asin": "asin",
    "amazon.co.uk_asin": "asin",
    "amazon.de_asin": "asin",
    "amazon.it_asin": "asin",
    "bibliothèque_nationale_de_france_(bnf)": "bibliothèque_nationale_de_france",
    "british_library": "bl",
    "british_national_bibliography": "bnb",
    "depósito_legal_n.a.": "depósito_legal",
    "gallica_(bnf)": "bibliothèque_nationale_de_france",
    "google": "gbooks",
    "harvard_university_library": "harvard",
    "isbn_10": "isbn10",
    "isbn_13": "isbn13",
    "isfdb": "isfdbpubideditions",
    "lccn_permalink": "lccn",
    "lccn_permalink:": "lccn",
    "library_of_congress": "lccn",
    "library_of_congress_catalog_no.": "lccn",
    "library_of_congress_catalogue_number": "lccn",
    "national_diet_library,_japan": "ndl",
    "oclc_numbers": "oclc",
    "national_library_of_australia": "nla",
    "smashwords.com": "smashwords_book_download",
    "deutsche_nationalbibliothek_(urn:nbn)": "dnb",
    **{key: key for key in UNIFIED_IDENTIFIERS.keys()},
    # Plus more added below!
}
OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING = {
    "dewey_decimal_class": "ddc",
    "dewey_number": "ddc",
    "lc_classifications": "lcc",
    "library_bibliographical_classification": "lbc",
    "udc": "udc",
    "library_of_congress_classification_(lcc)": "lcc",
    "dewey_decimal_classification_(ddc)": "ddc",
    **{key: key for key in UNIFIED_CLASSIFICATIONS.keys()},
    # Plus more added below!
}
# Hardcoded labels for OL. The "label" fields in ol_edition.json become "description" instead.
OPENLIB_LABELS = {
    "abaa": "ABAA",
    "abebooks.de": "Abebooks",
    "abwa_bibliographic_number": "ABWA",
    "alibris_id": "Alibris",
    "bayerische_staatsbibliothek": "BSB-ID",
    "bcid": "BCID",
    "better_world_books": "BWB",
    "bhl": "BHL",
    "bibliothèque_nationale_de_france": "BnF",
    "bibsys": "Bibsys",
    "bodleian,_oxford_university": "Bodleian",
    "bookbrainz": "BookBrainz",
    "booklocker.com": "BookLocker",
    "bookmooch": "Book Mooch",
    "booksforyou": "Books For You",
    "bookwire": "BookWire",
    "boston_public_library": "BPL",
    "canadian_national_library_archive": "CNLA",
    "choosebooks": "Choosebooks",
    "cornell_university_library": "Cornell",
    "cornell_university_online_library": "Cornell",
    "dc_books": "DC",
    "depósito_legal": "Depósito Legal",
    "digital_library_pomerania": "Pomerania",
    "discovereads": "Discovereads",
    "dominican_institute_for_oriental_studies_library": "Al Kindi",
    "etsc": "ETSC",
    "fennica": "Fennica",
    "finnish_public_libraries_classification_system": "FPL",
    "folio": "Folio",
    "freebase": "Freebase",
    "goethe_university_library,_frankfurt": "Goethe",
    "goodreads": "Goodreads",
    "grand_comics_database": "Grand Comics DB",
    "harvard": "Harvard",
    "hathi_trust": "Hathi",
    "identificativo_sbn": "SBN",
    "ilmiolibro": "Ilmiolibro",
    "inducks": "INDUCKS",
    "infosoup": "Infosoup",
    "istc": "ISTC",
    "lccn": "LCCN",
    "learnawesome": "LearnAwesome",
    "library_and_archives_canada_cataloguing_in_publication": "CIP",
    "librarything": "Library Thing",
    "libris": "Libris",
    "librivox": "LibriVox",
    "lulu": "Lulu",
    "magcloud": "Magcloud",
    "musicbrainz": "MusicBrainz",
    "nbuv": "NBUV",
    "nla": "NLA",
    "nur": "NUR",
    "ocaid": "IA",
    "open_alex": "OpenAlex",
    "open_textbook_library": "OTL",
    "openstax": "OpenStax",
    "overdrive": "OverDrive",
    "paperback_swap": "Paperback Swap",
    "project_gutenberg": "Gutenberg",
    "publishamerica": "PublishAmerica",
    "rvk": "RVK",
    "sab": "SAB",
    "scribd": "Scribd",
    "shelfari": "Shelfari",
    "siso": "SISO",
    "smashwords_book_download": "Smashwords",
    "standard_ebooks": "Standard Ebooks",
    "storygraph": "Storygraph",
    "ulrls": "ULRLS",
    "ulrls_classmark": "ULRLS Classmark",
    "w._w._norton": "W.W.Norton",
    "wikidata": "Wikidata",
    "wikisource": "Wikisource",
    "yakaboo": "Yakaboo",
    "zdb-id": "ZDB-ID",
    "kindle.com": "Kindle.com",
    "apple_ibook_store": "Apple iBook Store",
    "create_space": "CreateSpace",
    "flipkart": "Flipkart",
}
# Retrieved from https://openlibrary.org/config/edition.json on 2023-07-02
ol_edition_json = orjson.loads(open(os.path.dirname(os.path.realpath(__file__)) + "/page/ol_edition.json").read())
for identifier in ol_edition_json["identifiers"]:
    if "url" in identifier:
        identifier["url"] = identifier["url"].replace("@@@", "%s")
    unified_name = identifier["name"]
    if unified_name in OPENLIB_TO_UNIFIED_IDENTIFIERS_MAPPING:
        unified_name = OPENLIB_TO_UNIFIED_IDENTIFIERS_MAPPING[unified_name]
        if unified_name not in UNIFIED_IDENTIFIERS:
            raise Exception(f"unified_name '{unified_name}' should be in UNIFIED_IDENTIFIERS")
    else:
        OPENLIB_TO_UNIFIED_IDENTIFIERS_MAPPING[unified_name] = unified_name
        if unified_name not in UNIFIED_IDENTIFIERS:
            # If unified name is not in OPENLIB_TO_UNIFIED_*_MAPPING, then it *has* to be in OPENLIB_LABELS.
            label = OPENLIB_LABELS[unified_name]
            description = ""
            if identifier.get("description", "") != label:
                description = identifier.get("description", "")
            UNIFIED_IDENTIFIERS[unified_name] = {**identifier, "label": label, "description": description}
for classification in ol_edition_json["classifications"]:
    if "website" in classification:
        classification["website"] = classification["website"].split(" ")[0]  # Sometimes there's a suffix in text..
    unified_name = classification["name"]
    if unified_name in OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING:
        unified_name = OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING[unified_name]
        if unified_name not in UNIFIED_CLASSIFICATIONS:
            raise Exception(f"unified_name '{unified_name}' should be in UNIFIED_CLASSIFICATIONS")
    else:
        OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING[unified_name] = unified_name
        if unified_name not in UNIFIED_CLASSIFICATIONS:
            # If unified name is not in OPENLIB_TO_UNIFIED_*_MAPPING, then it *has* to be in OPENLIB_LABELS.
            label = OPENLIB_LABELS[unified_name]
            description = ""
            if classification.get("description", "") != label:
                description = classification.get("description", "")
            UNIFIED_CLASSIFICATIONS[unified_name] = {**classification, "label": label, "description": description}


def init_identifiers_and_classification_unified(output_dict):
    if "identifiers_unified" not in output_dict:
        output_dict["identifiers_unified"] = {}
    if "classifications_unified" not in output_dict:
        output_dict["classifications_unified"] = {}


DONT_STRIP_LEADING_ZEROS = ["isbn10", "isbn13", "md5", "header_md5", "sha1", "sha256", "crc32", "isbn13_prefix"]


def add_identifier_unified(output_dict, name, value):
    if value is None:
        print(f"Warning: 'None' found for add_identifier_unified {name}.. {traceback.format_exc()}")
        return
    name = name.strip()
    value = str(value).strip()
    if name == "lccn":
        if "http://lccn.loc.gov/" in value:
            value = value.replace("http://lccn.loc.gov/", "")  # for lccn_permalink
            value = value.split("/")[0]
        elif "lccn-" in value:
            value = value.replace("lccn-", "").strip()
    if len(value) == 0:
        return
    unified_name = OPENLIB_TO_UNIFIED_IDENTIFIERS_MAPPING.get(name, name)
    if unified_name in UNIFIED_IDENTIFIERS:
        if unified_name not in output_dict["identifiers_unified"]:
            output_dict["identifiers_unified"][unified_name] = []
        if value not in output_dict["identifiers_unified"][unified_name]:
            output_dict["identifiers_unified"][unified_name].append(value)
    else:
        print(f"Warning: Unknown identifier in add_identifier_unified: {name}")
    if value.startswith("0") and name not in DONT_STRIP_LEADING_ZEROS:
        add_identifier_unified(output_dict, name, value.lstrip("0"))


def add_classification_unified(output_dict, name, value):
    if value is None:
        print(f"Warning: 'None' found for add_classification_unified {name}")
        return
    name = name.strip()
    value = str(value).strip()
    if len(value) == 0:
        return
    unified_name = OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING.get(name, name)
    if unified_name in UNIFIED_CLASSIFICATIONS:
        if unified_name not in output_dict["classifications_unified"]:
            output_dict["classifications_unified"][unified_name] = []
        if value not in output_dict["classifications_unified"][unified_name]:
            output_dict["classifications_unified"][unified_name].append(value)
    else:
        print(f"Warning: Unknown classification in add_classification_unified: {name}")
    if value.startswith("0") and name not in DONT_STRIP_LEADING_ZEROS:
        add_classification_unified(output_dict, name, value.lstrip("0"))


def normalize_isbn(string):
    canonical_isbn13 = isbnlib.get_canonical_isbn(string, output="isbn13")
    try:
        # Consider isbns in "reserved" regions as valid. The get_canonical_isbn above checks for valid check digit already.
        # if len(canonical_isbn13) != 13 or len(isbnlib.info(canonical_isbn13)) == 0:
        if len(canonical_isbn13) != 13:
            return ""
    except Exception:
        return ""
    return canonical_isbn13


def add_isbns_unified(output_dict, potential_isbns: list[str]):
    if len(potential_isbns) == 0:
        return
    isbn10s = set()
    isbn13s = set()
    csbns = set()
    isbns_invalid = set()
    for potential_isbn in potential_isbns:
        potential_isbn = potential_isbn.replace("-", "").replace(" ", "").strip()
        if "·" in potential_isbn:
            csbns.add(potential_isbn)
        else:
            isbn13 = normalize_isbn(potential_isbn)
            if isbn13 != "":
                isbn13s.add(isbn13)
                isbn10 = isbnlib.to_isbn10(isbn13)
                if isbnlib.is_isbn10(isbn10 or ""):
                    isbn10s.add(isbn10)
            else:
                isbns_invalid.add(potential_isbn)
    for isbn10 in isbn10s:
        add_identifier_unified(output_dict, "isbn10", isbn10)
    for isbn13 in isbn13s:
        add_identifier_unified(output_dict, "isbn13", isbn13)
    for isbn_invalid in isbns_invalid:
        add_identifier_unified(output_dict, "isbn_invalid", isbn_invalid)
    for csbn in csbns:
        add_identifier_unified(output_dict, "csbn", csbn)


def add_issn_unified(output_dict, issn):
    add_identifier_unified(output_dict, "issn", issn.replace("-", "").strip())


def add_orcid_unified(output_dict, orcid):
    add_classification_unified(output_dict, "orcid", orcid.replace("-", "").strip())


def merge_unified_fields(list_of_fields_unified):
    merged_sets = {}
    for fields_unified in list_of_fields_unified:
        for unified_name, values in fields_unified.items():
            if unified_name not in merged_sets:
                merged_sets[unified_name] = set()
            for value in values:
                merged_sets[unified_name].add(value)
    return {unified_name: list(merged_set) for unified_name, merged_set in merged_sets.items()}


def merge_unified_fields_with_provenance(provenance_info_and_list_of_fields_unified):
    merged_sets = {}
    provenance_by_code_tuple = {}
    for provenance_info, fields_unified in provenance_info_and_list_of_fields_unified:
        for unified_name, values in fields_unified.items():
            if unified_name not in merged_sets:
                merged_sets[unified_name] = set()
            for value in values:
                merged_sets[unified_name].add(value)
                if (unified_name, value) not in provenance_by_code_tuple:
                    provenance_by_code_tuple[(unified_name, value)] = []
                provenance_by_code_tuple[(unified_name, value)].append(provenance_info)
    return ({unified_name: list(merged_set) for unified_name, merged_set in merged_sets.items()}, provenance_by_code_tuple)


def get_transitive_codes(unified_codes, source_type):
    if source_type == "aac_isbngrp":
        ret = {}
        if "aacid" in unified_codes:
            ret["aacid"] = unified_codes["aacid"]
        if "isbngrp" in unified_codes:
            ret["isbngrp"] = unified_codes["isbngrp"]
        return ret
    return unified_codes


CODES_HIGHLIGHT = ["isbn13", "isbn10", "csbn", "doi", "issn", "duxiu_ssid", "cadal_ssno", "oclc"]


def make_code_for_display(code_from_additional):
    return {
        "key": code_from_additional["key"],
        "value": code_from_additional["value"],
        "masked_isbn": isbnlib.mask(code_from_additional["value"])
        if (code_from_additional["key"] in ["isbn10", "isbn13"]) and (isbnlib.is_isbn10(code_from_additional["value"]) or isbnlib.is_isbn13(code_from_additional["value"]))
        else "",
        "info": UNIFIED_IDENTIFIERS.get(code_from_additional["key"]) or UNIFIED_CLASSIFICATIONS.get(code_from_additional["key"]) or {},
        "highlight": (),
    }


def get_isbnlike(text):
    matches = set()
    # Special regex that works on filenames as well.
    for match in re.findall(r"(?:ISBN|isbn)[ _-]*([-_0-9X]{10,19})", text):
        for potential_isbn in isbnlib.get_isbnlike(match):
            if isbnlib.is_isbn13(potential_isbn) or isbnlib.is_isbn10(potential_isbn):
                matches.add(potential_isbn)
    for potential_isbn in isbnlib.get_isbnlike(text):
        # Only extract ISBN-13 when using regular matching, ISBN-10 yields too many false positives.
        if isbnlib.is_isbn13(potential_isbn):
            matches.add(potential_isbn)
    return list(matches)


SEARCH_INDEX_SHORT_LONG_MAPPING = {
    "": "aarecords",
    "journals": "aarecords_journals",
    "digital_lending": "aarecords_digital_lending",
    "meta": "aarecords_metadata",
}


# Keep in sync.
def get_aarecord_id_prefix_is_metadata(id_prefix):
    return id_prefix in [
        "isbndb",
        "ol",
        "oclc",
        "duxiu_ssid",
        "cadal_ssno",
        "cadal_books_search_uuid",
        "magzdb",
        "nexusstc",
        "edsebk",
        "cerlalc",
        "czech_oo42hcks",
        "gbooks",
        "goodreads",
        "isbngrp",
        "libby",
        "rgb",
        "trantor",
        "hathi",
        "airitibooks",
        "bloomsbury",
        "chinese_architecture",
        "hentai",
        "kulturpass",
        "huawen_library",
        "ptpress",
        "sciencereading",
        "shukui",
        "sklib",
        "twlibrary",
        "wanfang",
        "zjjd",
        "oclc_library",
        "motw",
        "duxiu_dxid",
        # Update isbn-visualization/scripts/process-all.sh and isbn-visualization/src/config.ts!
        # Keep in sync.
    ]


# Keep in sync.
def get_aarecord_search_indexes_for_id_prefix(id_prefix):
    if get_aarecord_id_prefix_is_metadata(id_prefix):
        return ["aarecords_metadata"]
    elif id_prefix == "ia":
        return ["aarecords_digital_lending"]
    elif id_prefix in ["md5", "doi", "nexusstc_download"]:
        return ["aarecords", "aarecords_journals"]
    else:
        raise Exception(f"Unknown aarecord_id prefix: {id_prefix}")


# Keep in sync.
def get_aarecord_search_index(id_prefix, content_type):
    if get_aarecord_id_prefix_is_metadata(id_prefix):
        return "aarecords_metadata"
    elif id_prefix == "ia":
        return "aarecords_digital_lending"
    elif id_prefix in ["md5", "doi", "nexusstc_download"]:
        if content_type == "journal_article":
            return "aarecords_journals"
        else:
            return "aarecords"
    else:
        raise Exception(f"Unknown aarecord_id prefix: {id_prefix}")


# Keep in sync.
SEARCH_INDEX_TO_ES_MAPPING = {
    "aarecords": es,
    "aarecords_journals": es_aux,
    "aarecords_digital_lending": es_aux,
    "aarecords_metadata": es_aux,
}
# Keep in sync.
MAIN_SEARCH_INDEXES = ["aarecords", "aarecords_journals"]
# Keep in sync.
SEARCH_INDEXES_FOR_KNOWN_MIRRORS = ["aarecords", "aarecords_journals"]

# TODO: Look into https://discuss.elastic.co/t/score-and-relevance-across-the-shards/5371
# Keep in sync.
ES_VIRTUAL_SHARDS_NUM = 12


# Keep in sync.
def virtshard_for_hashed_aarecord_id(hashed_aarecord_id):
    return int.from_bytes(hashed_aarecord_id, byteorder="big", signed=False) % ES_VIRTUAL_SHARDS_NUM


# Keep in sync.
def virtshard_for_aarecord_id(aarecord_id):
    return virtshard_for_hashed_aarecord_id(hashlib.md5(aarecord_id.encode()).digest())


# Keep in sync.
def all_virtshards_for_index(index_name):
    return [f"{index_name}__{virtshard}" for virtshard in range(0, ES_VIRTUAL_SHARDS_NUM)]


def search_query_aggs():
    return {
        "search_content_type": {"terms": {"field": "search_only_fields.search_content_type", "size": 100}},
        "search_extension": {"terms": {"field": "search_only_fields.search_extension", "size": 100}},
        "search_access_types": {"terms": {"field": "search_only_fields.search_access_types", "size": 100}},
        "search_record_sources": {"terms": {"field": "search_only_fields.search_record_sources", "size": 100}},
        "search_most_likely_language_code": {"terms": {"field": "search_only_fields.search_most_likely_language_code", "size": 100}},
    }


def print_and_get_secure_error_md5_str(error_string):
    error_md5 = hashlib.md5(error_string.encode()).hexdigest()
    print(f"Error {error_md5=}:\n{error_string}")
    return error_md5


def print_and_get_secure_error_md5(err, omit_traceback=False):
    error_string = repr(err)
    if not omit_traceback:
        error_string += f" ///// {traceback.format_exc()}"
    return print_and_get_secure_error_md5_str(error_string)


# This often leads to garbled text! Make sure to only add this secondarily.
def attempt_fix_chinese_uninterrupted_text(text):
    try:
        new_text = text.encode().decode("gbk")
    except Exception:
        return text
    if new_text != text:
        return new_text + " (as-gbk-encoding)"
    else:
        return text


FILEPATH_PREFIXES_TO_HOW_USEFUL_AS_CODES = {
    "zlib": 0,  # Z-lib is ingesting everything, so rank it lower than everything else
    "zlibzh": 0,
    "ia": 1,
    "hathi": 1,
    "huawen_library": 1,
    "ptpress": 1,
    "duxiu_dxid": 1,
    "scihub": 2,  # has DOI
    "zjjd": 2,  # has ISBN
    "wanfang": 2,  # has name
    "duxiu": 3,
    "lgli": 3,
    "lgrsfic": 3,
    "lgrsnf": 3,
    "nexusstc": 3,
    "trantor": 4,
    "chinese_architecture": 4,
    "twlibrary": 4,  # Same quality as upload, but upload can lead people to discover other collections.
    "motw": 4,  # Same quality as upload, but upload can lead people to discover other collections.
    "upload": 5,
    "hentai": 6,  # Supersedes the upload path, even though it's not that good. Doesn't conflict with other ones.
    "magzdb": 6,
}


def prefix_filepath(prefix, filepath):
    if prefix not in FILEPATH_PREFIXES_TO_HOW_USEFUL_AS_CODES:
        raise Exception(f"prefix_filepath: {prefix=} not in {FILEPATH_PREFIXES_TO_HOW_USEFUL_AS_CODES=}")
    filepath = filepath.strip()
    if filepath == "":
        return ""
    elif filepath.startswith("\\"):
        return f"{prefix}/{filepath[1:]}"
    elif filepath.startswith("/"):
        return f"{prefix}{filepath}"
    else:
        return f"{prefix}/{filepath}"


# TODO: translate?
def marc_country_code_to_english(marc_country_code):
    marc_country_code = marc_country_code.strip()
    return MARC_COUNTRY_CODES.get(marc_country_code) or MARC_DEPRECATED_COUNTRY_CODES.get(marc_country_code) or marc_country_code


# From https://www.loc.gov/marc/countries/countries_code.html
MARC_COUNTRY_CODES = {
    "aa": "Albania",
    "abc": "Alberta",
    "aca": "Australian Capital Territory",
    "ae": "Algeria",
    "af": "Afghanistan",
    "ag": "Argentina",
    "ai": "Armenia",
    "aj": "Azerbaijan",
    "aku": "Alaska",
    "alu": "Alabama",
    "am": "Anguilla",
    "an": "Andorra",
    "ao": "Angola",
    "aq": "Antigua and Barbuda",
    "aru": "Arkansas",
    "as": "American Samoa",
    "at": "Australia",
    "au": "Austria",
    "aw": "Aruba",
    "ay": "Antarctica",
    "azu": "Arizona",
    "ba": "Bahrain",
    "bb": "Barbados",
    "bcc": "British Columbia",
    "bd": "Burundi",
    "be": "Belgium",
    "bf": "Bahamas",
    "bg": "Bangladesh",
    "bh": "Belize",
    "bi": "British Indian Ocean Territory",
    "bl": "Brazil",
    "bm": "Bermuda Islands",
    "bn": "Bosnia and Herzegovina",
    "bo": "Bolivia",
    "bp": "Solomon Islands",
    "br": "Burma",
    "bs": "Botswana",
    "bt": "Bhutan",
    "bu": "Bulgaria",
    "bv": "Bouvet Island",
    "bw": "Belarus",
    "bx": "Brunei",
    "ca": "Caribbean Netherlands",
    "cau": "California",
    "cb": "Cambodia",
    "cc": "China",
    "cd": "Chad",
    "ce": "Sri Lanka",
    "cf": "Congo (Brazzaville)",
    "cg": "Democratic Republic of the Congo",
    "ch": "China (Republic : 1949- )",
    "ci": "Croatia",
    "cj": "Cayman Islands",
    "ck": "Colombia",
    "cl": "Chile",
    "cm": "Cameroon",
    "co": "Curaçao",
    "cou": "Colorado",
    "cq": "Comoros",
    "cr": "Costa Rica",
    "ctu": "Connecticut",
    "cu": "Cuba",
    "cv": "Cabo Verde",
    "cw": "Cook Islands",
    "cx": "Central African Republic",
    "cy": "Cyprus",
    "dcu": "District of Columbia",
    "deu": "Delaware",
    "dk": "Denmark",
    "dm": "Benin",
    "dq": "Dominica",
    "dr": "Dominican Republic",
    "ea": "Eritrea",
    "ec": "Ecuador",
    "eg": "Equatorial Guinea",
    "em": "Timor-Leste",
    "enk": "England",
    "er": "Estonia",
    "es": "El Salvador",
    "et": "Ethiopia",
    "fa": "Faroe Islands",
    "fg": "French Guiana",
    "fi": "Finland",
    "fj": "Fiji",
    "fk": "Falkland Islands",
    "flu": "Florida",
    "fm": "Micronesia",
    "fp": "French Polynesia",
    "fr": "France",
    "fs": "Terres australes et antarctiques françaises",
    "ft": "Djibouti",
    "gau": "Georgia",
    "gb": "Kiribati",
    "gd": "Grenada",
    "gg": "Guernsey",
    "gh": "Ghana",
    "gi": "Gibraltar",
    "gl": "Greenland",
    "gm": "Gambia",
    "go": "Gabon",
    "gp": "Guadeloupe",
    "gr": "Greece",
    "gs": "Georgia (Republic)",
    "gt": "Guatemala",
    "gu": "Guam",
    "gv": "Guinea",
    "gw": "Germany",
    "gy": "Guyana",
    "gz": "Gaza Strip",
    "hiu": "Hawaii",
    "hm": "Heard and McDonald Islands",
    "ho": "Honduras",
    "ht": "Haiti",
    "hu": "Hungary",
    "iau": "Iowa",
    "ic": "Iceland",
    "idu": "Idaho",
    "ie": "Ireland",
    "ii": "India",
    "ilu": "Illinois",
    "im": "Isle of Man",
    "inu": "Indiana",
    "io": "Indonesia",
    "iq": "Iraq",
    "ir": "Iran",
    "is": "Israel",
    "it": "Italy",
    "iv": "Côte d'Ivoire",
    "iy": "Iraq-Saudi Arabia Neutral Zone",
    "ja": "Japan",
    "je": "Jersey",
    "ji": "Johnston Atoll",
    "jm": "Jamaica",
    "jo": "Jordan",
    "ke": "Kenya",
    "kg": "Kyrgyzstan",
    "kn": "North Korea",
    "ko": "South Korea",
    "ksu": "Kansas",
    "ku": "Kuwait",
    "kv": "Kosovo",
    "kyu": "Kentucky",
    "kz": "Kazakhstan",
    "lau": "Louisiana",
    "lb": "Liberia",
    "le": "Lebanon",
    "lh": "Liechtenstein",
    "li": "Lithuania",
    "lo": "Lesotho",
    "ls": "Laos",
    "lu": "Luxembourg",
    "lv": "Latvia",
    "ly": "Libya",
    "mau": "Massachusetts",
    "mbc": "Manitoba",
    "mc": "Monaco",
    "mdu": "Maryland",
    "meu": "Maine",
    "mf": "Mauritius",
    "mg": "Madagascar",
    "miu": "Michigan",
    "mj": "Montserrat",
    "mk": "Oman",
    "ml": "Mali",
    "mm": "Malta",
    "mnu": "Minnesota",
    "mo": "Montenegro",
    "mou": "Missouri",
    "mp": "Mongolia",
    "mq": "Martinique",
    "mr": "Morocco",
    "msu": "Mississippi",
    "mtu": "Montana",
    "mu": "Mauritania",
    "mv": "Moldova",
    "mw": "Malawi",
    "mx": "Mexico",
    "my": "Malaysia",
    "mz": "Mozambique",
    "nbu": "Nebraska",
    "ncu": "North Carolina",
    "ndu": "North Dakota",
    "ne": "Netherlands",
    "nfc": "Newfoundland and Labrador",
    "ng": "Niger",
    "nhu": "New Hampshire",
    "nik": "Northern Ireland",
    "nju": "New Jersey",
    "nkc": "New Brunswick",
    "nl": "New Caledonia",
    "nmu": "New Mexico",
    "nn": "Vanuatu",
    "no": "Norway",
    "np": "Nepal",
    "nq": "Nicaragua",
    "nr": "Nigeria",
    "nsc": "Nova Scotia",
    "ntc": "Northwest Territories",
    "nu": "Nauru",
    "nuc": "Nunavut",
    "nvu": "Nevada",
    "nw": "Northern Mariana Islands",
    "nx": "Norfolk Island",
    "nyu": "New York State",
    "nz": "New Zealand",
    "ohu": "Ohio",
    "oku": "Oklahoma",
    "onc": "Ontario",
    "oru": "Oregon",
    "ot": "Mayotte",
    "pau": "Pennsylvania",
    "pc": "Pitcairn Island",
    "pe": "Peru",
    "pf": "Paracel Islands",
    "pg": "Guinea-Bissau",
    "ph": "Philippines",
    "pic": "Prince Edward Island",
    "pk": "Pakistan",
    "pl": "Poland",
    "pn": "Panama",
    "po": "Portugal",
    "pp": "Papua New Guinea",
    "pr": "Puerto Rico",
    "pw": "Palau",
    "py": "Paraguay",
    "qa": "Qatar",
    "qea": "Queensland",
    "quc": "Québec",
    "rb": "Serbia",
    "re": "Réunion",
    "rh": "Zimbabwe",
    "riu": "Rhode Island",
    "rm": "Romania",
    "ru": "Russia",
    "rw": "Rwanda",
    "sa": "South Africa",
    "sc": "Saint-Barthélemy",
    "scu": "South Carolina",
    "sd": "South Sudan",
    "sdu": "South Dakota",
    "se": "Seychelles",
    "sf": "Sao Tome and Principe",
    "sg": "Senegal",
    "sh": "Spanish North Africa",
    "si": "Singapore",
    "sj": "Sudan",
    "sl": "Sierra Leone",
    "sm": "San Marino",
    "sn": "Sint Maarten",
    "snc": "Saskatchewan",
    "so": "Somalia",
    "sp": "Spain",
    "sq": "Eswatini",
    "sr": "Surinam",
    "ss": "Western Sahara",
    "st": "Saint-Martin",
    "stk": "Scotland",
    "su": "Saudi Arabia",
    "sw": "Sweden",
    "sx": "Namibia",
    "sy": "Syria",
    "sz": "Switzerland",
    "ta": "Tajikistan",
    "tc": "Turks and Caicos Islands",
    "tg": "Togo",
    "th": "Thailand",
    "ti": "Tunisia",
    "tk": "Turkmenistan",
    "tl": "Tokelau",
    "tma": "Tasmania",
    "tnu": "Tennessee",
    "to": "Tonga",
    "tr": "Trinidad and Tobago",
    "ts": "United Arab Emirates",
    "tu": "Turkey",
    "tv": "Tuvalu",
    "txu": "Texas",
    "tz": "Tanzania",
    "ua": "Egypt",
    "uc": "United States Misc. Caribbean Islands",
    "ug": "Uganda",
    "un": "Ukraine",
    "up": "United States Misc. Pacific Islands",
    "utu": "Utah",
    "uv": "Burkina Faso",
    "uy": "Uruguay",
    "uz": "Uzbekistan",
    "vau": "Virginia",
    "vb": "British Virgin Islands",
    "vc": "Vatican City",
    "ve": "Venezuela",
    "vi": "Virgin Islands of the United States",
    "vm": "Vietnam",
    "vp": "Various places",
    "vra": "Victoria",
    "vtu": "Vermont",
    "wau": "Washington State",
    "wea": "Western Australia",
    "wf": "Wallis and Futuna",
    "wiu": "Wisconsin",
    "wj": "West Bank of the Jordan River",
    "wk": "Wake Island",
    "wlk": "Wales",
    "ws": "Samoa",
    "wvu": "West Virginia",
    "wyu": "Wyoming",
    "xa": "Christmas Island (Indian Ocean)",
    "xb": "Cocos (Keeling) Islands",
    "xc": "Maldives",
    "xd": "Saint Kitts-Nevis",
    "xe": "Marshall Islands",
    "xf": "Midway Islands",
    "xga": "Coral Sea Islands Territory",
    "xh": "Niue",
    "xj": "Saint Helena",
    "xk": "Saint Lucia",
    "xl": "Saint Pierre and Miquelon",
    "xm": "Saint Vincent and the Grenadines",
    "xn": "North Macedonia",
    "xna": "New South Wales",
    "xo": "Slovakia",
    "xoa": "Northern Territory",
    "xp": "Spratly Island",
    "xr": "Czech Republic",
    "xra": "South Australia",
    "xs": "South Georgia and the South Sandwich Islands",
    "xv": "Slovenia",
    "xx": "Unknown",
    "xxc": "Canada",
    "xxk": "United Kingdom",
    "xxu": "United States",
    "ye": "Yemen",
    "ykc": "Yukon Territory",
    "za": "Zambia",
}
MARC_DEPRECATED_COUNTRY_CODES = {
    "ac": "Ashmore and Cartier Islands",
    "ai": "Anguilla",
    "air": "Armenian S.S.R.",
    "ajr": "Azerbaijan S.S.R.",
    "bwr": "Byelorussian S.S.R.",
    "cn": "Canada",
    "cp": "Canton and Enderbury Islands",
    "cs": "Czechoslovakia",
    "cz": "Canal Zone",
    "err": "Estonia",
    "ge": "East Germany",
    "gn": "Gilbert and Ellice Islands",
    "gsr": "Georgian S.S.R.",
    "hk": "Hong Kong",
    "iu": "Israel-Syria Demilitarized Zones",
    "iw": "Israel-Jordan Demilitarized Zones",
    "jn": "Jan Mayen",
    "kgr": "Kirghiz S.S.R.",
    "kzr": "Kazakh S.S.R.",
    "lir": "Lithuania",
    "ln": "Central and Southern Line Islands",
    "lvr": "Latvia",
    "mh": "Macao",
    "mvr": "Moldavian S.S.R.",
    "na": "Netherlands Antilles",
    "nm": "Northern Mariana Islands",
    "pt": "Portuguese Timor",
    "rur": "Russian S.F.S.R.",
    "ry": "Ryukyu Islands, Southern",
    "sb": "Svalbard",
    "sk": "Sikkim",
    "sv": "Swan Islands",
    "tar": "Tajik S.S.R.",
    "tkr": "Turkmen S.S.R.",
    "tt": "Trust Territory of the Pacific Islands",
    "ui": "United Kingdom Misc. Islands",
    "uik": "United Kingdom Misc. Islands",
    "uk": "United Kingdom",
    "unr": "Ukraine",
    "ur": "Soviet Union",
    "us": "United States",
    "uzr": "Uzbek S.S.R.",
    "vn": "Vietnam, North",
    "vs": "Vietnam, South",
    "wb": "West Berlin",
    "xi": "Saint Kitts-Nevis-Anguilla",
    "xxr": "Soviet Union",
    "ys": "Yemen (People's Democratic Republic)",
    "yu": "Serbia and Montenegro",
}


def aac_path_prefix():
    return "/app/aacid_small/" if AACID_SMALL_DATA_IMPORTS else "/file-data/"


def aac_spot_check_line_bytes(line_bytes, other_info):
    if line_bytes[0:1] != b"{":
        raise Exception(f"Bad JSON (does not start with {{): {line_bytes[0:500]=} {other_info=}")
    if line_bytes[-2:] != b"}\n":
        raise Exception(f"Bad JSON (does not end with }}\\n): {line_bytes[0:500]=} {other_info=}")


# TODO: for a minor speed improvement we can cache the last read block,
# and then first read the byte offsets within that block.
aac_file_thread_local = threading.local()


def get_lines_from_aac_file(cursor, collection, offsets_and_lengths) -> list[bytes]:
    file_cache = getattr(aac_file_thread_local, "file_cache", None)
    if file_cache is None:
        file_cache = aac_file_thread_local.file_cache = {}

    if collection not in file_cache:
        cursor.execute("SELECT filename FROM annas_archive_meta_aac_filenames WHERE collection = %(collection)s", {"collection": collection})
        filename = cursor.fetchone()["filename"]
        full_filepath = f"{aac_path_prefix()}{filename}"
        full_filepath_decompressed = full_filepath.replace(".seekable.zst", "")
        if os.path.exists(full_filepath_decompressed):
            file_cache[collection] = open(full_filepath_decompressed, "rb")
        else:
            file_cache[collection] = indexed_zstd.IndexedZstdFile(full_filepath)
    file = file_cache[collection]

    lines: list[bytes | None] = [None] * len(offsets_and_lengths)
    for byte_offset, byte_length, index in sorted([(row[0], row[1], index) for index, row in enumerate(offsets_and_lengths)]):
        file.seek(byte_offset)
        line_bytes = file.read(byte_length)
        if len(line_bytes) != byte_length:
            raise Exception(f"Invalid {len(line_bytes)=} != {byte_length=}")
        aac_spot_check_line_bytes(line_bytes, (byte_offset, byte_length, index))
        # Uncomment to fully verify JSON after read.
        # try:
        #     orjson.loads(line_bytes)
        # except Exception:
        #     raise Exception(f"Bad JSON: {collection=} {byte_offset=} {byte_length=} {index=} {line_bytes=}")
        lines[index] = line_bytes
    return cast(list[bytes], lines)


def aa_currently_seeding(metadata):
    return (
        ((datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.strptime(metadata["seeding_at"], "%Y-%m-%dT%H:%M:%S%z")) < datetime.timedelta(days=7))
        if ("seeding_at" in metadata)
        else False
    )


@functools.cache
def get_torrents_json_aa_currently_seeding_by_torrent_path():
    try:
        with engine.connect() as connection:
            connection.connection.ping(reconnect=True)
            cursor = connection.connection.cursor(pymysql.cursors.DictCursor)
            cursor.execute("SELECT 1")
    except Exception:
        return {}

    with engine.connect() as connection:
        connection.connection.ping(reconnect=True)
        cursor = connection.connection.cursor(pymysql.cursors.DictCursor)
        cursor.execute("SELECT json FROM torrents_json LIMIT 1")
        return {row["url"].split("dyn/small_file/torrents/", 1)[1]: row["aa_currently_seeding"] for row in orjson.loads(fetch_one_field(cursor) or "")}


@functools.cache
def get_smallstats():
    with engine.connect() as connection:
        cursor = get_cursor_ping_conn(connection)
        cursor.execute("SELECT json FROM smallstats_json LIMIT 1")
        return orjson.loads(cursor.fetchone()["json"])


def format_filesize(num):
    if num < 100000:
        return "0.1MB"
    elif num < 1000000:
        return f"{num/1000000:3.1f}MB"
    else:
        for unit in ["", "KB", "MB", "GB", "TB", "PB", "EB", "ZB"]:
            if abs(num) < 1000.0:
                return f"{num:3.1f}{unit}"
            num /= 1000.0
        return f"{num:.1f}YB"


def format_filesize_short(num):
    if num < 100000:
        return "0.1MB"
    elif num < 1000000:
        return f"{num/1000000:3.0f}MB"
    else:
        for unit in ["", "KB", "MB", "GB", "TB", "PB", "EB", "ZB"]:
            if abs(num) < 1000.0:
                return f"{num:3.0f}{unit}"
            num /= 1000.0
        return f"{num:.1f}YB"


@cachetools.cached(cache=cachetools.TTLCache(maxsize=1024, ttl=24 * 60 * 60), condition=threading.Condition())
def get_torrents_header_summary(mariapersist_engine):
    try:
        with mariapersist_engine.connect() as connection:
            cursor = get_cursor_ping_conn(connection)
            cursor.execute(
                'SELECT file_path, JSON_EXTRACT(metadata, "$.data_size") AS data_size FROM mariapersist_small_files WHERE file_path LIKE "torrents/%" AND file_path NOT LIKE "%annas_archive_meta%" ORDER BY created, file_path LIMIT 50000'
            )
            small_files = list(cursor.fetchall())

            summary_group_sizes = collections.defaultdict(int)

            for small_file in small_files:
                if "hathi" in small_file["file_path"]:
                    summary_group_sizes["hathi"] += int(small_file["data_size"])
                elif "duxiu" in small_file["file_path"]:
                    summary_group_sizes["duxiu"] += int(small_file["data_size"])
                elif "cadal" in small_file["file_path"]:
                    summary_group_sizes["duxiu"] += int(small_file["data_size"])
                elif "chinese" in small_file["file_path"]:
                    summary_group_sizes["duxiu"] += int(small_file["data_size"])
                elif "twlibrary" in small_file["file_path"]:
                    summary_group_sizes["duxiu"] += int(small_file["data_size"])
                elif "magzdb" in small_file["file_path"]:
                    summary_group_sizes["magzdb"] += int(small_file["data_size"])
                elif "-ia-" in small_file["file_path"]:
                    summary_group_sizes["ia"] += int(small_file["data_size"])
                elif "ia2" in small_file["file_path"]:
                    summary_group_sizes["ia"] += int(small_file["data_size"])
                elif "zlib" in small_file["file_path"]:
                    summary_group_sizes["zlib"] += int(small_file["data_size"])
                elif "libgen_li" in small_file["file_path"]:
                    summary_group_sizes["libgen_li"] += int(small_file["data_size"])
                elif "libgen_rs" in small_file["file_path"]:
                    summary_group_sizes["libgen_rs"] += int(small_file["data_size"])
                elif "scihub" in small_file["file_path"]:
                    summary_group_sizes["scihub"] += int(small_file["data_size"])
                elif "upload" in small_file["file_path"]:
                    summary_group_sizes["upload"] += int(small_file["data_size"])

            return summary_group_sizes
    except Exception as err:
        print(f"Warning in get_torrents_header_summary ///// {repr(err)} ///// {traceback.format_exc()}")
        return None


# These are marked as not seeding because an issue with the torrent but are actually seeding.
# Keep in sync.
TORRENT_PATHS_PARTIALLY_BROKEN = [
    "torrents/external/libgen_li_fic/f_2869000.torrent",
    "torrents/external/libgen_li_fic/f_2896000.torrent",
    "torrents/external/libgen_li_fic/f_2945000.torrent",
    "torrents/external/libgen_li_fic/f_2966000.torrent",
    "torrents/external/libgen_li_fic/f_3412000.torrent",
    "torrents/external/libgen_li_fic/f_3453000.torrent",
    "torrents/external/libgen_li_fic/f_7692000.torrent",
    "torrents/external/libgen_li_comics/c_1137000.torrent",
    "torrents/external/libgen_li_comics/c_2086000.torrent",
    "torrents/managed_by_aa/annas_archive_data__aacid/annas_archive_data__aacid__duxiu_files__20240613T212153Z--20240613T212154Z.torrent",
    "torrents/managed_by_aa/annas_archive_data__aacid/annas_archive_data__aacid__ia2_acsmpdf_files__20240823T234348Z--20240823T234349Z.torrent",
    "torrents/managed_by_aa/annas_archive_data__aacid/annas_archive_data__aacid__ia2_acsmpdf_files__20240823T234438Z--20240823T234439Z.torrent",
    "torrents/external/scihub/sm_90400000-90499999_fix.torrent",
    "torrents/other_external/vrpirates/VRPirates_-_Quest_Games_-_Previous_Versions_Part_42.torrent",
]


def torrent_group_data_from_file_path(file_path):
    group = file_path.split("/")[2]
    aac_meta_group = None
    aac_meta_prefix = "torrents/managed_by_aa/annas_archive_meta__aacid/annas_archive_meta__aacid__"
    if file_path.startswith(aac_meta_prefix):
        aac_meta_group = file_path[len(aac_meta_prefix) :].split("__", 1)[0]
        group = aac_meta_group
    aac_data_prefix = "torrents/managed_by_aa/annas_archive_data__aacid/annas_archive_data__aacid__"
    if file_path.startswith(aac_data_prefix):
        group = file_path[len(aac_data_prefix) :].split("__", 1)[0]
    if "upload" in file_path:
        group = "upload"
    if "zlib3" in file_path:
        group = "zlib"
    if "_ia2_" in file_path:
        group = "ia"
    if "magzdb_records" in file_path:  # To not get magzdb from 'upload' collection.
        group = "magzdb"
    if "nexusstc" in file_path:
        group = "nexusstc"
    if "hathitrust" in file_path:
        group = "hathitrust"
    if "ebscohost_records" in file_path:
        group = "other_metadata"
    if "gbooks_records" in file_path:
        group = "gbooks"
    if "scihub___" in file_path:
        group = "other_metadata"
    if "rgb_records" in file_path:
        group = "other_metadata"
    if "trantor_records" in file_path:
        group = "other_metadata"
    if "libby_records" in file_path:
        group = "other_metadata"
    if "isbngrp_records" in file_path:
        group = "other_metadata"
    if "goodreads_records" in file_path:
        group = "other_metadata"
    if "cerlalc_records" in file_path:
        group = "other_metadata"
    if "czech_oo42hcks_records" in file_path:
        group = "other_metadata"
    if "isbndb" in file_path:
        group = "other_metadata"
    if "libgenrs_covers" in file_path:
        group = "other_metadata"
    if "airitibooks_records" in file_path:
        group = "other_metadata"
    if "bloomsbury_records" in file_path:
        group = "other_metadata"
    if "chinese_architecture_records" in file_path:
        group = "other_metadata"
    if "hentai_records" in file_path:
        group = "other_metadata"
    if "kulturpass_records" in file_path:
        group = "other_metadata"
    if "newsarch_magz_records" in file_path:
        group = "other_metadata"
    if "covers-2022-12" in file_path:
        group = "other_metadata"
    if "torrents_byteoffsets_records" in file_path:
        group = "other_metadata"
    if "annas-torrents-2025-07-14" in file_path:
        group = "other_metadata"
    if "huawen_library_records" in file_path:
        group = "other_metadata"
    if "ptpress_records" in file_path:
        group = "other_metadata"
    if "sciencereading_records" in file_path:
        group = "other_metadata"
    if "shukui_records" in file_path:
        group = "other_metadata"
    if "sklib_records" in file_path:
        group = "other_metadata"
    if "twlibrary_records" in file_path:
        group = "other_metadata"
    if "wanfang_records" in file_path:
        group = "other_metadata"
    if "zjjd_records" in file_path:
        group = "other_metadata"
    if "motw_records" in file_path:
        group = "other_metadata"
    if "zhizhen_records" in file_path:
        group = "other_metadata"
    if "spotify" in file_path:
        group = "spotify"
    if "academia_edu" in file_path:
        group = "academia_edu"
    if "nexus" in file_path:
        group = "nexusstc"
    if "magzdb" in file_path:
        group = "magzdb"
    if "wikilib" in file_path:
        group = "wikilib"
    if "upload_files_magazines" in file_path:
        group = "aa_magazines"
    if "vrpirates" in file_path:
        group = "vrpirates"
    if "r_theses" in file_path:
        group = "r_collection"
    if "r_journals" in file_path:
        group = "r_collection"
    if "us_gov_tech_reports" in file_path:
        group = "r_collection"
    if "duxiu" in file_path:
        group = "duxiu"  # Also check duxiu in get_aarecord_sources when editing this
    if "bpb9v_direct" in file_path:
        group = "duxiu"  # Also check duxiu in get_aarecord_sources when editing this

    return {"group": group, "aac_meta_group": aac_meta_group}


@cachetools.cached(cache=cachetools.TTLCache(maxsize=1024, ttl=30 * 60), condition=threading.Condition())
def get_torrents_data(mariapersist_engine):
    with mariapersist_engine.connect() as connection:
        cursor = get_cursor_ping_conn(connection)
        # cursor.execute('SELECT mariapersist_small_files.created, mariapersist_small_files.file_path, mariapersist_small_files.metadata, s.metadata AS scrape_metadata, s.created AS scrape_created FROM mariapersist_small_files LEFT JOIN (SELECT mariapersist_torrent_scrapes.* FROM mariapersist_torrent_scrapes INNER JOIN (SELECT file_path, MAX(created) AS max_created FROM mariapersist_torrent_scrapes GROUP BY file_path) s2 ON (mariapersist_torrent_scrapes.file_path = s2.file_path AND mariapersist_torrent_scrapes.created = s2.max_created)) s USING (file_path) WHERE mariapersist_small_files.file_path LIKE "torrents/managed_by_aa/%" GROUP BY mariapersist_small_files.file_path ORDER BY created ASC, scrape_created DESC LIMIT 50000')
        cursor.execute(
            'SELECT created, file_path, metadata FROM mariapersist_small_files WHERE mariapersist_small_files.file_path LIKE "torrents/%" AND mariapersist_small_files.file_path NOT LIKE "%spotify%" AND mariapersist_small_files.file_path NOT LIKE "%vrpirates%" ORDER BY created, file_path LIMIT 50000'
        )
        small_files = list(cursor.fetchall())
        cursor.execute(
            "SELECT * FROM mariapersist_torrent_scrapes INNER JOIN (SELECT file_path, MAX(created) AS max_created FROM mariapersist_torrent_scrapes GROUP BY file_path) s2 ON (mariapersist_torrent_scrapes.file_path = s2.file_path AND mariapersist_torrent_scrapes.created = s2.max_created)"
        )
        scrapes_by_file_path = {row["file_path"]: row for row in list(cursor.fetchall())}

        group_sizes = collections.defaultdict(int)
        group_num_files = collections.defaultdict(int)
        small_file_dicts_grouped_aa = collections.defaultdict(list)
        small_file_dicts_grouped_external = collections.defaultdict(list)
        small_file_dicts_grouped_other_aa = collections.defaultdict(list)
        small_file_dicts_grouped_other_external = collections.defaultdict(list)
        aac_meta_file_paths_grouped = collections.defaultdict(list)
        seeder_sizes = collections.defaultdict(int)
        group_seeder_sizes = collections.defaultdict(lambda: [0, 0, 0])
        for small_file in small_files:
            metadata = orjson.loads(small_file["metadata"])
            toplevel = small_file["file_path"].split("/")[1]

            torrent_group_data = torrent_group_data_from_file_path(small_file["file_path"])
            group = torrent_group_data["group"]
            if torrent_group_data["aac_meta_group"] is not None:
                aac_meta_file_paths_grouped[torrent_group_data["aac_meta_group"]].append(small_file["file_path"])

            if group == "hathitrust":
                toplevel = "managed_by_aa"  # For torrents/other_aa/aa_misc_data/hathitrust_ht_text_pd_2025_03_06_non_zip_files_only.tar.zst.torrent

            scrape_row = scrapes_by_file_path.get(small_file["file_path"])
            scrape_metadata = {"scrape": {}}
            scrape_created = datetime.datetime.now(tz=datetime.timezone.utc)
            # Make sure we actually make these
            group_seeder_sizes[group][0] += 0
            if scrape_row is not None:
                scrape_created = scrape_row["created"]
                scrape_metadata = orjson.loads(scrape_row["metadata"])
                if (metadata.get("embargo") or False) is False:
                    if scrape_metadata["scrape"]["seeders"] < 4:
                        seeder_sizes[0] += metadata["data_size"]
                        group_seeder_sizes[group][0] += metadata["data_size"]
                    elif scrape_metadata["scrape"]["seeders"] < 11:
                        seeder_sizes[1] += metadata["data_size"]
                        group_seeder_sizes[group][1] += metadata["data_size"]
                    else:
                        seeder_sizes[2] += metadata["data_size"]
                        group_seeder_sizes[group][2] += metadata["data_size"]

            group_sizes[group] += metadata["data_size"]
            group_num_files[group] += metadata.get("num_files") or 0
            if toplevel == "external":
                list_to_add = small_file_dicts_grouped_external[group]
            elif toplevel == "other_aa":
                list_to_add = small_file_dicts_grouped_other_aa[group]
            elif toplevel == "other_external":
                list_to_add = small_file_dicts_grouped_other_external[group]
            else:
                list_to_add = small_file_dicts_grouped_aa[group]
            display_name = small_file["file_path"].split("/")[-1]
            list_to_add.append(
                {
                    "sort_key": small_file["file_path"]
                    if group in ["libgen_li_comics", "libgen_li_fic", "libgen_li_non_fic", "libgen_li_magazines", "libgen_li_standarts", "libgen_rs_fic", "libgen_rs_non_fic", "scihub"]
                    else (small_file["created"].strftime("%Y-%m-%d") + small_file["file_path"]),
                    "created": small_file["created"].strftime("%Y-%m-%d"),
                    "new": (datetime.datetime.now() - datetime.timedelta(days=30)) < small_file["created"],
                    "file_path": small_file["file_path"],
                    "metadata": metadata,
                    "aa_currently_seeding": aa_currently_seeding(metadata),
                    "size_string": format_filesize(metadata["data_size"]),
                    "file_path_short": small_file["file_path"]
                    .replace("torrents/managed_by_aa/annas_archive_meta__aacid/", "")
                    .replace("torrents/managed_by_aa/annas_archive_data__aacid/", "")
                    .replace(f"torrents/managed_by_aa/{group}/", "")
                    .replace(f"torrents/external/{group}/", "")
                    .replace(f"torrents/other_aa/{group}/", "")
                    .replace(f"torrents/other_external/{group}/", ""),
                    "display_name": display_name,
                    "scrape_metadata": scrape_metadata,
                    "scrape_created": scrape_created,
                    "is_metadata": (
                        ("annas_archive_meta__" in small_file["file_path"])
                        or (".sql" in small_file["file_path"])
                        or ("-index-" in small_file["file_path"])
                        or ("-derived" in small_file["file_path"])
                        or ("isbndb" in small_file["file_path"])
                        or ("covers-" in small_file["file_path"])
                        or ("-metadata-" in small_file["file_path"])
                        or ("-thumbs" in small_file["file_path"])
                        or (".csv" in small_file["file_path"])
                    ),
                    "magnet_link": f"magnet:?xt=urn:btih:{metadata['btih']}&dn={urllib.parse.quote(display_name)}&tr=udp://tracker.opentrackr.org:1337/announce",
                    "temp_uuid": shortuuid.uuid(),
                    "partially_broken": (small_file["file_path"] in TORRENT_PATHS_PARTIALLY_BROKEN),
                    "torrent_code": "torrent:" + small_file["file_path"].replace("torrents/", ""),
                }
            )

        for key in small_file_dicts_grouped_external:
            small_file_dicts_grouped_external[key] = natsort.natsorted(small_file_dicts_grouped_external[key], key=lambda x: list(x.values()))
        for key in small_file_dicts_grouped_aa:
            small_file_dicts_grouped_aa[key] = natsort.natsorted(small_file_dicts_grouped_aa[key], key=lambda x: list(x.values()))
        for key in small_file_dicts_grouped_other_aa:
            small_file_dicts_grouped_other_aa[key] = natsort.natsorted(small_file_dicts_grouped_other_aa[key], key=lambda x: list(x.values()))
        for key in small_file_dicts_grouped_other_external:
            small_file_dicts_grouped_other_external[key] = natsort.natsorted(small_file_dicts_grouped_other_external[key], key=lambda x: list(x.values()))

        obsolete_file_paths = [
            "torrents/managed_by_aa/zlib/pilimi-zlib-index-2022-06-28.torrent",
            "torrents/managed_by_aa/libgenli_comics/comics0__shoutout_to_tosec.torrent",
            "torrents/managed_by_aa/libgenli_comics/comics1__adopted_by_yperion.tar.torrent",
            "torrents/managed_by_aa/libgenli_comics/comics2__never_give_up_against_elsevier.tar.torrent",
            "torrents/managed_by_aa/libgenli_comics/comics4__for_science.tar.torrent",
            "torrents/managed_by_aa/libgenli_comics/comics3.0__hone_the_hachette.tar.torrent",
            "torrents/managed_by_aa/libgenli_comics/comics3.1__adopted_by_oskanios.tar.torrent",
            "torrents/managed_by_aa/libgenli_comics/c_2022_12_thousand_dirs.torrent",
            "torrents/managed_by_aa/libgenli_comics/c_2022_12_thousand_dirs_magz.torrent",
            "torrents/managed_by_aa/annas_archive_data__aacid/annas_archive_data__aacid__upload_files_duxiu_epub__20240510T045054Z--20240510T045055Z.torrent",
        ]
        for file_path_list in aac_meta_file_paths_grouped.values():
            obsolete_file_paths += file_path_list[0:-1]
        for item in small_file_dicts_grouped_other_aa["aa_derived_mirror_metadata"][0:-1]:
            obsolete_file_paths.append(item["file_path"])

        # Tack on "obsolete" fields, now that we have them
        for group in (
            list(small_file_dicts_grouped_aa.values())
            + list(small_file_dicts_grouped_external.values())
            + list(small_file_dicts_grouped_other_aa.values())
            + list(small_file_dicts_grouped_other_external.values())
        ):
            for item in group:
                item["obsolete"] = item["file_path"] in obsolete_file_paths

        # TODO: exclude obsolete
        group_size_strings = {group: format_filesize(total) for group, total in group_sizes.items()}
        group_avg_size_strings = {group: format_filesize(total // group_num_files[group]) for group, total in group_sizes.items() if group in group_num_files}
        seeder_size_strings = {index: format_filesize(seeder_sizes[index]) for index in [0, 1, 2]}
        group_seeder_size_strings = {}
        for group, inner_seeder_sizes in group_seeder_sizes.items():
            total = sum(inner_seeder_sizes) + 1
            group_seeder_size_strings[group] = [
                (format_filesize(inner_seeder_sizes[index]) if inner_seeder_sizes[index] > 0 else "–") + f" ({round(inner_seeder_sizes[index]*100/total)}%)" for index in [0, 1, 2]
            ]

        return {
            "small_file_dicts_grouped": {
                "managed_by_aa": dict(sorted(small_file_dicts_grouped_aa.items())),
                "external": dict(sorted(small_file_dicts_grouped_external.items())),
                "other_aa": dict(sorted(small_file_dicts_grouped_other_aa.items())),
                "other_external": dict(sorted(small_file_dicts_grouped_other_external.items())),
            },
            "group_size_strings": group_size_strings,
            "group_num_files": group_num_files,
            "group_avg_size_strings": group_avg_size_strings,
            "seeder_size_strings": seeder_size_strings,
            "seeder_sizes": seeder_sizes,
            "seeder_size_total_string": format_filesize(sum(seeder_sizes.values())),
            "group_seeder_size_strings": group_seeder_size_strings,
        }


def build_pagination_pages_with_dots(primary_hits_pages: int, page_value: int, large: bool) -> list[int | str]:
    pagination_pages_with_dots: list[int | str] = []
    for page in sorted(
        set(
            list(range(1, min(primary_hits_pages + 1, (4 if large else 3))))
            + list(range(max(1, page_value - 1), min(page_value + 2, primary_hits_pages + 1)))
            + list(range(max(1, primary_hits_pages - (2 if large else 0)), primary_hits_pages + 1))
        )
    ):
        if (len(pagination_pages_with_dots) > 0) and (pagination_pages_with_dots[-1] != (page - 1)):
            pagination_pages_with_dots.append("…")
        pagination_pages_with_dots.append(page)
    if len(pagination_pages_with_dots) == 0:
        return [1]
    else:
        return pagination_pages_with_dots


def escape_mysql_like(input_string):
    return input_string.replace("%", "\\%").replace("_", "\\_")


# Keep in sync.
def extract_ssid_or_ssno_from_filepath(filepath):
    for part in reversed(filepath.split("/")):
        ssid_match_underscore = re.search(r"_(\d{8})(?:\D|$)", part)
        if ssid_match_underscore is not None:
            return ssid_match_underscore[1]
    for part in reversed(filepath.split("/")):
        ssid_match = re.search(r"(?:^|\D)(\d{8})(?:\D|$)", part)
        if ssid_match is not None:
            return ssid_match[1]
    ssid_match_underscore = re.search(r"_(\d{8})(?:\D|$)", filepath)
    if ssid_match_underscore is not None:
        return ssid_match_underscore[1]
    ssid_match = re.search(r"(?:^|\D)(\d{8})(?:\D|$)", filepath)
    if ssid_match is not None:
        return ssid_match[1]
    return None


def extract_doi_from_filepath(filepath):
    filepath_without_extension = filepath
    if "." in filepath:
        filepath_without_extension, extension = filepath.rsplit(".", 1)
        if len(extension) > 4:
            filepath_without_extension = filepath
    filepath_without_extension_split = re.split(r"[\\/]", filepath_without_extension)
    for index, part in reversed(list(enumerate(filepath_without_extension_split))):
        if part.startswith("10."):
            if part == filepath_without_extension_split[-1]:
                return part.replace("_", "/").lower()
            else:
                return "/".join(filepath_without_extension_split[index:]).lower()
    return None


# Taken from https://github.com/alejandrogallo/python-doi/blob/03d51be3c1f4e362523f4912058ca3cb01b98e91/src/doi/__init__.py#L82C1-L95C15
def get_clean_doi(doi):
    """Check if doi is actually a url and in that case just get
    the exact doi.

    :doi: String containing a doi
    :returns: The pure doi
    """
    doi = re.sub(r"%2F", "/", doi)
    # For pdfs
    doi = re.sub(r"\)>", " ", doi)
    doi = re.sub(r"\)/S/URI", " ", doi)
    doi = re.sub(r"(/abstract)", "", doi)
    doi = re.sub(r"\)$", "", doi)
    return doi.lower()


# Taken from https://github.com/alejandrogallo/python-doi/blob/03d51be3c1f4e362523f4912058ca3cb01b98e91/src/doi/__init__.py#L98C1-L125C16
def find_doi_in_text(text: str):
    """
    Try to find a doi in a text
    """
    text = get_clean_doi(text)
    forbidden_doi_characters = r'"\s%$^\'<>@,;:#?&'
    # Sometimes it is in the javascript defined
    var_doi = re.compile(r"doi(.org)?" r"\s*(=|:|/|\()\s*" r'("|\')?' r"(?P<doi>[^{fc}]+)" r'("|\'|\))?'.format(fc=forbidden_doi_characters), re.I)

    for regex in [var_doi]:
        miter = regex.finditer(text)  # type: ignore[call-overload]
        try:
            m = next(miter)
            if m:
                doi = m.group("doi").lower()
                return get_clean_doi(doi)
        except StopIteration:
            pass
    return None


def extract_ia_archive_org_from_string(string):
    return list(dict.fromkeys(re.findall(r"archive.org\/details\/([^\n\r\/ ]+)", string)))


def groupby(dicts, index_field, unpack_field=None):
    if type(index_field) is str:
        index_field_func = lambda row: row[index_field]  # noqa: E731
    else:
        index_field_func = index_field
    if unpack_field is None:
        unpack_field_func = lambda row: row  # noqa: E731
    elif type(unpack_field) is str:
        unpack_field_func = lambda row: row[unpack_field]  # noqa: E731
    else:
        unpack_field_func = unpack_field
    output = collections.defaultdict(list)
    for row in dicts:
        index_field_value = index_field_func(row)
        unpack_field_value = unpack_field_func(row)
        output[index_field_value].append(unpack_field_value)
    return output


pinyin_tokenizer_thread_local = threading.local()


def looks_like_pinyin(string):
    pinyin_tokenizer = getattr(pinyin_tokenizer_thread_local, "pinyin_tokenizer", None)
    if pinyin_tokenizer is None:
        pinyin_tokenizer = pinyin_tokenizer_thread_local.pinyin_tokenizer = py_pinyin_split.PinyinTokenizer(include_nonstandard=True)

    string_with_only_letters = re.sub(r"[^a-zA-Z]", " ", string)
    if len(string_with_only_letters) == 0:
        return False
    try:
        tokens = pinyin_tokenizer.tokenize(string_with_only_letters)
        return len(tokens) > 0
    except Exception:
        return False


pastel_colors = [
    "hsl(0, 100%, 90%)",
    "hsl(15, 100%, 90%)",
    "hsl(30, 100%, 90%)",
    "hsl(45, 100%, 90%)",
    "hsl(60, 100%, 90%)",
    "hsl(75, 60%, 90%)",
    "hsl(90, 60%, 90%)",
    "hsl(105, 60%, 90%)",
    "hsl(120, 60%, 90%)",
    "hsl(150, 60%, 90%)",
    "hsl(180, 60%, 90%)",
    "hsl(195, 60%, 90%)",
    "hsl(210, 60%, 90%)",
    "hsl(225, 60%, 90%)",
    "hsl(240, 60%, 90%)",
    "hsl(255, 60%, 90%)",
    "hsl(270, 60%, 90%)",
    "hsl(285, 60%, 90%)",
    "hsl(300, 60%, 90%)",
    "hsl(315, 60%, 90%)",
    "hsl(330, 60%, 90%)",
    "hsl(345, 60%, 90%)",
    "hsl(10, 30%, 90%)",
    "hsl(40, 30%, 90%)",
    "hsl(80, 30%, 90%)",
    "hsl(130, 30%, 90%)",
    "hsl(170, 30%, 90%)",
    "hsl(220, 30%, 90%)",
    "hsl(260, 30%, 90%)",
    "hsl(290, 30%, 90%)",
]

# Too few records (and even fewer hits in production) to bother with, let's not use these.
# cadal_pdg = set(["db1523082d65e949bfb53fb6c164fd24", "0e8d73b02e1af1e71d694106ba51d3fd", "d049ae363c824dcb1e1ca09088e99664", "f0294459090c0199b4d5b4ee20ce8ee5", "1d4cf16344813b924cf40d42a2e8b246", "b0e9fe5ced3c89917ca342e5c1605f5a", "8c297660fe4ead9d8a7829c52e5ebf28", "3edfe90861a36c6583de6cca54b69e31", "c2abbd0187e8a2dee8f0311c9eaea39e", "db862d1e46f6a1a8704786d152273333", "b732b9ec0a34b739657421efffa8f15c", "9b462108a50a768c34289225941dbc0a", "1244d53fae40017f04e72a636a65a483", "88f48890af7c7afcfc8aaf1d7da50a29", "6356d5ad282a999e64e251e86211cd17", "340000600e2aafc555880c012a42b256", "9c1ebd0352da194ef4962f0e8c3265d7", "feaefa2f46d7f0f642af2533e0c63405", "305bba28e56eb5d044395b03eb645665", "e9344d74044f8850ae95fc3484924fef", "bb085cd2fe962ef3abe30d471e48f7d4", "27bf0604a08ad090e7101222573d4e18", "f49451cee77f38592dcef708146057b8", "afcc45cd8ab40f46df35a989755940bf", "4015354df0eb6061f23412d7c02c5d15", "463056cb6db7d7c03bb486d9a879125b", "95c098d63999152e9483bb5462b84703", "96a7cb66257ca094135beb2114299c26", "dd15300819b3d4e7a90ea69688691a01", "99ddaa2db05c52d72777de0382bd794d", "30fcd4c28600bd4337fa770307b4173c", "38f61c347f8c8180f6af1aa32163acfd", "59c89c67b95b6a66c7337a6415252e2c", "906ab0768f21f9e0085b759f97cf46b6", "a33a50bf2b222136ac1540c205b63609", "0c60865e5b337b909e2855e56af35532", "13f86dd6f6d93857933015ee1cd37818", "681e93dede71609731f001c7f6bacb64", "21c2c2f2b799bcffa7beabe757ba1108", "24e2e3828001f748b2b3158a409325cc", "1d1b7f9a946c01c20854f15c4a279da8", "790ed21ef015aa7e436416b46c4bd6a6", "3874adc1e548eba090b2e2ce98598950", "945c571a50e0abab00e7c174c839ce78", "201bb819fa8f22efca31fe55a1c51495", "9dec131c533b1d27a1e1da5e495ff821", "de8180f4c69453aeefa7540fe789d92d", "02187ce4f515179df659c8bd405b4537", "1fe63633ceb7d19487f7fc79eb02344a", "d23d52ba1fe038c6fcff5d4d6a800047", "de003cc8bde91f03204733a7d72e0ec2", "d407bc31afa77a59162a80c78e3214b2", "54b983134877cd191fc19ddf03d1a6ec", "e757894bf59400e0df33483e900ea266", "113dca8d5235ec12fadcbb8ebfa3b129", "6c5c02c66adf7a16de819b80d78504cd", "3c5130962f3f025a8c5163fc784e9fcb", "bf7fb1ec452856931aac3707d4ad7152", "a044cd7a2aaad76089660a6e42441223", "ed29c8f1c3265ed4ff0ba658e61db7ba", "70b278ad4ca71ca3146048a23ba67d2a", "26f4d3a193823f67b7d0e76fda2574cb", "10b0615983fa2a22a9564efb631fb2c2", "908dd6a5a169eacafae1bc3a52fb74e5", "8e3d1e419b73a6f860de0e591f6613a7", "750ae81e77086ba96b83671b9ec1eefd", "ff06d5a3878013570ee3a221b5c30388", "e0ad45cb0b11c3db855b688fb5c02169", "6f97f1dabb5e41aa0714fd51af1ef8e5", "12a36c4a31f07a4bd7ffbd6a126c31c2", "69898693973b9e346a4b0ab7af9ed61c", "5c39be3a3d8d45379b7433b480bffb7e", "631389b68636c4b6e03dc1370ec8173f", "cfb0ef3e2059e62cd3fc806f4ae2fb51", "707fd6453dd86b3e4e46a2d23dfcdfc0", "1512f081c5157365fd0b248fbd9ccf44", "c81bf086f3d190a863320f6508fc70bd", "444c04eec2000fa0cd360a432a29c586", "d3ae7d0009009e6b236848d4cd0fc08d", "09ac2f6fece5280dfefeb85c31215ba3", "212134ebafbd46abc9c57e7bf51a8263", "a6c485dacbd85acedfd02a115daae244", "d5e0b50a2a4a4383dc19a3cc790b4871", "0f8cdf127ed98fbcc2c18d19fd11a45b", "bb644bdf92648b52fdccce01cb906a20", "961e54646d87bbd822f868099cbe0f9f", "63be0c3b627a6a79c78fb12504b0d93c", "7b0030b707af83383884080384a8be7f", "bceb21885cded494d6c51fbebe741eb5", "629c4f1dbf81f5ffcd291294cac03d46", "9d6bff64fe1b627e1887230345c3ff24", "30f1c356627f3dd9f374be568ba1e66e", "435dd7598ba1f7d984cfa5d60b1044e9", "1036c3e7159bd9e5f99e5905b871a4ef", "c266a8324f6b538b7c9cd11d8cbc6d0e", "ba5a5e7b1c74a2c05d7776d341edf51a", "40dab846f0cb8094b82cb02311cb921c", "5dcf658aa396aaded6e6c238839780c1", "a8066064d1be6c1bc9cfbc30d35bb444", "561c45f43c755c48049677c9b75bd835", "167d41ef2abe03313b7f002593d73d1f", "0055677af5557836777960e068bdaf43", "6f7c89b30953752687be1cc1e44589ef", "21fe52d28f2bfd64b136f250c18f82ec", "5f4e6b2c59ae2bd5e848db5e62fc8192", "ce7c78756ef4a8d98fe9a0c618bebb06", "cb9f251136c586416d83a9fedbd5d3a9", "a8cbf7cf1555217b4c18c3a585a6eb99", "8ab906cd578cb0e2a44f9af4169fe823", "65cda6816d32305476df60d6f3a4e89d", "c292a2d46eda7bbe7b93d8e22d0e1b33", "1917fee5411b554aa074d61db378cbd7", "ae430305f49b76ae579d1da89f7b2add", "e8d7ef9ee4a8c6d9656cd5eafe3560d9", "b941aa7d8932d9a832d4e74ebe0c21e9", "f6da5237c8df14b23b2103fe528e6e48", "4c9b3de0b734a01d3da2e158895fe2cc", "eff5bd556f0b473c9e52d22e08028550", "ea74eb2c4b309a3ed969ccf19440f787", "dfa364024a4340eb519c33b18bbe3da0", "2391ff485bd7c30785d9b78bbbeb3994", "158255dcd7ee2499ef4091d18b778bcc", "d502b71541467ad71cc9838d5ba005ae", "957c76a97b401c2be2ece1bc48706697", "bdd30600f1457490109aa3a3be27a72a", "fa0d7986a0da4f24392815da984b879c", "e4ad1beae9d5226a5bb9136cf7d957a2", "ce216a6274508ad163c70f87ffe5ff5a", "cf20ecdfa4b2fb363a4c14f4d2d0297d", "5a384a14c316aa5950030c2b541593f2", "a5754d9e383006ce45f552f5a76b59c1", "a3474ee835b43fd20dcfc200229bf428", "d520e7ad4f8989e5fde2abec46a3210f", "9b65abd4edcf49966aa70966d35bac92", "74508a7e0702c8d1d06c22198a54be0f", "4704d4cb7b41aefbc7678a96891b9f79", "dd4073af8c076247a9a780131d50f40f", "58a72f8d1509feb1424bd06d1d0365ad", "5177b3dbe1fc78af8c900565a7bf15bf", "fb25f62bdf408dec13af5cb031de16ff", "90bb8679547c8106880eb51b08b12c7e", "a959efd9ec691146f86ad4ef455f8c74", "68acfc82eef17cdecd0238bafe676634", "770cde18984cff0e6688617fe3ae52d4", "84a16b5bd71edfae74ed0a1e69148b04", "b6437b385ad50d54128e9f70821d2b4a", "b0064941c96d05202bc99a0361bde80a", "ae298fb71bb99cdb5bfb73847b767165", "3df38796d103d83a6b8b338e8368a34f", "8bea9419e45feeb0c004e2125942fc89", "f8d365f2458c5fc38671df1f97e82604", "adaa6828a20fa5d59c04473f4a42f8b5", "ed8c0b9258573a50766e04377d301886", "da67a53a77e9f8209f40ac0f7a805129", "b6d6d50a3198b7293cc3e033f770ba31", "3d4def9cd73f0e7412ff265bcb1a5030", "13e5786fc42721f6d280b18d81252ad4", "166ecd85253d707f81c83b762be6ab02", "93b8acd6d6265a2739381d2639d924c6", "99fe2f3329674f697129a4b221a655cd", "44e79ee5fcda2e655607cf4311cd3e0e", "975e6faaccaf264e5effccd0da9417c0", "3a9cf2104f80e93c23b33216ae3abbbd", "e5b40d954e05de3ac57cb8958e8d5eb3", "eff549c99f0714cb0cf705de93d9bb8f", "98f82d9a9b9ea9c0d08495900512597c", "eef9afe037b3df647de38633689390cb", "ef494a7bf8448918d438e081c798e07c", "1c2124ebbcb1a8435f02936631acbc65", "331f56d3a3b59a310a32df5b971668a2", "61b931ad5d09be54b081a10865bc4e03", "6f81c846308e1bd4d7666f14268817b1", "8002da03ddfdb936946905fb627760b7", "0e4ac7a3d09524a0a480a958a2e3645a", "ce47fd8c70a1ba9107483016eec0f700", "ed996a42ae8f460f15c673227d2ff0f4", "507280cbce66043f0df27de080dc1517", "f43d35f4df2be6798d1d91afef65df84", "72cbe173667d555b7cc92cac8936fe0e", "8f3a3140b48ffe82b8a8d65af9359750", "a63b055dbc13d8aa01fc51771bd8e502", "56bba3f546530eb413c6c633f8406a91", "363deabf5796e9c1ebe9ba7ed48b6db8", "c93ad9922907f215c47496e2a28e2450", "8bf9eeaa070f398d3c420f15d27ae30f", "2c52ac3669398465bc247d91ff1f6c08", "1f7c29eeeace9f5be62c2dbac93e6a66", "c7d6b8e5ca08fe5ca2a8f9798b88f2b2", "0561a1e0459c91f70c5dbfd97959c21d", "0d992e3754b18cb8c9774a882eaaee76", "069f023bd497ae775b9f7be30e37d8fd", "3c7a67f3cc770a468dc3ad1ffd06b739", "40eb11bcbbb986b5f3042096b0aca817", "5ec578e028a975f9f1245313e3a9210d", "b71588d1d8d268873708dcb47331a8dd", "137fe6d54f1227f05777a24d7581fb75", "696cf00a8a44c32327d800b4f412e350", "9640166a03dc54e5634f264eb0b24f94", "0f65012633e323cd3c8e569b52266ae6", "fcc5f068f4ff5952164a555510d27337", "20672bb7169a3cec8a1277af6828cf91", "794754ea347caa646e421f619d7a9fab", "37bb4e0c3102d330bdd3503baca3938f", "f751b08805200475ff6e184c1056e8a4", "6cd8fea0bc28c239dac0ac4d471ea08c", "d6c57a223f011d2a0719da541481724e", "add8cfae548a5d82564afcb5300a4001", "cf4a96819da10131ddf14482df307073", "d4e12d0f66c0cccb1c2cdfb7e6c67907", "01a4c286a4469ca315a7f3d0de5a868e", "56dd01bf51d50828e211f3af7eeb9a0d", "a6be2de76003659a82ac069d076cb76e", "ea5aa21a72c95d7c59b55b4e434347f5", "6e9c5d117227475c694c05f32b8416a4", "5e725d3c613fe7e64705809ce936904f", "eff07788f3ec78c86b5aeda6dabc8765", "57722c47a25a6b73075bd6eeedeff86e", "36db713d0ed10f39c16d8a8ef258f05b", "2afe3dc124636539ff1b1df2011e0bc3", "56b34ecf30cdc74d66e09d0ccff7e647", "286fd04382ae0db65701fc6237ec40a6", "86213189675342b698bd3366c49a3036", "9e5343ac0c7ca717d867a26148c3d7d9", "88d0a8661336c326ec4c4ade7cc25aed", "a42a191ef37c87e71bc662a0e6faf159", "5cd9f947c98ab5dfe372099f137f147f", "619990d8fe1bfb05d6557f555e023c02", "3a24d9f96a0e295e2382e53c9175f27c", "c79ded2fc917c655560f66bf72c2eedd", "6bbc714739eafb8d885b0c756a43f45f", "919577bd0c5d4f82eca4d801386d7e89", "983869612dea34f05fd1e5a871aa963a", "be46b744f9cfc2532abdc0b853e01919", "201bc46e87895cf318e4c4a9fd346955", "565c94bc3e960ace3d400a20bd31e2f2", "ede9b215813a080376eacbb21c649e59", "b4df9fad634bed5ccdcd14703ac4d404", "8ff372998569ed8cadcdda2a76f1cd4f", "92e8c04ca29d9efac79b37c0bc019210", "96199df462232991023e5c8aa0885dec", "bc8138baa85bfdcf168130f06fde02ff", "cef93308a28e9f850c54a750a7c9da13", "a64b49fd4aa78f669501e3bee477dd42", "81c446cddc57048bac561360852f6fee", "80aeba1306a65390974734aae9d29c07", "4218dabd60dee52c9aae9f54632d666c", "3516ac1cf7926467b60fb7d1c0791eb5", "bb0608f44ffa8264ba57792c7421a4ec", "a7aadf83f9f246d9d2764991110099cd", "c49c086481ce57c267b771b233180091", "a74ad1687a32292f784e64296d6b183f", "4b97b45b4dd0689dacccd915c5684dc6", "7c081f40f4c38e6adab30dd7628a6cf9", "ac1d2111b966139acba46ff602db342b", "d4d0fd2ae36c0054c09bcb7cf9cee8e0", "c366c6612f54e4c4f37663899d9a58b9", "93af587a3f2c6a9c48fbcd9e2bda41e4", "0e13853e96563884df6068436260feab", "520cdff318ee92f47aa889357ce5cb08", "49dba61884d57cbb55bf6d1d2beae075", "a7577b7356d56d28468f71c0f15ba601", "d6ed211b17ccaf185c4cb63054657946", "3f18e92b6cb21d7f8774f320f5917941", "978ff91a1b3cb6e03dc9eaa1129ef686", "d7f3b60dc2dee460cc7d3df5fed49b2a", "7f7c295e0fb38a4dbfd91e24d1863228", "1b2cfebeb3bec3d3a1a823df37b6ae66", "83276f548f32a969630ac2bc27cbb0f9", "cd757ac59642d4609aaa5feb022f31f1", "2af6af86584be4e82331709d8ef35732", "4b2e94b24f9e20aad22c8db72be1eb62", "d2b7e2b7cb0bca0ecad497096ebe4f13", "26833cd9acb622f13b55493aa9587ac7", "4900ee3b73a2a76d9b460f54982f7684", "6b76dbca4a9fee3a92a2a3c08459d4a8", "f053a7ded0121d34fd39fb5e5d01d1ec", "0cd939cf59508c5e29850454cb7f32f4", "8f6ee5f91c73a92516cda2bbb5124916", "1d9e57245240ed90425a52b21e534c8a", "c46101e6cefdb7a928e8a7ffa762044f", "b3e9f8a5335bb272f3a015703da85fb7", "6740ebfb11ee74879ddb7aa9d7bd57fd", "4883ba5336d66a2475aabadb8f67590f", "3cd3f7b902181fc0d578110f85a807e0", "29ee787949cb8c0d25a30e280410d305", "e4c7d56b76b38373ef145ac533a938c2", "5224e13e6eadb4ccca2d9e71ed25a37a", "9aa9220d3678b913ca0230d09b1b8c53", "30ec32ac56017e1bba592765aee94b2b", "ee9ba291abc9c0380252cecaad3a528c", "9f91d304cd1a209aa38692d8fdff2533", "c22af361d41ff6a4e5d47446b1ea733b", "c52d0b35d1fe1265b9c154b48e25198c", "5f716732854569cff9bd67901ddbc414", "adb290c0ded0a6ee79414e179db108ea", "b8cba50a7999dc419242fde664a6944f", "e22f94f32a77f7d027aef1584ed51cbc", "5318870808f089c0c12d18949af1a02c", "9bb96a175d343359c7bf540c61d348e3", "a8a98fae485a42efe17ad3f16c326def", "12b67e99d26fd2f21edb1d0e15fa3b53", "f32d32ada0ae8d5cc8bf5627585bce15", "d0c1cec1fa5d3fe2e59c19d535016860", "fc5bf6fcd26a214a35f205004ac105fb", "cb5efce2cb6ecc7ae316bf47111a8c58", "932b868f112fc1b78bd8727eb094fd85", "8b8672b86c1e309d20a5ba8ebfd7a031", "cd794c4ea0480c7048c589b6f0be466b", "4a8c91a6292e50fa5f1fea39cdadba86", "f8ee4511ae4497e7bd057c8432b85e2b", "e4da0fabecdfc8b69549c6739412fc26", "9859455e06046dfad141c57b46341805", "d840f978aee3e8880350760eec52c952", "b671d82e8022a94cbee4adfb03dbbf15", "3cf1ef925275c59407578afc90026f96", "55d65a9a0ebcbe5856cb21361a3eeb13", "9691ed4dd56ee42c52734b5239c811b9", "5d4e351b649e7bd1c00813fcfaf61a08", "63cfe85e8cab9fa4b5f51be4f2f3777d", "715dd8cebebebc08dfc777d25070a6c3", "65f4d8ef112e1433044905864a73f865", "08c6355061980c293424fa93cb104cf4", "b504275a29ac8da3c7fca37735fb55e2", "cd1e719d1e6ba972548788f019a818a8", "9dfafaba209d31c617ad98468cd46989", "2e1fb4c47cf35844edde09b3eda09a73", "3fe17b22a2bae487415eda169b49ed11", "5e856f70caa378c9826fceb450216d7f", "d1df0698a3e9c119facdc3353b00bd92", "31f7ef14cdcf4ec986aee3fcefcf2b2f", "4d96a0d8f5f60c7321aa2b3932b52bb1", "10041a177bf7d9bcabf329cbb9755100", "5bae4e6c9fdfcd284781b850449151a9", "e01c419ce6b55dacb054d01f00402a77", "43c188a051da78615818e7027ddead25", "8a70c6569de2f3b4fff5697ecacb1e8c", "abc1c8c0ce61c0d00d1d9e252b8468fb", "16d59a3d90e53e4ec9c2dbb16a72e291", "920238042a89e282339f401fa4f3be7e", "1dbb1ac1086beab9aac5e94b48041b60", "57074bf9a41cf7c3537955107206a6df", "eff895a6dfc76cd4cf6877dd50ff9b9c", "c6e4bfd913899d0f2e75f5f635ce5a9d", "4edd54ac784ee8df7d4ed1526a08a319", "34eef2170ff333a9d9d0c06b4083b407", "cb9217c981d7d38412147f4105f9276e", "45b406d09005141cf1c4a253b7b7d14d", "15d1e3583b985764a941c006883f338f", "e00e8355ff9c3b250460b5d3531903f7", "8d4ea8e929f69ce223dc364f4c03c88d", "980ec5839a41bbb32a1821b5d9b1f394", "7c0449267f1ecb23cd49818296133373", "61d26fe0b5e56350e86a0a4a9172477b", "6713f349ac72ca66bf8df82db67ec02d", "3a06a869839987a6a37698b311ecfcc9", "0ec6121e4db9b540e4057421f5e12376", "2136a82fd49471b065c2393665cc7959", "1dbcadfc90652f834b44c3633b29da86", "0871a50a506d5b3349e1ae338d8c5a91", "ef3e6b27b0e29b4fb57563683ca4dffe", "c2b6f558328fdb250b6add85ccc4f9ac", "98b4200f06e36a4ef6feea1420ba5fbe", "279a33816eceec716e24407645b86a23", "9d8c73ffbb9942cdfa6e8a2a06a612ff", "622a4888fa1dab1713cb6fecd7517c36", "f7044d2d3886854de145af27ccd4c392", "08ffde06e64a2d0e7ea99c5bae4cfee4", "d2c7fa725b692bc6c8c0d0ca68b0f890", "32838970d952d9ed94d8485e9b317764", "ca9a2ad01de5274afdb82ea049c9e954", "3af189bc4bb613139395cec6b2de7932", "1df3c5d2ddba8e9725b0d10d9272c790", "7503d2476e66c593ad6a75e3c573bab2", "f021b2b3eca53c6d7081404c465f840d", "ee97f6d801a101c16a29fe73d64cb9a9", "d5f3058fa90eececea317912e72b271c", "332684f66d55fed987c7e426e3743377", "b9c12e500d7b4a86978fe1e3cc40c6cf", "f6c05bee66e72ce9e79d792648c12950", "aa83f33dd24316006004e61177196189", "0fc640c86833778a2db388ab91e3607d", "8a638d47b9bd579fa3c103cd9b8f6514", "612cb675b2381264e0b81a1f8d1740e1", "09ee7012d5b66ca9ae4b9b13593262e2", "29a0473a9b3bf8fd670d5e8c1330ed6b", "9e97c96da02642e49d2f3a7fbb0a6d6d", "6bc01247c18c01b744d464b3e1fbb97f", "6a33451058b88310fa4c291306236f27", "35ea7ee771ac967e8f4854e5ea1dc3c8", "185b7a2d7b98ee7a8906047ec2bdeae8", "342816bdbf678e27ab608555af7f6673", "663bfb8da5352e65cdfd381f81d1de0b", "0576585ce788d18f4d0fa755fcc9ffdd", "e25fe39bb390813e5e7747af59e9df41", "1db1a897133fc1f49d60df4a45f13eda", "f9b22bfa630083c6f902d9b97e7a3a4c", "04ff381425478a10ca2b40394ab3bd7d", "c2f0cd454ef62776a1c9790f00bd17e7", "37ba99662afdacf2f211ccea9ca65a66", "d196bf5abb6584ad69c9e9c69de2ab13", "88a40059f7f283c9c8050ac2c02b71b3", "45bd57dfa2de9635d4fedc36a0f956d8", "9aaba82b9dfc2b82322b89331057876b", "c93b06a6ac205e1b23114b52577a31d7", "b738e08ca78b1fbef76c4997a41cba17", "bba1c1d9b8bd5dad9de0319f73219e95", "5307bde2f731b8e9ec78d3e61475ece6", "34ae7fd94b4175a6f571974223e5f891", "265be73845e0ee0ab7ec84297599fc5d", "654666aee95c3c08a4fdb177f4841ad3", "17099c63c05d841328190e2ab137ecb3", "04cac43973c7694f3c8d5ab3e1f4c2d4", "85976668631a1eb25afcd12c16313d90", "042f18fb329b9b5f83532dbea39766b8", "0f6c7d27a8315457cb8578964b56ea18", "1bb00f802aade2848cb4d5e9c4467d65", "672213bc133c95f21269599e2ec72002", "92da28f4c841c78aaaeb32c9915c37fb", "8be35ea434c5ab8e5fc4f2c33f8b3c1b", "a37d9bf807c08a7596682af97f064f2e", "af8acdf3f8221e43c5ef2bf670dfe073", "36f07de18bdca6b0f3c95804fdf35e84", "4318fde8f7ad8a847a752d21d1737e3a", "02226a367044febaf9c39f0918dae8ee", "a169a8bf31bedd8c998e06a5738a0c4e", "c129bfb975bccb77302a1ad99861aca8", "8b637091ed315ca53239a0527de373ef", "75d346e903bba8cdfc4a53cbe7773e4f", "61489999709dbf9147bb2e0e7bf2c3b8", "f5d4aef1ac304c9e59b9669ae8e753c1", "02f2e48ed6903ecb8444e5f2a754b083", "99c24d075cd496bf30fd85d645420391", "793cef8a1cdd58f30998e8d0bad9a590", "c3d9f7b846c476388dedface823ad4d8", "e0d18e33c22fe8a4daa1e75af9f88bec", "9b2742bfd6d56c3063b0282ad3aeaafb", "b3ef64525ca8a7effea0ecf8efd670c5", "982380de2c1850178a800d0a7b035390", "4c68eddcb83e622f7100855814003bf0", "340a8f7d267b6178dfa34dc67305365e", "959f5d38f8ef6d3039fa0629c551168f", "a6e4457aabc4fe82bcf177d04cb7bf5d", "395a3252c202dd610e7fabe60b87c27b", "ffa15d20eb2fed47dd9872c6967dac7a", "f26e070dbf7f99ae44f3d27c738afe11", "2dfa6b644f73bba0763784a5e162cacf", "8359dfa878e7b546851251ba24f12efa", "ed0fc38b7854072960c03e4623b0f939", "ff61bb2d8db551369fbd75dc802b659e", "95c395ebc38b73ee496405b4f46396f4", "c202b38cf81a8bc1e7563cb540e542c7", "bf377dac240667999c49903b9a185c9f", "b9402881caa9a39de4d8f509b3a005de", "a9ec498d5bc18743b44e2bc618d3d843", "4bc5d502c65b8855a2880d9ece6d4501", "ba6040ab7ea099186e6548e2011a9343", "702746eac0d8cd9f287bc852b8a30aa7", "17f7cf636b0bf2627616272d737c5646", "4b75292c2bd36e3a0ebe0ee0aafd4f4e", "611e42a99f7745379e0849f076240d6c", "b0b625573a1aba6ae2e886373f684f04", "8eac3ab7195ca47d928fe3f46c178192", "5a7beff5b3ec065d82ece68e33610d07", "4165e47d135cfca44bd8df13525a35e3", "90105795d39d0207ebb6050a66bea257", "e65f222bc4bd595a4a11610d0f962716", "2e5d6ba8a8f555d26566b919f604700f", "7a286ef1419b4a3632fbbbdef781c93e", "08eaaaf863a1a085e44e76c9a1b35997", "d86e99fafabbfcb6c038c54aad46bb04", "8f50af35243ea751f3183269a14a9776", "70d5702aec9db485715242c0a7af9383", "01d596f5376d1d0235bc299d7c509a0c", "41e5dc10c43553fdd79777668443b439", "8969a89c5bd9f85d6a07196a1921ce89", "53791ff2b0d342adf1f1532edb580935", "be3b0edd35a2371fb428fb2ce91e3a5b", "8d3ef23edd48b388e9c2212a38e46ddf", "7af2f72e73e0fa077b8a89e81519b81a", "81a5cdfe4e627f490c120fc2aaaddc43"])
# not_duxiu = set(["bb9e6cabf31cfd3bccfd31b8b2f47df6", "aa23220c1a49e32e74f1dab76bc189d0", "184506d17749cf5f7f082e18d0846ab0", "69c29f8b0072c83338976c3eff066bf1", "66a27f3a8dcbe1c630e8c4d4ac16ba7f", "a7e9db9c5eaabbc712571f8b87b68c4c", "c2505a96c423e884a9da289a0d879fa1", "e3f7a9e17df8bf08d35a68594556dbd8", "c4d0663e13a1ffdae648102a55c1137d", "93f879397fcdf1b969ea86fae1ebbd48", "4fd067ef5e844a66d0746c6a064871c3", "1a116d0528835584a43e59de0a1c2e84", "da5486647a891dac7187715a6c991f79", "bc6e53eee345f7ebf8ea911a299a71c5", "efcae73b621e1bbba2fd4d6c1a77faaa", "0a9cf570755d6092a05b7ec433e80d49", "1ff374a09da94f421d8bace41f785af8", "e4253a540d0451b0ab154585917ff19a", "c152c446cdd34ee467b6b01128c0f24e", "ec44a581d5620788d42ca7379a231004", "9dc60e1c36862b4cfd25ba6ce72139b1", "475bf5ecafaff8a53b1d4b15a0d6dfe8", "a8b5583f8f70c1914918929a42358929", "1140ae10db63eb8152ab5434bdacf96b", "16e55b4f0d61a2d0225a5255f2c36feb", "08b2efc4e20274d5cffb0dd050f29b39", "ed596a9dcd5abaa751de8a0f59f5eb7c", "7ea89c9f571221b076343311402ab660", "f442a44df2916c4ca78c6837514b5106", "857745a08bce4e0b7ba43bc7a857ac96", "1bacc871d62b533f2545a7dd3d8fbefa", "98d511c0dfde9bf0b38c68ebee5b3d30", "ac68b0fa92befe7ca3794f604698d890", "166822bd94ab29bd0e82d04f6f810c58", "ab16426e9916f8fca42a8121c2efc5b0", "3ddb3e4cd940e70234c73a9321af38b0", "08338843692bf18421399815c740f7d3", "592fd824a5ee13bb94f1a028c29af4fc", "39be5bb7c1b651ae6f0f84435c32207e", "b283496d92fd91b4293c89c2e703814f", "64566678d734c080e76e879f3bda763e", "b694f85a0ccd1a61f2484e242df62ee7", "561fa0c3d31e80f67896351ffd0da5ab", "688af5cae1a66c246d151c3053ef26cd", "f240f7715457644805b82d0ac9f1d499", "f20e35ef1628d1a081449269f836e903", "24081106be74410c12906ba269789c7e", "56ca62d2c34185e19111089623c14325", "83fde1bd58b0de39e96ce040e8dc8880", "695707ab7c55234df2441b547cd80471", "a795657aed126a1791732ab34ee7657e", "ccaddd70b66adb3c0496935dc3e59ce6", "77104d56023c1355469bc0f608504382", "fe0fc0cd7032414347979a5d5f267645", "ed92afa13170a07e2e196de635a76460", "cbce2ac028fc14a1aa27584cc0f11a46", "76c7fc0cf841672f37246e244ebfcf1d", "c0980f89a3ba5143f2379ba1257ea3e9", "9ac6a7e41808ae11f17168dcb27018f3", "730bc2d2905f2f65b018ef4b3198f914", "9244a3d689de635c914b0c8e5cf5485a", "87e5bf48f1ca1ab712ab7d76c033d66d", "ac5ac6c03ac8e1fb7803e4d3b89cbc9e", "8b239c460d9b6c57f40543a931e60bef", "c30b3e1690f5a41fc01e6d8486d3d6df", "23ba0ab6ef7e55d7636eed4c47ad1fde", "10745f8797920902e2d6a0c9cce3a9e7", "99ba977087c457b965393b34b3987f84", "8e131c3fb6626b5ef8da4fad716df06f", "8b8c30d8542876c4e82d934d5713518e", "6d1b6c1f69ed3fac863e6278278f7058", "9a86f5dcf6419f127cbaf93067738fd1", "2cd8afe78f2f5e063e439ebd5ecd7aec", "24e98478eb2b841149fdae82c7b5809a", "1532472a3b7d1695e5c41732bd5e45b4", "28ccb31e96d8dcb3bf5c842ce57a0f0a", "b5c7608c255cc4004f1b003d5135b84d", "a618384cdb63e230eddcc36060e580b2", "deab20b43a533cc5385e4d68f941b40c", "736fb7bdc611adaf6478807673343e0d", "436323026dc72058a8b12b55ddf2ca89", "05cf7f447e7d486aa9f1a4b283aa94d2", "cbf608a87bd943316c6ed127f24d2c6c", "93b5c5744bdeeb64b616b21ff27e1049", "d7acfa1aadd62600b36b2d1b8884f4ed", "5adeadd223594ae091b824fb4f590190", "d27d35bbaa6d923d35462b297d3662b5", "f83430823303a0435423a30fbc37b348", "b502658cb147f9c1a3582d9756832e18", "c1860d97c64254a4546d40e9bd0cabb1", "0d79bff1761d22aafa94111b556f9d9b", "415dfb256f8be3720790b81df88d72bb", "ba3ae3a68ffcc38e87dc295d2f36b08c", "faa02b823458218145e5c53a31233703", "be41e8e32ffcdd9d4391e23c179c63ec", "999fc5eb1429c43c23df35e6082f8986", "d3956b91af2e42350f8eb01af8b62800", "8f0be293c6fb604a3c62783a865e7d1e", "2ddcf1603f45316b56216901230091db", "5f4d7b01da8f0f6eb3f1a8c0e0b98d14", "280814949313518f8a455d31af26c223", "f753c0a6dc006a89fed0ccea4b10039b", "3754077a2b47472adb30aee214eec9a3", "dafe35eca4175e499a255d0894b5e9a8", "a71e44ec8aa6fe9ab50164523a516fb2", "8cf49f03ead1e868433d1065c9976ecd", "d2c8b501076bfa1b6121f34e74103463", "7d0af646b61bf2fa577869bd253202ce", "4bd1a59c91b3d71350c2a8fabb0d27e4", "f3eb331559098ff8d0c13fedbf585948", "b3ea36c841e0f7c6643142d350266c01", "b6987f98e824b363c1b36abd29ca0fdc", "75638f506b6a176a14b5c35abd128da8", "12dfa1d5350eb5e55c469c6e384757b1", "73b598bdde90798beaaff7371baddbc5", "d7d4cc0056c6dace06311e1a47e49993", "91a84037bdb73099e6b7299ea87d72e0", "91e3573af761953ff4b77396b8c81ef3", "614a9061fb2d200666ad96f57a63fcb0", "db3365a4155e59381e4f9c7aeda1cf76", "297e1e00e2446a2ac5b2bbe3173ba826", "35e8a31698beb1319755e2147341abfa", "8624cf34b5b7651386e778ba1fdedb0f", "8a6d4379c84956e91bd815ca7e46830a", "5f6a07ca3f24f5508d4b524aa05c41d8", "2882ff23a2254fe709d9530a91e9122d", "f44e2083b85deefe90cd203f7695bfbc", "efea9ecbb1f55c100b0c8305e21fb7c0", "7bee64bc21a0f529e200b450249cc500", "7f86a0fac4ae0f3c0e09ea3ddb234d6d", "5ff370b4776743fcc1fee3f2342fc494", "72009ae97b78edd41529eb228b3680dc", "c83aea992ae8d992392e645d031eea1f", "005c69d384a0424614d301d512b39440", "e3e9e080975c518ebc775e0187ed8589", "b6076defcdfc9c75cf408c9e324e0aa9", "79cb0f6f0fd2f5492a03e7be9f6a6640", "8cf83414fd3cd6f6c49bae8f19502a9e", "8c04170bc4783c5fd0640301e7c7fc71", "4158d3442d3a7068317b73ff60a9341c", "1d9a8077754eefc295b105fe8abe5a70", "fb31b41b64bea01320b959fa4d0c746c", "1700d069a2e3eb34df67220adfbbff89", "2e76bf01bf988d81f29f3796dc7ab3d6", "635a4d99d876990a213d168f59919cf1", "606c893be82d606d8eb2e0e255e25249", "19c8603036609e1fde1fc2eb8cd87e9c", "28d8c46e95bef1c765483d33c8246558", "97a521d1357973ea943f740e78f76a2f", "5eb61c041867d1734cb64414dd8c5d64", "430d8326a12c3628b55606747498a255", "457dc4069ba1fa9b011770f05858a6f4", "2d94594467e92c31323b859d7c5c1f7c", "b9e704b80ed6fad832c6a0c7bd2f8924", "01b8f0e139f7746d0cf045dfbe556b94", "0e5332d7961311e3c01e28d051f6809c", "df1b3ba2dd67868b5f37207b3cd34963", "d0a8ec57556e3a3209630c2cf19c16d6", "28acee38fee5bbf6acb21f2f8bdc49f2", "cedf1d684302eb0e52950e0acaec515d", "89fa0c5baac0f35dabb84a94644c7fbd", "89f07b1123beaf63944beeab494dcfae", "dcbbd486bc245d5298939b7f5eff0ebb", "92d11adad75f786deb896eecbb65ea1a", "9d74ccd0cb0f9dddd4cf45f1a5058115", "21b3ad9503bbe8823365e03ca17f1499", "a6b6aa75a6f8f3014e6dc04d349a848a", "03e119f079a5cd82fa9da6f021f754d3", "e09c130d90c6fd35201c92c1a2b05f8e", "9792070dc015b2090c1dc25146da693f", "38699a58273ec6bbed5afce7de2d5298", "e3798da199316f56b72ebb29cf749638", "28b3c8b2f317b32eff3db219672609e1", "edc861b8ee1c0e40bb664a82d6a4907e", "fa0f3b027783ad4856557ee58de38abf", "bbf449e43ee69bff26bfc74cd493cd6b", "aaa609ef56bccaedd6b7d16709c4b1df", "28d3d2010ab891332e913f3be513afbe", "0d2e7ab27acb9dbd059ef081137d84ec", "1870d1b047c1326d0b0b5084ad292851", "50692f4666e9d3d4804a4ca33bc2dfe0", "33397d3625adb88f5785124197d87ab2", "8f5a28488998a1e70a08108c37c72ea3", "425effd4994c57e54cafe18a166481dd", "93e920430991ddd6c55566cc5fc705b5", "cc82271183d75dfd3ae5ced1bc051e27", "df97949ac5bb1c1bcd8e9e075d9ab51c", "b5b93c5a92dadba15ebaf7abc7217afc", "4fac4b33413a3209f617381b9fd7114e", "7b153dc6e95b4dea64d1e9e3450c9a91", "36777452f11d53b0fd95bdd47b50baf3", "76afeafe9b8de87f33223e550b58d9a9", "796e5bd39a42a17fad0ac4bd282b9646", "62fdd6d215d939acdf7b4e9bdb0984c2", "febc8ba6eb984ef7ecabf1282b849d03", "80a9f9e9dc3f25a14093d23394b1cb49", "5f3c5de1c11259390a7c58a9c763c9f2", "4a889de49265c240058d799bff4870f2", "2a6ae0456331d7d4772aa08ed655ce95", "4e089b642f6b6dd80ec99d31f28529e3", "048dc583da90a15deff5667ee8a600cd", "d32a3d405fb6e494174ac96426985e70", "50133f82435ce9d07b9fd26985bca17a", "ee612ae615011ffac155d18c7ac61920", "3ec8fa9684e3d902678035e56a49a568", "4fd027e980cdc190bd744b09d6fa86a6", "0d2f09f28bcee277209d311f04434421", "7e2195d67cbeaed26f1a0612496efc28", "530ebebeeaac9858b87c92a1ec8aadf9", "83af60f31a5032311bd0903eb0616be7", "1dbe2ab15d832876053413ac60bb66cb", "1c075d0d71de5af9ce38dd7ad6e6353d", "fd94d2daf8aae47b9f3f095ccb42b8f7", "df8f0034fd66584fa6f4644ec1833f38", "129b8d3af1cc6830aba3d55ce504455a", "d92c3e562fdba7c912127d4c90124411", "3232fd581936fa59709cffd1252c66e7", "413b0c564ca9591876d4707aab593d4d", "a96b1c1162f563a6bcca0df6ff6213fc", "db22cd3070499a569c79b63d31ed4a1b", "bdf36a604ed22d5bb334bf0da329dc54", "f9d9d312f9b292a9277dc736c4938a5c", "0036fe8c1f072a2e346fa30695e3bf26", "38ed83903fac65710c66bce71b17b5e8", "bbdfc485f93addceb08c462eb26df014", "f5ac7b77c09de8c403e4c3a98306ac0e", "8f8df3f0ccbab934ba6f98725612a680", "9a80ba9498dc5f0848bc98dbe0c238ad", "0b23b532366451cd75c86850251bd9cb", "656c0c484ca551fb57565315f477cbe2", "ff92b162861e6e4c435992c339a12b3b", "ed62a8ab1068630298bae44639dbad56", "685ae3895a93a12adbb1529b08b197fb", "84664c1d73d348f806cd5bba336940d9", "90d9e2d058d04c5078d6d2bd07cde79a", "432a22455d5e8e251b57ddb1bbfb2889", "8e368a45d8e2d151e1af4f9acd9a6126", "c377ea08c1ef06ec754ff7fd1845f5e0", "d891f0374aab3c97eef85fdc3c0b4d8e", "938207bdda31a9d5dc1a26a44e5ed59b", "3f05590693051b331a40cb6d6ba4414b", "dc7402e0cadeae49ef2612e1626adf68", "7ac746fe6081f079d111a1fd3d569984", "89f7026654518fd1e5326778843ce6fa", "69f9365896547c60d633202805b6d674", "43a8d0aa7ca07d705c78f05ed5f7e2e2", "e00594fb5eef7966479c77228d0ccbfe", "cce9bae33819e8f620a953f839b3a606", "d36180b9cbe0711a96f8d0c39ae9ae2b", "c1cf08ca3b024c94aa86ea8e047e2b12", "58c030213c114e2117085eec1be6de24", "3c2a552c6d0870a21f7581cd68a23fdf", "3052c72b91882b2f8c9992b119efe90f", "1d1f2587712cc6a66fd4a83c792a4c87", "17a82a01233b5821be85a1f150c62b33", "eda875e862d6fccaff7b82be2e7ec258", "5f68a47cb1d8bc5e661c2c53463abcbd", "9de9c3200566fa4a9a7b5e304353033f", "c591b19bf5f5702a0e58649fd1447600", "289b1a5265a8eb424d84e1ddb3ea64c2", "6e82d8e67939f8cdefeb62ad52dc530f", "60afcf052fd24222415a3b5abf5a71bb", "edbdc69777dc3bcc63f72d3cf431b8ca", "0b673a3900c7262ec38c59d41e044b10", "dd407a3acd4b33b1eead61d4537f1d41", "00d32ac153612e884119f8ff4decb89f", "9bcc0632e6e30b0f0fe5572f56209837", "4e557430821ba75d8f83fe4a5df5c5d3", "ad0818baf12ba5c6ab87f45dc69eea83", "e50d5915590373ff4476f20a70979baa", "3a588afe3cf10a2570e2aea33385236d", "99bf66a7606ddc48fe10c548a7266b95", "cbf1cea7ebd94f8ff5017588e02a09c0", "cc1cb3f140f1fb0aa40e4fca97b84ed3", "8098bc29d050beeb1eaa214769f94d1f", "65c992516924cc0b030b59172129487b", "42b5e9111b2a7b7b7c524ec381e095bd", "dded5d6a245997b2065170a4e2403d22", "f4002196fad1bcf85aa420df83fe4539", "8cba74d1205c0e120d9de713442a426b", "e9cfe4fd5b0ed744c1c175b67908e682", "de270664698292bf11a276b54d242e5d", "5d01a8f86b1a4ed04853311b12935df3", "c994087bb30ec3c2a30e38905176f11d", "1722d4f8a2070130dc258eba29c0a1ad", "c82d962074548f8b6e21fc4848284a91", "8a91cfdad0f1ac911738eb2de5bacd83", "d8a365acecbd3b65f6f63ad517849e88", "0dcd4aaf9e437db2154d4640a8b125f2", "622e4ac0c6005accf60999c5d04128fe", "99651e8a2e5508a1c86e104864cf4154", "878a6347d0a923d369a1a200f982c6f5", "f97b18c6142302b06110752a0b682cac", "3b33c244ac3cd321f1c54139c2d28767", "9309cbc94b3bf39e09b58c5a8fe49c50", "520500817b3f0dba2b22ef9b0d2cfe33", "cbe837b576f1ba36ff906f22f5b93a73", "9879854f2472cedef1a0768fee8d24e6", "a1fff77dcae5eea7606bd558993eef49", "ac1ae76898c8e22840df32160cc848a2", "86ecc0f809de9efb7122b98512cff1c2", "6fa47f6dde0ad1a8fa8146f9377fb12b", "325120b9ee8238192a5fd2d14ad55e7f", "0aa8c45acc40111990d6a83a7659a055", "f67c024e588d7ddbe60090cd2ff3b597", "6a753e4dc7520cc92a498e72faefc9f4", "f58d5f077b724c2bd1d85ba455236898", "a58981868cd43a6271637bef23f6e17a", "dd328cb424cde39b42bb940635d2e27c", "d5446db611efcda2e85eb0cf1b7e090d", "4c35af64398a8a07c83f54388be3a9a4", "361c4674079039958e669ca4708a3be3", "0554b324522e7e8093b2fb7530169431", "e39432e2063e89a7ba9c4f82d785c19c", "8b426ed849467fe35321bbcc99d59a3c", "2d529edf4a96508ebbf8f1a003edfebe", "c88ba2333ee18fd8575759c389849f33", "194439b190af2b293d88302cb15f2c19", "0d35aa16b4a4763f2dc1a1c529732051", "09ee3517bcd6ab14f8f62504e4662d75", "f9d6e6b2a847b899c737f803ec46de42", "40cbd632dcd3d5bbf49af29df7098ec3", "194268e5013106abf39f9d16941106c0", "753c085d024b227a70d14006e34ef082", "51f94e23d610ce8262e578b742ce252b", "426f08d2c8a51ed7cc6a6261e07f6591", "1a679b1b21da40449f844f22f6b77e7a", "98afad418e900e6bc76c59864a48d70c", "2d9695ca62863502a0dbeff0b72e8c22", "8f8540dac4b9e8b2f25cdaaecb713bc8", "473d24d82c2a85527f71332017423cb8", "bea0b59174214fba45952dd9f6a297a8", "0f9c6d30509c6380e58b750ac87ed755", "bde4c568dc69fc7354b0dea1f3919e97", "0c2dc1dd8e1d18694969a6b12521e5fb", "5d265183cb1fe7530e1238cb2e6ef308", "4b990ff694ac73e007f75ae58f1ca1d7", "67638d23268492f0df38ae8904ceadfc", "d5de5ebf8421436c59391d4029abb8fb", "cfd042f11d5762dbcd1381b09f6d39f8", "0f0a4799cfe364e72b5bcefc97e9522a", "38c382eaa1dfc76df7ec9e677a58f827", "c5025dd2c37c63f321612341039455a0", "e2032a8f84752327b9cc5ebb0bddcc6b", "fe349b574858f62e82f5dfc0fec7b78b", "b6b11cbf1c9cebf3523ed8b84448980c", "74eeb7d1651af912bff1a7e68f35818d", "d4a05536f4a91e9becaa7b81e99fa67f", "0ed80334a26de1b616669468808e3da0", "370028bf3cafdd7351683c8d37bf8d6d", "97527efde9d45589ff43ad2ecb614ab6", "5eae1c40d94f3e9a966603dc0d79a6b7", "4e80d453e61305d88943bfe41f81828d", "a3c3cce9e398ccc6ab873fa2f2f7de7f", "deccb24524bc0e6b805f3f37ea17f4e0", "23e67e7696b2e7f708f8c59913447557", "c5bfc0f6f655cc35b0c93bfc0548c1e3", "51b70041338b1295d851eb017e0e12d6", "788b04b6e0d3ac9e66e294c8f795433e", "3f0f44ede463201537a13e44ee15fe91", "fa8304e0ccae4c4711ae9f7e9784c466", "b4c560ae8163daa0c4204da1477476db", "56494e807bc15665e6db12520868e7fa", "60b5aadda17b640135feb88275e2b25a", "01645def7e93ebaa52112d414ac52ad6", "68353553c49eba7c40739b5d4c16363a", "f4420c212f128ba87fe7fcb0df21155f", "70568d0e5248e4e2a0489b3f391397c1", "6a61ceb6f4dc11a3f3ec29742957678d", "2b55deac365be66eed4e3532e58213ac", "a8502975c60d03e04b5e149969b4543b", "70068c9a38b6beddf80fbbf5b8d6b102", "bc180c3e30c7692f10e93e6dfb1d7ee1", "a8c8bf763172e2a69c4c59ad2b941c7c", "5e9a9fcf9e2b8ab22b0d7ec60fd68575", "e52fc6d0f3e656c2210da13b9d2fb655", "fc5483f13afa29d036d83bd5d4030e5a", "576ab30d2bbc1e86f443efac682faacb", "d0abe9156810b66c593fa92e8d021947", "8801101fb05486692d44e9ada8617632", "7f818ceb8030955a148b05237efca01c", "b01f095890f6963960915c2252eeda62", "14ebf27b1c0099f66aa789df9792db02", "48346dc1dbbe30c81e1d0e4e8955a3c3", "3064d5acb4d92219b5268c80b3b58456", "265b77199dba765a127a94e49902864e", "ff0e92024a32debb68de958e0bd88de2", "f5b5cc8cb4a5481661cb89d07c29cde8", "5073ac22ea7c9c9d3b8646b2c4838a77", "a2e91f6f86f5f664a24c320ff4a5adef", "0c397c34a0a5616781148b76aff331c2", "6f4197fef1da6acb1e9c92c16cd5db8c", "dac95b2bd80e731d1ee135d71970ed55", "aa62c4ef9c3be7a06cfc10f58fb09a5d", "ee12b9aa8d65788823e28a24853eadd0", "cd3b735709b7facdc7e803470247a54f", "c87078bbaf1bc097e332f2a35c82e43c", "de5aacf140d4e529f0378174efa05d8d", "f3b5852c0746c990365ae2149f8f868d", "2966195d3b2b7e6624169ceef2a8c21b", "7abbf56256b30946b823387a28bbf64d", "94cac2d83db13ed22f191a2c902a3e43", "41faa1e6f7263059866f5bc707187d7c", "e2fdfc867adb1f30b0273053477ff8a1", "61e7aa642b31a16e56260718571104e3", "434b0f547c4e5614c28c25128cab0442", "ce1e767ca2c2efae2fa4588687af212b", "7eab179829c87f6d92329563227fb7a8", "f5441c49c4953673f48e251207d38849", "ba69777fa3709d583cda14fa9ce814ef", "28d44da79dd9b9466c84dad61bd0280f", "265d62d578b108c374bc84c770eabc23", "947315579f69d2d7721523f75721e449", "f303f858eeee804f170062192a7ff0bf", "827059f40905fc07facb92b4823cbedc", "cf2cafa22981739d5f89d340bc4204cf", "a93a7a1295b8cc32b876d3eba29b435d", "cf017e7e59ff4b1809d0cf41bfbd3eeb", "53a04130c3db2c0b67c99904fdd5ec30", "defd6227a567c9651cc1232df699cde3", "a7539a4a645c670cdaa9de91c8d00782", "bcd5ee994fbc37d4c1adeea688af0e11", "83d9e58336fe6be3f5475b776d61b2b0", "e11a1735bdb1c292eff776b57e572226", "7c38e6fc7aae648c9f15e6bfbbfa3518", "f3e96684f69be7807fb8e48d6ec0142e", "ae761f10869eb081f28c86fb5bda77e0", "ca6d168f2f8c53a141de6c008aaf0776", "785836d67bd92fa9385a3488ede3fc4c", "af289a0854c8239d5ad2e6d50f862c14", "8d5d6843fe75f49be5b9462e1f071681", "441e13341f96a7b01e5437e19764cd59", "2308c6ef75189aeee74c2a17f7004e75", "c452c24095e7cd358833ab888105ede0", "37c16b693ecec7337df1b38297f96142", "fa1439a167e131a6ff33b4787c56709a", "2c15e2b89e0cf1eb95a4bc19d70c0bdb", "282268339e3d54b8fc0aac0a0c1f14ed", "69ddecc42f74136aecba3e1c16337d23", "023e7e5ef361c4bfd0fab514c48e4d2e", "d7cdaad0099cd875aede2989393e884a", "abdeda3513c60f90bd9d6d0a6d3965c3", "c04eb9f9371c30819fb6e002ae263e8e", "c43c6144f6ae83c1aa2add93ae259fe1", "33e1035f640ce085c1c2610eda954dbd", "b064090566a02c883f5dd9bbe78129c4", "65d69f4bfc616971344fb6b66e09280c", "022fdcad5c96519039c1ca61a80e897a", "6be491aa45dab6df27ab0a139806736b", "6bdd08a752191d3f6ad1a09827db9653", "7ff23898700935e8f10a6c070c2412b7", "fcda47227d98e41d039fb69d203eca47", "447b11babc54cd7dfcc883a7544ad9be", "d437bea4a718783c17bbca17d6319f1c", "b74d167bd5ae2e530b67889efd5b8455", "b2a8c5a66506eb120412d937116699fe", "66cd5fb60b09970bc23c7f12f6e7eba1", "4d4ba33143e27c5a235cb5fc07346323", "97e3852a3d823d4dedc26af1db514973", "87774a0bfe29fedee2e2ddba71860622", "fd8294f244eb07817242ee651e180a05", "3e9866089be1c4dc1f3b22092c4da673", "abc7c5bc3aa057717a66d6df49b7f0dc", "07bddc4584dbbd27e3440b1b2807984c", "e4a8effbde0a9233a3fc600644547c53", "5549ca3f1d7c1baa8f93144601425001", "1d966d837a5a6c9a7168fb18505c0df5", "a5ba9e73eac0e0a7c670b76b04494987", "2cbe311ae20930b6730c780234592dbc", "dbd6baf73675b2ce23d1ea7eb01ad206", "7e1e447389e685d4f02599849f83e90b", "4b767c99f1728b96e6fdee60dcda841d", "2d7a3c2a41bf587a12947d5a4d604f4a", "3540074ff2e128110b473362585f1534", "e537dd672173147d1b96ed2dd7a580a3", "bf58d750474cab51c0256ec6e882f1f8", "2b418ec7ad6321e4b4bae8f5eef273f6", "a02cdccf1100b0ae32a07043cefa264f", "f4844c7446e17b737c8f67ab7c1c9d73", "8f8668b60b261a9cade8089d1456b0ef", "72a0063bc409e33d85b5475f8169fb24", "8bce16bea9c1e2bd400cb8e2dfb7152d", "bd09fe3a4a38029762fe209f6a8d3136", "897557346a50ea1be4bb3234a83e97e8", "431ccaf9e449299820dff19fd6243c91", "5404d42326c58d625745ddf248135035", "91b455ad88e5e3fa7123fcc88ba77d76", "388a986453d70cbeb9e26256e3068326", "4190600b3cab74eec65415e2824fcea0", "80af2a2b15926a6fa879af553ef7498a", "dba3b73dd7e595672bca033f88d59f96", "4807eb85235fe852e76e2fa28c91e55b", "706a81d192ca9826cbfccc6ef6519a7c", "42042c795c02f0bd16042b06cd4aa8ed", "5a1681d2b32c11c6979fd8f1aaa3c0fe", "409c65cf0d512ae1d1a525f656b9cd1e", "9dfaa3a69357e43630ca614686ba2696", "ad4e29978011bc1aca7975c921b7e890", "427f192bdcf948adb5447a1457531cc5", "ef9a6283b2aea7bdffee117bd70103db", "039df1873d60852f07e3fe2dc201ed80", "7bacc613a22842409087ec7510d69b12", "927f28e4de2609013d7ce4b5c65d577d", "3dc2fcca3aff04984541a4b62d72100d", "48404f1e44a2042465b5d189f2dab118", "986cb2f034dd2cc6ef278a4e2baf1b92", "960b3d760c6355b112d718e51de68d2e", "cbf8da9ba88b051d431b5cad9f247f16", "bd228dea0cf1f76fdbe414b210204328", "8832012af9c2254e0a40342bdf5bc4ae", "6e9e014b0b28bb53d990d743c019ef8b", "fa9396da42bd00368996f7a0b2fc5bd1", "60430df921b53dcb92be7273f83dd67a", "5e187060d1972c284d2ac6eb0206cf8f", "9b7794a80d82dbbaa33333f1e42cf80f", "d75a85dec3b8788c0856e33076e7db32", "c4345a16d6d070dc375177fbe8fcf5ce", "dc45d9ad63992b95f81bc91a962033b3", "ecd9f3390cc4c7fd948778c80f4c0ef0", "8a0fc1d2850c8984ddd51f7da934a98e", "ce2c5d2ef98a27353af0a715f0a27c92", "efd456dd6b72ca61e1a638b8bc9a000f", "71ad19d1b8a10d99799a7bd6387d1167", "ef9f68d924c53b46470d5a59c5ef309e", "6966f1c1a8df73d334cbba2efb072416", "49fe47ec399e3221953e0c8d34457436", "f2ddc7ce56adaac062b1067f385990a8", "ddbd0c0faebe01325dd5af855f71858e", "0b1130fb1181108040058df59929bdbb", "4640fa261ff65d5eb26d05aafae3633d", "aaae8ea3c322cd539b97cabbb5ffacb8", "abb606601125523fde596448c038b868", "60c8504f768c72941e20b8ffbf3051ec", "81b92c11c55636ab6a9d35cc0c07cd3b", "2744f2141d903fc5e7df709f9351820c", "6478ad0b09b71c49fe2af1bea36f0edc", "4586d316882a0fa6f654008caffe460a", "15c0142bfcd6aedde134d3c9cd3dbc01", "ea5f8cbe49fe21fe9797ee532802f32a", "87929747d1624abdc701995e7490718c", "6029469a4aa1e2726723b3892e2dddaa", "93c021c22496931aed5a4ac681b42c9e", "4b59d016e18eb4a3e51c1574160f960f", "d63b7474edf4a0198a0e27025e71be6a", "4abf9b7a4a13effc28de67634b729560", "910e4feaa1b28fb787d91bee0d1fe9b5", "5725ccc400cdd10c0b2ef95eeb475417", "ed2238e6e27700dd97ccbe40c2001ba8", "19b48c6c25f0537a6dea5738782cd4bb", "4fbde41334a17689f364e048846895df", "f4b515efa85cfa5148f18e6531c7ad55", "5a7fd74b1bb136549a541a2ff317bd82", "be8bc37419d243708fa1c3aea0d0ec90", "800a55e48c9e856b6562a6f6cfc64417", "8dcd6aacf576be9dcc42a1fe49d80330", "a6bc5ab10fd06d8afe159b01b2bd0c11", "a71cef48e471a4241c8a3c10a3474f9c", "8b1bd07b77ecf1f47807db3923d3237e", "1ddd94be8266f5894f6639855c462037", "4496ae33216f24b04018d4b9010e6c07", "a74fdc7cc0bc6c7c47054e46ec902c34", "a74fdc7cc0bc6c7c47054e46ec902c34", "b8393f91cfa41d19eac28c73dd64dd8d", "fa77e3fc2c0cfca7e333e59a2e5077a7", "46dd805e68dbeee98ee7c5c387330426", "324d2f74a76ff86ac3cd0270a036368d", "d8a23702bbd122dc9f111fdb8ce98b95", "307f167c0d49e0f2a6f6c759d05663a4", "eaf1aa995ce9ebe1c80b4843c05e1648", "196410642c46d1770d4013a6a28b5913", "7dbefac6407b55ae38c032380ff116d7", "417e27d92c71788a8bec5e148deb4fbc", "e13d7d1c544ff8d25b0e091a70f87ac0", "2a64179b5428b5bff4cc41414409aea5", "7a40638f340c6d7f6daeab627e758163", "f4aacb199353f8edc7a62dc56822804a", "a4ce6cb190513d9329824ed79a2f55f2", "c1d767d5d376189302d4d2ccabd0b640", "8b0885cd26c9cd011ffd4a7d3fb26587", "bcfeff5abf59778c3ed60eaa6f7dc73a", "253e3ab4e1be2d850297253b34f641cb", "7a13e897f08ccc079762d82485fc2ca7", "d37b67f3144430cb6cb3b515f7a0c573", "dc69198f8e30a18fc749b922a1b8d01e", "ac1cc640a675a525869d64f76c021043", "9527007d81468817687c73c250afffc2", "f8f8c67383e3dfde8d1ab50d1ec70b45", "e5811af40272b9205fa6f47c3085703c", "4f0ddedd766e811678166c8a3200d061", "aba1a285464ebac3f238c6006595ebb6", "72d741a19ca8ad3624624e18e0d14955", "0de43234bbabcdf6a807a0f5fb137551", "90a73db45e6c70455c8c232de47a0b1e", "229be5500fb030f0c2caa3686d1c59b9", "bfea9f81e433a95302c5d678414a1b8e", "1614af09a845b59f3f2a7df4bc9c777d", "f7906bbcc2c6138e775b00bcfebe15d5", "e6aa1eef4303c807aec49640cc9190eb", "78616ffa7454f28f9c2e011ee54f79fc", "45ffbf78947490b3509b94509063aef3", "cbd01506878899734ebba3e0b55f7f0b", "6e760148670fa5e2b9345ddc6410039b", "64410bc70992b2306283ab3195831c02", "0cf1890d9e752316ed849bee65de0083", "92679e326eebd078aeb398fd3663f30b", "3feab863e0b4fc40dec42a6dd5115ba6", "75c5a1a27687f7102cdf1a55b142d0c9", "5573a602065fb28bea84763f5dbc2090", "fe8d9ef0ec50990dac6c773509e3b945", "0bdc03e7ad971b94f5968970fdff332f", "3b1c832ea867b7855bc06469da1f533d", "35194d052cf9a4db9ab424f9351333e1", "913d5b4829ae43d857badf20c65d34ea", "797d0fed2aaea4076d0806a3577fe2dd", "ebad3116bd9c2b6b7aa827018a23e3d4", "1d6a51f2b7a25cd05297e837ea450051", "6a4376311cb7ffafd980d1d84c85f2b7", "fc4d5fef644ac465cb7762744fc05dd3", "6f7980f236103b433c35fdb214905e31"])

HATHI_UPLOAD_INDEX = {}
with open(os.path.dirname(os.path.realpath(__file__)) + "/page/hathi_upload_index.txt", "r") as file_handle:
    for line in file_handle:
        line = line.strip()
        if line == "":
            continue
        if "_" in line:
            basename, hathi_id = line.rsplit("_", 1)
            hathi_id_prefix = hathi_id.split(".", 1)[0]
            HATHI_UPLOAD_INDEX[f"{line}.pdf".encode()] = hathi_id
            HATHI_UPLOAD_INDEX[f"{basename}.pdf".encode()] = hathi_id
            HATHI_UPLOAD_INDEX[f"{basename}_{hathi_id_prefix}.pdf".encode()] = hathi_id
        else:
            hathi_id_prefix = line.split(".", 1)[0]
            HATHI_UPLOAD_INDEX[f"{line}.pdf".encode()] = line
            HATHI_UPLOAD_INDEX[f"{hathi_id_prefix}.pdf".encode()] = line


def strip_partner_urls_from_aarecord(aarecord):
    return {
        **aarecord,
        "additional": {
            **aarecord["additional"],
            "fast_partner_urls": None,
            "slow_partner_urls": None,
        },
    }


# 004_lgli_upload_hardlink.sh
LIBGENLI_LIBGEN_THOUSAND_DIRS = set(
    [
        2473000,
        2474000,
        2475000,
        2476000,
        2477000,
        2478000,
        2479000,
        2480000,
        2481000,
        2483000,
        2484000,
        2485000,
        2486000,
        2487000,
        2488000,
        2489000,
        2490000,
        2491000,
        2492000,
        2493000,
        2494000,
        2495000,
        2496000,
        2497000,
        2498000,
        2499000,
        2500000,
        2501000,
        2502000,
        2503000,
        2504000,
        2506000,
        2507000,
        2508000,
        2509000,
        2511000,
        2513000,
        2514000,
        2515000,
        2516000,
        2517000,
        2518000,
        2519000,
        2520000,
        2521000,
        2522000,
        2523000,
        2524000,
        2525000,
        2526000,
        2527000,
        2528000,
        2529000,
        2530000,
        2531000,
        2532000,
        2533000,
        2534000,
        2535000,
        2536000,
        2537000,
        2538000,
        2539000,
        2540000,
        2541000,
        2542000,
        2543000,
        2544000,
        2545000,
        2546000,
        2547000,
        2548000,
        2549000,
        2550000,
        2551000,
        2552000,
        2553000,
        2554000,
        2555000,
        2556000,
        2557000,
        2558000,
        2559000,
        2560000,
        2561000,
        2562000,
        2563000,
        2564000,
        2565000,
        2566000,
        2567000,
        2568000,
        2569000,
        2570000,
        2571000,
        2572000,
        2573000,
        2574000,
        2575000,
        2576000,
        2577000,
        2578000,
        2579000,
        2580000,
        2581000,
        2582000,
        2583000,
        2584000,
        2585000,
        2586000,
        2587000,
        2588000,
        2589000,
        2590000,
        2591000,
        2592000,
        2593000,
        2594000,
        2595000,
        2596000,
        2597000,
        2598000,
        2599000,
        2600000,
        2601000,
        2602000,
        2603000,
        2604000,
        2605000,
        2606000,
        2607000,
        2608000,
        2609000,
        2610000,
        2611000,
        2612000,
        2613000,
        2614000,
        2615000,
        2616000,
        2617000,
        2618000,
        2619000,
        2620000,
        2621000,
        2622000,
        2623000,
        2624000,
        2625000,
        2626000,
        2627000,
        2628000,
        2629000,
        2630000,
        2631000,
        2632000,
        2633000,
        2634000,
        2635000,
        2636000,
        2637000,
        2638000,
        2639000,
        2640000,
        2641000,
        2642000,
        2643000,
        2644000,
        2645000,
        2646000,
        2647000,
        2648000,
        2649000,
        2650000,
        2651000,
        2652000,
        2653000,
        2654000,
        2655000,
        2656000,
        2657000,
        2658000,
        2660000,
        2661000,
        2662000,
        2663000,
        2664000,
        2665000,
        2666000,
        2667000,
        2668000,
        2669000,
        2670000,
        2671000,
        2672000,
        2673000,
        2674000,
        2675000,
        2676000,
        2677000,
        2678000,
        2679000,
        2680000,
        2681000,
        2682000,
        2683000,
        2684000,
        2685000,
        2686000,
        2687000,
        2688000,
        2689000,
        2690000,
        2691000,
        2692000,
        2693000,
        2694000,
        2695000,
        2696000,
        2697000,
        2698000,
        2699000,
        2700000,
        2701000,
        2702000,
        2703000,
        2704000,
        2705000,
        2706000,
        2707000,
        2708000,
        2710000,
        2711000,
        2712000,
        2713000,
        2714000,
        2715000,
        2716000,
        2717000,
        2718000,
        2719000,
        2720000,
        2721000,
        2722000,
        2723000,
        2724000,
        2726000,
        2727000,
        2729000,
        2731000,
        2732000,
        2733000,
        2735000,
        2736000,
        2737000,
        2738000,
        2739000,
        2740000,
        2741000,
        2742000,
        2743000,
        2744000,
        2745000,
        2746000,
        2747000,
        2748000,
        2749000,
        2750000,
        2751000,
        2752000,
        2753000,
        2754000,
        2755000,
        2756000,
        2757000,
        2758000,
        2759000,
        2760000,
        2761000,
        2762000,
        2763000,
        2764000,
        2765000,
        2767000,
        2768000,
        2769000,
        2770000,
        2771000,
        2773000,
        2774000,
        2776000,
        2777000,
        2778000,
        2779000,
        2780000,
        2782000,
        2783000,
        2786000,
        2787000,
        2788000,
        2789000,
        2790000,
        2791000,
        2793000,
        2795000,
        2798000,
        2802000,
        2803000,
        2807000,
        2808000,
        2811000,
        2812000,
        2813000,
        2814000,
        2815000,
        2816000,
        2818000,
        2819000,
        2820000,
        2821000,
        2824000,
        2825000,
        2826000,
        2827000,
        2828000,
        2829000,
        2830000,
        2831000,
        2832000,
        2833000,
        2834000,
        2835000,
        2836000,
        2837000,
        2838000,
        2839000,
        2840000,
        2841000,
        2842000,
        2843000,
        2844000,
        2845000,
        2846000,
        2847000,
        2848000,
        2849000,
        2850000,
        2851000,
        2852000,
        2853000,
        2854000,
        2855000,
        2856000,
        2857000,
        2858000,
        2859000,
        2860000,
        2861000,
        2862000,
        2863000,
        2864000,
        2865000,
        2866000,
        2867000,
        2868000,
        2869000,
        2870000,
        2871000,
        2872000,
        2873000,
        2874000,
        2875000,
        2876000,
        2877000,
        2878000,
        2879000,
        2880000,
        2881000,
        2882000,
        2883000,
        2884000,
        2885000,
        2886000,
        2887000,
        2889000,
        2890000,
        2891000,
        2892000,
        2893000,
        2894000,
        2895000,
        2896000,
        2897000,
        2898000,
        2899000,
        2900000,
        2901000,
        2902000,
        2903000,
        2904000,
        2905000,
        2906000,
        2907000,
        2908000,
        2909000,
        2911000,
        2912000,
        2913000,
        2914000,
        2915000,
        2916000,
        2917000,
        2918000,
        2919000,
        2920000,
        2921000,
        2922000,
        2923000,
        2924000,
        2925000,
        2926000,
        2927000,
        2928000,
        2929000,
        2930000,
        2931000,
        2932000,
        2935000,
        2936000,
        2937000,
        2938000,
        2939000,
        2940000,
        2941000,
        2942000,
        2943000,
        2944000,
        2945000,
        2946000,
        2947000,
        2948000,
        2949000,
        2950000,
        2951000,
        2952000,
        2953000,
        2954000,
        2955000,
        2956000,
        2957000,
        2958000,
        2959000,
        2960000,
        2961000,
        2962000,
        2963000,
        2964000,
        2965000,
        2966000,
        2967000,
        2968000,
        2969000,
        2970000,
        2971000,
        2972000,
        2974000,
        2975000,
        2976000,
        2977000,
        2978000,
        2979000,
        2980000,
        2981000,
        2982000,
        2983000,
        2984000,
        2985000,
        2986000,
        2987000,
        2989000,
        2990000,
        2992000,
        2993000,
        2995000,
        2996000,
        2998000,
        2999000,
        3000000,
        3001000,
        3002000,
        3003000,
        3004000,
        3005000,
        3006000,
        3007000,
        3008000,
        3009000,
        3010000,
        3011000,
        3012000,
        3013000,
        3014000,
        3015000,
        3016000,
        3017000,
        3019000,
        3020000,
        3021000,
        3022000,
        3025000,
        3026000,
        3027000,
        3028000,
        3029000,
        3030000,
        3031000,
        3032000,
        3033000,
        3035000,
        3037000,
        3038000,
        3039000,
        3040000,
        3041000,
        3042000,
        3043000,
        3044000,
        3045000,
        3046000,
        3047000,
        3048000,
        3049000,
        3050000,
        3051000,
        3052000,
        3053000,
        3054000,
        3055000,
        3056000,
        3057000,
        3058000,
        3059000,
        3060000,
        3061000,
        3062000,
        3063000,
        3064000,
        3065000,
        3066000,
        3067000,
        3084000,
        3085000,
        3086000,
        3087000,
        3088000,
        3089000,
        3090000,
        3091000,
        3092000,
        3093000,
        3094000,
        3095000,
        3096000,
        3097000,
        3099000,
        3100000,
        3101000,
        3102000,
        3103000,
        3104000,
        3105000,
        3134000,
        3135000,
        3136000,
        3137000,
        3138000,
        3139000,
        3140000,
        3141000,
        3142000,
        3143000,
        3144000,
        3145000,
        3146000,
        3147000,
        3148000,
        3149000,
        3150000,
        3151000,
        3152000,
        3153000,
        3154000,
        3155000,
        3156000,
        3157000,
        3158000,
        3159000,
        3160000,
        3161000,
        3162000,
        3163000,
        3164000,
        3165000,
        3166000,
        3167000,
        3168000,
        3169000,
        3170000,
        3171000,
        3172000,
        3173000,
        3174000,
        3175000,
        3176000,
        3177000,
        3178000,
        3179000,
        3180000,
        3181000,
        3182000,
        3183000,
        3184000,
        3185000,
        3186000,
        3187000,
        3215000,
        3216000,
        3217000,
        3218000,
        3219000,
        3220000,
        3237000,
        3240000,
        3271000,
        3272000,
        3298000,
        3299000,
        3300000,
        3307000,
        3319000,
        3320000,
        3321000,
        3322000,
        3323000,
        3324000,
        3325000,
        3326000,
        3327000,
        3328000,
        3329000,
        3330000,
        3331000,
        3332000,
        3333000,
        3334000,
        3335000,
        3336000,
        3337000,
        3338000,
        3339000,
        3340000,
        3341000,
        3342000,
        3343000,
        3344000,
        3345000,
        3346000,
        3347000,
        3348000,
        3349000,
        3350000,
        3351000,
        3352000,
        3353000,
        3354000,
        3355000,
        3356000,
        3357000,
        3358000,
        3359000,
        3360000,
        3361000,
        3362000,
        3363000,
        3364000,
        3365000,
        3366000,
        3367000,
        3368000,
        3369000,
        3370000,
        3371000,
        3372000,
        3373000,
        3374000,
        3394000,
        3395000,
        3396000,
        3397000,
        3398000,
        3405000,
        3417000,
        3418000,
        3419000,
        3420000,
        3421000,
        3422000,
        3423000,
        3424000,
        3425000,
        3426000,
        3427000,
        3428000,
        3429000,
        3430000,
        3431000,
        3432000,
        3433000,
        3434000,
        3435000,
        3436000,
        3437000,
        3438000,
        3439000,
        3440000,
        3441000,
        3442000,
        3443000,
        3444000,
        3445000,
        3446000,
        3447000,
        3448000,
        3449000,
        3450000,
        3451000,
        3452000,
        3453000,
        3454000,
        3455000,
        3456000,
        3457000,
        3458000,
        3459000,
        3460000,
        3461000,
        3462000,
        3463000,
        3464000,
        3465000,
        3466000,
        3491000,
        3492000,
        3493000,
        3494000,
        3512000,
        3539000,
        3540000,
        3541000,
        3571000,
        3592000,
        3602000,
        3603000,
        3656000,
        3730000,
        3731000,
        3760000,
        3761000,
        3835000,
        3933000,
        4017000,
        4018000,
        4046000,
        4047000,
        4048000,
        4049000,
        4050000,
        4051000,
        4052000,
        4073000,
        4074000,
        4075000,
        4107000,
        4108000,
        4139000,
        4140000,
        4146000,
        4147000,
        4148000,
        4152000,
        4169000,
        5044000,
        5096000,
        5205000,
        5206000,
        5313000,
        5314000,
        5370000,
        5371000,
        5407000,
        5408000,
        5439000,
        5465000,
        5466000,
        5467000,
        5468000,
        5488000,
        5489000,
        5490000,
        5491000,
        5492000,
        5493000,
        5519000,
        5520000,
        5521000,
        5550000,
        5551000,
        5552000,
        5553000,
        5567000,
        5568000,
        5569000,
        5570000,
        5571000,
        5572000,
        5573000,
        5574000,
        5575000,
        5576000,
        5577000,
        5578000,
        5579000,
        5580000,
        5581000,
        5582000,
        5583000,
        5584000,
        5585000,
        5586000,
        5587000,
        5588000,
        5606000,
        5607000,
        5608000,
        5609000,
        5610000,
        5611000,
        5612000,
        5613000,
        5614000,
        5615000,
        5616000,
        5617000,
        5618000,
        5619000,
        5620000,
        5621000,
        5622000,
        5623000,
        5624000,
        5625000,
        5626000,
        5627000,
        5628000,
        5629000,
        5630000,
        5631000,
        5632000,
        5633000,
        5634000,
        5635000,
        5636000,
        5637000,
        5638000,
        5639000,
        5640000,
        5641000,
        5642000,
        5643000,
        5644000,
        5645000,
        5646000,
        5647000,
        5648000,
        5649000,
        5650000,
        5651000,
        5652000,
        5653000,
        5675000,
        5688000,
        5693000,
        5694000,
        5695000,
        5706000,
        5707000,
        5906000,
        6346000,
        6347000,
        6348000,
        6362000,
        6363000,
        6383000,
        6384000,
        6402000,
        6403000,
        6404000,
        6405000,
        6406000,
        6427000,
        6428000,
        6429000,
        6430000,
        6431000,
        6432000,
        6433000,
        6434000,
        6435000,
        6436000,
        6437000,
        6438000,
        6439000,
        6440000,
        6441000,
        6456000,
        6457000,
        6458000,
        6459000,
        6460000,
        6461000,
        6462000,
        6463000,
        6464000,
        6477000,
        6478000,
        6479000,
        6480000,
        6481000,
        6482000,
        6483000,
        6484000,
        6485000,
        6486000,
        6487000,
        6488000,
        6489000,
        6490000,
        6491000,
        6492000,
        6493000,
        6494000,
        6495000,
        6496000,
        6508000,
        6509000,
        6510000,
        6511000,
        6512000,
        6513000,
        6514000,
        6515000,
        6516000,
        6517000,
        6518000,
        6519000,
        6520000,
        6521000,
        6522000,
        6523000,
        6524000,
        6525000,
        6526000,
        6527000,
        6528000,
        6529000,
        6530000,
        6544000,
        6545000,
        6546000,
        6547000,
        6548000,
        6549000,
        6550000,
        6551000,
        6552000,
        6553000,
        6554000,
        6555000,
        6556000,
        6557000,
        6558000,
        6559000,
        6560000,
        6561000,
        6562000,
        6563000,
        6564000,
        6565000,
        6574000,
        6575000,
        6576000,
        6577000,
        6578000,
        6579000,
        6580000,
        6581000,
        6582000,
        6583000,
        6584000,
        6585000,
        6586000,
        6587000,
        6588000,
        6589000,
        6590000,
        6591000,
        6592000,
        6593000,
        6594000,
        6595000,
        6596000,
        6597000,
        6598000,
        6599000,
        6600000,
        6601000,
        6602000,
        6603000,
        6604000,
        6605000,
        6606000,
        6607000,
        6608000,
        6609000,
        6610000,
        6611000,
        6612000,
        6613000,
        6614000,
        6615000,
        6616000,
        6617000,
        6618000,
        6619000,
        6620000,
        6621000,
        6622000,
        6623000,
        6689000,
        6690000,
        6691000,
        6692000,
        6693000,
        6694000,
        6695000,
        6696000,
        6697000,
        6698000,
        6699000,
        6700000,
        6701000,
        6702000,
        6703000,
        6704000,
        6705000,
        6706000,
        6707000,
        6708000,
        6709000,
        6710000,
        6711000,
        6712000,
        6713000,
        6714000,
        6715000,
        6716000,
        6717000,
        6718000,
        6719000,
        6720000,
        6721000,
        6722000,
        6723000,
        6724000,
        6725000,
        6726000,
        6727000,
        6728000,
        6729000,
        6730000,
        6731000,
        6732000,
        6733000,
        6734000,
        6735000,
        6736000,
        6737000,
        6738000,
        6739000,
        6740000,
        6741000,
        6742000,
        6743000,
        6744000,
        6745000,
        6746000,
        6747000,
        6748000,
        6749000,
        6750000,
        6751000,
        6752000,
        6753000,
        6754000,
        6755000,
        6756000,
        6757000,
        6758000,
        6759000,
        6760000,
        6761000,
        6762000,
        6763000,
        6764000,
        6765000,
        6766000,
        6767000,
        6768000,
        6769000,
        6770000,
        6771000,
        6772000,
        6773000,
        6774000,
        6775000,
        6776000,
        6777000,
        6778000,
        6779000,
        6780000,
        6781000,
        6782000,
        6783000,
        6784000,
        6785000,
        6786000,
        6787000,
        6788000,
        6789000,
        6790000,
        6791000,
        6792000,
        6793000,
        6794000,
        6795000,
        6796000,
        6797000,
        6798000,
        6799000,
        6800000,
        6801000,
        6802000,
        6803000,
        6804000,
        6805000,
        6806000,
        6807000,
        6808000,
        6809000,
        6810000,
        6811000,
        6812000,
        6813000,
        6814000,
        6815000,
        6816000,
        6817000,
        6818000,
        6819000,
        6820000,
        6821000,
        6822000,
        6823000,
        6824000,
        6825000,
        6826000,
        6827000,
        6828000,
        6829000,
        6830000,
        6831000,
        6832000,
        6833000,
        6834000,
        6835000,
        6836000,
        6837000,
        6838000,
        6839000,
        6840000,
        6841000,
        6842000,
        6843000,
        6844000,
        6845000,
        6846000,
        6847000,
        6848000,
        6849000,
        6850000,
        6851000,
        6852000,
        6853000,
        6854000,
        6855000,
        6856000,
        6857000,
        6858000,
        6859000,
        6860000,
        6861000,
        6862000,
        6863000,
        6864000,
        6865000,
        6866000,
        6867000,
        6868000,
        6869000,
        6870000,
        6871000,
        6872000,
        6873000,
        6874000,
        6875000,
        6876000,
        6877000,
        6878000,
        6879000,
        6880000,
        6881000,
        6882000,
        6883000,
        6884000,
        6885000,
        6886000,
        6887000,
        6888000,
        6889000,
        6890000,
        6891000,
        6892000,
        6893000,
        6894000,
        6895000,
        6896000,
        6897000,
        6898000,
        6899000,
        6900000,
        6901000,
        6902000,
        6903000,
        6904000,
        6905000,
        6906000,
        6907000,
        6908000,
        6909000,
        6910000,
        6911000,
        6912000,
        6913000,
        6914000,
        6915000,
        6916000,
        6917000,
        6918000,
        6919000,
        6920000,
        6921000,
        6922000,
        6923000,
        6924000,
        6925000,
        6926000,
        6927000,
        6928000,
        6929000,
        6930000,
        6931000,
        6932000,
        6933000,
        6934000,
        6935000,
        6936000,
        6937000,
        6938000,
        6939000,
        6940000,
        6941000,
        6942000,
        6943000,
        6944000,
        6945000,
        6946000,
        6947000,
        6948000,
        6949000,
        6950000,
        6951000,
        6952000,
        6953000,
        6954000,
        6955000,
        6956000,
        6957000,
        6958000,
        6959000,
        6960000,
        6961000,
        6962000,
        6963000,
        6964000,
        6965000,
        6966000,
        6967000,
        6968000,
        6969000,
        6970000,
        6971000,
        6972000,
        6973000,
        6974000,
        6975000,
        6976000,
        6977000,
        6978000,
        6979000,
        6980000,
        6981000,
        6982000,
        6983000,
        6984000,
        6985000,
        6986000,
        6987000,
        6988000,
        6989000,
        6990000,
        6991000,
        6992000,
        6993000,
        6994000,
        6995000,
        6996000,
        6997000,
        6998000,
        6999000,
        7000000,
        7001000,
        7002000,
        7003000,
        7004000,
        7005000,
        7006000,
        7007000,
        7008000,
        7009000,
        7010000,
        7011000,
        7012000,
        7013000,
        7014000,
        7015000,
        7016000,
        7017000,
        7018000,
        7019000,
        7020000,
        7021000,
        7022000,
        7023000,
        7024000,
        7025000,
        7026000,
        7027000,
        7028000,
        7029000,
        7030000,
        7031000,
        7032000,
        7033000,
        7034000,
        7035000,
        7036000,
        7037000,
        7038000,
        7039000,
        7040000,
        7041000,
        7042000,
        7043000,
        7044000,
        7045000,
        7046000,
        7047000,
        7048000,
        7049000,
        7050000,
        7051000,
        7052000,
        7053000,
        7054000,
        7055000,
        7056000,
        7057000,
        7058000,
        7059000,
        7060000,
        7061000,
        7062000,
        7063000,
        7064000,
        7065000,
        7066000,
        7067000,
        7068000,
        7069000,
        7070000,
        7071000,
        7072000,
        7073000,
        7074000,
        7075000,
        7076000,
        7077000,
        7078000,
        7079000,
        7080000,
        7081000,
        7082000,
        7083000,
        7084000,
        7085000,
        7086000,
        7087000,
        7088000,
        7089000,
        7090000,
        7091000,
        7092000,
        7093000,
        7094000,
        7095000,
        7096000,
        7097000,
        7098000,
        7099000,
        7100000,
        7101000,
        7102000,
        7103000,
        7104000,
        7105000,
        7106000,
        7107000,
        7108000,
        7109000,
        7110000,
        7111000,
        7112000,
        7113000,
        7114000,
        7115000,
        7116000,
        7117000,
        7118000,
        7119000,
        7120000,
        7121000,
        7122000,
        7123000,
        7124000,
        7125000,
        7126000,
        7127000,
        7128000,
        7129000,
        7130000,
        7131000,
        7132000,
        7133000,
        7134000,
        7135000,
        7136000,
        7137000,
        7138000,
        7139000,
        7140000,
        7141000,
        7142000,
        7143000,
        7144000,
        7145000,
        7146000,
        7147000,
        7148000,
        7149000,
        7150000,
        7151000,
        7152000,
        7153000,
        7154000,
        7155000,
        7156000,
        7157000,
        7158000,
        7159000,
        7160000,
        7161000,
        7162000,
        7163000,
        7164000,
        7165000,
        7166000,
        7167000,
        7168000,
        7169000,
        7170000,
        7171000,
        7172000,
        7173000,
        7174000,
        7175000,
        7176000,
        7177000,
        7178000,
        7179000,
        7180000,
        7181000,
        7182000,
        7183000,
        7184000,
        7185000,
        7186000,
        7187000,
        7188000,
        7189000,
        7190000,
        7191000,
        7192000,
        7193000,
        7194000,
        7195000,
        7196000,
        7197000,
        7198000,
        7199000,
        7200000,
        7201000,
        7202000,
        7203000,
        7204000,
        7205000,
        7206000,
        7207000,
        7208000,
        7209000,
        7210000,
        7211000,
        7212000,
        7213000,
        7214000,
        7215000,
        7216000,
        7217000,
        7218000,
        7219000,
        7220000,
        7221000,
        7222000,
        7223000,
        7224000,
        7225000,
        7226000,
        7227000,
        7228000,
        7229000,
        7230000,
        7231000,
        7232000,
        7233000,
        7234000,
        7235000,
        7236000,
        7237000,
        7238000,
        7239000,
        7240000,
        7241000,
        7242000,
        7243000,
        7244000,
        7245000,
        7246000,
        7247000,
        7248000,
        7249000,
        7250000,
        7251000,
        7252000,
        7253000,
        7254000,
        7255000,
        7256000,
        7257000,
        7258000,
        7259000,
        7260000,
        7261000,
        7262000,
        7263000,
        7264000,
        7265000,
        7266000,
        7267000,
        7268000,
        7269000,
        7270000,
        7271000,
        7272000,
        7273000,
        7274000,
        7275000,
        7276000,
        7277000,
        7278000,
        7279000,
        7280000,
        7281000,
        7282000,
        7283000,
        7284000,
        7285000,
        7286000,
        7287000,
        7288000,
        7289000,
        7290000,
        7291000,
        7292000,
        7293000,
        7294000,
        7295000,
        7296000,
        7297000,
        7298000,
        7299000,
        7300000,
        7301000,
        7302000,
        7303000,
        7304000,
        7305000,
        7306000,
        7307000,
        7308000,
        7309000,
        7310000,
        7311000,
        7312000,
        7313000,
        7314000,
        7315000,
        7316000,
        7317000,
        7318000,
        7319000,
        7320000,
        7321000,
        7322000,
        7323000,
        7324000,
        7325000,
        7326000,
        7327000,
        7328000,
        7329000,
        7330000,
        7331000,
        7332000,
        7333000,
        7334000,
        7335000,
        7336000,
        7337000,
        7338000,
        7339000,
        7340000,
        7341000,
        7342000,
        7343000,
        7344000,
        7345000,
        7346000,
        7347000,
        7348000,
        7349000,
        7350000,
        7351000,
        7352000,
        7353000,
        7354000,
        7355000,
        7356000,
        7357000,
        7358000,
        7359000,
        7360000,
        7361000,
        7362000,
        7363000,
        7364000,
        7365000,
        7366000,
        7367000,
        7368000,
        7369000,
        7370000,
        7371000,
        7372000,
        7373000,
        7374000,
        7375000,
        7376000,
        7377000,
        7378000,
        7379000,
        7380000,
        7381000,
        7382000,
        7383000,
        7384000,
        7385000,
        7386000,
        7387000,
        7388000,
        7389000,
        7390000,
        7391000,
        7392000,
        7393000,
        7394000,
        7395000,
        7396000,
        7397000,
        7398000,
        7399000,
        7400000,
        7401000,
        7402000,
        7403000,
        7404000,
        7405000,
        7406000,
        7407000,
        7408000,
        7409000,
        7410000,
        7411000,
        7412000,
        7413000,
        7414000,
        7415000,
        7416000,
        7417000,
        7418000,
        7419000,
        7420000,
        7421000,
        7422000,
        7423000,
        7424000,
        7425000,
        7426000,
        7427000,
        7428000,
        7429000,
        7430000,
        7431000,
        7432000,
        7433000,
        7434000,
        7435000,
        7436000,
        7437000,
        7438000,
        7439000,
        7440000,
        7441000,
        7442000,
        7443000,
        7444000,
        7445000,
        7446000,
        7447000,
        7448000,
        7449000,
        7450000,
        7451000,
        7452000,
        7453000,
        7454000,
        7455000,
        7456000,
        7457000,
        7458000,
        7459000,
        7460000,
        7461000,
        7462000,
        7463000,
        7464000,
        7465000,
        7466000,
        7467000,
        7468000,
        7469000,
        7470000,
        7471000,
        7472000,
        7473000,
        7474000,
        7475000,
        7476000,
        7477000,
        7478000,
        7479000,
        7480000,
        7481000,
        7482000,
        7483000,
        7484000,
        7485000,
        7486000,
        7487000,
        7488000,
        7489000,
        7490000,
        7491000,
        7492000,
        7493000,
        7494000,
        7495000,
        7496000,
        7497000,
        7498000,
        7499000,
        7500000,
        7501000,
        7502000,
        7503000,
        7504000,
        7505000,
        7506000,
        7507000,
        7508000,
        7509000,
        7510000,
        7511000,
        7512000,
        7513000,
        7514000,
        7515000,
        7516000,
        7517000,
        7518000,
        7519000,
        7520000,
        7521000,
        7522000,
        7523000,
        7524000,
        7525000,
        7526000,
        7527000,
        7528000,
        7529000,
        7530000,
        7531000,
        7532000,
        7533000,
        7534000,
        7535000,
        7536000,
        7537000,
        7538000,
        7539000,
        7540000,
        7541000,
        7542000,
        7543000,
        7544000,
        7545000,
        7546000,
        7547000,
        7548000,
        7549000,
        7550000,
        7551000,
        7552000,
        7553000,
        7554000,
        7555000,
        7556000,
        7557000,
        7558000,
        7559000,
        7560000,
        7561000,
        7562000,
        7563000,
        7564000,
        7565000,
        7566000,
        7567000,
        7568000,
        7569000,
        7570000,
        7571000,
        7572000,
        7573000,
        7574000,
        7575000,
        7576000,
        7577000,
        7578000,
        7579000,
        7580000,
        7581000,
        7582000,
        7583000,
        7584000,
        7585000,
        7586000,
        7587000,
        7588000,
        7589000,
        7590000,
        7591000,
        7592000,
        7593000,
        7594000,
        7595000,
        7596000,
        7597000,
        7598000,
        7599000,
        7600000,
        7601000,
        7602000,
        7603000,
        7604000,
        7605000,
        7606000,
        7607000,
        7608000,
        7609000,
        7610000,
        7611000,
        7612000,
        7613000,
        7614000,
        7615000,
        7616000,
        7617000,
        7618000,
        7619000,
        7620000,
        7621000,
        7622000,
        7623000,
        7624000,
        7625000,
        7626000,
        7627000,
        7628000,
        7629000,
        7630000,
        7631000,
        7632000,
        7633000,
        7634000,
        7635000,
        7636000,
        7637000,
        7638000,
        7639000,
        7640000,
        7641000,
        7642000,
        7643000,
        7644000,
        7645000,
        7646000,
        7647000,
        7648000,
        7649000,
        7650000,
        7651000,
        7652000,
        7653000,
        7654000,
        7655000,
        7656000,
        7657000,
        7658000,
        7659000,
        7660000,
        7661000,
        7662000,
        7663000,
        7664000,
        7665000,
        7666000,
        7667000,
        7668000,
        7669000,
        7670000,
        7671000,
        7672000,
        7673000,
        7674000,
        7675000,
        7676000,
        7677000,
        7678000,
        7679000,
        7680000,
        7681000,
        7682000,
        7683000,
        7684000,
        7685000,
        7686000,
        7687000,
        7688000,
        7689000,
        7690000,
        7691000,
        7692000,
        7693000,
        7694000,
        7695000,
        7696000,
        7697000,
        7698000,
        7699000,
        7700000,
        7701000,
        7702000,
        7703000,
        7704000,
        7705000,
        7706000,
        7707000,
        7708000,
        7709000,
        7710000,
        7711000,
        7712000,
        7713000,
        7714000,
        7715000,
        7716000,
        7717000,
        7718000,
        7719000,
        7720000,
        7721000,
        7722000,
        7723000,
        7724000,
        7725000,
        7726000,
        7727000,
        7728000,
        7729000,
        7730000,
        7731000,
        7732000,
        7733000,
        7734000,
        7735000,
        7736000,
        7737000,
        7738000,
        7739000,
        7740000,
        7741000,
        7742000,
        7743000,
        7744000,
        7745000,
        7746000,
        7747000,
        7748000,
        7749000,
        7750000,
        7751000,
        7752000,
        7753000,
        7754000,
        7755000,
        7756000,
        7757000,
        7758000,
        7759000,
        7760000,
        7761000,
        7762000,
        7763000,
        7764000,
        7765000,
        7766000,
        7767000,
        7768000,
        7769000,
        7770000,
        7771000,
        7772000,
        7773000,
        7774000,
        7775000,
        7776000,
        7777000,
        7778000,
        7779000,
        7780000,
        7781000,
        7782000,
        7783000,
        7784000,
        7785000,
        7786000,
        7787000,
        7788000,
        7789000,
        7790000,
        7791000,
        7792000,
        7793000,
        7794000,
        7795000,
        7796000,
        7797000,
        7798000,
        7799000,
        7800000,
        7801000,
        7802000,
        7803000,
        7804000,
        7805000,
        7806000,
        7807000,
        7808000,
        7809000,
        7810000,
        7811000,
        7812000,
        7813000,
        7814000,
        7815000,
        7816000,
        7817000,
        7818000,
        7819000,
        7820000,
        7821000,
        7822000,
        7823000,
        7824000,
        7825000,
        7826000,
        7827000,
        7828000,
        7829000,
        7830000,
        7831000,
        7832000,
        7833000,
        7834000,
        7835000,
        7836000,
        7837000,
        7838000,
        7839000,
        7840000,
        7841000,
        7842000,
        7843000,
        7844000,
        7845000,
        7846000,
        7847000,
        7848000,
        7849000,
        7850000,
        7851000,
        7852000,
        7853000,
        7854000,
        7855000,
        7856000,
        7857000,
        7858000,
        7859000,
        7860000,
        7861000,
        7862000,
        7863000,
        7864000,
        7865000,
        7866000,
        7867000,
        7868000,
        7869000,
        7870000,
        7871000,
        7872000,
        7873000,
        7874000,
        7875000,
        7876000,
        7877000,
        7878000,
        7879000,
        7880000,
        7881000,
        7882000,
        7883000,
        7884000,
        7885000,
        7886000,
        7887000,
        7888000,
        7889000,
        7890000,
        7891000,
        7892000,
        7893000,
        7894000,
        7895000,
        7896000,
        7897000,
        7898000,
        7899000,
        7900000,
        7901000,
        7902000,
        7903000,
        7904000,
        7905000,
        7906000,
        7907000,
        7908000,
        7909000,
        7910000,
        7911000,
        7912000,
        7913000,
        7914000,
        7915000,
        7916000,
        7917000,
        7918000,
        7919000,
        7920000,
        7921000,
        7922000,
        7923000,
        7924000,
        7925000,
        7926000,
        7927000,
        7928000,
        7929000,
        7930000,
        7931000,
        7932000,
        7933000,
        7934000,
        7935000,
        7936000,
        7937000,
        7938000,
        7939000,
        7940000,
        7941000,
        7942000,
        7943000,
        7944000,
        7945000,
        7946000,
        7947000,
        7948000,
        7949000,
        7950000,
        7951000,
        7952000,
        7953000,
        7954000,
        7955000,
        7956000,
        7957000,
        7958000,
        7959000,
        7960000,
        7961000,
        7962000,
        7963000,
        7964000,
        7965000,
        7966000,
        7967000,
        7968000,
        7969000,
        7970000,
        7971000,
        7972000,
        7973000,
        7974000,
        7975000,
        7976000,
        7977000,
        7978000,
        7979000,
        7980000,
        7981000,
        7982000,
        7983000,
        7984000,
        7985000,
        7986000,
        7987000,
        7988000,
        7989000,
        7990000,
        7991000,
        7992000,
        7993000,
        7994000,
        7995000,
        8055000,
        8056000,
        8057000,
        8058000,
        8059000,
        8060000,
        8061000,
        8062000,
        8063000,
        8064000,
        8065000,
        8066000,
        8067000,
        8068000,
        8069000,
        8070000,
        8071000,
        8072000,
        8073000,
        8074000,
        8075000,
        8076000,
        8077000,
        8078000,
        8079000,
        8080000,
        8081000,
        8082000,
        8083000,
        8084000,
        8085000,
        8086000,
        8087000,
        8088000,
        8089000,
        8090000,
        8091000,
        8092000,
        8093000,
        8094000,
        8095000,
        8096000,
        8097000,
        8098000,
        8099000,
        8100000,
        8101000,
        8102000,
        8103000,
        8104000,
        8105000,
        8106000,
        8107000,
        8108000,
        8109000,
        8110000,
        8111000,
        8112000,
        8113000,
        8114000,
        8115000,
        8116000,
        8117000,
        8118000,
        8119000,
        8120000,
        8121000,
        8122000,
        8123000,
        8124000,
        8125000,
        8126000,
        8127000,
        8128000,
        8129000,
        8130000,
        8131000,
        8132000,
        8133000,
        8134000,
        8135000,
        8136000,
        8137000,
        8138000,
        8139000,
        8140000,
        8141000,
        8142000,
        8143000,
        8144000,
        8145000,
        8146000,
        8147000,
        8148000,
        8149000,
        8150000,
        8151000,
        8152000,
        8153000,
        8154000,
        8155000,
        8156000,
        8157000,
        8158000,
        8159000,
        8160000,
        8161000,
        8162000,
        8163000,
        8164000,
        8165000,
        8166000,
        8167000,
        8168000,
        8169000,
        8170000,
        8171000,
        8172000,
        8173000,
        8174000,
        8175000,
        8176000,
        8177000,
        8178000,
        8179000,
        8180000,
        8181000,
        8182000,
        8183000,
        8184000,
        8185000,
        8186000,
        8187000,
        8188000,
        8189000,
        8190000,
        8191000,
        8192000,
        8193000,
        8194000,
        8195000,
        8196000,
        8197000,
        8198000,
        8199000,
        8200000,
        8201000,
        8202000,
        8203000,
        8204000,
        8205000,
        8206000,
        8207000,
        8208000,
        8209000,
        8210000,
        8211000,
        8212000,
        8213000,
        8214000,
        8215000,
        8216000,
        8217000,
        8218000,
        8219000,
        8220000,
        8221000,
        8222000,
        8223000,
        8224000,
        8225000,
        8226000,
        8227000,
        8228000,
        8229000,
        8230000,
        8231000,
        8232000,
        8233000,
        8234000,
        8235000,
        8236000,
        8237000,
        8238000,
        8239000,
        8240000,
        8241000,
        8242000,
        8243000,
        8244000,
        8245000,
        8246000,
        8247000,
        8248000,
        8249000,
        8250000,
        8251000,
        8252000,
        8253000,
        8254000,
        8255000,
        8256000,
        8257000,
        8258000,
        8259000,
        8260000,
        8261000,
        8262000,
        8263000,
        8264000,
        8265000,
        8266000,
        8267000,
        8268000,
        8269000,
        8270000,
        8271000,
        8272000,
        8273000,
        8274000,
        8275000,
        8276000,
        8277000,
        8278000,
        8279000,
        8280000,
        8281000,
        8282000,
        8283000,
        8284000,
        8285000,
        8286000,
        8287000,
        8288000,
        8289000,
        8290000,
        8291000,
        8292000,
        8293000,
        8294000,
        8295000,
        8296000,
        8297000,
        8298000,
        8299000,
        8300000,
        8301000,
        8302000,
        8303000,
        8304000,
        8305000,
        8306000,
        8307000,
        8308000,
        8309000,
        8310000,
        8311000,
        8312000,
        8313000,
        8314000,
        8315000,
        8316000,
        8317000,
        8318000,
        8319000,
        8320000,
        8321000,
        8322000,
        8323000,
        8324000,
        8325000,
        8326000,
        8327000,
        8328000,
        8329000,
        8330000,
        8331000,
        8332000,
        8333000,
        8334000,
        8335000,
        8336000,
        8337000,
        8338000,
        8339000,
        8340000,
        8341000,
        8342000,
        8343000,
    ]
)
