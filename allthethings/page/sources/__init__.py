"""
Data source fetching functions for various book/record databases.
This package contains all `get_*_dicts` functions for different data sources.
"""

# Z-Library sources
from allthethings.page.sources.zlib import (
    zlib_book_dict_comments,
    zlib_add_edition_varia_normalized,
    get_zlib_book_dicts,
    get_aac_zlib3_book_dicts,
)

# Internet Archive sources
from allthethings.page.sources.ia import (
    extract_list_from_ia_json_field,
    get_ia_record_dicts,
)

# OpenLibrary sources
from allthethings.page.sources.ol import (
    extract_ol_str_field,
    extract_ol_author_field,
    process_ol_book_dict,
    get_ol_book_dicts,
)

# Libgen sources
from allthethings.page.sources.libgen import (
    libgenli_elem_descr_output,
    libgenli_elem_descr,
    lgli_normalize_meta_field,
    lgli_map_descriptions,
    get_lgrsnf_book_dicts,
    get_lgrsfic_book_dicts,
    get_lgli_file_dicts_fetch_data,
    get_lgli_file_dicts,
)

# ISBNdb and Scihub sources
from allthethings.page.sources.isbndb_scihub import (
    get_isbndb_dicts,
    get_scihub_doi_dicts,
)

# OCLC/WorldCat sources
from allthethings.page.sources.oclc import (
    oclc_get_authors_from_contributors,
    oclc_get_authors_from_authors,
    oclc_string_good_enough_for_best,
    get_oclc_dicts,
    get_aac_oclc_library_book_dicts,
)

# DuXiu/CADAL sources
from allthethings.page.sources.duxiu import (
    duxiu_get_filename_decoded,
    get_duxiu_dicts,
)

# Upload sources
from allthethings.page.sources.upload import (
    upload_book_exiftool_append,
    opf_extract_text,
    get_aac_upload_book_dicts,
)

# Miscellaneous AAC sources
from allthethings.page.sources.aac_misc import (
    get_aac_magzdb_book_dicts,
    get_nexusstc_ids,
    get_aac_nexusstc_book_dicts,
    get_aac_edsebk_book_dicts,
    get_aac_cerlalc_book_dicts,
    get_aac_czech_oo42hcks_book_dicts,
    get_aac_gbooks_book_dicts,
    get_aac_goodreads_book_dicts,
    get_aac_isbngrp_book_dicts,
    get_aac_libby_book_dicts,
    marc_parse_into_file_unified_data,
    get_aac_rgb_book_dicts,
    get_aac_trantor_book_dicts,
    get_aac_airitibooks_book_dicts,
    get_aac_bloomsbury_book_dicts,
    get_aac_chinese_architecture_book_dicts,
    get_aac_hentai_book_dicts,
    KULTURPASS_LANGUAGE_MAPPING,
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

__all__ = [
    # zlib
    "zlib_book_dict_comments",
    "zlib_add_edition_varia_normalized",
    "get_zlib_book_dicts",
    "get_aac_zlib3_book_dicts",
    # ia
    "extract_list_from_ia_json_field",
    "get_ia_record_dicts",
    # ol
    "extract_ol_str_field",
    "extract_ol_author_field",
    "process_ol_book_dict",
    "get_ol_book_dicts",
    # libgen
    "libgenli_elem_descr_output",
    "libgenli_elem_descr",
    "lgli_normalize_meta_field",
    "lgli_map_descriptions",
    "get_lgrsnf_book_dicts",
    "get_lgrsfic_book_dicts",
    "get_lgli_file_dicts_fetch_data",
    "get_lgli_file_dicts",
    # isbndb_scihub
    "get_isbndb_dicts",
    "get_scihub_doi_dicts",
    # oclc
    "oclc_get_authors_from_contributors",
    "oclc_get_authors_from_authors",
    "oclc_string_good_enough_for_best",
    "get_oclc_dicts",
    "get_aac_oclc_library_book_dicts",
    # duxiu
    "duxiu_get_filename_decoded",
    "get_duxiu_dicts",
    # upload
    "upload_book_exiftool_append",
    "opf_extract_text",
    "get_aac_upload_book_dicts",
    # aac_misc
    "get_aac_magzdb_book_dicts",
    "get_nexusstc_ids",
    "get_aac_nexusstc_book_dicts",
    "get_aac_edsebk_book_dicts",
    "get_aac_cerlalc_book_dicts",
    "get_aac_czech_oo42hcks_book_dicts",
    "get_aac_gbooks_book_dicts",
    "get_aac_goodreads_book_dicts",
    "get_aac_isbngrp_book_dicts",
    "get_aac_libby_book_dicts",
    "marc_parse_into_file_unified_data",
    "get_aac_rgb_book_dicts",
    "get_aac_trantor_book_dicts",
    "get_aac_airitibooks_book_dicts",
    "get_aac_bloomsbury_book_dicts",
    "get_aac_chinese_architecture_book_dicts",
    "get_aac_hentai_book_dicts",
    "KULTURPASS_LANGUAGE_MAPPING",
    "get_aac_kulturpass_book_dicts",
    "get_aac_hathi_book_dicts",
    "get_aac_huawen_library_book_dicts",
    "get_aac_ptpress_book_dicts",
    "get_aac_sciencereading_book_dicts",
    "get_aac_shukui_book_dicts",
    "get_aac_sklib_book_dicts",
    "get_aac_twlibrary_book_dicts",
    "get_aac_wanfang_book_dicts",
    "get_aac_zjjd_book_dicts",
    "get_aac_motw_book_dicts",
    "get_aac_zhizhen_book_dicts",
]
