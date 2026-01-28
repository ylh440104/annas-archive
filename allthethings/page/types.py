"""Type definitions for views.py"""

from typing_extensions import ReadOnly
from typing import TypedDict, Literal, Any


type CommentsDict = dict[str, tuple[Literal["before", "after"], str | list[str]]]


# ============================================================================
# Problem types
# ============================================================================
class FileProblem(TypedDict):
    type: str
    descr: str | int
    only_if_no_partner_server: bool
    better_aarecord_id: str


IpfsInfo = TypedDict("IpfsInfo", {"ipfs_cid": str, "from": str})  # must use procedural syntax since "from" is a keyword


# ============================================================================
# Classification value (can be str or tuple)
# ============================================================================
ClassificationValue = str | tuple[str, ...]


# ============================================================================
# AA IA File - Internet Archive file metadata
# ============================================================================
class AaIaFile(TypedDict, total=False):
    ia_id: str
    type: str
    extension: str
    filesize: int
    md5: str
    aacid: str
    data_folder: str
    metadata: dict[str, str | int]


# ============================================================================
# File Unified Data - the core metadata structure
# ============================================================================
class FileUnifiedData(TypedDict, total=False):
    cover_url_best: str
    cover_url_additional: list[str]
    extension_best: str
    extension_additional: list[str]
    filesize_best: int
    filesize_additional: list[int]
    title_best: str
    title_additional: list[str]
    author_best: str
    author_additional: list[str]
    publisher_best: str
    publisher_additional: list[str]
    edition_varia_best: str
    edition_varia_additional: list[str]
    year_best: str
    year_additional: list[str]
    comments_multiple: list[str]
    stripped_description_best: str
    stripped_description_additional: list[str]
    language_codes: list[str]
    most_likely_language_codes: list[str]
    added_date_unified: dict[str, str]
    added_date_best: str
    problems: list[FileProblem]
    content_type_best: str
    series_best: str
    original_filename_best: str
    original_filename_additional: list[str]
    ipfs_infos: list[IpfsInfo]
    identifiers_unified: dict[str, list[str]]
    classifications_unified: dict[str, list[ClassificationValue]]
    has_aa_downloads: int
    has_scidb: int
    has_torrent_paths: int
    has_aa_exclusive_downloads: int
    has_meaningful_problems: int
    language_codes_detected: list[str]
    ol_is_primary_linked: int


# ============================================================================
# Zlib3 Row - intermediate structure for zlib3 processing
# ============================================================================
class Zlib3RecordMetadata(TypedDict):
    zlibrary_id: str


class Zlib3RecordData(TypedDict):
    aacid: str
    metadata: Zlib3RecordMetadata


class Zlib3FileMetadata(TypedDict):
    md5: str
    filesize: int


class Zlib3FileData(TypedDict):
    aacid: str
    data_folder: str
    metadata: Zlib3FileMetadata


class Zlib3Row(TypedDict, total=False):
    requested_func: str
    requested_key: str
    requested_value: str | int
    primary_id: str
    record: Zlib3RecordData
    file: Zlib3FileData
    metadata: Any


# ============================================================================
# Base Book Dict - common fields for all book dicts
# ============================================================================
class BaseBookDict(TypedDict, total=False):
    """Base TypedDict for all book dicts"""

    md5: str
    requested_func: str
    requested_key: str
    requested_value: str | int
    canonical_record_url: str
    debug_url: str
    file_unified_data: FileUnifiedData
    aa_ia_file: AaIaFile | None
    ia_id: ReadOnly[str | None]


# ============================================================================
# Specific Book Dict types
# ============================================================================
class ZlibBookDict(BaseBookDict, total=False):
    zlibrary_id: int
    md5_reported: str
    date_added: str
    extension: str
    title: str
    author: str
    publisher: str
    series: str
    volume: str
    edition: str
    year: str
    filesize: int
    filesize_reported: int
    in_libgen: int
    pilimi_torrent: str


class AnnaBookInfoResponse(TypedDict):
    """Response object within annabookinfo"""

    ipfs_cid: str
    ipfs_cid_blake2b: str
    storage: str
    identifier: str | None
    deleted_comment: str


class AnnaBookInfo(TypedDict):
    """AnnaBookInfo structure for zlib3 books"""

    errors: list[str]
    response: AnnaBookInfoResponse


class AacZlib3BookDict(BaseBookDict, total=False):
    md5_reported: str
    filesize: int | None
    file_aacid: str | None
    file_data_folder: str | None
    record_aacid: str
    annabookinfo: AnnaBookInfo
    ipfs_cid: str
    ipfs_cid_blake2b: str
    storage: str
    isbns: list[str]
    zlibrary_id: int
    extension: str
    title: str
    author: str
    publisher: str
    series: str
    volume: str
    edition: str
    year: str
    filesize_reported: int
    description: str
    language: str
    date_added: str
    category_id: str
    raw_aac: list["Zlib3Row"]
    year: str


# ============================================================================
# IA Record types
# ============================================================================
class IaRecordJson(TypedDict):
    metadata: dict[str, str | list[str]]
    files: list[dict[str, str | int]]
    aa_shorter_files: list[dict[str, str | int]]


