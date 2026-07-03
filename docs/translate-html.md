# `bin/translate-html`

`bin/translate-html` compiles hand-authored `*.html.j2` templates into `*.html` Jinja
templates and extracts an English gettext catalog. It lets a writer mark up prose with a
small set of `t-*` attributes/tags instead of hand-writing `{{ gettext(...) }}` calls
and keeping the catalog in sync by hand.

For where this fits in the broader translation pipeline, see [translations.md](translations.md).

## What it does, in one example

Source (`*.html.j2`):

```html
<p t-msgid="blog.all-isbns-winners.text1">A few months ago we announced a
<a href="./all-isbns.html">$10,000 bounty</a> to make the best visualization.</p>
```

Compiled output (`*.html`):

```jinja
<p>{{ gettext('blog.all-isbns-winners.text1', all_isbns=({"href": "./all-isbns.html"} | xmlattr)) }}</p>
```

Extracted into `allthethings/translations/en/LC_MESSAGES/messages.po`:

```po
msgid "blog.all-isbns-winners.text1"
msgstr "A few months ago we announced a <a {all_isbns}>$10,000 bounty</a> to make the best visualization."
```

The translator only ever sees/edits the `msgstr`. They can reorder words and move the
`<a {all_isbns}>...</a>` link anywhere in the sentence; the `{all_isbns}` placeholder
carries the real `href` (and any security attributes) supplied by the compiled template.

## Running it

```
bin/translate-html [INPUT ...] (-o FILE | -D DIR | -I)
```

| Argument | Meaning |
| --- | --- |
| `INPUT ...` | One or more input HTML files, or directories. For a directory, every `*.html.j2` file inside it is processed. |
| `-o, --output-file FILE` | Write a single output file. Only valid with a single input file. |
| `-D, --output-dir DIR` | Write outputs into `DIR`. |
| `-I, --in-place` | Write each output next to its source. A `*.html.j2` source is written as `*.html`; any other filename is overwritten in place. |

The output-mode flags are mutually exclusive. A directory input requires `-D` or `-I`.
With no output flag and a single file, the rewritten HTML and the resulting catalog are
printed to the console instead of being written.

In practice, you'll rarely call it directly. The canonical invocation lives in the update
scripts (see [translations.md](translations.md)):

```sh
bin/translate-html --in-place ./allthethings/**/templates/**/*.html.j2
```

Each processed file's extracted messages are merged into
`allthethings/translations/en/LC_MESSAGES/messages.po` (the path is hardcoded in
`rewrite_gettext`). When an output path is given, the English catalog is read, upserted,
and written back; with no output path the catalog is printed rather than saved.

## The `t-*` mini-language

All markup is expressed as HTML attributes or custom tags. The canonical summary lives in
the `HTMLTranslator` docstring in `bin/translate-html`; this section expands it.

### `t-msgid` — define a translatable block

Put `t-msgid="key"` on the element whose contents should be translated. The element's
inner content becomes the `msgstr`; the element itself is preserved in the output with
the `t-msgid` attribute stripped, and its content replaced by a `gettext()` call.

```html
<h1 t-msgid="blog.zlib-on-ipfs.title">Help seed Z-Library on IPFS</h1>
```

```jinja
<h1>{{ gettext('blog.zlib-on-ipfs.title') }}</h1>
```

Rules:

- The key must be **non-empty** and **unique** across everything processed in one run.
  A duplicate key raises `Duplicate t-msgid`. An empty `t-msgid=""` raises.
- Keys may contain characters like apostrophes (`it's_here`); they are emitted with
  `repr()` so the generated Jinja stays valid.
- **Blocks don't nest.** A `t-msgid` inside another `t-msgid` simply starts a second,
  independent block — it is *not* embedded in the outer translation string.
- Inline child tags (e.g. `<strong>`, `<em>`) are kept literally in the `msgstr`:
  `Welcome to <strong>our site</strong>!`. A nested tag that shares the block's tag name
  (`<div>` inside a `<div t-msgid>`) is tracked so its closing tag doesn't end the block
  early.

### `<a>` links — automatic placeholders

An `<a href="...">` inside a `t-msgid` block (without a `t-key`) is automatically turned
into a named placeholder. The key is derived from the URL to be human-readable, and the
`href` (plus any added security attributes) is passed via `| xmlattr`.

