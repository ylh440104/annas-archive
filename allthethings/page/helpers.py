"""
Utility functions that don't depend on database access.
"""

from typing import Any, cast
import os
import re
import html
import functools
import orjson
import unicodedata

import langcodes

from allthethings.page.types import CommentsDict

# Taken from https://github.com/internetarchive/openlibrary/blob/e7e8aa5b8c/openlibrary/plugins/openlibrary/pages/languages.page
# because https://openlibrary.org/languages.json doesn't seem to give a complete list? (And ?limit=.. doesn't seem to work.)
ol_languages_json = orjson.loads(open(os.path.dirname(os.path.realpath(__file__)) + "/ol_languages.json").read())
ol_languages: dict[str, Any] = {}
for language in ol_languages_json:
    ol_languages[language["key"]] = language


# A mapping of countries to languages, for those countries that have a clear single spoken language.
# Courtesy of a friendly LLM.. beware of hallucinations!
country_lang_mapping = {
    "Albania": "Albanian",
    "Algeria": "Arabic",
    "Andorra": "Catalan",
    "Argentina": "Spanish",
    "Armenia": "Armenian",
    "Azerbaijan": "Azerbaijani",
    "Bahrain": "Arabic",
    "Bangladesh": "Bangla",
    "Belarus": "Belorussian",
    "Benin": "French",
    "Bhutan": "Dzongkha",
    "Brazil": "Portuguese",
    "Brunei Darussalam": "Malay",
    "Bulgaria": "Bulgarian",
    "Cambodia": "Khmer",
    "Caribbean Community": "English",
    "Chile": "Spanish",
    "China": "Mandarin",
    "Colombia": "Spanish",
    "Costa Rica": "Spanish",
    "Croatia": "Croatian",
    "Cuba": "Spanish",
    "Cur": "Papiamento",
    "Cyprus": "Greek",
    "Denmark": "Danish",
    "Dominican Republic": "Spanish",
    "Ecuador": "Spanish",
    "Egypt": "Arabic",
    "El Salvador": "Spanish",
    "Estonia": "Estonian",
    "Finland": "Finnish",
    "France": "French",
    "Gambia": "English",
    "Georgia": "Georgian",
    "Ghana": "English",
    "Greece": "Greek",
    "Guatemala": "Spanish",
    "Honduras": "Spanish",
    "Hungary": "Hungarian",
    "Iceland": "Icelandic",
    "Indonesia": "Bahasa Indonesia",
    "Iran": "Persian",
    "Iraq": "Arabic",
    "Israel": "Hebrew",
    "Italy": "Italian",
    "Japan": "Japanese",
    "Jordan": "Arabic",
    "Kazakhstan": "Kazak",
    "Kuwait": "Arabic",
    "Latvia": "Latvian",
    "Lebanon": "Arabic",
    "Libya": "Arabic",
    "Lithuania": "Lithuanian",
    "Malaysia": "Malay",
    "Maldives": "Dhivehi",
    "Mexico": "Spanish",
    "Moldova": "Moldovan",
    "Mongolia": "Mongolian",
    "Myanmar": "Burmese",
    "Namibia": "English",
    "Nepal": "Nepali",
    "Netherlands": "Dutch",
    "Nicaragua": "Spanish",
    "North Macedonia": "Macedonian",
    "Norway": "Norwegian",
    "Oman": "Arabic",
    "Pakistan": "Urdu",
    "Palestine": "Arabic",
    "Panama": "Spanish",
    "Paraguay": "Spanish",
    "Peru": "Spanish",
    "Philippines": "Filipino",
    "Poland": "Polish",
    "Portugal": "Portuguese",
    "Qatar": "Arabic",
    "Romania": "Romanian",
    "Saudi Arabia": "Arabic",
    "Slovenia": "Slovenian",
    "South Pacific": "English",
    "Spain": "Spanish",
    "Srpska": "Serbian",
    "Sweden": "Swedish",
    "Taiwan": "Mandarin",
    "Thailand": "Thai",
    "Turkey": "Turkish",
    "Ukraine": "Ukrainian",
    "United Arab Emirates": "Arabic",
    "United States": "English",
    "Uruguay": "Spanish",
    "Venezuela": "Spanish",
    "Vietnam": "Vietnamese",
}


