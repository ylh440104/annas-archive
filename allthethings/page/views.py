"""
Main views module for Anna's Archive.
Contains page routes, Blueprint definition, and template rendering.
"""

from typing import Any
import os
import orjson
import re
import hashlib
import pymysql.cursors
import time
import base64
import random
import urllib.parse
import cachetools
import threading

from flask import g, Blueprint, render_template, make_response, redirect, request, send_from_directory, url_for
from flask.typing import ResponseReturnValue
from allthethings.extensions import engine, es, es_aux, mariapersist_engine
from sqlalchemy import text
from sqlalchemy.orm import Session
from flask_babel import get_locale
from config.settings import AA_EMAIL, DOWNLOADS_SECRET_KEY, FLASK_DEBUG

from allthethings.page.types import (
    Aarecord,
    AarecordWithAdditional,
    CommentsDict,
)

import allthethings.utils

# Import from new modules
from allthethings.page.helpers import (
    add_comments_to_dict,
)

from allthethings.page.sources import (
    get_zlib_book_dicts,
    get_aac_zlib3_book_dicts,
    get_ia_record_dicts,
    get_ol_book_dicts,
    get_lgrsnf_book_dicts,
    get_lgrsfic_book_dicts,
    get_lgli_file_dicts,
    get_isbndb_dicts,
    get_scihub_doi_dicts,
    get_oclc_dicts,
    get_aac_oclc_library_book_dicts,
    get_duxiu_dicts,
    get_aac_upload_book_dicts,
    get_aac_magzdb_book_dicts,
    get_aac_nexusstc_book_dicts,
    get_aac_edsebk_book_dicts,
    get_aac_cerlalc_book_dicts,
    get_aac_czech_oo42hcks_book_dicts,
    get_aac_gbooks_book_dicts,
    get_aac_goodreads_book_dicts,
    get_aac_isbngrp_book_dicts,
    get_aac_libby_book_dicts,
    get_aac_rgb_book_dicts,
    get_aac_trantor_book_dicts,
    get_aac_airitibooks_book_dicts,
    get_aac_bloomsbury_book_dicts,
    get_aac_chinese_architecture_book_dicts,
    get_aac_hentai_book_dicts,
    get_aac_kulturpass_book_dicts,
    get_aac_hathi_book_dicts,
    get_aac_huawen_library_book_dicts,
    get_aac_ptpress_book_dicts,
    get_aac_sciencereading_book_dicts,
    get_aac_shukui_book_dicts,
    get_aac_sklib_book_dicts,
    get_aac_twlibrary_book_dicts,
    get_aac_wanfang_book_dicts,
    get_aac_zjjd_book_dicts,
    get_aac_motw_book_dicts,
    get_aac_zhizhen_book_dicts,
)

from allthethings.page.aarecord import (
    get_aarecords_elasticsearch,
    get_aarecords_mysql_debug,
    get_md5_problem_type_mapping,
    add_additional_to_aarecord,
)

from allthethings.page.search import (
    search_page,
)

assert DOWNLOADS_SECRET_KEY is not None
HASHED_DOWNLOADS_SECRET_KEY = hashlib.sha256(DOWNLOADS_SECRET_KEY.encode()).digest()

page = Blueprint("page", __name__, template_folder="templates")


# Good pages to test with:
# * http://localhost:8000/zlib/1
# * http://localhost:8000/zlib/100
# * http://localhost:8000/zlib/4698900
# * http://localhost:8000/zlib/19005844
# * http://localhost:8000/zlib/2425562
# * http://localhost:8000/ol/OL100362M
# * http://localhost:8000/ol/OL33897070M
# * http://localhost:8000/ol/OL39479373M
# * http://localhost:8000/ol/OL1016679M
# * http://localhost:8000/ol/OL10045347M
# * http://localhost:8000/ol/OL1183530M
# * http://localhost:8000/ol/OL1002667M
# * http://localhost:8000/ol/OL1000021M
# * http://localhost:8000/ol/OL13573618M
# * http://localhost:8000/ol/OL999950M
# * http://localhost:8000/ol/OL998696M
# * http://localhost:8000/ol/OL22555477M
# * http://localhost:8000/ol/OL15990933M
# * http://localhost:8000/ol/OL6785286M
# * http://localhost:8000/ol/OL3296622M
# * http://localhost:8000/ol/OL2862972M
# * http://localhost:8000/ol/OL24764643M
# * http://localhost:8000/ol/OL7002375M
# * http://localhost:8000/db/source_record/get_lgrsnf_book_dicts/id/288054.json.html
# * http://localhost:8000/db/source_record/get_lgrsnf_book_dicts/id/3175616.json.html
# * http://localhost:8000/db/source_record/get_lgrsnf_book_dicts/id/2933905.json.html
# * http://localhost:8000/db/source_record/get_lgrsnf_book_dicts/id/1125703.json.html
# * http://localhost:8000/db/source_record/get_lgrsnf_book_dicts/id/59.json.html
# * http://localhost:8000/db/source_record/get_lgrsnf_book_dicts/id/1195487.json.html
# * http://localhost:8000/db/source_record/get_lgrsnf_book_dicts/id/1360257.json.html
# * http://localhost:8000/db/source_record/get_lgrsnf_book_dicts/id/357571.json.html
# * http://localhost:8000/db/source_record/get_lgrsnf_book_dicts/id/2425562.json.html
# * http://localhost:8000/db/source_record/get_lgrsnf_book_dicts/id/3354081.json.html
# * http://localhost:8000/db/source_record/get_lgrsnf_book_dicts/id/3357578.json.html
# * http://localhost:8000/db/source_record/get_lgrsnf_book_dicts/id/3357145.json.html
# * http://localhost:8000/db/source_record/get_lgrsnf_book_dicts/id/2040423.json.html
# * http://localhost:8000/db/source_record/get_lgrsfic_book_dicts/id/1314135.json.html
# * http://localhost:8000/db/source_record/get_lgrsfic_book_dicts/id/25761.json.html
# * http://localhost:8000/db/source_record/get_lgrsfic_book_dicts/id/2443846.json.html
# * http://localhost:8000/db/source_record/get_lgrsfic_book_dicts/id/2473252.json.html
# * http://localhost:8000/db/source_record/get_lgrsfic_book_dicts/id/2340232.json.html
# * http://localhost:8000/db/source_record/get_lgrsfic_book_dicts/id/1122239.json.html
# * http://localhost:8000/db/source_record/get_lgrsfic_book_dicts/id/6862.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/100.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/1635550.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/94069002.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/40122.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/21174.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/91051161.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/733269.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/156965.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/10000000.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/933304.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/97559799.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/3756440.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/91128129.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/44109.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/2264591.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/151611.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/1868248.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/1761341.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/4031847.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/2827612.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/2096298.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/96751802.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/5064830.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/1747221.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/1833886.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/3908879.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/41752.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/97768237.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/4031335.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/1842179.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/97562793.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/4029864.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/2834701.json.html
# * http://localhost:8000/db/source_record/get_lgli_file_dicts/f_id/97562143.json.html
# * http://localhost:8000/md5/8fcb740b8c13f202e89e05c4937c09ac
# * http://localhost:8000/md5/a50f2e8f2963888a976899e2c4675d70 (sacrificed for OpenLibrary annas_archive tagging testing)


# Register the search_page route on the blueprint
page.add_url_rule("/search", "search_page", search_page, methods=["GET"])
page.add_url_rule("/search/", "search_page_slash", search_page, methods=["GET"])


