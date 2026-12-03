"""Sign in through Chronodrive's own website in a temporary browser."""

import re
import sys
import time
from urllib.parse import urlsplit

from playwright.sync_api import Error, sync_playwright

from client import API_URL, HOME_URL, SessionError, save_session


def authenticate(store_id: str | None = None) -> dict:
    customers = {}
    carts = {}
    store = f"drive {store_id}" if store_id else "your drive"
    print(f"In Chromium, sign in to Chronodrive, select {store}, then open your cart.", file=sys.stderr)

    def record_response(response):
        url = urlsplit(response.url)
        request = response.request
        if f"{url.scheme}://{url.netloc}" != API_URL or not response.ok or request.method != "GET":
            return

        customer = url.path == "/v1/customers/me"
        cart = re.fullmatch(r"/v1/carts/([A-Za-z0-9_-]+)(?:/extended)?", url.path)
        if not customer and not cart:
            return

        try:
            headers = request.all_headers()
            authorization = headers.get("authorization", "")
            if not authorization.startswith("Bearer ") or not authorization[7:].strip():
                return
            bearer = authorization[7:]
            if customer:
                profile = response.json()
                customer_id = profile.get("id") if isinstance(profile, dict) else None
                if customer_id:
                    customers[bearer] = str(customer_id)
            else:
                detected_store = headers.get("x-chronodrive-site-id", "")
                site_mode = headers.get("x-chronodrive-site-mode", "")
                if detected_store.isdecimal() and site_mode == "DRIVE" and store_id in (None, detected_store):
                    carts[bearer] = {"store_id": detected_store, "site_mode": site_mode, "cart_id": cart[1]}
        except (Error, ValueError):
            return

    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=False)
        except Error as error:
            raise SessionError("Could not open Chromium. Run python -m playwright install chromium.") from error

        try:
            context = browser.new_context()
            context.on("response", record_response)
            page = context.new_page()
            page.goto(HOME_URL, wait_until="domcontentloaded")
            deadline = time.monotonic() + 300
            while time.monotonic() < deadline and not page.is_closed():
                for bearer, cart in carts.items():
                    if bearer in customers:
                        session = {**cart, "bearer": bearer, "customer_id": customers[bearer]}
                        save_session(session)
                        return session
                page.wait_for_timeout(200)
        except Error as error:
            raise SessionError("The browser closed or could not load Chronodrive. Run chrono-cli auth again.") from error
        finally:
            browser.close()

    raise SessionError("Sign-in was not completed. Select a drive and open its cart before closing Chromium.")
