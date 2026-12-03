"""Chronodrive catalog, session, and cart API."""

import json
import re
from functools import cache
from html.parser import HTMLParser
from pathlib import Path
from tempfile import NamedTemporaryFile

import requests

HOME_URL = "https://www.chronodrive.com"
API_URL = "https://api.chronodrive.com"
SESSION_FILE = Path.home() / ".chrono-cli" / "session.json"
BASE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36",
    "x-device-type": "WEB",
    "referer": f"{HOME_URL}/",
    "content-type": "application/json",
    "Accept": "application/json",
}


class SessionError(Exception):
    """The CLI needs an authenticated Chronodrive session."""


class StoreDirectory(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stores: dict[str, str] = {}
        self.store_id: str | None = None
        self.label: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href") or ""
            match = re.fullmatch(r"/magasins-chronodrive/drive-magasin-(\d+)-[^/?#]+", href)
            self.store_id = match[1] if match else None
            self.label = []

    def handle_data(self, data):
        if self.store_id:
            self.label.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.store_id:
            name = " ".join("".join(self.label).split()).removeprefix("Drive ")
            if name:
                self.stores[self.store_id] = name
            self.store_id = None


def list_stores() -> list[dict]:
    response = requests.get(f"{HOME_URL}/magasins-chronodrive", headers=BASE_HEADERS, timeout=15)
    response.raise_for_status()
    directory = StoreDirectory()
    directory.feed(response.text)
    directory.close()
    if not directory.stores:
        raise ValueError("Chronodrive store directory is empty")
    return [
        {"id": store_id, "name": name}
        for store_id, name in sorted(directory.stores.items(), key=lambda store: store[1].casefold())
    ]


@cache
def _frontend_keys() -> dict:
    response = requests.get(HOME_URL, headers=BASE_HEADERS, timeout=10)
    response.raise_for_status()
    keys = dict(re.findall(r'(CHR_API_[A-Z_]+_APIKEY)["\s:]+([a-f0-9-]{36})', response.text))
    return {"search": keys["CHR_API_PRODUCTS_APIKEY"], "cart": keys["CHR_API_CARTS_APIKEY"]}


def save_session(session: dict) -> None:
    SESSION_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=SESSION_FILE.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump(session, file)
            file.close()
            temporary.replace(SESSION_FILE)
        finally:
            temporary.unlink(missing_ok=True)


def load_session() -> dict:
    try:
        return json.loads(SESSION_FILE.read_text())
    except FileNotFoundError as error:
        raise SessionError("Run chrono-cli auth to sign in and choose a store.") from error
    except (ValueError, OSError) as error:
        raise SessionError("Could not read the saved session. Run chrono-cli auth again.") from error


def _session_headers(session: dict, service: str) -> dict:
    return {
        **BASE_HEADERS,
        "x-chronodrive-site-id": session["store_id"],
        "x-chronodrive-site-mode": session["site_mode"],
        "Authorization": f"Bearer {session['bearer']}",
        "x-api-key": _frontend_keys()[service],
    }


# ── Product search ─────────────────────────────────────────────────────────────

def search_products(query: str, session: dict) -> list[dict]:
    hdrs = {
        **_session_headers(session, "search"),
        "X-Kamino-User-Consent": "true",
        "X-Kamino-User-Id": session.get("customer_id", ""),
    }
    r = requests.get(f"{API_URL}/v1/products", params={
        "searchTerm": query, "page": 1, "size": 50,
        "withFeaturedSell": "true", "withPushLists": "true",
        "includeNavigationInFacets": "false",
        "withKamino": "true", "kaminoMode": "ADVANCED",
    }, headers=hdrs, timeout=15)
    r.raise_for_status()
    return r.json().get("content", [])



# ── Cart operations ────────────────────────────────────────────────────────────

def add_item_to_cart(product_id: str, quantity: int, session: dict) -> bool:
    cart_id = session["cart_id"]
    hdrs = _session_headers(session, "cart")
    payload = {"content": [{"clientOrigin": "WEB|SEARCH|TG|/promotions",
                             "productId": product_id,
                             "quantity": quantity}],
               "optimizedMode": True}
    r = requests.post(f"{API_URL}/v1/carts/{cart_id}/items",
                      json=payload, headers=hdrs, timeout=15)
    if r.status_code == 401:
        r.raise_for_status()
    if not r.ok:
        return False
    results = r.json().get("content") or []
    return bool(results) and results[0].get("returnType") == "SUCCESS"

def remove_item_from_cart(product_id: str, session: dict) -> bool:
    cart_id = session["cart_id"]
    hdrs = _session_headers(session, "cart")
    r = requests.delete(f"{API_URL}/v1/carts/{cart_id}/items/{product_id}",
                        headers=hdrs, timeout=15)
    if r.status_code == 401:
        r.raise_for_status()
    return r.ok

def get_cart(session: dict) -> list[dict]:
    cart_id = session["cart_id"]
    hdrs = _session_headers(session, "cart")
    r = requests.get(f"{API_URL}/v1/carts/{cart_id}",
                     headers=hdrs, timeout=15)
    r.raise_for_status()
    items = r.json().get("items", [])
    result = []
    for item in items:
        product = item.get("product") or {}
        labels  = product.get("labels") or {}
        prices  = product.get("prices") or {}
        result.append({
            "productId": str(product.get("id", "")),
            "name":      labels.get("productLabel", "").strip(),
            "brand":     labels.get("brandLabel", "").strip(),
            "size":      labels.get("unitQuantityLabel", ""),
            "price":     f"{float(prices.get('defaultPrice', 0)):.2f}€" if prices.get("defaultPrice") else None,
            "quantity":  item.get("quantity", 1),
        })
    return result

def reset_cart(session: dict) -> tuple[int, int]:
    cart_id = session["cart_id"]
    hdrs = _session_headers(session, "cart")
    r = requests.get(f"{API_URL}/v1/carts/{cart_id}",
                     headers=hdrs, timeout=15)
    r.raise_for_status()
    items = r.json().get("items", [])
    removed, failed = 0, 0
    for item in items:
        pid = str((item.get("product") or {}).get("id", ""))
        if not pid:
            continue
        if remove_item_from_cart(pid, session):
            removed += 1
        else:
            failed += 1
    return removed, failed
