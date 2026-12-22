import os
import httpx
from typing import Dict, Any

SHOP_DOMAIN = os.getenv("SHOP_DOMAIN", "pc4jnt-pq.myshopify.com")
ADMIN_TOKEN = os.getenv("SHOPIFY_ADMIN_TOKEN", "")
API_VERSION = os.getenv("SHOPIFY_API_VERSION", "2026-10")


async def create_ai_product_listing(
    trend_keyword: str,
    base_price: float,
    category: str = "Furniture",
) -> Dict[str, Any]:
    """
    Agent #2: Generates SEO copy and publishes a draft product to Shopify
    using the Admin GraphQL API (productCreate).
    """
    title = f"{trend_keyword.title()} — Spatial Edition"
    description_html = (
        f"<p>Curated {trend_keyword.lower()} designed for modern living spaces. "
        f"3D &amp; WebXR AR-ready for true-to-scale room placement.</p>"
    )
    tags = [category.lower(), "ai-curated", "3d-ar-ready", "spatial-commerce"]

    if not ADMIN_TOKEN:
        return {
            "status": "dry_run",
            "message": "Set SHOPIFY_ADMIN_TOKEN in .env to publish directly to Shopify Admin.",
            "draft_payload": {
                "title": title,
                "descriptionHtml": description_html,
                "tags": tags,
                "price": base_price,
            },
        }

    mutation = """
    mutation ProductCreate($product: ProductCreateInput!) {
      productCreate(product: $product) {
        product {
          id
          title
          handle
          status
        }
        userErrors {
          field
          message
        }
      }
    }
    """

    url = f"https://{SHOP_DOMAIN}/admin/api/{API_VERSION}/graphql.json"
    headers = {
        "Content-Type": "application/json",
        "X-Shopify-Access-Token": ADMIN_TOKEN,
    }
    variables = {
        "product": {
            "title": title,
            "descriptionHtml": description_html,
            "productType": category,
            "tags": tags,
            "status": "DRAFT",
        }
    }

    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(url, json={"query": mutation, "variables": variables}, headers=headers)
        resp.raise_for_status()
        return resp.json()