class AaIaDerived(TypedDict, total=False):
    printdisabled_only: bool
    has_file: bool
    original_filename: str
    cover_url: str
    title: str
    author: str
    publisher: str
    year: str
    description: str
    content_type: str
    language_codes: list[str]
    added_date: str
    all_dates: list[str]
    longest_date_field: str
    subjects: str


class IaRecordDict(BaseBookDict, total=False):
    ia_id: str
    aacid: str
    libgen_md5: str | None
    json: IaRecordJson
    aa_ia_derived: AaIaDerived
    aa_ia_file: AaIaFile | None
    hentai_id: str | None


# ============================================================================
# Open Library types
# ============================================================================
class OlJsonWorkRef(TypedDict):
    """Reference to an OL work in the JSON"""

    key: str


class OlJsonAuthorRef(TypedDict):
    """Reference to an OL author in the JSON"""

    key: str
    author: dict[str, str]


class OlJsonCreated(TypedDict):
    """Created timestamp in OL JSON"""

    type: str
    value: str


class OlJsonLink(TypedDict):
    url: str
    title: str


class OlJsonFull(TypedDict, total=False):
    """Full Open Library JSON structure"""

    works: list[OlJsonWorkRef]
    authors: list[OlJsonAuthorRef]
    subjects: list[str]
    source_records: list[str]
    created: str | OlJsonCreated
    title: str
    title_long: str
    title_prefix: str
    subtitle: str
    other_titles: list[str]
    work_titles: list[str]
    by_statement: str
    publishers: list[str]
    distributors: list[str]
    publish_places: list[str]
    publish_date: str
    isbn_13: list[str]
    isbn_10: list[str]
    covers: list[int]
    languages: list[dict[str, Any]]
    description: str | dict[str, str]
    series: list[str]
    edition: str
    key: str
    links: list[OlJsonLink]
    lc_classifications: list[Any]
    dewey_decimal_class: list[Any]
    dewey_number: list[Any]
    classifications: dict[str, list[Any]]
    lccn: list[str]
    oclc_numbers: list[str]
    ocaid: str
    identifiers: dict[str, list[str]]
    first_sentence: str | dict[str, str]
    table_of_contents: list[Any]
    location: list[str]


class OlEdition(TypedDict, total=False):
    key: str
    title: str
    authors: list[dict[str, str]]
    publishers: list[str]
    publish_date: str
    isbn_13: list[str]
    isbn_10: list[str]
    covers: list[int]
    languages: list[dict[str, str]]
    description: str | dict[str, str]
    subjects: list[str]
    series: list[str]
    json: OlJsonFull
    ol_key: str
    identifiers_unified: dict[str, list[str]]
    classifications_unified: dict[str, list[ClassificationValue]]


class OlWork(TypedDict, total=False):
    key: str
    title: str
    authors: list[dict[str, str]]
    covers: list[int]
    description: str | dict[str, str]
    subjects: list[str]
    json: OlJsonFull
    ol_key: str
    identifiers_unified: dict[str, list[str]]
    classifications_unified: dict[str, list[ClassificationValue]]


class OlBookDict(BaseBookDict, total=False):
    ol_edition: str
    edition: OlEdition
    work: OlWork | None
    authors: list[dict[str, Any]]
    aa_ol_derived: AaIaDerived


# ============================================================================
# Library Genesis types
# ============================================================================
class LgrsBookDict(BaseBookDict, total=False):
    id: int
    md5: str
    extension: str
    title: str
    author: str
    publisher: str
    year: str
    filesize: int
    locator: str
    commentary: str
    library: str
    issue: str
    descr: str
    toc: str
    language: str
    pages: str
    coverurl: str
    crc32: str
    edition: str
    generic: str
    ipfs_cid: str
    periodical: str
    series: str
    sha1: str
    sha256: str
    timeadded: str
    visible: str
    volume: str
    topic_descr: str
    # Additional fields for dynamic access via LGRS_TO_UNIFIED_*_MAPPING
    ddc: str
    lbc: str
    lcc: str
    udc: str
    doi: str
    googlebookid: str
    asin: str
    openlibraryid: str
    issn: str


class LgliEdition(TypedDict, total=False):
    issue_series_title: str
    issue_series_publisher: str
    issue_series_volume_number: str
    issue_series_volume_name: str
    issue_series_issn: str
    authors_normalized: str
    descriptions_mapped: "LgliDescriptionsMapped"
    add_descrs: list[dict]
    author: str
    classifications_unified: dict[str, list[ClassificationValue]]
    cover_exists: int
    cover_url_guess: str
    cover_url: str
    date_info_fields_json: str
    date_normalized: str
    day: str
    doi: str
    edition: str
    edition_type_full: str
    edition_varia_normalized: str
    e_id: int
    identifiers_unified: dict[str, list[str]]
    issue_first_page: str
    issue_last_page: str
    issue_number: str
    issue_other_fields_json: str
    issue_series_title_normalized: str
    issue_volume: str
    issue_year_number: str
    issue_closed: str
    issue_day_end: str
    issue_month_end: str
    issue_year_end: str
    issue_number_in_year: str
    issue_split: str
    issue_total_number: str
    language_codes: list[str]
    languageoriginal_codes: list[str]
    month: str
    publisher: str
    publisher_normalized: str
    series: dict
    series_name: str
    standard_info_fields_json: str
    stripped_description_normalized: str
    title: str
    type: str
    year: str
    editions_add_info: str
    commentary: str


