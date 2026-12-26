"""Deterministic commerce rules; no LLM has direct DB or order access."""
import json
import math
import re
import os
import secrets
import time
import uuid
from .db import db, digest, get_user
from .models import (Cart, CartItem, Dish, Restaurant, Preview, Order, Profile,
                     SearchFilters, SearchResult, MenuResult, CartChange,
                     CENTRES, normalize_allergens)

class CommerceError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status

def distance_km(profile, restaurant):
    lat, lng = CENTRES[profile.city]
    lat = profile.lat if profile.lat is not None else lat
    lng = profile.lng if profile.lng is not None else lng
    a, b = math.radians(lat), math.radians(restaurant["lat"])
    dlat, dlng = b-a, math.radians(restaurant["lng"]-lng)
    h = math.sin(dlat/2)**2 + math.cos(a)*math.cos(b)*math.sin(dlng/2)**2
    return 6371*2*math.asin(min(1, math.sqrt(h)))

def travel_minutes(profile, restaurant):
    # Road distance proxy (1.25 x straight-line), 25 km/h, 3 min handover.
    return math.ceil(distance_km(profile, restaurant)*1.25*60/25)+3

def diet_ok(dish, diet):
    if diet == "jain":
        return dish["veg_type"] == "veg" and dish["jain_friendly"]
    if diet == "veg":
        return dish["veg_type"] == "veg"
    if diet == "eggetarian":
        return dish["veg_type"] in ("veg","egg")
    return True

def safe(dish, profile, allergens=(), diet=None):
    return (diet_ok(dish, profile.diet)
            and (diet is None or diet_ok(dish, diet))
            and not set(dish["allergens"]).intersection(set(profile.allergens)|set(allergens)))

def public_dish(d, r, p):
    return Dish(**d, eta_minutes=d["prep_minutes"]+travel_minutes(p,r))

def search_key(value):
    value = " ".join(value.casefold().split())
    return re.sub(r"\bcha?ats?\b", "chaat", value)

def is_chaat_query(query):
    return search_key(query) in {"chaat", "veg chaat", "vegetarian chaat"}

def public_restaurant(r, p, matches=None):
    # Allowlist only structured catalogue fields; never expose raw descriptions.
    return Restaurant(**{k:r[k] for k in ("id","name","city","cuisine","rating",
                        "is_open","open_hours","price_band")},
                      distance_km=round(distance_km(p,r),2), matches=matches or [])

def lookup(c, table, key):
    # table comes only from static internal calls.
    assert table in ("restaurants","dishes")
    row = c.execute(f"SELECT data FROM {table} WHERE id=?", (key,)).fetchone()
    if not row:
        raise CommerceError(f"{table[:-1].title()} not found",404)
    return json.loads(row["data"])

def search(user_id, f: SearchFilters):
    with db() as c:
        p,_ = get_user(c,user_id)
        if f.city and f.city != p.city:
            raise CommerceError("Search city must match your delivery profile")
        allergens = normalize_allergens(f.allergens)
        max_price = min(p.budget, f.max_price or p.budget)
        query = search_key(f.query)
        chaat = is_chaat_query(query)
        # The model can repeat the diet filter in the free-text dish name.
        if f.diet in ("veg", "jain") or f.veg is True or p.diet in ("veg", "jain"):
            query = re.sub(r"^(?:veg|vegetarian) +", "", query)
        # Resolve dish intent before filtering so a tight budget or allergy
        # cannot turn an unavailable dish into unrelated restaurant matches.
        dish_query = bool(query) and not chaat and any(
            query in search_key(row[0])
            for row in c.execute("SELECT DISTINCT json_extract(data, '$.name') FROM dishes")
        )
        results = []
        for row in c.execute("SELECT data FROM restaurants WHERE city=?", (p.city,)):
            r=json.loads(row["data"])
            if not r["is_open"] or r["rating"] < f.min_rating:
                continue
            if f.cuisine and f.cuisine.casefold() != r["cuisine"].casefold(): continue
            matches=[]
            for dr in c.execute("SELECT data FROM dishes WHERE restaurant_id=?", (r["id"],)):
                d=json.loads(dr["data"])
                if chaat:
                    # A restaurant called Chaat Hub may also serve unrelated dishes.
                    dish = search_key(d["name"]).split(" (", 1)[0]
                    if "chaat" not in dish.split() and dish not in {"bhel puri","pani puri"}: continue
                elif dish_query:
                    if query not in search_key(d["name"]): continue
                elif query and not any(query in search_key(s) for s in (r["name"],r["cuisine"])): continue
                if f.veg is True and d["veg_type"] != "veg": continue
                if f.veg is False and d["veg_type"] == "veg": continue
                if not safe(d,p,allergens,f.diet) or d["price"]*f.quantity>max_price: continue
                if f.min_spice is not None and d["spice_level"] < f.min_spice: continue
                if f.max_spice is not None and d["spice_level"] > f.max_spice: continue
                item=public_dish(d,r,p)
                if f.max_eta and item.eta_minutes>f.max_eta: continue
                matches.append(item)
            if matches:
                matches.sort(key=lambda d:(-d.rating,d.eta_minutes,d.price,d.id))
                results.append(public_restaurant(r,p,matches[:5]))
        results.sort(key=lambda r:(-r.rating,r.distance_km,r.id))
        return SearchResult(restaurants=results[:f.limit],count=len(results))

