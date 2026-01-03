import re

from playwright.sync_api import Page, expect


def test_blog_has_title(page: Page):
    page.goto("http://localtest.me:8000/blog/")

    # Expect a title "to contain" a substring.
    expect(page).to_have_title(re.compile(r"Anna’s Blog"))


def test_blog_language_switcher(page: Page):
    page.goto("http://localtest.me:8000/blog/")

    # should not have any cookies to start out
    cookies = page.context.cookies("http://localtest.me")
    assert all(cookie["name"] != "selected_lang" for cookie in cookies)

    # Find the language selector
    lang_selector = page.locator("select[onchange='window.handleChangeLang(event)']")
    expect(lang_selector).to_be_visible()

    # Select a different language, e.g., Spanish ('es')
    lang_selector.select_option("es")

    # Expect the URL to change to the Spanish subdomain
    expect(page).to_have_url("http://es.localtest.me:8000/blog/")

    # Optionally, check that some text on the page is in Spanish
    expect(page).to_have_title(re.compile(r"Anna’s Blog"))

    # Check that the language cookie is set correctly
    cookies = page.context.cookies("http://localtest.me")
    lang_cookie = next((cookie for cookie in cookies if cookie["name"] == "selected_lang"), None)
    assert lang_cookie["domain"] == ".localtest.me"
    assert lang_cookie["value"] == "es"


def test_blog_language_switcher_with_cookie(page: Page):
    # Set the language cookie to Spanish before navigating
    page.context.add_cookies([{"name": "selected_lang", "value": "es", "domain": ".localtest.me", "path": "/"}])

    # Load the homepage
    page.goto("http://localtest.me:8000/blog/")

    # The homepage should redirect to the Spanish subdomain because of the cookie
    expect(page).to_have_url("http://es.localtest.me:8000/blog/")
