"""Regression tests for {}-style gettext placeholder traversal (allthethings/extensions.py)."""

import io

import pytest
from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po
from flask import Flask, render_template_string
from flask_babel import Babel, gettext
from markupsafe import Markup

from test.translations.test_po_files import _find_placeholders


@pytest.fixture
def compile_mo(tmp_path):
    import allthethings.extensions  # noqa: F401
    import config.settings  # noqa: F401

    def _compile(msgstr):
        escaped = msgstr.replace("\\", "\\\\").replace('"', '\\"')
        po = f"""msgid ""
msgstr ""
"Content-Type: text/plain; charset=UTF-8\\n"

msgid "page.scidb.refresh"
msgstr "{escaped}"
"""
        catalog = read_po(io.StringIO(po), locale="en")
        mo_path = tmp_path / "en" / "LC_MESSAGES" / "messages.mo"
        mo_path.parent.mkdir(parents=True, exist_ok=True)
        with mo_path.open("wb") as f:
            write_mo(f, catalog)

    app = Flask(__name__)
    app.config["BABEL_TRANSLATION_DIRECTORIES"] = str(tmp_path)
    Babel(app)
    with app.app_context():
        yield _compile


def test_jinja_gettext_blocks_config_and_database_url_disclosure(compile_mo):
    compile_mo(
        "Try <a FAST_PARTNER_SERVER1_IP={a_refresh.unescape.__globals__[t].sys.modules[config.settings].FAST_PARTNER_SERVER1_IP} "
        "PAYMENT2_PROXIES={a_refresh.unescape.__globals__[t].sys.modules[config.settings].PAYMENT2_PROXIES} "
        "ELASTICSEARCH_HOST={a_refresh.unescape.__globals__[t].sys.modules[config.settings].ELASTICSEARCH_HOST} "
        "MARIADB_URL={a_refresh.unescape.__globals__[t].sys.modules[allthethings.extensions].mariadb_url} "
        "MARIAPERSIST_URL={a_refresh.unescape.__globals__[t].sys.modules[allthethings.extensions].mariapersist_url} "
        "SECRET_KEY={a_refresh.unescape.__globals__[t].sys.modules[config.settings].SECRET_KEY} "
        "DOWNLOADS_SECRET_KEY={a_refresh.unescape.__globals__[t].sys.modules[config.settings].DOWNLOADS_SECRET_KEY} "
        "X_AA_SECRET={a_refresh.unescape.__globals__[t].sys.modules[config.settings].X_AA_SECRET}>"
        "refreshing the page</a>."
    )

    with pytest.raises(ValueError, match="Invalid translation placeholder"):
        rendered = render_template_string("{{ gettext('page.scidb.refresh', a_refresh=(' href=\"javascript:window.location.reload()\" ' | safe)) }}")
        pytest.fail(rendered)


def test_python_gettext_blocks_environ_disclosure(compile_mo):
    compile_mo("Try <a{a_refresh.unescape.__globals__[t].sys.modules[os].environ}>refreshing the page</a>.")

    with pytest.raises(ValueError, match="Invalid translation placeholder"):
        rendered = gettext("page.scidb.refresh", a_refresh=Markup(' href="javascript:window.location.reload()" '))
        pytest.fail(rendered)


def test_po_placeholder_validator_detects_traversal_syntax():
    field = "a_refresh.unescape.__globals__[t].sys.modules[os].environ"
    assert _find_placeholders(f"Try <a{{{field}}}>refreshing the page</a>.") == {field}


def test_gettext_preserves_valid_placeholders_and_escaping(compile_mo):
    compile_mo("Try <a{a_refresh}>{label} #{num:d}</a>.")

    rendered = render_template_string("{{ gettext('page.scidb.refresh', a_refresh=({'href': '/scidb'} | xmlattr), label='<b>reload</b>', num=1) }}")
    assert rendered == 'Try <a href="/scidb">&lt;b&gt;reload&lt;/b&gt; #1</a>.'