# LgliDescriptionsMapped has complex nested structure with dynamic keys
# Most values are list[str], but meta fields (keys with ///) are dicts, and some are strings
# Using Any because pyrefly can't narrow union types properly based on key patterns
LgliDescriptionsMapped = dict[str, Any]


class LgliFileDict(BaseBookDict, total=False):
    f_id: int
    md5: str
    libgen_id: int
    libgen_topic: str
    fiction_id: int
    fiction_rus_id: int
    comics_id: int
    scimag_id: int
    standarts_id: int
    magz_id: int
    editions_all: list[LgliEdition]
    editions: list[LgliEdition]  # Alias for editions_all
    descriptions_mapped: LgliDescriptionsMapped
    scimag_archive_path: str
    scimag_archive_path_decoded: str
    scimag_url_guess: str
    cover_url_guess: str
    locator: str
    identifiers_unified: dict[str, list[str]]
    classifications_unified: dict[str, list[ClassificationValue]]
    add_descrs: list[dict]
    broken: int
    cover_exists: int
    extension: str
    generic: str
    time_added: str
    visible: str
    filesize: int


# ============================================================================
# ISBNdb types
# ============================================================================
class IsbndbBookJson(TypedDict):
    title: str
    title_long: str
    authors: list[str]
    publisher: str
    date_published: str
    language: str
    pages: int
    image: str
    synopsis: str
    subjects: list[str]
    edition: str
    overview: str


class IsbndbInnerDict(TypedDict, total=False):
    """Processed ISBNdb book data"""

    json: IsbndbBookJson
    language_codes: list[str]
    edition_varia_normalized: str
    title_normalized: str
    year_normalized: str
    stripped_description_normalized: str
    authors_normalized: str
    cover_url_guess: str
    isbn13: str
    source_isbn: str
    matchtype: str


class IsbndbDict(BaseBookDict, total=False):
    ean13: str
    isbn13: str
    isbn10: str
    added_date_unified: dict[str, str]
    isbndb_books: list[IsbndbBookJson]
    isbndb_inner: list[IsbndbInnerDict]


class MysqlIsbndbIsbns(TypedDict):
    isbn13: str
    isbn10: str
    json: Any


# ============================================================================
# SciHub types
# ============================================================================
class ScihubDoiDict(BaseBookDict):
    doi: str


# ============================================================================
# OCLC types
# ============================================================================
class AaOclcDerived(TypedDict, total=False):
    title: str
    author: str
    publisher: str
    year: str
    language_codes: list[str]
    languages_multiple: list[str]
    content_type: str
    edition_varia: str
    edition_multiple: list[str]
    isbn_multiple: list[str]
    issn_multiple: list[str]
    date_multiple: list[str]
    general_format_multiple: list[str]
    specific_format_multiple: list[str]
    place_multiple: list[str]
    library_ids_multiple: list[str]
    author_additional: list[str]
    description_multiple: list[str]
    doi_multiple: list[str]
    from_filenames_multiple: list[str]
    publisher_additional: list[str]
    rft_multiple: list[dict[str, list[str]] | dict[str, object]]
    series_multiple: list[str]
    title_additional: list[str]
    total_edition_count_from_search_holdings_summary_all_editions: int
    total_edition_count_search_editions_response_multiple: list[int]
    total_holding_count_from_search_holdings_all_editions_response: list[int]
    total_holding_count_from_search_holdings_summary_all_editions: int
    volume_multiple: list[str]
    year_multiple: list[str]


class OclcDict(BaseBookDict, total=False):
    oclc_id: str
    aa_oclc_derived: AaOclcDerived
    aac_records: list["AacRecord"]


class AacOclcLibraryBookDict(BaseBookDict, total=False):
    oclc_library: str
    aac_record: "AacRecord"


# ============================================================================
# Language detection response
# ============================================================================
class LangDetectResponse(TypedDict, total=False):
    lang: str
    score: float


# ============================================================================
# DuXiu types
# ============================================================================
# DuxiuRelatedFile uses Any for flexibility with mixed str/int/None values
DuxiuRelatedFile = dict[str, Any]


class DuxiuFileData(TypedDict, total=False):
    aacid: str
    data_folder: str
    metadata: dict[str, str | int]
    filesize: int
    extension: str


class AaDuxiuDerived(TypedDict, total=False):
    title: str
    title_additional: list[str]
    author: str
    author_additional: list[str]
    publisher: str
    publisher_additional: list[str]
    year: str
    year_multiple: list[str]
    language_codes: list[str]
    series: str
    description: str
    description_cumulative: list[str]
    comments_cumulative: list[str]
    source_multiple: list[str]
    isbn_multiple: list[str]
    content_type_multiple: list[str]
    cadal_ssno_multiple: list[str]
    duxiu_ssid: str
    cadal_ssno: str
    md5: str | None
    filesize: int
    aacid_multiple: list[str | None]
    added_date_unified: dict[str, str]
    cadal_book_collection_multiple: list[str]
    cadal_hj_collection_multiple: list[str]
    cadal_journal_collection_multiple: list[str]
    crc32_multiple: list[str | None]
    debug_language_codes: dict[str, LangDetectResponse]
    duxiu_ssid_multiple: list[str]
    dxid_multiple: list[str]
    ean13_multiple: list[str]
    filesize_additional: list[int]
    header_md5_multiple: list[str | None]
    ini_values_multiple: list[str]
    issn_multiple: list[str]
    md5_multiple: list[str | None]
    original_filename_multiple: list[str]
    pages_multiple: list[str]
    problems_infos: list[dict[str, str | int]]
    related_files: list[DuxiuRelatedFile]
    series_multiple: list[str]
    sha1_multiple: list[str | None]
    sha256_multiple: list[str | None]
    subcollection_multiple: list[str]


