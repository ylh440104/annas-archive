import os
import string

from flask_babel import Babel, Domain
from flask_debugtoolbar import DebugToolbarExtension
from flask_static_digest import FlaskStaticDigest
from flask_compress import Compress
import jinja2.ext
from jinja2.utils import pass_context
from markupsafe import Markup
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base
from elasticsearch import Elasticsearch, SerializationError, JSONSerializer
from flask_mail import Mail
from config.settings import ELASTICSEARCH_HOST, ELASTICSEARCHAUX_HOST, PYTHON_MAX_THREADS
import atexit
import orjson


class OrjsonSerializer(JSONSerializer):
    ORJSON_OPTIONS = orjson.OPT_PASSTHROUGH_DATETIME

    def dumps(self, data):
        try:
            return orjson.dumps(data, self.ORJSON_OPTIONS)
        except Exception as e:
            raise SerializationError(data, e)

    def loads(self, s):
        try:
            return orjson.loads(s)
        except Exception as e:
            raise SerializationError(s, e)


class _SafeTranslationFormatter(string.Formatter):
    """Allow only bare identifier placeholders ({key} or {key:d}); reject attribute/index traversal."""

    def __init__(self, escape_func=None):
        super().__init__()
        self._escape_func = escape_func

    def get_field(self, field_name, args, kwargs):
        if not isinstance(field_name, str) or not field_name.isidentifier():
            raise ValueError(f"Invalid translation placeholder: {field_name!r}")
        return kwargs[field_name], field_name

    def convert_field(self, value, conversion):
        if conversion is not None:
            raise ValueError(f"Unsupported translation conversion: {conversion!r}")
        return value

    def format_field(self, value, format_spec):
        if format_spec not in ("", "d"):
            raise ValueError(f"Unsupported translation format spec: {format_spec!r}")
        if self._escape_func is not None:
            if hasattr(value, "__html_format__"):
                rv = value.__html_format__(format_spec)
            elif hasattr(value, "__html__"):
                rv = value.__html__()
            else:
                rv = super().format_field(value, str(format_spec))
            return str(self._escape_func(rv))
        return super().format_field(value, format_spec)


_PLAIN_FORMATTER = _SafeTranslationFormatter()
_MARKUP_FORMATTER = _SafeTranslationFormatter(Markup.escape)


def _safe_format(s, **variables):
    if isinstance(s, Markup):
        return Markup(_MARKUP_FORMATTER.vformat(s, (), variables))
    return _PLAIN_FORMATTER.vformat(s, (), variables)


# Monkey-patch Flask-Babel's Domain to use {}-style format strings instead of %()s
# If translations break, check to see if flask-babel has changed the implementation.
def _gettext(self, string, **variables):
    t = self.get_translations()
    s = t.ugettext(string)
    return s if not variables else _safe_format(s, **variables)


def _ngettext(self, singular, plural, num, **variables):
    variables.setdefault("num", num)
    t = self.get_translations()
    s = t.ungettext(singular, plural, num)
    return s if not variables else _safe_format(s, **variables)


def _pgettext(self, context, string, **variables):
    t = self.get_translations()
    s = t.upgettext(context, string)
    return s if not variables else _safe_format(s, **variables)


def _npgettext(self, context, singular, plural, num, **variables):
    variables.setdefault("num", num)
    t = self.get_translations()
    s = t.unpgettext(context, singular, plural, num)
    return s if not variables else _safe_format(s, **variables)


Domain.gettext = _gettext
Domain.ngettext = _ngettext
Domain.pgettext = _pgettext
Domain.npgettext = _npgettext


# Monkey-patch Jinja2's gettext wrappers to use {}-style format strings
# If translations break, check to see if Jinja2.ext.i18n has changed implementations.
def _format_gettext(__context, rv, **variables):
    if __context.eval_ctx.autoescape:
        rv = Markup(rv)
    if not variables:
        return rv
    return _safe_format(rv, **variables)


