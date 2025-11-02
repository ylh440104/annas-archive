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
import indexed_zstd
import threading
import traceback
import time
import email
import email.policy
import py_pinyin_split
import natsort
import random
from sqlalchemy.orm import Session

from flask_babel import gettext, get_babel, force_locale

from allthethings.extensions import es, es_aux, engine
from config.settings import SECRET_KEY, DOWNLOADS_SECRET_KEY, MEMBERS_TELEGRAM_URL, PAYMENT2_URL, PAYMENT2_API_KEY, PAYMENT2_PROXIES, FAST_PARTNER_SERVER1, FAST_PARTNER_SERVER1_IP, HOODPAY_URL, HOODPAY_AUTH, PAYMENT3_DOMAIN, PAYMENT3_KEY, AACID_SMALL_DATA_IMPORTS

FEATURE_FLAGS = {}

# FAST_DOWNLOAD_DOMAINS = [x for x in [FAST_PARTNER_SERVER1, 'http://45.151.91.208:6060', 'b4mcx2ml.net', 'wbsg8v.xyz', 'momot.rs'] if x is not None]
FAST_DOWNLOAD_DOMAINS = [x for x in [FAST_PARTNER_SERVER1, FAST_PARTNER_SERVER1_IP, 'http://45.151.91.208:6060', 'b4mcx2ml.net'] if x is not None]
NGINX_DOMAIN_MAP = {
    FAST_PARTNER_SERVER1_IP: FAST_PARTNER_SERVER1,
    "http://93.123.118.11:6060": "b4mcx2ml.net",
    "http://93.123.118.12:6060": "momot.rs",
}
SLOW_DOWNLOAD_DOMAINS_SLIGHTLY_FASTER = [True, True, True, True, False, False] # KEEP SAME LENGTH
def download_variant(data_ip):
    return ((datetime.datetime.now(tz=datetime.timezone.utc).minute // 10) + int.from_bytes(data_ip, byteorder='big', signed=False)) % 2
def get_slow_download_domains(data_ip, domain_index):
    # if download_variant(data_ip) == 0:
    #     return ['b4mcx2ml.net', 'b4mcx2ml.net', 'momot.rs'][domain_index] # KEEP SAME LENGTH
    # else:
    #     return ['b4mcx2ml.net', 'b4mcx2ml.net', 'momot.rs'][domain_index] # KEEP SAME LENGTH
    return ['b4mcx2ml.net', 'http://93.123.118.11:6060', 'http://45.151.91.208:6060', 'http://45.151.91.208:6060', 'momot.rs', 'http://93.123.118.12:6060'][domain_index] # KEEP SAME LENGTH
def get_slowest_download_domains(data_ip, domain_index):
    if download_variant(data_ip) == 0:
        return ['b4mcx2ml.net', 'http://93.123.118.11:6060', 'momot.rs', 'http://93.123.118.12:6060', 'momot.rs', 'http://93.123.118.12:6060'][domain_index] # KEEP SAME LENGTH
    else:
        return ['momot.rs', 'http://93.123.118.12:6060', 'b4mcx2ml.net', 'http://93.123.118.11:6060', 'momot.rs', 'http://93.123.118.12:6060'][domain_index] # KEEP SAME LENGTH
SCIDB_SLOW_DOWNLOAD_DOMAINS = ['wbsg8v.xyz']
SCIDB_FAST_DOWNLOAD_DOMAINS = [FAST_PARTNER_SERVER1 if FAST_PARTNER_SERVER1 is not None else 'momot.rs']

DOWN_FOR_MAINTENANCE = False

AARECORDS_CODES_CODE_LENGTH = 680
AARECORDS_CODES_AARECORD_ID_LENGTH = 300
AARECORDS_CODES_AARECORD_ID_PREFIX_LENGTH = 20

# Per https://software.annas-archive.li/AnnaArchivist/annas-archive/-/issues/37
SEARCH_FILTERED_BAD_AARECORD_IDS = [
    "md5:d41d8cd98f00b204e9800998ecf8427e", # md5("")
    "md5:5058f1af8388633f609cadb75a75dc9d", # md5(".")

    "md5:04d2f05ddc229e1134f360248306e679", # DuXiu pdown.htm (nothing in it, but huge aarecord data)
    "md5:059de0e42971756d21194417ae43a3d6", # DuXiu down.htm
    "md5:b019f4a7aa9f65b7ba835bb02affbea9", # DuXiu title.htm
    "md5:069059c849fe2d702c773e926dbb2e8f", # DuXiu pright.htm
    "md5:1bcaed70c5bd6be8d55757d0759fab5b", # DuXiu page.htm
    "md5:862173bc197ea6b0f8dd6be8a991ecd8", # DuXiu note.htm
    "md5:c7750c1e03cd7e81e46b95b46e06f6d5", # DuXiu media.htm
    "md5:1fb2be5d75cb6922aacd830a7a581db3", # DuXiu log.htm
    "md5:c84149ff3e818c2b99861c304a106e7f", # DuXiu left.htm
    "md5:d1b79bbedba139796c52c3b6f2ea38f8", # DuXiu jsq.htm
    "md5:8f6594696afe4d5e1cdeec2a0d348e7e", # DuXiu help.htm
    "md5:48e65b117cf7ee5e35c63380589b229e", # DuXiu down.htm
    "md5:8e3beff85bf9239ce0ff9fb73c95f471", # DuXiu content.htm
    "md5:f78a6df1bd03c3cbf6b9d850bbf77083", # DuXiu preload.htm
    "md5:c118085067fef07ffcdb4e16e6e6daad", # DuXiu right2.htm
    "md5:f25beda1b913835967e439569e7ca957", # DuXiu top.htm
    "md5:be0b48c69b41a40df335d9b4d816ef4d", # DuXiu frame.htm
    "md5:ab467b234901a7a1cb496eefadfa8601", # DuXiu bz.htm
    "md5:aac2367aa5c95f5d28241f5312626304", # DuXiu dh.htm
    "md5:287fa081689c664c56edc78d88b90485", # DuXiu index.htm
    "md5:0828f07dae4d9cadb501379312ef4f1e", # DuXiu source seller .txt file

    "md5:b0647953a182171074873b61200c71dd",
    "md5:820a4f8961ae0a76ad265f1678b7dfa5",

    # Bad/corrupted files
    "md5:66ae173a13618676eab9d717b9c89bee",
    "md5:f9b8e754eb0c1b506210b9098714cc47",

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
    return all([str(duxiu_ssid).isdigit() for duxiu_ssid in duxiu_ssids])

def validate_magzdb_ids(magzdb_ids):
    return all([str(magzdb_id).isdigit() for magzdb_id in magzdb_ids])

def validate_nexusstc_ids(nexusstc_ids):
    return all([bool(re.match(r"^[a-z\d]+$", nexusstc_id)) for nexusstc_id in nexusstc_ids])

def validate_edsebk_ids(edsebk_ids):
    return all([str(edsebk_id).isdigit() for edsebk_id in edsebk_ids])

def validate_aarecord_ids(aarecord_ids):
    try:
        split_ids = split_aarecord_ids(aarecord_ids)
    except Exception:
        return False
    return validate_canonical_md5s(split_ids['md5']) and validate_ol_editions(split_ids['ol']) and validate_oclc_ids(split_ids['oclc']) and validate_duxiu_ssids(split_ids['duxiu_ssid']) and validate_magzdb_ids(split_ids['magzdb']) and validate_nexusstc_ids(split_ids['nexusstc']) and validate_nexusstc_ids(split_ids['nexusstc_download']) and validate_edsebk_ids(split_ids['edsebk'])

def split_aarecord_ids(aarecord_ids):
    ret = {
        'md5': [],
        'ia': [],
        'isbndb': [],
        'ol': [],
        'doi': [],
        'oclc': [],
        'duxiu_ssid': [],
        'cadal_ssno': [],
        'magzdb': [],
        'nexusstc': [],
        'nexusstc_download': [],
        'edsebk': [],
        'cerlalc': [],
        'czech_oo42hcks': [],
        'gbooks': [],
        'goodreads': [],
        'isbngrp': [],
        'libby': [],
        'rgb': [],
        'trantor': [],
        'hathi': [],
        'airitibooks': [],
        'bloomsbury': [],
        'chinese_architecture': [],
        'hentai': [],
        'kulturpass': [],
    }
    for aarecord_id in aarecord_ids:
        split_aarecord_id = aarecord_id.split(':', 1)
        ret[split_aarecord_id[0]].append(split_aarecord_id[1])
    return ret

def path_for_aarecord_id(aarecord_id):
    aarecord_id_split = aarecord_id.split(':', 1)
    return '/' + aarecord_id_split[0] + '/' + aarecord_id_split[1]

def validate_year(year):
    if year is None:
        return False
    year_str = str(year)
    if year_str.isdigit():
        try: # There are some weird cases such as "58¹⁰"
            year_int = int(year_str)
        except:
            return False
        return year_int >= 1600 and year_int < 2100
    return False

def doi_is_isbn(doi):
    return doi.startswith('10.978.') or doi.startswith('10.979.')

def make_file_unified_data():
    output = {
        "cover_url_best": '',
        "cover_url_additional": [],
        "extension_best": '',
        "extension_additional": [],
        "filesize_best": 0,
        "filesize_additional": [],
        "title_best": '',
        "title_additional": [],
        "author_best": '',
        "author_additional": [],
        "publisher_best": '',
        "publisher_additional": [],
        "edition_varia_best": '',
        "edition_varia_additional": [],
        "year_best": '',
        "year_additional": [],
        "comments_multiple": [],
        "stripped_description_best": '',
        "stripped_description_additional": [],
        "language_codes": [],
        "added_date_unified": {},
        "problems": [],
        "content_type_best": '',
        "ipfs_infos": [],
    }
    init_identifiers_and_classification_unified(output)
    return output

def scidb_info(aarecord, additional=None):
    if additional is None:
        additional = aarecord['additional']

    if aarecord['indexes'] != ['aarecords_journals']:
        return None

    valid_dois = [doi for doi in aarecord['file_unified_data']['identifiers_unified'].get('doi') or [] if not doi_is_isbn(doi)]
    if len(valid_dois) == 0:
        return None
    if aarecord['file_unified_data']['extension_best'] != "pdf":
        return None

    scihub_link = None
    scihub_dois = [source_record['source_record'] for source_record in aarecord['source_records'] if source_record['source_type'] == 'scihub_doi']
    if len(scihub_dois) > 0:
        scihub_link = f"https://sci-hub.ru/{scihub_dois[0]['doi'].lower()}"

    if (aarecord['file_unified_data']['content_type_best'] != "journal_article") and (scihub_link is None):
        return None

    path_info = None
    if len(additional['partner_url_paths']) > 0:
        path_info = additional['partner_url_paths'][0]

    ipfs_url = None
    if len(additional['ipfs_urls']) > 0:
        ipfs_url = additional['ipfs_urls'][0]['url']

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

    return { "priority": priority, "doi": valid_dois[0].lower(), "path_info": path_info, "scihub_link": scihub_link, "ipfs_url": ipfs_url, "nexusstc_id": nexusstc_id }

JWT_PREFIX = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.'

ACCOUNT_COOKIE_NAME = "aa_account_id2"

def strip_jwt_prefix(jwt_payload):
    if not jwt_payload.startswith(JWT_PREFIX):
        raise Exception("Invalid jwt_payload; wrong prefix")
    return jwt_payload[len(JWT_PREFIX):]

def get_account_id(cookies):
    if len(cookies.get(ACCOUNT_COOKIE_NAME, "")) > 0:
        try:
            account_data = jwt.decode(
                jwt=JWT_PREFIX + cookies[ACCOUNT_COOKIE_NAME],
                key=SECRET_KEY,
                algorithms=["HS256"],
                options={ "verify_signature": True, "require": ["iat"], "verify_iat": True }
            )
        except jwt.exceptions.InvalidTokenError:
            return None
        return account_data["a"]
    return None

def secret_key_from_account_id(account_id):
    hashkey = base58.b58encode(hashlib.md5(f"{SECRET_KEY}{account_id}".encode('utf-8')).digest()).decode('utf-8')
    return f"{account_id}{hashkey}"

def account_id_from_secret_key(secret_key):
    account_id = secret_key[0:7]
    correct_secret_key = secret_key_from_account_id(account_id)
    if secret_key != correct_secret_key:
        return None
    return account_id

@functools.cache
def get_domain_lang_code(locale):
    if locale.script == 'Hant':
        return 'tw'
    elif str(locale) == 'nb_NO':
        return 'no'
    elif str(locale) == 'pt_BR':
        return 'br'
    elif str(locale) == 'pt_PT':
        return 'pt'
    elif str(locale) == 'ku_TR':
        return 'kmr'
    else:
        return str(locale)

@functools.cache
def domain_lang_code_to_full_lang_code(domain_lang_code):
    if domain_lang_code == "tw":
        return 'zh_Hant'
    elif domain_lang_code == "no":
        return 'nb_NO'
    elif domain_lang_code == "br":
        return 'pt_BR'
    elif domain_lang_code == "pt":
        return 'pt_PT'
    elif domain_lang_code == "kmr":
        return 'ku_TR'
    else:
        return domain_lang_code

@functools.cache
def get_domain_lang_code_display_name(locale):
    if str(locale) == 'nb_NO':
        return 'norsk bokmål'
    elif str(locale) == 'pt_BR':
        return 'Brasil: português'
    elif str(locale) == 'pt_PT':
        return 'Portugal: português'
    elif str(locale) == 'ku_TR':
        return 'Kurdish (Northern)'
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
            locale_dir = os.path.join(dirname, folder, 'LC_MESSAGES')
            if not os.path.isdir(locale_dir):
                continue
            if any(x.endswith('.mo') for x in os.listdir(locale_dir)) and any(x.endswith('.po') for x in os.listdir(locale_dir)):
                if folder in result:
                    raise Exception("Duplicate {folder=}")
                try:
                    result[folder] = babel.Locale.parse(folder)
                except babel.UnknownLocaleError:
                    example_code = "[print(row) for row in sorted([{ 'code': code, 'name': babel.Locale.parse(code).get_display_name('en'), 'writing_population': langcodes.get(code).writing_population() } for code in babel.localedata.locale_identifiers()], key=lambda a: -a['writing_population']) if row['writing_population']>1000000]"
                    raise Exception(f"WARNING unknown language code: {folder=}. Be sure to use a language code that works with this: {example_code=}")
                if get_domain_lang_code(result[folder]) != folder and folder not in ['pt_BR', 'pt_PT', 'nb_NO', 'zh_Hant']:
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
        prefix = int(ipaddress.IPv6Address('2002::'))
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
CLOUDFLARE_NETWORKS = [ipaddress.ip_network(row) for row in [
    '173.245.48.0/20',
    '103.21.244.0/22',
    '103.22.200.0/22',
    '103.31.4.0/22',
    '141.101.64.0/18',
    '108.162.192.0/18',
    '190.93.240.0/20',
    '188.114.96.0/20',
    '197.234.240.0/22',
    '198.41.128.0/17',
    '162.158.0.0/15',
    '104.16.0.0/13',
    '104.24.0.0/14',
    '172.64.0.0/13',
    '131.0.72.0/22',
    '2400:cb00::/32',
    '2606:4700::/32',
    '2803:f800::/32',
    '2405:b500::/32',
    '2405:8100::/32',
    '2a06:98c0::/29',
    '2c0f:f248::/32',
]]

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
            if r.headers.get('Cache-Control') is not None:
                r.headers.add('X-AA-Debug-Cache-Control', r.headers.get('Cache-Control'))
                r.headers.add('Cloudflare-CDN-Cache-Control', r.headers.get('Cache-Control'))
                r.headers.add('X-AA-Debug-Cloudflare-CDN-Cache-Control', r.headers.get('Cache-Control'))
            elif r.status_code <= 299:
                r.headers.add('Cache-Control', f"public, max-age={int(60 * minutes)}, s-maxage={int(60 * cloudflare_minutes)}, immutable")
                r.headers.add('X-AA-Debug-Cache-Control', f"public, max-age={int(60 * minutes)}, s-maxage={int(60 * cloudflare_minutes)}, immutable")
                r.headers.add('Cloudflare-CDN-Cache-Control', f"public, max-age={int(60 * cloudflare_minutes)}, s-max-age={int(60 * cloudflare_minutes)}, immutable")
                r.headers.add('X-AA-Debug-Cloudflare-CDN-Cache-Control', f"public, max-age={int(60 * cloudflare_minutes)}, s-max-age={int(60 * cloudflare_minutes)}, immutable")
            else:
                r.headers.add('Cache-Control', 'no-cache,must-revalidate,max-age=0,s-maxage=0,stale-if-error=0')
                r.headers.add('X-AA-Debug-Cache-Control', 'no-cache,must-revalidate,max-age=0,s-maxage=0,stale-if-error=0')
                r.headers.add('Cloudflare-CDN-Cache-Control', 'no-cache,must-revalidate,max-age=0,s-maxage=0,stale-if-error=0')
                r.headers.add('X-AA-Debug-Cloudflare-CDN-Cache-Control', 'no-cache,must-revalidate,max-age=0,s-maxage=0,stale-if-error=0')
            return r
        return wrapped_f
    return fwrap

def no_cache():
    def fwrap(f):
        @functools.wraps(f)
        def wrapped_f(*args, **kwargs):
            r = flask.make_response(f(*args, **kwargs))
            r.headers.add('Cache-Control', 'no-cache,must-revalidate,max-age=0,s-maxage=0,stale-if-error=0')
            r.headers.add('X-AA-Debug-Cache-Control', 'no-cache,must-revalidate,max-age=0,s-maxage=0,stale-if-error=0')
            r.headers.add('Cloudflare-CDN-Cache-Control', 'no-cache,must-revalidate,max-age=0,s-maxage=0,stale-if-error=0')
            r.headers.add('X-AA-Debug-Cloudflare-CDN-Cache-Control', 'no-cache,must-revalidate,max-age=0,s-maxage=0,stale-if-error=0')
            return r
        return wrapped_f
    return fwrap

@functools.cache
def get_md5_report_type_mapping(display_lang):
    with force_locale(display_lang):
        return {
            'metadata': gettext('common.md5_report_type_mapping.metadata'),
            'download': gettext('common.md5_report_type_mapping.download'),
            'broken': gettext('common.md5_report_type_mapping.broken'),
            'pages': gettext('common.md5_report_type_mapping.pages'),
            'spam': gettext('common.md5_report_type_mapping.spam'),
            'copyright': gettext('common.md5_report_type_mapping.copyright'),
            'other': gettext('common.md5_report_type_mapping.other'),
        }

def nice_json(some_dict):
    json_str = orjson.dumps(some_dict, option=orjson.OPT_INDENT_2 | orjson.OPT_NON_STR_KEYS, default=str).decode('utf-8')
    # Triple-slashes means it shouldn't be put on the previous line.
    return re.sub(r'[ \n]*"//(?!/)', ' "//', json_str, flags=re.MULTILINE)

def convert_to_jsonc_str(item, indent_level=0):
    indent = '  ' * indent_level
    inner_indent = '  ' * (indent_level+1)
    if isinstance(item, dict):
        if len(item) == 0:
            return '{}'
        output = []
        keys = list(item.keys())
        index = 0
        block_comments = []
        inline_comments = {}
        while index < len(keys):
            key = keys[index]
            value = item[key]
            if key.startswith('///'):
                # Block comment for the next key
                if isinstance(value, list):
                    block_comments.extend(value)
                else:
                    block_comments.append(value)
                index += 1
                continue
            elif key.startswith('//'):
                # Inline comment for the key without slashes
                actual_key = key.lstrip('/')
                inline_comments[actual_key] = value
                index += 1
                continue
            else:
                # Output block comments if any
                if block_comments:
                    for comment_line in block_comments:
                        output.append(f'{inner_indent}// {comment_line}')
                    block_comments = []
                # Process the value
                if isinstance(value, dict) or isinstance(value, list):
                    # Recursively process nested structures
                    value_str = convert_to_jsonc_str(value, indent_level+1)
                    line = f'{inner_indent}"{key}": {value_str}'
                else:
                    # Simple value
                    json_value = orjson.dumps(value, option=orjson.OPT_NON_STR_KEYS, default=str).decode('utf-8')
                    line = f'{inner_indent}"{key}": {json_value}'
                # Append inline comment if any
                if key in inline_comments:
                    line += f' // {inline_comments[key]}'
                output.append(f'{line},')
                index += 1
        return '{\n' + '\n'.join(output) + f'\n{indent}}}'
    elif isinstance(item, list):
        if len(item) == 0:
            return '[]'
        elif len(item) == 1:
            return '[' + convert_to_jsonc_str(item[0], indent_level) + ']'
        else:
            output = []
            for elem in item:
                value_str = convert_to_jsonc_str(elem, indent_level + 1)
                output.append(f'{inner_indent}{value_str}')
            return '[\n' + ',\n'.join(output) + f',\n{indent}]'
    else:
        # Leaf node
        json_value = orjson.dumps(item, option=orjson.OPT_NON_STR_KEYS, default=str).decode('utf-8')
        return json_value

def donation_id_to_receipt_id(donation_id):
    return shortuuid.ShortUUID(alphabet="23456789abcdefghijkmnopqrstuvwxyz").encode(shortuuid.decode(donation_id))

def receipt_id_to_donation_id(receipt_id):
    try:
        return shortuuid.encode(shortuuid.ShortUUID(alphabet="23456789abcdefghijkmnopqrstuvwxyz").decode(receipt_id))
    except:
        return None

# @cachetools.cached(cache=cachetools.TTLCache(maxsize=1024, ttl=6*60*60), condition=threading.Condition())
def usd_currency_rates_cached():
    # try:
    #     return forex_python.converter.CurrencyRates().get_rates('USD')
    # except forex_python.converter.RatesNotAvailableError:
    #     print("RatesNotAvailableError -- using fallback!")
    #     # 2023-05-04 fallback
    return {'EUR': 0.9161704076958315, 'JPY': 131.46129180027486, 'BGN': 1.7918460833715073, 'CZK': 21.44663307375172, 'DKK': 6.8263857077416406, 'GBP': 0.8016032982134678, 'HUF': 344.57169033440226, 'PLN': 4.293449381584975, 'RON': 4.52304168575355, 'SEK': 10.432890517636281, 'CHF': 0.9049931287219424, 'ISK': 137.15071003206597, 'NOK': 10.43105817682089, 'TRY': 19.25744388456253, 'AUD': 1.4944571690334403, 'BRL': 5.047732478240953, 'CAD': 1.3471369674759506, 'CNY': 6.8725606962895105, 'HKD': 7.849931287219422, 'IDR': 14924.993128721942, 'INR': 81.87402656894183, 'KRW': 1318.1951442968393, 'MXN': 18.288960146587264, 'MYR': 4.398992212551534, 'NZD': 1.592945487860742, 'PHP': 54.56894182317912, 'SGD': 1.3290884104443428, 'THB': 34.054970224461755, 'ZAR': 18.225286303252407}

def check_is_member(cookies, mariapersist_engine):
    account_id = get_account_id(cookies)
    if account_id is not None:
        with Session(mariapersist_engine) as mariapersist_session:
            account_fast_download_info = get_account_fast_download_info(mariapersist_session, account_id)
            if account_fast_download_info is not None:
                return True
    return False

@functools.cache
def membership_tier_names(display_lang):
    with force_locale(display_lang):
        return {
            "1": gettext('common.membership.tier_name.bonus'),
            "2": gettext('common.membership.tier_name.2'),
            "3": gettext('common.membership.tier_name.3'),
            "4": gettext('common.membership.tier_name.4'),
            "5": gettext('common.membership.tier_name.5'),
        }

MEMBERSHIP_TIER_COSTS = {
    "2": 7, "3": 10, "4": 30, "5": 100,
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
    "payment1d_alipay": 0,
    "payment1d_alipay_cc": 0,
    "payment1d_wechat": 0,
    "payment3a": 0,
    "payment3a_cc": 0,
    "payment3b": 0,
    "givebutter": 0,
    "hoodpay": 0,
    "ccexp": 0,
}
MEMBERSHIP_DURATION_DISCOUNTS = {
    # Note: keep manually in sync with HTML.
    "1": 0, "3": 5, "6": 10, "12": 20, "24": 25, "48": 30, "96": 35,
}
MEMBERSHIP_DOWNLOADS_PER_DAY = {
    "1": 0, "2": 25, "3": 50, "4": 200, "5": 1000,
}
# Keep in sync.
MEMBERSHIP_BONUSDOWNLOADS_PER_DAY = {
    "1": 0, "2": 10, "3": 25, "4": 50, "5": 500,
}
MEMBERSHIP_TELEGRAM_URL = {
    "1": "", "2": "", "3": "", "4": MEMBERS_TELEGRAM_URL, "5": MEMBERS_TELEGRAM_URL,
}
MEMBERSHIP_EXCHANGE_RATE_RMB = 7.25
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
    "payment1d_alipay": 0,
    "payment1d_alipay_cc": 0,
    "payment1d_wechat": 0,
    "payment3a": 0,
    "payment3a_cc": 0,
    "payment3b": 0,
    "givebutter": 500,
    "hoodpay": 1000,
    "ccexp": 99999999,
}
MEMBERSHIP_METHOD_MAXIMUM_CENTS_NATIVE = {
    "payment1b_alipay": 100000,
    "payment1b_alipay_cc": round(100000/MEMBERSHIP_EXCHANGE_RATE_RMB), # Actual number in USD!
    "payment1b_wechat": 100000,
    "payment1c_alipay": 100000,
    "payment1c_alipay_cc": round(100000/MEMBERSHIP_EXCHANGE_RATE_RMB), # Actual number in USD!
    "payment1c_wechat": 100000,
    "payment1d_alipay": 100000,
    "payment1d_alipay_cc": round(100000/MEMBERSHIP_EXCHANGE_RATE_RMB), # Actual number in USD!
    "payment1d_wechat": 100000,
    # "payment3a": 500000,
    # "payment3a_cc": round(500000/MEMBERSHIP_EXCHANGE_RATE_RMB), # Actual number in USD!
    "payment3a": 50000,
    "payment3a_cc": round(50000/MEMBERSHIP_EXCHANGE_RATE_RMB), # Actual number in USD!
    "payment3b": 50000,
    "amazon": 10000, # 60000,
    "amazon_co_uk": 10000, # 30000,
    "amazon_fr": 10000, # 30000,
    "amazon_it": 10000, # 30000,
    "amazon_ca": 10000, # 60000,
    "amazon_de": 10000, # 30000,
    "amazon_es": 10000, # 30000,
    "amazon_au": 10000, # 60000,
    "amazon_jp": 500000, # round(500000 / MEMBERSHIP_EXCHANGE_RATE_JPY), # Actual number in USD!
}
MEMBERSHIP_METHOD_FEES = {
    "alipay": 0.15,
    "amazon": 0.30,
    "amazon_au": 0.30,
    "amazon_ca": 0.30,
    "amazon_co_uk": 0.30,
    "amazon_de": 0.30,
    "amazon_es": 0.30,
    "amazon_fr": 0.30,
    "amazon_it": 0.30,
    "binance": 0.15,
    "bmc": 0.15,
    "crypto": 0.15,
    "givebutter": 0.15,
    "hoodpay": 0.15,
    "payment1": 0.15,
    "payment1_alipay": 0.15,
    "payment1_wechat": 0.15,
    "payment1b": 0.15,
    "payment1b_alipay": 0.15,
    "payment1b_wechat": 0.15,
    "payment1bb": 0.15,
    "payment1c": 0.15,
    "payment1c_alipay": 0.15,
    "payment1c_wechat": 0.15,
    "payment1d_alipay": 0.15,
    "payment1d_alipay_cc": 0.15,
    "payment1d_wechat": 0.15,
    "payment2": 0.15,
    "payment2cashapp": 0.15,
    "payment2cc": 0.15,
    "payment2paypal": 0.15,
    "payment2revolut": 0.15,
    "payment3a": 0.15,
    "payment3a_cc": 0.15,
    "payment3b": 0.15,
    "paypal": 0.15,
}
MEMBERSHIP_MAX_BONUS_DOWNLOADS = 10000


def get_is_membership_double():
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    return now.strftime("%Y-%m") in ['2025-08'] # Remember to set to ONE MONTH LATER a few lines below
def get_is_membership_double_with_leeway():
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    return get_is_membership_double() or (now.strftime("%Y-%m") == '2025-09' and now.day <= 2)

def get_account_fast_download_info(mariapersist_session, account_id):
    mariapersist_session.connection().connection.ping(reconnect=True)
    cursor = mariapersist_session.connection().connection.cursor(pymysql.cursors.DictCursor)
    cursor.execute('SELECT mariapersist_memberships.membership_tier AS membership_tier, mariapersist_memberships.bonus_downloads AS bonus_downloads FROM mariapersist_accounts INNER JOIN mariapersist_memberships USING (account_id) WHERE mariapersist_accounts.account_id = %(account_id)s AND mariapersist_memberships.membership_expiration >= CURDATE()', { 'account_id': account_id })
    memberships = cursor.fetchall()
    if len(memberships) == 0:
        return None

    downloads_per_day = 0
    bonus_downloads = 0
    for membership in memberships:
        downloads_per_day += MEMBERSHIP_DOWNLOADS_PER_DAY[membership['membership_tier']]
        bonus_downloads += membership['bonus_downloads']

    if bonus_downloads > MEMBERSHIP_MAX_BONUS_DOWNLOADS:
        bonus_downloads = MEMBERSHIP_MAX_BONUS_DOWNLOADS
    downloads_per_day += bonus_downloads

    downloads_left = downloads_per_day
    cursor.execute("SELECT md5 FROM mariapersist_fast_download_access "
                   "WHERE timestamp >= %(timestamp)s AND account_id = %(account_id)s "
                   "LIMIT 50000",
                   { 'timestamp': datetime.datetime.now(tz=datetime.timezone.utc) - datetime.timedelta(hours=18), 'account_id': account_id })
    recently_downloaded_md5s = [md5.hex() for md5 in fetch_scalars(cursor)]
    downloads_left -= len(recently_downloaded_md5s)

    max_tier = str(max([int(membership['membership_tier']) for membership in memberships]))

    return { 'downloads_left': max(0, downloads_left), 'recently_downloaded_md5s': recently_downloaded_md5s, 'downloads_per_day': downloads_per_day, 'telegram_url': MEMBERSHIP_TELEGRAM_URL[max_tier] }

def validate_ref_id(ref_id):
    if not ref_id:
        return False
    return re.fullmatch(r'[A-Za-z0-9]+', ref_id) and len(ref_id) < 20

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
    if output.endswith('.00') or output.endswith(',00'):
        output = output[0:-3]
    return output

def membership_format_native_currency(locale, native_currency_code, cost_cents_native_currency, cost_cents_usd):
    with force_locale(locale):
        if native_currency_code in ['USD', 'CAD', 'EUR', 'GBP', 'AUD', 'JPY']: # Don't show USD comparison for these.
            return {
                'cost_cents_native_currency_str_calculator': gettext('common.membership.format_currency.total', amount=format_currency(cost_cents_native_currency, native_currency_code, locale)),
                'cost_cents_native_currency_str_button': f"{format_currency(cost_cents_native_currency, native_currency_code, locale)}",
                'cost_cents_native_currency_str_donation_page_formal': f"{format_currency(cost_cents_native_currency, native_currency_code, locale)}",
                'cost_cents_native_currency_str_donation_page_instructions': f"{format_currency(cost_cents_native_currency, native_currency_code, locale)}",
            }
        else:
            return {
                'cost_cents_native_currency_str_calculator': gettext('common.membership.format_currency.total_with_usd', amount=format_currency(cost_cents_native_currency, native_currency_code, locale), amount_usd=format_currency(cost_cents_usd, 'USD', locale)),
                'cost_cents_native_currency_str_button': f"{format_currency(cost_cents_native_currency, native_currency_code, locale)}",
                'cost_cents_native_currency_str_donation_page_formal': gettext('common.membership.format_currency.amount_with_usd', amount=format_currency(cost_cents_native_currency, native_currency_code, locale), amount_usd=format_currency(cost_cents_usd, 'USD', locale)),
                'cost_cents_native_currency_str_donation_page_instructions': gettext('common.membership.format_currency.amount_with_usd', amount=format_currency(cost_cents_native_currency, native_currency_code, locale), amount_usd=format_currency(cost_cents_usd, 'USD', locale)),
            }
        # elif native_currency_code == 'COFFEE':
        #     return {
        #         'cost_cents_native_currency_str_calculator': f"{format_currency(cost_cents_native_currency * 5, 'USD', locale)} ({cost_cents_native_currency} ☕️) total",
        #         'cost_cents_native_currency_str_button': f"{format_currency(cost_cents_native_currency * 5, 'USD', locale)}",
        #         'cost_cents_native_currency_str_donation_page_formal': f"{format_currency(cost_cents_native_currency * 5, 'USD', locale)} ({cost_cents_native_currency} ☕️)",
        #         'cost_cents_native_currency_str_donation_page_instructions': f"{cost_cents_native_currency} “coffee” ({format_currency(cost_cents_native_currency * 5, 'USD', locale)})",
        #     }

@cachetools.cached(cache=cachetools.TTLCache(maxsize=1024, ttl=60*60), condition=threading.Condition())
def membership_costs_data(locale):
    usd_currency_rates = usd_currency_rates_cached()

    def calculate_membership_costs(inputs):
        tier = inputs['tier']
        method = inputs['method']
        duration = inputs['duration']
        if (tier not in MEMBERSHIP_TIER_COSTS.keys()) or (method not in MEMBERSHIP_METHOD_DISCOUNTS.keys()) or (duration not in MEMBERSHIP_DURATION_DISCOUNTS.keys()):
            raise Exception("Invalid fields")

        discounts = MEMBERSHIP_METHOD_DISCOUNTS[method] + MEMBERSHIP_DURATION_DISCOUNTS[duration]
        monthly_cents = round(MEMBERSHIP_TIER_COSTS[tier]*(100-discounts))
        cost_cents_usd = monthly_cents * int(duration)
        monthly_cents_no_discounts = round(MEMBERSHIP_TIER_COSTS[tier]*100)
        cost_cents_usd_no_discounts = monthly_cents_no_discounts * int(duration)

        native_currency_code = 'USD'
        cost_cents_native_currency = cost_cents_usd
        cost_cents_native_currency_no_discounts = cost_cents_usd_no_discounts
        if method in ['alipay', 'payment1b_alipay', 'payment1b_wechat', 'payment1c_alipay', 'payment1c_wechat', 'payment1d_alipay', 'payment1d_wechat', 'payment3a', 'payment3b']:
            native_currency_code = 'CNY'
            cost_cents_native_currency = math.floor(cost_cents_usd * MEMBERSHIP_EXCHANGE_RATE_RMB / 100) * 100
            cost_cents_native_currency_no_discounts = math.floor(cost_cents_usd_no_discounts * MEMBERSHIP_EXCHANGE_RATE_RMB / 100) * 100
        # elif method == 'bmc':
        #     native_currency_code = 'COFFEE'
        #     cost_cents_native_currency = round(cost_cents_usd / 500)
        elif method in ['amazon_jp']:
            native_currency_code = 'JPY'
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
        elif method in ['amazon', 'amazon_co_uk', 'amazon_fr', 'amazon_it', 'amazon_ca', 'amazon_de', 'amazon_es', 'amazon_au']:
            if method in ['amazon_co_uk']:
                cost_cents_native_currency = math.ceil(cost_cents_usd * 0.8)
                cost_cents_native_currency_no_discounts = math.ceil(cost_cents_usd_no_discounts * 0.8)
                if cost_cents_usd > 2300 and cost_cents_usd < 3000:
                    cost_cents_native_currency = 2000
                native_currency_code = 'GBP'
            elif method in ['amazon_ca', 'amazon_au']:
                cost_cents_native_currency = math.ceil(cost_cents_usd * 1.4)
                cost_cents_native_currency_no_discounts = math.ceil(cost_cents_usd_no_discounts * 1.4)
                if cost_cents_usd > 1800 and cost_cents_usd < 2300:
                    cost_cents_native_currency = 3000
                if method == 'amazon_ca':
                    native_currency_code = 'CAD'
                elif method == 'amazon_au':
                    native_currency_code = 'AUD'
                else:
                    raise Exception(f"Unexpected {method=} HGDDFJMZDJ")
            elif method in ['amazon_fr', 'amazon_it', 'amazon_de', 'amazon_es']:
                cost_cents_native_currency = cost_cents_usd
                cost_cents_native_currency_no_discounts = cost_cents_usd_no_discounts
                native_currency_code = 'EUR'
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
            elif (cost_cents_native_currency <= 10000) and (method in ['amazon']): # The others don't support increments of 5
                cost_cents_native_currency = (cost_cents_native_currency // 500) * 500
            elif cost_cents_native_currency <= 20200:
                cost_cents_native_currency = round(cost_cents_native_currency / 1000) * 1000
            elif cost_cents_native_currency <= 200000:
                cost_cents_native_currency = math.ceil(cost_cents_native_currency / 5000) * 5000
            else:
                cost_cents_native_currency = math.ceil(cost_cents_native_currency / 10000) * 10000
            if method in ['amazon_co_uk']:
                cost_cents_usd = round(cost_cents_native_currency / 0.8)
            elif method in ['amazon_ca', 'amazon_au']:
                cost_cents_usd = round(cost_cents_native_currency / 1.4)
            else:    
                cost_cents_usd = cost_cents_native_currency
        elif method == 'pix':
            native_currency_code = 'BRL'
            cost_cents_native_currency = round(cost_cents_usd * usd_currency_rates['BRL'] / 100) * 100
            cost_cents_native_currency_no_discounts = round(cost_cents_usd_no_discounts * usd_currency_rates['BRL'] / 100) * 100

        formatted_native_currency = membership_format_native_currency(locale, native_currency_code, cost_cents_native_currency, cost_cents_usd)
        formatted_native_currency_no_discounts = membership_format_native_currency(locale, native_currency_code, cost_cents_native_currency_no_discounts, cost_cents_usd_no_discounts)

        return {
            'cost_cents_usd': cost_cents_usd,
            'cost_cents_usd_str': babel.numbers.format_currency(cost_cents_usd / 100.0, 'USD', locale=locale),
            'cost_cents_native_currency': cost_cents_native_currency,
            'cost_cents_native_currency_str_calculator': formatted_native_currency['cost_cents_native_currency_str_calculator'],
            'cost_cents_native_currency_str_calculator_no_discounts': formatted_native_currency_no_discounts['cost_cents_native_currency_str_calculator'] if (cost_cents_native_currency_no_discounts > cost_cents_native_currency) else '',
            'cost_cents_native_currency_str_button': formatted_native_currency['cost_cents_native_currency_str_button'],
            'native_currency_code': native_currency_code,
            'monthly_cents': monthly_cents,
            'monthly_cents_str': babel.numbers.format_currency(monthly_cents / 100.0, 'USD', locale=locale),
            'discounts': discounts,
            'duration': duration,
            'tier_name': membership_tier_names(locale)[tier],
        }

    data = {}
    for tier in MEMBERSHIP_TIER_COSTS.keys():
        for method in MEMBERSHIP_METHOD_DISCOUNTS.keys():
            for duration in MEMBERSHIP_DURATION_DISCOUNTS.keys():
                inputs = { 'tier': tier, 'method': method, 'duration': duration }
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
    """ Splits separate table columns into tuple values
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
        dict_column_name = column[(column.find('.') + 1):]

        tuple_values[column_count_index][dict_column_name] = row[column]
        column_index += 1

        if column_count[column_count_index] <= column_index:
            found_non_none = False
            for column_value in tuple_values[column_count_index].values():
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
    """ Splits separate table columns into tuple values
        Example: SELECT * FROM table1.*, table2.* JOIN table2 USING (id)
        Returns: tuple( {table1 dict}, {table2 dict} )
    """
    tuples = []
    for row in rows:
        tuples.append(split_columns_row(row, column_count))
    return tuples


def get_account_by_id(cursor, account_id: str) -> dict | tuple | None:
    cursor.execute('SELECT * FROM mariapersist_accounts WHERE account_id = %(account_id)s LIMIT 1', {'account_id': account_id})
    return cursor.fetchone()


def gc_notify(cursor, request_data, dont_store_errors=False):
    message = email.message_from_bytes(request_data, policy=email.policy.default)
    
    if message['Subject'] is None:
        print(f"Warning: gc_notify missing Subject for {message=}")
        return "", 404

    to_split = message['X-Original-To'].replace('+', '@').split('@')
    if len(to_split) != 3:
        print(f"Warning: gc_notify message '{message['X-Original-To']}' with wrong X-Original-To: {message['X-Original-To']}")
        return "", 404
    donation_id = receipt_id_to_donation_id(to_split[1])

    donation = None
    if donation_id is not None:
        cursor.execute('SELECT * FROM mariapersist_donations WHERE donation_id=%(donation_id)s LIMIT 1', { 'donation_id': donation_id })
        donation = cursor.fetchone()

    if donation is None:
        print(f"Warning: gc_notify message '{message['X-Original-To']}' donation_id not found {donation_id}")

    # Don't bail out yet, because confirm_membership handles this case properly, and if we
    # bail out here we don't handle multiple gift cards sent to the same address.
    # if int(donation['processing_status']) == 1:
    #     # Already confirmed.
    #     return "", 404


    message_body = "\n\n".join([item.get_payload(decode=True).decode() for item in message.get_payload() if item is not None])

    def exec_err(error_txt):
        if (not dont_store_errors) and (donation is not None):
            donation_json = orjson.loads(donation['json'])
            donation_json['gc_notify_debug'] = (donation_json.get('gc_notify_debug') or [])
            donation_json['gc_notify_debug'].append({ "error": error_txt, "message_body": message_body, "email_data": request_data.decode() })
            cursor.execute('UPDATE mariapersist_donations SET json=%(json)s WHERE donation_id = %(donation_id)s LIMIT 1', { 'donation_id': donation_id, 'json': orjson.dumps(donation_json) })
            cursor.execute('COMMIT')
        print(error_txt)
        return "", 404

    auth_results = "\n\n".join(message.get_all('Authentication-Results'))
    if "dkim=pass" not in auth_results:
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' with wrong auth_results: {auth_results}")

    if (re.search(r'<gc-orders@gc\.email\.amazon\.(com|co\.uk|fr|it|ca|de|es|com\.au|co\.jp)>$', message['From'].strip()) is None) and (re.search(r'<do-not-reply@(gift-cards\.)?amazon\.(com|co\.uk|fr|it|ca|de|es|com\.au|co\.jp)>$', message['From'].strip()) is None):
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' with wrong From: {message['From']}")

    suffixes = [
       'sent you an Amazon Gift Card!',
       'sent you an Amazon.com.au Gift Card!',
       'is waiting',
       'une carte cadeau Amazon !',
       'vous attend',
       'un buono regalo Amazon!',
       'ti aspetta',
       'Amazon Geschenkgutschein geschickt!',
       'wartet auf Sie.',
       'Tarjeta regalo de Amazon.',
       'esperando',
       'ません',
       'きました！',
    ]
    subject_stripped = message['Subject'].strip()
    if not any([subject_stripped.lower().endswith(suffix.lower()) for suffix in suffixes]):
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' with wrong Subject: {message['Subject']}")

    potential_money = re.findall(r"\n[$€£][ ]?([0123456789]+[.,][0123456789]{2})", message_body)
    if len(potential_money) == 0:
        potential_money = re.findall(r"\n([0123456789]+[.,][0123456789]{2})[ ]?[$€£]", message_body)
    if len(potential_money) == 0:
        potential_money = re.findall(r"\n([￥][ ]?[0123456789]+,000)", message_body)
    if len(potential_money) == 0:
        potential_money = re.findall(r"\n([￥][ ]?[0123456789]+)", message_body)
    if len(potential_money) == 0:
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' with no matches for potential_money")

    links = [str(link[0]) for link in re.findall(r'(https://www.amazon.(com|co\.uk|fr|it|ca|de|es|com\.au|co\.jp)/gp/r.html?[^\n)>"]+)', message_body)]
    if len(links) == 0:
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' with no matches for links")

    # Keep in sync!
    main_link = None
    domain = None
    for potential_link in links:
        if '%2Fg%2F' in potential_link:
            main_link = potential_link
            break
    if main_link is not None:
        domain = re.findall(r'amazon.(com/|co\.uk/|fr/|it/|ca/|de/|es/|com\.au/|co\.jp/)gp', main_link)[0].removesuffix('/')
        main_link = main_link.split('%2Fg%2F', 1)[1]
        main_link = main_link.split('%3F', 1)[0]
        main_link = f"https://www.amazon.{domain}/g/{main_link}"
    cursor.execute('INSERT IGNORE INTO mariapersist_giftcards (donation_id, link, email_data) VALUES (%(donation_id)s, %(link)s, %(email_data)s)', { 'donation_id': (donation_id if (donation_id is not None) else 'unknown_none'), 'link': main_link, 'email_data': request_data })
    cursor.execute('COMMIT')

    if main_link is None:
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' with no matches for main_link")
    if domain is None:
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' with no matches for domain")

    if donation is None:
        print(f"Warning: gc_notify bailing because donation is None {donation_id=}")
        return "", 404

    # Allow currencies with equal or higher exchange rate.
    allowed_domains_for_currency = {
        'USD': ['com', 'co.uk', 'fr', 'it', 'de', 'es'],
        'GBP': ['co.uk'],
        'EUR': ['com', 'co.uk', 'fr', 'it', 'de', 'es'],
        # 'CAD': ['ca', 'com.au', 'com', 'co.uk', 'fr', 'it', 'de', 'es'],
        'CAD': ['ca', 'com', 'co.uk', 'fr', 'it', 'de', 'es'],
        'AUD': ['ca', 'com.au', 'com', 'co.uk', 'fr', 'it', 'de', 'es'],
        'JPY': ['co.jp'],
    }[donation['native_currency_code']]
    if domain not in allowed_domains_for_currency:
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' with invalid domain for current currency {domain=} {donation['native_currency_code']=} {allowed_domains_for_currency=}")

    # Keep in sync!
    if '￥' in potential_money[-1]:
        money = float(potential_money[-1].replace('￥','').replace(' ','').replace(',',''))
    else:
        money = float(potential_money[-1].replace(',', '.'))
    # Allow for 5% margin
    if money * 105 < int(donation['cost_cents_native_currency']):
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' with too small amount gift card {money*110} < {donation['cost_cents_native_currency']}")

    data_value = { "links": links, "money": money }
    if not confirm_membership(cursor, donation_id, 'amazon_gc_done', data_value):
        return exec_err(f"Warning: gc_notify message '{message['X-Original-To']}' confirm_membership failed")

    return ""


# Keep in sync.
def confirm_membership(cursor, donation_id, data_key, data_value):
    cursor.execute('SELECT * FROM mariapersist_donations WHERE donation_id=%(donation_id)s LIMIT 1', { 'donation_id': donation_id })
    donation = cursor.fetchone()
    if donation is None:
        print(f"Warning: failed {data_key} request because of donation not found: {donation_id}")
        return False
    if donation['processing_status'] in [1, 6]:
        # Already confirmed
        return True
    if donation['processing_status'] not in [0, 2, 4]:
        print(f"Warning: failed {data_key} request because processing_status != 0,2,4: {donation_id}")
        return False
    # # Allow for 10% margin
    # if float(data['money']) * 110 < donation['cost_cents_native_currency']:
    #     print(f"Warning: failed {data_key} request of 'money' being too small: {data}")
    #     return False

    donation_json = orjson.loads(donation['json'])
    if donation_json['method'] not in ['payment1b_alipay', 'payment1b_alipay_cc', 'payment1b_wechat', 'payment1c_alipay', 'payment1c_alipay_cc', 'payment1c_wechat', 'payment1d_alipay', 'payment1d_alipay_cc', 'payment1d_wechat', 'payment2', 'payment2paypal', 'payment2cashapp', 'payment2revolut', 'payment2cc', 'amazon', 'amazon_co_uk', 'amazon_fr', 'amazon_it', 'amazon_ca', 'amazon_de', 'amazon_es', 'amazon_au', 'amazon_jp', 'hoodpay', 'payment3a', 'payment3a_cc', 'payment3b']:
        print(f"Warning: failed {data_key} request because method is not valid: {donation_id}")
        return False

    cursor.execute('SELECT * FROM mariapersist_accounts WHERE account_id=%(account_id)s LIMIT 1', { 'account_id': donation['account_id'] })
    account = cursor.fetchone()
    if account is None:
        print(f"Warning: failed {data_key} request because of account not found: {donation_id}")
        return False

    new_tier = int(donation_json['tier'])
    datetime_today = datetime.datetime.combine(datetime.datetime.utcnow().date(), datetime.datetime.min.time())
    new_membership_expiration = datetime_today + datetime.timedelta(days=1) + datetime.timedelta(days=31*int(donation_json['duration']))

    bonus_downloads = 0
    # ref_account_id = donation_json.get('ref_account_id')
    # ref_account_dict = None
    # if ref_account_id is not None:
    #     cursor.execute('SELECT * FROM mariapersist_accounts WHERE account_id=%(account_id)s LIMIT 1', { 'account_id': ref_account_id })
    #     ref_account_dict = cursor.fetchone()
    #     if ref_account_dict is None:
    #         print(f"Warning: failed {data_key} request because of ref_account_dict not found: {donation_id}")
    #         return False
    #     bonus_downloads = MEMBERSHIP_BONUSDOWNLOADS_PER_DAY[str(new_tier)]

    donation_json[data_key] = data_value
    for inserts in ([1,2] if get_is_membership_double_with_leeway() else [1]):
        cursor.execute('INSERT INTO mariapersist_memberships (account_id, membership_tier, membership_expiration, from_donation_id, bonus_downloads) VALUES (%(account_id)s, %(membership_tier)s, %(membership_expiration)s, %(donation_id)s, %(bonus_downloads)s)', { 'membership_tier': new_tier, 'membership_expiration': new_membership_expiration, 'account_id': donation['account_id'], 'donation_id': donation_id, 'bonus_downloads': bonus_downloads })
    # if (ref_account_dict is not None) and (bonus_downloads > 0):
    #     cursor.execute('INSERT INTO mariapersist_memberships (account_id, membership_tier, membership_expiration, from_donation_id, bonus_downloads) VALUES (%(account_id)s, 1, %(membership_expiration)s, %(donation_id)s, %(bonus_downloads)s)', { 'membership_expiration': new_membership_expiration, 'account_id': ref_account_dict['account_id'], 'donation_id': donation_id, 'bonus_downloads': bonus_downloads })
    cursor.execute('UPDATE mariapersist_donations SET json=%(json)s, processing_status=1, paid_timestamp=NOW() WHERE donation_id = %(donation_id)s LIMIT 1', { 'donation_id': donation_id, 'json': orjson.dumps(donation_json) })
    cursor.execute('COMMIT')
    return True


def payment2_check(get_cursor, payment_id):
    payment2_status = None
    for attempt in [1,2,3,4,5]:
        try:
            payment2_request = httpx.get(f"{PAYMENT2_URL}{payment_id}", headers={'x-api-key': PAYMENT2_API_KEY}, proxies=PAYMENT2_PROXIES, timeout=10.0)
            payment2_request.raise_for_status()
            payment2_status = payment2_request.json()
            break
        except Exception:
            if attempt == 5:
                raise
            time.sleep(1)
    if payment2_status['payment_status'] in ['confirmed', 'sending', 'finished']:
        if confirm_membership(get_cursor(), payment2_status['order_id'], 'payment2_status', payment2_status):
            return (payment2_status, True, True)
        else:
            return (payment2_status, False, False)
    for extra_id in (payment2_status.get('payment_extra_ids') or []):
        new_payment2_status, new_success, new_confirmed = payment2_check(get_cursor, extra_id)
        if new_confirmed:
            return (new_payment2_status, new_success, new_confirmed)
    return (payment2_status, True, False)

def payment3_check(cursor, donation_id):
    payment3_status = None
    for attempt in range(1, 100):
        try:
            data = {
                # Note that these are sorted by key.
                "mchId": 20000007,
                "mchOrderId": donation_id,
                "time": int(time.time()),
            }
            sign_str = '&'.join([f'{k}={v}' for k, v in data.items()]) + "&key=" + PAYMENT3_KEY
            sign = hashlib.md5((sign_str).encode()).hexdigest()
            response = httpx.post(f"https://{PAYMENT3_DOMAIN}/api/deposit/order-info", data={ **data, "sign": sign }, proxies=PAYMENT2_PROXIES, timeout=10.0)
            response.raise_for_status()
            payment3_status = response.json()
            if str(payment3_status['code']) != '1':
                raise Exception(f"Invalid payment3_status {donation_id=}: {payment3_status}")
            break
        except Exception:
            if attempt == 5:
                raise
            time.sleep(1)
    if str(payment3_status['data']['status']) in ['2','3']:
        if confirm_membership(cursor, donation_id, 'payment3_status', payment3_status):
            return (payment3_status, True)
        else:
            return (payment3_status, False)
    return (payment3_status, True)

def hoodpay_check(cursor, hoodpay_id, donation_id):
    hoodpay_status = httpx.get(HOODPAY_URL.split('/v1/businesses/', 1)[0] + '/v1/public/payments/hosted-page/' + hoodpay_id, headers={"Authorization": f"Bearer {HOODPAY_AUTH}"}, proxies=PAYMENT2_PROXIES, timeout=10.0).json()['data']
    if hoodpay_status['status'] in ['COMPLETED']:
        if confirm_membership(cursor, donation_id, 'hoodpay_status', hoodpay_status):
            return (hoodpay_status, True)
        else:
            return (hoodpay_status, False)
    return (hoodpay_status, True)

def make_anon_download_uri(limit_multiple, speed_kbps, path, filename, domain):
    limit_multiple_field = 'y' if limit_multiple else 'x'
    expiry = int((datetime.datetime.now(tz=datetime.timezone.utc) + datetime.timedelta(hours=2)).timestamp())
    mapped_domain = NGINX_DOMAIN_MAP.get(domain, domain)
    secure_str = f"{mapped_domain}/{limit_multiple_field}/{expiry}/{speed_kbps}/{path},{DOWNLOADS_SECRET_KEY}"
    md5 = base64.urlsafe_b64encode(hashlib.md5(secure_str.encode('utf-8')).digest()).decode('utf-8').rstrip('=')
    return f"d3/{limit_multiple_field}/{expiry}/{speed_kbps}/{urllib.parse.quote(path)}~/{md5}/{filename}"

def get_filepath_raw_from_upload_aac_metadata(upload_aac_metadata):
    if 'filepath_raw_base64' in upload_aac_metadata:
        filepath_raw_base64 = upload_aac_metadata['filepath_raw_base64']
        return base64.b64decode(filepath_raw_base64.encode())
    else:
        return upload_aac_metadata['filepath'].encode()


# From running this on https://z-lib.gs/categories:
# copy(JSON.stringify([...document.querySelectorAll('.subcategories-container')].map(div=>{const cat=div.querySelector('.category-name');return{category:cat.querySelector('a').textContent.trim(),id:cat.dataset.id,subcategories:[...div.querySelectorAll('.subcategory-name')].map(s=>{const link=s.querySelector('a');return{name:link.childNodes[0].textContent.trim(),id:link.getAttribute('href').match(/\/category\/(\d+)\//)?.[1],type:s.dataset.type,count:s.querySelector('.books-count')?.textContent.match(/\d+/)?.[0]}})}}),null,2));
ZLIB_CATEGORIES_JSON = orjson.loads(open(os.path.dirname(os.path.realpath(__file__)) + '/page/zlib_categories.json').read())
ZLIB_CATEGORIES_NAME_BY_ID = {**{cat["id"]: cat['category'] for cat in ZLIB_CATEGORIES_JSON}, **{sub["id"]: f"{cat['category']}/{sub['name']}" for cat in ZLIB_CATEGORIES_JSON for sub in cat["subcategories"]}}
ZLIB_CATEGORIES_TYPE_BY_ID = {sub["id"]: sub['type'] for cat in ZLIB_CATEGORIES_JSON for sub in cat["subcategories"]}
# If all the subcategories have the same type, assume the parent has that type too.
for category in ZLIB_CATEGORIES_JSON:
    if (len(category['subcategories']) > 0) and all(subcategory['type'] == category['subcategories'][0]['type'] for subcategory in category['subcategories']):
        ZLIB_CATEGORIES_TYPE_BY_ID[category['id']] = category['subcategories'][0]['type']

DICT_COMMENTS_NO_API_DISCLAIMER = "This page is *not* intended as an API. If you need programmatic access to this JSON, please mirror our code ( https://software.annas-archive.li/ ) and data ( https://annas-archive.li/torrents#aa_derived_mirror_metadata ) locally. For more resources, check out https://annas-archive.li/datasets and https://software.annas-archive.li/AnnaArchivist/annas-archive/-/tree/main/data-imports"

COMMON_DICT_COMMENTS = {
    "identifier": ("after", ["Typically ISBN-10 or ISBN-13."]),
    "identifierwodash": ("after", ["Same as 'identifier' but without dashes."]),
    "locator": ("after", ["Original filename or path on the Library Genesis servers."]),
    "stripped_description": ("before", ["Anna's Archive version of the 'descr' or 'description' field, with HTML tags removed or replaced with regular whitespace."]),
    "language_codes": ("before", ["Anna's Archive version of the 'language' field, where we attempted to parse it into BCP 47 tags."]),
    "cover_url_normalized": ("after", ["Anna's Archive version of the 'coverurl' field, where we attempted to turn it into a full URL."]),
    "edition_varia_normalized": ("after", ["Anna's Archive version of the 'series', 'volume', 'edition', 'periodical', and 'year' fields; combining them into a single field for display and search."]),
    "topic_descr": ("after", ["A description of the 'topic' field using the 'topics' database table, which seems to have its roots in the Kolxo3 library that Libgen was originally based on.",
                    "https://web.archive.org/web/20250303231041/https://wiki.mhut.org/content:bibliographic_data says that this field will be deprecated in favor of Dewey Decimal."]),
    "topic": ("after", ["See 'topic_descr' below."]),
    "searchable": ("after", ["This seems to indicate that the book has been OCR'ed."]),
    "generic": ("after", ["If this is set to a different md5, then that version is preferred over this one, and should be shown in search results instead."]),
    "visible": ("after", ["If this is set, the book is in fact *not* visible in Libgen, and this string describes the reason."]),
    "commentary": ("after", ["Comments left by the uploader, an admin, or an automated process."]),
    "toc": ("before", ["Table of contents. May contain HTML."]),
    "ddc": ("after", ["See also https://libgen.li/biblioservice.php?type=ddc"]),
    "udc": ("after", ["See also https://libgen.li/biblioservice.php?type=udc"]),
    "lbc": ("after", ["See also https://libgen.li/biblioservice.php?type=bbc and https://www.isko.org/cyclo/lbc"]),
    "descriptions_mapped": ("before", ["Normalized fields by Anna's Archive, taken from the various `*_add_descr` Libgen.li tables, with comments taken from the `elem_descr` table which contain metadata about these fields, as well as sometimes our own metadata.",
                                       "The names themselves are taken from `name_en` in the corresponding `elem_descr` entry (lowercased, whitespace removed), with `name_add{1,2,3}_en` to create the compound keys, such as `isbn_isbnnotes`."]),
    "identifiers_unified": ("before", ["Anna's Archive version of various identity-related fields."]),
    "classifications_unified": ("before", ["Anna's Archive version of various classification-related fields."]),
    "added_date_unified": ("before", ["Anna's Archive notion of when records were added to the source library, or when they were scraped."]),
}

# Hardcoded from the `descr_elems` table.
LGLI_EDITION_TYPE_MAPPING = {
    "b":"book",
    "ch":"book-chapter",
    "bpart":"book-part",
    "bsect":"book-section",
    "bs":"book-series",
    "bset":"book-set",
    "btrack":"book-track",
    "component":"component",
    "dataset":"dataset",
    "diss":"dissertation",
    "j":"journal",
    "a":"journal-article",
    "ji":"journal-issue",
    "jv":"journal-volume",
    "mon":"monograph",
    "oth":"other",
    "peer-review":"peer-review",
    "posted-content":"posted-content",
    "proc":"proceedings",
    "proca":"proceedings-article",
    "ref":"reference-book",
    "refent":"reference-entry",
    "rep":"report",
    "repser":"report-series",
    "s":"standard",
    "fnz":"Fanzine",
    "m":"Magazine issue",
    "col":"Collection",
    "chb":"Chapbook",
    "nonfict":"Nonfiction",
    "omni":"Omnibus",
    "nov":"Novel",
    "ant":"Anthology",
    "c":"Comics issue",
}
LGLI_ISSUE_OTHER_FIELDS = [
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
]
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
    "asin": { "label": "ASIN", "url": "https://www.amazon.com/dp/%s", "description": "Amazon Standard Identification Number"},
    "audibleasin": { "label": "Audible-ASIN", "url": "https://www.audible.com/pd/%s", "description": "Audible ASIN"},
    "bl": { "label": "BL", "url": "http://explore.bl.uk/primo_library/libweb/action/dlDisplay.do?vid=BLVU1&amp;docId=BLL01%s", "description": "The British Library"},
    "bleilerearlyyears": { "label": "Bleiler Early Years", "url": "", "description": "Richard Bleiler, Everett F. Bleiler. Science-Fiction: The Early Years. Kent State University Press, 1991, xxiii+998 p."},
    "bleilergernsback": { "label": "Bleiler Gernsback", "url": "", "description": "Everett F. Bleiler, Richard Bleiler. Science-Fiction: The Gernsback Years. Kent State University Press, 1998, xxxii+730pp"},
    "bleilersupernatural": { "label": "Bleiler Supernatural", "url": "", "description": "Everett F. Bleiler. The Guide to Supernatural Fiction. Kent State University Press, 1983, xii+723 p."},
    "bn": { "label": "BN", "url": "http://www.barnesandnoble.com/s/%s", "description": "Barnes and Noble"},
    "bnb": { "label": "BNB", "url": "http://search.bl.uk/primo_library/libweb/action/search.do?fn=search&vl(freeText0)=%s", "description": "The British National Bibliography"},
    "bnf": { "label": "BNF", "url": "http://catalogue.bnf.fr/ark:/12148/%s", "description": "Bibliotheque nationale de France"},
    "coollibbookid": { "label": "Coollib", "url": "https://coollib.ru/b/%s", "description":""},
    "copac": { "label": "COPAC", "url": "http://copac.jisc.ac.uk/id/%s?style=html", "description": "UK/Irish union catalog"},
    "crossrefbookid": { "label": "Crossref", "url": "https://data.crossref.org/depositorreport?pubid=%s", "description":""},
    "dnb": { "label": "DNB", "url": "http://d-nb.info/%s", "description": "Deutsche Nationalbibliothek"},
    "fantlabeditionid": { "label": "FantLab Edition ID", "url": "https://fantlab.ru/edition%s", "description": "Лаболатория фантастики"},
    "flibustabookid": { "label": "Flibusta", "url": "https://flibusta.is/b/%s", "description":""},
    "goodreads": { "label": "Goodreads", "url": "http://www.goodreads.com/book/show/%s", "description": "Goodreads social cataloging site", "website": "/datasets/goodreads" },
    "googlebookid": { "label": "Google Books", "url": "https://books.google.com/books?id=%s", "description": "", "website": "/datasets/gbooks"},
    "isfdbpubideditions": { "label": "ISFDB (editions)", "url": "http://www.isfdb.org/cgi-bin/pl.cgi?%s", "description": ""},
    "issn": { "label": "ISSN", "url": "https://urn.issn.org/urn:issn:%s", "description": "International Standard Serial Number"},
    "jnbjpno": { "label": "JNB/JPNO", "url": "https://iss.ndl.go.jp/api/openurl?ndl_jpno=%s&amp;locale=en", "description": "The Japanese National Bibliography"},
    "jstorstableid": { "label": "JSTOR Stable", "url": "https://www.jstor.org/stable/%s", "description": ""},
    "kbr": { "label": "KBR", "url": "https://opac.kbr.be/Library/doc/SYRACUSE/%s/", "description": "De Belgische Bibliografie/La Bibliographie de Belgique"},
    "lccn": { "label": "LCCN", "url": "http://lccn.loc.gov/%s", "description": "Library of Congress Control Number"},
    "librusecbookid": { "label": "Librusec", "url": "https://lib.rus.ec/b/%s", "description":""},
    "litmirbookid": { "label": "Litmir", "url": "https://www.litmir.me/bd/?b=%s", "description":""},
    "ltf": { "label": "LTF", "url": "http://www.tercerafundacion.net/biblioteca/ver/libro/%s", "description": "La Tercera Fundaci&#243;n"},
    "maximabookid": { "label": "Maxima", "url": "http://maxima-library.org/mob/b/%s", "description":""},
    "ndl": { "label": "NDL", "url": "http://id.ndl.go.jp/bib/%s/eng", "description": "National Diet Library"},
    "nilf": { "label": "NILF", "url": "http://nilf.it/%s/", "description": "Numero Identificativo della Letteratura Fantastica / Fantascienza"},
    "nla": { "label": "NLA", "url": "https://nla.gov.au/nla.cat-vn%s", "description": "National Library of Australia"},
    "noosfere": { "label": "NooSFere", "url": "https://www.noosfere.org/livres/niourf.asp?numlivre=%s", "description": "NooSFere"},
    "oclcworldcat": { "label": "OCLC", "url": "https://www.worldcat.org/oclc/%s", "description": "OCLC/WorldCat ID.", "website": "/datasets/oclc"},
    "openlibrary": { "label": "Open Library", "url": "https://openlibrary.org/books/%s", "description": ""},
    "pii": { "label": "PII", "url": "", "description": "Publisher Item Identifier", "website": "https://en.wikipedia.org/wiki/Publisher_Item_Identifier"},
    "pmcid": { "label": "PMC ID", "url": "https://www.ncbi.nlm.nih.gov/pmc/articles/%s/", "description": "PubMed Central ID"},
    "pmid": { "label": "PMID", "url": "https://pubmed.ncbi.nlm.nih.gov/%s/", "description": "PubMed ID"},
    "porbase": { "label": "PORBASE", "url": "http://id.bnportugal.gov.pt/bib/porbase/%s", "description": "Biblioteca Nacional de Portugal"},
    "ppn": { "label": "PPN", "url": "http://picarta.pica.nl/xslt/DB=3.9/XMLPRS=Y/PPN?PPN=%s", "description": "De Nederlandse Bibliografie Pica Productie Nummer"},
    "reginald1": { "label": "Reginald-1", "url": "", "description": "R. Reginald. Science Fiction and Fantasy Literature: A Checklist, 1700-1974, with Contemporary Science Fiction Authors II. Gale Research Co., 1979, 1141p."},
    "reginald3": { "label": "Reginald-3", "url": "", "description": "Robert Reginald. Science Fiction and Fantasy Literature, 1975-1991: A Bibliography of Science Fiction, Fantasy, and Horror Fiction Books and Nonfiction Monographs. Gale Research Inc., 1992, 1512 p."},
    "sfbg": { "label": "SFBG", "url": "http://www.sfbg.us/book/%s", "description": "Catalog of books published in Bulgaria"},
    "sfleihbuch": { "label": "SF-Leihbuch", "url": "http://www.sf-leihbuch.de/index.cfm?bid=%s", "description": "Science Fiction-Leihbuch-Datenbank"},
}
# Hardcoded from the `libgenli_elem_descr` table.
LGLI_CLASSIFICATIONS = {
    "classification": { "label": "Classification", "url": "", "description": "" },
    "classificationokp": { "label": "OKP", "url": "https://classifikators.ru/okp/%s", "description": "" },
    "classificationgostgroup": { "label": "GOST group", "url": "", "description": "", "website": "https://en.wikipedia.org/wiki/GOST" },
    "classificationoks": { "label": "OKS", "url": "", "description": "" },
    "libraryofcongressclassification": { "label": "LCC", "url": "https://catalog.loc.gov/vwebv/search?searchCode=CALL%2B&searchArg=%s&searchType=1&limitTo=none&fromYear=&toYear=&limitTo=LOCA%3Dall&limitTo=PLAC%3Dall&limitTo=TYPE%3Dall&limitTo=LANG%3Dall&recCount=25", "description": "Library of Congress Classification", "website": "https://en.wikipedia.org/wiki/Library_of_Congress_Classification" },
    "udc": { "label": "UDC", "url": "https://libgen.li/biblioservice.php?value=%s&type=udc", "description": "Universal Decimal Classification", "website": "https://en.wikipedia.org/wiki/Universal_Decimal_Classification" },
    "ddc": { "label": "DDC", "url": "https://libgen.li/biblioservice.php?value=%s&type=ddc", "description": "Dewey Decimal", "website": "https://en.wikipedia.org/wiki/List_of_Dewey_Decimal_classes" },
    "lbc": { "label": "LBC", "url": "https://libgen.li/biblioservice.php?value=%s&type=bbc", "description": "Library-Bibliographical Classification", "website": "https://www.isko.org/cyclo/lbc" },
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

LGRS_TO_UNIFIED_IDENTIFIERS_MAPPING = {
    'asin': 'asin',
    'googlebookid': 'gbooks',
    'openlibraryid': 'ol',
    'doi': 'doi',
    'issn': 'issn',
}
LGRS_TO_UNIFIED_CLASSIFICATIONS_MAPPING = {
    'udc': 'udc',
    'ddc': 'ddc',
    'lbc': 'lbc',
    'lcc': 'lcc',
}
HATHITRUST_TO_UNIFIED_CLASSIFICATIONS_MAPPING = {
    # "An access code that describes whether or not users can view the item. The access code is derived from the rights attribute. Permitted values include: allow - end users can view the item deny - end users cannot view the item Notes: Items with a copyright status of “public domain in the United States” (i.e., only users within the United States can view the item) have the value of “allow”. Items with a copyright status of “in-copyright in the United Status” (i.e., only users outside the United States can view the item) have the value of “allow”. Also see “Rights” and “Access Profile” data elements below."
    'access': 'hathi_access',
    # "A code (also referred to as “rights attribute”) that describes the copyright status, license or access. See the full list of codes: https://www.hathitrust.org/the-collection/preservation/rights-database/#attributes"
    'rights': 'hathi_rights',
    # "HathiTrust's record number for the associated bibliographic record. HathiTrust record numbers are not permanent and can change over time. URLs to HathiTrust catalog records can be constructed as follows: https://catalog.hathitrust.org/Record/record_number For example: https://catalog.hathitrust.org/Record/001285647"
    'ht_bib_key': 'hathi_ht_bib_key',
    # "Code identifying the source of the bibliographic record. Currently, the NUC code of the originating library is used for the code."
    'source': 'hathi_source',
    # "Local bibliographic record number used in the catalog of the library that contributed the item."
    'source_bib_num': 'hathi_source_bib_num',
    # "This code describes how the “Rights” code was set. See the full list of Reason Codes."
    'rights_reason_code': 'hathi_rights_reason_code',
    # "United States federal government document indicator. Permitted values include: 1- the item is a US federal government document 0 - the item is not a US federal government document"
    'us_gov_doc_flag': 'hathi_us_gov_doc_flag',
    # "The place of publication for the work. The codes included in this data element were originally provided in bytes 15-17 of the 008 MARC field. See the full list of country codes in the “MARC Code List for Countries.”"
    'pub_place': 'hathi_pub_place',
    # "Bibliographic format of the work. Definitions of format values can be found on the Library of Congress website Permitted values include: BK - monographic book SE - serial, continuing resources (e.g., journals, newspapers, periodicals) CF - computer files and electronic resources MP - maps, including atlases and sheet maps MU - music, including sheet music VM - visual material MX - mixed materials"
    'bib_fmt': 'hathi_bib_fmt',
    # "An administrative code used to share information between Zephir and HathiTrust repository.*"
    'collection_code': 'hathi_collection_code',
    # "The institution that originally contributed the content. Codes used are listed at https://www.hathitrust.org/institution_identifiers.*"
    'content_provider_code': 'hathi_content_provider_code',
    # "The institution that took responsibility for accessioning the content into HathiTrust, in cases where the content provider was not a member of HathiTrust. Codes used are listed at https://www.hathitrust.org/institution_identifiers.*"
    'responsible_entity_code': 'hathi_responsible_entity_code',
    # "The organization that digitized the content. Codes used are listed at https://www.hathitrust.org/rights_database#Sources.*"
    'digitization_agent_code': 'hathi_digitization_agent_code',
    # "Access profiles indicate whether an item has view or download restrictions. They work in combination with the rights codes (included in the hathifiles in data element “rights”) to determine user access. Permitted values include: open - Items with this value do not have any download restrictions. google - Items with this value have some download restrictions. Any user anywhere can download one page at a time. Member-affiliated users can download the full pdf. page - Items with this value can be viewed on the HathiTrust website. Users can download individual pages but cannot download the full pdf, regardless of member affiliation. page+lowres - Users can download the item in a lower resolution with a watermark only."
    'access_profile_code': 'hathi_access_profile_code',
}

UNIFIED_IDENTIFIERS = {
    "md5": { "shortenvalue": True, "label": "MD5", "website": "https://en.wikipedia.org/wiki/MD5", "description": "" },
    "header_md5": { "shortenvalue": True, "label": "Header MD5", "website": "https://en.wikipedia.org/wiki/MD5", "description": "The MD5 of the first 256KiB. Used by some Chinese file storage systems such as Baidu Netdisk. Also known as 'Slice MD5'." },
    "sha1": { "shortenvalue": True, "label": "SHA-1", "website": "https://en.wikipedia.org/wiki/SHA-1", "description": "" },
    "sha256": { "shortenvalue": True, "label": "SHA-256", "website": "https://en.wikipedia.org/wiki/SHA-2", "description": "" },
    "crc32": { "shortenvalue": True, "label": "SHA-256", "website": "https://en.wikipedia.org/wiki/CRC32", "description": "" },
    "aarecord_id": { "shortenvalue": True, "label": "AA Record ID", "website": "", "description": "Anna’s Archive record ID." },
    "openlib_source_record": { "shortenvalue": True, "label": "Open Library Source Record", "url": "https://openlibrary.org/show-records/%s", "description": "The code for a source record that Open Library imported from.", "website": "/datasets/ol" },
    "link": { "label": "Link", "url": "%s", "description": "Arbitrary external link, optionally suffixed with a description (after ###)." },
    "isbn10": { "label": "ISBN-10", "url": "https://en.wikipedia.org/wiki/Special:BookSources?isbn=%s", "description": "", "website": "https://en.wikipedia.org/wiki/ISBN" },
    "isbn13": { "label": "ISBN-13", "url": "https://en.wikipedia.org/wiki/Special:BookSources?isbn=%s", "description": "", "website": "https://en.wikipedia.org/wiki/ISBN" },
    "isbn_invalid": { "label": "ISBN Invalid", "url": "", "description": "Marked as ISBN value, but has a bad check digit or is otherwise invalid.", "website": "https://en.wikipedia.org/wiki/ISBN" },
    "isbn_cancelled": { "label": "ISBN Cancelled", "url": "", "description": "ISBN value known to be cancelled (as indicated by the source metadata).", "website": "https://en.wikipedia.org/wiki/ISBN" },
    "doi": { "label": "DOI", "url": "https://doi.org/%s", "description": "Digital Object Identifier", "website": "https://en.wikipedia.org/wiki/Digital_object_identifier" },
    "lgrsnf": { "label": "Libgen.rs Non-Fiction", "url": "https://libgen.is/json.php?fields=*&ids=%s", "description": "Repository ID for the non-fiction ('libgen') repository in Libgen.rs. Directly taken from the 'id' field in the 'updated' table. Corresponds to the 'thousands folder' torrents.", "website": "/datasets/lgrs" },
    "lgrsfic": { "label": "Libgen.rs Fiction", "url": "https://libgen.is/fiction/", "description": "Repository ID for the fiction repository in Libgen.rs. Directly taken from the 'id' field in the 'fiction' table. Corresponds to the 'thousands folder' torrents.", "website": "/datasets/lgrs" },
    "lgli": { "label": "Libgen.li File", "url": "https://libgen.li/file.php?id=%s", "description": "Global file ID in Libgen.li. Directly taken from the 'f_id' field in the 'files' table.", "website": "/datasets/lgli" },
    "zlib": { "label": "Z-Library", "url": "https://z-lib.fm/", "description": "ID in Z-Library.", "website": "/datasets/zlib" },
    "csbn": { "label": "CSBN", "url": "", "description": "China Standard Book Number, predecessor of ISBN in China", "website": "https://zh.wikipedia.org/zh-cn/%E7%BB%9F%E4%B8%80%E4%B9%A6%E5%8F%B7" },
    "ean13": { "label": "EAN-13", "url": "", "description": "", "website": "https://en.wikipedia.org/wiki/International_Article_Number" },
    "duxiu_ssid": { "label": "DuXiu SSID", "url": "", "description": "", "website": "/datasets/duxiu" },
    "duxiu_dxid": { "label": "DuXiu DXID", "url": "", "description": "", "website": "/datasets/duxiu" },
    "cadal_ssno": { "label": "CADAL SSNO", "url": "https://cadal.edu.cn/cardpage/bookCardPage?ssno=%s", "description": "", "website": "/datasets/duxiu" },
    "lgli_libgen_id": { "label": "Libgen.li libgen_id", "description": "Repository ID for the 'libgen' repository in Libgen.li. Directly taken from the 'libgen_id' field in the 'files' table. Corresponds to the 'thousands folder' torrents.", "website": "/datasets/lgli" },
    "lgli_fiction_id": { "label": "Libgen.li fiction_id", "description": "Repository ID for the 'fiction' repository in Libgen.li. Directly taken from the 'fiction_id' field in the 'files' table. Corresponds to the 'thousands folder' torrents.", "website": "/datasets/lgli" },
    "lgli_fiction_rus_id": { "label": "Libgen.li fiction_rus_id", "description": "Repository ID for the 'fiction_rus' repository in Libgen.li. Directly taken from the 'fiction_rus_id' field in the 'files' table. Corresponds to the 'thousands folder' torrents.", "website": "/datasets/lgli" },
    "lgli_comics_id": { "label": "Libgen.li comics_id", "description": "Repository ID for the 'comics' repository in Libgen.li. Directly taken from the 'comics_id' field in the 'files' table. Corresponds to the 'thousands folder' torrents.", "website": "/datasets/lgli" },
    "lgli_scimag_id": { "label": "Libgen.li scimag_id", "description": "Repository ID for the 'scimag' repository in Libgen.li. Directly taken from the 'scimag_id' field in the 'files' table. Corresponds to the 'thousands folder' torrents.", "website": "/datasets/lgli" },
    "lgli_standarts_id": { "label": "Libgen.li standarts_id", "description": "Repository ID for the 'standarts' repository in Libgen.li. Directly taken from the 'standarts_id' field in the 'files' table. Corresponds to the 'thousands folder' torrents.", "website": "/datasets/lgli" },
    "lgli_magz_id": { "label": "Libgen.li magz_id", "description": "Repository ID for the 'magz' repository in Libgen.li. Directly taken from the 'magz_id' field in the 'files' table. Corresponds to the 'thousands folder' torrents.", "website": "/datasets/lgli" },
    "filepath": { "label": "Filepath", "description": "Browse collections using their original file paths (particularly 'upload' is interesting)" },
    "server_path": { "label": "Server Path", "description": "Path on Anna’s Archive partner servers." },
    "aacid": { "shortenvalue": True, "label": "AacId", "url": "/db/aac_record/%s.json.html", "website": "/blog/annas-archive-containers.html", "description": "Anna’s Archive Container identifier." },
    "magzdb": { "label": "MagzDB Edition ID", "url": "http://magzdb.org/num/%s", "description": "ID of an individual edition of a magazine in MagzDB.", "website": "/datasets/magzdb" },
    "nexusstc": { "shortenvalue": True, "label": "Nexus/STC", "url": "https://libstc.cc/#/stc/nid:%s", "description": "ID of an individual edition of a file in Nexus/STC.", "website": "/datasets/nexusstc" },
    "ipfs_cid": { "shortenvalue": True, "label": "IPFS CID", "url": "ipfs://%s", "description": "Content Identifier (CID) of the InterPlanetary File System (IPFS).", "website": "https://ipfs.tech/" },
    "manualslib": { "label": "ManualsLib", "url": "https://www.manualslib.com/manual/%s/manual.html", "description": "File ID in ManualsLib", "website": "https://www.manualslib.com/" },
    "iso": { "label": "ISO", "url": "https://iso.org/standard/%s.html", "description": "ISO standard number.", "website": "https://iso.org/" },
    "british_standard": { "label": "British Standard", "url": "", "description": "British Standards (BS) are the standards produced by the BSI Group.", "website": "https://en.wikipedia.org/wiki/British_Standards" },
    "edsebk": { "label": "EBSCOhost eBook Index Accession Number", "url": "https://library.macewan.ca/full-record/edsebk/%s", "description": "ID in the EBSCOhost eBook Index (edsebk).", "website": "/datasets/edsebk" },
    "cerlalc": { "label": "Cerlalc ID", "url": "/cerlalc/%s", "description": "Cerlalc ID.", "website": "/datasets/cerlalc" },
    "czech_oo42hcks": { "label": "Czech Metadata ID", "url": "/czech_oo42hcks/%s", "description": "Czech metadata ID.", "website": "/datasets/czech_oo42hcks" },
    "isbngrp": { "label": "ISBN GRP ID", "url": "/isbngrp/%s", "description": "ISBN GRP ID.", "website": "/datasets/isbngrp" },
    "libby": { "label": "Libby ID", "url": "/libby/%s", "description": "Libby ID.", "website": "/datasets/libby" },
    "rgb": { "label": "Russian State Library ID", "url": "/rgb/%s", "description": "Russian State Library ID.", "website": "/datasets/rgb" },
    "trantor": { "label": "Trantor ID", "url": "/trantor/%s", "description": "Trantor ID.", "website": "/datasets/trantor" },
    "hathi": { "label": "HathiTrust ID", "url": "/hathi/%s", "description": "HathiTrust ID, or 'htid' in their metadata files.", "website": "/datasets/hathitrust" },
    "airitibooks": { "label": "Airitibooks ID", "url": "/airitibooks/%s", "description": "Airitibooks ID.", "website": "/datasets/airitibooks" },
    "bloomsbury": { "label": "Bloomsbury ID", "url": "/bloomsbury/%s", "description": "Bloomsbury ID.", "website": "/datasets/bloomsbury" },
    "chinese_architecture": { "label": "Ch_arch ID", "url": "/chinese_architecture/%s", "description": "chinese_architecture metadata ID.", "website": "/datasets/chinese_architecture" },
    "hentai": { "label": "Hentai ID", "url": "/hentai/%s", "description": "Hentai metadata ID.", "website": "/datasets/hentai" },
    "kulturpass": { "label": "Kulturpass ID", "url": "/kulturpass/%s", "description": "Kulturpass ID.", "website": "/datasets/kulturpass" },
    "czech_oo42hcks_filename": { "label": "Czech Metadata Filename", "url": "", "description": "Czech metadata canonical filename.", "website": "/datasets/czech_oo42hcks" },
    "oclc_library": { "label": "OCLC Library ID", "url": "https://worldcat.org/libraries/%s", "description": "OCLC/WorldCat partner library, from which they ingest metadata. Only added for records with less than 10 total holdings.", "website": "/datasets/oclc" },
    "gbooks_other": { "label": "Google Books 'OTHER' ID", "description": "Google Books 'industryIdentifiers' field with 'OTHER' type.", "website": "/datasets/gbooks" },
    **{LGLI_IDENTIFIERS_MAPPING.get(key, key): value for key, value in LGLI_IDENTIFIERS.items()},
    # Plus more added below!
}
UNIFIED_CLASSIFICATIONS = {
    "isbn13_prefix": { "label": "ISBN-13 Prefix", "url": "", "description": "ISBN-13 range, associated with a country or agency.", "website": "https://en.wikipedia.org/wiki/ISBN" },
    "lgrsnf_topic": { "label": "Libgen.rs Non-Fiction Topic", "description": "Libgen’s own classification system of 'topics' for non-fiction books. Obtained from the 'topic' metadata field, using the 'topics' database table, which seems to have its roots in the Kolxo3 library that Libgen was originally based on. https://web.archive.org/web/20250303231041/https://wiki.mhut.org/content:bibliographic_data says that this field will be deprecated in favor of Dewey Decimal.", "website": "/datasets/lgrs" },
    "torrent": { "label": "Torrent", "url": "/dyn/small_file/torrents/%s", "description": "Bulk torrent for long-term preservation.", "website": "/torrents" },
    "collection": { "label": "Collection", "url": "/datasets/%s", "description": "The collection on Anna’s Archive that provided data for this record.", "website": "/datasets" },
    "ia_collection": { "label": "IA Collection", "url": "https://archive.org/details/%s", "description": "Internet Archive collection which this file is part of.", "website": "https://help.archive.org/help/collections-a-basic-guide/" },
    "lang": { "label": "Language", "website": "https://en.wikipedia.org/wiki/IETF_language_tag", "description": "IETF language tag." },
    "year": { "label": "Year", "description": "Publication year." },
    "date_duxiu_filegen": { "label": "DuXiu File Generated", "website": "/datasets/duxiu", "description": "Date Anna’s Archive generated the file in the DuXiu collection." },
    "date_duxiu_meta_scrape": { "label": "DuXiu Source Scrape Date", "website": "/datasets/duxiu", "description": "Date Anna’s Archive scraped the DuXiu collection." },
    "date_file_created": { "label": "File Exiftool Created Date", "website": "/datasets/upload", "description": "Date of creation from the file’s own metadata." },
    "date_ia_file_scrape": { "label": "IA File Scraped", "website": "/datasets/ia", "description": "Date Anna’s Archive scraped the file from the Internet Archive." },
    "date_ia_record_scrape": { "label": "IA Record Scraped", "website": "/datasets/ia", "description": "Date Anna’s Archive scraped the record from the Internet Archive." },
    "date_ia_source": { "label": "IA 'publicdate' Date", "website": "/datasets/ia", "description": "The 'publicdate' metadata field on the Internet Archive website, which usually indicates when they published the file, usually shortly after scanning." },
    "date_isbndb_scrape": { "label": "ISBNdb Scrape Date", "website": "/datasets/isbndb", "description": "The date that Anna’s Archive scraped this ISBNdb record." },
    "date_lgli_source": { "label": "Libgen.li Source Date", "website": "/datasets/lgli", "description": "Date Libgen.li published this file." },
    "date_lgrsfic_source": { "label": "Libgen.rs Fiction Date", "website": "/datasets/lgrs", "description": "Date Libgen.rs Fiction published this file." },
    "date_lgrsnf_source": { "label": "Libgen.rs Non-Fiction Date", "website": "/datasets/lgrs", "description": "Date Libgen.rs Non_Fiction published this file." },
    "date_oclc_scrape": { "label": "OCLC Scrape Date", "website": "/datasets/oclc", "description": "The date that Anna’s Archive scraped this OCLC/WorldCat record." },
    "date_ol_source": { "label": "OpenLib 'created' Date", "website": "/datasets/ol", "description": "The 'created' metadata field on the Open Library, indicating when the first version of this record was created." },
    "date_upload_record": { "label": "Upload Collection Date", "website": "/datasets/upload", "description": "Date Anna’s Archive indexed this file in our 'upload' collection." },
    "date_zlib_source": { "label": "Z-Library Source Date", "website": "/datasets/zlib", "description": "Date Z-Library published this file." },
    "magzdb_pub": { "label": "MagzDB Publication ID", "url": "http://magzdb.org/j/%s", "description": "ID of a publication in MagzDB.", "website": "/datasets/magzdb" },
    "date_magzdb_meta_scrape": { "label": "MagzDB Source Scrape Date", "website": "/datasets/magzdb", "description": "Date Anna’s Archive scraped the MagzDB metadata." },
    "magzdb_keyword": { "label": "MagzDB Keyword", "url": "", "description": "Publication keyword in MagzDB (in Russian).", "website": "/datasets/magzdb" },
    "date_nexusstc_source_issued_at": { "label": "Nexus/STC Source issued_at Date", "website": "/datasets/nexusstc", "description": "Date Nexus/STC reports in their issued_at field, which is the “issuing time of the item described by record.”" },
    "date_nexusstc_source_update": { "label": "Nexus/STC Source Updated Date", "website": "/datasets/nexusstc", "description": "Date Nexus/STC last updated this record." },
    "nexusstc_tag": { "label": "Nexus/STC Tag", "url": "", "description": "Tag in Nexus/STC.", "website": "/datasets/nexusstc" },
    "orcid": { "label": "ORCID", "url": "https://orcid.org/%s", "description": "Open Researcher and Contributor ID.", "website": "https://orcid.org/" },
    "date_edsebk_meta_scrape": { "label": "EBSCOhost eBook Index Source Scrape Date", "website": "/datasets/edsebk", "description": "Date Anna’s Archive scraped the EBSCOhost metadata." },
    "edsebk_subject": { "label": "EBSCOhost eBook Index Subject", "url": "", "description": "Tag in EBSCOhost eBook Index.", "website": "/datasets/edsebk" },
    "openlib_subject": { "label": "Open Library Subject", "url": "", "description": "Tag in Open Library.", "website": "/datasets/ol" },
    "rgb_subject": { "label": "Russian State Library Subject", "url": "", "description": "Tag in Russian State Library.", "website": "/datasets/rgb" },
    "file_problem": { "label": "File Problem", "url": "", "description": "Problem type indicated by a source library.", "website": "" },
    "better_aarecord_id": { "label": "Better AA Record ID", "shortenvalue": True, "url": "", "description": "Source library has indicated this record to be better.", "website": "" },
    "content_type": { "label": "Content Type", "url": "", "description": "Content type, determined by Anna’s Archive.", "website": "" },
    "date_cerlalc_meta_scrape": { "label": "Cerlalc Source Scrape Date", "website": "/datasets/cerlalc", "description": "Date Anna’s Archive scraped the Cerlalc collection." },
    "date_czech_oo42hcks_meta_scrape": { "label": "Czech Metadata Source Scrape Date", "website": "/datasets/czech_oo42hcks", "description": "Date Anna’s Archive scraped the Czech metadata collection." },
    "date_gbooks_meta_scrape": { "label": "Google Books Source Scrape Date", "website": "/datasets/gbooks", "description": "Date Anna’s Archive scraped the Google Books collection." },
    "date_goodreads_meta_scrape": { "label": "Goodreads Source Scrape Date", "website": "/datasets/goodreads", "description": "Date Anna’s Archive scraped the Goodreads collection." },
    "date_isbngrp_meta_scrape": { "label": "ISBN GRP Source Scrape Date", "website": "/datasets/isbngrp", "description": "Date Anna’s Archive scraped the ISBN GRP collection." },
    "date_libby_meta_scrape": { "label": "Libby Source Scrape Date", "website": "/datasets/libby", "description": "Date Anna’s Archive scraped the Libby collection." },
    "date_rgb_meta_scrape": { "label": "Russian State Library Source Scrape Date", "website": "/datasets/rgb", "description": "Date Anna’s Archive scraped the Russian State Library collection." },
    "date_trantor_meta_scrape": { "label": "Trantor Source Scrape Date", "website": "/datasets/trantor", "description": "Date Anna’s Archive scraped the Trantor collection." },
    "date_hathi_source": { "label": "HathiTrust Date of Last Update", "website": "/datasets/hathitrust", "description": "The 'rights_timestamp' metadata field from HathiTrust, indicating 'Date of last update'." },
    "date_airitibooks_meta_scrape": { "label": "airitibooks Source Scrape Date", "website": "/datasets/airitibooks", "description": "Date Anna’s Archive scraped the airitibooks collection." },
    "date_bloomsbury_meta_scrape": { "label": "bloomsbury Source Scrape Date", "website": "/datasets/bloomsbury", "description": "Date Anna’s Archive scraped the bloomsbury collection." },
    "date_chinese_architecture_meta_scrape": { "label": "chinese_architecture Source Scrape Date", "website": "/datasets/chinese_architecture", "description": "Date Anna’s Archive scraped the chinese_architecture collection." },
    "date_hentai_meta_scrape": { "label": "hentai Source Scrape Date", "website": "/datasets/hentai", "description": "Date Anna’s Archive scraped the hentai collection." },
    "date_kulturpass_meta_scrape": { "label": "kulturpass Source Scrape Date", "website": "/datasets/kulturpass", "description": "Date Anna’s Archive scraped the kulturpass collection." },
    "oclc_holdings": { "label": "OCLC Holdings", "url": "", "description": "Number of library holdings (for all editions) reported by OCLC/WorldCat metadata. 'many' means 20 or more.", "website": "/datasets/oclc" },
    "oclc_editions": { "label": "OCLC Editions", "url": "", "description": "Number of editions (unique OCLC IDs) reported by OCLC/WorldCat metadata. 'many' means 20 or more.", "website": "/datasets/oclc" },
    "oclc_holdings_editions": { "label": "OCLC Holdings+Editions (to find rare books)", "shortenvalue": True, "url": "", "description": "<number of oclc_holdings>/<number of oclc_editions>. If both numbers are low (but not zero) this might be a rare book.", "website": "/datasets/oclc" },
    "oclc_isbns_holdings_editions": { "label": "OCLC ISBNs+Holdings+Editions (to find rare books)", "shortenvalue": True, "url": "", "description": "", "website": "/datasets/oclc" },
    "oclc_holdings_editions_library": { "label": "OCLC Holdings+Editions+LibraryID (to find rare books)", "shortenvalue": True, "url": "", "description": "", "website": "/datasets/oclc" },
    "oclc_isbns_holdings_editions_library": { "label": "OCLC ISBNs+Holdings+Editions+LibraryID (to find rare books)", "shortenvalue": True, "url": "", "description": "", "website": "/datasets/oclc" },
    "oclc_holdings_from_libids": { "label": "OCLC Holdings (from library_ids)", "shortenvalue": True, "url": "", "description": "", "website": "/datasets/oclc" },
    "oclc_holdings_from_shsae": { "label": "OCLC Holdings (from search_holdings_summary_all_editions)", "shortenvalue": True, "url": "", "description": "", "website": "/datasets/oclc" },
    "oclc_holdings_from_shaer": { "label": "OCLC Holdings (from search_holdings_all_editions_response)", "shortenvalue": True, "url": "", "description": "", "website": "/datasets/oclc" },
    "oclc_editions_from_shsae": { "label": "OCLC Editions (from search_holdings_summary_all_editions)", "shortenvalue": True, "url": "", "description": "", "website": "/datasets/oclc" },
    "oclc_editions_from_shaer": { "label": "OCLC Editions (from search_holdings_all_editions_response)", "shortenvalue": True, "url": "", "description": "", "website": "/datasets/oclc" },
    "oclc_from_filename": { "label": "OCLC 'From Filename'", "shortenvalue": True, "url": "", "description": "", "website": "/datasets/oclc" },
    "zlib_category_id": { "label": "Zlib Category ID", "url": "https://z-lib.fm/category/%s", "description": "Category ID on the Z-Library website.", "website": "https://z-lib.gs/categories" },
    "zlib_category_name": { "label": "Zlib Category Name", "url": "", "description": "Name for the zlib_category_id (category ID on the Z-Library website).", "website": "https://z-lib.gs/categories" },
    "hathi_access": { "label": "HathiTrust 'access'", "website": "/datasets/hathi", "description": "The 'access' field from the Hathifile." },
    "hathi_rights": { "label": "HathiTrust 'rights'", "website": "/datasets/hathi", "description": "The 'rights' field from the Hathifile." },
    "hathi_ht_bib_key": { "label": "HathiTrust 'ht_bib_key'", "website": "/datasets/hathi", "description": "The 'ht_bib_key' field from the Hathifile.", "url": "https://catalog.hathitrust.org/Record/%s" },
    "hathi_source": { "label": "HathiTrust 'source'", "website": "/datasets/hathi", "description": "The 'source' field from the Hathifile." },
    "hathi_source_bib_num": { "label": "HathiTrust 'source_bib_num'", "website": "/datasets/hathi", "description": "The 'source_bib_num' field from the Hathifile." },
    "hathi_rights_reason_code": { "label": "HathiTrust 'rights_reason_code'", "website": "/datasets/hathi", "description": "The 'rights_reason_code' field from the Hathifile." },
    "hathi_us_gov_doc_flag": { "label": "HathiTrust 'us_gov_doc_flag'", "website": "/datasets/hathi", "description": "The 'us_gov_doc_flag' field from the Hathifile." },
    "hathi_pub_place": { "label": "HathiTrust 'pub_place'", "website": "/datasets/hathi", "description": "The 'pub_place' field from the Hathifile." },
    "hathi_bib_fmt": { "label": "HathiTrust 'bib_fmt'", "website": "/datasets/hathi", "description": "The 'bib_fmt' field from the Hathifile." },
    "hathi_collection_code": { "label": "HathiTrust 'collection_code'", "website": "/datasets/hathi", "description": "The 'collection_code' field from the Hathifile." },
    "hathi_content_provider_code": { "label": "HathiTrust 'content_provider_code'", "website": "/datasets/hathi", "description": "The 'content_provider_code' field from the Hathifile." },
    "hathi_responsible_entity_code": { "label": "HathiTrust 'responsible_entity_code'", "website": "/datasets/hathi", "description": "The 'responsible_entity_code' field from the Hathifile." },
    "hathi_digitization_agent_code": { "label": "HathiTrust 'digitization_agent_code'", "website": "/datasets/hathi", "description": "The 'digitization_agent_code' field from the Hathifile." },
    "hathi_access_profile_code": { "label": "HathiTrust 'access_profile_code'", "website": "/datasets/hathi", "description": "The 'access_profile_code' field from the Hathifile." },
    "filesize_bytes": { "label": "Filesize", "description": "Filesize in bytes." },
    **{LGLI_CLASSIFICATIONS_MAPPING.get(key, key): value for key, value in LGLI_CLASSIFICATIONS.items()},
    # Plus more added below!
}

OPENLIB_TO_UNIFIED_IDENTIFIERS_MAPPING = {
    'abebooks,de': 'abebooks.de',
    'amazon': 'asin',
    'amazon.ca_asin': 'asin',
    'amazon.co.jp_asin': 'asin',
    'amazon.co.uk_asin': 'asin',
    'amazon.de_asin': 'asin',
    'amazon.it_asin': 'asin',
    'annas_archive': 'md5',
    'bibliothèque_nationale_de_france_(bnf)': 'bibliothèque_nationale_de_france',
    'british_library': 'bl',
    'british_national_bibliography': 'bnb',
    'depósito_legal_n.a.': 'depósito_legal',
    'doi': 'doi', # TODO: Do reverse lookup based on this.
    'gallica_(bnf)': 'bibliothèque_nationale_de_france',
    'google': 'gbooks',
    'harvard_university_library': 'harvard',
    'isbn_10': 'isbn10',
    'isbn_13': 'isbn13',
    'isfdb': 'isfdbpubideditions',
    'lccn_permalink': 'lccn',
    'library_of_congress': 'lccn',
    'library_of_congress_catalog_no.': 'lccn',
    'library_of_congress_catalogue_number': 'lccn',
    'national_diet_library,_japan': 'ndl',
    'oclc_numbers': 'oclc',
    **{key: key for key in UNIFIED_IDENTIFIERS.keys()},
    # Plus more added below!
}
OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING = {
    'dewey_decimal_class': 'ddc',
    'dewey_number': 'ddc',
    'lc_classifications': 'lcc',
    'library_bibliographical_classification': 'lbc',
    'udc': 'udc',
    'library_of_congress_classification_(lcc)': 'lcc',
    'dewey_decimal_classification_(ddc)': 'ddc',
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
    "dnb": "DNB",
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
    "issn": "ISSN",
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
}
# Retrieved from https://openlibrary.org/config/edition.json on 2023-07-02
ol_edition_json = orjson.loads(open(os.path.dirname(os.path.realpath(__file__)) + '/page/ol_edition.json').read())
for identifier in ol_edition_json['identifiers']:
    if 'url' in identifier:
        identifier['url'] = identifier['url'].replace('@@@', '%s')
    unified_name = identifier['name']
    if unified_name in OPENLIB_TO_UNIFIED_IDENTIFIERS_MAPPING:
        unified_name = OPENLIB_TO_UNIFIED_IDENTIFIERS_MAPPING[unified_name]
        if unified_name not in UNIFIED_IDENTIFIERS:
            raise Exception(f"unified_name '{unified_name}' should be in UNIFIED_IDENTIFIERS")
    else:
        OPENLIB_TO_UNIFIED_IDENTIFIERS_MAPPING[unified_name] = unified_name
        if unified_name not in UNIFIED_IDENTIFIERS:
            # If unified name is not in OPENLIB_TO_UNIFIED_*_MAPPING, then it *has* to be in OPENLIB_LABELS.
            label = OPENLIB_LABELS[unified_name]
            description = ''
            if identifier.get('description', '') != label:
                description = identifier.get('description', '')
            UNIFIED_IDENTIFIERS[unified_name] = { **identifier, 'label': label, 'description': description }
for classification in ol_edition_json['classifications']:
    if 'website' in classification:
        classification['website'] = classification['website'].split(' ')[0] # Sometimes there's a suffix in text..
    unified_name = classification['name']
    if unified_name in OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING:
        unified_name = OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING[unified_name]
        if unified_name not in UNIFIED_CLASSIFICATIONS:
            raise Exception(f"unified_name '{unified_name}' should be in UNIFIED_CLASSIFICATIONS")
    else:
        OPENLIB_TO_UNIFIED_CLASSIFICATIONS_MAPPING[unified_name] = unified_name
        if unified_name not in UNIFIED_CLASSIFICATIONS:
            # If unified name is not in OPENLIB_TO_UNIFIED_*_MAPPING, then it *has* to be in OPENLIB_LABELS.
            label = OPENLIB_LABELS[unified_name]
            description = ''
            if classification.get('description', '') != label:
                description = classification.get('description', '')
            UNIFIED_CLASSIFICATIONS[unified_name] = { **classification, 'label': label, 'description': description }

def init_identifiers_and_classification_unified(output_dict):
    if 'identifiers_unified' not in output_dict:
        output_dict['identifiers_unified'] = {}
    if 'classifications_unified' not in output_dict:
        output_dict['classifications_unified'] = {}

def add_identifier_unified(output_dict, name, value):
    if value is None:
        print(f"Warning: 'None' found for add_identifier_unified {name}.. {traceback.format_exc()}")
        return
    name = name.strip()
    value = str(value).strip()
    if name == 'lccn' and 'http://lccn.loc.gov/' in value:
        value = value.replace('http://lccn.loc.gov/', '') # for lccn_permalink
        value = value.split('/')[0]
    if len(value) == 0:
        return
    unified_name = OPENLIB_TO_UNIFIED_IDENTIFIERS_MAPPING.get(name, name)
    if unified_name in UNIFIED_IDENTIFIERS:
        if unified_name not in output_dict['identifiers_unified']:
            output_dict['identifiers_unified'][unified_name] = []
        if value not in output_dict['identifiers_unified'][unified_name]:
            output_dict['identifiers_unified'][unified_name].append(value)
    else:
        print(f"Warning: Unknown identifier in add_identifier_unified: {name}")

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
        if unified_name not in output_dict['classifications_unified']:
            output_dict['classifications_unified'][unified_name] = []
        if value not in output_dict['classifications_unified'][unified_name]:
            output_dict['classifications_unified'][unified_name].append(value)
    else:
        print(f"Warning: Unknown classification in add_classification_unified: {name}")

def normalize_isbn(string):
    canonical_isbn13 = isbnlib.get_canonical_isbn(string, output='isbn13')
    try:
        # Consider isbns in "reserved" regions as valid. The get_canonical_isbn above checks for valid check digit already.
        # if len(canonical_isbn13) != 13 or len(isbnlib.info(canonical_isbn13)) == 0:
        if len(canonical_isbn13) != 13:
            return ''
    except Exception:
        return ''
    return canonical_isbn13

def add_isbns_unified(output_dict, potential_isbns):
    if len(potential_isbns) == 0:
        return
    isbn10s = set()
    isbn13s = set()
    csbns = set()
    isbns_invalid = set()
    isbn13s_invalid = set()
    for potential_isbn in potential_isbns:
        potential_isbn = potential_isbn.replace('-','').replace(' ', '').strip()
        if '·' in potential_isbn:
            csbns.add(potential_isbn)
        else:
            isbn13 = normalize_isbn(potential_isbn)
            if isbn13 != '':
                isbn13s.add(isbn13)
                isbn10 = isbnlib.to_isbn10(isbn13)
                if isbnlib.is_isbn10(isbn10 or ''):
                    isbn10s.add(isbn10)
            else:
                isbns_invalid.add(potential_isbn)
    for isbn10 in isbn10s:
        add_identifier_unified(output_dict, 'isbn10', isbn10)
    for isbn13 in isbn13s:
        add_identifier_unified(output_dict, 'isbn13', isbn13)
    for isbn_invalid in isbns_invalid:
        add_identifier_unified(output_dict, 'isbn_invalid', isbn_invalid)
    for csbn in csbns:
        add_identifier_unified(output_dict, 'csbn', csbn)

def add_issn_unified(output_dict, issn):
    add_identifier_unified(output_dict, 'issn', issn.replace('-', '').strip())

def add_orcid_unified(output_dict, orcid):
    add_classification_unified(output_dict, 'orcid', orcid.replace('-', '').strip())

def merge_unified_fields(list_of_fields_unified):
    merged_sets = {}
    for fields_unified in list_of_fields_unified:
        for unified_name, values in fields_unified.items():
            if unified_name not in merged_sets:
                merged_sets[unified_name] = set()
            for value in values:
                merged_sets[unified_name].add(value)
    return { unified_name: list(merged_set) for unified_name, merged_set in merged_sets.items() }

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
    return ({ unified_name: list(merged_set) for unified_name, merged_set in merged_sets.items() }, provenance_by_code_tuple)

def get_transitive_codes(unified_codes, source_type):
    if source_type == 'aac_isbngrp':
        ret = {}
        if 'aacid' in unified_codes:
            ret['aacid'] = unified_codes['aacid']
        if 'isbngrp' in unified_codes:
            ret['isbngrp'] = unified_codes['isbngrp']
        return ret
    return unified_codes


CODES_HIGHLIGHT = ['isbn13', 'isbn10', 'csbn', 'doi', 'issn', 'duxiu_ssid', 'cadal_ssno', 'oclc']
def make_code_for_display(code_from_additional):
    return {
        'key': code_from_additional['key'],
        'value': code_from_additional['value'],
        'masked_isbn': isbnlib.mask(code_from_additional['value']) if (code_from_additional['key'] in ['isbn10', 'isbn13']) and (isbnlib.is_isbn10(code_from_additional['value']) or isbnlib.is_isbn13(code_from_additional['value'])) else '',
        'info': UNIFIED_IDENTIFIERS.get(code_from_additional['key']) or UNIFIED_CLASSIFICATIONS.get(code_from_additional['key']) or {},
        'highlight': (),
    }

def get_isbnlike(text):
    matches = set()
    # Special regex that works on filenames as well.
    for match in re.findall(r'(?:ISBN|isbn)[ _-]*([-_0-9X]{10,19})', text):
        for potential_isbn in isbnlib.get_isbnlike(match):
            if isbnlib.is_isbn13(potential_isbn) or isbnlib.is_isbn10(potential_isbn):
                matches.add(potential_isbn)

    for potential_isbn in isbnlib.get_isbnlike(text):
        # Only extract ISBN-13 when using regular matching, ISBN-10 yields too many false positives.
        if isbnlib.is_isbn13(potential_isbn):
            matches.add(potential_isbn)
    return list(matches)

SEARCH_INDEX_SHORT_LONG_MAPPING = {
    '': 'aarecords',
    'journals': 'aarecords_journals',
    'digital_lending': 'aarecords_digital_lending',
    'meta': 'aarecords_metadata',
}
def get_aarecord_id_prefix_is_metadata(id_prefix):
    return (id_prefix in ['isbndb', 'ol', 'oclc', 'duxiu_ssid', 'cadal_ssno', 'magzdb', 'nexusstc', 'edsebk', 'cerlalc', 'czech_oo42hcks', 'gbooks', 'goodreads', 'isbngrp', 'libby', 'rgb', 'trantor', 'hathi', 'airitibooks', 'bloomsbury', 'chinese_architecture', 'hentai', 'kulturpass'])

def get_aarecord_search_indexes_for_id_prefix(id_prefix):
    if get_aarecord_id_prefix_is_metadata(id_prefix):
        return ['aarecords_metadata']
    elif id_prefix == 'ia':
        return ['aarecords_digital_lending']
    elif id_prefix in ['md5', 'doi', 'nexusstc_download']:
        return ['aarecords', 'aarecords_journals']
    else:
        raise Exception(f"Unknown aarecord_id prefix: {id_prefix}")
def get_aarecord_search_index(id_prefix, content_type):
    if get_aarecord_id_prefix_is_metadata(id_prefix):
        return 'aarecords_metadata'
    elif id_prefix == 'ia':
        return 'aarecords_digital_lending'
    elif id_prefix in ['md5', 'doi', 'nexusstc_download']:
        if content_type == 'journal_article':
            return 'aarecords_journals'
        else:
            return 'aarecords'
    else:
        raise Exception(f"Unknown aarecord_id prefix: {id_prefix}")
SEARCH_INDEX_TO_ES_MAPPING = {
    'aarecords': es,
    'aarecords_journals': es_aux,
    'aarecords_digital_lending': es_aux,
    'aarecords_metadata': es_aux,
}
MAIN_SEARCH_INDEXES = ['aarecords', 'aarecords_journals']
# TODO: Look into https://discuss.elastic.co/t/score-and-relevance-across-the-shards/5371
ES_VIRTUAL_SHARDS_NUM = 12
def virtshard_for_hashed_aarecord_id(hashed_aarecord_id):
    return int.from_bytes(hashed_aarecord_id, byteorder='big', signed=False) % ES_VIRTUAL_SHARDS_NUM
def virtshard_for_aarecord_id(aarecord_id):
    return virtshard_for_hashed_aarecord_id(hashlib.md5(aarecord_id.encode()).digest())
def all_virtshards_for_index(index_name):
    return [f'{index_name}__{virtshard}' for virtshard in range(0, ES_VIRTUAL_SHARDS_NUM)]

def search_query_aggs():
    return {
        "search_content_type": { "terms": { "field": "search_only_fields.search_content_type", "size": 100 } },
        "search_extension": { "terms": { "field": "search_only_fields.search_extension", "size": 100 } },
        "search_access_types": { "terms": { "field": "search_only_fields.search_access_types", "size": 100 } },
        "search_record_sources": { "terms": { "field": "search_only_fields.search_record_sources", "size": 100 } },
        "search_most_likely_language_code": { "terms": { "field": "search_only_fields.search_most_likely_language_code", "size": 100 } },
    }

def attempt_fix_chinese_uninterrupted_text(text):
    try:
        return text.encode().decode('gbk')
    except Exception:
        return text

def attempt_fix_chinese_filepath(filepath):
    return '/'.join([attempt_fix_chinese_uninterrupted_text(part) for part in filepath.split('/')])

FILEPATH_PREFIXES_TO_HOW_USEFUL_AS_CODES = {
    'ia': 0,
    'hathi': 0,
    'scihub': 1,
    'duxiu': 2,
    'lgli': 2,
    'lgrsfic': 2,
    'lgrsnf': 2,
    'nexusstc': 2,
    'trantor': 3,
    'chinese_architecture': 3,
    'upload': 4,
    'hentai': 5, # Supersedes the upload path, even though it's not that good. Doesn't conflict with other ones.
    'magzdb': 5,
}
def prefix_filepath(prefix, filepath):
    if prefix not in FILEPATH_PREFIXES_TO_HOW_USEFUL_AS_CODES:
        raise Exception(f"prefix_filepath: {prefix=} not in {FILEPATH_PREFIXES_TO_HOW_USEFUL_AS_CODES=}")
    filepath = filepath.strip()
    if filepath == '':
        return ""
    elif filepath.startswith('\\'):
        return f"{prefix}/{filepath[1:]}"
    elif filepath.startswith('/'):
        return f"{prefix}{filepath}"
    else:
        return f"{prefix}/{filepath}"


# TODO: translate?
def marc_country_code_to_english(marc_country_code):
    marc_country_code = marc_country_code.strip()
    return MARC_COUNTRY_CODES.get(marc_country_code) or MARC_DEPRECATED_COUNTRY_CODES.get(marc_country_code) or marc_country_code

# From https://www.loc.gov/marc/countries/countries_code.html
MARC_COUNTRY_CODES = {
    "aa"  : "Albania",
    "abc" : "Alberta",
    "aca" : "Australian Capital Territory",
    "ae"  : "Algeria",
    "af"  : "Afghanistan",
    "ag"  : "Argentina",
    "ai"  : "Armenia",
    "aj"  : "Azerbaijan",
    "aku" : "Alaska",
    "alu" : "Alabama",
    "am"  : "Anguilla",
    "an"  : "Andorra",
    "ao"  : "Angola",
    "aq"  : "Antigua and Barbuda",
    "aru" : "Arkansas",
    "as"  : "American Samoa",
    "at"  : "Australia",
    "au"  : "Austria",
    "aw"  : "Aruba",
    "ay"  : "Antarctica",
    "azu" : "Arizona",
    "ba"  : "Bahrain",
    "bb"  : "Barbados",
    "bcc" : "British Columbia",
    "bd"  : "Burundi",
    "be"  : "Belgium",
    "bf"  : "Bahamas",
    "bg"  : "Bangladesh",
    "bh"  : "Belize",
    "bi"  : "British Indian Ocean Territory",
    "bl"  : "Brazil",
    "bm"  : "Bermuda Islands",
    "bn"  : "Bosnia and Herzegovina",
    "bo"  : "Bolivia",
    "bp"  : "Solomon Islands",
    "br"  : "Burma",
    "bs"  : "Botswana",
    "bt"  : "Bhutan",
    "bu"  : "Bulgaria",
    "bv"  : "Bouvet Island",
    "bw"  : "Belarus",
    "bx"  : "Brunei",
    "ca"  : "Caribbean Netherlands",
    "cau" : "California",
    "cb"  : "Cambodia",
    "cc"  : "China",
    "cd"  : "Chad",
    "ce"  : "Sri Lanka",
    "cf"  : "Congo (Brazzaville)",
    "cg"  : "Democratic Republic of the Congo",
    "ch"  : "China (Republic : 1949- )",
    "ci"  : "Croatia",
    "cj"  : "Cayman Islands",
    "ck"  : "Colombia",
    "cl"  : "Chile",
    "cm"  : "Cameroon",
    "co"  : "Curaçao",
    "cou" : "Colorado",
    "cq"  : "Comoros",
    "cr"  : "Costa Rica",
    "ctu" : "Connecticut",
    "cu"  : "Cuba",
    "cv"  : "Cabo Verde",
    "cw"  : "Cook Islands",
    "cx"  : "Central African Republic",
    "cy"  : "Cyprus",
    "dcu" : "District of Columbia",
    "deu" : "Delaware",
    "dk"  : "Denmark",
    "dm"  : "Benin",
    "dq"  : "Dominica",
    "dr"  : "Dominican Republic",
    "ea"  : "Eritrea",
    "ec"  : "Ecuador",
    "eg"  : "Equatorial Guinea",
    "em"  : "Timor-Leste",
    "enk" : "England",
    "er"  : "Estonia",
    "es"  : "El Salvador",
    "et"  : "Ethiopia",
    "fa"  : "Faroe Islands",
    "fg"  : "French Guiana",
    "fi"  : "Finland",
    "fj"  : "Fiji",
    "fk"  : "Falkland Islands",
    "flu" : "Florida",
    "fm"  : "Micronesia",
    "fp"  : "French Polynesia",
    "fr"  : "France",
    "fs"  : "Terres australes et antarctiques françaises",
    "ft"  : "Djibouti",
    "gau" : "Georgia",
    "gb"  : "Kiribati",
    "gd"  : "Grenada",
    "gg"  : "Guernsey",
    "gh"  : "Ghana",
    "gi"  : "Gibraltar",
    "gl"  : "Greenland",
    "gm"  : "Gambia",
    "go"  : "Gabon",
    "gp"  : "Guadeloupe",
    "gr"  : "Greece",
    "gs"  : "Georgia (Republic)",
    "gt"  : "Guatemala",
    "gu"  : "Guam",
    "gv"  : "Guinea",
    "gw"  : "Germany",
    "gy"  : "Guyana",
    "gz"  : "Gaza Strip",
    "hiu" : "Hawaii",
    "hm"  : "Heard and McDonald Islands",
    "ho"  : "Honduras",
    "ht"  : "Haiti",
    "hu"  : "Hungary",
    "iau" : "Iowa",
    "ic"  : "Iceland",
    "idu" : "Idaho",
    "ie"  : "Ireland",
    "ii"  : "India",
    "ilu" : "Illinois",
    "im"  : "Isle of Man",
    "inu" : "Indiana",
    "io"  : "Indonesia",
    "iq"  : "Iraq",
    "ir"  : "Iran",
    "is"  : "Israel",
    "it"  : "Italy",
    "iv"  : "Côte d'Ivoire",
    "iy"  : "Iraq-Saudi Arabia Neutral Zone",
    "ja"  : "Japan",
    "je"  : "Jersey",
    "ji"  : "Johnston Atoll",
    "jm"  : "Jamaica",
    "jo"  : "Jordan",
    "ke"  : "Kenya",
    "kg"  : "Kyrgyzstan",
    "kn"  : "North Korea",
    "ko"  : "South Korea",
    "ksu" : "Kansas",
    "ku"  : "Kuwait",
    "kv"  : "Kosovo",
    "kyu" : "Kentucky",
    "kz"  : "Kazakhstan",
    "lau" : "Louisiana",
    "lb"  : "Liberia",
    "le"  : "Lebanon",
    "lh"  : "Liechtenstein",
    "li"  : "Lithuania",
    "lo"  : "Lesotho",
    "ls"  : "Laos",
    "lu"  : "Luxembourg",
    "lv"  : "Latvia",
    "ly"  : "Libya",
    "mau" : "Massachusetts",
    "mbc" : "Manitoba",
    "mc"  : "Monaco",
    "mdu" : "Maryland",
    "meu" : "Maine",
    "mf"  : "Mauritius",
    "mg"  : "Madagascar",
    "miu" : "Michigan",
    "mj"  : "Montserrat",
    "mk"  : "Oman",
    "ml"  : "Mali",
    "mm"  : "Malta",
    "mnu" : "Minnesota",
    "mo"  : "Montenegro",
    "mou" : "Missouri",
    "mp"  : "Mongolia",
    "mq"  : "Martinique",
    "mr"  : "Morocco",
    "msu" : "Mississippi",
    "mtu" : "Montana",
    "mu"  : "Mauritania",
    "mv"  : "Moldova",
    "mw"  : "Malawi",
    "mx"  : "Mexico",
    "my"  : "Malaysia",
    "mz"  : "Mozambique",
    "nbu" : "Nebraska",
    "ncu" : "North Carolina",
    "ndu" : "North Dakota",
    "ne"  : "Netherlands",
    "nfc" : "Newfoundland and Labrador",
    "ng"  : "Niger",
    "nhu" : "New Hampshire",
    "nik" : "Northern Ireland",
    "nju" : "New Jersey",
    "nkc" : "New Brunswick",
    "nl"  : "New Caledonia",
    "nmu" : "New Mexico",
    "nn"  : "Vanuatu",
    "no"  : "Norway",
    "np"  : "Nepal",
    "nq"  : "Nicaragua",
    "nr"  : "Nigeria",
    "nsc" : "Nova Scotia",
    "ntc" : "Northwest Territories",
    "nu"  : "Nauru",
    "nuc" : "Nunavut",
    "nvu" : "Nevada",
    "nw"  : "Northern Mariana Islands",
    "nx"  : "Norfolk Island",
    "nyu" : "New York State",
    "nz"  : "New Zealand",
    "ohu" : "Ohio",
    "oku" : "Oklahoma",
    "onc" : "Ontario",
    "oru" : "Oregon",
    "ot"  : "Mayotte",
    "pau" : "Pennsylvania",
    "pc"  : "Pitcairn Island",
    "pe"  : "Peru",
    "pf"  : "Paracel Islands",
    "pg"  : "Guinea-Bissau",
    "ph"  : "Philippines",
    "pic" : "Prince Edward Island",
    "pk"  : "Pakistan",
    "pl"  : "Poland",
    "pn"  : "Panama",
    "po"  : "Portugal",
    "pp"  : "Papua New Guinea",
    "pr"  : "Puerto Rico",
    "pw"  : "Palau",
    "py"  : "Paraguay",
    "qa"  : "Qatar",
    "qea" : "Queensland",
    "quc" : "Québec",
    "rb"  : "Serbia",
    "re"  : "Réunion",
    "rh"  : "Zimbabwe",
    "riu" : "Rhode Island",
    "rm"  : "Romania",
    "ru"  : "Russia",
    "rw"  : "Rwanda",
    "sa"  : "South Africa",
    "sc"  : "Saint-Barthélemy",
    "scu" : "South Carolina",
    "sd"  : "South Sudan",
    "sdu" : "South Dakota",
    "se"  : "Seychelles",
    "sf"  : "Sao Tome and Principe",
    "sg"  : "Senegal",
    "sh"  : "Spanish North Africa",
    "si"  : "Singapore",
    "sj"  : "Sudan",
    "sl"  : "Sierra Leone",
    "sm"  : "San Marino",
    "sn"  : "Sint Maarten",
    "snc" : "Saskatchewan",
    "so"  : "Somalia",
    "sp"  : "Spain",
    "sq"  : "Eswatini",
    "sr"  : "Surinam",
    "ss"  : "Western Sahara",
    "st"  : "Saint-Martin",
    "stk" : "Scotland",
    "su"  : "Saudi Arabia",
    "sw"  : "Sweden",
    "sx"  : "Namibia",
    "sy"  : "Syria",
    "sz"  : "Switzerland",
    "ta"  : "Tajikistan",
    "tc"  : "Turks and Caicos Islands",
    "tg"  : "Togo",
    "th"  : "Thailand",
    "ti"  : "Tunisia",
    "tk"  : "Turkmenistan",
    "tl"  : "Tokelau",
    "tma" : "Tasmania",
    "tnu" : "Tennessee",
    "to"  : "Tonga",
    "tr"  : "Trinidad and Tobago",
    "ts"  : "United Arab Emirates",
    "tu"  : "Turkey",
    "tv"  : "Tuvalu",
    "txu" : "Texas",
    "tz"  : "Tanzania",
    "ua"  : "Egypt",
    "uc"  : "United States Misc. Caribbean Islands",
    "ug"  : "Uganda",
    "un"  : "Ukraine",
    "up"  : "United States Misc. Pacific Islands",
    "utu" : "Utah",
    "uv"  : "Burkina Faso",
    "uy"  : "Uruguay",
    "uz"  : "Uzbekistan",
    "vau" : "Virginia",
    "vb"  : "British Virgin Islands",
    "vc"  : "Vatican City",
    "ve"  : "Venezuela",
    "vi"  : "Virgin Islands of the United States",
    "vm"  : "Vietnam",
    "vp"  : "Various places",
    "vra" : "Victoria",
    "vtu" : "Vermont",
    "wau" : "Washington State",
    "wea" : "Western Australia",
    "wf"  : "Wallis and Futuna",
    "wiu" : "Wisconsin",
    "wj"  : "West Bank of the Jordan River",
    "wk"  : "Wake Island",
    "wlk" : "Wales",
    "ws"  : "Samoa",
    "wvu" : "West Virginia",
    "wyu" : "Wyoming",
    "xa"  : "Christmas Island (Indian Ocean)",
    "xb"  : "Cocos (Keeling) Islands",
    "xc"  : "Maldives",
    "xd"  : "Saint Kitts-Nevis",
    "xe"  : "Marshall Islands",
    "xf"  : "Midway Islands",
    "xga" : "Coral Sea Islands Territory",
    "xh"  : "Niue",
    "xj"  : "Saint Helena",
    "xk"  : "Saint Lucia",
    "xl"  : "Saint Pierre and Miquelon",
    "xm"  : "Saint Vincent and the Grenadines",
    "xn"  : "North Macedonia",
    "xna" : "New South Wales",
    "xo"  : "Slovakia",
    "xoa" : "Northern Territory",
    "xp"  : "Spratly Island",
    "xr"  : "Czech Republic",
    "xra" : "South Australia",
    "xs"  : "South Georgia and the South Sandwich Islands",
    "xv"  : "Slovenia",
    "xx"  : "Unknown",
    "xxc" : "Canada",
    "xxk" : "United Kingdom",
    "xxu" : "United States",
    "ye"  : "Yemen",
    "ykc" : "Yukon Territory",
    "za"  : "Zambia",
}
MARC_DEPRECATED_COUNTRY_CODES = {
    "ac" : "Ashmore and Cartier Islands",
    "ai" : "Anguilla",
    "air"    : "Armenian S.S.R.",
    "ajr"    : "Azerbaijan S.S.R.",
    "bwr"    : "Byelorussian S.S.R.",
    "cn" : "Canada",
    "cp" : "Canton and Enderbury Islands",
    "cs" : "Czechoslovakia",
    "cz" : "Canal Zone",
    "err"    : "Estonia",
    "ge" : "East Germany",
    "gn" : "Gilbert and Ellice Islands",
    "gsr"    : "Georgian S.S.R.",
    "hk" : "Hong Kong",
    "iu" : "Israel-Syria Demilitarized Zones",
    "iw" : "Israel-Jordan Demilitarized Zones",
    "jn" : "Jan Mayen",
    "kgr"    : "Kirghiz S.S.R.",
    "kzr"    : "Kazakh S.S.R.",
    "lir"    : "Lithuania",
    "ln" : "Central and Southern Line Islands",
    "lvr"    : "Latvia",
    "mh" : "Macao",
    "mvr"    : "Moldavian S.S.R.",
    "na" : "Netherlands Antilles",
    "nm" : "Northern Mariana Islands",
    "pt" : "Portuguese Timor",
    "rur"    : "Russian S.F.S.R.",
    "ry" : "Ryukyu Islands, Southern",
    "sb" : "Svalbard",
    "sk" : "Sikkim",
    "sv" : "Swan Islands",
    "tar"    : "Tajik S.S.R.",
    "tkr"    : "Turkmen S.S.R.",
    "tt" : "Trust Territory of the Pacific Islands",
    "ui" : "United Kingdom Misc. Islands",
    "uik"    : "United Kingdom Misc. Islands",
    "uk" : "United Kingdom",
    "unr"    : "Ukraine",
    "ur" : "Soviet Union",
    "us" : "United States",
    "uzr"    : "Uzbek S.S.R.",
    "vn" : "Vietnam, North",
    "vs" : "Vietnam, South",
    "wb" : "West Berlin",
    "xi" : "Saint Kitts-Nevis-Anguilla",
    "xxr"    : "Soviet Union",
    "ys" : "Yemen (People's Democratic Republic)",
    "yu" : "Serbia and Montenegro",
}

def aac_path_prefix():
    return "/app/aacid_small/" if AACID_SMALL_DATA_IMPORTS else "/file-data/"

def aac_spot_check_line_bytes(line_bytes, other_info):
    if line_bytes[0:1] != b'{':
        raise Exception(f"Bad JSON (does not start with {{): {line_bytes[0:500]=} {other_info=}")
    if line_bytes[-2:] != b'}\n':
        raise Exception(f"Bad JSON (does not end with }}\\n): {line_bytes[0:500]=} {other_info=}")

# TODO: for a minor speed improvement we can cache the last read block,
# and then first read the byte offsets within that block.
aac_file_thread_local = threading.local()
def get_lines_from_aac_file(cursor, collection, offsets_and_lengths):
    file_cache = getattr(aac_file_thread_local, 'file_cache', None)
    if file_cache is None:
        file_cache = aac_file_thread_local.file_cache = {}

    if collection not in file_cache:
        cursor.execute('SELECT filename FROM annas_archive_meta_aac_filenames WHERE collection = %(collection)s', { 'collection': collection })
        filename = cursor.fetchone()['filename']
        full_filepath = f'{aac_path_prefix()}{filename}'
        full_filepath_decompressed = full_filepath.replace('.seekable.zst', '')
        if os.path.exists(full_filepath_decompressed):
            file_cache[collection] = open(full_filepath_decompressed, 'rb')
        else:
            file_cache[collection] = indexed_zstd.IndexedZstdFile(full_filepath)
    file = file_cache[collection]

    lines = [None]*len(offsets_and_lengths)
    for byte_offset, byte_length, index in sorted([(row[0], row[1], index) for index, row in enumerate(offsets_and_lengths)]):
        file.seek(byte_offset)
        line_bytes = file.read(byte_length)
        if len(line_bytes) != byte_length:
            raise Exception(f"Invalid {len(line_bytes)=} != {byte_length=}")
        aac_spot_check_line_bytes(line_bytes, (byte_offset, byte_length, index))
        # Uncomment to fully verify JSON after read.
        # try:
        #     orjson.loads(line_bytes)
        # except:
        #     raise Exception(f"Bad JSON: {collection=} {byte_offset=} {byte_length=} {index=} {line_bytes=}")
        lines[index] = line_bytes
    return lines

def aa_currently_seeding(metadata):
    return ((datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.strptime(metadata['seeding_at'], "%Y-%m-%dT%H:%M:%S%z")) < datetime.timedelta(days=7)) if ('seeding_at' in metadata) else False

@functools.cache
def get_torrents_json_aa_currently_seeding_by_torrent_path():
    try:
        with engine.connect() as connection:
            connection.connection.ping(reconnect=True)
            cursor = connection.connection.cursor(pymysql.cursors.DictCursor)
            cursor.execute('SELECT 1')
    except Exception:
        return {}

    with engine.connect() as connection:
        connection.connection.ping(reconnect=True)
        cursor = connection.connection.cursor(pymysql.cursors.DictCursor)
        cursor.execute('SELECT json FROM torrents_json LIMIT 1')
        return { row['url'].split('dyn/small_file/torrents/', 1)[1]: row['aa_currently_seeding'] for row in orjson.loads(cursor.fetchone()['json']) }

@functools.cache
def get_smallstats():
    with engine.connect() as connection:
        cursor = get_cursor_ping_conn(connection)
        cursor.execute('SELECT json FROM smallstats_json LIMIT 1')
        return orjson.loads(cursor.fetchone()['json'])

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

@cachetools.cached(cache=cachetools.TTLCache(maxsize=1024, ttl=24*60*60), condition=threading.Condition())
def get_torrents_header_summary(mariapersist_engine):
    try:
        with mariapersist_engine.connect() as connection:
            cursor = get_cursor_ping_conn(connection)
            cursor.execute('SELECT file_path, JSON_EXTRACT(metadata, "$.data_size") AS data_size FROM mariapersist_small_files WHERE file_path LIKE "torrents/%" AND file_path NOT LIKE "%annas_archive_meta%" ORDER BY created, file_path LIMIT 50000')
            small_files = list(cursor.fetchall())

            summary_group_sizes = collections.defaultdict(int)

            for small_file in small_files:
                if 'hathi' in small_file['file_path']:
                    summary_group_sizes['hathi'] += int(small_file['data_size'])
                elif 'duxiu' in small_file['file_path']:
                    summary_group_sizes['duxiu'] += int(small_file['data_size'])
                elif 'cadal' in small_file['file_path']:
                    summary_group_sizes['duxiu'] += int(small_file['data_size'])
                elif 'chinese' in small_file['file_path']:
                    summary_group_sizes['duxiu'] += int(small_file['data_size'])
                elif 'twlibrary' in small_file['file_path']:
                    summary_group_sizes['duxiu'] += int(small_file['data_size'])
                elif 'magzdb' in small_file['file_path']:
                    summary_group_sizes['magzdb'] += int(small_file['data_size'])
                elif '-ia-' in small_file['file_path']:
                    summary_group_sizes['ia'] += int(small_file['data_size'])
                elif 'ia2' in small_file['file_path']:
                    summary_group_sizes['ia'] += int(small_file['data_size'])
                elif 'zlib' in small_file['file_path']:
                    summary_group_sizes['zlib'] += int(small_file['data_size'])
                elif 'libgen_li' in small_file['file_path']:
                    summary_group_sizes['libgen_li'] += int(small_file['data_size'])
                elif 'libgen_rs' in small_file['file_path']:
                    summary_group_sizes['libgen_rs'] += int(small_file['data_size'])
                elif 'scihub' in small_file['file_path']:
                    summary_group_sizes['scihub'] += int(small_file['data_size'])
                elif 'upload' in small_file['file_path']:
                    summary_group_sizes['upload'] += int(small_file['data_size'])

            return summary_group_sizes
    except Exception as err:
        print(f"Warning in get_torrents_header_summary ///// {repr(err)} ///// {traceback.format_exc()}")
        return None

# These are marked as not seeding because an issue with the torrent but are actually seeding.
# Keep in sync.
TORRENT_PATHS_PARTIALLY_BROKEN = [
    'torrents/external/libgen_li_fic/f_2869000.torrent',
    'torrents/external/libgen_li_fic/f_2896000.torrent',
    'torrents/external/libgen_li_fic/f_2945000.torrent',
    'torrents/external/libgen_li_fic/f_2966000.torrent',
    'torrents/external/libgen_li_fic/f_3412000.torrent',
    'torrents/external/libgen_li_fic/f_3453000.torrent',
    'torrents/external/libgen_li_comics/c_1137000.torrent',
    'torrents/external/libgen_li_comics/c_2086000.torrent',
    'torrents/managed_by_aa/annas_archive_data__aacid/annas_archive_data__aacid__duxiu_files__20240613T212153Z--20240613T212154Z.torrent',
    'torrents/managed_by_aa/annas_archive_data__aacid/annas_archive_data__aacid__ia2_acsmpdf_files__20240823T234348Z--20240823T234349Z.torrent',
    'torrents/managed_by_aa/annas_archive_data__aacid/annas_archive_data__aacid__ia2_acsmpdf_files__20240823T234438Z--20240823T234439Z.torrent',
    'torrents/external/libgen_li_magazines/m_1727000.torrent',
]

def torrent_group_data_from_file_path(file_path):
    group = file_path.split('/')[2]
    aac_meta_group = None
    aac_meta_prefix = 'torrents/managed_by_aa/annas_archive_meta__aacid/annas_archive_meta__aacid__'
    if file_path.startswith(aac_meta_prefix):
        aac_meta_group = file_path[len(aac_meta_prefix):].split('__', 1)[0]
        group = aac_meta_group
    aac_data_prefix = 'torrents/managed_by_aa/annas_archive_data__aacid/annas_archive_data__aacid__'
    if file_path.startswith(aac_data_prefix):
        group = file_path[len(aac_data_prefix):].split('__', 1)[0]
    if 'zlib3' in file_path:
        group = 'zlib'
    if '_ia2_' in file_path:
        group = 'ia'
    if 'duxiu' in file_path:
        group = 'duxiu'
    if 'upload' in file_path:
        group = 'upload'
    if 'magzdb_records' in file_path: # To not get magzdb from 'upload' collection.
        group = 'magzdb'
    if 'nexusstc' in file_path:
        group = 'nexusstc'
    if 'hathitrust' in file_path:
        group = 'hathitrust'
    if 'ebscohost_records' in file_path:
        group = 'other_metadata'
    if 'gbooks_records' in file_path:
        group = 'gbooks'
    if 'scihub___' in file_path:
        group = 'other_metadata'
    if 'rgb_records' in file_path:
        group = 'other_metadata'
    if 'trantor_records' in file_path:
        group = 'other_metadata'
    if 'libby_records' in file_path:
        group = 'other_metadata'
    if 'isbngrp_records' in file_path:
        group = 'other_metadata'
    if 'goodreads_records' in file_path:
        group = 'other_metadata'
    if 'cerlalc_records' in file_path:
        group = 'other_metadata'
    if 'czech_oo42hcks_records' in file_path:
        group = 'other_metadata'
    if 'isbndb' in file_path:
        group = 'other_metadata'
    if 'libgenrs_covers' in file_path:
        group = 'other_metadata'
    if 'airitibooks_records' in file_path:
        group = 'other_metadata'
    if 'bloomsbury_records' in file_path:
        group = 'other_metadata'
    if 'chinese_architecture_records' in file_path:
        group = 'other_metadata'
    if 'hentai_records' in file_path:
        group = 'other_metadata'
    if 'kulturpass_records' in file_path:
        group = 'other_metadata'
    if 'newsarch_magz_records' in file_path:
        group = 'other_metadata'
    if 'covers-2022-12' in file_path:
        group = 'other_metadata'
    if 'torrents_byteoffsets_records' in file_path:
        group = 'other_metadata'
    if 'annas-torrents-2025-07-14' in file_path:
        group = 'other_metadata'

    return { 'group': group, 'aac_meta_group': aac_meta_group }

@cachetools.cached(cache=cachetools.TTLCache(maxsize=1024, ttl=30*60), condition=threading.Condition())
def get_torrents_data(mariapersist_engine):
    with mariapersist_engine.connect() as connection:
        cursor = get_cursor_ping_conn(connection)
        # cursor.execute('SELECT mariapersist_small_files.created, mariapersist_small_files.file_path, mariapersist_small_files.metadata, s.metadata AS scrape_metadata, s.created AS scrape_created FROM mariapersist_small_files LEFT JOIN (SELECT mariapersist_torrent_scrapes.* FROM mariapersist_torrent_scrapes INNER JOIN (SELECT file_path, MAX(created) AS max_created FROM mariapersist_torrent_scrapes GROUP BY file_path) s2 ON (mariapersist_torrent_scrapes.file_path = s2.file_path AND mariapersist_torrent_scrapes.created = s2.max_created)) s USING (file_path) WHERE mariapersist_small_files.file_path LIKE "torrents/managed_by_aa/%" GROUP BY mariapersist_small_files.file_path ORDER BY created ASC, scrape_created DESC LIMIT 50000')
        cursor.execute('SELECT created, file_path, metadata FROM mariapersist_small_files WHERE mariapersist_small_files.file_path LIKE "torrents/%" ORDER BY created, file_path LIMIT 50000')
        small_files = list(cursor.fetchall())
        cursor.execute('SELECT * FROM mariapersist_torrent_scrapes INNER JOIN (SELECT file_path, MAX(created) AS max_created FROM mariapersist_torrent_scrapes GROUP BY file_path) s2 ON (mariapersist_torrent_scrapes.file_path = s2.file_path AND mariapersist_torrent_scrapes.created = s2.max_created)')
        scrapes_by_file_path = { row['file_path']: row for row in list(cursor.fetchall()) }

        group_sizes = collections.defaultdict(int)
        group_num_files = collections.defaultdict(int)
        small_file_dicts_grouped_aa = collections.defaultdict(list)
        small_file_dicts_grouped_external = collections.defaultdict(list)
        small_file_dicts_grouped_other_aa = collections.defaultdict(list)
        aac_meta_file_paths_grouped = collections.defaultdict(list)
        seeder_sizes = collections.defaultdict(int)
        group_seeder_sizes = collections.defaultdict(lambda: [0,0,0])
        for small_file in small_files:
            metadata = orjson.loads(small_file['metadata'])
            toplevel = small_file['file_path'].split('/')[1]

            torrent_group_data = torrent_group_data_from_file_path(small_file['file_path'])
            group = torrent_group_data['group']
            if torrent_group_data['aac_meta_group'] is not None:
                aac_meta_file_paths_grouped[torrent_group_data['aac_meta_group']].append(small_file['file_path'])

            if group == 'hathitrust':
                toplevel = 'managed_by_aa' # For torrents/other_aa/aa_misc_data/hathitrust_ht_text_pd_2025_03_06_non_zip_files_only.tar.zst.torrent

            scrape_row = scrapes_by_file_path.get(small_file['file_path'])
            scrape_metadata = {"scrape":{}}
            scrape_created = datetime.datetime.utcnow()
            # Make sure we actually make these
            group_seeder_sizes[group][0] += 0
            if scrape_row is not None:
                scrape_created = scrape_row['created']
                scrape_metadata = orjson.loads(scrape_row['metadata'])
                if (metadata.get('embargo') or False) is False:
                    if scrape_metadata['scrape']['seeders'] < 4:
                        seeder_sizes[0] += metadata['data_size']
                        group_seeder_sizes[group][0] += metadata['data_size']
                    elif scrape_metadata['scrape']['seeders'] < 11:
                        seeder_sizes[1] += metadata['data_size']
                        group_seeder_sizes[group][1] += metadata['data_size']
                    else:
                        seeder_sizes[2] += metadata['data_size']
                        group_seeder_sizes[group][2] += metadata['data_size']

            group_sizes[group] += metadata['data_size']
            group_num_files[group] += metadata.get('num_files') or 0
            if toplevel == 'external':
                list_to_add = small_file_dicts_grouped_external[group]
            elif toplevel == 'other_aa':
                list_to_add = small_file_dicts_grouped_other_aa[group]
            else:
                list_to_add = small_file_dicts_grouped_aa[group]
            display_name = small_file['file_path'].split('/')[-1]
            list_to_add.append({
                "sort_key": small_file['file_path'] if group in ['libgen_li_comics', 'libgen_li_fic', 'libgen_li_magazines', 'libgen_li_standarts', 'libgen_rs_fic', 'libgen_rs_non_fic', 'scihub'] else (small_file['created'].strftime("%Y-%m-%d") + small_file['file_path']),
                "created": small_file['created'].strftime("%Y-%m-%d"),
                "new": (datetime.datetime.utcnow() - datetime.timedelta(days=30)) < small_file['created'],
                "file_path": small_file['file_path'],
                "metadata": metadata,
                "aa_currently_seeding": aa_currently_seeding(metadata),
                "size_string": format_filesize(metadata['data_size']),
                "file_path_short": small_file['file_path'].replace('torrents/managed_by_aa/annas_archive_meta__aacid/', '').replace('torrents/managed_by_aa/annas_archive_data__aacid/', '').replace(f'torrents/managed_by_aa/{group}/', '').replace(f'torrents/external/{group}/', '').replace(f'torrents/other_aa/{group}/', ''),
                "display_name": display_name,
                "scrape_metadata": scrape_metadata,
                "scrape_created": scrape_created,
                "is_metadata": (('annas_archive_meta__' in small_file['file_path']) or ('.sql' in small_file['file_path']) or ('-index-' in small_file['file_path']) or ('-derived' in small_file['file_path']) or ('isbndb' in small_file['file_path']) or ('covers-' in small_file['file_path']) or ('-metadata-' in small_file['file_path']) or ('-thumbs' in small_file['file_path']) or ('.csv' in small_file['file_path'])),
                "magnet_link": f"magnet:?xt=urn:btih:{metadata['btih']}&dn={urllib.parse.quote(display_name)}&tr=udp://tracker.opentrackr.org:1337/announce",
                "temp_uuid": shortuuid.uuid(),
                "partially_broken": (small_file['file_path'] in TORRENT_PATHS_PARTIALLY_BROKEN),
                "torrent_code": 'torrent:' + small_file['file_path'].replace('torrents/','')
            })

        for key in small_file_dicts_grouped_external:
            small_file_dicts_grouped_external[key] = natsort.natsorted(small_file_dicts_grouped_external[key], key=lambda x: list(x.values()))
        for key in small_file_dicts_grouped_aa:
            small_file_dicts_grouped_aa[key] = natsort.natsorted(small_file_dicts_grouped_aa[key], key=lambda x: list(x.values()))
        for key in small_file_dicts_grouped_other_aa:
            small_file_dicts_grouped_other_aa[key] = natsort.natsorted(small_file_dicts_grouped_other_aa[key], key=lambda x: list(x.values()))

        obsolete_file_paths = [
            'torrents/managed_by_aa/zlib/pilimi-zlib-index-2022-06-28.torrent',
            'torrents/managed_by_aa/libgenli_comics/comics0__shoutout_to_tosec.torrent',
            'torrents/managed_by_aa/libgenli_comics/comics1__adopted_by_yperion.tar.torrent',
            'torrents/managed_by_aa/libgenli_comics/comics2__never_give_up_against_elsevier.tar.torrent',
            'torrents/managed_by_aa/libgenli_comics/comics4__for_science.tar.torrent',
            'torrents/managed_by_aa/libgenli_comics/comics3.0__hone_the_hachette.tar.torrent',
            'torrents/managed_by_aa/libgenli_comics/comics3.1__adopted_by_oskanios.tar.torrent',
            'torrents/managed_by_aa/libgenli_comics/c_2022_12_thousand_dirs.torrent',
            'torrents/managed_by_aa/libgenli_comics/c_2022_12_thousand_dirs_magz.torrent',
            'torrents/managed_by_aa/annas_archive_data__aacid/annas_archive_data__aacid__upload_files_duxiu_epub__20240510T045054Z--20240510T045055Z.torrent',
        ]
        for file_path_list in aac_meta_file_paths_grouped.values():
            obsolete_file_paths += file_path_list[0:-1]
        for item in small_file_dicts_grouped_other_aa['aa_derived_mirror_metadata'][0:-1]:
            obsolete_file_paths.append(item['file_path'])

        # Tack on "obsolete" fields, now that we have them
        for group in list(small_file_dicts_grouped_aa.values()) + list(small_file_dicts_grouped_external.values()) + list(small_file_dicts_grouped_other_aa.values()):
            for item in group:
                item['obsolete'] = (item['file_path'] in obsolete_file_paths)

        # TODO: exclude obsolete
        group_size_strings = { group: format_filesize(total) for group, total in group_sizes.items() }
        group_avg_size_strings = { group: format_filesize(total // group_num_files[group]) for group, total in group_sizes.items() if group in group_num_files }
        seeder_size_strings = { index: format_filesize(seeder_sizes[index]) for index in [0,1,2] }
        group_seeder_size_strings = {}
        for group, inner_seeder_sizes in group_seeder_sizes.items():
            total = sum(inner_seeder_sizes) + 1
            group_seeder_size_strings[group] = [(format_filesize(inner_seeder_sizes[index]) if inner_seeder_sizes[index] > 0 else '–') + f" ({round(inner_seeder_sizes[index]*100/total)}%)" for index in [0,1,2]]

        return {
            'small_file_dicts_grouped': {
                'managed_by_aa': dict(sorted(small_file_dicts_grouped_aa.items())),
                'external': dict(sorted(small_file_dicts_grouped_external.items())),
                'other_aa': dict(sorted(small_file_dicts_grouped_other_aa.items())),
            },
            'group_size_strings': group_size_strings,
            'group_num_files': group_num_files,
            'group_avg_size_strings': group_avg_size_strings,
            'seeder_size_strings': seeder_size_strings,
            'seeder_sizes': seeder_sizes,
            'seeder_size_total_string': format_filesize(sum(seeder_sizes.values())),
            'group_seeder_size_strings': group_seeder_size_strings,
        }

def build_pagination_pages_with_dots(primary_hits_pages, page_value, large):
    pagination_pages_with_dots = []
    for page in sorted(set(list(range(1,min(primary_hits_pages+1, (4 if large else 3)))) + list(range(max(1,page_value-1),min(page_value+2,primary_hits_pages+1))) + list(range(max(1,primary_hits_pages-(2 if large else 0)),primary_hits_pages+1)))):
        if (len(pagination_pages_with_dots) > 0) and (pagination_pages_with_dots[-1] != (page-1)):
            pagination_pages_with_dots.append('…')
        pagination_pages_with_dots.append(page)
    if len(pagination_pages_with_dots) == 0:
        return [1]
    else:
        return pagination_pages_with_dots

def escape_mysql_like(input_string):
    return input_string.replace('%', '\\%').replace('_', '\\_')

# Keep in sync.
def extract_ssid_or_ssno_from_filepath(filepath):
    for part in reversed(filepath.split('/')):
        ssid_match_underscore = re.search(r'_(\d{8})(?:\D|$)', part)
        if ssid_match_underscore is not None:
            return ssid_match_underscore[1]
    for part in reversed(filepath.split('/')):
        ssid_match = re.search(r'(?:^|\D)(\d{8})(?:\D|$)', part)
        if ssid_match is not None:
            return ssid_match[1]
    ssid_match_underscore = re.search(r'_(\d{8})(?:\D|$)', filepath)
    if ssid_match_underscore is not None:
        return ssid_match_underscore[1]
    ssid_match = re.search(r'(?:^|\D)(\d{8})(?:\D|$)', filepath)
    if ssid_match is not None:
        return ssid_match[1]
    return None

def extract_doi_from_filepath(filepath):
    filepath_without_extension = filepath
    if '.' in filepath:
        filepath_without_extension, extension = filepath.rsplit('.', 1)
        if len(extension) > 4:
            filepath_without_extension = filepath
    filepath_without_extension_split = re.split(r'[\\/]', filepath_without_extension)
    for index, part in reversed(list(enumerate(filepath_without_extension_split))):
        if part.startswith('10.'):
            if part == filepath_without_extension_split[-1]:
                return part.replace('_', '/').lower()
            else:
                return '/'.join(filepath_without_extension_split[index:]).lower()
    return None

# Taken from https://github.com/alejandrogallo/python-doi/blob/03d51be3c1f4e362523f4912058ca3cb01b98e91/src/doi/__init__.py#L82C1-L95C15
def get_clean_doi(doi):
    """Check if doi is actually a url and in that case just get
    the exact doi.

    :doi: String containing a doi
    :returns: The pure doi
    """
    doi = re.sub(r'%2F', '/', doi)
    # For pdfs
    doi = re.sub(r'\)>', ' ', doi)
    doi = re.sub(r'\)/S/URI', ' ', doi)
    doi = re.sub(r'(/abstract)', '', doi)
    doi = re.sub(r'\)$', '', doi)
    return doi.lower()

# Taken from https://github.com/alejandrogallo/python-doi/blob/03d51be3c1f4e362523f4912058ca3cb01b98e91/src/doi/__init__.py#L98C1-L125C16
def find_doi_in_text(text):
    """
    Try to find a doi in a text
    """
    text = get_clean_doi(text)
    forbidden_doi_characters = r'"\s%$^\'<>@,;:#?&'
    # Sometimes it is in the javascript defined
    var_doi = re.compile(
        r'doi(.org)?'
        r'\s*(=|:|/|\()\s*'
        r'("|\')?'
        r'(?P<doi>[^{fc}]+)'
        r'("|\'|\))?'
        .format(
            fc=forbidden_doi_characters
        ), re.I
    )

    for regex in [var_doi]:
        miter = regex.finditer(text)
        try:
            m = next(miter)
            if m:
                doi = m.group('doi').lower()
                return get_clean_doi(doi)
        except StopIteration:
            pass
    return None

def extract_ia_archive_org_from_string(string):
    return list(dict.fromkeys(re.findall(r'archive.org\/details\/([^\n\r\/ ]+)', string)))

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
    pinyin_tokenizer = getattr(pinyin_tokenizer_thread_local, 'pinyin_tokenizer', None)
    if pinyin_tokenizer is None:
        pinyin_tokenizer = pinyin_tokenizer_thread_local.pinyin_tokenizer = py_pinyin_split.PinyinTokenizer(include_nonstandard=True)

    string_with_only_letters = re.sub(r'[^a-zA-Z]', ' ', string)
    if len(string_with_only_letters) == 0:
        return False
    try:
        tokens = pinyin_tokenizer.tokenize(string_with_only_letters)
        return len(tokens) > 0
    except:
        return False

pastel_colors = [
    'hsl(0, 100%, 90%)',
    'hsl(15, 100%, 90%)',
    'hsl(30, 100%, 90%)',
    'hsl(45, 100%, 90%)',
    'hsl(60, 100%, 90%)',
    'hsl(75, 60%, 90%)',
    'hsl(90, 60%, 90%)',
    'hsl(105, 60%, 90%)',
    'hsl(120, 60%, 90%)',
    'hsl(150, 60%, 90%)',
    'hsl(180, 60%, 90%)',
    'hsl(195, 60%, 90%)',
    'hsl(210, 60%, 90%)',
    'hsl(225, 60%, 90%)',
    'hsl(240, 60%, 90%)',
    'hsl(255, 60%, 90%)',
    'hsl(270, 60%, 90%)',
    'hsl(285, 60%, 90%)',
    'hsl(300, 60%, 90%)',
    'hsl(315, 60%, 90%)',
    'hsl(330, 60%, 90%)',
    'hsl(345, 60%, 90%)',
    'hsl(10, 30%, 90%)',
    'hsl(40, 30%, 90%)',
    'hsl(80, 30%, 90%)',
    'hsl(130, 30%, 90%)',
    'hsl(170, 30%, 90%)',
    'hsl(220, 30%, 90%)',
    'hsl(260, 30%, 90%)',
    'hsl(290, 30%, 90%)'
  ]