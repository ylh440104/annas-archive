import hashlib
import os
import functools
import base64
import sys
import time
import babel.numbers as babel_numbers
import babel.lists as babel_list
import multiprocessing
import ipaddress
import datetime
import calendar
import random
import urllib.parse
import traceback
import jinja2
import werkzeug.exceptions
import shortuuid

from celery import Celery
from flask import Flask, request, g, redirect, make_response, render_template
from werkzeug.security import safe_join
from werkzeug.debug import DebuggedApplication
from werkzeug.middleware.proxy_fix import ProxyFix
from flask_babel import get_locale, get_translations, force_locale, gettext
from sqlalchemy.orm import Session

from allthethings.account.views import account
from allthethings.blog.views import blog
from allthethings.page.views import page
from allthethings.dyn.views import dyn
from allthethings.cli.views import cli
from allthethings.extensions import mariapersist_engine, babel, debug_toolbar, flask_static_digest, mail, compress
from config.settings import SECRET_KEY, DOWNLOADS_SECRET_KEY, X_AA_SECRET, VALID_OTHER_DOMAINS, KNOWN_MIRROR_DOMAIN

import allthethings.utils

multiprocessing.set_start_method("spawn", force=True)


def create_celery_app(app=None):
    """
    Create a new Celery app and tie together the Celery config to the app's
    config. Wrap all tasks in the context of the application.

    :param app: Flask app
    :return: Celery app
    """
    app = app or create_app()

    celery = Celery(app.import_name)
    celery.conf.update(app.config.get("CELERY_CONFIG", {}))
    TaskBase = celery.Task

    class ContextTask(TaskBase):
        abstract = True

        def __call__(self, *args, **kwargs):
            with app.app_context():
                return TaskBase.__call__(self, *args, **kwargs)

    celery.Task = ContextTask

    return celery


def create_app(settings_override=None):
    """
    Create a Flask application using the app factory pattern.

    :param settings_override: Override settings
    :return: Flask app
    """
    app = Flask(__name__, static_folder="../public", static_url_path="")

    app.config.from_object("config.settings")

    if settings_override:
        app.config.update(settings_override)

    if not app.debug and len(SECRET_KEY) < 30:
        raise Exception(f"Use longer SECRET_KEY! {SECRET_KEY=} {len(SECRET_KEY)=}")
    if not app.debug and len(DOWNLOADS_SECRET_KEY) < 30:
        raise Exception(f"Use longer DOWNLOADS_SECRET_KEY! {DOWNLOADS_SECRET_KEY=} {len(DOWNLOADS_SECRET_KEY)=}")

    middleware(app)

    app.register_blueprint(account)
    app.register_blueprint(blog)
    app.register_blueprint(dyn)
    app.register_blueprint(page)
    app.register_blueprint(cli)

    extensions(app)

    return app


@functools.cache
def get_static_file_contents(filepath):
    if os.path.isfile(filepath):
        with open(filepath, "r") as static_file:
            return static_file.read()
    return ""


def jinja_md5(s):
    return hashlib.md5(s.encode()).hexdigest()


def jinja_urlsafe_b64encode(string):
    return base64.urlsafe_b64encode(string.encode()).decode()


def jinja_format_list(lst, style="standard"):
    return babel_list.format_list(lst, style=style, locale=get_locale())


# https://stackoverflow.com/a/31608030
def jinja_shuffle_stable_day(list_items):
    result = list(list_items)
    random.Random(datetime.datetime.now(tz=datetime.timezone.utc).strftime("%Y-%m-%d")).shuffle(result)
    return result