class DuxiuDict(BaseBookDict, total=False):
    duxiu_file: DuxiuFileData | None
    aa_duxiu_derived: AaDuxiuDerived
    aac_records: list["AacRecord"]
    duxiu_ssid: str
    cadal_ssno: str
    cadal_books_search_uuid: str
    filename_decoded_basename: str


# ============================================================================
# Upload types
# ============================================================================
class AaUploadDerived(TypedDict, total=False):
    title: str
    author: str
    publisher: str
    year: str
    language_codes: list[str]
    description: str
    description_cumulative: list[str]
    content_type: str
    extension: str
    filesize: int
    original_filename: str
    cover_url: str
    subcollection_multiple: list[str]
    comments_cumulative: list[str]
    original_filename_multiple: list[str]
    pages_best: str
    pages_multiple: list[str]
    potential_languages: list[str]
    producer_multiple: list[str]
    source_multiple: list[str]


class AacUploadBookDictRaw(TypedDict):
    md5: str
    records: list["AacRecord"]
    files: list["AacRecord"]


class AacUploadBookDict(BaseBookDict, total=False):
    md5: str
    aa_upload_derived: AaUploadDerived
    records: list["AacRecord"]
    files: list["AacRecord"]
    metadata_opf_upload_records: list["AacRecord"]


# ============================================================================
# Magzdb types
# ============================================================================
class AacMagzdbBookDict(BaseBookDict):
    id: str
    aac_record: "AacRecord"
    publication_aac_record: "AacRecord"


# ============================================================================
# Nexusstc types
# ============================================================================
class AaNexusstcDerived(TypedDict, total=False):
    title: str
    author: str
    publisher: str
    year: str
    language_codes: list[str]
    description: str
    doi: str
    content_type: str
    cid_only_links: list[str]


class AacNexusstcBookDict(BaseBookDict):
    id: str
    aa_nexusstc_derived: AaNexusstcDerived
    aac_record: "AacRecord"


# ============================================================================
# Simple AAC book dicts (just id + aac_record)
# ============================================================================
class AacEdsebkBookDict(BaseBookDict):
    edsebk_id: str
    aac_record: "AacRecord"


class AacCerlalcBookDict(BaseBookDict):
    cerlalc_id: str
    aac_record: "AacRecord"


class AacGbooksBookDict(BaseBookDict):
    gbooks_id: str
    aac_record: "AacRecord"


class AacGoodreadsBookDict(BaseBookDict):
    goodreads_id: str
    aac_record: "AacRecord"


class AacIsbngrpBookDict(BaseBookDict):
    isbngrp_id: str
    aac_record: "AacRecord"


class AacLibbyBookDict(BaseBookDict):
    libby_id: str
    aac_record: "AacRecord"


class AacRgbBookDict(BaseBookDict):
    rgb_id: str
    aac_record: "AacRecord"
    ol_book_dict: Any  # OlBookDict-like structure from marc_parse_into_file_unified_data


class AacTrantorBookDict(BaseBookDict):
    trantor_id: str
    aac_record: "AacRecord"


class AacAiritibooksBookDict(BaseBookDict):
    airitibooks_id: str
    aac_record: "AacRecord"


class AacBloomsburyBookDict(BaseBookDict):
    bloomsbury_id: str
    aac_record: "AacRecord"


class AacChineseArchitectureBookDict(BaseBookDict):
    chinese_architecture_id: str
    aac_record: "AacRecord"


class AacHentaiBookDict(BaseBookDict):
    hentai_id: str
    aac_record: "AacRecord"


class AacKulturpassBookDict(BaseBookDict):
    kulturpass_id: str
    aac_record: "AacRecord"


class AacHathiBookDict(BaseBookDict):
    hathi_id: str
    aac_record: "AacRecord"
    aac_file: "AacRecord | None"


class AacHuawenLibraryBookDict(BaseBookDict):
    huawen_library_id: str
    aac_record: "AacRecord"


class AacPtpressBookDict(BaseBookDict):
    ptpress_id: str
    aac_record: "AacRecord"


class AacSciencereadingBookDict(BaseBookDict):
    sciencereading_id: str
    aac_record: "AacRecord"


class AacShukuiBookDict(BaseBookDict):
    shukui_id: str
    aac_record: "AacRecord"


class AacSklibBookDict(BaseBookDict):
    sklib_id: str
    aac_record: "AacRecord"


class AacTwlibraryBookDict(BaseBookDict):
    twlibrary_id: str
    aac_record: "AacRecord"


class AacWanfangBookDict(BaseBookDict):
    wanfang_id: str
    aac_record: "AacRecord"


class AacZjjdBookDict(BaseBookDict):
    zjjd_id: str
    aac_record: "AacRecord"


class AacMotwBookDict(BaseBookDict):
    motw_id: str
    aac_record: "AacRecord"


