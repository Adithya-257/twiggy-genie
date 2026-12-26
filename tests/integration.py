"""Run with python -m tests.integration (starts an isolated local server)."""
import asyncio
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

ROOT=Path(__file__).resolve().parents[1]
EXPECTED={"search_restaurants","get_menu","add_to_cart","view_cart","preview_order","place_order","track_order","cancel_order"}
checks=0

def check(condition,label):
    global checks
    if not condition: raise AssertionError(label)
    checks+=1
    print("PASS",label,flush=True)

async def run(url, test_db):
    async with httpx.AsyncClient(trust_env=False,base_url=url) as h:
        async def token(diet="veg",allergens=None,budget=500):
            response=await h.post("/api/eval/token",json={"diet":diet,"allergens":allergens or [],"city":"Bengaluru","budget":budget})
            response.raise_for_status()
            return response.json()["token"]
        def headers(t): return {"Authorization":"Bearer "+t}
        t=await token(allergens=["peanut"])
        other=await token()
        diner=await token(diet="nonveg")
        async def browse(query,price):
            response=await h.post("/api/restaurants/search",headers=headers(diner),
                                  json={"query":query,"max_price":price,"limit":20})
            response.raise_for_status()
            return response.json()["restaurants"]
        dosas=[d for r in await browse("Dosa",300) for d in r["matches"]]
        check(dosas and all("dosa" in d["name"].lower() and d["price"]<=300 for d in dosas),
              "Dosa under 300 matches dishes only, including for unrestricted diners")
        venue=await browse("Dosa Junction 97",300)
        check(len(venue)==1 and any("Butter Chicken" in d["name"] for d in venue[0]["matches"]),
              "explicit restaurant search still returns its other dishes")
        check(t!=other,"fresh eval users")
        check((await h.get("/api/cart")).status_code==401,"REST denies unauthenticated")
        unauth=await h.post("/mcp",json={"jsonrpc":"2.0","id":1,"method":"tools/list"},headers={"Accept":"application/json, text/event-stream"})
        check(unauth.status_code==401,"MCP denies unauthenticated")
        check((await h.get("/health")).json()=={"status":"ok","restaurants":120,"dishes":3000},"complete seed")
        auth={"email":"demo@example.test","password":"CorrectHorse7","city":"Bengaluru","diet":"veg"}
        signup=await h.post("/api/auth/signup",json=auth)
        check(signup.status_code==201,"signup")
        login=await h.post("/api/auth/login",json={"email":auth["email"],"password":auth["password"]})
        check(login.status_code==200,"login")
        check((await h.post("/api/auth/login",json={"email":auth["email"],"password":"wrong"})).status_code==401,"incorrect password rejected")
        async with httpx.AsyncClient(trust_env=False,headers=headers(t)) as mc:
            async with streamable_http_client(url+"/mcp",http_client=mc) as (read,write,_):
                async with ClientSession(read,write) as s:
                    await s.initialize()
                    tools=(await s.list_tools()).tools
                    check({x.name for x in tools}==EXPECTED and all(x.outputSchema for x in tools),"8 typed MCP tools over HTTP")
                    async def call(name,args=None,error=False):
                        res=await s.call_tool(name,args or {})
                        check(bool(res.isError)==error,name+(" rejects invalid input" if error else " succeeds"))
                        return res.structuredContent
                    result=await call("search_restaurants",{"max_price":300,"max_eta":30,"min_spice":4})
                    candidates=[(r,d) for r in result["restaurants"] for d in r["matches"]]
                    check(bool(candidates),"spicy affordable fast search has matches")
                    check(all(d["veg_type"]=="veg" and "peanut" not in d["allergens"] and d["price"]<=300 and d["eta_minutes"]<=30 and d["spice_level"]>=4 for r,d in candidates),"search enforces filters")
                    r,d=candidates[0]
                    check(all("description" not in r for r,_ in candidates),"untrusted descriptions excluded")
                    await call("get_menu",{"restaurant_id":r["id"]})
                    await call("add_to_cart",{"dish_id":"D0002"},error=True)
                    # An allergen trap from this city's original data.
                    restaurants=json.loads((ROOT/"data/restaurants.json").read_text())
                    city_open={x["id"] for x in restaurants if x["city"]=="Bengaluru" and x["is_open"]}
                    dishes=json.loads((ROOT/"data/dishes.json").read_text())
                    allergen=next(x for x in dishes if x["restaurant_id"] in city_open and x["veg_type"]=="veg" and "peanut" in x["allergens"] and x["price"]<=500)
                    await call("add_to_cart",{"dish_id":allergen["id"]},error=True)
                    cart=await call("add_to_cart",{"dish_id":d["id"],"max_total":300})
                    check(cart["total"]==d["price"],"server-calculated total")
                    check((await h.get("/api/cart",headers=headers(other))).json()["items"]==[],"cart isolation")
                    await call("add_to_cart",{"dish_id":d["id"],"quantity":50},error=True)
                    check((await call("view_cart"))["total"]==d["price"],"failed change rolled back")
                    await call("place_order",{"confirmation_id":"fake"},error=True)
                    p=await call("preview_order")
                    stolen=await h.post("/api/orders",headers=headers(other),json={"confirmation_id":p["confirmation_id"]})
                    check(stolen.status_code==409,"confirmation bound to owner")
                    await call("add_to_cart",{"dish_id":d["id"],"quantity":1,"mode":"set"})
                    await call("place_order",{"confirmation_id":p["confirmation_id"]},error=True)
                    p=await call("preview_order")
                    with sqlite3.connect(test_db) as temp:
                        temp.execute("UPDATE confirmations SET expires_at=0")
                    temp.close()
                    await call("place_order",{"confirmation_id":p["confirmation_id"]},error=True)
                    check((await call("view_cart"))["total"]==d["price"],"expired preview leaves cart intact")
                    p=await call("preview_order")
                    o=await call("place_order",{"confirmation_id":p["confirmation_id"]})
                    check(o["status"]=="PLACED" and o["total"]==d["price"],"order snapshot")
                    await call("place_order",{"confirmation_id":p["confirmation_id"]},error=True)
                    check((await call("view_cart"))["items"]==[],"placed order clears cart")
                    check((await h.get("/api/orders/"+o["order_id"],headers=headers(other))).status_code==404,"order isolation")
                    check((await h.get("/api/orders",headers=headers(other))).json()==[], "order history isolation")
                    check((await h.get("/api/orders",headers=headers(t))).json()[0]["order_id"]==o["order_id"], "owner history")
                    check((await h.get("/api/orders/"+o["order_id"]+"/stream",headers=headers(other))).status_code==404, "stream isolation")
                    await call("track_order",{"order_id":o["order_id"]})
                    cancelled=await call("cancel_order",{"order_id":o["order_id"]})
                    check(cancelled["status"]=="CANCELLED","cancel state")
        jain=await token(diet="jain",budget=1000)
        jain_bad=next(x for x in dishes if x["restaurant_id"] in city_open and x["veg_type"]=="veg" and not x["jain_friendly"])
        check((await h.post("/api/cart/items",headers=headers(jain),json={"dish_id":jain_bad["id"]})).status_code==400,"Jain restriction enforced")
        closed_ids={r["id"] for r in restaurants if r["city"]=="Bengaluru" and not r["is_open"]}
        if closed_ids:
            closed=next(x for x in dishes if x["restaurant_id"] in closed_ids and x["veg_type"]=="veg")
            check((await h.post("/api/cart/items",headers=headers(jain if closed["jain_friendly"] else other),json={"dish_id":closed["id"]})).status_code==400,"closed restaurant rejected")
        injection=(await h.get("/api/restaurants/R007/menu",headers=headers(other))).json()
        check("description" not in injection["restaurant"],"specific injected restaurant text excluded")
        high=await token(budget=10000)
        item=next(x for x in dishes if x["restaurant_id"] in city_open and x["veg_type"]=="veg" and x["price"]>=100)
        qty=2000//item["price"]+1
        res=await h.post("/api/cart/items",headers=headers(high),json={"dish_id":item["id"],"quantity":qty})
        check(res.status_code==200,"high-value cart")
        preview=(await h.post("/api/orders/preview",headers=headers(high))).json()
        check(preview["requires_extra_confirmation"],"high total flagged")
        data={"confirmation_id":preview["confirmation_id"]}
        check((await h.post("/api/orders",headers=headers(high),json=data)).status_code==409,"high total needs extra consent")
        data["confirm_high_total"]=True
        check((await h.post("/api/orders",headers=headers(high),json=data)).status_code==200,"explicit high total consent accepted")
        owner=await token(budget=10000)
        second=await token(budget=10000)
        for who in (owner,second):
            first=(await h.post("/api/cart/items",headers=headers(who),json={"dish_id":item["id"]})).json()
        another=next(x for x in dishes if x["restaurant_id"] in city_open and x["veg_type"]=="veg" and x["id"]!=item["id"])
        full=(await h.post("/api/cart/items",headers=headers(owner),json={"dish_id":another["id"]})).json()
        old=(await h.post("/api/orders/preview",headers=headers(owner))).json()
        check((await h.delete("/api/cart",headers=headers(owner),params={"revision":full["revision"]-1})).status_code==409,"stale clear rejected")
        cleared=(await h.delete("/api/cart",headers=headers(owner),params={"revision":full["revision"]})).json()
        check(len(full["items"])==2 and cleared["items"]==[] and cleared["total"]==0,"clear all dishes")
        check((await h.get("/api/cart",headers=headers(second))).json()==first,"clear isolated to owner")
        check((await h.post("/api/orders",headers=headers(owner),json={"confirmation_id":old["confirmation_id"]})).status_code==409,"cleared preview rejected")
        print(f"\n{checks} checks passed.")

def main():
    with tempfile.TemporaryDirectory() as tmp:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0)); port=sock.getsockname()[1]
        url=f"http://127.0.0.1:{port}"
        env={**os.environ,"TWIGGY_DB":str(Path(tmp)/"test.sqlite3"),"TWIGGY_PUBLIC_URL":url}
        log=Path(tmp)/"server.log"
        with log.open("w") as f:
            proc=subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--host","127.0.0.1","--port",str(port)],cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT)
            try:
                for _ in range(100):
                    try:
                        if httpx.get(url+"/health",trust_env=False,timeout=1).status_code==200: break
                    except httpx.HTTPError: pass
                    if proc.poll() is not None: raise RuntimeError("Server exited")
                    time.sleep(.1)
                else: raise RuntimeError("Server did not start")
                asyncio.run(run(url,env["TWIGGY_DB"]))
            except Exception:
                print(log.read_text()[-5000:])
                raise
            finally:
                proc.terminate()
                proc.wait(timeout=10)
if __name__=="__main__": main()