```html
<p t-msgid="msg">Visit <a href="/blog">our blog</a></p>
```

```jinja
<p>{{ gettext('msg', blog=({"href": "/blog"} | xmlattr)) }}</p>
```
```po
msgstr "Visit <a {blog}>our blog</a>"
```

Key generation (`slugify_url`):

- Relative URLs key off the last path segment (`/about` → `about`; `/some/dir/` → `dir`);
  `/blog/...` keys off `blog`. A relative `<a>` with no path (e.g. `href="#section"`)
  raises.
- Known hosts get friendlier keys and include a page title:
  - Wikipedia → `wikipedia_<article>` (e.g. `wikipedia_python_programming_language`).
  - GitHub → `github_<org>_<repo>` (e.g. `github_anthropics_anthropic_sdk_python`).
  - GitLab and `annas-archive.*` are also recognized.
- A URL `#fragment` is appended to the key. Keys starting with a digit get an `a_`
  prefix so they stay valid identifiers.
- **Duplicate links reuse** the same placeholder when their attributes match exactly;
  otherwise a numeric suffix (`_2`, `_3`, ...) is appended.

**External-link hardening.** Any link classified as external automatically gets
`rel="noopener noreferrer nofollow"` and `target="_blank"` (unless already present).
"External" means an `http`/`https` or protocol-relative (`//host/...`) URL whose host is
not an `annas-archive.*` domain.

### `t-key` — name a placeholder explicitly

Put `t-key="name"` on any element inside a `t-msgid` block to control the placeholder
name (and to make non-`<a>` elements into placeholders). The element's attributes are
carried via `| xmlattr`.

```html
<p t-msgid="msg">Hello <span class="name" t-key="user_name">User</span></p>
```
```po
msgstr "Hello <span {user_name}>User</span>"
```

The key must be a **valid Python identifier** (it becomes a `gettext()` keyword
argument). `t-key="foo-bar"` raises.

### `<t-expr t-key="k">` — embed a dynamic Jinja expression

Wraps a Jinja expression (or a literal) and turns it into a `{k}` placeholder whose value
is the expression.

```html
<p t-msgid="msg">You have <t-expr t-key="count">{{ items | length }}</t-expr> messages</p>
```
```jinja
<p>{{ gettext('msg', count=(items | length)) }}</p>
```
```po
msgstr "You have {count} messages"
```

- The content must be a single Jinja **expression** (`{{ ... }}`) or a bare literal
  (`30`, `'World'`, `True`) — a Jinja statement/comment or an HTML comment raises.
- `t-key` is required and must be a valid identifier. Empty content raises.
- `<t-expr>` cannot be nested.

### `<t-placeholder t-key="k">` — a value-only placeholder

Creates a `k=""` entry in the `gettext()` call **without** adding anything to the
translation string. Useful when the generated code needs a placeholder the translator
shouldn't see. Any content inside the tag is ignored.

```html
<p t-msgid="msg">Hello world<t-placeholder t-key="label"></t-placeholder></p>
```
```jinja
<p>{{ gettext('msg', label="") }}</p>
```
```po
msgstr "Hello world"
```

`t-key` required, must be a valid identifier, cannot be nested.

### `translatable` — render a child as-is (exclude from translation)

Marks an element inside a `t-msgid` block that should be rendered directly in the output
and **not** included in the translation string. Typically used for a trailing dynamic
element.

```html
<p t-msgid="msg">
    Click here:
    <a href="/page" translatable>{{ dynamic_link_text }}</a>
</p>
```

The `msgstr` is just `Click here:`; the `<a>...{{ dynamic_link_text }}...</a>` is emitted
verbatim into the output. `translatable` outside a `t-msgid` block raises. Per the
docstring it is meant to be the last child.

### `<t-include t-file="...">` — include escaped file content