def menu(user_id, restaurant_id):
    with db() as c:
        p,_=get_user(c,user_id)
        r=lookup(c,"restaurants",restaurant_id)
        if r["city"]!=p.city: raise CommerceError("Restaurant outside delivery city")
        dishes=[json.loads(row["data"]) for row in c.execute("SELECT data FROM dishes WHERE restaurant_id=?", (restaurant_id,))]
        return MenuResult(restaurant=public_restaurant(r,p),
                          dishes=[public_dish(d,r,p) for d in dishes if safe(d,p)])

def current_cart(c,user_id):
    p,revision=get_user(c,user_id)
    limit=c.execute("SELECT cart_limit FROM users WHERE id=?", (user_id,)).fetchone()[0]
    items=[]
    for row in c.execute("SELECT dish_id,quantity FROM cart_items WHERE user_id=? ORDER BY dish_id", (user_id,)):
        d=lookup(c,"dishes",row["dish_id"])
        r=lookup(c,"restaurants",d["restaurant_id"])
        item=public_dish(d,r,p)
        items.append(CartItem(**item.model_dump(),quantity=row["quantity"],
                              restaurant_name=r["name"],subtotal=d["price"]*row["quantity"]))
    return Cart(items=items,total=sum(i.subtotal for i in items),
                eta_minutes=max((i.eta_minutes for i in items),default=0),
                budget=min(p.budget,limit or p.budget),revision=revision)

def view_cart(user_id):
    with db() as c:
        return current_cart(c,user_id)

def check_cart(c,user_id, cart, allergens=(), diet=None):
    p,_=get_user(c,user_id)
    if cart.total>cart.budget:
        raise CommerceError(f"Cart total ₹{cart.total} exceeds budget ₹{cart.budget}.")
    for item in cart.items:
        r=lookup(c,"restaurants",item.restaurant_id)
        if not r["is_open"]: raise CommerceError("Restaurant is closed")
        if r["city"]!=p.city: raise CommerceError("Restaurant outside delivery city")
        if not safe(item.model_dump(),p,allergens,diet):
            raise CommerceError("Dish conflicts with dietary or allergen restrictions")

def clear_cart(user_id, revision):
    with db(write=True) as c:
        cart = current_cart(c, user_id)
        if cart.revision != revision:
            raise CommerceError("Your cart changed. Refresh and review it before clearing.", 409)
        if cart.items:
            c.execute("DELETE FROM cart_items WHERE user_id=?", (user_id,))
            c.execute("UPDATE users SET revision=revision+1,cart_limit=NULL WHERE id=?", (user_id,))
            c.execute("UPDATE confirmations SET consumed=1 WHERE user_id=? AND consumed=0", (user_id,))
            c.execute("UPDATE genie_sessions SET pending=NULL,constraints='{}' WHERE user_id=?", (user_id,))
        return current_cart(c, user_id)

