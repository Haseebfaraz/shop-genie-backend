import os
import re
import json
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

from langchain_core.messages import HumanMessage, SystemMessage
from app.tools.shopify_ucp import search_shopify_catalog
from app.tools.competitor_search import search_competitor_market
import httpx

_MEMORY: Dict[str, List[Dict[str, str]]] = {}


class ParsedIntent(BaseModel):
    search_query: str = Field(description="Short product keyword query, e.g. 'wireless headphones' or 'bedside lamp'")
    max_price: Optional[float] = Field(default=None, description="Maximum budget in USD if mentioned, else null")
    intent: str = Field(description="'compare', 'find', or 'advice'")


def _get_llm():
    provider = os.getenv("LLM_PROVIDER", "").lower()
    google_key = os.getenv("GOOGLE_API_KEY", "")
    openai_key = os.getenv("OPENAI_API_KEY", "")

    if (provider == "gemini" or (not provider and google_key)) and google_key:
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", google_api_key=google_key)

    if (provider == "openai" or (not provider and openai_key)) and openai_key:
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model="gpt-4o-mini", api_key=openai_key, temperature=0.2)

    return None


async def _parse_query(llm, user_message: str, context_product: str) -> ParsedIntent:
    if not llm:
        fallback_q = user_message.split("\nBudget:")[0]
        if context_product and "compare" in fallback_q.lower():
            fallback_q = context_product
        return ParsedIntent(search_query=fallback_q.strip(), max_price=None, intent="compare")

    sys = SystemMessage(
        content=(
            "Extract the shopper's product search intent as JSON with keys: "
            "search_query (2-5 words, e.g. 'wireless headphones'), "
            "max_price (number or null), intent ('compare' | 'find' | 'advice'). "
            f"If the user says 'compare' and a current product is open ({context_product or 'none'}), use that product."
        )
    )
    try:
        structured_llm = llm.with_structured_output(ParsedIntent)
        return await structured_llm.ainvoke([sys, HumanMessage(content=user_message)])
    except Exception as e:
        print(f"[LLM PARSE ERROR] {e}")
        return ParsedIntent(search_query=user_message.split("\nBudget:")[0].strip(), max_price=None, intent="compare")


async def _write_recommendation(llm, user_message: str, offers: List[Dict[str, Any]], best: Dict[str, Any], max_price: Optional[float]) -> str:
    savings = 0.0
    if len(offers) > 1:
        savings = round(offers[1]["total_price"] - best["total_price"], 2)

    store_title = next((o["title"] for o in offers if o.get("source") == "Our Store"), offers[0]["title"])
    fallback = (
        f"I compared {store_title} at Shop Genie against the live market. "
        f"Best Match: {best['source']} at ${best['total_price']:.0f} ({best.get('shipping_note', 'Standard shipping')})"
        + (f" — saving you ${savings:.0f} over the next closest option." if savings > 0 else ".")
    )

    if not llm:
        return fallback

    budget_note = f"The shopper's max budget is ${max_price:.0f}." if max_price else "No strict budget was given."
    prompt = (
        f"Shopper question: {user_message}\n"
        f"{budget_note}\n"
        f"Compared offers (sorted lowest total price first): {json.dumps(offers[:4])}\n"
        "Write a concise 2-3 sentence shopping recommendation naming the Best Match, its price, "
        "why it beats the alternatives (price, shipping, or in-store convenience), and mention "
        "if any option exceeds the budget. Do NOT print raw .myshopify.com URLs — call our store 'Shop Genie'."
    )
    try:
        resp = await llm.ainvoke([
            SystemMessage(content="You are Shop Genie's helpful, objective AI shopping assistant."),
            HumanMessage(content=prompt),
        ])
        return str(resp.content).strip() or fallback
    except Exception as e:
        print(f"[LLM REPLY ERROR] {e}")
        return fallback


async def run_shopping_agent(
    conversation_id: str,
    shop_domain: str,
    user_message: str,
    context_product: str = "",
) -> Dict[str, Any]:
    history = _MEMORY.setdefault(conversation_id, [])
    history.append({"role": "user", "content": user_message})

    if re.fullmatch(r"(?:hello|hi|hey)[\s!?. ,]*", user_message.strip(), re.IGNORECASE):
        reply = "Hi there! Welcome to Shop Genie. What can I help you find today?"
        history.append({"role": "assistant", "content": reply})
        return {"conversation_id": conversation_id, "reply": reply, "best_match": None, "comparison": []}

    llm = _get_llm()
    parsed = await _parse_query(llm, user_message, context_product)
    search_term = parsed.search_query or user_message

    store_matches = await search_shopify_catalog(search_term, shop_domain=shop_domain)
    if not store_matches and "\nBudget:" in user_message:
        store_matches = await search_shopify_catalog(user_message.split("\nBudget:")[0], shop_domain=shop_domain)

    if not store_matches:
        reply = f"I couldn't find '{search_term}' in Shop Genie right now. Try searching for a product in our catalog (like headphones, a bedside lamp, or a skipping rope)."
        history.append({"role": "assistant", "content": reply})
        return {"conversation_id": conversation_id, "reply": reply, "best_match": None, "comparison": []}

    fields = dict(line.split(": ", 1) for line in user_message.splitlines()[1:] if ": " in line)
    amounts = re.findall(r"\d+(?:\.\d+)?", fields.get("Budget", "").replace(",", ""))
    minimum = 0
    if amounts and not re.search(r"\d+k", fields["Budget"], re.I):
        parsed.max_price = max(map(float, amounts))
        if len(amounts) == 2:
            minimum = min(map(float, amounts))
    preferences = " ".join(fields.get(k, "") for k in ("Material, style or color", "Room size"))
    terms = set(re.findall(r"[a-z]{3,}|\d+", preferences.lower())) - {
        "any", "and", "room", "preference", "specified", "above", "unspecified", "skip"
    }

    def rank(offer):
        price = offer["total_price"]
        words = set(re.findall(r"[a-z]{3,}|\d+", offer["title"].lower()))
        return (
            offer.get("in_stock") is False,
            parsed.max_price is not None and price > parsed.max_price,
            price < minimum,
            -len(words & terms),
            price,
        )

    top_store = min(store_matches, key=rank)
    try:
        competitor_offers = await search_competitor_market(top_store["title"]) if top_store["currency"] == "USD" else []
    except httpx.HTTPError:
        competitor_offers = []
    all_offers = [top_store] + competitor_offers
    all_offers.sort(key=rank)
    best = all_offers[0]
    for offer in all_offers:
        offer["is_best_match"] = (offer is best)

    if best.get("in_stock") is False:
        reply = "This match is currently sold out. Try another search."
    elif "\nBudget:" in user_message:
        reply = f"{best['source']} is my pick at {best['currency']} {best['total_price']:.2f}. Check any unconfirmed delivery costs and dimensions before ordering."
    else:
        reply = await _write_recommendation(llm, user_message, all_offers, best, parsed.max_price)
    history.append({"role": "assistant", "content": reply})

    return {
        "conversation_id": conversation_id,
        "reply": reply,
        "best_match": best,
        "comparison": all_offers,
        "parsed_intent": parsed.model_dump(),
    }