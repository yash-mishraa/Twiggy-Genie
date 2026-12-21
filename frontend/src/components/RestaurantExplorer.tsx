"use client";

import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, Clock, MapPin, RefreshCw, Search, Star, Store } from "lucide-react";
import { fetchRestaurantMenu, fetchRestaurants } from "@/lib/api";
import { Dish, DishSummary, Restaurant } from "@/lib/types";
import { DishCard } from "./DishCard";

const CITIES = ["", "Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

interface RestaurantExplorerProps {
  onAddDish: (dishId: string) => Promise<void>;
}

export function RestaurantExplorer({ onAddDish }: RestaurantExplorerProps) {
  const [city, setCity] = useState("");
  const [cuisine, setCuisine] = useState("");
  const [openOnly, setOpenOnly] = useState(false);
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selected, setSelected] = useState<Restaurant | null>(null);
  const [menuDishes, setMenuDishes] = useState<Dish[]>([]);
  const [menuLoading, setMenuLoading] = useState(false);
  const [addingDishId, setAddingDishId] = useState<string | null>(null);

  const [refreshTick, setRefreshTick] = useState(0);

  useEffect(() => {
    let active = true;
    fetchRestaurants({
      city: city || undefined,
      cuisine: cuisine.trim() || undefined,
      is_open: openOnly ? true : undefined,
      limit: 24,
    })
      .then((data) => {
        if (!active) return;
        setRestaurants(data.items);
        setTotal(data.total);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load restaurants");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [city, cuisine, openOnly, refreshTick]);

  const loadRestaurants = useCallback(() => {
    setLoading(true);
    setError(null);
    setRefreshTick((t) => t + 1);
  }, []);

  const openMenu = async (restaurant: Restaurant) => {
    setSelected(restaurant);
    setMenuLoading(true);
    setError(null);
    try {
      const data = await fetchRestaurantMenu(restaurant.id);
      setMenuDishes(data.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load menu");
    } finally {
      setMenuLoading(false);
    }
  };

  const handleAdd = async (dishId: string) => {
    setAddingDishId(dishId);
    try {
      await onAddDish(dishId);
    } finally {
      setAddingDishId(null);
    }
  };

  if (selected) {
    const asSummaries: DishSummary[] = menuDishes.map((d) => ({
      dish_id: d.id,
      name: d.name,
      restaurant_id: selected.id,
      restaurant_name: selected.name,
      city: selected.city,
      cuisine: selected.cuisine,
      restaurant_rating: selected.rating,
      is_open: selected.is_open,
      veg_type: d.veg_type,
      jain_friendly: d.jain_friendly,
      spice_level: d.spice_level,
      allergens: d.allergens,
      price: d.price,
      prep_minutes: d.prep_minutes,
      rating: d.rating,
      estimated_eta_minutes: null,
    }));

    return (
      <section className="flex-1 overflow-y-auto p-4 sm:p-6 bg-slate-50">
        <div className="max-w-4xl mx-auto space-y-5">
          <button
            type="button"
            onClick={() => setSelected(null)}
            className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900 min-h-[44px]"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to restaurants
          </button>

          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="flex items-center gap-2.5">
                <h2 className="text-xl font-bold text-slate-900">{selected.name}</h2>
                <span
                  className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                    selected.is_open
                      ? "bg-emerald-50 text-emerald-700"
                      : "bg-slate-100 text-slate-600"
                  }`}
                >
                  {selected.is_open ? "Open" : "Closed"}
                </span>
              </div>
              <p className="text-sm text-slate-600 mt-1">
                {selected.cuisine} • {selected.city} • {"₹".repeat(selected.price_band)}
              </p>
              <p className="text-xs text-slate-500 mt-2">{selected.description}</p>
            </div>
            <div className="flex items-center gap-3 text-xs text-slate-600">
              <span className="inline-flex items-center gap-1 bg-slate-100 px-2.5 py-1 rounded-full font-medium">
                <Star className="h-3.5 w-3.5 text-amber-500 fill-amber-500" />
                {selected.rating.toFixed(1)}
              </span>
              <span className="inline-flex items-center gap-1 bg-slate-100 px-2.5 py-1 rounded-full">
                <Clock className="h-3.5 w-3.5 text-slate-500" />
                {selected.open_hours}
              </span>
            </div>
          </div>

          {menuLoading ? (
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {Array.from({ length: 6 }).map((_, idx) => (
                <div
                  key={idx}
                  className="h-44 rounded-xl bg-white border border-slate-200 animate-pulse"
                />
              ))}
            </div>
          ) : (
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {asSummaries.map((dish) => (
                <DishCard
                  key={dish.dish_id}
                  dish={dish}
                  onAdd={handleAdd}
                  adding={addingDishId === dish.dish_id}
                />
              ))}
            </div>
          )}
        </div>
      </section>
    );
  }

  return (
    <section className="flex-1 overflow-y-auto p-4 sm:p-6 bg-slate-50">
      <div className="max-w-5xl mx-auto space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold text-slate-900">Explore Restaurants</h2>
            <p className="text-xs text-slate-500">
              Showing {restaurants.length} of {total} restaurants
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filter by city"
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 min-h-[40px]"
            >
              <option value="">All cities</option>
              {CITIES.filter(Boolean).map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>

            <div className="relative">
              <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="search"
                aria-label="Filter by cuisine"
                value={cuisine}
                onChange={(e) => setCuisine(e.target.value)}
                placeholder="Cuisine (e.g. South Indian)"
                className="rounded-xl border border-slate-200 bg-white pl-8 pr-3 py-2 text-xs text-slate-800 min-h-[40px] w-48"
              />
            </div>

            <label className="inline-flex items-center gap-1.5 text-xs text-slate-700 bg-white border border-slate-200 rounded-xl px-3 py-2 min-h-[40px] cursor-pointer">
              <input
                type="checkbox"
                checked={openOnly}
                onChange={(e) => setOpenOnly(e.target.checked)}
                className="rounded border-slate-300 text-orange-500"
              />
              Open now
            </label>
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-xl bg-rose-50 border border-rose-200 px-4 py-3 text-xs text-rose-700 flex items-center justify-between gap-3"
          >
            <span>{error}</span>
            <button
              type="button"
              onClick={() => void loadRestaurants()}
              className="inline-flex items-center gap-1 font-semibold underline shrink-0"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Retry
            </button>
          </div>
        )}

        {loading ? (
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
            {Array.from({ length: 6 }).map((_, idx) => (
              <div
                key={idx}
                className="h-36 rounded-2xl bg-white border border-slate-200 animate-pulse"
              />
            ))}
          </div>
        ) : restaurants.length === 0 ? (
          <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-slate-500">
            <Store className="h-8 w-8 mx-auto mb-2 opacity-40" />
            <p className="text-sm font-medium text-slate-700">No restaurants match your filters</p>
            <p className="text-xs mt-1">Try clearing the cuisine search or switching cities.</p>
          </div>
        ) : (
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
            {restaurants.map((r) => (
              <button
                key={r.id}
                type="button"
                onClick={() => void openMenu(r)}
                className="text-left bg-white rounded-2xl border border-slate-200 p-4 shadow-xs hover:border-orange-300 transition flex flex-col justify-between gap-3"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="font-bold text-sm text-slate-900 leading-snug">{r.name}</h3>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[11px] font-semibold shrink-0 ${
                        r.is_open
                          ? "bg-emerald-50 text-emerald-700"
                          : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      {r.is_open ? "Open" : "Closed"}
                    </span>
                  </div>
                  <p className="text-xs text-slate-500 mt-1">
                    {r.cuisine} • {"₹".repeat(r.price_band)}
                  </p>
                </div>

                <div className="flex items-center justify-between text-xs text-slate-600 pt-2 border-t border-slate-100">
                  <span className="inline-flex items-center gap-1">
                    <MapPin className="h-3.5 w-3.5 text-slate-400" />
                    {r.city}
                  </span>
                  <span className="inline-flex items-center gap-1 font-medium">
                    <Star className="h-3.5 w-3.5 text-amber-500 fill-amber-500" />
                    {r.rating.toFixed(1)}
                  </span>
                </div>
              </button>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