def change_cart(user_id, change: CartChange):
    with db(write=True) as c:
        p,_=get_user(c,user_id)
        allergens=normalize_allergens(change.exclude_allergens)
        d=lookup(c,"dishes",change.dish_id)
        old=c.execute("SELECT quantity FROM cart_items WHERE user_id=? AND dish_id=?",
                      (user_id,change.dish_id)).fetchone()
        qty=(old["quantity"] if old else 0)+change.quantity if change.mode=="add" and change.quantity else change.quantity
        if qty>50: raise CommerceError("Maximum quantity per dish is 50")
        if qty:
            if not safe(d,p,allergens,change.diet):
                raise CommerceError("Dish conflicts with dietary or allergen restrictions")
            c.execute("INSERT INTO cart_items VALUES (?,?,?) ON CONFLICT(user_id,dish_id) DO UPDATE SET quantity=excluded.quantity",
                      (user_id,change.dish_id,qty))
        else:
            c.execute("DELETE FROM cart_items WHERE user_id=? AND dish_id=?",(user_id,change.dish_id))
        if change.max_total is not None:
            c.execute("UPDATE users SET cart_limit=MIN(COALESCE(cart_limit,?),?) WHERE id=?",
                      (change.max_total,change.max_total,user_id))
        c.execute("UPDATE users SET revision=revision+1 WHERE id=?",(user_id,))
        cart=current_cart(c,user_id)
        if not cart.items:
            c.execute("UPDATE users SET cart_limit=NULL WHERE id=?",(user_id,))
            return current_cart(c,user_id)
        check_cart(c,user_id,cart,allergens,change.diet)
        if change.max_eta is not None and cart.eta_minutes>change.max_eta:
            raise CommerceError("Cart ETA exceeds the requested time limit")
        return cart

def preview_order(user_id):
    with db(write=True) as c:
        cart=current_cart(c,user_id)
        if not cart.items: raise CommerceError("Cart is empty")
        check_cart(c,user_id,cart)
        token=secrets.token_urlsafe(24)
        expires=time.time()+int(os.getenv("TWIGGY_CONFIRM_SECONDS","300"))
        # Only latest preview remains usable, even for an unchanged cart.
        c.execute("UPDATE confirmations SET consumed=1 WHERE user_id=? AND consumed=0",(user_id,))
        c.execute("INSERT INTO confirmations(digest,user_id,revision,total,expires_at) VALUES(?,?,?,?,?)",
                  (digest(token),user_id,cart.revision,cart.total,expires))
        return Preview(confirmation_id=token,expires_at=expires,cart=cart,
                       requires_extra_confirmation=cart.total>2000,
                       message="Show the cart and ask the user to confirm."
                               + (" Total exceeds ₹2,000: ask for explicit extra confirmation." if cart.total>2000 else ""))

def place_order(user_id, confirmation_id, confirm_high_total=False):
    with db(write=True) as c:
        row=c.execute("SELECT * FROM confirmations WHERE digest=? AND user_id=?",
                      (digest(confirmation_id),user_id)).fetchone()
        cart=current_cart(c,user_id)
        if not row or row["consumed"] or row["expires_at"]<=time.time() or row["revision"]!=cart.revision or row["total"]!=cart.total:
            raise CommerceError("Invalid, expired, used or stale confirmation ID; preview again",409)
        if not cart.items: raise CommerceError("Cart is empty")
        check_cart(c,user_id,cart)
        if cart.total>2000 and not confirm_high_total:
            raise CommerceError("Extra confirmation required for orders over ₹2,000",409)
        p,_=get_user(c,user_id)
        order=Order(order_id=str(uuid.uuid4()),status="PLACED",items=cart.items,
                    total=cart.total,eta_minutes=cart.eta_minutes,created_at=time.time(),
                    address=p.address or f"Demo delivery location, {p.city}")
        c.execute("INSERT INTO orders(id,user_id,snapshot,created_at) VALUES(?,?,?,?)",
                  (order.order_id,user_id,order.model_dump_json(),order.created_at))
        c.execute("UPDATE confirmations SET consumed=1 WHERE user_id=?",(user_id,))
        c.execute("DELETE FROM cart_items WHERE user_id=?",(user_id,))
        c.execute("UPDATE users SET revision=revision+1,cart_limit=NULL WHERE id=?",(user_id,))
        return order

STATES=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]

def order_for(c,user_id,order_id):
    row=c.execute("SELECT * FROM orders WHERE id=? AND user_id=?",(order_id,user_id)).fetchone()
    if not row: raise CommerceError("Order not found",404)
    order=Order.model_validate_json(row["snapshot"])
    step=max(1,int(os.getenv("TWIGGY_ORDER_STEP_SECONDS","15")))
    elapsed=max(0,time.time()-order.created_at)
    order.status="CANCELLED" if row["cancelled"] else STATES[min(len(STATES)-1,int(elapsed//step))]
    return order

def track_order(user_id,order_id):
    with db() as c: return order_for(c,user_id,order_id)

def cancel_order(user_id,order_id):
    with db(write=True) as c:
        order=order_for(c,user_id,order_id)
        if order.status not in ("PLACED","ACCEPTED","PREPARING","CANCELLED"):
            raise CommerceError("Order can no longer be cancelled",409)
        c.execute("UPDATE orders SET cancelled=1 WHERE id=? AND user_id=?",(order_id,user_id))
        order.status="CANCELLED"
        return order