def normalize_doi(s: str) -> str:
    if not (("/" in s) and (" " not in s)):
        return ""
    if s.startswith("doi:10."):
        return s[len("doi:") :].lower()
    if s.startswith("10."):
        return s.lower()
    return ""


# Example: zlib2/pilimi-zlib2-0-14679999-extra/11078831
def make_temp_anon_zlib_path(zlibrary_id: int, pilimi_torrent: str) -> str:
    prefix = "g5/zlib1/zlib1"
    if "-zlib2-" in pilimi_torrent:
        prefix = "g1/zlib2"
    return f"{prefix}/{pilimi_torrent.replace('.torrent', '')}/{zlibrary_id}"


def make_temp_anon_aac_path(prefix: str, file_aac_id: str, data_folder: str) -> str:
    date = data_folder.split("__")[3][0:8]
    return f"{prefix}/{date}/{data_folder}/{file_aac_id}"


def strip_description(description: str) -> str:
    first_pass = html.unescape(
        re.sub(
            r"<[^<]+?>",
            r" ",
            re.sub(
                r'<a.+?href="([^"]+)"[^>]*>',
                r"(\1) ",
                description.replace("</p>", "\n\n")
                .replace("</P>", "\n\n")
                .replace("<br>", "\n")
                .replace("<BR>", "\n")
                .replace("<br/>", "\n")
                .replace("<br />", "\n")
                .replace("<BR/>", "\n")
                .replace("<BR />", "\n"),
            ),
        )
    )
    return "\n".join([row for row in [row.strip() for row in first_pass.split("\n")] if row != ""])


# @functools.cache
# def get_e5_small_model():
#     return sentence_transformers.SentenceTransformer("intfloat/multilingual-e5-small")

# @functools.cache
# def get_tiktoken_text_embedding_3_small():
#     for attempt in range(1,100):
#         try:
#             return tiktoken.encoding_for_model("text-embedding-3-small")
#         except Exception:
#             if attempt > 20:
#                 raise


@functools.cache
def get_bcp47_lang_codes_parse_substr(substr: str) -> str:
    WRITING_POPULATION_MIN = 500000
    lang = ""
    debug_from = []
    if substr.lower() in ["china", "chinese", "han", "hans", "mandarin", "中文"]:
        debug_from.append("ZH special case")
        return "zh"
    if substr.lower() in ["hant", "taiwan", "taiwanese"]:
        debug_from.append("ZH-HANT special case")
        return "zh-Hant"
    if substr.lower() in ["esl"]:
        debug_from.append("ES special case")
        return "es"
    if substr.lower() in ["us"]:
        debug_from.append("EN special case")
        return "en"
    if substr.lower() in ["ndl"]:
        debug_from.append("NL special case")
        return "nl"
    if substr.lower() in ["esp", "esperanto", "eo"]:
        debug_from.append("EO special case")
        return "eo"
    if substr.lower() in ["la", "lat", "latin"]:
        debug_from.append("LA special case")
        return "la"
    try:
        langcode = langcodes.get(substr)
        if langcode.writing_population() < WRITING_POPULATION_MIN:
            raise langcodes.tag_parser.LanguageTagError()
        lang = str(langcodes.standardize_tag(langcode, macro=True))
        debug_from.append("langcodes.get")
    except langcodes.tag_parser.LanguageTagError:
        for country_name, language_name in country_lang_mapping.items():
            # Be careful not to use `in` here, or if we do then watch out for overlap, e.g. "Oman" in "Romania".
            if country_name.lower() == substr.lower():
                try:
                    langcode = langcodes.find(language_name)
                    if langcode.writing_population() < WRITING_POPULATION_MIN:
                        raise LookupError()
                    lang = str(langcodes.standardize_tag(langcode, macro=True))
                    debug_from.append(f"langcodes.find with country_lang_mapping {country_name.lower()=} == {substr.lower()=}")
                except LookupError:
                    pass
                break
        if lang == "":
            try:
                langcode = langcodes.find(substr)
                if langcode.writing_population() < WRITING_POPULATION_MIN:
                    raise LookupError()
                lang = str(langcodes.standardize_tag(langcode, macro=True))
                debug_from.append("langcodes.find WITHOUT country_lang_mapping")
            except LookupError:
                # In rare cases, disambiguate by saying that `substr` is written in English
                try:
                    langcode = langcodes.find(substr, language="en")
                    if langcode.writing_population() < WRITING_POPULATION_MIN:
                        raise LookupError()
                    lang = str(langcodes.standardize_tag(langcode, macro=True))
                    debug_from.append("langcodes.find with language=en")
                except LookupError:
                    lang = ""
    # Further specification is unnecessary for most languages, except Traditional Chinese.
    if ("-" in lang) and (lang != "zh-Hant"):
        lang = lang.split("-", 1)[0]
        debug_from.append("split on dash")
    # "urdu" not being converted to "ur" seems to be a bug in langcodes?
    if lang == "urdu":
        lang = "ur"
        debug_from.append("urdu to ur")
    # Same
    if lang == "thai":
        lang = "th"
        debug_from.append("thai to th")
    if lang in ["und", "mul", "mis"]:
        lang = ""
        debug_from.append("delete und/mul/mis")
    # print(f"{debug_from=}")
    return lang