Reads another file and inserts its content as **escaped** characters (so included text
can't inject markup).

```html
<p>Start <t-include t-file="snippet.txt" /> End</p>
```

- Paths starting with `/` resolve from the **project root** (nearest ancestor with a
  `pyproject.toml`); all other paths resolve relative to the template file's directory.
- Paths are resolved strictly and confined to the allowed root — traversal attempts
  (`../../../etc/passwd`, or `/..` escaping the project root) raise.
- Requires a file-path context; using `<t-include>` on in-memory content with no file
  path raises.

## How it works internally

`translate_jinja_template()` is the core entry point. Because html5lib can't parse Jinja
syntax, it uses a **hide → parse → restore** strategy:

1. **Hide Jinja.** Every `{{ ... }}`, `{% ... %}`, and `{# ... #}` fragment (that isn't
   inside an HTML comment) is replaced with a placeholder and stashed in a map.
   - Fragments in text/content become an HTML comment placeholder
     (`<!-- JINJA_PLACEHOLDER=<hex> -->`).
   - Fragments **inside an opening tag** become a uniquely-named boolean attribute
     (`jinja-placeholder-<hex>`), so multiple fragments in one tag survive html5lib's
     de-duplication, and a `>` inside a fragment (e.g. `{% if a > b %}`) doesn't
     prematurely end the tag.
2. **Parse & rewrite.** The now-valid HTML is parsed with `html5lib.parseFragment`, and
   `HTMLTranslator` walks the token stream, applying the `t-*` rules above. `t-msgid`
   content is accumulated into `self.translations[key]`; a `TranslationPlaceholder`
   marker is left in the token stream where the `gettext()` call will go. `<option>`
   content is special-cased (the parser treats it as plain text), so nested `t-msgid`s
   there are processed recursively first.
3. **Serialize.** A custom `UnescapingJinjaSerializer` renders the token stream back to
   HTML, taking care not to escape the hidden-Jinja placeholders and leaving `<script>`/
   `<style>` content unescaped. If any `TranslationPlaceholder` survives to
   serialization, that's an internal bug and raises.
4. **Restore Jinja.** The placeholders are swapped back for the original Jinja fragments.
   A placeholder-shaped token whose id was never registered raises rather than silently
   dropping content.

### Escaping notes

- Text inside a block is HTML-escaped, and literal `{`/`}` are doubled to `{{`/`}}` so
  the `msgstr` is a valid `str.format()` template (the runtime uses `{}`-style
  placeholders — see [translations.md](translations.md)).
- Attribute values on non-keyed inline tags are quoted (via `quoteattr`) and their `%`
  signs are doubled, so quotes can't break the markup and the `msgstr` stays a valid
  format template.
- `<script>`/`<style>` bodies are passed through verbatim (arrow functions, `&&`, `>`,
  embedded `{{ jinja }}` all survive un-escaped).

## Errors you might hit

All of these are `ValueError` (surfaced by the CLI as `Error processing '<file>': ...`):

| Message contains | Cause |
| --- | --- |
| `Duplicate t-msgid` | The same `t-msgid` key used twice in one run. |
| `empty t-msgid` | `t-msgid=""`. |
| `not a valid identifier` | A `t-key` (on any of `t-key`/`t-expr`/`t-placeholder`) that isn't a valid Python identifier. |
| `must have a non-empty 'href'` | An `<a>` inside a block with no `href`. |
| `must have a path` | A relative `<a>` href with no path (e.g. a bare `#fragment`). |
| `<a> href created invalid key` | The URL produced an unusable placeholder key. |
| `missing 't-key' attribute` | `<t-expr>` / `<t-placeholder>` without `t-key`. |
| `cannot be empty` | Empty `<t-expr>`. |
| `contains a Jinja comment or tag` | `<t-expr>` content isn't a plain `{{ expression }}` or literal. |
| `cannot be nested` | Nested `<t-expr>` or `<t-placeholder>`. |
| `can only be used inside a 't-msgid' block` | `translatable` used outside a block. |
| `must have a non-empty 't-file' attribute` / `Invalid or non-existent path` / `outside the allowed directory` | `<t-include>` path problems. |

## Tests

`test/translate_html/test_translate_html.py` is the behavioral spec — every rule and
error above has a corresponding test. It imports `bin/translate-html` via `importlib`
(the filename is hyphenated). It runs as part of the full suite — `./run test`
(`pytest test/`) — or on its own with `pytest test/translate_html/`. (Note
`./run lint:translations` is a *different* check: it runs `test/translations/`, which
validates the `.po` files, not `translate-html`.)
