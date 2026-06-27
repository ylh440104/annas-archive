from playwright.sync_api import Page


def test_zlib3_with_only_missing_1(member_page: Page):
    member_page.goto("http://localtest.me:8000/db/source_record/get_aac_zlib3_book_dicts/zlibrary_id/16619116.json")
    assert '"{\\"error\\":\\"Record not found\\"}"' in member_page.content()
