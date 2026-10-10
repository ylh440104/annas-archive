import datetime
import time
import urllib.parse
import jwt
import shortuuid
import orjson
import babel
import functools
import pymysql
import collections
import random

from flask import Blueprint, request, g, render_template, make_response, redirect
from sqlalchemy import text
from sqlalchemy.orm import Session
from flask_babel import gettext, force_locale, get_locale

from allthethings.extensions import mariapersist_engine
from allthethings.page.views import get_aarecords_elasticsearch
from config.settings import SECRET_KEY

import allthethings.utils


account = Blueprint("account", __name__, template_folder="templates")


@account.get("/account")
@account.get("/account/")
@allthethings.utils.no_cache()
def account_index_page():
    with Session(mariapersist_engine) as mariapersist_session:
        cursor = allthethings.utils.get_cursor_ping(mariapersist_session)

        account = allthethings.utils.get_active_account_from_cookies(cursor, request.cookies)
        if account is None:
            return render_template(
                "account/index.html",
                header_active="account",
                membership_tier_names=allthethings.utils.membership_tier_names(get_locale()),
            )
        account_id = account["account_id"]

        cursor.execute(
            "SELECT mariapersist_memberships.membership_tier, mariapersist_memberships.membership_expiration, mariapersist_memberships.membership_start, mariapersist_memberships.bonus_downloads, (mariapersist_memberships.membership_expiration >= CURDATE() AND (mariapersist_memberships.membership_start <= CURDATE() OR mariapersist_memberships.membership_start IS NULL)) AS active, moved_to_memberships.account_id AS moved_to_account_id, moved_from_memberships.account_id AS moved_from_account_id FROM mariapersist_memberships LEFT JOIN mariapersist_memberships moved_to_memberships ON (moved_to_memberships.moved_from_membership_id = mariapersist_memberships.membership_id) LEFT JOIN mariapersist_memberships moved_from_memberships ON (moved_from_memberships.membership_id = mariapersist_memberships.moved_from_membership_id) WHERE mariapersist_memberships.account_id = %(account_id)s",
            {"account_id": account_id},
        )
        memberships = cursor.fetchall()

        membership_tier_names = allthethings.utils.membership_tier_names(get_locale())
        membership_dicts = []
        for membership in memberships:
            membership_tier_str = str(membership["membership_tier"])
            membership_name = membership_tier_names[membership_tier_str] + f" ({allthethings.utils.MEMBERSHIP_DOWNLOADS_PER_DAY[membership_tier_str]})"
            if membership["bonus_downloads"] > 0:
                membership_name += gettext("common.donation.membership_bonus_parens", num=membership["bonus_downloads"])

            membership_dicts.append(
                {
                    **membership,
                    "membership_name": membership_name,
                }
            )

        return render_template(
            "account/index.html",
            header_active="account",
            account_dict=dict(account),
            account_fast_download_info=allthethings.utils.get_account_fast_download_info(mariapersist_session, account_id),
            memberships=membership_dicts,
        )


@account.get("/account/secret_key")
@account.get("/account/secret_key/")
@allthethings.utils.no_cache()
def account_secret_key_page():
    with Session(mariapersist_engine) as mariapersist_session:
        cursor = allthethings.utils.get_cursor_ping(mariapersist_session)
        account = allthethings.utils.get_active_account_from_cookies(cursor, request.cookies)
        if account is None:
            return ""

        return allthethings.utils.secret_key_from_account_id(account["account_id"])


DOWNLOADED_PAGE_SIZE = 100


