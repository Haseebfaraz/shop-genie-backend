import os
import json
import httpx
from typing import List, Dict, Any

SHOP_DOMAIN = os.getenv("SHOP_DOMAIN", "pc4jnt-pq.myshopify.com")
STOREFRONT_TOKEN = os.getenv("SHOPIFY_STOREFRONT_TOKEN", "")
API_VERSION = os.getenv("SHOPIFY_API_VERSION", "2026-10")


async def search_shopify_catalog(query: str, shop_domain: str = SHOP_DOMAIN) -> List[Dict[str, Any]]:
    if not STOREFRONT_TOKEN or shop_domain != SHOP_DOMAIN:
        return []

    gql = """
    query SearchProducts($query: String!) {
      products(first: 5, query: $query) {
        edges {
          node {
            id
            title
            handle
            featuredImage { url }
            rating: metafield(namespace: "reviews", key: "rating") { value }
            count: metafield(namespace: "reviews", key: "rating_count") { value }
            variants(first: 1) {
              edges {
                node {
                  id
                  availableForSale
                  price {
                    amount
                    currencyCode
                  }
                }
              }
            }
          }
        }
      }
    }
    """

    url = f"https://{shop_domain}/api/{API_VERSION}/graphql.json"
    headers = {
        "Content-Type": "application/json",
        "X-Shopify-Storefront-Access-Token": STOREFRONT_TOKEN,
    }

    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(url, json={"query": gql, "variables": {"query": query}}, headers=headers)
        resp.raise_for_status()
        data = resp.json()

    results = []
    for edge in data.get("data", {}).get("products", {}).get("edges", []):
        node = edge["node"]
        variant = node["variants"]["edges"][0]["node"] if node["variants"]["edges"] else {}
        if not variant:
            continue
        variant_gid = variant.get("id", "")
        numeric_variant_id = variant_gid.split("/")[-1] if "/" in variant_gid else variant_gid
        price = float(variant.get("price", {}).get("amount", 0))
        results.append({
            "source": "Our Store",
            "title": node["title"],
            "price": price,
            "image": (node.get("featuredImage") or {}).get("url"),
            "currency": variant["price"]["currencyCode"],
            "in_stock": variant["availableForSale"],
            "rating": json.loads(node["rating"]["value"]).get("value") if node.get("rating") else None,
            "reviews": (node.get("count") or {}).get("value"),
            "total_price": price,
            "shipping_note": "Delivery calculated at checkout",
            "variant_id": numeric_variant_id,
            "url": f"https://{shop_domain}/products/{node['handle']}",
        })
    return results