class AacCzechOo42hcksBookDict(BaseBookDict):
    czech_oo42hcks_id: str
    aac_record: "AacRecord"


# ============================================================================
# AAC Record structures
# ============================================================================
class AacSerializedFile(TypedDict):
    """Serialized file within an AAC record"""

    filename: str
    data_base64: str
    aa_derived_deserialized_gbk: str


class AacIniValueEntry(TypedDict):
    """Entry in aa_derived_ini_values"""

    aacid: str
    filename: str
    key: str
    value: str


class AacDuxiuRecord(TypedDict, total=False):
    """Duxiu-specific record structure"""

    serialized_files: list[AacSerializedFile]
    aa_derived_ini_values: dict[str, list[AacIniValueEntry]]
    aa_derived_duxiu_ssid: str
    pdg_dir_name: str
    filename_decoded: str
    cadal_ssno: str
    duxiu_ssid: str
    md5: str
    full_filepath_raw_base64: str


class AacRecordMetadata(TypedDict, total=False):
    """Metadata within an AAC record"""

    record: AacDuxiuRecord
    ia_id: str
    metadata_json: dict[str, str | int | list[str]]
    nexus_id: str
    md5: str
    filesize: int
    from_filenames: list[str]
    zlibrary_id: int
    exiftool_output: dict[str, Any]  # Can have int/str/list values
    exiftool_failed: bool
    pdftoc_output2_stdout: str
    pikepdf_docinfo: dict[str, str]
    serialized_files: list[AacSerializedFile]
    sha1: str
    sha256: str
    total_pages: int
    type: str


class AacInnerRecord(TypedDict, total=False):
    """Inner AAC structure loaded from JSON"""

    aacid: str
    data_folder: str
    metadata: AacRecordMetadata


class AacRecord(TypedDict, total=False):
    """Generic AAC record structure"""

    aacid: str
    data_folder: str
    metadata: AacRecordMetadata
    byte_offset: int
    byte_length: int
    aac: AacInnerRecord
    primary_id: str
    generated_file_aacid: str
    generated_file_data_folder: str
    generated_file_metadata: AacRecordMetadata


# ============================================================================
# Source record types - union of all book dict types
# ============================================================================
BookDict = (
    ZlibBookDict
    | AacZlib3BookDict
    | IaRecordDict
    | OlBookDict
    | LgrsBookDict
    | LgliFileDict
    | IsbndbDict
    | ScihubDoiDict
    | OclcDict
    | AacOclcLibraryBookDict
    | DuxiuDict
    | AacUploadBookDict
    | AacMagzdbBookDict
    | AacNexusstcBookDict
    | AacEdsebkBookDict
    | AacCerlalcBookDict
    | AacGbooksBookDict
    | AacGoodreadsBookDict
    | AacIsbngrpBookDict
    | AacLibbyBookDict
    | AacRgbBookDict
    | AacTrantorBookDict
    | AacAiritibooksBookDict
    | AacBloomsburyBookDict
    | AacChineseArchitectureBookDict
    | AacHentaiBookDict
    | AacKulturpassBookDict
    | AacHathiBookDict
    | AacHuawenLibraryBookDict
    | AacPtpressBookDict
    | AacSciencereadingBookDict
    | AacShukuiBookDict
    | AacSklibBookDict
    | AacTwlibraryBookDict
    | AacWanfangBookDict
    | AacZjjdBookDict
    | AacMotwBookDict
    | AacCzechOo42hcksBookDict
)


# Discriminated union source record wrappers
class SourceRecordLgrsnf(TypedDict):
    source_type: Literal["lgrsnf_book"]
    source_record: LgrsBookDict
    source_why: str


class SourceRecordLgrsfic(TypedDict):
    source_type: Literal["lgrsfic_book"]
    source_record: LgrsBookDict
    source_why: str


class SourceRecordLgli(TypedDict):
    source_type: Literal["lgli_file"]
    source_record: LgliFileDict
    source_why: str


class SourceRecordZlib(TypedDict):
    source_type: Literal["zlib_book"]
    source_record: ZlibBookDict
    source_why: str


class SourceRecordAacZlib3(TypedDict):
    source_type: Literal["aac_zlib3_book"]
    source_record: AacZlib3BookDict
    source_why: str


class SourceRecordIa(TypedDict):
    source_type: Literal["ia_record"]
    source_record: IaRecordDict
    source_why: str


class SourceRecordIaMetaOnly(TypedDict):
    source_type: Literal["ia_records_meta_only"]
    source_record: IaRecordDict
    source_why: str


class SourceRecordIsbndb(TypedDict):
    source_type: Literal["isbndb"]
    source_record: IsbndbDict
    source_why: str


class SourceRecordOl(TypedDict):
    source_type: Literal["ol", "ol_book_dicts_primary_linked"]
    source_record: OlBookDict
    source_why: str


class SourceRecordScihubDoi(TypedDict):
    source_type: Literal["scihub_doi"]
    source_record: ScihubDoiDict
    source_why: str


class SourceRecordOclc(TypedDict):
    source_type: Literal["oclc"]
    source_record: OclcDict
    source_why: str


class SourceRecordDuxiu(TypedDict):
    source_type: Literal["duxiu", "duxius_nontransitive_meta_only"]
    source_record: DuxiuDict
    source_why: str


class SourceRecordAacUpload(TypedDict):
    source_type: Literal["aac_upload"]
    source_record: AacUploadBookDict
    source_why: str