@page.get("/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def home_page() -> ResponseReturnValue:
    if allthethings.utils.DOWN_FOR_MAINTENANCE:
        return render_template("page/maintenance.html", header_active="home/maintenance")

    torrents_data = allthethings.utils.get_torrents_data(mariapersist_engine)
    g.gray_background = True
    return render_template("page/home.html", header_active="home/home", torrents_data=torrents_data)


@page.get("/login")
@page.get("/login/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def login_page() -> ResponseReturnValue:
    return redirect("/account", code=301)
    # return render_template("page/login.html", header_active="account")


@page.get("/about")
@page.get("/about/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def about_page() -> ResponseReturnValue:
    return redirect("/faq", code=301)


@page.get("/faq")
@page.get("/faq/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def faq_page() -> ResponseReturnValue:
    popular_ids = [
        "md5:8336332bf5877e3adbfb60ac70720cd5",  # Against intellectual monopoly
        "md5:61a1797d76fc9a511fb4326f265c957b",  # Cryptonomicon
        "md5:0d9b713d0dcda4c9832fcb056f3e4102",  # Aaron Swartz
        "md5:6963187473f4f037a28e2fe1153ca793",  # How music got free
        "md5:6ed2d768ec1668c73e4fa742e3df78d6",  # Physics
    ]
    aarecords = get_aarecords_elasticsearch(popular_ids) or []
    aarecords.sort(key=lambda aarecord: popular_ids.index(aarecord["id"]))

    return render_template(
        "page/faq.html",
        header_active="home/faq",
        aarecords=aarecords,
    )


@page.get("/security")
@page.get("/security/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def security_page() -> ResponseReturnValue:
    return redirect("/faq#security", code=301)


@page.get("/mobile")
@page.get("/mobile/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def mobile_page() -> ResponseReturnValue:
    return redirect("/faq#mobile", code=301)


@page.get("/llm")
@page.get("/llm/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def llm_page() -> ResponseReturnValue:
    return render_template("page/llm.html", header_active="home/llm")


@page.get("/browser_verification")
@page.get("/browser_verification/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def browser_verification_page() -> str:
    return render_template("page/browser_verification.html", header_active="search")


isbn_visualzation_prefix = f"{allthethings.utils.aac_path_prefix()}isbn-visualization"
isbn_visualization_latest_timestamp = ""
try:
    isbn_visualization_latest_timestamp = sorted([d for d in os.listdir(isbn_visualzation_prefix) if os.path.isdir(os.path.join(isbn_visualzation_prefix, d))])[-1]
except Exception:
    pass


@page.get("/isbn-visualization")
@page.get("/isbn-visualization/")
@page.get("/isbn-visualization/<path:filename>")
def isbn_visualization_static(filename: str = "index.html") -> ResponseReturnValue:
    if filename.startswith("prefix-data") and filename.endswith(".json"):
        filename = f"{filename}.gz"
    return send_from_directory(f"{isbn_visualzation_prefix}/{isbn_visualization_latest_timestamp}", filename, max_age=60 * 60)


@page.get("/datasets")
@page.get("/datasets/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_page() -> ResponseReturnValue:
    try:
        stats_data = allthethings.utils.get_smallstats()["dataset_stats"]
        return render_template("page/datasets.html", header_active="home/datasets", stats_data=stats_data)
    except Exception as e:
        if "timed out" in str(e):
            return "Error with datasets page, please try again.", 503
        raise


@page.get("/datasets/ia")
@page.get("/datasets/ia/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_ia_page() -> ResponseReturnValue:
    try:
        stats_data = allthethings.utils.get_smallstats()["dataset_stats"]
        return render_template("page/datasets_ia.html", header_active="home/datasets/ia", stats_data=stats_data)
    except Exception as e:
        if "timed out" in str(e):
            return "Error with datasets page, please try again.", 503
        raise


@page.get("/datasets/duxiu")
@page.get("/datasets/duxiu/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_duxiu_page() -> ResponseReturnValue:
    try:
        stats_data = allthethings.utils.get_smallstats()["dataset_stats"]
        return render_template("page/datasets_duxiu.html", header_active="home/datasets/duxiu", stats_data=stats_data)
    except Exception as e:
        if "timed out" in str(e):
            return "Error with datasets page, please try again.", 503
        raise


@page.get("/datasets/uploads")
@page.get("/datasets/uploads/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_uploads_page() -> ResponseReturnValue:
    return redirect("/datasets/upload", code=302)


@page.get("/datasets/upload")
@page.get("/datasets/upload/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_upload_page() -> ResponseReturnValue:
    try:
        stats_data = allthethings.utils.get_smallstats()["dataset_stats"]
        return render_template("page/datasets_upload.html", header_active="home/datasets/upload", stats_data=stats_data)
    except Exception as e:
        if "timed out" in str(e):
            return "Error with datasets page, please try again.", 503
        raise


@page.get("/datasets/zlibzh")
@page.get("/datasets/zlibzh/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_zlibzh_page() -> ResponseReturnValue:
    return redirect("/datasets/zlib", code=302)


@page.get("/datasets/zlib")
@page.get("/datasets/zlib/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_zlib_page() -> ResponseReturnValue:
    try:
        stats_data = allthethings.utils.get_smallstats()["dataset_stats"]
        return render_template("page/datasets_zlib.html", header_active="home/datasets/zlib", stats_data=stats_data)
    except Exception as e:
        if "timed out" in str(e):
            return "Error with datasets page, please try again.", 503
        raise


@page.get("/datasets/scihub")
@page.get("/datasets/scihub/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_scihub_page() -> ResponseReturnValue:
    try:
        stats_data = allthethings.utils.get_smallstats()["dataset_stats"]
        return render_template("page/datasets_scihub.html", header_active="home/datasets/scihub", stats_data=stats_data)
    except Exception as e:
        if "timed out" in str(e):
            return "Error with datasets page, please try again.", 503
        raise


@page.get("/datasets/libgen_rs")
@page.get("/datasets/libgen_rs/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_libgen_rs_page() -> ResponseReturnValue:
    return redirect("/datasets/lgrs", code=302)


@page.get("/datasets/lgrs")
@page.get("/datasets/lgrs/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_lgrs_page() -> ResponseReturnValue:
    try:
        stats_data = allthethings.utils.get_smallstats()["dataset_stats"]
        return render_template("page/datasets_lgrs.html", header_active="home/datasets/lgrs", stats_data=stats_data)
    except Exception as e:
        if "timed out" in str(e):
            return "Error with datasets page, please try again.", 503
        raise


@page.get("/datasets/libgen_li")
@page.get("/datasets/libgen_li/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_libgen_li_page() -> ResponseReturnValue:
    return redirect("/datasets/lgli", code=302)


@page.get("/datasets/lgli")
@page.get("/datasets/lgli/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_lgli_page() -> ResponseReturnValue:
    try:
        stats_data = allthethings.utils.get_smallstats()["dataset_stats"]
        return render_template("page/datasets_lgli.html", header_active="home/datasets/lgli", stats_data=stats_data)
    except Exception as e:
        if "timed out" in str(e):
            return "Error with datasets page, please try again.", 503
        raise


@page.get("/datasets/openlib")
@page.get("/datasets/openlib/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_openlib_page() -> ResponseReturnValue:
    return redirect("/datasets/ol", code=302)


@page.get("/datasets/ol")
@page.get("/datasets/ol/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_ol_page() -> ResponseReturnValue:
    try:
        stats_data = allthethings.utils.get_smallstats()["dataset_stats"]
        return render_template("page/datasets_ol.html", header_active="home/datasets/ol", stats_data=stats_data)
    except Exception as e:
        if "timed out" in str(e):
            return "Error with datasets page, please try again.", 503
        raise


@page.get("/datasets/worldcat")
@page.get("/datasets/worldcat/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_worldcat_page() -> ResponseReturnValue:
    return redirect("/datasets/oclc", code=302)


@page.get("/datasets/oclc")
@page.get("/datasets/oclc/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_oclc_page() -> ResponseReturnValue:
    try:
        stats_data = allthethings.utils.get_smallstats()["dataset_stats"]
        return render_template("page/datasets_oclc.html", header_active="home/datasets/oclc", stats_data=stats_data)
    except Exception as e:
        if "timed out" in str(e):
            return "Error with datasets page, please try again.", 503
        raise


@page.get("/datasets/magzdb")
@page.get("/datasets/magzdb/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_magzdb_page() -> ResponseReturnValue:
    try:
        stats_data = allthethings.utils.get_smallstats()["dataset_stats"]
        return render_template("page/datasets_magzdb.html", header_active="home/datasets/magzdb", stats_data=stats_data)
    except Exception as e:
        if "timed out" in str(e):
            return "Error with datasets page, please try again.", 503
        raise


@page.get("/datasets/nexusstc")
@page.get("/datasets/nexusstc/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_nexusstc_page() -> ResponseReturnValue:
    try:
        stats_data = allthethings.utils.get_smallstats()["dataset_stats"]
        return render_template("page/datasets_nexusstc.html", header_active="home/datasets/nexusstc", stats_data=stats_data)
    except Exception as e:
        if "timed out" in str(e):
            return "Error with datasets page, please try again.", 503
        raise


@page.get("/datasets/other_metadata")
@page.get("/datasets/other_metadata/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_other_metadata_page() -> ResponseReturnValue:
    try:
        stats_data = allthethings.utils.get_smallstats()["dataset_stats"]
        return render_template("page/datasets_other_metadata.html", header_active="home/datasets/other_metadata", stats_data=stats_data)
    except Exception as e:
        if "timed out" in str(e):
            return "Error with datasets page, please try again.", 503
        raise


@page.get("/datasets/edsebk")
@page.get("/datasets/edsebk/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_edsebk_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/cerlalc")
@page.get("/datasets/cerlalc/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_cerlalc_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/czech_oo42hcks")
@page.get("/datasets/czech_oo42hcks/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_czech_oo42hcks_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/goodreads")
@page.get("/datasets/goodreads/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_goodreads_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/isbngrp")
@page.get("/datasets/isbngrp/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_isbngrp_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/libby")
@page.get("/datasets/libby/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_libby_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/rgb")
@page.get("/datasets/rgb/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_rgb_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/trantor")
@page.get("/datasets/trantor/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_trantor_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/isbndb")
@page.get("/datasets/isbndb/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_isbndb_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/airitibooks")
@page.get("/datasets/airitibooks/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_airitibooks_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/bloomsbury")
@page.get("/datasets/bloomsbury/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_bloomsbury_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/chinese_architecture")
@page.get("/datasets/chinese_architecture/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_chinese_architecture_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/hentai")
@page.get("/datasets/hentai/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_hentai_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/kulturpass")
@page.get("/datasets/kulturpass/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_kulturpass_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/newsarch_magz")
@page.get("/datasets/newsarch_magz/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_newsarch_magz_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/huawen_library")
@page.get("/datasets/huawen_library/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_huawen_library_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/ptpress")
@page.get("/datasets/ptpress/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_ptpress_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/sciencereading")
@page.get("/datasets/sciencereading/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_sciencereading_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/shukui")
@page.get("/datasets/shukui/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_shukui_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/sklib")
@page.get("/datasets/sklib/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_sklib_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/twlibrary")
@page.get("/datasets/twlibrary/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_twlibrary_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/wanfang")
@page.get("/datasets/wanfang/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_wanfang_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/zjjd")
@page.get("/datasets/zjjd/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_zjjd_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/motw")
@page.get("/datasets/motw/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_motw_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/zhizhen")
@page.get("/datasets/zhizhen/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_zhizhen_page() -> ResponseReturnValue:
    return redirect("/datasets/other_metadata", code=302)


@page.get("/datasets/wikilib")
@page.get("/datasets/wikilib/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_wikilib_page() -> ResponseReturnValue:
    return redirect("/datasets/upload", code=302)


@page.get("/datasets/cqvip")
@page.get("/datasets/cqvip/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_cqvip_page() -> ResponseReturnValue:
    return redirect("/datasets/upload", code=302)


@page.get("/datasets/academia_edu")
@page.get("/datasets/academia_edu/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_academia_edu_page() -> ResponseReturnValue:
    return redirect("/datasets/upload", code=302)


@page.get("/datasets/hathi")
@page.get("/datasets/hathi/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_hathi_page() -> ResponseReturnValue:
    try:
        stats_data = allthethings.utils.get_smallstats()["dataset_stats"]
        return render_template("page/datasets_hathi.html", header_active="home/datasets/hathi", stats_data=stats_data)
    except Exception as e:
        if "timed out" in str(e):
            return "Error with datasets page, please try again.", 503
        raise


@page.get("/datasets/gbooks")
@page.get("/datasets/gbooks/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def datasets_gbooks_page() -> ResponseReturnValue:
    try:
        stats_data = allthethings.utils.get_smallstats()["dataset_stats"]
        return render_template("page/datasets_gbooks.html", header_active="home/datasets/gbooks", stats_data=stats_data)
    except Exception as e:
        if "timed out" in str(e):
            return "Error with datasets page, please try again.", 503
        raise


# @page.get("/datasets/isbn_ranges")
# @page.get("/datasets/isbn_ranges/")
# @allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60*3)
# def datasets_isbn_ranges_page():
#     try:
#         stats_data = allthethings.utils.get_smallstats()['dataset_stats']
#     except Exception as e:
#         if 'timed out' in str(e):
#             return "Error with datasets page, please try again.", 503
#     return render_template("page/datasets_isbn_ranges.html", header_active="home/datasets/isbn_ranges", stats_data=stats_data)


@page.get("/copyright")
@page.get("/copyright/")
@allthethings.utils.no_cache()
def copyright_page() -> ResponseReturnValue:
    if not allthethings.utils.check_is_signed_in(request.cookies, mariapersist_engine):
        return render_template("page/login_to_view.html", header_active="account/login_to_view")
    return render_template("page/copyright.html", header_active="home/copyright")


@page.get("/volunteering")
@page.get("/volunteering/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def volunteering_page() -> ResponseReturnValue:
    return render_template("page/volunteering.html", header_active="home/volunteering")


@page.get("/metadata")
@page.get("/metadata/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def metadata_page() -> ResponseReturnValue:
    return render_template("page/metadata.html", header_active="home/metadata")


@page.get("/contact")
@page.get("/contact/")
@allthethings.utils.no_cache()
def contact_page() -> ResponseReturnValue:
    with Session(mariapersist_engine) as mariapersist_session:
        cursor = allthethings.utils.get_cursor_ping(mariapersist_session)
        account_id = allthethings.utils.get_active_account_id_from_cookies(cursor, request.cookies)
        if account_id is None:
            return render_template("page/login_to_view.html", header_active="account/login_to_view")
        is_member_str = "+mb" if allthethings.utils.check_is_member(request.cookies, mariapersist_engine) else "+nt"
        return render_template("page/contact.html", header_active="home/contact", AA_EMAIL=AA_EMAIL.replace("@", f"+{account_id}{is_member_str}@"))


@page.get("/fast_download_no_more")
@page.get("/fast_download_no_more/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def fast_download_no_more_page() -> ResponseReturnValue:
    return render_template("page/fast_download_no_more.html", header_active="")


@page.get("/fast_download_not_member")
@page.get("/fast_download_not_member/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def fast_download_not_member_page() -> ResponseReturnValue:
    return render_template("page/fast_download_not_member.html", header_active="")


@page.get("/torrents")
@page.get("/torrents/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60)
def torrents_page() -> str:
    torrents_data = all_torrents_data = allthethings.utils.get_torrents_data(mariapersist_engine)

    with mariapersist_engine.connect() as connection:
        cursor = allthethings.utils.get_cursor_ping_conn(connection)
        cursor.execute('SELECT * FROM mariapersist_torrent_scrapes_histogram WHERE day > DATE_FORMAT(NOW() - INTERVAL 60 DAY, "%Y-%m-%d") ORDER BY day, seeder_group LIMIT 5000')
        histogram = list(cursor.fetchall())

        return render_template(
            "page/torrents.html",
            header_active="home/torrents",
            torrents_data=torrents_data,
            all_torrents_data=all_torrents_data,
            histogram=histogram,
            detailview=False,
        )


@page.get("/torrents/<string:group>")
@page.get("/torrents/<string:group>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60)
def torrents_group_page(group: str) -> ResponseReturnValue:
    torrents_data = all_torrents_data = allthethings.utils.get_torrents_data(mariapersist_engine)

    group_found = False
    for top_level in all_torrents_data["small_file_dicts_grouped"].keys():
        if group in all_torrents_data["small_file_dicts_grouped"][top_level]:
            torrents_data = {**all_torrents_data, "small_file_dicts_grouped": {top_level: {group: all_torrents_data["small_file_dicts_grouped"][top_level][group]}}}
            group_found = True
            break
    if not group_found:
        return "", 404

    return render_template(
        "page/torrents.html",
        header_active=f"home/torrents/{group}",
        torrents_data=torrents_data,
        all_torrents_data=all_torrents_data,
        detailview=True,
    )


@page.get("/member_codes")
@page.get("/member_codes/")
@allthethings.utils.no_cache()
def member_codes_page() -> ResponseReturnValue:
    return redirect(url_for("page.codes_page", **request.args), code=302)  # type: ignore[arg-type]


def code_make_label(bytestr: bytes) -> str:
    label = bytestr.decode(errors="replace")
    return "".join(["�" if ((not char.isprintable()) or (char.isspace() and char != " ")) else char for char in label])


def codes_prefix_matcher(s: bytes) -> bytes:
    return s.replace(b"\\", b"\\\\").replace(b"%", b"\\%").replace(b"_", b"\\_") + b"%"


@page.get("/codes")
@page.get("/codes/")
@page.post("/codes")
@page.post("/codes/")
@allthethings.utils.no_cache()
def codes_page() -> ResponseReturnValue:
    if (ddg_cookie_resp := allthethings.utils.check_for_recent_ddg_cookie_or_membership(mariapersist_engine, member_protected_page_type="codes", member_max_per_hour_per_type=60 * 3)) is not None:
        return ddg_cookie_resp

    DIR_LIST_LIMIT = 5000
    PREFIX_EXPANSION_LIMIT = 500
    INTERESTING_LABELS = [
        "filepath:⋯",
        "lgrsnf_topic:⋯",
        "zlib_category_name:⋯",
        "oclc_holdings_editions:⋯",
        "oclc_isbns_holdings_editions:⋯",
        "oclc_holdings_editions_library:⋯",
        "oclc_isbns_holdings_editions_library:⋯",
        "lang:⋯",
    ]
    FILEPATH_PREFIXES = [
        b"czech_oo42hcks_filename",
        b"filepath",
        b"lgrsnf_topic",
        b"link",
        b"server_path",
        b"zlib_category_name",
        b"torrent",
        b"collection",
        b"edsebk_subject",
        b"magzdb_keyword",
        b"file_problem",
        b"hathi_access",
        b"hathi_access_profile_code",
        b"hathi_bib_fmt",
        b"hathi_collection_code",
        b"hathi_content_provider_code",
        b"hathi_digitization_agent_code",
        b"hathi_pub_place",
        b"hathi_responsible_entity_code",
        b"hathi_rights",
        b"hathi_rights_reason_code",
        b"hathi_source",
        b"hathi_us_gov_doc_flag",
        b"content_type",
        b"lang",
        b"oclc_holdings_editions",
        b"oclc_isbns_holdings_editions",
        b"oclc_holdings_editions_library",
        b"oclc_isbns_holdings_editions_library",
        b"oclc_editions",
        b"oclc_holdings",
        b"year",
    ]

    with Session(mariapersist_engine) as mariapersist_session:
        cursor_mariapersist = allthethings.utils.get_cursor_ping(mariapersist_session)
        account_id = allthethings.utils.get_active_account_id_from_cookies(cursor_mariapersist, request.cookies)
        if account_id is None:
            return render_template("page/login_to_view.html", header_active="account/login_to_view")

    with engine.connect() as connection:
        prefix_arg = request.args.get("prefix") or ""
        if len(prefix_arg) > 0:
            prefix_b64_redirect = base64.b64encode(prefix_arg.encode()).decode()
            return redirect(f"/codes?prefix_b64={prefix_b64_redirect}", code=301)

        prefix_b64 = request.args.get("prefix_b64") or ""
        try:
            prefix_bytes = base64.b64decode(prefix_b64.replace(" ", "+"))
        except Exception:
            return "Invalid prefix_b64", 404

        try:
            raw = request.args.get("raw") or False

            cursor = allthethings.utils.get_cursor_ping_conn(connection)
            cursor.execute("""
                CREATE OR REPLACE FUNCTION fn_get_next_code(prefix VARBINARY(2000), _from VARBINARY(2000)) RETURNS VARBINARY(2000)
                NOT DETERMINISTIC
                READS SQL DATA
                BEGIN
                        DECLARE _next VARBINARY(2000);
                        DECLARE EXIT HANDLER FOR NOT FOUND RETURN "0";
                        SELECT  CONCAT(lpad(hex(row_number_order_by_code), 16), lpad(hex(dense_rank_order_by_code), 16), code)
                        INTO    _next
                        FROM    aarecords_codes
                        WHERE   code LIKE prefix AND code >= _from
                        ORDER BY
                                code
                        LIMIT 1;
                        RETURN _next;
                END
            """)

            exact_matches_aarecord_ids = []
            new_prefixes = []
            hit_max_exact_matches = False
            hit_max_dirs = False

            code_prefix = prefix_bytes.split(b":")[0]
            is_filepath = not raw and code_prefix in FILEPATH_PREFIXES
            prefix_is_dir = is_filepath and (code_prefix == prefix_bytes[:-1] or prefix_bytes[-1] in [ord("/"), ord("\\")])

            if prefix_bytes == b"":
                cursor.execute("SELECT code_prefix FROM aarecords_codes_prefixes")
                new_prefixes = [{"new_prefix": row["code_prefix"] + b":"} for row in list(cursor.fetchall())]
            else:
                max_exact_matches = 100
                cursor.execute(
                    "SELECT aarecord_id FROM aarecords_codes WHERE code = %(prefix)s ORDER BY aarecord_id LIMIT %(max_exact_matches)s",
                    {"prefix": prefix_bytes, "max_exact_matches": max_exact_matches},
                )
                exact_matches_aarecord_ids = [row["aarecord_id"].decode() for row in cursor.fetchall()]
                if len(exact_matches_aarecord_ids) == max_exact_matches:
                    hit_max_exact_matches = True

                if prefix_is_dir:
                    forward_slash_depth = prefix_bytes.count(b"/") + 1
                    back_slash_depth = prefix_bytes.count(b"\\") + 1
                    cursor.execute('SET @d = "", @r := "", @l = ""', {"prefix": prefix_bytes})
                    cursor.execute(
                        f'SELECT @r := fn_get_next_code(%(like)s, CONCAT(@d, IF(@d = @l, "0", "]")) ) AS code, @d := SUBSTRING_INDEX(@l := SUBSTRING_INDEX(SUBSTR(@r, 33), "/", %(depth)s), "\\\\", %(depth2)s) as new_prefix FROM seq_1_to_{DIR_LIST_LIMIT} WHERE @r <> "0"',
                        {"depth": forward_slash_depth, "depth2": back_slash_depth, "like": codes_prefix_matcher(prefix_bytes)},
                    )
                    new_prefixes_raw = list(cursor.fetchall())[:-1]
                    if len(new_prefixes_raw) == DIR_LIST_LIMIT - 1:
                        # better ideas for fallback?
                        hit_max_dirs = True
                    if len(new_prefixes_raw) and new_prefixes_raw[0]["code"][32:] == prefix_bytes:
                        new_prefixes_raw = new_prefixes_raw[1:]
                    new_prefixes = [
                        {
                            "code": row["code"][32:],
                            "new_prefix": row["code"][32 : len(row["new_prefix"]) + 33],
                            "row_number_order_by_code": int(row["code"][:16], 16),
                            "dense_rank_order_by_code": int(row["code"][16:32], 16),
                        }
                        for row in new_prefixes_raw
                    ]
                else:  # `not prefix_is_dir`
                    prefix_len = len(prefix_bytes)
                    cursor.execute('SET @d = CONCAT(%(prefix)s, UNHEX("00")), @r = ""', {"prefix": prefix_bytes})
                    # TODO: Since 'code' and 'aarecord_id' are binary, this might not work with multi-byte UTF-8 chars. Test (and fix) that!
                    # Ideally we should pivot to binary but there's some weirdness with mariadb trying to parse utf8mb4 in intermidiate operations
                    cursor.execute(
                        'SELECT @r := fn_get_next_code(%(like)s, CONCAT(LEFT(@d, %(len)s), CHAR(ORD(RIGHT(CONVERT(@d USING binary), 1))+1))) AS code, @d := CONVERT(SUBSTR(CONVERT(@r using binary), 33, %(len)s + 1) USING binary) as new_prefix FROM seq_1_to_10000 where @r <> "0"',
                        {"like": codes_prefix_matcher(prefix_bytes), "len": prefix_len},
                    )
                    new_prefixes_raw = list(cursor.fetchall())[:-1]
                    new_prefixes = [
                        {
                            "code": row["code"][32:],
                            "new_prefix": row["new_prefix"],
                            "row_number_order_by_code": int(row["code"][:16], 16),
                            "dense_rank_order_by_code": int(row["code"][16:32], 16),
                        }
                        for row in new_prefixes_raw
                    ]

            prefix_rows = []
            for i, new_prefix_g in enumerate(new_prefixes):
                disable_prefix_expansion = i > PREFIX_EXPANSION_LIMIT
                new_prefix = new_prefix_g["new_prefix"]
                first_record = new_prefix_g
                last_record = None
                if "row_number_order_by_code" not in first_record:
                    cursor.execute(
                        "SELECT code, row_number_order_by_code, dense_rank_order_by_code FROM aarecords_codes WHERE code LIKE %(like)s ORDER BY code, aarecord_id LIMIT 1",
                        {"like": codes_prefix_matcher(new_prefix)},
                    )
                    first_record = cursor.fetchone()

                if (
                    (disable_prefix_expansion or prefix_bytes == b"" or is_filepath and first_record["code"] == new_prefix)
                    and i + 1 < len(new_prefixes)
                    and "row_number_order_by_code" in new_prefixes[i + 1]
                ):
                    last_record = {
                        "code": new_prefix,
                        "row_number_order_by_code": new_prefixes[i + 1]["row_number_order_by_code"] - 1,
                        "dense_rank_order_by_code": new_prefixes[i + 1]["dense_rank_order_by_code"] - 1,
                    }
                else:
                    cursor.execute(
                        "SELECT code, row_number_order_by_code, dense_rank_order_by_code FROM aarecords_codes WHERE code LIKE %(like)s ORDER BY code DESC, aarecord_id DESC LIMIT 1",
                        {"like": codes_prefix_matcher(new_prefix)},
                    )
                    last_record = cursor.fetchone()

                if (first_record["code"] == last_record["code"]) and (prefix_bytes != b""):
                    code = first_record["code"]
                    assert isinstance(code, bytes)
                    code_b64 = base64.b64encode(code).decode()
                    label = code_make_label(code)
                    highlight = None
                    if prefix_is_dir:
                        label = code_make_label(code[len(prefix_bytes) :])
                        highlight = re.search("[/\\\\]", label)
                        highlight = highlight.end() if highlight is not None else None

                    prefix_rows.append(
                        {
                            "label": label,
                            "records": last_record["row_number_order_by_code"] - first_record["row_number_order_by_code"] + 1,
                            "link": f"/codes?prefix_b64={code_b64}",
                            "highlight": highlight,
                        }
                    )
                else:
                    longest_prefix = new_prefix
                    if prefix_bytes != b"":
                        assert isinstance(first_record["code"], bytes)
                        assert isinstance(last_record["code"], bytes)
                        longest_prefix = os.path.commonprefix([first_record["code"], last_record["code"]])
                    label = code_make_label(longest_prefix)
                    highlight = None
                    if prefix_is_dir:
                        longest_prefix = longest_prefix[: (max(longest_prefix.rfind(b"/"), longest_prefix.rfind(b"\\"))) + 1]
                        label = code_make_label(longest_prefix[len(prefix_bytes) :])
                        highlight = re.search("[/\\\\]", label)
                        highlight = highlight.end() if highlight is not None else None
                        highlight = None if highlight == len(label) else highlight
                    longest_prefix_b64 = base64.b64encode(longest_prefix).decode()
                    prefix_rows.append(
                        {
                            "label": label if prefix_is_dir else (f"{label}⋯"),
                            "codes": last_record["dense_rank_order_by_code"] - first_record["dense_rank_order_by_code"] + 1,
                            "records": last_record["row_number_order_by_code"] - first_record["row_number_order_by_code"] + 1,
                            "link": f"/codes?prefix_b64={longest_prefix_b64}",
                            "highlight": highlight,
                            "code_item": allthethings.utils.make_code_for_display({"key": label[:-1], "value": ""}) if prefix_bytes == b"" else None,
                        }
                    )

            bad_unicode = False
            try:
                prefix_bytes.decode()
            except Exception:
                bad_unicode = True

            prefix_label = code_make_label(prefix_bytes)
            if "�" in prefix_label:
                bad_unicode = True

            code_item = None
            if ":" in prefix_label:
                key, value = prefix_label.split(":", 1)
                code_item = allthethings.utils.make_code_for_display({"key": key, "value": value})

            dir_path = None
            if prefix_is_dir:
                dir_path = [{"label": code_make_label(code_prefix + b":"), "link": f'/codes?prefix_b64={base64.b64encode(code_prefix + b":").decode()}'}]
                next_from = len(code_prefix) + 1
                for i, char in enumerate(prefix_bytes):
                    if char in [ord("/"), ord("\\")]:
                        dir_path.append(
                            {
                                "label": code_make_label(prefix_bytes[next_from : i + 1]),
                                "link": f"/codes?prefix_b64={base64.b64encode(prefix_bytes[:i+1]).decode()}",
                            }
                        )
                        next_from = i + 1

            return render_template(
                "page/codes.html",
                header_active="home/codes",
                prefix_label=prefix_label,
                prefix_rows=prefix_rows,
                aarecords=get_aarecords_elasticsearch(exact_matches_aarecord_ids),
                hit_max_exact_matches=hit_max_exact_matches,
                bad_unicode=bad_unicode,
                code_item=code_item,
                dir_path=dir_path,
                hit_max_dirs=hit_max_dirs,
                INTERESTING_LABELS=INTERESTING_LABELS,
            )
        except Exception as err:
            if "(timed out)" in str(err):
                print(f"Warning: timeout for codes {prefix_bytes=}")
                allthethings.utils.print_and_get_secure_error_md5(err)
                # TODO:TRANSLATE
                return "Timed out; try again or contact us if the issue persists (and include the URL)", 500
            raise


@page.get("/md5/<string:md5_input>")
@page.get("/md5/<string:md5_input>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def md5_page(md5_input: str) -> ResponseReturnValue:
    md5_input = md5_input[0:50]
    canonical_md5 = md5_input.strip().lower()[0:32]
    return render_aarecord(f"md5:{canonical_md5}")


@page.get("/ia/<string:ia_input>")
@page.get("/ia/<string:ia_input>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def ia_page(ia_input: str) -> ResponseReturnValue:
    return render_aarecord(f"ia:{ia_input}")


@page.get("/isbn/<string:isbn_input>")
@page.get("/isbn/<string:isbn_input>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def isbn_page(isbn_input: str) -> ResponseReturnValue:
    return redirect(f"/isbndb/{isbn_input}", code=302)


@page.get("/isbndb/<string:isbn_input>")
@page.get("/isbndb/<string:isbn_input>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def isbndb_page(isbn_input: str) -> ResponseReturnValue:
    return render_aarecord(f"isbndb:{isbn_input}")


@page.get("/ol/<string:ol_input>")
@page.get("/ol/<string:ol_input>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def ol_page(ol_input: str) -> ResponseReturnValue:
    return render_aarecord(f"ol:{ol_input}")


@page.get("/doi/<path:doi_input>")
@page.get("/doi/<path:doi_input>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def doi_page(doi_input: str) -> ResponseReturnValue:
    return render_aarecord(f"doi:{doi_input}")


@page.get("/oclc/<string:oclc_input>")
@page.get("/oclc/<string:oclc_input>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def oclc_page(oclc_input: str) -> ResponseReturnValue:
    return render_aarecord(f"oclc:{oclc_input}")


@page.get("/duxiu_ssid/<string:duxiu_ssid_input>")
@page.get("/duxiu_ssid/<string:duxiu_ssid_input>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def duxiu_ssid_page(duxiu_ssid_input: str) -> ResponseReturnValue:
    return render_aarecord(f"duxiu_ssid:{duxiu_ssid_input}")


@page.get("/cadal_ssno/<string:cadal_ssno_input>")
@page.get("/cadal_ssno/<string:cadal_ssno_input>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def cadal_ssno_page(cadal_ssno_input: str) -> ResponseReturnValue:
    return render_aarecord(f"cadal_ssno:{cadal_ssno_input}")


@page.get("/cadal_books_search_uuid/<string:cadal_books_search_uuid_input>")
@page.get("/cadal_books_search_uuid/<string:cadal_books_search_uuid_input>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def cadal_books_search_uuid_page(cadal_books_search_uuid_input: str) -> ResponseReturnValue:
    return render_aarecord(f"cadal_books_search_uuid:{cadal_books_search_uuid_input}")


@page.get("/magzdb/<string:magzdb_id>")
@page.get("/magzdb/<string:magzdb_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def magzdb_page(magzdb_id: str) -> ResponseReturnValue:
    return render_aarecord(f"magzdb:{magzdb_id}")


@page.get("/nexusstc/<string:nexusstc_id>")
@page.get("/nexusstc/<string:nexusstc_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def nexusstc_page(nexusstc_id: str) -> ResponseReturnValue:
    return render_aarecord(f"nexusstc:{nexusstc_id}")


@page.get("/nexusstc_download/<string:nexusstc_id>")
@page.get("/nexusstc_download/<string:nexusstc_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def nexusstc_download_page(nexusstc_id: str) -> ResponseReturnValue:
    return render_aarecord(f"nexusstc_download:{nexusstc_id}")


@page.get("/edsebk/<string:edsebk_id>")
@page.get("/edsebk/<string:edsebk_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def edsebk_page(edsebk_id: str) -> ResponseReturnValue:
    return render_aarecord(f"edsebk:{edsebk_id}")


@page.get("/cerlalc/<string:cerlalc_id>")
@page.get("/cerlalc/<string:cerlalc_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def cerlalc_page(cerlalc_id: str) -> ResponseReturnValue:
    return render_aarecord(f"cerlalc:{cerlalc_id}")


@page.get("/czech_oo42hcks/<string:czech_oo42hcks_id>")
@page.get("/czech_oo42hcks/<string:czech_oo42hcks_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def czech_oo42hcks_page(czech_oo42hcks_id: str) -> ResponseReturnValue:
    return render_aarecord(f"czech_oo42hcks:{czech_oo42hcks_id}")


@page.get("/gbooks/<string:gbooks_id>")
@page.get("/gbooks/<string:gbooks_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def gbooks_page(gbooks_id: str) -> ResponseReturnValue:
    return render_aarecord(f"gbooks:{gbooks_id}")


@page.get("/goodreads/<string:goodreads_id>")
@page.get("/goodreads/<string:goodreads_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def goodreads_page(goodreads_id: str) -> ResponseReturnValue:
    return render_aarecord(f"goodreads:{goodreads_id}")


@page.get("/isbngrp/<string:isbngrp_id>")
@page.get("/isbngrp/<string:isbngrp_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def isbngrp_page(isbngrp_id: str) -> ResponseReturnValue:
    return render_aarecord(f"isbngrp:{isbngrp_id}")


@page.get("/libby/<string:libby_id>")
@page.get("/libby/<string:libby_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def libby_page(libby_id: str) -> ResponseReturnValue:
    return render_aarecord(f"libby:{libby_id}")


@page.get("/rgb/<string:rgb_id>")
@page.get("/rgb/<string:rgb_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def rgb_page(rgb_id: str) -> ResponseReturnValue:
    return render_aarecord(f"rgb:{rgb_id}")


@page.get("/trantor/<string:trantor_id>")
@page.get("/trantor/<string:trantor_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def trantor_page(trantor_id: str) -> ResponseReturnValue:
    return render_aarecord(f"trantor:{trantor_id}")


@page.get("/airitibooks/<string:airitibooks_id>")
@page.get("/airitibooks/<string:airitibooks_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def airitibooks_page(airitibooks_id: str) -> ResponseReturnValue:
    return render_aarecord(f"airitibooks:{airitibooks_id}")


@page.get("/bloomsbury/<string:bloomsbury_id>")
@page.get("/bloomsbury/<string:bloomsbury_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def bloomsbury_page(bloomsbury_id: str) -> ResponseReturnValue:
    return render_aarecord(f"bloomsbury:{bloomsbury_id}")


@page.get("/chinese_architecture/<string:chinese_architecture_id>")
@page.get("/chinese_architecture/<string:chinese_architecture_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def chinese_architecture_page(chinese_architecture_id: str) -> ResponseReturnValue:
    return render_aarecord(f"chinese_architecture:{chinese_architecture_id}")


@page.get("/hentai/<string:hentai_id>")
@page.get("/hentai/<string:hentai_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def hentai_page(hentai_id: str) -> ResponseReturnValue:
    return render_aarecord(f"hentai:{hentai_id}")


@page.get("/kulturpass/<string:kulturpass_id>")
@page.get("/kulturpass/<string:kulturpass_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def kulturpass_page(kulturpass_id: str) -> ResponseReturnValue:
    return render_aarecord(f"kulturpass:{kulturpass_id}")


@page.get("/hathi/<path:hathi_id>")
@page.get("/hathi/<path:hathi_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def hathi_page(hathi_id: str) -> ResponseReturnValue:
    return render_aarecord(f"hathi:{hathi_id}")


@page.get("/huawen_library/<string:huawen_library_id>")
@page.get("/huawen_library/<string:huawen_library_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def huawen_library_page(huawen_library_id: str) -> ResponseReturnValue:
    return render_aarecord(f"huawen_library:{huawen_library_id}")


@page.get("/ptpress/<string:ptpress_id>")
@page.get("/ptpress/<string:ptpress_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def ptpress_page(ptpress_id: str) -> ResponseReturnValue:
    return render_aarecord(f"ptpress:{ptpress_id}")


@page.get("/sciencereading/<string:sciencereading_id>")
@page.get("/sciencereading/<string:sciencereading_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def sciencereading_page(sciencereading_id: str) -> ResponseReturnValue:
    return render_aarecord(f"sciencereading:{sciencereading_id}")


@page.get("/shukui/<string:shukui_id>")
@page.get("/shukui/<string:shukui_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def shukui_page(shukui_id: str) -> ResponseReturnValue:
    return render_aarecord(f"shukui:{shukui_id}")


@page.get("/sklib/<string:sklib_id>")
@page.get("/sklib/<string:sklib_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def sklib_page(sklib_id: str) -> ResponseReturnValue:
    return render_aarecord(f"sklib:{sklib_id}")


@page.get("/twlibrary/<string:twlibrary_id>")
@page.get("/twlibrary/<string:twlibrary_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def twlibrary_page(twlibrary_id: str) -> ResponseReturnValue:
    return render_aarecord(f"twlibrary:{twlibrary_id}")


@page.get("/wanfang/<string:wanfang_id>")
@page.get("/wanfang/<string:wanfang_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def wanfang_page(wanfang_id: str) -> ResponseReturnValue:
    return render_aarecord(f"wanfang:{wanfang_id}")


@page.get("/zjjd/<string:zjjd_id>")
@page.get("/zjjd/<string:zjjd_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def zjjd_page(zjjd_id: str) -> ResponseReturnValue:
    return render_aarecord(f"zjjd:{zjjd_id}")


@page.get("/oclc_library/<string:oclc_library>")
@page.get("/oclc_library/<string:oclc_library>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def oclc_library_page(oclc_library: str) -> ResponseReturnValue:
    return render_aarecord(f"oclc_library:{oclc_library}")


@page.get("/motw/<string:motw_id>")
@page.get("/motw/<string:motw_id>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def motw_page(motw_id: str) -> ResponseReturnValue:
    return render_aarecord(f"motw:{motw_id}")


@page.get("/duxiu_dxid/<string:duxiu_dxid>")
@page.get("/duxiu_dxid/<string:duxiu_dxid>/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def duxiu_dxid_page(duxiu_dxid: str) -> ResponseReturnValue:
    return render_aarecord(f"duxiu_dxid:{duxiu_dxid}")


VIEWER_SUPPORTED_EXTENSIONS = {"pdfjs": ["pdf"], "foliatejs": ["epub", "fb2", "mobi", "azw3"], "djvujs": ["djvu"], "kthoom": ["cbz", "cbr"], "villainjs": ["rar", "zip"]}


def render_aarecord(record_id: str) -> ResponseReturnValue:
    if allthethings.utils.DOWN_FOR_MAINTENANCE:
        return render_template("page/maintenance.html", header_active="home/maintenance")

    if (ddg_cookie_resp := allthethings.utils.check_for_recent_ddg_cookie_or_membership(mariapersist_engine, member_protected_page_type="aarecord", member_max_per_hour_per_type=60 * 10)) is not None:
        return ddg_cookie_resp

    with Session(engine):
        ids = [record_id]
        if not allthethings.utils.validate_aarecord_ids(ids):
            return render_template("page/aarecord_not_found.html", header_active="search", not_found_field=record_id), 404

        g.live_debug = False
        aarecords: list[AarecordWithAdditional] | None = None
        if request.args.get("livedebug") in [1, "1"]:
            if not allthethings.utils.check_is_member(request.cookies, mariapersist_engine):
                return "?livedebug=1 is only available for members.", 403
            aarecords = get_aarecords_mysql_debug(ids)
            g.live_debug = True
        else:
            aarecords = get_aarecords_elasticsearch(ids)

        if aarecords is None:
            return render_template("page/aarecord_issue.html", header_active="search"), 500
        if len(aarecords) == 0:
            return redirect(f'/search?q="{record_id}"', code=301)
            # return render_template("page/aarecord_not_found.html", header_active="search", not_found_field=record_id), 404

        aarecord: Aarecord = aarecords[0]

        render_fields = {
            "header_active": "search",
            "aarecord_id": aarecord["id"],
            "aarecord_id_split": aarecord["id"].split(":", 1),
            "aarecord": aarecord,
            "md5_problem_type_mapping": get_md5_problem_type_mapping(allthethings.utils.get_base_lang_code(get_locale())),
            "md5_report_type_mapping": allthethings.utils.get_md5_report_type_mapping(allthethings.utils.get_base_lang_code(get_locale())),
            "viewer_supported_extensions": VIEWER_SUPPORTED_EXTENSIONS,
            "signed_in": allthethings.utils.check_is_signed_in(request.cookies, mariapersist_engine),
        }

        g.gray_background = True
        r = make_response(render_template("page/aarecord.html", **render_fields))
        if g.live_debug:
            r.headers.add("Cache-Control", "no-cache")
        return r


@page.get("/view")
@page.get("/view/")
@allthethings.utils.no_cache()
def view_page() -> ResponseReturnValue:
    url_input = request.args.get("url", "").strip()
    if url_input:
        parsed_url = urllib.parse.urlparse(url_input)
        if parsed_url.scheme not in ["", "http", "https"] or (parsed_url.scheme == "" and parsed_url.netloc != ""):
            return ("Unsupported viewer URL scheme", 400)

        with Session(mariapersist_engine) as mariapersist_session:
            cursor = allthethings.utils.get_cursor_ping(mariapersist_session)
            account_id = allthethings.utils.get_active_account_id_from_cookies(cursor, request.cookies)
            if account_id is None:
                return redirect("/fast_download_not_member", code=302)
            account_fast_download_info = allthethings.utils.get_account_fast_download_info(mariapersist_session, account_id)
            if account_fast_download_info is None:
                return redirect("/fast_download_not_member", code=302)
        return render_template("page/view.html", header_active="", url=url_input, viewer_supported_extensions=VIEWER_SUPPORTED_EXTENSIONS)
    return render_template("page/view.html", header_active="", viewer_supported_extensions=VIEWER_SUPPORTED_EXTENSIONS)


@page.get("/scidb")
@page.get("/scidb/")
@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60 * 3)
def scidb_home_page() -> ResponseReturnValue:
    return render_template("page/scidb_home.html", header_active="home/scidb", doi_input=request.args.get("doi"))


@page.post("/scidb")
@page.post("/scidb/")
@allthethings.utils.no_cache()
def scidb_redirect_page() -> ResponseReturnValue:
    doi_input = request.args.get("doi", "").strip()
    return redirect(f"/scidb/{doi_input}", code=302)


@page.get("/scidb/<path:doi_input>")
@page.get("/scidb/<path:doi_input>/")
@page.post("/scidb/<path:doi_input>")
@page.post("/scidb/<path:doi_input>/")
@allthethings.utils.no_cache()
def scidb_page(doi_input: str) -> ResponseReturnValue:
    # account_id = allthethings.utils.get_account_id(request.cookies)
    # if account_id is None:
    #     return render_template("page/login_to_view.html", header_active="account/login_to_view")

    if g.known_mirror_mode:
        # TODO:TRANSLATE
        return "Only available on the primary websites " + ", ".join(g.official_domains), 404

    if (ddg_cookie_resp := allthethings.utils.check_for_recent_ddg_cookie_or_membership(mariapersist_engine, member_protected_page_type="scidb", member_max_per_hour_per_type=60 * 1)) is not None:
        return ddg_cookie_resp

    doi_input = doi_input.strip().replace("\n", "")

    if doi_input != doi_input.lower():
        return redirect(f"/scidb/{doi_input.lower()}", code=302)

    if not doi_input.startswith("10."):
        if "10." in doi_input:
            return redirect(f"/scidb/{doi_input[doi_input.find('10.'):].strip()}", code=302)
        return redirect(f"/search?index=journals&q={doi_input}", code=302)

    if allthethings.utils.doi_is_isbn(doi_input):
        return redirect(f'/search?index=journals&q="doi:{doi_input}"', code=302)

    if FLASK_DEBUG and (doi_input == "10.1145/1543135.1542528"):
        render_fields = {
            "header_active": "search",
            "aarecord_id": "test_pdf",
            "aarecord_id_split": "test_pdf",
            "aarecord": {"additional": {"top_box": {"meta_information": ["Test PDF"], "title": "Test PDF"}}},
            "doi_input": doi_input,
            "pdf_url": "/pdfjs/web/compressed.tracemonkey-pldi-09.pdf",
            "download_url": "web/compressed.tracemonkey-pldi-09.pdf",
        }
        return render_template("page/scidb.html", **render_fields)

    fast_scidb = False
    if allthethings.utils.check_is_member(request.cookies, mariapersist_engine):
        fast_scidb = True

    with Session(engine):
        try:
            search_results_raw1 = es_aux.search(
                index=allthethings.utils.all_virtshards_for_index("aarecords_journals"),
                size=50,
                query={"term": {"search_only_fields.search_doi": doi_input}},
                timeout="2s",
            )
            search_results_raw2 = es.search(
                index=allthethings.utils.all_virtshards_for_index("aarecords"),
                size=50,
                query={"term": {"search_only_fields.search_doi": doi_input}},
                timeout="2s",
            )
        except Exception:
            return redirect(f'/search?index=journals&q="doi:{doi_input}"', code=302)
        aarecords: list[Aarecord] = [add_additional_to_aarecord(aarecord) for aarecord in (search_results_raw1["hits"]["hits"] + search_results_raw2["hits"]["hits"])]
        aarecords = [aarecord for aarecord in aarecords if aarecord["additional"]["scidb_info"] is not None]
        aarecords.sort(key=lambda aarecord: aarecord["additional"]["scidb_info"]["priority"])

        if len(aarecords) == 0:
            return redirect(f'/search?index=journals&q="doi:{doi_input}"', code=302)

        aarecord: Aarecord = aarecords[0]
        scidb_info = aarecord["additional"]["scidb_info"]
        assert scidb_info
        pdf_url = None
        download_url = None
        path_info = scidb_info["path_info"]
        if path_info:
            domain, subserver = random.choice(allthethings.utils.SCIDB_SLOW_DOWNLOAD_DOMAINS)
            # targeted_seconds_multiplier = 1.0
            # minimum = 100
            # maximum = 500
            if fast_scidb:
                domain, subserver = random.choice(allthethings.utils.SCIDB_FAST_DOWNLOAD_DOMAINS)
                # minimum = 1000
                # maximum = 5000
            # speed = compute_download_speed(path_info['targeted_seconds']*targeted_seconds_multiplier, aarecord['file_unified_data']['filesize_best'], minimum, maximum)
            speed = 10000  # doesn't do anything.
            pdf_url = (
                ("https://" if not domain.startswith("http://") else "")
                + domain
                + "/"
                + allthethings.utils.make_anon_download_uri("y", speed, path_info["path"], aarecord["additional"]["filename"], domain, subserver, "")
            )
            download_url = (
                ("https://" if not domain.startswith("http://") else "")
                + domain
                + "/"
                + allthethings.utils.make_anon_download_uri("y", speed, path_info["path"], aarecord["additional"]["filename"], domain, subserver, "")
            )

        render_fields = {
            "header_active": "search",
            "aarecord_id": aarecord["id"],
            "aarecord_id_split": aarecord["id"].split(":", 1),
            "aarecord": aarecord,
            "doi_input": doi_input,
            "pdf_url": pdf_url,
            "download_url": download_url,
            "scihub_link": scidb_info["scihub_link"],
            "ipfs_url": scidb_info["ipfs_url"],
            "nexusstc_id": scidb_info["nexusstc_id"],
            "fast_scidb": fast_scidb,
        }
        return render_template("page/scidb.html", **render_fields)


def render_db_page(request: Any, output: Any, status_code: int) -> ResponseReturnValue:
    if request.path.endswith(".html"):
        return render_template("page/json.html", nice_json=allthethings.utils.convert_to_jsonc_str(output)), status_code
    elif request.path.endswith(".flat"):
        return orjson.dumps(output, option=orjson.OPT_NON_STR_KEYS, default=str).decode("utf-8"), status_code, {"Content-Type": "text/json; charset=utf-8"}
    else:
        return allthethings.utils.nice_json(output), status_code, {"Content-Type": "text/json; charset=utf-8"}


def protect_db_page(request: Any) -> ResponseReturnValue | None:
    if request.path.removesuffix(".html") in allthethings.utils.DB_EXAMPLE_PAGES:
        return None
    if not allthethings.utils.check_is_member(request.cookies, mariapersist_engine):
        return render_db_page(
            request,
            '{"error":"Not a member. To view this page without being a member, mirror our code ( https://software.annas-archive.gl/ ) and data ( https://annas-archive.gl/torrents#aa_derived_mirror_metadata ) locally. For more resources, check out https://annas-archive.gl/datasets and https://software.annas-archive.gl/AnnaArchivist/annas-archive/-/tree/main/data-imports"}',
            403,
        )
    return None


@page.get("/db/aarecord_elasticsearch/<path:aarecord_id>.json")
@page.get("/db/aarecord_elasticsearch/<path:aarecord_id>.json.html")
@page.get("/db/aarecord_elasticsearch/<path:aarecord_id>.json.flat")
@page.get("/db/aarecord_mysql_debug/<path:aarecord_id>.json")
@page.get("/db/aarecord_mysql_debug/<path:aarecord_id>.json.html")
@page.get("/db/aarecord_mysql_debug/<path:aarecord_id>.json.flat")
@allthethings.utils.no_cache()
# IMPORTANT: Keep in sync with api_aarecord_elasticsearch.
def db_aarecord_json(aarecord_id: str) -> ResponseReturnValue:
    if protect_return_val := protect_db_page(request):
        return protect_return_val

    if request.path.startswith("/db/aarecord_elasticsearch"):
        aarecords = get_aarecords_elasticsearch([aarecord_id])
        top_comments = [
            "This is the `/db/aarecord_elasticsearch/` version, which contains",
            "the cached record from ElasticSearch, as well as the runtime-computed",
            "`additional` field. For a live version use `/db/aarecord_mysql_debug/`.",
        ]
    else:
        aarecords = get_aarecords_mysql_debug([aarecord_id])
        top_comments = [
            "This is the `/db/aarecord_mysql_debug/` version, which is runtime-computed",
            "from the original data in MySQL/MariaDB. It still contains the `additional`",
            "field (which is always runtime-computed), as well as an extra",
            "`aarecord_mysql_debug` field.",
        ]
    if aarecords is None:
        return render_db_page(request, '{"error":"Page loading issue"}', 500)
    if len(aarecords) == 0:
        return render_db_page(request, '{"error":"Record not found"}', 404)

    aarecord = allthethings.utils.strip_partner_urls_from_aarecord(aarecords[0])

    aarecord_comments: CommentsDict = {
        "id": (
            "before",
            ["File from the combined collections of Anna's Archive.", *top_comments, "", "More details at https://annas-archive.gl/datasets", allthethings.utils.DICT_COMMENTS_NO_API_DISCLAIMER],
        ),
        "file_unified_data": ("before", ["Combined data by Anna's Archive from the various source collections, attempting to get pick the best field where possible."]),
        "ipfs_infos": ("before", ["Data about the IPFS files."]),
        "search_only_fields": ("before", ["Data that is used during searching."]),
        "additional": ("before", ["Data that is derived at a late stage, and not stored in the search index."]),
    }
    aarecord = add_comments_to_dict(aarecord, aarecord_comments)
    return render_db_page(request, aarecord, 200)


@page.get("/db/source_record/<path:raw_path>.json")
@page.get("/db/source_record/<path:raw_path>.json.html")
@page.get("/db/source_record/<path:raw_path>.json.flat")
@allthethings.utils.no_cache()
def db_source_record_json(raw_path: str) -> ResponseReturnValue:
    if protect_return_val := protect_db_page(request):
        return protect_return_val

    with Session(engine) as session:
        path_func, path_key, path_id = raw_path.split("/", 2)

        # All functions should have strict checks on this, but just in case, to prevent accidental
        # SQL injections (since we turned this into user input here only recently).
        if not re.fullmatch(r"[A-Za-z0-9_]+", path_key):
            return render_db_page(request, '{"error":"Invalid path_key"}', 404)

        if path_func == "get_zlib_book_dicts":
            result_dicts = get_zlib_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_zlib3_book_dicts":
            result_dicts = get_aac_zlib3_book_dicts(session, path_key, [path_id])
        elif path_func == "get_ia_record_dicts":
            result_dicts = get_ia_record_dicts(session, path_key, [path_id])
        elif path_func == "get_ol_book_dicts":
            result_dicts = get_ol_book_dicts(session, path_key, [path_id])
        elif path_func == "get_lgrsnf_book_dicts":
            result_dicts = get_lgrsnf_book_dicts(session, path_key, [path_id])
        elif path_func == "get_lgrsfic_book_dicts":
            result_dicts = get_lgrsfic_book_dicts(session, path_key, [path_id])
        elif path_func == "get_lgli_file_dicts":
            result_dicts = get_lgli_file_dicts(session, path_key, [path_id])
        elif path_func == "get_isbndb_dicts":
            result_dicts = get_isbndb_dicts(session, path_key, [path_id])
        elif path_func == "get_scihub_doi_dicts":
            result_dicts = get_scihub_doi_dicts(session, path_key, [path_id])
        elif path_func == "get_oclc_dicts":
            result_dicts = get_oclc_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_oclc_library_book_dicts":
            result_dicts = get_aac_oclc_library_book_dicts(session, path_key, [path_id])
        elif path_func == "get_duxiu_dicts":
            result_dicts = get_duxiu_dicts(session, path_key, [path_id], include_deep_transitive_md5s_size_path=(path_key in ["duxiu_ssid", "cadal_ssno", "cadal_books_search_uuid"]))
        elif path_func == "get_aac_upload_book_dicts":
            result_dicts = get_aac_upload_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_magzdb_book_dicts":
            result_dicts = get_aac_magzdb_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_nexusstc_book_dicts":
            result_dicts = get_aac_nexusstc_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_edsebk_book_dicts":
            result_dicts = get_aac_edsebk_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_cerlalc_book_dicts":
            result_dicts = get_aac_cerlalc_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_czech_oo42hcks_book_dicts":
            result_dicts = get_aac_czech_oo42hcks_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_gbooks_book_dicts":
            result_dicts = get_aac_gbooks_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_goodreads_book_dicts":
            result_dicts = get_aac_goodreads_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_isbngrp_book_dicts":
            result_dicts = get_aac_isbngrp_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_libby_book_dicts":
            result_dicts = get_aac_libby_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_rgb_book_dicts":
            result_dicts = get_aac_rgb_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_trantor_book_dicts":
            result_dicts = get_aac_trantor_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_airitibooks_book_dicts":
            result_dicts = get_aac_airitibooks_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_bloomsbury_book_dicts":
            result_dicts = get_aac_bloomsbury_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_chinese_architecture_book_dicts":
            result_dicts = get_aac_chinese_architecture_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_hentai_book_dicts":
            result_dicts = get_aac_hentai_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_kulturpass_book_dicts":
            result_dicts = get_aac_kulturpass_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_hathi_book_dicts":
            result_dicts = get_aac_hathi_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_huawen_library_book_dicts":
            result_dicts = get_aac_huawen_library_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_ptpress_book_dicts":
            result_dicts = get_aac_ptpress_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_sciencereading_book_dicts":
            result_dicts = get_aac_sciencereading_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_shukui_book_dicts":
            result_dicts = get_aac_shukui_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_sklib_book_dicts":
            result_dicts = get_aac_sklib_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_twlibrary_book_dicts":
            result_dicts = get_aac_twlibrary_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_wanfang_book_dicts":
            result_dicts = get_aac_wanfang_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_zjjd_book_dicts":
            result_dicts = get_aac_zjjd_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_motw_book_dicts":
            result_dicts = get_aac_motw_book_dicts(session, path_key, [path_id])
        elif path_func == "get_aac_zhizhen_book_dicts":
            result_dicts = get_aac_zhizhen_book_dicts(session, path_key, [path_id])
        else:
            return render_db_page(request, '{"error":"Unknown path"}', 404)
        if len(result_dicts) == 0:
            return render_db_page(request, '{"error":"Record not found"}', 404)
        return render_db_page(request, result_dicts, 200)


@page.get("/db/aac_record/<string:aacid>.json")
@page.get("/db/aac_record/<string:aacid>.json.html")
@page.get("/db/aac_record/<string:aacid>.json.flat")
@allthethings.utils.no_cache()
def db_aac_record_json(aacid: str) -> ResponseReturnValue:
    if protect_return_val := protect_db_page(request):
        return protect_return_val

    # WARNING: this contributes to preventing SQL injection below.
    if not re.match(r"^aacid__[a-z0-9_]+__", aacid):
        return render_db_page(request, '{"error":"Invalid aacid"}', 404)

    # WARNING: this contributes to preventing SQL injection below.
    collection = re.sub(r"[^a-z0-9_]", "", aacid.split("__")[1])
    if collection.startswith("upload_records_"):
        collection = "upload_records"
    elif collection.startswith("upload_files_"):
        collection = "upload_files"

    with engine.connect() as connection:
        cursor = allthethings.utils.get_cursor_ping_conn(connection)
        cursor.execute("SELECT filename FROM annas_archive_meta_aac_filenames WHERE collection = %(collection)s LIMIT 1", {"collection": collection})
        aac_filename = allthethings.utils.fetch_one_field(cursor)
        # WARNING: this contributes to preventing SQL injection below (by checking 'collection' exists).
        if aac_filename is None:
            return render_db_page(request, '{"error":"Collection not found"}', 404)

        # WARNING: prone to SQL injection, but we do sufficient checks above.
        cursor.execute(f"SELECT byte_offset, byte_length FROM annas_archive_meta__aacid__{collection} WHERE aacid = %(aacid)s LIMIT 1", {"aacid": aacid})
        row = cursor.fetchone()
        if row is None:
            return render_db_page(request, '{"error":"Record not found"}', 404)

        aac_lines = allthethings.utils.get_lines_from_aac_file(cursor, collection, [(row["byte_offset"], row["byte_length"])])
        if len(aac_lines) == 0:
            raise Exception(f"Unexpected {len(aac_lines)=} in db_aac_record_json")

        return render_db_page(request, {"requested_aacid": aacid, "collection": collection, "read_from_filename": aac_filename, "aac_record": orjson.loads(aac_lines[0])}, 200)


# IMPORTANT: Keep in sync with api_md5_fast_download.
@page.get("/fast_download/<string:md5_input>/<int:path_index>/<int:domain_index>")
@page.get("/fast_download/<string:md5_input>/<int:path_index>/<int:domain_index>/")
@allthethings.utils.no_cache()
def md5_fast_download(md5_input: str, path_index: int, domain_index: int) -> ResponseReturnValue:
    md5_input = md5_input[0:50]
    canonical_md5 = md5_input.strip().lower()[0:32]

    if not allthethings.utils.validate_canonical_md5s([canonical_md5]) or canonical_md5 != md5_input:
        return redirect(f"/md5/{md5_input}", code=302)

    with Session(mariapersist_engine) as mariapersist_session:
        cursor = allthethings.utils.get_cursor_ping(mariapersist_session)
        account_id = allthethings.utils.get_active_account_id_from_cookies(cursor, request.cookies)
        if account_id is None:
            return redirect("/fast_download_not_member", code=302)

        account_fast_download_info = allthethings.utils.get_account_fast_download_info(mariapersist_session, account_id)
        if account_fast_download_info is None:
            return redirect("/fast_download_not_member", code=302)

        with Session(engine):
            aarecords: list[AarecordWithAdditional] | None = get_aarecords_elasticsearch([f"md5:{canonical_md5}"])
            if aarecords is None:
                return render_template("page/aarecord_issue.html", header_active="search"), 500
            if len(aarecords) == 0:
                return render_template("page/aarecord_not_found.html", header_active="search", not_found_field=md5_input), 404
            aarecord: AarecordWithAdditional = aarecords[0]
            speed = 50000
            domain, subserver, ip_domain = "", "", ""
            mode_letter = ""
            try:
                if account_fast_download_info["downloads_done_today"] > 600:
                    domain, subserver, ip_domain = allthethings.utils.FAST_DOWNLOAD_DOMAINS2[domain_index]
                    if account_fast_download_info["downloads_done_today"] > 1200:
                        domain, subserver, ip_domain = allthethings.utils.FAST_DOWNLOAD_DOMAINS3[domain_index]
                    speed = 3000
                    mode_letter = "x"
                else:
                    domain, subserver, ip_domain = allthethings.utils.FAST_DOWNLOAD_DOMAINS[domain_index]
                    mode_letter = "X"
                path_info = aarecord["additional"]["partner_url_paths"][path_index]
            except Exception:
                return redirect(f"/md5/{md5_input}", code=302)

            if (request.args.get("ip") == "1") or (request.args.get("ipshort") == "1"):
                domain = ip_domain

            url = (
                ("https://" if not domain.startswith("http://") else "")
                + domain
                + "/"
                + allthethings.utils.make_anon_download_uri(mode_letter, speed, path_info["path"], aarecord["additional"]["filename"], domain, subserver, account_id)
            )
            url_short_filename = (
                ("https://" if not domain.startswith("http://") else "")
                + domain
                + "/"
                + allthethings.utils.make_anon_download_uri(mode_letter, speed, path_info["path"], aarecord["additional"]["filename_short"], domain, subserver, account_id)
            )

        if canonical_md5 not in account_fast_download_info["recently_downloaded_md5s"]:
            if account_fast_download_info["downloads_left"] <= 0:
                return redirect("/fast_download_no_more", code=302)
            data_md5 = bytes.fromhex(canonical_md5)
            data_ip = allthethings.utils.canonical_ip_bytes(request.remote_addr)
            mariapersist_session.connection().execute(
                # pyrefly: ignore [missing-attribute, not-callable]
                text("INSERT IGNORE INTO mariapersist_fast_download_access (md5, ip, account_id) VALUES (:md5, :ip, :account_id)").bindparams(md5=data_md5, ip=data_ip, account_id=account_id)
            )  # type: ignore[misc]
            mariapersist_session.commit()
        if (request.args.get("no_redirect") == "1") or domain.startswith("http://"):
            return render_template(
                "page/partner_download.html",
                header_active="search",
                aarecords=[aarecord],
                url=url,
                url_short_filename=url_short_filename,
                canonical_md5=canonical_md5,
                fast_partner=True,
                copy_url=domain.startswith("http://"),
            )
        elif request.args.get("viewer") == "1":
            return redirect(f"/view?url={urllib.parse.quote(url)}", code=302)
        else:
            if request.args.get("short") == "1":
                return redirect(url_short_filename, code=302)
            else:
                return redirect(url, code=302)


def compute_download_speed(targeted_seconds: float, filesize: int, minimum: int, maximum: int) -> int:
    return min(maximum, max(minimum, int(filesize / 1000 / targeted_seconds)))


@cachetools.cached(cache=cachetools.TTLCache(maxsize=50000, ttl=3 * 60), condition=threading.Condition())
def get_daily_download_count_from_ip(data_pseudo_ipv4: bytes) -> int:
    with Session(mariapersist_engine) as mariapersist_session:
        data_hour_since_epoch = int(time.time() / 3600)
        cursor = mariapersist_session.connection().connection.cursor(pymysql.cursors.DictCursor)
        cursor.execute(
            "SELECT SUM(count) AS count FROM mariapersist_slow_download_access_pseudo_ipv4_hourly WHERE pseudo_ipv4 = %(pseudo_ipv4)s AND hour_since_epoch > %(hour_since_epoch)s LIMIT 1",
            {"pseudo_ipv4": data_pseudo_ipv4, "hour_since_epoch": data_hour_since_epoch - 24},
        )
        return allthethings.utils.fetch_one_field(cursor) or 0


@page.get("/slow_download/<string:md5_input>/<int:path_index>/<int:domain_index>")
@page.get("/slow_download/<string:md5_input>/<int:path_index>/<int:domain_index>/")
@page.post("/slow_download/<string:md5_input>/<int:path_index>/<int:domain_index>")
@page.post("/slow_download/<string:md5_input>/<int:path_index>/<int:domain_index>/")
@allthethings.utils.no_cache()
def md5_slow_download(md5_input: str, path_index: int, domain_index: int) -> ResponseReturnValue:
    md5_input = md5_input[0:50]
    canonical_md5 = md5_input.strip().lower()[0:32]

    data_ip = allthethings.utils.canonical_ip_bytes(request.remote_addr)

    # We blocked Cloudflare because otherwise VPN users circumvent the CAPTCHA.
    # But it also blocks some TOR users who get Cloudflare exit nodes.
    # Perhaps not as necessary anymore now that we have waitlists, and extra throttling by IP?
    # if allthethings.utils.is_canonical_ip_cloudflare(data_ip):
    #     return render_template(
    #         "page/partner_download.html",
    #         header_active="search",
    #         no_cloudflare=True,
    #         canonical_md5=canonical_md5,
    #     )

    if (ddg_cookie_resp := allthethings.utils.check_for_recent_ddg_cookie(minutes=7)) is not None:
        return ddg_cookie_resp

    if not allthethings.utils.validate_canonical_md5s([canonical_md5]) or canonical_md5 != md5_input:
        return redirect(f"/md5/{md5_input}", code=302)

    data_pseudo_ipv4 = allthethings.utils.pseudo_ipv4_bytes(request.remote_addr)

    aarecords: list[AarecordWithAdditional] | None = get_aarecords_elasticsearch([f"md5:{canonical_md5}"])
    if aarecords is None:
        return render_template("page/aarecord_issue.html", header_active="search"), 500
    if len(aarecords) == 0:
        return render_template("page/aarecord_not_found.html", header_active="search", not_found_field=md5_input), 404
    aarecord: Aarecord = aarecords[0]
    try:
        domain_and_subserver_slow = allthethings.utils.get_slow_download_domains(data_ip, domain_index)
        domain_and_subserver_slowest = allthethings.utils.get_slowest_download_domains(data_ip, domain_index)
        path_info = aarecord["additional"]["partner_url_paths"][path_index]
    except Exception:
        return redirect(f"/md5/{md5_input}", code=302)

    daily_download_count_from_ip = get_daily_download_count_from_ip(data_pseudo_ipv4)

    # minimum = 10
    # maximum = 100
    minimum = 50
    maximum = 500
    targeted_seconds_multiplier = 1.0
    warning = False
    # # These waitlist_max_wait_time_seconds values must be multiples, under the current modulo scheme.
    # # Also WAITLIST_DOWNLOAD_WINDOW_SECONDS gets subtracted from it.
    waitlist_max_wait_time_seconds = path_info["targeted_seconds"] * 2
    domain, subserver = domain_and_subserver_slow
    if daily_download_count_from_ip >= 20:
        domain, subserver = domain_and_subserver_slowest
        warning = True
        if daily_download_count_from_ip >= 50:
            waitlist_max_wait_time_seconds *= 2
            targeted_seconds_multiplier *= 2.0
    #     # minimum = 20
    #     # maximum = 100
    # elif daily_download_count_from_ip >= 20:
    #     domain, subserver = domain_and_subserver_slowest

    slow_server_index = (path_index * len(allthethings.utils.SLOW_DOWNLOAD_DOMAINS_SLIGHTLY_FASTER)) + domain_index + 1

    if allthethings.utils.SLOW_DOWNLOAD_DOMAINS_SLIGHTLY_FASTER[domain_index]:
        mode_letter = "y"
        # minimum = 100
        targeted_seconds_multiplier *= 0.3
        if daily_download_count_from_ip >= 50:
            minimum = 50
            maximum = 500
        else:
            minimum = 200
            maximum = 1000

        WAITLIST_DOWNLOAD_WINDOW_SECONDS = 15
        hashed_md5_bytes = int.from_bytes(hashlib.sha256(bytes.fromhex(canonical_md5) + HASHED_DOWNLOADS_SECRET_KEY).digest(), byteorder="big")
        seconds_since_epoch = int(time.time())
        wait_seconds = ((hashed_md5_bytes - seconds_since_epoch) % int(waitlist_max_wait_time_seconds)) - WAITLIST_DOWNLOAD_WINDOW_SECONDS
        if wait_seconds > 1:
            return render_template(
                "page/partner_download.html",
                header_active="search",
                aarecords=[aarecord],
                slow_server_index=slow_server_index,
                wait_seconds=wait_seconds,
                canonical_md5=canonical_md5,
                daily_download_count_from_ip=daily_download_count_from_ip,
            )
    else:
        mode_letter = "z"
        targeted_seconds_multiplier *= 3.0
        minimum = 20
        maximum = 200

        if g.known_mirror_mode:
            return render_template(
                "page/partner_download.html",
                header_active="search",
                only_official=True,
                canonical_md5=canonical_md5,
            )

    speed = compute_download_speed(path_info["targeted_seconds"] * targeted_seconds_multiplier, aarecord["file_unified_data"]["filesize_best"], minimum, maximum)
    # speed = 10000  # doesn't do anything.

    data_md5 = bytes.fromhex(canonical_md5)
    with Session(mariapersist_engine) as mariapersist_session:
        account_id = allthethings.utils.get_UNCHECKED_account_id(request.cookies)  # Don't check, for performance

        url = (
            ("https://" if not domain.startswith("http://") else "")
            + domain
            + "/"
            + allthethings.utils.make_anon_download_uri(mode_letter, speed, path_info["path"], aarecord["additional"]["filename"], domain, subserver, account_id or "")
        )
        url_short_filename = (
            ("https://" if not domain.startswith("http://") else "")
            + domain
            + "/"
            + allthethings.utils.make_anon_download_uri(mode_letter, speed, path_info["path"], aarecord["additional"]["filename_short"], domain, subserver, account_id or "")
        )

        mariapersist_session.connection().execute(
            # pyrefly: ignore [missing-attribute, not-callable]
            text("INSERT IGNORE INTO mariapersist_slow_download_access (md5, ip, account_id, pseudo_ipv4) VALUES (:md5, :ip, :account_id, :pseudo_ipv4)").bindparams(
                md5=data_md5, ip=data_ip, account_id=account_id, pseudo_ipv4=data_pseudo_ipv4
            )
        )  # type: ignore[misc]
        mariapersist_session.commit()
        data_hour_since_epoch = int(time.time() / 3600)
        mariapersist_session.connection().execute(
            # pyrefly: ignore [missing-attribute, not-callable]
            text(
                "INSERT INTO mariapersist_slow_download_access_pseudo_ipv4_hourly (pseudo_ipv4, hour_since_epoch, count) VALUES (:pseudo_ipv4, :hour_since_epoch, 1) ON DUPLICATE KEY UPDATE count = count + 1"
            ).bindparams(hour_since_epoch=data_hour_since_epoch, pseudo_ipv4=data_pseudo_ipv4)
        )  # type: ignore[misc]
        mariapersist_session.commit()

        return render_template(
            "page/partner_download.html",
            header_active="search",
            aarecords=[aarecord],
            slow_server_index=slow_server_index,
            url=url,
            url_short_filename=url_short_filename,
            warning=warning,
            canonical_md5=canonical_md5,
            daily_download_count_from_ip=daily_download_count_from_ip,
            copy_url=domain.startswith("http://"),
            # pseudo_ipv4=f"{data_pseudo_ipv4[0]}.{data_pseudo_ipv4[1]}.{data_pseudo_ipv4[2]}.{data_pseudo_ipv4[3]}",
        )


@page.get("/ipfs_downloads/<path:aarecord_id>")
@page.get("/ipfs_downloads/<path:aarecord_id>/")
@allthethings.utils.no_cache()
def ipfs_downloads(aarecord_id: str) -> str | tuple[str, int]:
    # We show the CID on the book page, so no real reason to block this.
    # if (request.headers.get('cf-worker') or '') != '':
    #     return redirect(f"/md5/{md5_input}", code=302)
    # data_ip = allthethings.utils.canonical_ip_bytes(request.remote_addr)
    # if allthethings.utils.is_canonical_ip_cloudflare(data_ip):
    #     return redirect(f"/md5/{md5_input}", code=302)

    if not allthethings.utils.validate_aarecord_ids([aarecord_id]):
        return render_template("page/aarecord_not_found.html", header_active="search", not_found_field=aarecord_id), 404

    aarecords: list[AarecordWithAdditional] | None = get_aarecords_elasticsearch([aarecord_id])
    if aarecords is None:
        return render_template("page/aarecord_issue.html", header_active="search"), 500
    if len(aarecords) == 0:
        return render_template("page/aarecord_not_found.html", header_active="search", not_found_field=aarecord_id), 404
    aarecord: Aarecord = aarecords[0]
    try:
        ipfs_urls = aarecord["additional"]["ipfs_urls"]
    except Exception:
        return render_template("page/aarecord_not_found.html", header_active="search", not_found_field=aarecord_id), 404

    return render_template(
        "page/ipfs_downloads.html",
        header_active="search",
        ipfs_urls=ipfs_urls,
        original_path=allthethings.utils.path_for_aarecord_id(aarecord_id),
    )


@page.get("/random-file")
@page.get("/random-file/")
def random_file_page() -> ResponseReturnValue:
    # Seek to a random position in the primary key index of "computed_all_md5s" and take the
    # first record at or after it. It's a single index seek, so it stays fast regardless
    #  of table size unlike ORDER BY RAND()
    # This is not perfectly uniform: a record's chance of being picked is proportional to the
    # gap between it and the preceding md5, so some records come up several times more often
    # than others. Every record stays reachable, which is good enough for a "surprise me" button.
    # True uniformity would need a table keyed by a contiguous integer to index into.
    with Session(engine) as session:
        session.connection().connection.ping(reconnect=True)
        cursor = session.connection().connection.cursor(pymysql.cursors.DictCursor)
        cursor.execute(
            "SELECT LOWER(HEX(md5)) AS output_md5 FROM computed_all_md5s WHERE md5 >= %(random_key)s ORDER BY md5 LIMIT 1",
            {"random_key": os.urandom(16)},
        )
        record = cursor.fetchone()
        if record is None:
            # The random key sorted after every md5 in the table, so wrap around to the first one.
            cursor.execute("SELECT LOWER(HEX(md5)) AS output_md5 FROM computed_all_md5s ORDER BY md5 LIMIT 1")
            record = cursor.fetchone()
        if record is None:
            return "No records to pick from.", 503
    # Deliberately not cached, so that every visit picks a new record.
    response = make_response(redirect(f"/md5/{record['output_md5']}", code=302))
    allthethings.utils.add_nocache_to_headers(response.headers)
    return response
