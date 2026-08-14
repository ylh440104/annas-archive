"""
Search functionality for Anna's Archive.
Contains search aggregations, search function, and search_page route.
"""

from typing import Any, Mapping, cast
import time
import urllib.parse
import isbnlib

from flask import render_template, request, g, redirect, make_response
from flask.typing import ResponseReturnValue
from flask_babel import get_locale

from allthethings.page.types import (
    SearchDict,
    SearchAggregations,
    EsStatsEntry,
    FilterValues,
    PostFilterEntry,
    CustomSearchSorting,
    EsMsearchResponse,
    AarecordWithAdditional,
    SpecificSearchFieldsMapping,
    SpecificSearchField,
    HitsTotalObj,
)

from allthethings.extensions import es_aux, mariapersist_engine
from config.settings import FLASK_DEBUG
import allthethings.utils

from allthethings.page.helpers import get_display_name_for_lang

from allthethings.page.aarecord import (
    get_md5_content_type_mapping,
    get_access_types_mapping,
    get_record_sources_mapping,
    get_specific_search_fields_mapping,
    get_aarecords_mysql_debug,
    add_additional_to_aarecord,
)

# ES timeout constants
ES_TIMEOUT_PRIMARY = "4s"
ES_TIMEOUT_PRIMARY_METADATA = "10s"
ES_TIMEOUT = "2s"
ES_TIMEOUT_METADATA = "3s"


def all_search_aggs(display_lang: str, search_index_long: str) -> tuple[dict[str, Any], EsStatsEntry]:
    search_results_raw = allthethings.utils.get_smallstats()["aggs_search_results_raw_by_search_index_long"][search_index_long]

    all_aggregations = {}
    # Unfortunately we have to special case the "unknown language", which is currently represented with an empty string `bucket['key'] != ''`, otherwise this gives too much trouble in the UI.
    all_aggregations["search_most_likely_language_code"] = []
    for bucket in search_results_raw["aggregations"]["search_most_likely_language_code"]["buckets"]:
        if bucket["key"] == "":
            all_aggregations["search_most_likely_language_code"].append({"key": "_empty", "label": get_display_name_for_lang("", display_lang), "doc_count": bucket["doc_count"]})
        else:
            all_aggregations["search_most_likely_language_code"].append({"key": bucket["key"], "label": get_display_name_for_lang(bucket["key"], display_lang), "doc_count": bucket["doc_count"]})
    all_aggregations["search_most_likely_language_code"].sort(key=lambda bucket: bucket["doc_count"] + (1000000000 if bucket["key"] == display_lang else 0), reverse=True)

    content_type_buckets = list(search_results_raw["aggregations"]["search_content_type"]["buckets"])
    md5_content_type_mapping = get_md5_content_type_mapping(display_lang)
    all_aggregations["search_content_type"] = [{"key": bucket["key"], "label": md5_content_type_mapping[bucket["key"]], "doc_count": bucket["doc_count"]} for bucket in content_type_buckets]
    # content_type_keys_present = set([bucket['key'] for bucket in content_type_buckets])
    # for key, label in md5_content_type_mapping.items():
    #     if key not in content_type_keys_present:
    #         all_aggregations['search_content_type'].append({ 'key': key, 'label': label, 'doc_count': 0 })
    search_content_type_sorting = ["book_nonfiction", "book_fiction", "book_unknown", "journal_article"]
    all_aggregations["search_content_type"].sort(key=lambda bucket: (search_content_type_sorting.index(bucket["key"]) if bucket["key"] in search_content_type_sorting else 99999, -bucket["doc_count"]))

    # Similarly to the "unknown language" issue above, we have to filter for empty-string extensions, since it gives too much trouble.
    all_aggregations["search_extension"] = []
    for bucket in search_results_raw["aggregations"]["search_extension"]["buckets"]:
        if bucket["doc_count"] >= 1000 or FLASK_DEBUG:
            if bucket["key"] == "":
                all_aggregations["search_extension"].append({"key": "_empty", "label": "unknown", "doc_count": bucket["doc_count"]})
            else:
                all_aggregations["search_extension"].append({"key": bucket["key"], "label": bucket["key"], "doc_count": bucket["doc_count"]})

    access_types_buckets = list(search_results_raw["aggregations"]["search_access_types"]["buckets"])
    access_types_mapping = get_access_types_mapping(display_lang)
    all_aggregations["search_access_types"] = [{"key": bucket["key"], "label": access_types_mapping[bucket["key"]], "doc_count": bucket["doc_count"]} for bucket in access_types_buckets]
    # content_type_keys_present = set([bucket['key'] for bucket in access_types_buckets])
    # for key, label in access_types_mapping.items():
    #     if key not in content_type_keys_present:
    #         all_aggregations['search_access_types'].append({ 'key': key, 'label': label, 'doc_count': 0 })
    search_access_types_sorting = list(access_types_mapping.keys())
    all_aggregations["search_access_types"].sort(key=lambda bucket: (search_access_types_sorting.index(bucket["key"]) if bucket["key"] in search_access_types_sorting else 99999, -bucket["doc_count"]))

    record_sources_buckets = list(search_results_raw["aggregations"]["search_record_sources"]["buckets"])
    record_sources_mapping = get_record_sources_mapping(display_lang)
    all_aggregations["search_record_sources"] = [{"key": bucket["key"], "label": record_sources_mapping[bucket["key"]], "doc_count": bucket["doc_count"]} for bucket in record_sources_buckets]
    # content_type_keys_present = set([bucket['key'] for bucket in record_sources_buckets])
    # for key, label in record_sources_mapping.items():
    #     if key not in content_type_keys_present:
    #         all_aggregations['search_record_sources'].append({ 'key': key, 'label': label, 'doc_count': 0 })

    es_stat: EsStatsEntry = {"name": "all_search_aggs//" + search_index_long, "took": search_results_raw.get("took"), "timed_out": search_results_raw.get("timed_out")}

    return (all_aggregations, es_stat)


