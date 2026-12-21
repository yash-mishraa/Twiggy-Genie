"use client";

import { DishSummary } from "@/lib/types";
import { BrandIcon } from "./BrandIcon";

interface DishCardProps {
  dish: DishSummary;
  onAdd: (dishId: string) => void;
  adding?: boolean;
}

export function DishCard({ dish, onAdd, adding }: DishCardProps) {
  const isVegOrJain = dish.veg_type === "veg" || dish.jain_friendly;
  const vegLabel = dish.veg_type === "veg" ? "Veg" : dish.veg_type === "egg" ? "Egg" : "Non-Veg";

  return (
    <div className="bg-white rounded-xl border border-[var(--border-default)] p-3.5 shadow-xs flex flex-col justify-between gap-2.5">
      <div>
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-1.5 min-w-0">
            <span
              className={`inline-flex items-center gap-1 text-[11px] font-medium shrink-0 ${
                isVegOrJain
                  ? "text-[var(--brand-organic)]"
                  : dish.veg_type === "egg"
                  ? "text-[var(--status-warning)]"
                  : "text-[var(--status-error)]"
              }`}
              title={vegLabel}
            >
              <BrandIcon name={isVegOrJain ? "leaf" : "nonveg"} size={16} />
              <span className="sr-only">{vegLabel}</span>
            </span>
            <h4 className="font-semibold text-sm text-[var(--text-primary)] truncate">
              {dish.name}
            </h4>
          </div>
          <span className="tabular-price text-sm font-semibold text-[var(--text-primary)] shrink-0">
            ₹{dish.price}
          </span>
        </div>

        <p className="text-xs text-[var(--text-secondary)] mt-0.5 truncate">
          {dish.restaurant_name} • {dish.cuisine}
        </p>

        <div className="flex flex-wrap items-center gap-2 mt-2 text-[11px] text-[var(--text-secondary)]">
          <span className="inline-flex items-center gap-1 font-medium text-[var(--text-primary)]">
            ★ {dish.rating.toFixed(1)}
          </span>
          {dish.estimated_eta_minutes != null && (
            <span>• {dish.estimated_eta_minutes} min ETA</span>
          )}
          <span>• Spice {dish.spice_level}/5</span>
          {dish.jain_friendly && (
            <span className="px-1.5 py-0.5 rounded bg-[var(--brand-secondary)]/45 text-[var(--brand-primary)] font-medium">
              Jain
            </span>
          )}
        </div>

        {dish.allergens.length > 0 && (
          <p className="mt-1.5 inline-flex items-center gap-1 text-[11px] text-[var(--status-warning)]">
            <BrandIcon name="allergen" size={16} className="shrink-0" />
            <span>Contains: {dish.allergens.join(", ")}</span>
          </p>
        )}
      </div>

      <button
        type="button"
        disabled={adding || !dish.is_open}
        onClick={() => onAdd(dish.dish_id)}
        className="w-full min-h-[38px] rounded-lg bg-[var(--brand-secondary)] hover:bg-[var(--brand-secondary)]/85 disabled:opacity-50 text-[var(--brand-primary)] font-semibold text-xs py-1.5 transition flex items-center justify-center gap-1.5"
      >
        <BrandIcon name="cart-add" size={16} />
        {!dish.is_open ? "Restaurant Closed" : adding ? "Adding..." : "Add to Cart"}
      </button>
    </div>
  );
}
