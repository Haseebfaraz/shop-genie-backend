import os
from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.agents.shopping_agent import run_shopping_agent
from app.agents.admin_bot import create_ai_product_listing
from app.tools.vector_store import sync_store_catalog


app = FastAPI(title="Shop Genie (SpatialCommerce) AI Backend", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("STOREFRONT_ORIGINS", "").split(",") + ["http://localhost:3000", "https://localhost:3000"],
    allow_origin_regex=r"https://(.*\.myshopify\.com|.*\.shopifypreview\.com)",
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Accept", "X-Pinggy-No-Screen"],
)


class ChatRequest(BaseModel):
    conversation_id: str
    shop_domain: str = os.getenv("SHOP_DOMAIN", "pc4jnt-pq.myshopify.com")
    message: str
    context_product: str = ""


class AutoListRequest(BaseModel):
    trend_keyword: str
    base_price: float = 599.0
    category: str = "Furniture"


@app.get("/health")
async def health():
    return {"status": "ok", "service": "shop-genie-ai"}


@app.post("/chat")
@app.post("/proxy/chat")
async def chat(req: ChatRequest):
    return await run_shopping_agent(
        conversation_id=req.conversation_id,
        shop_domain=req.shop_domain,
        user_message=req.message,
        context_product=req.context_product,
    )


@app.post("/sync-catalog")
async def sync_catalog():
    count = await sync_store_catalog()
    return {"indexed_products": count}


@app.post("/admin/auto-list")
async def auto_list(req: AutoListRequest):
    return await create_ai_product_listing(
        trend_keyword=req.trend_keyword,
        base_price=req.base_price,
        category=req.category,
    )