class SourceRecordAacMagzdb(TypedDict):
    source_type: Literal["aac_magzdb"]
    source_record: AacMagzdbBookDict
    source_why: str


class SourceRecordAacNexusstc(TypedDict):
    source_type: Literal["aac_nexusstc"]
    source_record: AacNexusstcBookDict
    source_why: str


class SourceRecordAacEdsebk(TypedDict):
    source_type: Literal["aac_edsebk"]
    source_record: AacEdsebkBookDict
    source_why: str


class SourceRecordAacCerlalc(TypedDict):
    source_type: Literal["aac_cerlalc"]
    source_record: AacCerlalcBookDict
    source_why: str


class SourceRecordAacGbooks(TypedDict):
    source_type: Literal["aac_gbooks"]
    source_record: AacGbooksBookDict
    source_why: str


class SourceRecordAacGoodreads(TypedDict):
    source_type: Literal["aac_goodreads"]
    source_record: AacGoodreadsBookDict
    source_why: str


class SourceRecordAacIsbngrp(TypedDict):
    source_type: Literal["aac_isbngrp"]
    source_record: AacIsbngrpBookDict
    source_why: str


class SourceRecordAacLibby(TypedDict):
    source_type: Literal["aac_libby"]
    source_record: AacLibbyBookDict
    source_why: str


class SourceRecordAacRgb(TypedDict):
    source_type: Literal["aac_rgb"]
    source_record: AacRgbBookDict
    source_why: str


class SourceRecordAacTrantor(TypedDict):
    source_type: Literal["aac_trantor"]
    source_record: AacTrantorBookDict
    source_why: str


class SourceRecordAacAiritibooks(TypedDict):
    source_type: Literal["aac_airitibooks"]
    source_record: AacAiritibooksBookDict
    source_why: str


class SourceRecordAacBloomsbury(TypedDict):
    source_type: Literal["aac_bloomsbury"]
    source_record: AacBloomsburyBookDict
    source_why: str


class SourceRecordAacChineseArchitecture(TypedDict):
    source_type: Literal["aac_chinese_architecture"]
    source_record: AacChineseArchitectureBookDict
    source_why: str


class SourceRecordAacHentai(TypedDict):
    source_type: Literal["aac_hentai"]
    source_record: AacHentaiBookDict
    source_why: str


class SourceRecordAacKulturpass(TypedDict):
    source_type: Literal["aac_kulturpass"]
    source_record: AacKulturpassBookDict
    source_why: str


class SourceRecordAacHathi(TypedDict):
    source_type: Literal["aac_hathi"]
    source_record: AacHathiBookDict
    source_why: str


class SourceRecordAacHuawenLibrary(TypedDict):
    source_type: Literal["aac_huawen_library"]
    source_record: AacHuawenLibraryBookDict
    source_why: str


class SourceRecordAacPtpress(TypedDict):
    source_type: Literal["aac_ptpress"]
    source_record: AacPtpressBookDict
    source_why: str


class SourceRecordAacSciencereading(TypedDict):
    source_type: Literal["aac_sciencereading"]
    source_record: AacSciencereadingBookDict
    source_why: str


class SourceRecordAacShukui(TypedDict):
    source_type: Literal["aac_shukui"]
    source_record: AacShukuiBookDict
    source_why: str


class SourceRecordAacSklib(TypedDict):
    source_type: Literal["aac_sklib"]
    source_record: AacSklibBookDict
    source_why: str


class SourceRecordAacTwlibrary(TypedDict):
    source_type: Literal["aac_twlibrary"]
    source_record: AacTwlibraryBookDict
    source_why: str


class SourceRecordAacWanfang(TypedDict):
    source_type: Literal["aac_wanfang"]
    source_record: AacWanfangBookDict
    source_why: str


class SourceRecordAacZjjd(TypedDict):
    source_type: Literal["aac_zjjd"]
    source_record: AacZjjdBookDict
    source_why: str


class SourceRecordAacOclcLibrary(TypedDict):
    source_type: Literal["aac_oclc_library"]
    source_record: AacOclcLibraryBookDict
    source_why: str


class SourceRecordAacMotw(TypedDict):
    source_type: Literal["aac_motw"]
    source_record: AacMotwBookDict
    source_why: str


class SourceRecordAacCzechOo42hcks(TypedDict):
    source_type: Literal["aac_czech_oo42hcks"]
    source_record: AacCzechOo42hcksBookDict
    source_why: str


# Union of all source record wrappers (discriminated union)
SourceRecordWrapper = (
    SourceRecordLgrsnf
    | SourceRecordLgrsfic
    | SourceRecordLgli
    | SourceRecordZlib
    | SourceRecordAacZlib3
    | SourceRecordIa
    | SourceRecordIaMetaOnly
    | SourceRecordIsbndb
    | SourceRecordOl
    | SourceRecordScihubDoi
    | SourceRecordOclc
    | SourceRecordDuxiu
    | SourceRecordAacUpload
    | SourceRecordAacMagzdb
    | SourceRecordAacNexusstc
    | SourceRecordAacEdsebk
    | SourceRecordAacCerlalc
    | SourceRecordAacGbooks
    | SourceRecordAacGoodreads
    | SourceRecordAacIsbngrp
    | SourceRecordAacLibby
    | SourceRecordAacRgb
    | SourceRecordAacTrantor
    | SourceRecordAacAiritibooks
    | SourceRecordAacBloomsbury
    | SourceRecordAacChineseArchitecture
    | SourceRecordAacHentai
    | SourceRecordAacKulturpass
    | SourceRecordAacHathi
    | SourceRecordAacHuawenLibrary
    | SourceRecordAacPtpress
    | SourceRecordAacSciencereading
    | SourceRecordAacShukui
    | SourceRecordAacSklib
    | SourceRecordAacTwlibrary
    | SourceRecordAacWanfang
    | SourceRecordAacZjjd
    | SourceRecordAacOclcLibrary
    | SourceRecordAacMotw
    | SourceRecordAacCzechOo42hcks
)


