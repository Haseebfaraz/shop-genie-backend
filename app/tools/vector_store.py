from typing import List, Dict, Any
from app.tools.shopify_ucp import search_shopify_catalog

_INDEX: List[Dict[str, Any]] = []


async def sync_store_catalog() -> int:
    global _INDEX
    _INDEX = await search_shopify_catalog("")
    return len(_INDEX)


async def semantic_search(query: str, n_results: int = 3) -> List[Dict[str, Any]]:
    if not _INDEX:
        await sync_store_catalog()
    terms = set(query.lower().split())
    scored = []
    for item in _INDEX:
        text = f"{item.get('title', '')} {item.get('shipping_note', '')}".lower()
        score = sum(1 for t in terms if t in text)
        scored.append((score, item))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:n_results]]