@account.get("/account/downloaded")
@account.get("/account/downloaded/")
@allthethings.utils.no_cache()
def account_downloaded_page():
    with Session(mariapersist_engine) as mariapersist_session:
        cursor = allthethings.utils.get_cursor_ping(mariapersist_session)

        account_id = allthethings.utils.get_active_account_id_from_cookies(cursor, request.cookies)
        if account_id is None:
            return redirect("/account/", code=302)

        page_value = 1
        try:
            page_value = int(request.args.get("page", "").strip())
        except Exception:
            pass
        page_value = max(1, page_value)

        cursor.execute("SELECT * FROM mariapersist_downloads WHERE account_id = %(account_id)s ORDER BY timestamp DESC LIMIT 5000", {"account_id": account_id})
        downloads = list(cursor.fetchall())

        cursor.execute("SELECT * FROM mariapersist_fast_download_access WHERE account_id = %(account_id)s ORDER BY timestamp DESC LIMIT 5000", {"account_id": account_id})
        fast_downloads = list(cursor.fetchall())

        # TODO: This merging is not great, because the lists will get out of sync, so you get a gap toward the end.
        # Better to do the merging at the SQL level, and also move the pagination there. When doing that, make sure performance stays good!
        fast_downloads_ids_only = set([(download["timestamp"], f"md5:{download['md5'].hex()}") for download in fast_downloads])
        merged_downloads = sorted(set([(download["timestamp"], f"md5:{download['md5'].hex()}") for download in (downloads + fast_downloads)]), reverse=True)

        total_pages = max(1, 1 + (max(0, len(merged_downloads) - 1) // DOWNLOADED_PAGE_SIZE))
        page_value = min(page_value, total_pages)
        page_downloads = merged_downloads[(page_value - 1) * DOWNLOADED_PAGE_SIZE : page_value * DOWNLOADED_PAGE_SIZE]

        aarecords_downloaded_by_id = {}
        if len(page_downloads) > 0:
            aarecords_downloaded_by_id = {record["id"]: record for record in get_aarecords_elasticsearch(list(set([row[1] for row in page_downloads])))}
        aarecords_downloaded = [
            {**aarecords_downloaded_by_id.get(row[1]), "extra_download_timestamp": row[0], "extra_was_fast_download": (row in fast_downloads_ids_only)}
            for row in page_downloads
            if row[1] in aarecords_downloaded_by_id
        ]
        cutoff_18h = datetime.datetime.utcnow() - datetime.timedelta(hours=18)
        aarecords_downloaded_last_18h = [row for row in aarecords_downloaded if row["extra_download_timestamp"] >= cutoff_18h]
        aarecords_downloaded_later = [row for row in aarecords_downloaded if row["extra_download_timestamp"] < cutoff_18h]

        return render_template(
            "account/downloaded.html",
            header_active="account/downloaded",
            aarecords_downloaded_last_18h=aarecords_downloaded_last_18h,
            aarecords_downloaded_later=aarecords_downloaded_later,
            page_value=page_value,
            pagination_base_url=request.path + "?" + urllib.parse.urlencode([(k, v) for k, values in request.args.lists() for v in values if k != "page"] + [("page", "")]),
            pagination_pages_with_dots_large=allthethings.utils.build_pagination_pages_with_dots(total_pages, page_value, True),
            pagination_pages_with_dots_small=allthethings.utils.build_pagination_pages_with_dots(total_pages, page_value, False),
        )


@account.post("/account")
@account.post("/account/")
@allthethings.utils.no_cache()
def account_index_post_page():
    account_id = allthethings.utils.account_id_from_secret_key(request.form["key"].strip())
    if account_id is None:
        return render_template(
            "account/index.html",
            invalid_key=True,
            header_active="account",
            membership_tier_names=allthethings.utils.membership_tier_names(get_locale()),
        )

    with Session(mariapersist_engine) as mariapersist_session:
        cursor = allthethings.utils.get_cursor_ping(mariapersist_session)
        account = allthethings.utils.get_active_account_by_id(cursor, account_id)
        if account is None:
            return render_template(
                "account/index.html",
                invalid_key=True,
                header_active="account",
                membership_tier_names=allthethings.utils.membership_tier_names(get_locale()),
            )

        cursor.execute(
            "INSERT IGNORE INTO mariapersist_account_logins (account_id, ip) VALUES (%(account_id)s, %(ip)s)",
            {"account_id": account_id, "ip": allthethings.utils.canonical_ip_bytes(request.remote_addr)},
        )
        mariapersist_session.commit()

        account_token_expires = datetime.datetime.now(tz=datetime.timezone.utc) + datetime.timedelta(days=90)
        account_token = jwt.encode(payload={"a": account_id, "iat": datetime.datetime.now(tz=datetime.timezone.utc), "exp": account_token_expires}, key=SECRET_KEY, algorithm="HS256")
        resp = make_response(redirect("/account/", code=302))
        resp.set_cookie(
            key=allthethings.utils.ACCOUNT_COOKIE_NAME,
            value=allthethings.utils.strip_jwt_prefix(account_token),
            expires=account_token_expires,
            httponly=True,
            secure=g.secure_domain,
            domain=g.base_domain,
            samesite="Lax",
        )
        return resp


@account.post("/account/register")
@account.post("/account/register/")
@allthethings.utils.no_cache()
def account_register_page():
    with Session(mariapersist_engine) as mariapersist_session:
        account_id = None
        for _ in range(5):
            insert_data = {"account_id": shortuuid.random(length=7)}
            try:
                mariapersist_session.connection().execute(text("INSERT INTO mariapersist_accounts (account_id, display_name) VALUES (:account_id, :account_id)").bindparams(**insert_data))
                mariapersist_session.commit()
                account_id = insert_data["account_id"]
                break
            except Exception as err:
                print("Account creation error", err)
                pass
        if account_id is None:
            raise Exception("Failed to create account after multiple attempts")

        return render_template(
            "account/index.html",
            header_active="account",
            membership_tier_names=allthethings.utils.membership_tier_names(get_locale()),
            secret_key_to_show=allthethings.utils.secret_key_from_account_id(account_id),
        )


@account.get("/account/request")
@account.get("/account/request/")
@allthethings.utils.no_cache()
def request_page():
    return redirect("/faq#request", code=301)


@account.get("/account/upload")
@account.get("/account/upload/")
@allthethings.utils.no_cache()
def upload_page():
    return redirect("/faq#upload", code=301)


@account.get("/list/<string:list_id>")
@account.get("/list/<string:list_id>/")
@allthethings.utils.no_cache()
def list_page(list_id):
    with Session(mariapersist_engine) as mariapersist_session:
        cursor = allthethings.utils.get_cursor_ping(mariapersist_session)

        current_account_id = allthethings.utils.get_active_account_id_from_cookies(cursor, request.cookies)

        cursor.execute("SELECT * FROM mariapersist_lists WHERE list_id = %(list_id)s LIMIT 1", {"list_id": list_id})
        list_record = cursor.fetchone()
        if list_record is None:
            return "List not found", 404
        account = allthethings.utils.get_active_or_inactive_account_by_id(cursor, list_record["account_id"])
        if account is None:
            return "List not found", 404

        cursor.execute("SELECT * FROM mariapersist_list_entries WHERE list_id = %(list_id)s ORDER BY updated DESC LIMIT 10000", {"list_id": list_id})
        list_entries = cursor.fetchall()

        aarecords = []
        if len(list_entries) > 0:
            aarecords = get_aarecords_elasticsearch([entry["resource"] for entry in list_entries if entry["resource"].startswith("md5:")])

        return render_template(
            "account/list.html",
            header_active="account",
            list_record_dict={
                **list_record,
                "created_delta": list_record["created"] - datetime.datetime.now(),
            },
            aarecords=aarecords,
            account_dict=dict(account),
            current_account_id=current_account_id,
        )


@account.get("/profile/<string:account_id>")
@account.get("/profile/<string:account_id>/")
@allthethings.utils.no_cache()
def profile_page(account_id):
    with Session(mariapersist_engine) as mariapersist_session:
        cursor = allthethings.utils.get_cursor_ping(mariapersist_session)
        account = allthethings.utils.get_active_account_by_id(cursor, account_id)
        if account is None:
            return render_template("account/profile.html", header_active="account"), 404

        current_account_id = allthethings.utils.get_active_account_id_from_cookies(cursor, request.cookies)

        cursor.execute("SELECT * FROM mariapersist_lists WHERE account_id = %(account_id)s ORDER BY updated DESC LIMIT 10000", {"account_id": account_id})
        lists = cursor.fetchall()

        return render_template(
            "account/profile.html",
            header_active="account/profile" if account_id == current_account_id else "account",
            account_dict={
                **account,
                "created_delta": account["created"] - datetime.datetime.now(),
            },
            list_dicts=list(map(dict, lists)),
            current_account_id=current_account_id,
        )


@account.get("/account/profile")
@account.get("/account/profile/")
@allthethings.utils.no_cache()
def account_profile_page():
    with Session(mariapersist_engine) as mariapersist_session:
        cursor = allthethings.utils.get_cursor_ping(mariapersist_session)
        account_id = allthethings.utils.get_active_account_id_from_cookies(cursor, request.cookies)
        if account_id is None:
            return allthethings.utils.sign_in_first_message(), 403
        return redirect(f"/profile/{account_id}", code=302)


@account.get("/donate")
@account.get("/donate/")
@allthethings.utils.no_cache()
def donate_page():
    with Session(mariapersist_engine) as mariapersist_session:
        cursor = allthethings.utils.get_cursor_ping(mariapersist_session)
        account_id = allthethings.utils.get_active_account_id_from_cookies(cursor, request.cookies)
        has_made_donations = False
        existing_unpaid_receipt_id = None
        if account_id is not None:
            cursor.execute("SELECT receipt_id FROM mariapersist_donations WHERE account_id = %(account_id)s AND (processing_status = 0 OR processing_status = 4) LIMIT 1", {"account_id": account_id})
            existing_unpaid_receipt_id = allthethings.utils.fetch_one_field(cursor)

            cursor.execute("SELECT receipt_id FROM mariapersist_donations WHERE account_id = %(account_id)s LIMIT 1", {"account_id": account_id})
            previous_receipt_id = allthethings.utils.fetch_one_field(cursor)

            if (existing_unpaid_receipt_id is not None) or (previous_receipt_id is not None):
                has_made_donations = True

        # ref_account_id = allthethings.utils.get_referral_account_id(mariapersist_session, request.cookies.get('ref_id'), account_id)
        # ref_account_dict = None
        # if ref_account_id is not None:
        #     ref_account_dict = dict(mariapersist_session.connection().execute(select(MariapersistAccounts).where(MariapersistAccounts.account_id == ref_account_id).limit(1)).first())

        return render_template(
            "account/donate.html",
            header_active="donate",
            has_made_donations=has_made_donations,
            existing_unpaid_receipt_id=existing_unpaid_receipt_id,
            membership_costs_data=allthethings.utils.membership_costs_data(get_locale()),
            membership_tier_names=allthethings.utils.membership_tier_names(get_locale()),
            MEMBERSHIP_TIER_COSTS=allthethings.utils.MEMBERSHIP_TIER_COSTS,
            MEMBERSHIP_METHOD_DISCOUNTS=allthethings.utils.MEMBERSHIP_METHOD_DISCOUNTS,
            MEMBERSHIP_DURATION_DISCOUNTS=allthethings.utils.MEMBERSHIP_DURATION_DISCOUNTS,
            MEMBERSHIP_DOWNLOADS_PER_DAY=allthethings.utils.MEMBERSHIP_DOWNLOADS_PER_DAY,
            MEMBERSHIP_METHOD_MINIMUM_CENTS_USD=allthethings.utils.MEMBERSHIP_METHOD_MINIMUM_CENTS_USD,
            MEMBERSHIP_METHOD_MAXIMUM_CENTS_NATIVE=allthethings.utils.MEMBERSHIP_METHOD_MAXIMUM_CENTS_NATIVE,
            MEMBERSHIP_MAX_BONUS_DOWNLOADS=allthethings.utils.MEMBERSHIP_MAX_BONUS_DOWNLOADS,
            days_parity=(datetime.datetime.utcnow() - datetime.datetime(1970, 1, 1)).days,
            # ref_account_dict=ref_account_dict,
        )


@account.get("/donation_faq")
@account.get("/donation_faq/")
@allthethings.utils.no_cache()
def donation_faq_page():
    return redirect("/faq#donate", code=301)


@functools.cache
def get_order_processing_status_labels(locale):
    with force_locale(locale):
        return {
            0: gettext("common.donation.order_processing_status_labels.0"),
            1: gettext("common.donation.order_processing_status_labels.1"),
            2: gettext("common.donation.order_processing_status_labels.2"),
            3: gettext("common.donation.order_processing_status_labels.3"),
            4: gettext("common.donation.order_processing_status_labels.4"),
            5: gettext("common.donation.order_processing_status_labels.5"),
            6: gettext("common.donation.order_processing_status_labels.1"),  # Same as 1
        }


def make_donation_dict(donation):
    donation_json = orjson.loads(donation["json"])
    monthly_amount_usd = babel.numbers.format_currency(donation_json["monthly_cents"] / 100.0, "USD", locale=get_locale())
    if monthly_amount_usd.startswith("$") and "US" not in monthly_amount_usd:
        monthly_amount_usd = "US" + monthly_amount_usd
    return {
        **donation,
        "json": donation_json,
        "total_amount_usd": babel.numbers.format_currency(donation["cost_cents_usd"] / 100.0, "USD", locale=get_locale()),
        "monthly_amount_usd": monthly_amount_usd,
        "receipt_id": allthethings.utils.donation_id_to_receipt_id(donation["donation_id"]),
        "formatted_native_currency": allthethings.utils.membership_format_native_currency(
            get_locale(), donation["native_currency_code"], donation["cost_cents_native_currency"], donation["cost_cents_usd"]
        ),
    }


@account.get("/account/donations/<string:donation_or_receipt_id>")
@account.get("/account/donations/<string:donation_or_receipt_id>/")
@allthethings.utils.no_cache()
def donation_page(donation_or_receipt_id):
    with Session(mariapersist_engine) as mariapersist_session:
        cursor = allthethings.utils.get_cursor_ping(mariapersist_session)

        account_id = allthethings.utils.get_active_account_id_from_cookies(cursor, request.cookies)
        if account_id is None:
            return allthethings.utils.sign_in_first_message(), 403

        donation_confirming = False
        donation_time_left = datetime.timedelta()
        donation_time_left_not_much = False
        donation_time_expired = False
        donation_pay_amount = ""
        donation_amazon_domain_replace = None
        donation_amazon_form = None

        cursor.execute(
            "SELECT * FROM mariapersist_donations WHERE account_id = %(account_id)s AND (donation_id = %(donation_or_receipt_id)s OR receipt_id = %(donation_or_receipt_id)s) LIMIT 1",
            {"account_id": account_id, "donation_or_receipt_id": donation_or_receipt_id},
        )
        donation = cursor.fetchone()

        # donation = mariapersist_session.connection().execute(select(MariapersistDonations).where((MariapersistDonations.account_id == account_id) & (MariapersistDonations.donation_id == donation_id)).limit(1)).first()
        if donation is None:
            return allthethings.utils.sign_in_first_message(), 403

        donation_json = orjson.loads(donation["json"])

        if donation_json["method"] in ["payment2", "payment2paypal", "payment2cashapp", "payment2revolut", "payment2cc"] and donation["processing_status"] == 0:
            donation_time_left = donation["created"] - datetime.datetime.now() + datetime.timedelta(days=1)
            if donation_time_left < datetime.timedelta(hours=2):
                donation_time_left_not_much = True
            if donation_time_left < datetime.timedelta():
                donation_time_expired = True

            if donation_json["method"] in ["payment2revolut"]:
                # Revolut subtracts fees from the final amount instead of from the source balance.
                pay_amount_raw = round(donation_json["payment2_request"]["pay_amount"] * 1.12, 8)
            else:
                pay_amount_raw = donation_json["payment2_request"]["pay_amount"]

            if donation_json["payment2_request"]["pay_amount"] * 100 == int(donation_json["payment2_request"]["pay_amount"] * 100):
                donation_pay_amount = f"{pay_amount_raw:.2f}"
            else:
                donation_pay_amount = f"{pay_amount_raw}"

            mariapersist_session.connection().connection.ping(reconnect=True)
            cursor = mariapersist_session.connection().connection.cursor(pymysql.cursors.DictCursor)
            payment2_status, payment2_request_success, _payment2_confirmed = allthethings.utils.payment2_check(lambda: cursor, str(donation_json["payment2_request"]["payment_id"]))
            if not payment2_request_success:
                # TODO:TRANSLATE (and change dyn.buy_membership.error.unknown to this text too)
                return "An unexpected error occurred with the donation, please try again in a few minutes. If this keeps happening, please email us.", 500
            if payment2_status["payment_status"] == "confirming":
                donation_confirming = True

        if (
            donation_json["method"]
            in ["payment1b_alipay", "payment1b_alipay_cc", "payment1b_wechat", "payment1c_alipay", "payment1c_alipay_cc", "payment1c_wechat", "payment3a", "payment3a_cc", "payment3b"]
            and donation["processing_status"] == 0
        ):
            donation_time_left = donation["created"] - datetime.datetime.now() + datetime.timedelta(minutes=6)
            if donation_time_left < datetime.timedelta(minutes=2):
                donation_time_left_not_much = True
            if donation_time_left < datetime.timedelta():
                donation_time_expired = True

        if donation_json["method"] in ["payment3a", "payment3a_cc", "payment3b"] and donation["processing_status"] == 0:
            mariapersist_session.connection().connection.ping(reconnect=True)
            cursor = mariapersist_session.connection().connection.cursor(pymysql.cursors.DictCursor)
            payment3_status, payment3_request_success = allthethings.utils.payment3_check(cursor, donation["donation_id"])
            if not payment3_request_success:
                raise Exception("Not payment3_request_success in donation_page")
            if str(payment3_status["data"]["status"]) == "-2":
                donation_time_expired = True

        #        if donation_json["method"] in ["hoodpay"] and donation["processing_status"] == 0:
        #            donation_time_left = donation["created"] - datetime.datetime.now() + datetime.timedelta(minutes=30)
        #            if donation_time_left < datetime.timedelta(minutes=10):
        #                donation_time_left_not_much = True
        #            if donation_time_left < datetime.timedelta():
        #                donation_time_expired = True
        #
        #            mariapersist_session.connection().connection.ping(reconnect=True)
        #            cursor = mariapersist_session.connection().connection.cursor(pymysql.cursors.DictCursor)
        #
        #            hoodpay_status, hoodpay_request_success = allthethings.utils.hoodpay_check(cursor, donation_json["hoodpay_request"]["data"]["id"], str(donation["donation_id"]))
        #            if not hoodpay_request_success:
        #                raise Exception("Not hoodpay_request_success in donation_page")
        #            if hoodpay_status["status"] in ["PENDING", "PROCESSING"]:
        #                donation_confirming = True

        if donation_json["method"] in ["amazon", "amazon_co_uk", "amazon_fr", "amazon_it", "amazon_ca", "amazon_de", "amazon_es", "amazon_au", "amazon_jp"]:
            donation_amazon_domain_replace = {
                "amazon": ".com",
                "amazon_co_uk": ".co.uk",
                "amazon_fr": ".fr",
                "amazon_it": ".it",
                "amazon_ca": ".ca",
                "amazon_de": ".de",
                "amazon_es": ".es",
                "amazon_au": ".com.au",  # WARNING! Make sure to fix up '.au.au' resulting from this.
                "amazon_jp": ".co.jp",
            }[donation_json["method"]]
            donation_amazon_form = {
                "amazon": "https://www.amazon.com/gp/product/B07PCMWTSG",
                "amazon_co_uk": "https://www.amazon.co.uk/gp/product/B07S6C1DZ6",
                "amazon_fr": "https://www.amazon.fr/gp/product/B004MYH1YI",
                "amazon_it": "https://www.amazon.it/gp/product/B07SP4WQVJ",
                "amazon_ca": "https://www.amazon.ca/gp/product/B004M5HIQI",
                "amazon_de": "https://www.amazon.de/gp/product/B07Q1JNC7R",
                "amazon_es": "https://www.amazon.es/gp/product/B07SS5PFJK",
                "amazon_au": "https://www.amazon.com.au/gp/product/B07TDR2SLF",
                "amazon_jp": "https://www.amazon.co.jp/gp/product/B004N3APGO",
            }[donation_json["method"]]

        donation_dict = make_donation_dict(donation)

        donation_email = f"AnnaReceipts3+{donation_dict['receipt_id']}@proton.me"
        # if donation_json["method"] in ["amazon", "amazon_co_uk", "amazon_fr", "amazon_it", "amazon_ca", "amazon_de", "amazon_es", "amazon_au", "amazon_jp"]:
        #     donation_email = f"giftcards+{donation_dict['receipt_id']}@grations.org"

        # # No need to call get_referral_account_id here, because we have already verified, and we don't want to take away their bonus because
        # # the referrer's membership expired.
        # ref_account_id = donation_json.get('ref_account_id')
        # ref_account_dict = None
        # if ref_account_id is not None:
        #     ref_account_dict = dict(mariapersist_session.connection().execute(select(MariapersistAccounts).where(MariapersistAccounts.account_id == ref_account_id).limit(1)).first())

        return render_template(
            "account/donation.html",
            header_active="account/donations",
            donation_dict=donation_dict,
            order_processing_status_labels=get_order_processing_status_labels(get_locale()),
            donation_confirming=donation_confirming,
            donation_time_left=donation_time_left,
            donation_time_left_not_much=donation_time_left_not_much,
            donation_time_expired=donation_time_expired,
            donation_pay_amount=donation_pay_amount,
            donation_email=donation_email,
            donation_amazon_domain_replace=donation_amazon_domain_replace,
            donation_amazon_form=donation_amazon_form,
            account_secret_key=allthethings.utils.secret_key_from_account_id(account_id),
            # ref_account_dict=ref_account_dict,
        )


@account.get("/account/donations")
@account.get("/account/donations/")
@allthethings.utils.no_cache()
def donations_page():
    with Session(mariapersist_engine) as mariapersist_session:
        cursor = allthethings.utils.get_cursor_ping(mariapersist_session)

        account_id = allthethings.utils.get_active_account_id_from_cookies(cursor, request.cookies)
        if account_id is None:
            return allthethings.utils.sign_in_first_message(), 403

        cursor.execute("SELECT * FROM mariapersist_donations WHERE account_id = %(account_id)s ORDER BY created DESC LIMIT 10000", {"account_id": account_id})
        donations = cursor.fetchall()

        return render_template(
            "account/donations.html",
            header_active="account/donations",
            donation_dicts=[make_donation_dict(donation) for donation in donations],
            order_processing_status_labels=get_order_processing_status_labels(get_locale()),
        )


@account.get("/account/referrals")
@account.get("/account/referrals/")
@allthethings.utils.no_cache()
def referrals_page():
    with Session(mariapersist_engine) as mariapersist_session:
        cursor = allthethings.utils.get_cursor_ping(mariapersist_session)

        account_id = allthethings.utils.get_active_account_id_from_cookies(cursor, request.cookies)
        if account_id is None:
            return allthethings.utils.sign_in_first_message(), 403

        cursor.execute(
            'SELECT cost_cents_usd, created, date(created) as day, json_unquote(json_extract(json, "$.method")) AS method FROM mariapersist_donations WHERE json_extract(json, "$.cookies_ref_id") = %(account_id)s AND processing_status = 1 ORDER BY created ASC LIMIT 100000',
            {"account_id": account_id},
        )
        referrals = cursor.fetchall()

        earnings_total = 0.0
        donations_count = 0
        earnings_by_day = collections.defaultdict(float)
        counts_by_day = collections.defaultdict(int)
        for referral in referrals:
            total_usd = float(referral["cost_cents_usd"]) / 100.0
            fees = 0.15
            if "amazon" in referral["method"]:
                fees = 0.30
            earnings_percentage = 0.20
            if referral["day"] > datetime.datetime(2026, 7, 11).date() and earnings_total > 2000:
                earnings_percentage = 0.04
            earnings = (1.0 - fees) * total_usd * earnings_percentage
            earnings_by_day[referral["day"]] += earnings
            earnings_total += earnings
            counts_by_day[referral["day"]] += 1
            donations_count += 1

        return render_template(
            "account/referrals.html",
            header_active="account/referrals",
            earnings_by_day=list(reversed([{"day": day, "earnings": babel.numbers.format_currency(earnings, "USD", locale=get_locale())} for day, earnings in earnings_by_day.items()])),
            counts_by_day=counts_by_day,
            account_id=account_id,
            earnings_total=babel.numbers.format_currency(earnings_total, "USD", locale=get_locale()),
            donations_count=donations_count,
        )


@account.get("/account/recover-secret-key")
@account.get("/account/recover-secret-key/")
@allthethings.utils.no_cache()
def recover_secret_key_get():
    if (ddg_cookie_resp := allthethings.utils.check_for_recent_ddg_cookie(minutes=2)) is not None:
        return ddg_cookie_resp

    return render_template("account/recover_secret_key.html", header_active="account/recover-secret-key", secret_key=None, error=None)


@account.post("/account/recover-secret-key")
@account.post("/account/recover-secret-key/")
@allthethings.utils.no_cache()
def recover_secret_key_post():
    if (ddg_cookie_resp := allthethings.utils.check_for_recent_ddg_cookie(minutes=2)) is not None:
        return ddg_cookie_resp

    time.sleep(3)  # Slow down brute-force attempts

    identifier = request.form.get("identifier", "").strip()
    if len(identifier) < 20:  # Extra check against too small identifiers
        return render_template("account/recover_secret_key.html", header_active="account/recover-secret-key", secret_key=None, error=True)

    with Session(mariapersist_engine) as mariapersist_session:
        cursor = allthethings.utils.get_cursor_ping(mariapersist_session)
        # Support gift card email format: giftcards+RECEIPTID@grations.org
        if "+" in identifier and "@" in identifier:
            try:
                identifier = identifier.split("+")[1].split("@")[0]
            except Exception:
                pass
        # Another extra check against too small identifiers
        cursor.execute(
            "SELECT account_id FROM mariapersist_donations WHERE (receipt_id = %(identifier)s OR donation_id = %(identifier)s OR json_payment2_pay_address = %(identifier)s) AND LENGTH(%(identifier)s) >= 20 LIMIT 1",
            {"identifier": identifier},
        )
        account_id = allthethings.utils.fetch_one_field(cursor)

        secret_key = None
        error = False
        if account_id is not None:
            secret_key = allthethings.utils.secret_key_from_account_id(account_id)
        else:
            error = True
        return render_template("account/recover_secret_key.html", header_active="account/recover-secret-key", secret_key=secret_key, error=error)


@account.get("/account/delete")
@account.get("/account/delete/")
@allthethings.utils.no_cache()
def delete_account_get():
    if not allthethings.utils.check_is_signed_in(request.cookies, mariapersist_engine):
        return "", 404
    return render_template("account/delete.html", header_active="account")


@account.post("/account/delete")
@account.post("/account/delete/")
@allthethings.utils.no_cache()
def delete_account_post():
    with Session(mariapersist_engine) as mariapersist_session:
        cursor = allthethings.utils.get_cursor_ping(mariapersist_session)
        account_id = allthethings.utils.get_active_account_id_from_cookies(cursor, request.cookies)
        if account_id is None:
            return allthethings.utils.sign_in_first_message(), 403

        submitted_secret_key = request.form.get("secretkey", "").strip()
        if allthethings.utils.secret_key_from_account_id(account_id) != submitted_secret_key or allthethings.utils.account_id_from_secret_key(submitted_secret_key) != account_id:
            print(
                f"{request.form=} {allthethings.utils.secret_key_from_account_id(account_id)=}!= {submitted_secret_key=} or {allthethings.utils.account_id_from_secret_key(submitted_secret_key)=} != {account_id=}"
            )
            # TODO:TRANSLATE
            return "Invalid secret key", 401

        cursor.execute(
            "UPDATE mariapersist_accounts SET status=1 WHERE account_id = %(account_id)s LIMIT 1",
            {"account_id": account_id},
        )
        resp = make_response(render_template("account/deleted.html", header_active="account"))
        resp.set_cookie(
            key=allthethings.utils.ACCOUNT_COOKIE_NAME,
            httponly=True,
            secure=g.secure_domain,
            domain=g.base_domain,
        )
        return resp


@account.get("/account/move_memberships")
@account.get("/account/move_memberships/")
@allthethings.utils.no_cache()
def move_memberships_account_get():
    if not allthethings.utils.check_is_signed_in(request.cookies, mariapersist_engine):
        return "", 404
    return render_template("account/move_memberships.html", header_active="account")


@account.post("/account/move_memberships")
@account.post("/account/move_memberships/")
@allthethings.utils.no_cache()
def move_memberships_account_post():
    with Session(mariapersist_engine) as mariapersist_session:
        cursor = allthethings.utils.get_cursor_ping(mariapersist_session)
        account_id = allthethings.utils.get_active_account_id_from_cookies(cursor, request.cookies)
        if account_id is None:
            return allthethings.utils.sign_in_first_message(), 403

        account_id_from = allthethings.utils.account_id_from_secret_key(request.form.get("secretkey_from", "").strip())
        account_id_to = allthethings.utils.account_id_from_secret_key(request.form.get("secretkey_to", "").strip())

        if allthethings.utils.get_active_account_by_id(cursor, account_id_from) is None:
            return "Invalid first secret key", 401
        if allthethings.utils.get_active_account_by_id(cursor, account_id_to) is None:
            return "Invalid second secret key", 401
        if account_id_from == account_id_to:
            return "Can't send membership to yourself", 404

        for attempt in range(1, 10000):
            cursor.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
            cursor.execute("START TRANSACTION")
            try:
                cursor.execute(
                    "INSERT INTO mariapersist_memberships (account_id, membership_tier, membership_expiration, moved_from_membership_id, membership_start) SELECT %(account_id_to)s, membership_tier, membership_expiration, membership_id, GREATEST(membership_start, (CURDATE() + INTERVAL 2 DAY)) FROM mariapersist_memberships WHERE account_id = %(account_id_from)s AND membership_expiration >= (CURDATE() + INTERVAL 2 DAY)",
                    {"account_id_from": account_id_from, "account_id_to": account_id_to},
                )
                cursor.execute(
                    "UPDATE mariapersist_memberships SET membership_expiration = (CURDATE() - INTERVAL 1 DAY) WHERE account_id = %(account_id_from)s AND membership_expiration >= CURDATE()",
                    {"account_id_from": account_id_from},
                )
                cursor.execute("COMMIT")
                break
            except Exception:
                if attempt >= 3:
                    raise
                cursor.execute("ROLLBACK")
                # Retry clashing transactions with a random delay.
                time.sleep(random.random() * 2.0)

        return render_template("account/moved_memberships.html", header_active="account")