def search(
    search_input: str,
    results_from: int,
    max_results: int,
    filter_values: FilterValues = {},
    custom_search_sorting: CustomSearchSorting = ["_score"],
    search_desc: bool = False,
    search_index_short: str = "",
) -> SearchDict | tuple[str, int]:
    search_page_timer = time.perf_counter()

    results_from = max(0, results_from)
    max_results = max(1, max_results)

    had_es_timeout = False
    had_primary_es_timeout = False
    fatal_es_timeout = None
    es_stats: list[EsStatsEntry] = []

    search_index_long = allthethings.utils.SEARCH_INDEX_SHORT_LONG_MAPPING[search_index_short]

    post_filter: list[PostFilterEntry] = []
    for key, values in filter_values.items():
        if len(values) == 0:
            continue
        if any([(value.startswith("anti__")) for value in values]):
            post_filter.append(
                {"bool": {"must_not": {"terms": {f"search_only_fields.{key}": [value[len("anti__") :] if value != "anti___empty" else "" for value in values if value.startswith("anti__")]}}}}
            )
        if any([(not value.startswith("anti__")) for value in values]):
            post_filter.append({"terms": {f"search_only_fields.{key}": [value if value != "_empty" else "" for value in values if not value.startswith("anti__")]}})
    main_search_fields = []
    if len(search_input) > 0:
        main_search_fields.append(("search_only_fields.search_text", search_input))
        if search_desc:
            main_search_fields.append(("search_only_fields.search_description_comments", search_input))

    specific_search_fields_mapping: SpecificSearchFieldsMapping = get_specific_search_fields_mapping(get_locale())

    specific_search_fields: list[SpecificSearchField] = []
    for number in range(1, 10):
        term_type = request.args.get(f"termtype_{number}") or ""
        term_val = request.args.get(f"termval_{number}") or ""
        if (len(term_val) > 0) and (term_type in specific_search_fields_mapping):
            specific_search_fields.append((term_type, term_val))

    if (len(main_search_fields) == 0) and (len(specific_search_fields) == 0):
        search_query = {"match_all": {}}
        if custom_search_sorting == ["_score"]:
            custom_search_sorting = [{"search_only_fields.search_added_date": "desc"}, "_score"]
            if search_index_short == "":
                post_filter.append({"terms": {"search_only_fields.search_content_type": ["book_nonfiction", "book_fiction", "book_unknown"]}})
                post_filter.append({"terms": {"search_only_fields.search_access_types": ["aa_download"]}})
    else:
        search_query = {
            "bool": {
                "should": [
                    {
                        "bool": {
                            "should": [
                                # The 3.0 is from the 3x "boost" of title/author/etc in search_text.
                                {"rank_feature": {"field": "search_only_fields.search_score_base_rank", "boost": 3.0 * 10000.0}},
                                {
                                    "constant_score": {
                                        "filter": {"term": {"search_only_fields.search_most_likely_language_code": {"value": allthethings.utils.get_base_lang_code(get_locale())}}},
                                        "boost": 3.0 * 50000.0,
                                    },
                                },
                            ],
                            "must": [
                                {
                                    "bool": {
                                        "must": [
                                            {
                                                "bool": {
                                                    "should": [{"match_phrase": {field_name: {"query": field_value}}} for field_name, field_value in main_search_fields],
                                                },
                                            },
                                            *[{"match_phrase": {f"search_only_fields.search_{field_name}": {"query": field_value}}} for field_name, field_value in specific_search_fields],
                                        ],
                                    },
                                },
                            ],
                        },
                    },
                ],
                "must": [
                    {
                        "bool": {
                            "should": [
                                {"rank_feature": {"field": "search_only_fields.search_score_base_rank", "boost": 3.0 * 10000.0 / 100000.0}},
                                {
                                    "constant_score": {
                                        "filter": {"term": {"search_only_fields.search_most_likely_language_code": {"value": allthethings.utils.get_base_lang_code(get_locale())}}},
                                        "boost": 3.0 * 50000.0 / 100000.0,
                                    },
                                },
                            ],
                            "must": [
                                {
                                    "bool": {
                                        "must": [
                                            {
                                                "bool": {
                                                    "should": [
                                                        {"simple_query_string": {"query": field_value, "fields": [field_name], "default_operator": "and"}}
                                                        for field_name, field_value in main_search_fields
                                                    ],
                                                },
                                            },
                                            *[
                                                {"simple_query_string": {"query": field_value, "fields": [f"search_only_fields.search_{field_name}"], "default_operator": "and"}}
                                                for field_name, field_value in specific_search_fields
                                            ],
                                        ],
                                        "boost": 1.0 / 100000.0,
                                    },
                                },
                            ],
                        },
                    },
                ],
            },
        }

    es_handle = allthethings.utils.SEARCH_INDEX_TO_ES_MAPPING[search_index_long]

    primary_search_searches: list[Mapping[str, Any]] = [
        {"index": allthethings.utils.all_virtshards_for_index(search_index_long)},
        {
            "size": max_results,
            "from": results_from,
            "query": search_query if custom_search_sorting not in ["___aa_random_sorting"] else {"function_score": {"random_score": {}, "query": search_query}},
            "aggs": allthethings.utils.search_query_aggs(),
            "post_filter": {"bool": {"filter": post_filter}},
            "sort": custom_search_sorting if custom_search_sorting not in ["___aa_random_sorting"] else ["_score"],
            "track_total_hits": results_from + max_results * 10,
            "timeout": (ES_TIMEOUT_PRIMARY_METADATA if es_handle == es_aux else ES_TIMEOUT_PRIMARY),
            # "knn": { "field": "search_only_fields.search_e5_small_query", "query_vector": list(map(float, get_e5_small_model().encode(f"query: {search_input}", normalize_embeddings=True))), "k": 10, "num_candidates": 1000 },
        },
    ]

    search_names = ["search1_primary"]
    search_results_raw: EsMsearchResponse = {"responses": [{} for search_name in search_names]}
    for attempt in range(1, 100):
        try:
            search_results_raw = cast(
                EsMsearchResponse,
                dict(
                    es_handle.msearch(
                        request_timeout=(20 if es_handle == es_aux else 8),  # type: ignore[arg-type]
                        max_concurrent_searches=64,
                        max_concurrent_shard_requests=64,
                        searches=primary_search_searches,
                    )
                ),
            )
            for num, response in enumerate(search_results_raw["responses"]):
                if response.get("error"):
                    raise Exception(f"One of the msearch responses ({num=}) had an error: {response['error']=}")
            break
        except Exception as err:
            error_md5 = allthethings.utils.print_and_get_secure_error_md5(err, omit_traceback="Connection timed out" in str(err))
            print(f"Warning: another attempt during primary ES search {attempt=} {search_input=} {error_md5=}")
            if attempt >= 2:
                had_es_timeout = True
                had_primary_es_timeout = True
                fatal_es_timeout = error_md5
                print(f"Exception during primary ES search {attempt=} {search_input=} {error_md5=}")
                break
    for num, response in enumerate(search_results_raw["responses"]):
        es_stats.append({"name": search_names[num], "took": response.get("took"), "timed_out": response.get("timed_out"), "searches": primary_search_searches})
        if response.get("timed_out") or (response == {}):
            had_es_timeout = True
            had_primary_es_timeout = True
    primary_response_raw = search_results_raw["responses"][0]

    display_lang = allthethings.utils.get_base_lang_code(get_locale())
    try:
        all_aggregations, all_aggregations_es_stat = all_search_aggs(display_lang, search_index_long)
    except Exception:
        return "Page loading issue", 500
    es_stats.append(all_aggregations_es_stat)

    doc_counts = {}
    doc_counts["search_most_likely_language_code"] = {}
    doc_counts["search_content_type"] = {}
    doc_counts["search_extension"] = {}
    doc_counts["search_access_types"] = {}
    doc_counts["search_record_sources"] = {}
    if search_input == "":
        for bucket in all_aggregations["search_most_likely_language_code"]:
            doc_counts["search_most_likely_language_code"][bucket["key"]] = bucket["doc_count"]
        for bucket in all_aggregations["search_content_type"]:
            doc_counts["search_content_type"][bucket["key"]] = bucket["doc_count"]
        for bucket in all_aggregations["search_extension"]:
            doc_counts["search_extension"][bucket["key"]] = bucket["doc_count"]
        for bucket in all_aggregations["search_access_types"]:
            doc_counts["search_access_types"][bucket["key"]] = bucket["doc_count"]
        for bucket in all_aggregations["search_record_sources"]:
            doc_counts["search_record_sources"][bucket["key"]] = bucket["doc_count"]
    elif "aggregations" in primary_response_raw:
        if "search_most_likely_language_code" in primary_response_raw["aggregations"]:
            for bucket in primary_response_raw["aggregations"]["search_most_likely_language_code"]["buckets"]:
                doc_counts["search_most_likely_language_code"][bucket["key"] if bucket["key"] != "" else "_empty"] = bucket["doc_count"]
        for bucket in primary_response_raw["aggregations"]["search_content_type"]["buckets"]:
            doc_counts["search_content_type"][bucket["key"]] = bucket["doc_count"]
        for bucket in primary_response_raw["aggregations"]["search_extension"]["buckets"]:
            doc_counts["search_extension"][bucket["key"] if bucket["key"] != "" else "_empty"] = bucket["doc_count"]
        for bucket in primary_response_raw["aggregations"]["search_access_types"]["buckets"]:
            doc_counts["search_access_types"][bucket["key"]] = bucket["doc_count"]
        for bucket in primary_response_raw["aggregations"]["search_record_sources"]["buckets"]:
            doc_counts["search_record_sources"][bucket["key"]] = bucket["doc_count"]

    aggregations: SearchAggregations = {}
    aggregations["search_most_likely_language_code"] = [
        {
            **bucket,
            "doc_count": doc_counts["search_most_likely_language_code"].get(bucket["key"], 0),
            "selected": (bucket["key"] in filter_values["search_most_likely_language_code"]),
            "antiselected": (f"anti__{bucket['key']}" in filter_values["search_most_likely_language_code"]),
        }
        for bucket in all_aggregations["search_most_likely_language_code"]
    ]
    aggregations["search_content_type"] = [
        {
            **bucket,
            "doc_count": doc_counts["search_content_type"].get(bucket["key"], 0),
            "selected": (bucket["key"] in filter_values["search_content_type"]),
            "antiselected": (f"anti__{bucket['key']}" in filter_values["search_content_type"]),
        }
        for bucket in all_aggregations["search_content_type"]
    ]
    aggregations["search_extension"] = [
        {
            **bucket,
            "doc_count": doc_counts["search_extension"].get(bucket["key"], 0),
            "selected": (bucket["key"] in filter_values["search_extension"]),
            "antiselected": (f"anti__{bucket['key']}" in filter_values["search_extension"]),
        }
        for bucket in all_aggregations["search_extension"]
    ]
    aggregations["search_access_types"] = [
        {
            **bucket,
            "doc_count": doc_counts["search_access_types"].get(bucket["key"], 0),
            "selected": (bucket["key"] in filter_values["search_access_types"]),
            "antiselected": (f"anti__{bucket['key']}" in filter_values["search_access_types"]),
        }
        for bucket in all_aggregations["search_access_types"]
    ]
    aggregations["search_record_sources"] = [
        {
            **bucket,
            "doc_count": doc_counts["search_record_sources"].get(bucket["key"], 0),
            "selected": (bucket["key"] in filter_values["search_record_sources"]),
            "antiselected": (f"anti__{bucket['key']}" in filter_values["search_record_sources"]),
        }
        for bucket in all_aggregations["search_record_sources"]
    ]

    # Only sort languages, for the other lists we want consistency.
    aggregations["search_most_likely_language_code"] = sorted(
        aggregations["search_most_likely_language_code"], key=lambda bucket: bucket["doc_count"] + (1000000000 if bucket["key"] == display_lang else 0), reverse=True
    )

    search_aarecords: list[AarecordWithAdditional] = []
    primary_hits_total_obj: HitsTotalObj = {"value": 0, "relation": "eq"}
    if "hits" in primary_response_raw:
        search_aarecords = [
            add_additional_to_aarecord(aarecord_raw) for aarecord_raw in primary_response_raw["hits"]["hits"] if aarecord_raw["_id"] not in allthethings.utils.SEARCH_FILTERED_BAD_AARECORD_IDS
        ]
        primary_hits_total_obj = primary_response_raw["hits"]["total"]

    additional_search_aarecords: list[AarecordWithAdditional] = []
    additional_display_results = max(0, max_results - len(search_aarecords))
    if (results_from == 0) and (additional_display_results > 0) and (len(specific_search_fields) == 0):
        search_names2 = ["search2", "search3", "search4"]
        search_results_raw2: EsMsearchResponse = {"responses": [{} for search_name in search_names2]}
        for attempt in range(1, 100):
            try:
                search_results_raw2 = cast(
                    EsMsearchResponse,
                    dict(
                        es_handle.msearch(
                            request_timeout=(20 if es_handle == es_aux else 6),  # type: ignore[arg-type]
                            max_concurrent_searches=64,
                            max_concurrent_shard_requests=64,
                            searches=[
                                # For partial matches, first try our original query again but this time without filters.
                                {"index": allthethings.utils.all_virtshards_for_index(search_index_long)},
                                {
                                    "size": additional_display_results,
                                    "query": search_query if custom_search_sorting not in ["___aa_random_sorting"] else {"function_score": {"random_score": {}, "query": search_query}},
                                    "sort": custom_search_sorting if custom_search_sorting not in ["___aa_random_sorting"] else ["_score"],
                                    "track_total_hits": False,
                                    "timeout": (ES_TIMEOUT_METADATA if es_handle == es_aux else ES_TIMEOUT),
                                },
                                # Then do an "OR" query, but this time with the filters again.
                                {"index": allthethings.utils.all_virtshards_for_index(search_index_long)},
                                {
                                    "size": additional_display_results,
                                    "query": {"bool": {"must": {"multi_match": {"query": search_input, "fields": "search_only_fields.search_text"}}, "filter": post_filter}},
                                    # Don't use our own sorting here; otherwise we'll get a bunch of garbage at the top typically.
                                    "sort": ["_score"],
                                    "track_total_hits": False,
                                    "timeout": (ES_TIMEOUT_METADATA if es_handle == es_aux else ES_TIMEOUT),
                                },
                                # If we still don't have enough, do another OR query but this time without filters.
                                {"index": allthethings.utils.all_virtshards_for_index(search_index_long)},
                                {
                                    "size": additional_display_results,
                                    "query": {"bool": {"must": {"multi_match": {"query": search_input, "fields": "search_only_fields.search_text"}}}},
                                    # Don't use our own sorting here; otherwise we'll get a bunch of garbage at the top typically.
                                    "sort": ["_score"],
                                    "track_total_hits": False,
                                    "timeout": (ES_TIMEOUT_METADATA if es_handle == es_aux else ES_TIMEOUT),
                                },
                            ],
                        )
                    ),
                )
                for num, response in enumerate(search_results_raw2["responses"]):
                    if response.get("error"):
                        raise Exception(f"One of the msearch responses ({num=}) had an error: {response['error']=}")
                break
            except Exception:
                if attempt < 2:
                    print(f"Warning: another attempt during secondary ES search {search_input=}")
                else:
                    had_es_timeout = True
                    print(f"Warning: issue during secondary ES search {search_input=}")
                    break
        for num, response in enumerate(search_results_raw2["responses"]):
            es_stats.append({"name": search_names2[num], "took": response.get("took"), "timed_out": response.get("timed_out")})
            if response.get("timed_out"):
                had_es_timeout = True

        seen_ids = set([aarecord["id"] for aarecord in search_aarecords])
        search_result2_raw = search_results_raw2["responses"][0]
        if "hits" in search_result2_raw:
            additional_search_aarecords += [
                add_additional_to_aarecord(aarecord_raw)
                for aarecord_raw in search_result2_raw["hits"]["hits"]
                if aarecord_raw["_id"] not in seen_ids and aarecord_raw["_id"] not in allthethings.utils.SEARCH_FILTERED_BAD_AARECORD_IDS
            ]

        if len(additional_search_aarecords) < additional_display_results:
            seen_ids = seen_ids.union(set([aarecord["id"] for aarecord in additional_search_aarecords]))
            search_result3_raw = search_results_raw2["responses"][1]
            if "hits" in search_result3_raw:
                additional_search_aarecords += [
                    add_additional_to_aarecord(aarecord_raw)
                    for aarecord_raw in search_result3_raw["hits"]["hits"]
                    if aarecord_raw["_id"] not in seen_ids and aarecord_raw["_id"] not in allthethings.utils.SEARCH_FILTERED_BAD_AARECORD_IDS
                ]

            if len(additional_search_aarecords) < additional_display_results:
                seen_ids = seen_ids.union(set([aarecord["id"] for aarecord in additional_search_aarecords]))
                search_result4_raw = search_results_raw2["responses"][2]
                if "hits" in search_result4_raw:
                    additional_search_aarecords += [
                        add_additional_to_aarecord(aarecord_raw)
                        for aarecord_raw in search_result4_raw["hits"]["hits"]
                        if aarecord_raw["_id"] not in seen_ids and aarecord_raw["_id"] not in allthethings.utils.SEARCH_FILTERED_BAD_AARECORD_IDS
                    ]

    es_stats.append({"name": "search_page_timer", "took": (time.perf_counter() - search_page_timer) * 1000, "timed_out": False})

    search_dict: SearchDict = {
        "search_aarecords": search_aarecords[0:max_results],
        "additional_search_aarecords": additional_search_aarecords[0:additional_display_results],
        "max_search_aarecords_reached": (len(search_aarecords) >= max_results),
        "max_additional_search_aarecords_reached": (len(additional_search_aarecords) >= additional_display_results),
        "aggregations": aggregations,
        "search_index_short": search_index_short,
        "es_stats_json": es_stats,
        "had_primary_es_timeout": had_primary_es_timeout,
        "had_es_timeout": had_es_timeout,
        "fatal_es_timeout": fatal_es_timeout,
        "pagination_base_url": request.path + "?" + urllib.parse.urlencode([(k, v) for k, values in request.args.lists() for v in values if k != "page"] + [("page", "")]),
        "primary_hits_total_obj": primary_hits_total_obj,
        "max_display_results": max_results,
        "search_desc": search_desc,
        "specific_search_fields": specific_search_fields,
        "specific_search_fields_mapping": specific_search_fields_mapping,
    }
    return search_dict