@functools.cache
def get_bcp47_lang_codes(s: str) -> list[str]:
    potential_codes = list()
    potential_codes.append(get_bcp47_lang_codes_parse_substr(s))
    for substr in re.split(r"[-_,;/ ]", s):
        potential_codes.append(get_bcp47_lang_codes_parse_substr(substr.strip()))
    return list(dict.fromkeys([code for code in potential_codes if code != ""]))


# Stable, since we rely on the first remaining the first.
def combine_bcp47_lang_codes(sets_of_codes: list[list[str]]) -> list[str]:
    combined_codes = {}
    for codes in sets_of_codes:
        for code in codes:
            combined_codes[code] = 1
    return list(combined_codes.keys())


@functools.cache
def get_display_name_for_lang(lang_code: str, display_lang: str) -> str:
    result = langcodes.Language.make(lang_code).display_name(display_lang)
    if "[" not in result:
        result = result + " [" + lang_code + "]"
    return result.replace(" []", "")


def add_comments_to_dict[T](before_dict: T, comments: CommentsDict) -> T:
    after_dict: dict[str, Any] = {}
    for key, value in cast(dict[str, Any], before_dict).items():
        if key in comments:
            comment = comments[key]
            comment_content = comment[1][0] if len(comment[1]) == 1 else comment[1]
            if comment[0] == "before":
                # Triple-slashes means it shouldn't be put on the previous line by nice_json.
                after_dict["///" + key] = comment_content
            after_dict[key] = value
            if comment[0] == "after":
                after_dict["//" + key] = comment_content
        else:
            after_dict[key] = value
    return cast(T, after_dict)


def is_string_subsequence(needle: str, haystack: str) -> bool:
    normalized_needle = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", needle.lower()))
    normalized_haystack = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", haystack.lower()))
    current_pos = 0
    for c in normalized_needle:
        current_pos = normalized_haystack.find(c, current_pos) + 1
        if current_pos == 0:
            return False
    return True


def sort_by_length_and_filter_subsequences_with_longest_string_and_normalize_unicode(strings: list[str]) -> list[str]:
    # WARNING: we depend on this being stable sorted, e.g. when calling max(.., key=len).
    strings = [unicodedata.normalize("NFKC", string) for string in sorted(strings, key=len, reverse=True) if string != ""]
    if len(strings) == 0:
        return []
    strings_filtered = []
    for s in strings:
        if any([is_string_subsequence(s, string_filtered) for string_filtered in strings_filtered]):
            continue
        strings_filtered.append(s)
    return strings_filtered
