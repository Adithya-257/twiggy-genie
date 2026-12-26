import { readFileSync } from "node:fs";
import tailwind from "@tailwindcss/vite";
export default {
  plugins: [
    tailwind(),
    {
      name: "preview-catalogue",
      apply: (_, env) => env.mode === "showcase",
      generateBundle() {
        const read = (name) =>
          JSON.parse(
            readFileSync(
              new URL("../data/" + name + ".json", import.meta.url),
              "utf8",
            ),
          );
        const venues = read("restaurants")
          .filter((r) => r.is_open)
          .map(({ id, name, city, cuisine, rating, lat, lng }) => ({
            id,
            name,
            city,
            cuisine,
            rating,
            lat,
            lng,
          }));
        const ids = new Set(venues.map((r) => r.id));
        const dishes = read("dishes").filter((d) => ids.has(d.restaurant_id));
        this.emitFile({
          type: "asset",
          fileName: "catalogue.json",
          source: JSON.stringify({ venues, dishes }),
        });
      },
    },
  ],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
};
