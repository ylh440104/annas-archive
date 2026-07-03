# Documentation

Developer documentation for Anna's Archive.

## Translations & localization

- **[translations.md](translations.md)** — How the project handles translations and
  localization end to end: the source `.html.j2` → `.html` → `.po` → `.mo` pipeline,
  how Flask-Babel selects a locale at runtime (subdomain-based), how to run the
  translation update scripts, and how to add a new language.
- **[translate-html.md](translate-html.md)** — Reference for `bin/translate-html`, the
  tool that rewrites `t-msgid` blocks in `*.html.j2` templates into `{{ gettext(...) }}`
  calls and extracts the English catalog. Documents the `t-*` mini-language
  (`t-msgid`, `t-key`, `t-expr`, `t-placeholder`, `t-include`, `translatable`) with
  examples.
