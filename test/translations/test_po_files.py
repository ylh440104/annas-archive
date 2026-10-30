"""
Tests that validate the .po translation files for common issues.

These tests scan the actual translation files in allthethings/translations/
and assert that none of them contain known-bad patterns.
"""

import re
from pathlib import Path

import polib
import pytest

TRANSLATIONS_DIR = Path(__file__).parent.parent.parent / "allthethings" / "translations"
OLD_STYLE_PLACEHOLDER_RE = re.compile(r"%\([a-zA-Z_]\w*\)s")

PLACEHOLDER_RE = re.compile(r"\{([^{}]*)\}")

TAG_RE = re.compile(r"<(/?)(\w+)(\s[^>]*)?\s*(/?)>")
VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}


def get_po_files() -> list[Path]:
    return sorted(TRANSLATIONS_DIR.glob("*/LC_MESSAGES/messages.po"))


def lang_from_path(path: Path) -> str:
    return path.parent.parent.name


def iter_entries(path: Path):
    """Yield non-obsolete entries with a non-empty msgstr."""
    for entry in polib.pofile(str(path), wrapwidth=0):
        if entry.obsolete or not entry.msgid or not entry.msgstr:
            continue
        yield entry


def parse_tags(text: str) -> list[tuple[str, str]]:
    """Parse HTML tags from text, returning (kind, name) tuples."""
    tags = []
    for match in TAG_RE.finditer(text):
        is_close = match.group(1) == "/"
        name = match.group(2).lower()
        is_self_close = match.group(4) == "/"
        if is_self_close:
            tags.append(("self-close", name))
        elif is_close:
            tags.append(("close", name))
        else:
            tags.append(("open", name))
    return tags


def check_nesting(text: str) -> list[str]:
    """Check for unbalanced HTML tags in text. Returns a list of error strings."""
    tags = parse_tags(text)
    stack: list[str] = []
    errors: list[str] = []

    for kind, name in tags:
        if kind == "self-close" or name in VOID_TAGS:
            continue
        elif kind == "open":
            stack.append(name)
        elif kind == "close":
            if not stack:
                errors.append(f"unexpected </{name}> with no matching opening tag")
            elif stack[-1] != name:
                errors.append(f"unexpected </{name}>, expected </{stack[-1]}>")
                if name in stack:
                    while stack and stack[-1] != name:
                        errors.append(f"unclosed <{stack.pop()}>")
                    if stack:
                        stack.pop()
            else:
                stack.pop()

    for name in reversed(stack):
        errors.append(f"unclosed <{name}>")

    return errors


# ---------------------------------------------------------------------------
# Collect test parameters once at import time
# ---------------------------------------------------------------------------

_po_files = get_po_files()
if not _po_files:
    pytest.skip("No .po files found", allow_module_level=True)


def _collect_old_style_placeholders() -> list[tuple[str, str, str, str]]:
    """Return (lang, msgid, msgstr, match) for every old-style placeholder found."""
    hits: list[tuple[str, str, str, str]] = []
    for path in _po_files:
        lang = lang_from_path(path)
        for entry in iter_entries(path):
            for m in OLD_STYLE_PLACEHOLDER_RE.finditer(entry.msgstr):
                hits.append((lang, entry.msgid, entry.msgstr, m.group()))
    return hits


def _find_placeholders(s: str) -> set[str]:
    """Find all {key} placeholders in a string, ignoring escaped {{ and }} braces."""
    return set(PLACEHOLDER_RE.findall(s.replace("{{", "").replace("}}", "")))


def _build_english_placeholders() -> dict[str, set[str]]:
    """Build a map of msgid -> set of placeholder keys from the English .po file."""
    en_path = TRANSLATIONS_DIR / "en" / "LC_MESSAGES" / "messages.po"
    result: dict[str, set[str]] = {}
    for entry in iter_entries(en_path):
        result[entry.msgid] = _find_placeholders(entry.msgstr)
    return result