MAX_DISPLAY_RESULTS = 50
MAX_PAGES = 100


@allthethings.utils.public_cache(minutes=5, cloudflare_minutes=60)
def search_page() -> ResponseReturnValue:
    if allthethings.utils.DOWN_FOR_MAINTENANCE:
        return render_template("page/maintenance.html", header_active="home/maintenance")

    if (
        ddg_cookie_resp := allthethings.utils.check_for_recent_ddg_cookie_or_membership(mariapersist_engine, minutes=5, member_protected_page_type="search", member_max_per_hour_per_type=60 * 3)
    ) is not None:
        return ddg_cookie_resp

    search_input = request.args.get("q", "").strip()
    filter_values = {
        "search_most_likely_language_code": [val.strip()[0:100] for val in request.args.getlist("lang")],
        "search_content_type": [val.strip()[0:100] for val in request.args.getlist("content")],
        "search_extension": [val.strip()[0:100] for val in request.args.getlist("ext")],
        "search_access_types": [val.strip()[0:100] for val in request.args.getlist("acc")],
        "search_record_sources": [val.strip()[0:100] for val in request.args.getlist("src")],
    }
    search_desc = request.args.get("desc", "").strip() == "1"
    page_value_str = request.args.get("page", "").strip()
    page_value = 1
    try:
        page_value = int(page_value_str)
    except Exception:
        pass
    page_value = max(1, min(MAX_PAGES, page_value))

    sort_value = request.args.get("sort", "").strip()
    display_value = request.args.get("display", "").strip()
    search_index_short = request.args.get("index", "").strip()
    if search_index_short not in allthethings.utils.SEARCH_INDEX_SHORT_LONG_MAPPING:
        search_index_short = ""

    if g.known_mirror_mode and (allthethings.utils.SEARCH_INDEX_SHORT_LONG_MAPPING[search_index_short] not in allthethings.utils.SEARCH_INDEXES_FOR_KNOWN_MIRRORS):
        # TODO:TRANSLATE
        return "Only available on the primary websites " + ", ".join(g.official_domains), 404

    # Correct ISBN by removing dashes so our search for them actually works.
    potential_isbn = search_input.replace("-", "")
    if search_input != potential_isbn and (isbnlib.is_isbn13(potential_isbn) or isbnlib.is_isbn10(potential_isbn)):
        updated_args = request.args.to_dict()
        updated_args["q"] = potential_isbn
        return redirect(f"/search?{urllib.parse.urlencode(updated_args)}", code=302)

    custom_search_sorting: CustomSearchSorting = ["_score"]
    if sort_value == "newest":
        custom_search_sorting = [{"search_only_fields.search_year": "desc"}, "_score"]
    elif sort_value == "oldest":
        custom_search_sorting = [{"search_only_fields.search_year": "asc"}, "_score"]
    elif sort_value == "largest":
        custom_search_sorting = [{"search_only_fields.search_filesize": "desc"}, "_score"]
    elif sort_value == "smallest":
        custom_search_sorting = [{"search_only_fields.search_filesize": "asc"}, "_score"]
    elif sort_value == "newest_added":
        custom_search_sorting = [{"search_only_fields.search_added_date": "desc"}, "_score"]
    elif sort_value == "oldest_added":
        custom_search_sorting = [{"search_only_fields.search_added_date": "asc"}, "_score"]
    elif sort_value == "random":
        custom_search_sorting = "___aa_random_sorting"

    search_dict = search(search_input, (page_value - 1) * MAX_DISPLAY_RESULTS, MAX_DISPLAY_RESULTS, filter_values, custom_search_sorting, search_desc, search_index_short)
    if isinstance(search_dict, tuple):
        # forward weird error tuple return
        return search_dict
    primary_hits_pages = min(MAX_PAGES, 1 + (max(0, search_dict["primary_hits_total_obj"]["value"] - 1) // MAX_DISPLAY_RESULTS))
    search_dict["primary_hits_pages"] = primary_hits_pages
    search_dict["display_value"] = display_value
    search_dict["sort_value"] = sort_value
    search_dict["page_value"] = page_value
    search_dict["pagination_pages_with_dots_large"] = allthethings.utils.build_pagination_pages_with_dots(primary_hits_pages, page_value, True)
    search_dict["pagination_pages_with_dots_small"] = allthethings.utils.build_pagination_pages_with_dots(primary_hits_pages, page_value, False)

    g.live_debug = False
    if request.args.get("livedebug") in [1, "1"]:
        if not allthethings.utils.check_is_member(request.cookies, mariapersist_engine):
            return "?livedebug=1 is only available for members.", 403
        g.live_debug = True
        search_dict["search_aarecords"] = get_aarecords_mysql_debug([aarecord["id"] for aarecord in search_dict["search_aarecords"]])
        search_dict["additional_search_aarecords"] = get_aarecords_mysql_debug([aarecord["id"] for aarecord in search_dict["additional_search_aarecords"]])

    g.hide_search_bar = True
    g.gray_background = True

    search_hashes = [record["id"].split("md5:")[1] for record in search_dict["search_aarecords"] if "md5:" in record["id"]]
    r = make_response((render_template("page/search.html", header_active="search", search_input=search_input, search_dict=search_dict, search_hashes=search_hashes), 200))
    # if had_es_timeout or (len(search_aarecords) == 0) or (custom_search_sorting in ["___aa_random_sorting"]) or g.live_debug:
    # Always add no-cache for now, because behavior is too flakey.
    r.headers.add("Cache-Control", "no-cache")
    return r
