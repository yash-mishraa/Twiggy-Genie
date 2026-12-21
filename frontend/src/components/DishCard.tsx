"use client";

import { Clock, Flame, Plus, Star } from "lucide-react";
import { DishSummary } from "@/lib/types";

interface DishCardProps {
  dish: DishSummary;
  onAdd: (dishId: string) => void;
  adding?: boolean;
}

export function DishCard({ dish, onAdd, adding }: DishCardProps) {
  const vegColor =
    dish.veg_type === "veg"
      ? "border-emerald-600 text-emerald-600"
      : dish.veg_type === "egg"
      ? "border-amber-500 text-amber-500"
      : "border-rose-600 text-rose-600";

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-3.5 shadow-xs hover:border-orange-200 transition flex flex-col justify-between gap-3">
      <div>
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-2">
            <span
              className={`h-3.5 w-3.5 rounded-xs border-2 flex items-center justify-center shrink-0 ${vegColor}`}
              title={dish.veg_type}
            >
              <span className="h-1.5 w-1.5 rounded-full bg-current" />
            </span>
            <h4 className="font-semibold text-sm text-slate-900 leading-snug">{dish.name}</h4>
          </div>
          <span className="text-sm font-bold text-slate-900 shrink-0">₹{dish.price}</span>
        </div>

        <p className="text-xs text-slate-500 mt-1">
          {dish.restaurant_name} • {dish.cuisine}
        </p>

        <div className="flex flex-wrap items-center gap-2 mt-2 text-xs text-slate-600">
          <span className="inline-flex items-center gap-1 bg-slate-100 px-2 py-0.5 rounded-full">
            <Star className="h-3 w-3 text-amber-500 fill-amber-500" />
            {dish.rating.toFixed(1)}
          </span>
          {dish.estimated_eta_minutes !== null && (
            <span className="inline-flex items-center gap-1 bg-slate-100 px-2 py-0.5 rounded-full">
              <Clock className="h-3 w-3 text-slate-500" />
              {dish.estimated_eta_minutes} min
            </span>
          )}
          <span className="inline-flex items-center gap-1 bg-slate-100 px-2 py-0.5 rounded-full">
            <Flame className="h-3 w-3 text-orange-500" />
            Spice {dish.spice_level}/5
          </span>
          {dish.jain_friendly && (
            <span className="bg-emerald-50 text-emerald-700 px-2 py-0.5 rounded-full font-medium">
              Jain
            </span>
          )}
        </div>

        {dish.allergens.length > 0 && (
          <p className="text-[11px] text-amber-700 mt-2">
            Allergens: {dish.allergens.join(", ")}
          </p>
        )}
      </div>

      <button
        type="button"
        disabled={!dish.is_open || adding}
        onClick={() => onAdd(dish.dish_id)}
        className="w-full rounded-lg bg-orange-50 hover:bg-orange-500 hover:text-white text-orange-600 border border-orange-200 font-medium text-xs py-1.5 transition flex items-center justify-center gap-1.5 disabled:opacity-50"
      >
        <Plus className="h-3.5 w-3.5" />
        {dish.is_open ? (adding ? "Adding..." : "Add to Cart") : "Restaurant Closed"}
      </button>
    </div>
  );
}
