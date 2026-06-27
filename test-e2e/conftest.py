from typing import Generator
import pytest
from playwright.sync_api import Page, expect


@pytest.fixture()
def secret_key(page: Page) -> Generator[str, None, None]:
    page.goto("http://localtest.me:8000/account")
    expect(page.get_by_role("heading", name="Log in / Register", exact=True)).to_be_visible()
    page.get_by_role("button", name="Register new account", exact=True).click()
    page.get_by_text("Your secret key is").wait_for()
    secret_key = page.get_by_test_id("secret-key").text_content()
    yield secret_key


@pytest.fixture()
def authenticated_page(secret_key: str, page: Page) -> Generator[Page, None, None]:
    page.goto("http://localtest.me:8000/account")
    page.get_by_role("textbox", name="Secret key").fill(secret_key)
    page.get_by_role("button", name="Log in").click()
    expect(page.get_by_text("Membership: None")).to_be_visible()
    page.goto("http://localtest.me:8000/")
    yield page


@pytest.fixture()
def member_page(page: Page) -> Generator[Page, None, None]:
    page.goto("http://localtest.me:8000/account")
    page.get_by_role("textbox", name="Secret key").fill("ANNATSTVtjuWksccSxir9LSXCenjR")
    page.get_by_role("button", name="Log in").click()
    expect(page.get_by_text("Membership: Amazing Archivist")).to_be_visible()
    page.goto("http://localtest.me:8000/")
    yield page
