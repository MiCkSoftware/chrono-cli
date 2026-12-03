"""Chronodrive command execution and output formatting."""

import json

import client as cd


def run_operation(name: str, args: dict) -> tuple[str, int]:
    if name == "auth":
        from browser_auth import authenticate

        store = args["store"]
        session = authenticate(str(store) if store is not None else None)
        return f"Signed in for store {session['store_id']}.", 0

    if name == "list":
        return json.dumps(cd.list_stores(), ensure_ascii=False, indent=2), 0

    session = cd.load_session()
    if name == "cart":
        items = cd.get_cart(session)
        if not items:
            return "The cart is empty.", 0
        total = sum(float(i["price"].rstrip("€")) * i["quantity"] for i in items if i.get("price"))
        return json.dumps({"items": items, "total": f"{total:.2f}€"}, ensure_ascii=False, indent=2), 0

    if name == "clear":
        removed, failed = cd.reset_cart(session)
        return f"Removed {removed} cart item(s), {failed} failed.", int(failed > 0)

    if name == "search":
        query   = args["query"]
        top_n   = int(args.get("top_n", 5))
        products = cd.search_products(query, session)
        if not products:
            return json.dumps({"query": query, "results": []}, ensure_ascii=False), 0
        results = []
        for p in products[:top_n]:
            labels = p.get("labels") or {}
            prices = p.get("prices") or {}
            flags  = p.get("flags") or {}
            price  = prices.get("defaultPrice")
            stock  = p.get("stock", "UNKNOWN")
            results.append({
                "name":           labels.get("productLabel", "").strip(),
                "productId":      str(p.get("id") or ""),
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
        return json.dumps({"query": query, "results": results}, ensure_ascii=False, indent=2), 0

    if name == "add":
        product_id = args["product_id"]
        quantity   = int(args["quantity"])
        ok = cd.add_item_to_cart(product_id, quantity, session)
        return ("Added to the cart.", 0) if ok else ("Could not add the product.", 1)

    if name == "remove":
        product_id = args["product_id"]
        ok = cd.remove_item_from_cart(product_id, session)
        return ("Removed from the cart.", 0) if ok else ("Could not remove the product.", 1)

    return f"Unknown command ({name})", 1
