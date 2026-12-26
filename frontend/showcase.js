const centres = {
  Bengaluru: [12.9716, 77.5946],
  Mumbai: [19.076, 72.8777],
  Delhi: [28.6139, 77.209],
  Hyderabad: [17.385, 78.4867],
  Chennai: [13.0827, 80.2707],
  Pune: [18.5204, 73.8567],
};
function distance(venue) {
  const [lat, lng] = centres[venue.city],
    rad = Math.PI / 180;
  const a =
    Math.sin(((lat - venue.lat) * rad) / 2) ** 2 +
    Math.cos(lat * rad) *
      Math.cos(venue.lat * rad) *
      Math.sin(((lng - venue.lng) * rad) / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(a));
}
let catalogue,
  profile,
  items = [];
function cart() {
  return {
    items,
    total: items.reduce((s, d) => s + d.subtotal, 0),
    eta_minutes: Math.max(0, ...items.map((d) => d.eta_minutes)),
    revision: 0,
  };
}
export async function browse(path, body, method, initial) {
  if (!catalogue) catalogue = fetch("/catalogue.json").then((r) => r.json());
  const { venues, dishes } = await catalogue;
  profile ??= initial;
  if (path === "profile") {
    if (method === "PUT") {
      profile = { ...body, budget: Number(body.budget) };
      items = [];
    }
    return profile;
  }
  if (path === "orders" && !body) return [];
  if (path.startsWith("cart?") && method === "DELETE") {
    items = [];
    return cart();
  }
  if (path === "cart") return cart();
  const menus = new Map(
    venues
      .filter((v) => v.city === profile.city)
      .map((v) => {
        const km = distance(v);
        return [
          v.id,
          {
            ...v,
            distance_km: km.toFixed(2),
            travel: Math.ceil(km * 3) + 3,
            matches: [],
          },
        ];
      }),
  );
  for (const d of dishes) {
    const v = menus.get(d.restaurant_id);
    if (
      !v ||
      d.price > profile.budget ||
      d.allergens.some((a) => profile.allergens.includes(a))
    )
      continue;
    if (
      (profile.diet === "veg" && d.veg_type !== "veg") ||
      (profile.diet === "jain" && (!d.jain_friendly || d.veg_type !== "veg")) ||
      (profile.diet === "eggetarian" && d.veg_type === "nonveg")
    )
      continue;
    v.matches.push({
      ...d,
      restaurant_name: v.name,
      eta_minutes: d.prep_minutes + v.travel,
    });
  }
  if (path === "restaurants/search") {
    const q = body.query.trim().toLowerCase();
    const chaat = /^cha?ats?$/.test(q);
    const dishQuery = dishes.some((d) => d.name.toLowerCase().includes(q));
    const restaurants = [];
    for (const v of menus.values()) {
      if (body.cuisine && v.cuisine !== body.cuisine) continue;
      v.matches = v.matches.filter((d) =>
        chaat
          ? /chaat|pani puri|bhel puri/i.test(d.name)
          : dishQuery
            ? d.name.toLowerCase().includes(q)
            : [v.name, v.cuisine].some((t) => t.toLowerCase().includes(q)),
      );
      if (v.matches.length) restaurants.push(v);
    }
    return { restaurants };
  }
  if (path.endsWith("/menu")) {
    const restaurant = menus.get(path.split("/")[1]);
    return { restaurant, dishes: restaurant.matches };
  }
  if (path === "cart/items") {
    const d = [...menus.values()]
      .flatMap((v) => v.matches)
      .find((d) => d.id === body.dish_id);
    const next = items.filter((item) => item.id !== body.dish_id);
    if (body.quantity) {
      if (!d) throw Error("This dish is unavailable with your filters.");
      next.push({
        ...d,
        quantity: body.quantity,
        subtotal: d.price * body.quantity,
      });
    }
    if (next.reduce((s, d) => s + d.subtotal, 0) > profile.budget)
      throw Error("This would exceed your selected budget.");
    items = next;
    return cart();
  }
  throw Error("This feature requires the full app.");
}
