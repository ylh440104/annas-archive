from flask import url_for
import re


def test_home_page(client):
    """Home page should respond with a success 200."""
    response = client.get(url_for("page.home_page"))

    assert response.status_code == 200


def test_random_file_page_redirects_to_a_record(client):
    """/random_file should redirect to an /md5/<md5> page."""
    response = client.get(url_for("page.random_file_page"))

    assert response.status_code == 302
    assert re.fullmatch(r"/md5/[0-9a-f]{32}", response.headers["Location"])


def test_random_file_page_is_not_cached(client):
    """Every visit must pick a new record, so the redirect must not be cached."""
    response = client.get(url_for("page.random_file_page"))

    assert "no-cache" in response.headers["Cache-Control"]


def test_random_file_page_varies_between_requests(client):
    """Repeated visits should not all land on the same record."""
    locations = {client.get(url_for("page.random_file_page")).headers["Location"] for _ in range(30)}

    assert len(locations) > 1
