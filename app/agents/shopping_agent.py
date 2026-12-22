import os
from typing import Dict, Any, List
from app.tools.shopify_ucp import search_shopify_catalog
from app.tools.competitor_search import search_competitor_market
from app.tools.vector_store import semantic_search

_MEMORY: Dict[str, List[Dict[str, str]]] = {}


async def run_shopping_agent(
    conversation_id: str,
    shop_domain: str,
    user_message: str,
    context_product: str = "",
) -> Dict[str, Any]:
    history = _MEMORY.setdefault(conversation_id, [])
    history.append({"role": "user", "content": user_message})

    search_term = context_product if context_product and "compare" in user_message.lower() else user_message

    store_matches = await search_shopify_catalog(search_term, shop_domain=shop_domain)
    if not store_matches:
        store_matches = await semantic_search(search_term)

    top_store = store_matches[0]
    competitor_offers = await search_competitor_market(top_store["title"])

    all_offers = [top_store] + competitor_offers
    all_offers.sort(key=lambda x: x["total_price"])

    best = all_offers[0]
    for offer in all_offers:
        offer["is_best_match"] = (offer is best)

    savings = 0.0
    if len(all_offers) > 1:
        savings = round(all_offers[1]["total_price"] - best["total_price"], 2)

    reply = (
        f"I compared {top_store['title']} in {shop_domain} against {len(competitor_offers)} external market listings. "
        f"Best Match: {best['source']} at ${best['total_price']:.0f} ({best.get('shipping_note', '')})"
    )
    if savings > 0:
        reply += f" — saving you ${savings:.0f} over the next closest offer."

    history.append({"role": "assistant", "content": reply})

    return {
        "conversation_id": conversation_id,
        "reply": reply,
        "best_match": best,
        "comparison": all_offers,
    }
