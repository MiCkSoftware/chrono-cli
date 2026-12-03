"""Opérations Chronodrive communes à la CLI et au serveur MCP."""

import json


def run_operation(name: str, args: dict) -> tuple[str, int]:
    import client as cd

    if name == "auth":
        session = cd.renew_session()
        return f"Authentifié — cart: {session['cart_id']}", 0

    if name == "get_cart":
        session = cd.ensure_session()
        items = cd.get_cart(session)
        if not items:
            return "Panier vide.", 0
        total = sum(float(i["price"].rstrip("€")) * i["quantity"] for i in items if i.get("price"))
        return json.dumps({"items": items, "total": f"{total:.2f}€"}, ensure_ascii=False, indent=2), 0

    if name == "reset_cart":
        session = cd.ensure_session()
        removed, failed = cd.reset_cart(session)
        return f"Panier vidé : {removed} supprimé(s), {failed} échec(s)", int(failed > 0)

    if name == "search":
        query   = args["query"]
        top_n   = int(args.get("top_n", 5))
        session = cd.ensure_session()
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

    if name == "add_to_cart":
        product_id = args["product_id"]
        quantity   = int(args["quantity"])
        session    = cd.ensure_session()
        ok = cd.add_item_to_cart(product_id, quantity, session)
        return ("Ajouté au panier.", 0) if ok else ("Échec de l'ajout.", 1)

    if name == "remove_from_cart":
        product_id = args["product_id"]
        session    = cd.ensure_session()
        ok = cd.remove_item_from_cart(product_id, session)
        return ("Supprimé du panier.", 0) if ok else ("Échec de la suppression.", 1)

    return f"Tool inconnu: {name}", 1
