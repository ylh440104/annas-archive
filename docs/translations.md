# Translations & Localization

Anna's Archive is a multilingual site. It ships translations for ~65 languages, served
from language-specific subdomains (e.g. `es.annas-archive.org`, `zh.annas-archive.org`).
This document explains how translation works from end to end: how translatable strings
are authored, how they flow into per-language catalogs, and how a locale is chosen and
rendered at runtime.

If you only need to know how the `t-msgid` authoring syntax works, see
[translate-html.md](translate-html.md).

## Overview: the pipeline

There are two families of translatable strings and one shared gettext catalog:

1. **Regular Jinja templates and Python code** call `gettext('key')` /
   `_( ... )` / `{% trans %}` directly. Standard for the app UI.
2. **Blog posts and long-form pages** are authored as `*.html.j2` source files using a
   custom `t-msgid` markup, then compiled by `bin/translate-html` into `*.html`
   templates that contain `{{ gettext(...) }}` calls. This lets a writer mark up prose
   with links and dynamic values inline without hand-writing gettext calls. See
   [translate-html.md](translate-html.md).

Both feed the same gettext toolchain:

```
                       bin/translate-html --in-place
  *.html.j2  ────────────────────────────────────────────►  *.html   (committed)
  (authored)         (rewrites t-msgid → {{ gettext() }};                │
                      writes English msgstrs directly into               │
                      translations/en/.../messages.po)                   │
                                                                         │
  *.py, *.html  ───────────────────────────────────────────────────────► ▼
  (gettext calls)                               pybabel extract  →  messages.pot
                                                                         │
                                                pybabel update           │  (fans out new msgids to every locale)
                                                ─────────────────────────┤
                                                                         ▼
                                            translations/<locale>/LC_MESSAGES/messages.po
                                                                         │  (translators fill in msgstrs)
                                                    pybabel compile      ▼
                                            translations/<locale>/LC_MESSAGES/messages.mo
                                                                         │  (loaded at runtime by Flask-Babel)
                                                                         ▼
                                                                    rendered page
```

**Both `.po` and `.mo` files are committed to the repo** (`README.md`). `.mo` files are
the compiled binary catalogs Flask-Babel reads at runtime; committing them means a
deploy doesn't need a compile step.

## Where things live

| Path | What it is |
| --- | --- |
| `allthethings/**/templates/**/*.html.j2` | Hand-authored sources using `t-msgid` markup (blog posts, long pages). |
| `allthethings/**/templates/**/*.html` | Compiled output of `translate-html` (contains `{{ gettext(...) }}`). Also normal templates authored directly. We're working to convert these to `.j2` files |
| `bin/translate-html` | Compiler for the `t-msgid` markup. See [translate-html.md](translate-html.md). |
| `babel.cfg` | pybabel extraction config. |
| `messages.pot` | Extracted template catalog (all msgids, no translations). Repo root. |
| `allthethings/translations/<locale>/LC_MESSAGES/messages.po` | Per-language catalog (editable, human-readable). |
| `allthethings/translations/<locale>/LC_MESSAGES/messages.mo` | Compiled binary catalog loaded at runtime. |
| `allthethings/translations/en/LC_MESSAGES/messages.po` | The English catalog. Written directly by `translate-html`, then updated by pybabel. |
| `update-translations.sh` / `update-translations-en.sh` | The two entry-point scripts (below). |
| `mise.toml` | Exposes the scripts as `mise translate` / `mise translate-all`. |
| `test/translations/` | Validates the `.po` files. |
| `bin/check-translations` | Smoke-test that every locale's pages render. |

`babel.cfg` extracts from `**.py` and `**/templates/**.html` — note it targets the
**compiled** `.html`, not `.html.j2`. That is why `translate-html` must run *before*
`pybabel extract`: extraction reads the `{{ gettext(...) }}` calls that `translate-html`
generated, not the `t-msgid` source.

## Running the update

Both scripts run inside the `web` docker container via the `./run cmd` wrapper
(`./run cmd X` = `docker compose exec web X`). They are also exposed as mise tasks.

### English only (the fast path)

```sh
mise translate          # = uv run -- bash update-translations-en.sh
```

`update-translations-en.sh` does:

```sh
./run cmd bin/translate-html --in-place ./allthethings/**/templates/**/*.html.j2
./run cmd pybabel extract --no-location --omit-header --mapping-file="babel.cfg" --output-file="messages.pot" .
./run cmd pybabel update --locale="en" --no-wrap --omit-header --input-file="messages.pot" --output-dir="allthethings/translations" --no-fuzzy-matching
./run cmd pybabel compile --locale="en" --use-fuzzy --directory allthethings/translations
```

Use this after editing prose or `gettext` keys, when you only care about the English
strings being current.

### All languages

```sh
mise translate-all      # = uv run -- bash update-translations.sh
```

`update-translations.sh` runs the same first line, then the `extract`/`update`/`compile`
trio **three times in a loop** (`for _ in 1 2 3`) because some of these tools change
their output on repeated runs and need to reach a fixed point. Here `pybabel update`
runs with no `--locale`, so it fans new msgids out into *every* language's `.po`.

Neither script fills in translations for non-English languages — `pybabel update` only
inserts the new msgids (with empty msgstrs) into each locale's `.po`. Human translators
fill in the `msgstr` values out of band.

> **`.mo` churn.** The compiled `.mo` files change on every compile and create noisy
> diffs. To keep them out of your working changes locally:
> ```sh
> mise ignore-mo   # git update-index --assume-unchanged allthethings/translations/**/messages.mo
> ```