def _make_new_gettext(func):
    @pass_context
    def gettext(__context, __string, **variables):
        rv = __context.call(func, __string)
        return _format_gettext(__context, rv, **variables)

    return gettext


def _make_new_ngettext(func):
    @pass_context
    def ngettext(__context, __singular, __plural, __num, **variables):
        variables.setdefault("num", __num)
        rv = __context.call(func, __singular, __plural, __num)
        return _format_gettext(__context, rv, **variables)

    return ngettext


def _make_new_pgettext(func):
    @pass_context
    def pgettext(__context, __string_ctx, __string, **variables):
        variables.setdefault("context", __string_ctx)
        rv = __context.call(func, __string_ctx, __string)
        return _format_gettext(__context, rv, **variables)

    return pgettext


def _make_new_npgettext(func):
    @pass_context
    def npgettext(__context, __string_ctx, __singular, __plural, __num, **variables):
        variables.setdefault("num", __num)
        variables.setdefault("context", __string_ctx)
        rv = __context.call(func, __string_ctx, __singular, __plural, __num)
        return _format_gettext(__context, rv, **variables)

    return npgettext


jinja2.ext._make_new_gettext = _make_new_gettext
jinja2.ext._make_new_ngettext = _make_new_ngettext
jinja2.ext._make_new_pgettext = _make_new_pgettext
jinja2.ext._make_new_npgettext = _make_new_npgettext

debug_toolbar = DebugToolbarExtension()
flask_static_digest = FlaskStaticDigest()
Base = declarative_base()
babel = Babel()
mail = Mail()
es = Elasticsearch(serializer=OrjsonSerializer(), hosts=[ELASTICSEARCH_HOST])
es_aux = Elasticsearch(serializer=OrjsonSerializer(), hosts=[ELASTICSEARCHAUX_HOST])
all_ex_handles = {"es": es, "es_aux": es_aux}
compress = Compress()

mariadb_user = "allthethings"
mariadb_password = "password"
mariadb_host = os.getenv("MARIADB_HOST") or "mariadb"
mariadb_port = "3306"
mariadb_db = "allthethings"
mariadb_url = f"mysql+pymysql://{mariadb_user}:{mariadb_password}@{mariadb_host}:{mariadb_port}/{mariadb_db}?read_timeout=120&write_timeout=120"
mariadb_url_no_timeout = f"mysql+pymysql://root:{mariadb_password}@{mariadb_host}:{mariadb_port}/{mariadb_db}"
if os.getenv("DATA_IMPORTS_MODE", "") == "1":
    mariadb_url = mariadb_url_no_timeout
engine = create_engine(mariadb_url, future=True, isolation_level="AUTOCOMMIT", pool_size=PYTHON_MAX_THREADS, max_overflow=10, pool_recycle=300, pool_pre_ping=True)

mariapersist_user = os.getenv("MARIAPERSIST_USER") or "allthethings"
mariapersist_password = os.getenv("MARIAPERSIST_PASSWORD") or "password"
mariapersist_host = os.getenv("MARIAPERSIST_HOST") or "mariapersist"
mariapersist_port = os.getenv("MARIAPERSIST_PORT") or "3333"
mariapersist_db = os.getenv("MARIAPERSIST_DATABASE") or mariapersist_user
mariapersist_url = f"mysql+pymysql://{mariapersist_user}:{mariapersist_password}@{mariapersist_host}:{mariapersist_port}/{mariapersist_db}?read_timeout=120&write_timeout=120"
mariapersist_engine = create_engine(
    mariapersist_url, future=True, isolation_level="AUTOCOMMIT", pool_size=PYTHON_MAX_THREADS, max_overflow=10, pool_recycle=300, pool_pre_ping=(os.getenv("DATA_IMPORTS_MODE", "") == "1")
)


@atexit.register
def close_engines():
    engine.dispose()
    mariapersist_engine.dispose()
