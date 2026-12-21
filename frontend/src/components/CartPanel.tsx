"use client";

import { Clock, Minus, Plus, ShieldCheck, ShoppingBag, Trash2, X } from "lucide-react";
import { Cart, OrderPreview, UserProfile } from "@/lib/types";

interface CartPanelProps {
  cart: Cart | null;
  profile: UserProfile | null;
  pendingPreview: OrderPreview | null;
  onUpdateQuantity: (itemId: string, quantity: number) => void;
  onRemoveItem: (itemId: string) => void;
  onClearCart: () => void;
  onPreviewOrder: () => void;
  busy?: boolean;
  onCloseMobile?: () => void;
}

export function CartPanel({
  cart,
  profile,
  pendingPreview,
  onUpdateQuantity,
  onRemoveItem,
  onClearCart,
  onPreviewOrder,
  busy,
  onCloseMobile,
}: CartPanelProps) {
  const hasItems = Boolean(cart && cart.items.length > 0);

  return (
    <aside className="h-full flex flex-col bg-white border-l border-slate-200">
      <div className="p-4 border-b border-slate-200 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <ShoppingBag className="h-5 w-5 text-orange-500" />
          <h2 className="font-bold text-slate-900">Your Cart</h2>
        </div>
        <div className="flex items-center gap-2">
          {hasItems && (
            <button
              type="button"
              onClick={onClearCart}
              disabled={busy}
              className="text-xs text-slate-500 hover:text-rose-600 transition"
            >
              Clear
            </button>
          )}
          {onCloseMobile && (
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close cart"
              className="lg:hidden p-1 text-slate-500 hover:text-slate-900"
            >
              <X className="h-5 w-5" />
            </button>
          )}
        </div>
      </div>

      {profile && (
        <div className="px-4 py-2.5 bg-slate-50 border-b border-slate-200 flex items-center gap-2 text-xs text-slate-600">
          <ShieldCheck className="h-4 w-4 text-emerald-600 shrink-0" />
          <span className="truncate">
            Guardrails: <strong className="uppercase">{profile.diet}</strong>
            {profile.allergens.length > 0 && ` • No ${profile.allergens.join(", ")}`}
          </span>
        </div>
      )}

      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {!hasItems ? (
          <div className="h-full flex flex-col items-center justify-center text-center text-slate-400 py-12">
            <ShoppingBag className="h-10 w-10 mb-3 opacity-40" />
            <p className="text-sm font-medium text-slate-600">Your cart is empty</p>
            <p className="text-xs mt-1 max-w-[200px]">
              Ask Genie for recommendations or add dishes from chat.
            </p>
          </div>
        ) : (
          <>
            <div className="pb-2 border-b border-slate-100">
              <p className="text-xs text-slate-500">Ordering from</p>
              <p className="font-semibold text-sm text-slate-900">{cart?.restaurant_name}</p>
            </div>

            {cart?.items.map((item) => (
              <div
                key={item.id}
                className="flex items-center justify-between gap-2 py-2 border-b border-slate-100"
              >
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-slate-900 truncate">{item.dish_name}</p>
                  <p className="text-xs text-slate-500">₹{item.unit_price} each</p>
                </div>

                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    aria-label="Decrease quantity"
                    disabled={busy}
                    onClick={() =>
                      item.quantity > 1
                        ? onUpdateQuantity(item.id, item.quantity - 1)
                        : onRemoveItem(item.id)
                    }
                    className="h-7 w-7 rounded-lg border border-slate-200 flex items-center justify-center text-slate-700 hover:bg-slate-50"
                  >
                    <Minus className="h-3.5 w-3.5" />
                  </button>
                  <span className="w-6 text-center text-xs font-semibold text-slate-900">
                    {item.quantity}
                  </span>
                  <button
                    type="button"
                    aria-label="Increase quantity"
                    disabled={busy}
                    onClick={() => onUpdateQuantity(item.id, item.quantity + 1)}
                    className="h-7 w-7 rounded-lg border border-slate-200 flex items-center justify-center text-slate-700 hover:bg-slate-50"
                  >
                    <Plus className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    aria-label="Remove item"
                    disabled={busy}
                    onClick={() => onRemoveItem(item.id)}
                    className="p-1 text-slate-400 hover:text-rose-600"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </>
        )}
      </div>

      {hasItems && cart && (
        <div className="p-4 border-t border-slate-200 bg-slate-50 space-y-3">
          <div className="flex items-center justify-between text-xs text-slate-600">
            <span className="inline-flex items-center gap-1">
              <Clock className="h-3.5 w-3.5" />
              Estimated Delivery
            </span>
            <span className="font-medium text-slate-900">
              {cart.eta_minutes !== null ? `${cart.eta_minutes} min` : "Calculating..."}
            </span>
          </div>

          <div className="flex items-center justify-between text-base font-bold text-slate-900">
            <span>Total</span>
            <span>₹{cart.total_amount}</span>
          </div>

          <div className="text-[11px] text-slate-500">
            {pendingPreview
              ? "Preview active — confirm in chat to place order."
              : "Preview required before placing order."}
          </div>

          <button
            type="button"
            disabled={busy}
            onClick={onPreviewOrder}
            className="w-full rounded-xl bg-orange-500 hover:bg-orange-600 disabled:opacity-50 text-white font-semibold text-sm py-2.5 transition shadow-xs"
          >
            Preview Order
          </button>
        </div>
      )}
    </aside>
  );
}