def extensions(app):
    """
    Register 0 or more extensions (mutates the app passed in).

    :param app: Flask application instance
    :return: None
    """
    compress.init_app(app)
    debug_toolbar.init_app(app)
    flask_static_digest.init_app(app)
    with app.app_context():
        try:
            with Session(mariapersist_engine) as mariapersist_session:
                mariapersist_session.execute("SELECT 1")
        except Exception:
            if os.getenv("DATA_IMPORTS_MODE", "") == "1":
                # print("Ignoring mariapersist not being online because DATA_IMPORTS_MODE=1")
                pass
            else:
                print("mariapersist not yet online, restarting")
                time.sleep(3)
                sys.exit(1)
    mail.init_app(app)

    def localeselector():
        if g.known_mirror_mode:
            return request.headers.get("x-known-mirror-lang") or "en"

        potential_locale = request.headers["Host"].split(".")[0]
        if potential_locale in [allthethings.utils.get_domain_lang_code(locale) for locale in allthethings.utils.list_translations().values()]:
            selected_locale = allthethings.utils.domain_lang_code_to_full_lang_code(potential_locale)
            # print(f"{selected_locale=}")
            return selected_locale
        return "en"

    babel.init_app(app, locale_selector=localeselector)

    # https://stackoverflow.com/a/57950565
    app.jinja_env.trim_blocks = True
    app.jinja_env.lstrip_blocks = True
    app.jinja_env.cache_size = -1
    app.jinja_env.bytecode_cache = jinja2.FileSystemBytecodeCache(directory="/tmpfs")
    app.jinja_env.globals["get_locale"] = get_locale
    app.jinja_env.globals["make_code_for_display"] = allthethings.utils.make_code_for_display
    app.jinja_env.globals["md5"] = jinja_md5
    app.jinja_env.globals["FEATURE_FLAGS"] = allthethings.utils.FEATURE_FLAGS
    app.jinja_env.globals["urlsafe_b64encode"] = jinja_urlsafe_b64encode
    app.jinja_env.globals["format_list"] = jinja_format_list
    app.jinja_env.globals["shuffle_stable_day"] = jinja_shuffle_stable_day

    # https://stackoverflow.com/a/18095320
    hash_cache = {}

    @app.url_defaults
    def add_hash_for_static_files(endpoint, values):
        """Add content hash argument for url to make url unique.
        It's have sense for updates to avoid caches.
        """
        if endpoint != "static":
            return
        filename = values["filename"]
        # Exclude some.
        if filename in ["content-search.xml"]:
            return
        if filename in hash_cache:
            values["hash"] = hash_cache[filename]
            return
        filepath = safe_join(app.static_folder, filename)
        if os.path.isfile(filepath):
            with open(filepath, "rb") as static_file:
                filehash = hashlib.md5(static_file.read()).hexdigest()[:20]
                values["hash"] = hash_cache[filename] = filehash

    translations_with_english_fallback = set()

    @app.before_request
    def before_req():
        g.known_mirror_mode = False
        g.csp_nonce = shortuuid.random(length=25)

        try:
            request.args.get("test")
        except Exception:
            return "", 500

        # if request.headers.get("x-known-mirror-key") in KNOWN_MIRROR_KEYS:
        #     g.known_mirror_mode = True
        # else:
        #     g.known_mirror_mode = False
        #     # if X_AA_SECRET_CF is not None and request.headers.get('x-aa-secret-cf') != X_AA_SECRET_CF and (not request.full_path.startswith('/dyn/up')) and ((request.headers.get('cf-ray') is not None) or (request.headers.get('cf-worker') is not None) or (request.headers.get('cf-visitor') is not None)):
        #     #     return gettext('layout.index.invalid_request', websites=', '.join(VALID_OTHER_DOMAINS))

        if X_AA_SECRET is not None and request.headers.get("x-aa-secret") != X_AA_SECRET and (not request.full_path.startswith("/dyn/up")):
            return gettext("layout.index.invalid_request", websites=", ".join(VALID_OTHER_DOMAINS))

        # Add English as a fallback language to all translations.
        translations = get_translations()
        if translations not in translations_with_english_fallback and translations._fallback is None:
            with force_locale("en"):
                try:
                    translations.add_fallback(get_translations())
                except Exception as err:
                    print(f"Warning: exception during adding fallback translations: {err=}")
            translations_with_english_fallback.add(translations)

        g.app_debug = app.debug
        valid_other_domains = list(VALID_OTHER_DOMAINS)
        if app.debug:
            valid_other_domains.extend(["localtest.me:8000", "localtest"])
        # Not just for app.debug, but also for Docker health check.
        if "localhost:8000" not in valid_other_domains:
            valid_other_domains.append("localhost:8000")
        g.valid_other_domains = valid_other_domains
        g.official_domains = list(VALID_OTHER_DOMAINS)

        if g.known_mirror_mode and (not app.debug):
            g.base_domain = request.headers["x-known-mirror-host"]
        else:
            g.base_domain = VALID_OTHER_DOMAINS[0]
            for valid_other_domain in valid_other_domains:
                if request.headers["Host"].endswith(valid_other_domain):
                    g.base_domain = valid_other_domain
                    break

        g.domain_lang_code = allthethings.utils.get_domain_lang_code(get_locale())
        g.full_lang_code = allthethings.utils.get_full_lang_code(get_locale())

        g.secure_domain = g.base_domain not in ["localtest.me:8000", "localhost:8000"]
        g.full_domain = g.base_domain
        full_hostname = g.base_domain
        if (g.domain_lang_code != "en") and (not g.known_mirror_mode):
            g.full_domain = g.domain_lang_code + "." + g.base_domain
            full_hostname = g.domain_lang_code + "." + g.base_domain
        if g.secure_domain:
            g.full_domain = "https://" + g.full_domain
        else:
            g.full_domain = "http://" + g.full_domain

        # TODO: change proxies to use domain name in Host.
        host_is_ip = False
        try:
            ipaddress.ip_address(request.headers["Host"])
            host_is_ip = True
        except Exception:
            pass

        if (not g.known_mirror_mode) and (not host_is_ip) and (request.headers["Host"] != full_hostname):
            redir_path = f"{g.full_domain}{request.full_path}"
            print(f"Warning: redirecting {request.headers['Host']=} {request.full_path=} to {redir_path=} because {full_hostname=} {g.base_domain=}")
            if request.headers["Host"] == f"www.{g.base_domain}":
                # Guard against misformed paths
                try:
                    return redirect(redir_path, code=301)
                except Exception:
                    return "", 500
            elif (KNOWN_MIRROR_DOMAIN is not None) and (request.headers["Host"] == KNOWN_MIRROR_DOMAIN):
                if request.path in ["/dyn/up/databases/"]:
                    pass
                else:
                    return "", 500
            else:
                return render_template("page/redirect.html", redirect_url=redir_path), 500

        g.languages = [
            (allthethings.utils.get_domain_lang_code(locale), allthethings.utils.get_domain_lang_code_display_name(locale), locale.get_display_name(get_locale()))
            for locale in allthethings.utils.list_translations().values()
        ]
        g.languages.sort()

        # doc_counts = {content_type['key']: content_type['doc_count'] for content_type in all_search_aggs('en', 'aarecords')[0]['search_content_type']}
        # doc_counts['total_without_journals'] = sum(doc_counts.values())
        # doc_counts_journals = {}
        # try:
        #     doc_counts_journals = {content_type['key']: content_type['doc_count'] for content_type in all_search_aggs('en', 'aarecords_journals')[0]['search_content_type']}
        # except Exception:
        #     pass
        # doc_counts['journal_article'] = doc_counts_journals.get('journal_article') or 100000000
        # doc_counts['total'] = doc_counts['total_without_journals'] + doc_counts['journal_article']
        # doc_counts['book_comic'] = doc_counts.get('book_comic') or 0
        # doc_counts['magazine'] = doc_counts.get('magazine') or 0
        # doc_counts['book_any'] = (doc_counts.get('book_unknown') or 0) + (doc_counts.get('book_fiction') or 0) + (doc_counts.get('book_nonfiction') or 0)
        search_results_raw = allthethings.utils.get_smallstats()["aggs_search_results_raw_by_search_index_long"]
        g.header_stats = {
            "total_without_journals": babel_numbers.format_decimal(search_results_raw["aarecords"]["hits"]["total"]["value"], locale=get_locale()),
            "journal_article": babel_numbers.format_decimal(search_results_raw["aarecords_journals"]["hits"]["total"]["value"], locale=get_locale()),
        }

        # new_header_tagline_scihub = gettext('layout.index.header.tagline_scihub')
        # new_header_tagline_libgen = gettext('layout.index.header.tagline_libgen')
        # new_header_tagline_zlib = gettext('layout.index.header.tagline_zlib')
        # _new_header_tagline_openlib = gettext('layout.index.header.tagline_openlib')
        # _new_header_tagline_ia = gettext('layout.index.header.tagline_ia')
        # new_header_tagline_duxiu = gettext('layout.index.header.tagline_duxiu')
        # new_header_tagline_separator = gettext('layout.index.header.tagline_separator')
        # new_header_tagline_and = gettext('layout.index.header.tagline_and')
        # new_header_tagline_and_more = gettext('layout.index.header.tagline_and_more')
        search_results_raw = allthethings.utils.get_smallstats()["aggs_search_results_raw_by_search_index_long"]
        new_stats = {
            "book_count": g.header_stats["total_without_journals"],
            "paper_count": g.header_stats["journal_article"],
            # 'libraries': new_header_tagline_separator.join([new_header_tagline_scihub, new_header_tagline_libgen]),
            # 'libraries': "".join([new_header_tagline_scihub, new_header_tagline_and, new_header_tagline_libgen]),
            # 'scraped': new_header_tagline_separator.join([new_header_tagline_zlib, new_header_tagline_duxiu, new_header_tagline_and_more]),
        }
        # tagline_newnew2a = gettext('layout.index.header.tagline_newnew2a', **new_stats)
        # tagline_newnew2b = gettext('layout.index.header.tagline_newnew2b', **new_stats)
        # tagline_newnew4 = gettext('layout.index.header.tagline_open_source')
        # new_header_tagline = " ".join([gettext('layout.index.header.tagline_new1'), tagline_newnew2a, tagline_newnew2b, gettext('layout.index.header.tagline_new3', **new_stats), tagline_newnew4])
        # g.header_tagline = new_header_tagline
        # g.header_tagline_mid = " ".join([gettext('layout.index.header.tagline_new1'), tagline_newnew2a, tagline_newnew2b, gettext('layout.index.header.tagline_new3', **new_stats)])
        # g.header_tagline_short = " ".join([gettext('layout.index.header.tagline_new1'), tagline_newnew2a, tagline_newnew2b])
        # if str(get_locale()) != 'en':
        #     with force_locale('en'):
        #         new_header_tagline_english = " ".join([gettext('layout.index.header.tagline_new1'), tagline_newnew2a, tagline_newnew2b, gettext('layout.index.header.tagline_new3', **new_stats), tagline_newnew4])
        #     if new_header_tagline == new_header_tagline_english:
        #         g.header_tagline = gettext('layout.index.header.tagline', **g.header_stats)
        #         g.header_tagline_mid = gettext('layout.index.header.tagline', **g.header_stats)
        #         g.header_tagline_short = gettext('layout.index.header.tagline_short')
        g.stats_tagline = gettext("layout.index.header.tagline_new3", **new_stats)

        g.is_membership_double = allthethings.utils.get_is_membership_double()
        g.is_membership_extra_month = allthethings.utils.get_is_membership_extra_month()

        # From https://hds-nabavi.medium.com/the-percent-of-the-month-completed-using-python-5eb4678e5847
        today = datetime.date.today().day
        currentYear = datetime.date.today().year
        currentMonth = datetime.date.today().month
        monthrange = calendar.monthrange(currentYear, currentMonth)[1]
        g.fraction_of_the_month = today / monthrange

        g.darkreader_code = get_static_file_contents(safe_join(app.static_folder, "js/darkreader.js"))

        torrents_header_summary = allthethings.utils.get_torrents_header_summary(mariapersist_engine)  # Still run the code in debug mode
        if app.debug:
            torrents_header_summary = {
                "duxiu": 286098510866382,
                "hathi": 8776584880429,
                "ia": 303517400506971,
                "libgen_li": 186036300101109,
                "libgen_rs": 82498573202926,
                "scihub": 89609606520278,
                "upload": 33538060514459,
                "zlib": 74800837237738,
            }

        torrents_bar_names = ["upload", "ia", "duxiu", "hathi", "libgen_li", "zlib", "libgen_rs", "scihub"]
        g.torrents_bar_items = []
        if torrents_header_summary is not None:
            torrents_size_total = sum([size for name, size in torrents_header_summary.items() if name in torrents_bar_names])
            if torrents_size_total > 0:
                torrents_size_so_far = 0
                for name in torrents_bar_names:
                    size = torrents_header_summary[name]
                    g.torrents_bar_items.append(
                        {
                            "name": name,
                            "start_percent": (torrents_size_so_far * 100.0 / torrents_size_total),
                            "width_percent": (size * 100.0 / torrents_size_total),
                            "size_string": allthethings.utils.format_filesize_short(size),
                            "color": {
                                "ia": "#0095ff",
                                "duxiu": "#0095ff",
                                "hathi": "#0095ff",
                                "upload": "#0095ff",
                                "libgen_li": "#44affc",
                                "zlib": "#44affc",
                                "libgen_rs": "#b66fff",
                                "scihub": "#b66fff",
                            }[name],
                        }
                    )
                    torrents_size_so_far += size

        ref_id = request.args.get("r") or ""
        if allthethings.utils.validate_ref_id(ref_id):
            updated_args = request.args.to_dict()
            updated_args.pop("r", None)
            clean_url = request.path + (f"?{urllib.parse.urlencode(updated_args)}" if len(updated_args) > 0 else "")
            resp = make_response(redirect(clean_url, code=302))
            resp.set_cookie(
                key="ref_id",
                value=ref_id,
                expires=datetime.datetime(9999, 1, 1),
                httponly=True,
                secure=g.secure_domain,
                domain=g.base_domain,
            )
            resp.set_cookie(
                key="ref_referer_header",
                value=request.headers.get("Referer") or "",
                expires=datetime.datetime(9999, 1, 1),
                httponly=True,
                secure=g.secure_domain,
                domain=g.base_domain,
            )
            return resp

        if g.known_mirror_mode:
            account_id = allthethings.utils.get_UNCHECKED_account_id(request.cookies)  # Don't check, for performance
            if (account_id is None) and (request.path not in ["/account/", "/account", "/account/register", "/account/register/"]):
                return redirect("/account/", code=302)

    @app.after_request
    def after_req(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        # https://software.annas-archive.gl/AnnaArchivist/annas-archive/-/work_items/331
        # TODO: replace 'connect-src', 'frame-src', 'worker-src' and 'style-src' loose declarations with more specific ones (make sure /scidb and /view keep working)
        # TODO: Bring back CSP but only with thorough testing of /scidb and /view (see README for /view test files)
        # TODO: replace 'unsafe-inline' declarations with 'nonce-{g.csp_nonce}'.
        # response.headers.setdefault(
        #     "Content-Security-Policy",
        #     "default-src 'self'; img-src * data: blob:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' data: blob: *; object-src 'none'; connect-src 'self' data: blob: *; frame-src data: blob: *; worker-src data: blob: *",
        # )
        if g.secure_domain:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")

        if g.known_mirror_mode:
            allthethings.utils.add_nocache_to_headers(response.headers)
            return response

        if request.path.startswith("/css/") or request.path.startswith("/js/") or request.path.endswith(".png") or request.path.endswith("site.webmanifest") or request.path.endswith(".ico"):
            minutes = 60 * 3
            cloudflare_minutes = minutes
            response.headers.remove("Cache-Control")
            response.headers.add("Cache-Control", f"public, max-age={int(60 * minutes)}, s-maxage={int(60 * cloudflare_minutes)}, immutable")
            response.headers.add("X-AA-Debug-Cache-Control", f"public, max-age={int(60 * minutes)}, s-maxage={int(60 * cloudflare_minutes)}, immutable")
            response.headers.add("Cloudflare-CDN-Cache-Control", f"public, max-age={int(60 * cloudflare_minutes)}, s-maxage={int(60 * cloudflare_minutes)}, immutable")
            response.headers.add("X-AA-Debug-Cloudflare-CDN-Cache-Control", f"public, max-age={int(60 * cloudflare_minutes)}, s-maxage={int(60 * cloudflare_minutes)}, immutable")
        return response

    @app.errorhandler(werkzeug.exceptions.NotFound)
    @app.errorhandler(werkzeug.exceptions.MethodNotAllowed)
    @app.errorhandler(werkzeug.exceptions.BadRequest)
    @app.errorhandler(werkzeug.exceptions.RequestedRangeNotSatisfiable)
    def handle_not_found_exception(err):
        return "404 Not found", 404

    @app.errorhandler(Exception)
    def handle_generic_exception(err):
        print(f"Fatal error ///// {repr(err)} ///// {traceback.format_exc()}")
        return "500 Fatal error", 500

    return None


def middleware(app):
    """
    Register 0 or more middleware (mutates the app passed in).

    :param app: Flask application instance
    :return: None
    """
    # Enable the Flask interactive debugger in the brower for development.
    if app.debug:
        app.wsgi_app = DebuggedApplication(app.wsgi_app, evalex=True)

    # Set the real IP address into request.remote_addr when behind a proxy.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    return None


celery_app = create_celery_app()
