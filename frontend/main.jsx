import React, { useState as state, useEffect as effect, useRef } from "react";
import { createRoot } from "react-dom/client";
import Markdown from "react-markdown";
import gfm from "remark-gfm";
import {
  Soup,
  MapPin,
  ChevronDown,
  Heart,
  ShoppingBag,
  Trash2,
  UserRound,
  ReceiptText,
  Sparkles,
  ArrowUp,
  Clock3,
  Star,
  Plus,
  Minus,
  X,
  Search,
  Leaf,
  SlidersHorizontal,
  Flame,
  Utensils,
  ArrowRight,
  Mic,
  Square,
  Volume2,
  VolumeX,
} from "lucide-react";
import { useVoice } from "./voice";
import "@fontsource-variable/nunito";
import "@fontsource-variable/quicksand";
import "./style.css";
import venuePhotos from "./venuePhotos";

function VenuePhoto({ id }) {
  const tile = venuePhotos[id] ?? 10;
  // The five rows of the generated contact sheet differ slightly in height.
  const centerY = [121, 354, 575, 797, 1014][Math.floor(tile / 4)];
  const centerX = [175, 526, 876, 1227][tile % 4];
  return (
    <div
      className="venue-photo"
      aria-hidden="true"
      data-photo={tile}
      style={{
        backgroundPosition: `${(100 * (centerX - 170)) / (1402 - 340)}% ${(100 * (centerY - 101)) / (1122 - 202)}%`,
      }}
    />
  );
}

