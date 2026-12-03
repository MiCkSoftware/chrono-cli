"""Execute Chronodrive commands and return structured results."""

from urllib.parse import urljoin, urlsplit

import client as cd

PRODUCT_IMAGE_BASE = "https://static1.chronodrive.com/"


def run_operation(name: str, args: dict) -> tuple[list | dict, int]:
    if name == "list":
        return cd.list_stores(" ".join(args["query"])), 0

    session = cd.load_session()
    if name == "cart":
        items = cd.get_cart(session)
        total = sum(float(i["price"].rstrip("€")) * i["quantity"] for i in items if i.get("price"))
        return {"items": items, "total": f"{total:.2f}€"}, 0

    if name == "clear":
        removed, failed = cd.reset_cart(session)
        return {"removed": removed, "failed": failed}, int(failed > 0)

    if name == "search":
        query   = args["query"]
        top_n   = int(args.get("top_n", 5))
        products = cd.search_products(query, session)[:top_n]
        descriptions = cd.product_descriptions(products, session)
        results = []
        for p, description in zip(products, descriptions):
            labels = p.get("labels") or {}
            prices = p.get("prices") or {}
            flags  = p.get("flags") or {}
            price  = prices.get("defaultPrice")
            stock  = p.get("stock", "UNKNOWN")
            results.append({
                "name":           labels.get("productLabel", "").strip(),
                "productId":      str(p.get("id") or ""),
                "description":    description,
                "brand":          labels.get("brandLabel", "").strip(),
                "size":           labels.get("unitQuantityLabel", ""),
                "price":          f"{float(price):.2f}€" if price else None,
                "pricePerKg":     f"{float(prices['pricePerUnitMeasure']):.2f}€/kg" if prices.get("pricePerUnitMeasure") else None,
                "stock":          stock,
                "remainingStock": p.get("remainingStock", 0),
                "flags": {
                    "fresh":   flags.get("isFresh", False),
                    "frozen":  flags.get("isFrozen", False),
                    "organic": flags.get("isOrganic", False),
                    "french":  flags.get("isFrench", False),
                },
            })
            if args.get("image"):
                thumbnails = (p.get("images") or {}).get("thumbnails") or []
                image_url = urljoin(PRODUCT_IMAGE_BASE, thumbnails[0]) if thumbnails and thumbnails[0] else None
                if image_url:
                    url = urlsplit(image_url)
                    if url.scheme != "https" or url.netloc != "static1.chronodrive.com":
                        image_url = None
                results[-1]["imageUrl"] = image_url
        return {"query": query, "results": results}, 0

    if name == "add":
        product_id = args["product_id"]
        quantity   = int(args["quantity"])
        ok = cd.add_item_to_cart(product_id, quantity, session)
        return {"ok": ok, "productId": product_id, "quantity": quantity}, int(not ok)

    if name == "remove":
        product_id = args["product_id"]
        ok = cd.remove_item_from_cart(product_id, session)
        return {"ok": ok, "productId": product_id}, int(not ok)

    raise ValueError(f"Unknown command ({name})")