def _collect_unexpected_placeholders() -> list[tuple[str, str, str, set[str], set[str]]]:
    """Return (lang, msgid, msgstr, unexpected, en_keys) for translations with
    placeholder keys that English doesn't have, which would crash gettext."""
    en_placeholders = _build_english_placeholders()
    hits: list[tuple[str, str, str, set[str], set[str]]] = []
    for path in _po_files:
        lang = lang_from_path(path)
        if lang == "en":
            continue
        for entry in iter_entries(path):
            en_keys = en_placeholders.get(entry.msgid, set())
            trans_keys = _find_placeholders(entry.msgstr)
            unexpected = trans_keys - en_keys
            if unexpected:
                hits.append((lang, entry.msgid, entry.msgstr, unexpected, en_keys))
    return hits


def _collect_html_errors() -> list[tuple[str, str, str, list[str]]]:
    """Return (lang, msgid, msgstr, errors) for every msgstr with HTML tag issues."""
    hits: list[tuple[str, str, str, list[str]]] = []
    for path in _po_files:
        lang = lang_from_path(path)
        for entry in iter_entries(path):
            errors = check_nesting(entry.msgstr)
            if errors:
                hits.append((lang, entry.msgid, entry.msgstr, errors))
    return hits


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestNoOldStylePlaceholders:
    """Translations must not use the old %(key)s placeholder syntax.

    The project uses {key} style placeholders. Any %(key)s leftover is a bug
    that will either render literally or cause a runtime KeyError.
    """

    _violations = _collect_old_style_placeholders()

    @pytest.mark.skipif(not _violations, reason="no old-style placeholders found")
    @pytest.mark.parametrize(
        "lang, msgid, msgstr, match",
        _violations,
        ids=[f"{lang}:{msgid}" for lang, msgid, _, _ in _violations] if _violations else [],
    )
    def test_no_old_style_placeholder(self, lang, msgid, msgstr, match):
        pytest.fail(f"[{lang}] msgid={msgid!r} contains old-style placeholder {match!r}\n" f"  msgstr: {msgstr!r}")


class TestBalancedHtmlTags:
    """Every msgstr containing HTML must have properly balanced tags.

    Unclosed or misnested tags can break the page layout for that language.
    """

    _violations = _collect_html_errors()

    @pytest.mark.skipif(not _violations, reason="no HTML tag issues found")
    @pytest.mark.parametrize(
        "lang, msgid, msgstr, errors",
        _violations,
        ids=[f"{lang}:{msgid}" for lang, msgid, _, _ in _violations] if _violations else [],
    )
    def test_balanced_html_tags(self, lang, msgid, msgstr, errors):
        error_list = "\n".join(f"  - {e}" for e in errors)
        pytest.fail(f"[{lang}] msgid={msgid!r} has unbalanced HTML tags:\n" f"{error_list}\n" f"  msgstr: {msgstr!r}")


class TestNoUnexpectedPlaceholders:
    """Locate any messages for which English is missing a {placeholder} key
    that other languages expect, which would cause gettext to crash at runtime.

    If a translation uses {foo} but English doesn't define {foo}, then at
    runtime gettext will raise a KeyError because the application only supplies
    the keys that English declares.
    """

    _violations = _collect_unexpected_placeholders()

    @pytest.mark.skipif(not _violations, reason="no unexpected placeholders found")
    @pytest.mark.parametrize(
        "lang, msgid, msgstr, unexpected, en_keys",
        _violations,
        ids=[f"{lang}:{msgid}" for lang, msgid, _, _, _ in _violations] if _violations else [],
    )
    def test_no_unexpected_placeholders(self, lang, msgid, msgstr, unexpected, en_keys):
        pytest.fail(f"[{lang}] msgid={msgid!r} uses placeholders not in English: {sorted(unexpected)}\n" f"  English keys: {sorted(en_keys)}\n" f"  msgstr: {msgstr!r}")
