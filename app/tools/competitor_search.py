import os
import httpx
from typing import List, Dict, Any

SERPAPI_KEY = os.getenv("SERPAPI_API_KEY", "")


async def search_competitor_market(query: str) -> List[Dict[str, Any]]:
    """
    Searches external marketplaces (Google Shopping via SerpAPI) for competitor
    pricing, shipping, and ratings. Falls back to sample market quotes if
    SERPAPI_API_KEY is not configured.
    """
    if not SERPAPI_KEY:
        return _demo_competitors(query)

    params = {
        "engine": "google_shopping",
        "q": query,
        "api_key": SERPAPI_KEY,
        "num": 4,
    }
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get("https://serpapi.com/search.json", params=params)
        resp.raise_for_status()
        data = resp.json()

    offers = []
    for item in data.get("shopping_results", [])[:3]:
        extracted_price = float(item.get("extracted_price") or 0)
        offers.append({
            "source": item.get("source", "External Retailer"),
            "title": item.get("title", query),
            "price": extracted_price,
            "shipping": 0.0,
            "total_price": extracted_price,
            "shipping_note": item.get("delivery", "Standard shipping"),
            "rating": item.get("rating", 4.3),
            "url": item.get("link", ""),
        })
    return offers


def _demo_competitors(query: str) -> List[Dict[str, Any]]:
    return [
        {
            "source": "Amazon Merchant",
            "title": f"{query} (Alt)",
            "price": 719.0,
            "shipping": 0.0,
            "total_price": 719.0,
            "shipping_note": "Standard freight",
            "rating": 4.4,
            "url": "https://www.amazon.com",
        },
        {
            "source": "eBay Verified",
            "title": f"{query} Velvet",
            "price": 649.0,
            "shipping": 40.0,
            "total_price": 689.0,
            "shipping_note": "+$40 shipping",
            "rating": 4.2,
            "url": "https://www.ebay.com",
        },
        {
            "source": "ModernDirect",
            "title": f"{query} Silhouette",
            "price": 650.0,
            "shipping": 0.0,
            "total_price": 650.0,
            "shipping_note": "+Tax, self-assembly",
            "rating": 4.3,
            "url": "https://example.com",
        },
    ]
