"""Chronodrive catalog, session, and cart API."""

import base64
import hashlib
import json
import re
import secrets
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from html.parser import HTMLParser
from pathlib import Path
from tempfile import NamedTemporaryFile
from unicodedata import combining, normalize

import requests

HOME_URL = "https://www.chronodrive.com"
API_URL = "https://api.chronodrive.com"
CONNECT_URL = "https://connect.chronodrive.com"
CONNECT_SCOPE = "openid profile email phone full_write"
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


def _store_search_text(value: str) -> str:
    return "".join(char for char in normalize("NFD", value.casefold()) if not combining(char))


def list_stores(query: str = "") -> list[dict]:
    response = requests.get(f"{HOME_URL}/magasins-chronodrive", headers=BASE_HEADERS, timeout=15)
    response.raise_for_status()
    directory = StoreDirectory()
    directory.feed(response.text)
    directory.close()
    if not directory.stores:
        raise ValueError("Chronodrive store directory is empty")
    query = _store_search_text(query.strip())
    return [
        {"id": store_id, "name": name}
        for store_id, name in sorted(directory.stores.items(), key=lambda store: store[1].casefold())
        if query in store_id or query in _store_search_text(name)
    ]


@cache
def _frontend_config() -> dict:
    response = requests.get(HOME_URL, headers=BASE_HEADERS, timeout=10)
    response.raise_for_status()
    config = dict(re.findall(r'(CHR_API_[A-Z_]+_APIKEY|API_AUTH_CLIENT_ID)["\s:]+([\w-]+)', response.text))
    return {
        "search": config["CHR_API_PRODUCTS_APIKEY"],
        "cart": config["CHR_API_CARTS_APIKEY"],
        "customer": config["CHR_API_CUSTOMERS_APIKEY"],
        "client_id": config["API_AUTH_CLIENT_ID"],
    }


def authenticate(email: str, password: str, store_id: str) -> dict:
    client_id = _frontend_config()["client_id"]
    verifier = secrets.token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    nonce = secrets.token_urlsafe(24)

    with requests.Session() as connection:
        login = connection.post(f"{CONNECT_URL}/identity/v1/password/login", json={
            "client_id": client_id, "scope": CONNECT_SCOPE,
            "email": email, "password": password,
        }, timeout=15, allow_redirects=False)
        if login.status_code in {400, 401, 403}:
            raise SessionError("Chronodrive rejected the sign-in. Check your credentials or account status.")
        login.raise_for_status()

        authorization = connection.get(f"{CONNECT_URL}/oauth/authorize", headers={
            "Origin": HOME_URL, "Referer": f"{HOME_URL}/",
        }, params={
            "client_id": client_id, "response_type": "code", "response_mode": "web_message",
            "nonce": nonce, "persistent": "false", "redirect_uri": HOME_URL,
            "scope": CONNECT_SCOPE, "prompt": "none", "tkn": login.json()["tkn"],
            "code_challenge": challenge, "code_challenge_method": "S256",
        }, timeout=15, allow_redirects=False)
        authorization.raise_for_status()
        code = re.search(r'"code"\s*:\s*"([^"]+)"', authorization.text)
        if not code:
            raise SessionError("Chronodrive did not issue an authorization code. Check your account in the browser.")

        response = connection.post(f"{CONNECT_URL}/oauth/token", json={
            "client_id": client_id, "grant_type": "authorization_code",
            "code_verifier": verifier, "code": code[1], "redirect_uri": HOME_URL,
        }, timeout=15, allow_redirects=False)
        response.raise_for_status()
        tokens = response.json()

    session = {
        "bearer": tokens.get("id_token") or tokens["access_token"],
        "store_id": store_id,
        "site_mode": "DRIVE",
    }
    headers = _session_headers(session, "customer")
    del headers["x-chronodrive-site-id"], headers["x-chronodrive-site-mode"]
    profile = requests.get(f"{API_URL}/v1/customers/me", headers=headers, timeout=15)
    profile.raise_for_status()
    customer_id = profile.json().get("id")
    if not customer_id:
        raise SessionError("Chronodrive did not identify the signed-in customer.")
    session["customer_id"] = str(customer_id)
    save_session(session)
    return session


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
        "x-api-key": _frontend_config()[service],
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



def product_descriptions(products: list[dict], session: dict) -> list[str | None]:
    if not products:
        return []
    headers = _session_headers(session, "search")

    def get_description(product: dict) -> str | None:
        description = (product.get("descriptions") or {}).get("ecology")
        product_id = str(product.get("id") or "")
        if not description and product_id.isdecimal():
            try:
                response = requests.get(f"{API_URL}/v1/products/{product_id}", headers=headers, timeout=5)
                response.raise_for_status()
                description = (response.json().get("descriptions") or {}).get("ecology")
            except requests.RequestException:
                return None
        return (description.strip() or None) if isinstance(description, str) else None

    with ThreadPoolExecutor(max_workers=5) as executor:
        return list(executor.map(get_description, products))


# ── Cart operations ────────────────────────────────────────────────────────────

def _find_cart_id(session: dict) -> str | None:
    response = requests.get(f"{API_URL}/v1/customers/me/carts",
                            headers=_session_headers(session, "customer"), timeout=15)
    response.raise_for_status()
    carts = response.json().get("content") or []
    return str(carts[0]["id"]) if carts else None


def add_item_to_cart(product_id: str, quantity: int, session: dict) -> bool:
    cart_id = _find_cart_id(session)
    hdrs = _session_headers(session, "cart")
    if cart_id is None:
        response = requests.post(f"{API_URL}/v1/carts", headers=hdrs, timeout=15)
        response.raise_for_status()
        cart_id = str(response.json()["id"])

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
    cart_id = _find_cart_id(session)
    return cart_id is not None and _remove_item(product_id, cart_id, session)


def _remove_item(product_id: str, cart_id: str, session: dict) -> bool:
    hdrs = _session_headers(session, "cart")
    r = requests.delete(f"{API_URL}/v1/carts/{cart_id}/items/{product_id}",
                        headers=hdrs, timeout=15)
    if r.status_code == 401:
        r.raise_for_status()
    return r.ok

def _cart_items(cart_id: str, session: dict) -> list[dict]:
    hdrs = _session_headers(session, "cart")
    r = requests.get(f"{API_URL}/v1/carts/{cart_id}",
                     headers=hdrs, timeout=15)
    r.raise_for_status()
    return r.json().get("items") or []


def get_cart(session: dict) -> list[dict]:
    cart_id = _find_cart_id(session)
    if cart_id is None:
        return []
    result = []
    for item in _cart_items(cart_id, session):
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
    cart_id = _find_cart_id(session)
    if cart_id is None:
        return 0, 0
    removed, failed = 0, 0
    for item in _cart_items(cart_id, session):
        pid = str((item.get("product") or {}).get("id", ""))
        if not pid:
            continue
        if _remove_item(pid, cart_id, session):
            removed += 1
        else:
            failed += 1
    return removed, failed
