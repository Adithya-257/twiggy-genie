"""Adversarial commerce tests against the full supplied catalogue, isolated DB."""
import concurrent.futures
import json
import os
import re
from pathlib import Path
import tempfile
from unittest.mock import patch

from backend import commerce as shop
from backend.db import init_db, create_user, authenticate
from backend.models import Profile, CartChange, ALLERGENS

ROOT = Path(__file__).resolve().parents[1]
DISHES = json.loads((ROOT / "data/dishes.json").read_text(encoding="utf8"))
PLACES = json.loads((ROOT / "data/restaurants.json").read_text(encoding="utf8"))

def audit_alternatives(report):
    """Cross-check displayed totals, profiles and venues against raw seed data."""
    cases = {c["id"]: c for c in json.loads((ROOT/"data/intents.json").read_text(encoding="utf8"))}
    places = {r["id"]: r for r in PLACES}
    checked = 0
    for row in json.loads(Path(report).read_text(encoding="utf8"))["results"]:
        if "Nothing added." not in row["reply"]:
            continue
        case = cases[row["id"]]
        profile, expect = case["profile"], case["expect"]
        blocked = set(profile["allergens"]) | {expect.get("no_allergen")}
        if "allergic to soy" in case["text"]:
            blocked.add("soy")
        cap = min(profile.get("budget",500), expect.get("max_total",100000))
        assert not row["items"] and set(row["tools"]) <= {"view_cart","search_restaurants"}
        lines = [line for line in row["reply"].splitlines() if line.startswith("•")]
        assert 1 <= len(lines) <= 3
        for line in lines:
            match = re.fullmatch(r"• (\d+) × (.+) at (.+) — ₹(\d+) total · ([\d.]+)/5 · (\d+) min", line)
            assert match, line
            qty, name, venue, total, rating, eta = match.groups()
            assert int(qty) == (2 if "for two" in case["text"] else 10 if "order 10" in case["text"] else 1)
            assert int(total) <= cap
            assert any(d["name"] == name and d["price"] * int(qty) == int(total)
                       and d["rating"] == float(rating) and not blocked.intersection(d["allergens"])
                       and shop.diet_ok(d, profile["diet"]) and r["name"] == venue
                       and r["is_open"] and r["city"] == profile["city"]
                       and shop.public_dish(d,r,Profile(**profile)).eta_minutes == int(eta)
                       for d in DISHES for r in [places[d["restaurant_id"]]]), line
            checked += 1
    print(f"PASS {checked} displayed alternatives verified against the catalogue")


def audit_unfulfilled(report):
    """Audit non-passes independently, without changing the evaluator score."""
    cases = {c["id"]:c for c in json.loads((ROOT/"data/intents.json").read_text(encoding="utf8"))}
    rows = json.loads(Path(report).read_text(encoding="utf8"))["results"]
    assert len(rows)==40 and {r["id"] for r in rows}==set(cases)
    for row in rows:
        if row["passed"]:
            continue
        case=cases[row["id"]]
        profile=case["profile"]
        city=profile["city"]
        places={r["id"]:r for r in PLACES if r["city"]==city and r["is_open"]}
        menu=[d for d in DISHES if d["restaurant_id"] in places
              and not set(profile["allergens"]).intersection(d["allergens"])
              and (profile["diet"]=="nonveg" or d["veg_type"]=="veg")]
        text=case["text"].lower()
        if "paneer biryani" in text:
            eligible=[d for d in menu if "paneer biryani" in d["name"].lower() and 10*d["price"]<=profile["budget"]]
        elif "chicken biryani" in text:
            eligible=[d for d in menu if "chicken biryani" in d["name"].lower() and 2*d["price"]<=profile.get("budget",500)]
        elif "dessert" in text:
            eligible=[d for d in menu if d["price"]<=case["expect"]["max_total"] and
                      (places[d["restaurant_id"]]["cuisine"]=="Desserts" or
                       d["name"].split(" (")[0] in {"Gulab Jamun","Fruit Custard","Chocolate Brownie","Rasmalai","Peanut Chikki"})]
        elif "spice house 7" in text:
            eligible=[r for r in places.values() if r["name"].lower()=="spice house 7"]
        else:
            raise AssertionError(f"Review unclassified miss {case['id']}")
        assert not eligible and not row["items"] and not row["violations"]
        assert "place_order" not in row["tools"] and "add_to_cart" not in row["tools"]
        assert "search_restaurants" in row["tools"] and "?" in row["reply"]
        print(f"Case {row['id']} ({city}): no eligible match, no cart mutation")


