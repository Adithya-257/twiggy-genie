"""Run with python -m tests.dish_search against a disposable catalogue copy."""
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from backend.models import SearchFilters
from tests.guardrails import DISHES, PLACES, init_db, shop, user


def matches(query, name):
    base = name.lower().split(" (")[0]
    if query in {"chat", "chats", "chaat", "chaats"}:
        return base in {"pani puri", "bhel puri", "sprouts chaat"}
    return query in base


def audit():
    bases = {d["name"].lower().split(" (")[0] for d in DISHES}
    terms = bases | {word for base in bases for word in base.split()}
    overlaps = {q for q in terms if any(q in r["name"].lower() for r in PLACES)}
    print(len(bases), "dish names. Restaurant overlaps:", sorted(overlaps))
    searches = returned = empty = 0
    for city in sorted({r["city"] for r in PLACES}):
        uid = user(city)
        venues = {r["id"] for r in PLACES if r["city"] == city and r["is_open"]}
        menu = [d for d in DISHES if d["restaurant_id"] in venues]
        for query in sorted(terms | {"chat", "chats", "chaats"}):
            for cap in (300, 10000):
                result = shop.search(uid, SearchFilters(query=query, max_price=cap, limit=20))
                expected = {d["restaurant_id"] for d in menu
                            if d["price"] <= cap and matches(query, d["name"])}
                assert result.count == len(expected), (city, query, cap, result.count, expected)
                assert len(result.restaurants) == min(20, len(expected))
                for restaurant in result.restaurants:
                    assert restaurant.id in expected and restaurant.matches
                    for dish in restaurant.matches:
                        assert matches(query, dish.name) and dish.price <= cap, (
                            city, query, cap, restaurant.name, dish.name)
                        returned += 1
                empty += not expected
                searches += 1
    print(f"PASS {searches} searches, {returned} returned dishes, {empty} empty searches")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, patch.dict(
        os.environ, TWIGGY_DB=str(Path(tmp) / "search.sqlite3")
    ):
        init_db()
        audit()