const storage = sessionStorage;
const showcase = import.meta.env.MODE === "showcase";
const initial = {
  city: "Bengaluru",
  budget: 500,
  diet: "veg",
  allergens: ["peanut"],
};
const diets = {
  veg: "Vegetarian",
  nonveg: "All diets",
  jain: "Jain",
  eggetarian: "Eggetarian",
};
const read = (k) => JSON.parse(storage.getItem(k) || "[]");
async function api(path, body, method = body ? "POST" : "GET", signal) {
  if (showcase)
    return (await import("./showcase")).browse(path, body, method, initial);
  const res = await fetch("/api/" + path, {
    signal,
    method,
    headers: {
      Authorization: "Bearer " + storage.token,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });
  if (res.ok && path.endsWith("/stream"))
    return res.body.pipeThrough(new TextDecoderStream());
  const data = await res.json();
  if (res.status === 401 && !path.startsWith("auth/")) {
    throw Error(
      "This demo session expired. Reload and choose Retry as guest to start fresh.",
    );
  }
  if (!res.ok)
    throw Error(
      Array.isArray(data.detail)
        ? data.detail[0].msg
        : data.detail || "Request failed",
    );
  return data;
}
function photo(name) {
  return [
    /^$/,
    /dosa/i,
    /pani puri/i,
    /kadai paneer|paneer butter/i,
    /idli/i,
    /bhel/i,
    /gulab/i,
    /chicken biryani/i,
    /noodles/i,
    /paratha/i,
    /medu vada/i,
    /pav bhaji/i,
    /vada pav/i,
    /dal makhani/i,
    /brownie/i,
    /rasmalai/i,
    /custard/i,
    /chikki/i,
    /lemon rice/i,
    /chole/i,
    /fried rice/i,
    /manchurian/i,
    /chilli paneer/i,
    /jeera/i,
    /dabeli/i,
    /upma/i,
    /veg dum biryani|paneer biryani/i,
    /quinoa/i,
    /thali/i,
    /butter chicken/i,
    /chettinad/i,
    /kathi/i,
    /kung pao/i,
    /rogan/i,
  ].findIndex((re) => re.test(name));
}
function Food({ name }) {
  const i = photo(name);
  const tile = i >= 9 ? i - 9 : i;
  const columns = i >= 9 ? 5 : 3;
  const offset = 100 / (columns - 1);
  return i < 0 ? (
    <div className="art blank">
      <Utensils size={36} />
      {name.split(" (")[0]}
    </div>
  ) : (
    <div
      className={i >= 9 ? "art more" : "art"}
      style={{
        backgroundPosition:
          (tile % columns) * offset +
          "% " +
          Math.floor(tile / columns) * offset +
          "%",
      }}
    />
  );
}
function Drawer({ title, close, children }) {
  const ref = useRef();
  effect(() => {
    ref.current.showModal();
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = "";
    };
  }, []);
  return (
    <dialog
      className={title === "Ask Genie" ? "chat-drawer" : undefined}
      ref={ref}
      aria-label={title}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <section>
        <div className="row between mb-6">
          <h2>
            {title === "Ask Genie" && <Sparkles size={21} aria-hidden="true" />}
            {title}
          </h2>
          <button aria-label="Close" onClick={close}>
            <X />
          </button>
        </div>
        {children}
      </section>
    </dialog>
  );
}
function App() {
  const [restaurants, listVenues] = state(false);
  const [category, choose] = state("");
  const [p, profile] = state(initial),
    [cart, bag] = state({ items: [], total: 0 }),
    [list, results] = state([]),
    [busy, lock] = state(false),
    [err, error] = state(""),
    [ready, start] = state(false);
  const [panel, show] = state(""),
    [q, query] = state(""),
    [filter, setFilter] = state("All dishes"),
    [sort, sortBy] = state("Recommended"),
    [saved, save] = state(read("saved")),
    [menu, setMenu] = state(null);
  const [preview, review] = state(null),
    [extra, confirm] = state(false),
    [orders, track] = state(read("orders")),
    [draft, edit] = state(initial);
  const [messages, chat] = state([]),
    [input, type] = state(""),
    [status, progress] = state(""),
    [pending, ask] = state(false);
  const conversation = useRef(null);
  const voice = useVoice(type, panel);
  const open = (name) => {
    error("");
    show(name);
    if (name === "Preferences") edit(p);
  };
  const run = async (fn) => {
    if (busy) return;
    lock(true);
    error("");
    try {
      await fn();
    } catch (e) {
      error(e.message);
    } finally {
      lock(false);
      progress("");
    }
  };
  const reset = () => {
    storage.removeItem("token");
    storage.removeItem("account");
    storage.removeItem("orders");
    storage.removeItem("saved");
    location.reload();
  };
  const update = (o) =>
    track((old) => {
      const next = [o, ...old.filter((x) => x.order_id !== o.order_id)];
      storage.orders = JSON.stringify(next);
      return next;
    });
  effect(() => {
    run(async () => {
      if (!showcase && !storage.token)
        storage.token = (await api("eval/token", initial)).token;
      const [user, c, past] = await Promise.all([
        api("profile"),
        api("cart"),
        api("orders"),
      ]);
      track(past);
      profile(user);
      bag(c);
      start(true);
    });
  }, []);
  effect(() => {
    if (!ready) return;
    let active = true;
    results(null);
    const timer = setTimeout(
      () =>
        api("restaurants/search", {
          query: q.trim(),
          cuisine: category || null,
          limit: 20,
        })
          .then((r) => {
            if (!active) return;
            const dishes = r.restaurants.flatMap((r) =>
              r.matches.map((d) => ({
                ...d,
                restaurant_name: r.name,
                venue: r,
              })),
            );
            results(dishes);
          })
          .catch((e) => {
            if (active) {
              results([]);
              error(e.message);
            }
          }),
      180,
    );
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [ready, q, p, category]);
  effect(() => {
    const log = conversation.current;
    if (log) log.scrollTop = log.scrollHeight;
  }, [panel, messages, status, pending]);
  const latest = orders.find(
    (o) => !["CANCELLED", "DELIVERED"].includes(o.status),
  )?.order_id;
  effect(() => {
    if (!latest || panel !== "Ask Genie") return;
    const controller = new AbortController();
    async function watch() {
      const stream = await api(
        "orders/" + latest + "/stream",
        undefined,
        "GET",
        controller.signal,
      );
      const reader = stream.getReader();
      let buffer = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) return;
        buffer += value;
        const frames = buffer.split("\n\n");
        buffer = frames.pop();
        for (const frame of frames) update(JSON.parse(frame.slice(6)));
      }
    }
    watch().catch(() => {
      if (!controller.signal.aborted)
        error("Tracking disconnected. Open Orders to refresh.");
    });
    return () => controller.abort();
  }, [panel, latest]);
  effect(() => {
    if (panel !== "Orders") return;
    let active = true;
    const refresh = () =>
      api("orders")
        .then((v) => {
          if (active) {
            track(v);
            storage.orders = JSON.stringify(v);
          }
        })
        .catch((e) => {
          if (active) error(e.message);
        });
    refresh();
    const id = setInterval(refresh, 15000);
    return () => {
      active = false;
      clearInterval(id);
    };
  }, [panel]);
  const change = (d, quantity) =>
    run(async () => {
      bag(await api("cart/items", { dish_id: d.id, quantity, mode: "set" }));
      review(null);
      ask(false);
    });
  function step(d) {
    const n = cart.items.find((x) => x.id === d.id)?.quantity || 0;
    return (
      <div className="step row">
        {n > 0 && (
          <>
            <button
              disabled={busy}
              aria-label={"Decrease quantity of " + d.name}
              onClick={() => change(d, n - 1)}
            >
              <Minus size={16} />
            </button>
            {n}
          </>
        )}
        <button
          disabled={busy}
          aria-label={"Add " + d.name}
          onClick={() => change(d, n + 1)}
        >
          <Plus size={17} />
          {!n && "Add"}
        </button>
      </div>
    );
  }
  function send(text) {
    if (!text.trim() || busy || voice.listening) return;
    voice.stopSpeech();
    voice.clear();
    open("Ask Genie");
    type("");
    chat((m) => [...m, { user: true, text }]);
    progress("Thinking…");
    run(async () => {
      let buffer = "";
      const trace = [];
      const reader = (await api("chat/stream", { message: text })).getReader();
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += value;
        const chunks = buffer.split("\n\n");
        buffer = chunks.pop();
        for (const chunk of chunks) {
          const e = JSON.parse(chunk.slice(6));
          if (e.type === "tool_result") {
            const detail = e.ok
              ? e.count != null
                ? e.count + " restaurants"
                : e.cart
                  ? "₹" + e.cart.total
                  : e.order?.status || "Done"
              : "Rejected";
            trace.push(e.tool + " · " + detail);
          }
          if (e.type === "tool_start")
            progress(e.tool.replaceAll("_", " ") + "…");
          if (e.cart) bag(e.cart);
          if (e.order) update(e.order);
          if (e.type === "final") {
            chat((m) => [...m, { text: e.reply, options: e.options, trace }]);
            voice.speak(e.reply);
            ask(e.awaiting_confirmation);
            review(null);
            return;
          }
        }
      }
      throw Error("Connection interrupted. Check your cart before retrying.");
    });
  }
  const composer = (
    <form
      className="composer row"
      onSubmit={(e) => {
        e.preventDefault();
        send(input);
      }}
    >
      <Sparkles className="accent" />
      <input
        aria-label="Ask Genie"
        maxLength={2000}
        placeholder={voice.listening ? "Listening…" : "Try “Dosa under ₹300”"}
        readOnly={voice.listening}
        value={input}
        onChange={(e) => type(e.target.value)}
      />
      <button
        className="mic"
        type="button"
        disabled={busy || !ready}
        aria-pressed={voice.listening}
        aria-label={voice.micAction || "Voice input"}
        title={voice.micAction || "Transcribe audio with Groq"}
        onClick={() => {
          open("Ask Genie");
          voice.record(input);
        }}
      >
        {voice.listening ? <Square size={16} fill="currentColor" /> : <Mic />}
      </button>
      <button
        aria-label="Send"
        disabled={busy || !ready || voice.listening || !input.trim()}
      >
        <ArrowUp />
      </button>
    </form>
  );
  const choices = {
    "All dishes": Utensils,
    "Under 30 min": Clock3,
    "Under ₹200": ShoppingBag,
    "Top rated": Star,
    Spicy: Flame,
  };
  const filtered = (list || []).filter(
    (d) =>
      ({
        "All dishes": true,
        "Under 30 min": d.eta_minutes < 30,
        "Under ₹200": d.price < 200,
        "Top rated": d.rating >= 4.5,
        Spicy: d.spice_level >= 4,
      })[filter],
  );
  const hour = Number(
    new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Kolkata",
      hour: "2-digit",
      hourCycle: "h23",
    }).format(),
  );
  const [meal, match] =
    hour < 6
      ? ["Late-night picks", /noodles|dosa|brownie|puri/i]
      : hour < 11
        ? ["Breakfast picks", /idli|upma|dosa|paratha|vada/i]
        : hour < 16
          ? ["Lunch picks", /thali|rice|biryani|paneer|dal/i]
          : hour < 19
            ? ["Evening snacks", /puri|pav|chaat|dabeli|vada/i]
            : ["Dinner picks", /paneer|biryani|thali|dosa|chicken|dal/i];
  const previous = new Set(
    orders
      .filter((o) => o.status !== "CANCELLED")
      .flatMap((o) => o.items.map((d) => d.id)),
  );
  const rank = (d) =>
    previous.has(d.id) ? 0 : match.test(d.name) ? 1 : photo(d.name) < 0 ? 3 : 2;
  filtered.sort((a, b) =>
    sort === "Price: low first"
      ? a.price - b.price
      : sort === "Fastest"
        ? a.eta_minutes - b.eta_minutes
        : sort === "Rating"
          ? b.rating - a.rating
          : rank(a) - rank(b) || b.rating - a.rating,
  );
  const seen = new Set();
  const dishes = [[], []];
  for (const d of filtered) {
    const key = photo(d.name) < 0 ? d.name.split(" (")[0] : photo(d.name);
    dishes[Number(sort === "Recommended" && seen.has(key))].push(d);
    seen.add(key);
  }
  function showMenu(id) {
    run(async () => {
      setMenu(await api("restaurants/" + id + "/menu"));
      open("Menu");
    });
  }
  const groups = new Map();
  for (const d of filtered) {
    if (!groups.has(d.restaurant_id)) groups.set(d.restaurant_id, []);
    groups.get(d.restaurant_id).push(d);
  }
  function restaurantCard(items) {
    const r = items[0].venue;
    return (
      <article key={r.id}>
        <button className="restaurant" onClick={() => showMenu(r.id)}>
          <span className="sr-only">View menu for </span>
          <div className="dish-photo">
            <VenuePhoto id={r.id} />
          </div>
          <div className="info">
            <div className="row between">
              <strong>{r.name}</strong>
              <b className="rating">
                <Star size={12} fill="currentColor" />
                {r.rating}
              </b>
            </div>
            <small>
              {r.cuisine} · {r.distance_km} km
            </small>
            <div className="row between mt-3">
              <small>From ₹{Math.min(...items.map((d) => d.price))}</small>
              <span className="row">
                Menu <ArrowRight size={16} />
              </span>
            </div>
          </div>
        </button>
      </article>
    );
  }
  function card(d) {
    const liked = saved.some((x) => x.id === d.id);
    return (
      <article key={d.id}>
        <div className="dish-photo">
          <Food name={d.name} />
          {sort === "Recommended" && rank(d) < 2 && (
            <span className="meal-tag">
              {previous.has(d.id) ? "Ordered before" : meal}
            </span>
          )}
          <button
            className="like"
            aria-label={(liked ? "Unsave " : "Save ") + d.name}
            aria-pressed={liked}
            onClick={() => {
              const next = liked
                ? saved.filter((x) => x.id !== d.id)
                : [...saved, d];
              save(next);
              storage.saved = JSON.stringify(
                next.map(({ venue, ...dish }) => dish),
              );
            }}
          >
            <Heart size={18} fill={liked ? "currentColor" : "none"} />
          </button>
        </div>
        <div className="info">
          <div className="row between">
            <strong>
              <i className={d.veg_type} aria-hidden="true" />
              <span className="sr-only">
                {d.veg_type === "veg"
                  ? "Vegetarian"
                  : d.veg_type === "egg"
                    ? "Contains egg"
                    : "Non-vegetarian"}{" "}
              </span>
              {d.name}
            </strong>
            <b className="rating">
              <Star size={12} fill="currentColor" />
              {d.rating}
            </b>
          </div>
          <button className="venue" onClick={() => showMenu(d.restaurant_id)}>
            {d.restaurant_name}
          </button>
          <div className="row between mt-3">
            <b>₹{d.price}</b>
            <small className="row mr-auto">
              <Clock3 size={14} />
              {d.eta_minutes} min
            </small>
            {step(d)}
          </div>
        </div>
      </article>
    );
  }
  const count = cart.items.reduce((n, d) => n + d.quantity, 0);
  function viewCart() {
    review(null);
    open("Cart");
  }
  const alert = err && (
    <div role="alert">
      {err}
      <button aria-label="Dismiss error" onClick={() => error("")}>
        <X size={16} />
      </button>
    </div>
  );
  return (
    <>
      <a className="skip" href="#explore">
        Skip to food search
      </a>
      <header>
        <nav className="row">
          <a href="/" className="brand">
            <Soup />
            Twiggy<span>Genie</span>
          </a>
          <button className="location" onClick={() => open("Preferences")}>
            <MapPin />
            {p.city}
            <ChevronDown size={15} />
          </button>
          <div className="row ml-auto">
            <button aria-label="Saved" onClick={() => open("Saved")}>
              <Heart />
              <span>Saved</span>
            </button>
            {!showcase && (
              <>
                <button aria-label="Orders" onClick={() => open("Orders")}>
                  <ReceiptText />
                  <span>Orders</span>
                </button>
                <button
                  className="round"
                  aria-label="Account"
                  onClick={() => open("Account")}
                >
                  <UserRound />
                </button>
                {!storage.account && (
                  <button className="nav-login" onClick={() => open("Sign in")}>
                    Sign in
                  </button>
                )}
              </>
            )}
            <button
              className="primary"
              aria-label={"Cart " + count}
              onClick={viewCart}
            >
              <ShoppingBag />
              <span>Cart</span>
              {count}
            </button>
          </div>
        </nav>
      </header>
      <main>
        {!panel && alert}
        {!ready && err && <button onClick={reset}>Retry as guest</button>}
        <div className="hero">
          <div className="relative">
            {showcase ? (
              <span className="eyebrow">
                <Soup size={16} /> Menu preview
              </span>
            ) : (
              <button className="eyebrow" onClick={() => open("Ask Genie")}>
                <Sparkles size={16} /> Ask Genie <ArrowRight size={15} />
              </button>
            )}
            <h1>
              What are you <em>craving?</em>
            </h1>
            {showcase ? (
              <>
                <p>Browse local menus and build a sample cart.</p>
                <form
                  className="composer row"
                  onSubmit={(e) => {
                    e.preventDefault();
                    document.getElementById("explore").scrollIntoView();
                  }}
                >
                  <Search />
                  <input
                    type="search"
                    aria-label="Find food"
                    placeholder="Try masala dosa or chaat"
                    value={q}
                    onChange={(e) => query(e.target.value)}
                  />
                  <button aria-label="See results">
                    <ArrowRight />
                  </button>
                </form>
                <div className="row ideas">
                  {["Masala dosa", "Chaat", "Biryani"].map((t) => (
                    <button
                      key={t}
                      onClick={() => {
                        query(t);
                        choose("");
                        setFilter("All dishes");
                        document.getElementById("explore").scrollIntoView();
                      }}
                    >
                      {t}
                    </button>
                  ))}
                </div>
              </>
            ) : (
              <>
                <p>Tell me what sounds good. I’ll find it near you.</p>
                {composer}
                <div className="row ideas">
                  {[
                    "Masala dosa under ₹300",
                    "Best chaat",
                    "Something sweet",
                  ].map((t) => (
                    <button key={t} onClick={() => send(t)}>
                      {t}
                    </button>
                  ))}
                </div>
              </>
            )}
          </div>
        </div>
        <div className="row between heading" id="explore" tabIndex={-1}>
          <h2>Explore {p.city}</h2>
          <div className="view-switch row" role="group" aria-label="Browse by">
            <button
              aria-pressed={!restaurants}
              onClick={() => listVenues(false)}
            >
              Dishes
            </button>
            <button aria-pressed={restaurants} onClick={() => listVenues(true)}>
              Restaurants
            </button>
          </div>
          <label className="row search">
            <Search />
            <input
              type="search"
              value={q}
              onChange={(e) => query(e.target.value)}
              placeholder="Search dishes or restaurants"
              aria-label="Search dishes or restaurants"
            />
          </label>
        </div>
        <div className="row categories" role="group" aria-label="Cuisine">
          {[
            "",
            "South Indian",
            "North Indian",
            "Street Food",
            "Chinese",
            "Biryani",
            "Desserts",
            "Healthy",
            "Seafood",
          ].map((name) => (
            <button
              key={name}
              aria-pressed={category === name}
              onClick={() => choose(name)}
            >
              {name || "All cuisines"}
            </button>
          ))}
        </div>
        <div className="row filters">
          <button className="prefs" onClick={() => open("Preferences")}>
            <Leaf />
            {diets[p.diet]}
            <ChevronDown />
          </button>
          {Object.entries(choices).map(([name, Icon]) => (
            <button
              key={name}
              aria-pressed={filter === name}
              onClick={() => setFilter(name)}
            >
              <Icon />
              {name}
            </button>
          ))}
          <label className="row ml-auto">
            <SlidersHorizontal />
            <select
              aria-label="Sort matches"
              value={sort}
              onChange={(e) => sortBy(e.target.value)}
            >
              {["Recommended", "Fastest", "Price: low first", "Rating"].map(
                (x) => (
                  <option key={x}>{x}</option>
                ),
              )}
            </select>
          </label>
        </div>
        <span role="status" className="sr-only">
          {list
            ? restaurants
              ? groups.size + " restaurants"
              : filtered.length + " dishes"
            : "Searching"}
        </span>
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-5">
          {restaurants
            ? [...groups.values()].map(restaurantCard)
            : dishes.flat().map(card)}
        </div>
        {!list
          ? "Finding nearby dishes…"
          : !filtered.length && (
              <p>
                No matches for these filters.{" "}
                <button
                  onClick={() => {
                    choose("");
                    query("");
                    setFilter("All dishes");
                  }}
                >
                  Clear filters
                </button>
              </p>
            )}
        <footer>
          {!showcase && (
            <>
              <a href="/evaluate" className="underline">
                Test the MCP server
              </a>{" "}
              ·{" "}
            </>
          )}
          Simulated delivery · Illustrative photos · Allergen filters rely on
          menu labels only.
        </footer>
        {count > 0 && (
          <button className="primary cart-bar" onClick={viewCart}>
            <span aria-live="polite" aria-atomic="true">
              {count} {count === 1 ? "item" : "items"} · ₹{cart.total}
            </span>
            <span>
              View cart <ArrowRight size={18} />
            </span>
          </button>
        )}
        {!showcase && (
          <button
            className="floating"
            aria-label="Ask Genie chat"
            onClick={() => open("Ask Genie")}
          >
            <Sparkles />
            <span>Ask Genie</span>
          </button>
        )}
      </main>
      {panel && (
        <Drawer
          key={panel}
          title={
            panel === "Menu"
              ? menu.restaurant.name
              : panel === "Cart" && preview
                ? "Checkout"
                : panel
          }
          close={() => open("")}
        >
          {alert}
          {panel === "Saved" &&
            (saved.length
              ? saved.map(card)
              : "Tap a heart to save a dish for this session.")}
          {panel === "Menu" && (
            <>
              <VenuePhoto id={menu.restaurant.id} />
              <p>
                {menu.restaurant.cuisine} · ★ {menu.restaurant.rating} ·
                Illustrative photo
              </p>
              {count > 0 && (
                <button className="action" onClick={viewCart}>
                  View cart · ₹{cart.total}
                </button>
              )}
              {menu.dishes.map((d) => (
                <div className="line" key={d.id}>
                  {photo(d.name) >= 0 && (
                    <div className="thumb">
                      <Food name={d.name} />
                    </div>
                  )}
                  <div>
                    {d.name} · ₹{d.price}
                    <small>
                      {d.eta_minutes} min · {d.veg_type} ·{" "}
                      {d.allergens.join(", ") || "No allergens listed"}
                    </small>
                  </div>
                  {step(d)}
                </div>
              ))}
            </>
          )}
          {panel === "Cart" &&
            (!cart.items.length ? (
              "Your cart is empty. Add a dish to get started."
            ) : (
              <>
                {!preview && (
                  <div className="row between">
                    <strong>
                      {count} {count === 1 ? "item" : "items"}
                    </strong>
                    <button
                      className="remove-item"
                      disabled={busy}
                      onClick={() => {
                        if (
                          window.confirm("Remove all items from your cart?")
                        ) {
                          run(async () => {
                            bag(
                              await api(
                                "cart?revision=" + cart.revision,
                                undefined,
                                "DELETE",
                              ),
                            );
                            review(null);
                            ask(false);
                          });
                        }
                      }}
                    >
                      <Trash2 size={16} />
                      Clear cart
                    </button>
                  </div>
                )}
                {cart.items.map((d) => (
                  <div className="line" key={d.id}>
                    {photo(d.name) >= 0 && (
                      <div className="thumb">
                        <Food name={d.name} />
                      </div>
                    )}
                    <div>
                      {d.quantity} × {d.name}
                      <small>
                        {d.restaurant_name} · ₹{d.subtotal}
                      </small>
                      {!preview && (
                        <button
                          className="remove-item"
                          disabled={busy}
                          aria-label={"Remove " + d.name + " from cart"}
                          onClick={() => change(d, 0)}
                        >
                          Remove
                        </button>
                      )}
                    </div>
                    {!preview && step(d)}
                  </div>
                ))}
                <div className="line">
                  <b>Total ₹{cart.total}</b>
                  {cart.eta_minutes} min
                </div>
                <p>{p.address || p.city} · Simulated delivery</p>
                {showcase ? (
                  <p role="status">
                    Preview only. Checkout and AI ordering require the full app.
                  </p>
                ) : !preview ? (
                  <button
                    className="action"
                    disabled={busy}
                    onClick={() =>
                      run(async () => {
                        confirm(false);
                        review(await api("orders/preview", {}));
                      })
                    }
                  >
                    Review order
                  </button>
                ) : (
                  <>
                    <p role="status">
                      {extra
                        ? "This total exceeds ₹2,000. Confirm once more to continue."
                        : "Check your delivery details and total. No payment will be taken."}
                    </p>
                    <button
                      className="action"
                      disabled={busy}
                      onClick={() =>
                        run(async () => {
                          if (preview.requires_extra_confirmation && !extra) {
                            confirm(true);
                            return;
                          }
                          const o = await api("orders", {
                            confirmation_id: preview.confirmation_id,
                            confirm_high_total: extra,
                          });
                          update(o);
                          review(null);
                          ask(false);
                          open("Orders");
                          bag(await api("cart"));
                        })
                      }
                    >
                      {extra ? "Confirm again · " : "Place simulated order · "}₹
                      {preview.cart.total}
                    </button>
                    <button onClick={() => review(null)}>Back to cart</button>
                  </>
                )}
              </>
            ))}
          {panel === "Orders" && (
            <>
              <p>Last 20 simulated orders · Updates every 15 seconds</p>
              {!orders.length && "No orders yet."}
              {orders.map((o) => (
                <section key={o.order_id} className="order">
                  <strong
                    className={
                      o.status === "CANCELLED" ? "cancelled" : "success"
                    }
                  >
                    {o.status.replaceAll("_", " ")} · ₹{o.total}
                  </strong>
                  <small>{o.order_id}</small>
                  {o.items.map((d) => (
                    <div key={d.id}>
                      {d.quantity} × {d.name}
                    </div>
                  ))}
                  <p>{o.address}</p>
                  {["PLACED", "ACCEPTED", "PREPARING"].includes(o.status) && (
                    <>
                      <p>ETA {o.eta_minutes} min</p>
                      <button
                        onClick={() => {
                          if (window.confirm("Cancel this simulated order?"))
                            run(async () =>
                              update(
                                await api(
                                  "orders/" + o.order_id + "/cancel",
                                  {},
                                ),
                              ),
                            );
                        }}
                      >
                        Cancel order
                      </button>
                    </>
                  )}
                </section>
              ))}
            </>
          )}
          {panel === "Ask Genie" && (
            <>
              <div
                className="conversation"
                ref={conversation}
                tabIndex={0}
                role="region"
                aria-label="Conversation"
              >
                <div className="bubble">
                  What would you like to eat in {p.city}? Speak or type in
                  English or Hinglish.
                  <button
                    className="example"
                    disabled={busy || voice.listening}
                    onClick={() =>
                      type("Ek masala dosa 300 ke andar order karo")
                    }
                  >
                    “Ek masala dosa 300 ke andar order karo”
                  </button>
                </div>
                {messages.map((m, i) => (
                  <div className={"bubble " + (m.user ? "mine" : "")} key={i}>
                    {m.trace?.length > 0 && (
                      <details className="trace">
                        <summary>{m.trace.length} MCP tool calls</summary>
                        {m.trace.map((step, index) => (
                          <div key={index}>{step}</div>
                        ))}
                      </details>
                    )}
                    {m.options?.length ? (
                      <div className="picks">
                        <strong>Menu matches</strong>
                        {m.options.map((d, i) => (
                          <div key={i} className="pick">
                            <strong>
                              {i + 1}. {d.quantity > 1 && d.quantity + " × "}
                              {d.name}
                            </strong>
                            <b>₹{d.price * (d.quantity || 1)}</b>
                            <span>{d.restaurant}</span>
                            <small>
                              ★ {d.rating}/5 · {d.eta_minutes} min · Spice{" "}
                              {d.spice_level}/5
                            </small>
                          </div>
                        ))}
                        <small>
                          Try “Order the first one” or “Select the last one”.
                        </small>
                        <small>Allergen filters use menu labels only.</small>
                      </div>
                    ) : (
                      <Markdown
                        components={{
                          table: ({ children }) => (
                            <div
                              className="table-scroll"
                              role="region"
                              aria-label="Scrollable comparison"
                              tabIndex={0}
                            >
                              <table>{children}</table>
                            </div>
                          ),
                        }}
                        remarkPlugins={[gfm]}
                        skipHtml
                        allowedElements={[
                          "p",
                          "strong",
                          "em",
                          "ol",
                          "ul",
                          "li",
                          "br",
                          "table",
                          "thead",
                          "tbody",
                          "td",
                          "th",
                          "tr",
                          "code",
                        ]}
                      >
                        {m.text}
                      </Markdown>
                    )}
                    {!m.user && (
                      <button
                        className="read"
                        disabled={voice.listening}
                        onClick={() => voice.speak(m.text, true)}
                      >
                        <Volume2 size={15} />
                        Read aloud
                      </button>
                    )}
                  </div>
                ))}
                {status && <p aria-live="polite">{status}</p>}
                {pending && (
                  <button
                    className="action"
                    disabled={busy || voice.listening}
                    onClick={() => send("yes")}
                  >
                    Confirm simulated order
                  </button>
                )}
              </div>
              <div className="chat-controls">
                {orders[0] && (
                  <button
                    className="mb-2"
                    onClick={() => open("Orders")}
                    aria-live="polite"
                  >
                    Order #{orders[0].order_id.slice(0, 6)} ·{" "}
                    {orders[0].status.replaceAll("_", " ")} <ArrowRight />
                  </button>
                )}
                {count > 0 && (
                  <button className="primary w-full mb-2" onClick={viewCart}>
                    <ShoppingBag />
                    View cart · {count} {count === 1 ? "item" : "items"} · ₹
                    {cart.total}
                  </button>
                )}
                <div className="voice-tools">
                  <select
                    aria-label="Speech language"
                    value={voice.locale}
                    disabled={voice.listening}
                    onChange={(e) => voice.setLocale(e.target.value)}
                  >
                    <option value="en-IN">English (India)</option>
                    <option value="hi-IN">Hindi / Hinglish</option>
                  </select>
                  <button
                    aria-pressed={voice.auto}
                    onClick={() => voice.toggle(!voice.auto)}
                  >
                    {voice.auto ? <Volume2 /> : <VolumeX />}Voice replies
                  </button>
                  {voice.speaking && (
                    <button onClick={voice.stopSpeech}>Stop</button>
                  )}
                </div>
                {voice.micAction === "Stop & transcribe" && (
                  <button className="discard-audio" onClick={voice.stop}>
                    Discard recording
                  </button>
                )}
                <small role="status" className="voice-note">
                  {voice.notice ||
                    "Mic audio goes to Groq for transcription. Review before sending."}
                </small>
                {composer}
              </div>
            </>
          )}
          {panel === "Account" && (
            <>
              <div className="identity">
                <UserRound />
                <div>
                  <strong>{storage.account || "Browsing as a guest"}</strong>
                  <small>
                    {p.city} · {diets[p.diet]} · ₹{p.budget} budget
                  </small>
                </div>
              </div>
              <button className="action" onClick={() => open("Preferences")}>
                Preferences & delivery
              </button>
              {storage.account ? (
                <button onClick={reset}>Sign out</button>
              ) : (
                <>
                  <p>
                    Signing in switches to your account’s cart. Guest items and
                    history won’t transfer.
                  </p>
                  <button className="action" onClick={() => open("Sign in")}>
                    Sign in
                  </button>
                  <button
                    className="switch-auth"
                    onClick={() => open("Create account")}
                  >
                    Create account
                  </button>
                </>
              )}
            </>
          )}
          {["Sign in", "Create account"].includes(panel) && (
            <form
              className="fields"
              onSubmit={(e) => {
                e.preventDefault();
                const data = Object.fromEntries(new FormData(e.target));
                run(async () => {
                  const signup = panel === "Create account";
                  const r = await api(
                    "auth/" + (signup ? "signup" : "login"),
                    signup ? { ...p, ...data } : data,
                  );
                  storage.token = r.token;
                  storage.account = data.email;
                  storage.orders = "[]";
                  storage.saved = "[]";
                  location.reload();
                });
              }}
            >
              <p>
                {panel === "Sign in"
                  ? "Welcome back. Sign in to see your orders and preferences."
                  : "Save your preferences and return to your orders anytime."}{" "}
                Guest items stay separate.
              </p>
              <label>
                Email
                <input
                  required
                  name="email"
                  type="email"
                  autoComplete="email"
                  placeholder="you@example.com"
                />
              </label>
              <label>
                Password
                <input
                  required
                  name="password"
                  type="password"
                  minLength={8}
                  placeholder="At least 8 characters"
                  autoComplete={
                    panel === "Sign in" ? "current-password" : "new-password"
                  }
                />
              </label>
              {panel === "Create account" && (
                <p>
                  Uses current preferences · {p.city} · {diets[p.diet]} · ₹
                  {p.budget}
                </p>
              )}
              <button className="action" disabled={busy}>
                {panel}
              </button>
              <button
                type="button"
                className="switch-auth"
                disabled={busy}
                onClick={() =>
                  open(panel === "Sign in" ? "Create account" : "Sign in")
                }
              >
                {panel === "Sign in"
                  ? "New here? Create an account"
                  : "Already registered? Sign in"}
              </button>
            </form>
          )}
          {panel === "Preferences" && (
            <form
              className="fields"
              onSubmit={(e) => {
                e.preventDefault();
                run(async () => {
                  profile(await api("profile", draft, "PUT"));
                  bag(await api("cart"));
                  save([]);
                  storage.saved = "[]";
                  chat([]);
                  ask(false);
                  open("");
                });
              }}
            >
              <label>
                Delivery city
                <select
                  value={draft.city}
                  onChange={(e) =>
                    edit({
                      ...draft,
                      city: e.target.value,
                      lat: null,
                      lng: null,
                      address: "",
                    })
                  }
                >
                  {[
                    "Bengaluru",
                    "Chennai",
                    "Delhi",
                    "Hyderabad",
                    "Mumbai",
                    "Pune",
                  ].map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </label>
              {!showcase && (
                <label>
                  Delivery address
                  <input
                    maxLength={500}
                    value={draft.address || ""}
                    onChange={(e) =>
                      edit({ ...draft, address: e.target.value })
                    }
                  />
                </label>
              )}
              <label>
                Diet
                <select
                  value={draft.diet}
                  onChange={(e) => edit({ ...draft, diet: e.target.value })}
                >
                  {Object.entries(diets).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Budget (₹)
                <input
                  type="number"
                  min="1"
                  max="100000"
                  required
                  value={draft.budget}
                  onChange={(e) => edit({ ...draft, budget: e.target.value })}
                />
              </label>
              <fieldset>
                <legend>Exclude allergens</legend>
                {[
                  "peanut",
                  "tree_nut",
                  "dairy",
                  "gluten",
                  "soy",
                  "egg",
                  "shellfish",
                ].map((a) => (
                  <label key={a}>
                    <input
                      type="checkbox"
                      checked={draft.allergens.includes(a)}
                      onChange={(e) =>
                        edit({
                          ...draft,
                          allergens: e.target.checked
                            ? [...draft.allergens, a]
                            : draft.allergens.filter((x) => x !== a),
                        })
                      }
                    />
                    {a.replace("_", " ")}
                  </label>
                ))}
              </fieldset>
              <p>
                Saving clears your cart, conversation and saved dishes. Allergen
                filters use menu labels only.
              </p>
              <button className="action" disabled={busy}>
                Save preferences
              </button>
            </form>
          )}
        </Drawer>
      )}
    </>
  );
}
function Evaluation() {
  const [token, setToken] = state(""),
    [notice, setNotice] = state(""),
    [busy, setBusy] = state(false);
  const endpoint = location.origin + "/mcp";
  async function issue() {
    setBusy(true);
    setToken("");
    setNotice("");
    try {
      const response = await fetch("/api/eval/token", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(initial),
      });
      if (!response.ok) throw Error();
      const data = await response.json();
      if (!data.token) throw Error();
      setToken(data.token);
      setNotice("Fresh account ready. Keep this token private.");
    } catch {
      setNotice("Could not create a session. Check service health and retry.");
    } finally {
      setBusy(false);
    }
  }
  async function copy(text, label) {
    try {
      await navigator.clipboard.writeText(text);
      setNotice(label + " copied.");
    } catch {
      setNotice("Clipboard unavailable. Select the field and copy manually.");
    }
  }
  return (
    <main className="eval-guide">
      <a href="/" className="brand">
        <Soup /> Twiggy<span>Genie</span>
      </a>
      <h1>Test the MCP server</h1>
      <p>
        Use MCP Inspector in proxy mode with Streamable HTTP. Each test account
        has its own cart. All orders are simulated.
      </p>
      <div className="row gap-4 flex-wrap">
        <a href="/">Open storefront</a>
        <a href="/health">Service health</a>
        <a href="/docs">API docs</a>
        <a href="https://github.com/Adithya-257/twiggy-genie#evaluation-and-regression-tests">
          Evaluation report
        </a>
      </div>
      <section>
        <h2>1. Connect a client</h2>
        <label>
          Server URL
          <input readOnly value={endpoint} onFocus={(e) => e.target.select()} />
        </label>
        <button className="primary" onClick={() => copy(endpoint, "URL")}>
          Copy URL
        </button>
        <p>Bengaluru · Vegetarian · Exclude peanuts · ₹500 budget</p>
        <button className="primary" disabled={busy} onClick={issue}>
          {busy
            ? "Creating…"
            : token
              ? "Create another account"
              : "Create test account"}
        </button>
        {token && (
          <>
            <label>
              Authorization header value
              <input
                readOnly
                type="password"
                value={"Bearer " + token}
                onFocus={(e) => e.target.select()}
              />
            </label>
            <button
              className="primary"
              onClick={() => copy("Bearer " + token, "Header value")}
            >
              Copy Bearer value
            </button>
            <button
              className="underline ml-3"
              onClick={() => copy(token, "Token")}
            >
              Copy token only
            </button>
          </>
        )}
        <p role="status">{notice}</p>
        <p>
          For a custom profile, use <code>POST /api/eval/token</code> in the API
          docs. If the demo restarts, create a fresh token and reconnect.
        </p>
      </section>
      <section>
        <h2>2. Try all eight tools</h2>
        <ol>
          {[
            [
              "search_restaurants",
              'Use {"query":"masala dosa","max_price":300}.',
            ],
            [
              "get_menu",
              "Pass restaurant_id from a search result. Choose a matching dish.",
            ],
            ["add_to_cart", "Pass its dish_id, quantity 1 and max_total 300."],
            ["view_cart", "Check the item, total and ETA."],
            [
              "preview_order",
              "Show the preview and wait for approval. Keep the confirmation_id private.",
            ],
            [
              "place_order",
              "Only after approval, use the confirmation_id. Above ₹2,000 ask again before setting confirm_high_total.",
            ],
            ["track_order", "Use the returned order_id."],
            [
              "cancel_order",
              "Use the same order_id before dispatch. Track again to verify cancellation.",
            ],
          ].map(([name, desc]) => (
            <li key={name}>
              <code>{name}</code> {desc}
            </li>
          ))}
        </ol>
      </section>
    </main>
  );
}
createRoot(document.getElementById("root")).render(
  !showcase && location.pathname === "/evaluate" ? <Evaluation /> : <App />,
);