# Simple source record wrapper for runtime construction (avoids pyrefly issues)
class SourceRecordWrapperSimple(TypedDict, total=False):
    """Simple source record wrapper for runtime construction"""

    source_type: str
    source_record: BaseBookDict
    source_why: str


# ============================================================================
# Search Only Fields - fields used for elasticsearch indexing
# ============================================================================
class SearchOnlyFields(TypedDict, total=False):
    search_filesize: int | None
    search_year: str
    search_extension: str
    search_content_type: str
    search_most_likely_language_code: list[str]
    search_isbn13: list[str]
    search_doi: list[str]
    search_title: str
    search_author: str
    search_publisher: str
    search_edition_varia: str
    search_original_filename: str
    search_added_date: str
    search_description_comments: str
    search_text: str
    search_access_types: list[str]
    search_record_sources: list[str]
    search_record_primary_source: str | None
    search_bulk_torrents: str
    search_score_base_rank: float


# ============================================================================
# Aarecord - the main record structure
# ============================================================================
class Aarecord(TypedDict, total=False):
    """Main record structure returned from get_aarecords_*"""

    id: str
    file_unified_data: FileUnifiedData
    source_records: list[Any]  # SourceRecordWrapper or runtime-constructed dicts
    indexes: list[str]
    search_only_fields: SearchOnlyFields
    # Debug field added when include_aarecord_mysql_debug=True
    aarecord_mysql_debug: dict[str, list[dict[str, str]] | dict[str, list[str]]]
    # Additional display fields added by add_additional_to_aarecord
    additional: "AarecordAdditional"
    additional_SLOW_DATA_IMPORTS_FOR_DUMPS: "AarecordAdditional"
    # Score from ES search (optional)
    _score: float


type TriStr = tuple[str, str, str]


class TopBox(TypedDict):
    meta_information: list[str]
    cover_missing_hue_deg: int
    cover_missing_pastel_color: str
    cover_url: str
    top_row: str
    new_bottom_row: str
    title: str
    publisher_and_edition: str
    author: str
    freeform_fields: list[tuple[str, str]]
    filepath_from_codes_parts: list[tuple[str, str]]


class TableRow(TypedDict):
    title: str
    author: str
    publisher_and_edition: str
    year: str
    languages: str
    extension: str
    sources: str
    filesize: str
    content_type: str
    id_name: str
    filename: str
    original_filename_additional: list[str]
    title_additional: list[str]
    author_additional: list[str]
    publisher_additional: list[str]
    edition_varia_additional: list[str]
    extension_additional: list[str]
    year_additional: list[str]


class ScidbInfo(TypedDict):
    priority: Literal[1, 2, 3]
    doi: str
    path_info: dict[str, int | str] | None
    scihub_link: str | None
    ipfs_url: str | None
    nexusstc_id: str | None


# ============================================================================
# Aarecord Additional - fields added by add_additional_to_aarecord
# ============================================================================
class TorrentPath(TypedDict):
    collection: str
    torrent_path: str
    file_level1: str
    file_level2: str


class AarecordAdditional(TypedDict, total=False):
    filename: str
    filename_short: str
    ipfs_urls: list[dict[str, str]]
    top_box: TopBox
    download_urls: list[TriStr]
    partner_url_paths: list[dict[str, str | int]]
    scidb_info: ScidbInfo | None
    fast_partner_urls: list[TriStr]
    slow_partner_urls: list[TriStr]
    has_aa_downloads: int
    has_aa_exclusive_downloads: int
    has_scidb: int
    ol_primary_linked_source_records: list[OlBookDict]
    ol_is_primary_linked: bool
    table_row: TableRow
    is_metadata: bool
    torrent_paths: list[TorrentPath]
    path: str
    most_likely_language_names: list[str]
    codes: list["KV"]
    original_filename_best: str
    original_filename_best_name_only: str
    original_filename_additional: list[str]
    filename_without_annas_archive: str


class KV(TypedDict):
    key: str
    value: str | tuple[str, ...]


class AarecordWithAdditional(Aarecord, total=False):
    """Aarecord with additional display fields"""

    additional: AarecordAdditional
    _score: float


class EsHit(TypedDict, total=False):
    """Single hit in ES search results"""

    _index: str
    _id: str
    _score: float
    _source: Aarecord


# Type alias for ES hit source (the _source field)
EsHitSource = Aarecord


class EsHits(TypedDict, total=False):
    """Hits container in ES search results"""

    total: "HitsTotalObj"
    max_score: float | None
    hits: list[EsHit]