### Adding a new language

```sh
pybabel init -i messages.pot -d allthethings/translations -l es
```

Then run an update to fill it in and compile it. A locale becomes "available" to the app
only once its folder under `allthethings/translations/` contains **both** a `.po` and a
`.mo` file (see runtime section below).

## Runtime: how a locale is chosen and rendered

The app uses **Flask-Babel** (`flask_babel`, pinned in `pyproject.toml`).

### Initialization

- The `Babel()` singleton is created in `allthethings/extensions.py` (`babel = Babel()`).
- It is bound to the app in `allthethings/app.py`: `babel.init_app(app, locale_selector=localeselector)`.
- No `translation_directories` override — it uses the default `allthethings/translations/`.

**Monkey-patch — `{}`-style placeholders instead of `%(name)s`.**
`allthethings/extensions.py` replaces Flask-Babel's `Domain.gettext/ngettext/pgettext`
and Jinja2's gettext wrappers so that translation strings use Python `str.format()`
`{name}` placeholders rather than gettext's default `%(name)s`. This is why the catalogs
(and `translate-html` output) use `{...}` placeholders, and why literal braces in prose
are doubled (`{` → `{{`). The patch wraps the returned string in `Markup(...)` when
autoescape is on *before* calling `.format(**variables)`, so interpolated variables are
still HTML-escaped unless they are already marked safe.

### Locale selection — subdomain based

The locale comes entirely from the **subdomain**, resolved by `localeselector()` in
`allthethings/app.py`. There is **no cookie, session, or Accept-Language negotiation**.

1. In "known mirror" mode, the locale is read from the `x-known-mirror-lang` request
   header (default `"en"`).
2. Otherwise it takes the first DNS label of the `Host` header
   (`request.headers["Host"].split(".")[0]` — e.g. `es` in `es.annas-archive.org`), and
   if that matches a known domain-lang-code, converts it to a full locale.
3. Falls back to `"en"`.

Per request, `before_request` (in `allthethings/app.py`) stores the resolved codes on
Flask's `g` (`g.domain_lang_code`, `g.full_lang_code`, `g.base_domain`, `g.full_domain`)
and enforces the canonical language domain: a request arriving on the wrong/missing
language subdomain is 301-redirected to the correct one. It also adds English as a
**fallback** to every non-English catalog, so a missing translation renders the English
string rather than the raw key.

### Which languages are enabled

There is no hardcoded language list. The supported set is derived from the filesystem by
`list_translations()` in `allthethings/utils.py` (cached): it scans
`allthethings/translations/<folder>/LC_MESSAGES`, and a folder counts as an available
language **only if it has both a `.mo` and a `.po` file**. Folder names are parsed with
`babel.Locale.parse(...)`.

Some subdomain labels differ from the locale string. `get_domain_lang_code()` in
`allthethings/utils.py` maps them, e.g.:

| Locale (folder) | Subdomain label |
| --- | --- |
| `zh_Hant` | `tw` |
| `nb_NO` | `no` |
| `pt_BR` | `br` |
| `pt_PT` | `pt` |
| `ku_TR` | `kmr` |

`domain_lang_code_to_full_lang_code()` is the inverse used by the locale selector. The
user-facing language switcher (`g.languages`) is built from `list_translations()`.

### Using translations in templates and code

Flask-Babel installs the Jinja i18n extension, exposing `gettext`, `ngettext`,
`pgettext`, `_`, and `{% trans %}` to all templates. Most templates call
`gettext('key', var=...)` directly.

**Embedding HTML/links inside a translation** uses the `| xmlattr` filter so translators
can reposition markup without being able to inject unescaped HTML. The translated string
contains a `{placeholder}`, and the call passes a dict through `xmlattr`:

```jinja
{{ gettext('blog.all-isbns-winners.text1', all_isbns=({"href": "./all-isbns.html"} | xmlattr)) }}
```

with a catalog entry like:

```po
msgid "blog.all-isbns-winners.text1"
msgstr "A few months ago we announced a <a {all_isbns}>$10,000 bounty</a> ..."
```

Because the translated string is `Markup`, `.format()` escapes each interpolated value
unless it is already safe. `| xmlattr` and `| safe` produce safe markup, so attributes
and intentional HTML are injected without double-escaping while ordinary variables stay
escaped. `translate-html` generates exactly this pattern automatically from `t-msgid`
markup — see [translate-html.md](translate-html.md).

Locale-aware number, currency, and list formatting go through Babel helpers
(`babel.numbers.format_decimal/format_currency`, and a `format_list` Jinja global) keyed
on `get_locale()`.

## Validating translations

- `./run check-translations en ja` (wraps `bin/check-translations`) — HTTP smoke test
  that pages render for the given locales.
- `./run lint:translations` (`uv run pytest test/translations/`) — validates the `.po`
  files.
- `./run check` runs both as part of the standard checks.

Per `README.md`, run `./run check-translations` when you change translations.

## Gotchas

- **Run `translate-html` before `pybabel extract`.** Extraction reads the compiled
  `.html`, not `.html.j2`.
- **The all-languages script loops three times on purpose.** The pybabel tools aren't
  idempotent in a single pass; the loop reaches a fixed point.
- **`.mo` diffs are noisy.** Use `mise ignore-mo` locally.
- **Locale = subdomain.** To test a language locally, hit
  `http://es.localtest.me:8000` (per `README.md`), not a `/es/` path.
- **Jinja bytecode cache.** Compiled templates are cached on disk (`/tmpfs`,
  unbounded). If translated templates look stale while debugging, that cache is a
  suspect.
