"use client";

import { useCallback, useEffect, useState } from "react";
import { fetchRestaurantMenu, fetchRestaurants } from "@/lib/api";
import { Dish, DishSummary, Restaurant } from "@/lib/types";
import { BrandIcon } from "./BrandIcon";
import { DishCard } from "./DishCard";
import AnimatedContent from "./reactbits/AnimatedContent";

const CITIES = ["", "Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

interface RestaurantExplorerProps {
  onAddDish: (dishId: string) => Promise<void>;
  defaultCity?: string;
}

export function RestaurantExplorer({ onAddDish, defaultCity = "" }: RestaurantExplorerProps) {
  const [city, setCity] = useState(defaultCity);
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
      <section className="flex-1 overflow-y-auto p-4 sm:p-6 bg-[var(--surface-primary)]">
        <div className="max-w-4xl mx-auto space-y-5">
          <button
            type="button"
            onClick={() => setSelected(null)}
            className="inline-flex items-center gap-1.5 text-sm font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] min-h-[44px]"
          >
            ← Back to restaurants
          </button>

          <div className="bg-white rounded-2xl border border-[var(--border-default)] p-5 shadow-xs flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="flex items-center gap-2.5">
                <h2 className="font-display text-2xl text-[var(--text-primary)]">
                  {selected.name}
                </h2>
                <span
                  className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                    selected.is_open
                      ? "bg-[var(--brand-secondary)]/50 text-[var(--brand-primary)]"
                      : "bg-[var(--surface-secondary)] text-[var(--text-secondary)]"
                  }`}
                >
                  {selected.is_open ? "Open" : "Closed"}
                </span>
              </div>
              <p className="text-sm text-[var(--text-secondary)] mt-1">
                {selected.cuisine} • {selected.city} • {"₹".repeat(selected.price_band)}
              </p>
              <p className="text-xs text-[var(--text-secondary)] mt-2">{selected.description}</p>
            </div>
            <div className="flex items-center gap-2.5 text-xs text-[var(--text-primary)]">
              <span className="inline-flex items-center gap-1 bg-[var(--surface-secondary)] px-2.5 py-1 rounded-full font-medium">
                ★ {selected.rating.toFixed(1)}
              </span>
              <span className="inline-flex items-center gap-1 bg-[var(--surface-secondary)] px-2.5 py-1 rounded-full">
                <BrandIcon name="menu" size={16} />
                {selected.open_hours}
              </span>
            </div>
          </div>

          {menuLoading ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
              {Array.from({ length: 6 }).map((_, idx) => (
                <div
                  key={idx}
                  className="h-44 rounded-xl bg-white border border-[var(--border-default)] animate-pulse"
                />
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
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
    <section className="flex-1 overflow-y-auto p-4 sm:p-6 bg-[var(--surface-primary)]">
      <div className="max-w-5xl mx-auto space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-display text-xl text-[var(--text-primary)]">Explore Restaurants</h2>
            <p className="text-xs text-[var(--text-secondary)]">
              Showing {restaurants.length} of {total} restaurants
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filter by city"
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="rounded-xl border border-[var(--border-default)] bg-white px-3 py-2 text-xs text-[var(--text-primary)] min-h-[40px]"
            >
              <option value="">All cities</option>
              {CITIES.filter(Boolean).map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>

            <div className="relative">
              <BrandIcon
                name="search"
                size={16}
                className="text-[var(--text-secondary)] absolute left-3 top-1/2 -translate-y-1/2"
              />
              <input
                type="search"
                aria-label="Filter by cuisine"
                value={cuisine}
                onChange={(e) => setCuisine(e.target.value)}
                placeholder="Cuisine (e.g. South Indian)"
                className="rounded-xl border border-[var(--border-default)] bg-white pl-9 pr-3 py-2 text-xs text-[var(--text-primary)] min-h-[40px] w-48"
              />
            </div>

            <label className="inline-flex items-center gap-1.5 text-xs text-[var(--text-primary)] bg-white border border-[var(--border-default)] rounded-xl px-3 py-2 min-h-[40px] cursor-pointer">
              <input
                type="checkbox"
                checked={openOnly}
                onChange={(e) => setOpenOnly(e.target.checked)}
                className="rounded border-[var(--border-default)] text-[var(--brand-primary)]"
              />
              Open now
            </label>
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-xl bg-[#A03938]/10 border border-[var(--status-error)]/30 px-4 py-3 text-xs text-[var(--status-error)] flex items-center justify-between gap-3"
          >
            <span className="inline-flex items-center gap-2">
              <BrandIcon name="error" size={16} className="shrink-0" />
              {error}
            </span>
            <button
              type="button"
              onClick={() => void loadRestaurants()}
              className="inline-flex items-center gap-1 font-semibold underline shrink-0"
            >
              <BrandIcon name="refresh" size={16} />
              Retry
            </button>
          </div>
        )}

        {loading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {Array.from({ length: 6 }).map((_, idx) => (
              <div
                key={idx}
                className="h-36 rounded-2xl bg-white border border-[var(--border-default)] animate-pulse"
              />
            ))}
          </div>
        ) : restaurants.length === 0 ? (
          <div className="bg-white rounded-2xl border border-[var(--border-default)] p-10 text-center">
            <img
              src="/brand/illustrations/no-results.svg"
              alt=""
              width={210}
              height={140}
              className="w-52 h-auto mx-auto mb-3"
            />
            <p className="text-sm font-semibold text-[var(--text-primary)]">
              No restaurants match your filters
            </p>
            <p className="text-xs text-[var(--text-secondary)] mt-1">
              Try clearing the cuisine search or switching cities.
            </p>
          </div>
        ) : (
          <AnimatedContent
            trigger="mount"
            distance={18}
            duration={0.4}
            stagger={0.04}
            className="grid grid-cols-1 md:grid-cols-2 gap-4"
          >
            {restaurants.map((r) => {
              const avgForTwo = r.price_band * 300;
              return (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => void openMenu(r)}
                  className="group text-left bg-white rounded-2xl border border-[var(--border-default)] p-5 shadow-xs hover:border-[var(--brand-primary)] hover:shadow-sm transition flex flex-col justify-between gap-4 cursor-pointer"
                >
                  <div className="space-y-1.5">
                    <div className="flex items-start justify-between gap-3">
                      <h3 className="font-semibold text-base text-[var(--text-primary)] leading-snug">
                        {r.name}
                      </h3>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-[var(--surface-secondary)] text-[var(--text-primary)]">
                          ★ {r.rating.toFixed(1)}
                        </span>
                        <span
                          className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                            r.is_open
                              ? "bg-[var(--brand-secondary)]/50 text-[var(--brand-primary)]"
                              : "bg-[var(--surface-secondary)] text-[var(--text-secondary)]"
                          }`}
                        >
                          {r.is_open ? "Open" : "Closed"}
                        </span>
                      </div>
                    </div>
                    <p className="text-xs text-[var(--text-secondary)] flex items-center gap-1.5">
                      <span>{r.cuisine}</span>
                      <span>•</span>
                      <span className="inline-flex items-center gap-1">
                        <BrandIcon name="location" size={16} />
                        {r.city}
                      </span>
                    </p>
                  </div>

                  <div className="flex items-center justify-between text-xs pt-3 border-t border-[var(--border-default)]/60">
                    <span className="tabular-price font-medium text-[var(--text-primary)]">
                      ~₹{avgForTwo} for two
                    </span>
                    <span className="font-semibold text-[var(--brand-primary)] group-hover:translate-x-0.5 transition-transform">
                      View Menu →
                    </span>
                  </div>
                </button>
              );
            })}
          </AnimatedContent>
        )}
      </div>
    </section>
  );
}