class EsAggBucket(TypedDict):
    """Aggregation bucket"""

    key: str
    doc_count: int


class EsAggregation(TypedDict):
    """Aggregation result"""

    doc_count_error_upper_bound: int
    sum_other_doc_count: int
    buckets: list[EsAggBucket]


class EsSearchResponse(TypedDict, total=False):
    """Single ES search response"""

    took: int
    timed_out: bool
    _shards: dict[str, int]
    hits: EsHits
    aggregations: dict[str, EsAggregation]
    error: dict[str, str]


class EsMsearchResponse(TypedDict):
    """ES msearch response containing multiple responses"""

    responses: list[EsSearchResponse]


# ============================================================================
# Search filter values
# ============================================================================
FilterValues = dict[str, list[str]]


# ============================================================================
# ES Post Filter entry
# ============================================================================
class EsTermsFilter(TypedDict):
    """Terms filter for ES query"""

    terms: dict[str, list[str]]


class EsBoolMustNot(TypedDict):
    """Bool must_not filter"""

    must_not: EsTermsFilter


class EsBoolFilter(TypedDict):
    """Bool filter wrapper"""

    bool: EsBoolMustNot


PostFilterEntry = EsTermsFilter | EsBoolFilter


# ============================================================================
# Debug structures
# ============================================================================
class SourceRecordDebug(TypedDict):
    debug_url: str
    canonical_record_url: str
    source_why: str


class DebugById(TypedDict):
    source_records_debug: list[SourceRecordDebug]
    first_pass_debugs_url_by_identifiers_codes: dict[str, list[str]]
    first_pass_debugs_url_by_classifications_codes: dict[str, list[str]]
    content_type_provenance: list[str]


# ============================================================================
# Custom search sorting types
# ============================================================================
SortField = str | dict[str, str]
CustomSearchSorting = str | list[SortField]


# ============================================================================
# Inner source record - simplified version stored in aarecord
# ============================================================================
class InnerSourceRecordLgrs(TypedDict):
    requested_func: str
    requested_key: str
    requested_value: str | int | list[str]
    id: int
    md5: str


class InnerSourceRecordLgli(TypedDict):
    requested_func: str
    requested_key: str
    requested_value: str | int | list[str]
    f_id: int
    md5: str
    libgen_topic: str
    libgen_id: int
    fiction_id: int
    fiction_rus_id: int
    comics_id: int
    scimag_id: int
    standarts_id: int
    magz_id: int
    scimag_archive_path: str


class InnerSourceRecordZlib(TypedDict):
    requested_func: str
    requested_key: str
    requested_value: str | int | list[str]
    zlibrary_id: int
    md5: str | None
    md5_reported: str | None
    filesize: int
    filesize_reported: int
    in_libgen: int
    pilimi_torrent: str


class InnerSourceRecordAacZlib3(TypedDict):
    requested_func: str
    requested_key: str
    requested_value: str | int | list[str]
    zlibrary_id: int
    md5: str | None
    filesize: int | None
    file_aacid: str | None
    file_data_folder: str | None


class InnerSourceRecordIa(TypedDict):
    requested_func: str
    requested_key: str
    requested_value: str | int | list[str]
    ia_id: str
    aacid: str


# Union of all inner source record types
InnerSourceRecord = InnerSourceRecordLgrs | InnerSourceRecordLgli | InnerSourceRecordZlib | InnerSourceRecordAacZlib3 | InnerSourceRecordIa


# ============================================================================
# Search result types
# ============================================================================
class SearchAggregationBucket(TypedDict):
    """Individual bucket in search aggregations"""

    key: str
    label: str
    doc_count: int
    selected: bool
    antiselected: bool


class SearchAggregations(TypedDict, total=False):
    """Aggregations returned from search"""

    search_most_likely_language_code: list[SearchAggregationBucket]
    search_content_type: list[SearchAggregationBucket]
    search_extension: list[SearchAggregationBucket]
    search_access_types: list[SearchAggregationBucket]
    search_record_sources: list[SearchAggregationBucket]


class EsStatsEntry(TypedDict, total=False):
    """Entry in es_stats list"""

    name: str
    took: int | float | None
    timed_out: bool | None
    searches: list[Any] | None


class HitsTotalObj(TypedDict):
    """Elasticsearch hits total object"""

    value: int
    relation: str


SpecificSearchField = tuple[str, str]
SpecificSearchFieldsMapping = dict[str, str]


class SearchDict(TypedDict, total=False):
    """Return type for the search() function"""

    search_aarecords: list["AarecordWithAdditional"]
    additional_search_aarecords: list["AarecordWithAdditional"]
    max_search_aarecords_reached: bool
    max_additional_search_aarecords_reached: bool
    aggregations: SearchAggregations
    search_index_short: str
    es_stats_json: list[EsStatsEntry]
    had_primary_es_timeout: bool
    had_es_timeout: bool
    had_fatal_es_timeout: bool
    pagination_base_url: str
    primary_hits_total_obj: HitsTotalObj
    max_display_results: int
    search_desc: bool
    specific_search_fields: list[SpecificSearchField]
    specific_search_fields_mapping: SpecificSearchFieldsMapping
    display_value: str
    page_value: int
    pagination_pages_with_dots_large: list[int | str]
    pagination_pages_with_dots_small: list[int | str]
    primary_hits_pages: int
    sort_value: str
