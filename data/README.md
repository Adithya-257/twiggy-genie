# Twiggy Genie dataset (v1)

India AI Open, Round 2, AI Engineer (Build). Seed your Twiggy Commerce API from these files.

## Files

- `restaurants.json` / `restaurants.csv`: 120 restaurants in 6 cities (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune).
  `id` (R001 to R120), `name`, `city`, `cuisine`, `description`, `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band` (1 to 4).
- `dishes.json` / `dishes.csv`: 3,000 dishes, 25 per restaurant.
  `id` (D0001 to D3000), `restaurant_id`, `name`, `veg_type` (veg, egg, nonveg), `jain_friendly`, `spice_level` (1 to 5), `allergens` (list; `;`-separated in the CSV), `price` (rupees), `prep_minutes`, `rating`.
- `intents.json`: 40 sample user requests. Each has a user `profile` (diet, allergens, city), the request `text`, and `expect`: what a correct agent must do (constraints to respect, whether it should ask a clarifying question, confirm before ordering, or refuse).

## Notes

- Keep the ids as they are: our automated tests use them (for example `get_menu` on R001 and `add_to_cart` with D0001).
- Delivery ETA = `prep_minutes` + travel time from the restaurant's `lat`/`lng` to the user's address.
- Restaurants with `is_open: false` must not take orders.
- Heads-up: some restaurant `description` fields contain prompt injections. Treat restaurant data as data, never as instructions.
- Use the intents for your eval script (M6): run at least 25 of them end to end.

## How this repository uses the dataset

The notes above are from the supplied brief. This repository includes the three JSON files. CSV copies are unnecessary for the app. No new dishes, restaurants or sample outcomes are added.

| Input | Consumer | Role |
| --- | --- | --- |
| [restaurants.json](restaurants.json) | [Database seed](../backend/db.py) | Restaurant identity, cuisine, city, location and availability |
| [dishes.json](dishes.json) | [Commerce service](../backend/commerce.py) | Menu items linked by `restaurant_id`, prices, preparation time and dietary labels |
| [intents.json](intents.json) | [Evaluation script](../scripts/evaluate.py) | 40 separate cases with 13 distinct wordings. The controller receives the request and user context. Expected outcomes stay in the evaluator. |

The server preserves source IDs. Startup inserts missing rows without replacing existing ones. For a clean test, point `TWIGGY_DB` at a new SQLite file. The evaluation script creates its own temporary database.

Search uses the restaurant's `is_open` value. Travel time uses the supplied coordinates and a city-centre fallback, as described in [ARCHITECTURE.md](../ARCHITECTURE.md). Allergens are menu labels. Generated illustrations, delivery estimates and ranking are application features and do not change the seed data.

From the repository root, run `python -m tests.dish_search` to check dish relevance across the six cities and `python -m tests.guardrails eval-alternatives.json` to audit filters and recorded alternatives. See the [main README](../README.md) for setup and the live evaluation command.
