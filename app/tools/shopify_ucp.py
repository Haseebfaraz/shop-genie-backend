import os
import httpx
from typing import List, Dict, Any

SHOP_DOMAIN = os.getenv("SHOP_DOMAIN", "pc4jnt-pq.myshopify.com")
STOREFRONT_TOKEN = os.getenv("SHOPIFY_STOREFRONT_TOKEN", "")
API_VERSION = os.getenv("SHOPIFY_API_VERSION", "2026-10")


async def search_shopify_catalog(query: str, shop_domain: str = SHOP_DOMAIN) -> List[Dict[str, Any]]:
    """
    Queries the live Shopify Storefront GraphQL API (or UCP endpoint if configured)
    for in-store products matching the customer's query.
    Falls back to sample Shop Genie catalog items if Storefront token is not yet set.
    """
    if not STOREFRONT_TOKEN:
        return _demo_store_products(query)

    gql = """
    query SearchProducts($query: String!) {
      products(first: 5, query: $query) {
        edges {
          node {
            id
            title
            handle
            description
            variants(first: 1) {
              edges {
                node {
                  id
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
        variant_gid = variant.get("id", "")
        numeric_variant_id = variant_gid.split("/")[-1] if "/" in variant_gid else variant_gid
        price = float(variant.get("price", {}).get("amount", 0))
        results.append({
            "source": "Our Store",
            "title": node["title"],
            "price": price,
            "shipping": 0.0,
            "total_price": price,
            "shipping_note": "Free white-glove shipping",
            "variant_id": numeric_variant_id,
            "url": f"https://{shop_domain}/products/{node['handle']}",
        })
    return results


def _demo_store_products(query: str) -> List[Dict[str, Any]]:
    catalog = [
        {
            "source": "Our Store",
            "title": "Luna Sofa (Authentic)",
            "price": 599.0,
            "shipping": 0.0,
            "total_price": 599.0,
            "shipping_note": "Free white-glove shipping",
            "variant_id": "1000001",
            "url": "/products/luna-sofa",
        },
        {
            "source": "Our Store",
            "title": "Walnut Lounge Chair",
            "price": 899.0,
            "shipping": 0.0,
            "total_price": 899.0,
            "shipping_note": "Free 3D/AR preview + delivery",
            "variant_id": "1000002",
            "url": "/products/walnut-lounge-chair",
        },
        {
            "source": "Our Store",
            "title": "Ceramic Table Lamp",
            "price": 89.0,
            "shipping": 0.0,
            "total_price": 89.0,
            "shipping_note": "In stock - Ships in 24h",
            "variant_id": "1000003",
            "url": "/products/ceramic-table-lamp",
        },
    ]
    q = query.lower()
    matched = [p for p in catalog if any(word in p["title"].lower() for word in q.split())]
    return matched or [catalog[0]]