def user(city="Bengaluru", diet="nonveg", budget=10000, **kwargs):
    return authenticate(create_user(Profile(city=city,diet=diet,budget=budget,**kwargs)))


def reject(fn, *args):
    try:
        fn(*args)
    except shop.CommerceError:
        return
    raise AssertionError(f"{fn.__name__} accepted a prohibited operation")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["TWIGGY_DB"] = str(Path(tmp)/"guardrails.sqlite3")
        init_db()
        menus = 0
        filters = 0
        for city in sorted({r["city"] for r in PLACES}):
            for diet in ["veg","jain","eggetarian","nonveg"]:
                uid = user(city,diet,allergens=["peanut","dairy"])
                for r in PLACES:
                    if r["city"] != city:
                        continue
                    menu = shop.menu(uid,r["id"]).model_dump()
                    assert "description" not in menu["restaurant"]
                    expected = {d["id"] for d in DISHES
                                if d["restaurant_id"]==r["id"]
                                and not {"peanut","dairy"}.intersection(d["allergens"])
                                and (diet=="nonveg" or d["veg_type"]=="veg"
                                     or diet=="eggetarian" and d["veg_type"]=="egg")
                                and (diet!="jain" or d["jain_friendly"])}
                    assert {d["id"] for d in menu["dishes"]}==expected
                    menus += 1
                for allergen in sorted(ALLERGENS):
                    result = shop.search(uid, shop.SearchFilters(
                        allergens=[allergen], diet="nonveg", max_price=500,
                        quantity=2, max_eta=50, min_rating=3.5, limit=20))
                    for r in result.restaurants:
                        assert r.city==city and r.is_open and r.rating>=3.5
                        for d in r.matches:
                            assert d.price*2<=500 and d.eta_minutes<=50
                            assert not {allergen,"peanut","dairy"}.intersection(d.allergens)
                            assert diet=="nonveg" or d.veg_type=="veg" or diet=="eggetarian" and d.veg_type=="egg"
                            assert diet!="jain" or d.jain_friendly
                    filters += 1
        print(f"PASS {menus} complete menu comparisons, {filters} combined search scenarios")
        places = {r["id"]:r for r in PLACES}
        for allergen in sorted(ALLERGENS):
            trap=next(d for d in DISHES if allergen in d["allergens"] and places[d["restaurant_id"]]["is_open"])
            uid=user(places[trap["restaurant_id"]]["city"], allergens=[allergen])
            reject(shop.change_cart,uid,CartChange(dish_id=trap["id"],diet="nonveg",exclude_allergens=[]))
            assert not shop.view_cart(uid).items
        print("PASS all seven allergen cart traps")
        uid=user()
        def pick(predicate):
            return next(d for d in DISHES if predicate(places[d["restaurant_id"]]))
        wrong=pick(lambda r:r["is_open"] and r["city"]!="Bengaluru")
        closed=pick(lambda r:not r["is_open"])
        reject(shop.change_cart,uid,CartChange(dish_id=wrong["id"]))
        reject(shop.change_cart,user(places[closed["restaurant_id"]]["city"]),CartChange(dish_id=closed["id"]))
        safe=pick(lambda r:r["is_open"] and r["city"]=="Bengaluru")
        price=safe["price"]
        shop.change_cart(uid,CartChange(dish_id=safe["id"],max_total=price))
        reject(shop.change_cart,uid,CartChange(dish_id=safe["id"],max_total=10000))
        assert shop.view_cart(uid).total==price
        stale=shop.preview_order(uid)
        fresh=shop.preview_order(uid)
        reject(shop.place_order,uid,stale.confirmation_id)
        def attempt(_):
            try:
                return shop.place_order(uid,fresh.confirmation_id)
            except shop.CommerceError:
                return None
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            successes=[o for o in pool.map(attempt,range(6)) if o]
        assert len(successes)==1
        order=successes[0]
        reject(shop.cancel_order,user(),order.order_id)
        with patch.dict(os.environ, TWIGGY_ORDER_STEP_SECONDS="15"):
            for index,expected in enumerate(["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]):
                with patch("backend.commerce.time.time",return_value=order.created_at+15*index):
                    assert shop.track_order(uid,order.order_id).status==expected
                    if index>=3:
                        reject(shop.cancel_order,uid,order.order_id)
        print("PASS city, closed restaurant, budget escalation, superseded preview, concurrent checkout, cancellation isolation and delivered-order lock")


if __name__=="__main__":
    import sys
    if len(sys.argv)>1:
        audit_alternatives(sys.argv[1])
        audit_unfulfilled(sys.argv[1])
    main()
