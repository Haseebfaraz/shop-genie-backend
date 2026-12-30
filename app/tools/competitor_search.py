import os
import re
import httpx
from typing import List, Dict, Any

SERPAPI_KEY = os.getenv("SERPAPI_API_KEY", "")


async def search_competitor_market(query: str) -> List[Dict[str, Any]]:
    if not SERPAPI_KEY:
        return []

    params = {
        "engine": "google_shopping",
        "q": query,
        "api_key": SERPAPI_KEY,
        "gl": "us", "hl": "en", "num": 10,
    }
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get("https://serpapi.com/search.json", params=params)
        resp.raise_for_status()
        data = resp.json()

    offers = []
    for item in data.get("shopping_results", []):
        extracted_price = float(item.get("extracted_price") or 0)
        link = item.get("link") or item.get("product_link")
        if not link or extracted_price <= 0:
            continue
        delivery = item.get("delivery") or ""
        cost = re.search(r"\$([0-9,.]+)\s*(?:delivery|shipping)", delivery, re.I)
        shipping = float(cost[1].replace(",", "")) if cost else (
            0 if re.search(r"free (?:delivery|shipping)", delivery, re.I) else None
        )
        offers.append({
            "source": item.get("source", "External Retailer"),
            "title": item.get("title", query),
            "price": extracted_price,
            "shipping": shipping, "currency": "USD",
            "total_price": round(extracted_price + (shipping or 0), 2),
            "shipping_note": delivery or "Check delivery at retailer",
            "rating": item.get("rating"),
            "reviews": item.get("reviews"),
            "image": item.get("thumbnail"),
            "url": link,
        })
        if len(offers) == 3:
            break
    return offers
