"""Exercise a running Twiggy service using a new, isolated demo account."""
import argparse
import asyncio
from html.parser import HTMLParser
from urllib.parse import urlsplit

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

TOOLS = {"search_restaurants", "get_menu", "view_cart", "add_to_cart",
         "preview_order", "place_order", "track_order", "cancel_order"}


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = []

    def handle_starttag(self, tag, attrs):
        path = dict(attrs).get({"script": "src", "link": "href"}.get(tag), "")
        if path.startswith("/assets/"):
            self.paths.append(path)


def check(ok, description):
    if not ok:
        raise RuntimeError(description)
    print("PASS", description)


async def run(url, checkout=False):
    parsed = urlsplit(url)
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    ):
        raise ValueError("Use an HTTPS origin or a local development server")
    async with httpx.AsyncClient(base_url=url, timeout=45, trust_env=False) as client:
        html = (await client.get("/")).raise_for_status().text
        assets = Assets()
        assets.feed(html)
        check(any(p.endswith(".js") for p in assets.paths), "frontend entry point")
        for path in assets.paths:
            asset = (await client.get(path)).raise_for_status()
            check(asset.content and "text/html" not in asset.headers.get("content-type",""), path)
        health = (await client.get("/health")).raise_for_status().json()
        check(health.get("restaurants")==120 and health.get("dishes")==3000, "catalogue counts")
        check((await client.get("/api/cart")).status_code==401, "anonymous cart denied")
        profile = {"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":500}
        token = (await client.post("/api/eval/token",json=profile)).raise_for_status().json()["token"]
        client.headers["Authorization"] = "Bearer " + token
        async with streamable_http_client(url+"/mcp",http_client=client) as (read,write,_):
            async with ClientSession(read,write) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
                check({t.name for t in tools} == TOOLS and all(t.inputSchema and t.outputSchema for t in tools),
                      "eight authenticated MCP tool schemas")
                async def call(name, **args):
                    result = await session.call_tool(name,args)
                    check(not result.isError and result.structuredContent is not None, name)
                    return result.structuredContent

                found = await call("search_restaurants",query="masala dosa",max_price=300)
                venue = found["restaurants"][0]
                dish = venue["matches"][0]
                menu = await call("get_menu", restaurant_id=venue["id"])
                check(any(d["id"] == dish["id"] for d in menu["dishes"]), "dish belongs to menu")
                check(dish["veg_type"]=="veg" and "peanut" not in dish["allergens"]
                      and dish["price"]<=300,"profile and price filters")
                cart = await call("add_to_cart",dish_id=dish["id"],quantity=1)
                check(await call("view_cart") == cart, "cart matches edit")
                preview = await call("preview_order")
                check(preview["cart"]==cart and bool(preview["confirmation_id"]), "preview matches cart")
                if checkout:
                    check(cart["total"] == dish["price"] <= 300 and len(cart["items"]) == 1
                          and cart["items"][0]["id"] == dish["id"], "approved single-dish test order")
                    order = await call("place_order", confirmation_id=preview["confirmation_id"])
                    tracked = await call("track_order", order_id=order["order_id"])
                    check(tracked["total"] == cart["total"] and tracked["order_id"] == order["order_id"],
                          "tracked the simulated order")
                    cancelled = await call("cancel_order", order_id=order["order_id"])
                    check(cancelled["status"] == "CANCELLED", "cancellation confirmed")
                    check((await call("track_order", order_id=order["order_id"]))["status"] == "CANCELLED",
                          "cancelled status persisted")
                    check(not (await call("view_cart"))["items"], "empty cart after checkout")
                    return
                await call("add_to_cart",dish_id=dish["id"],quantity=0,mode="set")
                check(not (await call("view_cart"))["items"],"test cart emptied without checkout")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url",nargs="?",default="http://127.0.0.1:8000")
    parser.add_argument("--checkout",action="store_true",
                        help="Approve one simulated vegetarian test order up to INR 300, then cancel it")
    args=parser.parse_args()
    asyncio.run(run(args.url.rstrip("/"), args.checkout))
