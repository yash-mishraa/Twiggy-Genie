"use client";

import { Address, Cart, OrderPreview, UserProfile } from "@/lib/types";
import { BrandIcon } from "./BrandIcon";

interface CartPanelProps {
  cart: Cart | null;
  profile: UserProfile | null;
  pendingPreview: OrderPreview | null;
  addresses?: Address[];
  selectedAddressId?: string | null;
  onSelectAddress?: (addressId: string) => void;
  onManageAddresses?: () => void;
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
  addresses,
  selectedAddressId,
  onSelectAddress,
  onManageAddresses,
  onUpdateQuantity,
  onRemoveItem,
  onClearCart,
  onPreviewOrder,
  busy,
  onCloseMobile,
}: CartPanelProps) {
  const hasItems = Boolean(cart && cart.items.length > 0);
  const savedAddresses = addresses ?? [];
  const activeAddress =
    savedAddresses.find((a) => a.id === selectedAddressId) ??
    savedAddresses.find((a) => a.is_default) ??
    null;

  return (
    <aside className="h-full flex flex-col bg-white border-l border-[var(--border-default)]">
      <div className="p-4 border-b border-[var(--border-default)] flex items-center justify-between">
        <div className="flex items-center gap-2">
          <BrandIcon name="cart" size={20} className="text-[var(--brand-primary)]" />
          <h2 className="font-display text-lg text-[var(--text-primary)]">Your Cart</h2>
        </div>
        <div className="flex items-center gap-2">
          {hasItems && (
            <button
              type="button"
              onClick={onClearCart}
              disabled={busy}
              className="text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--status-error)] transition"
            >
              Clear
            </button>
          )}
          {onCloseMobile && (
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close cart"
              className="lg:hidden p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              <BrandIcon name="cancel" size={20} />
            </button>
          )}
        </div>
      </div>

      {profile && (
        <div className="px-4 py-2.5 bg-[var(--surface-primary)] border-b border-[var(--border-default)] flex items-center gap-2 text-xs text-[var(--text-secondary)]">
          <BrandIcon name="confirm" size={16} className="text-[var(--status-success)] shrink-0" />
          <span className="truncate">
            Guardrails: <strong className="uppercase text-[var(--text-primary)]">{profile.diet}</strong>
            {profile.allergens.length > 0 && ` • No ${profile.allergens.join(", ")}`}
          </span>
        </div>
      )}

      {addresses !== undefined && (
        <div className="px-4 py-2.5 bg-[var(--surface-primary)]/60 border-b border-[var(--border-default)] text-xs space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1 font-medium text-[var(--text-primary)]">
              <BrandIcon name="location" size={16} className="shrink-0" />
              Delivery Address
            </span>
            {onManageAddresses && (
              <button
                type="button"
                onClick={onManageAddresses}
                className="text-[11px] font-semibold text-[var(--brand-primary)] underline"
              >
                Manage
              </button>
            )}
          </div>
          {savedAddresses.length > 0 ? (
            <select
              aria-label="Delivery address"
              value={activeAddress?.id ?? ""}
              onChange={(e) => onSelectAddress?.(e.target.value)}
              className="w-full rounded-lg border border-[var(--border-default)] bg-white px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
            >
              {savedAddresses.map((addr) => (
                <option key={addr.id} value={addr.id}>
                  {addr.label} ({addr.city}){addr.is_default ? " — Default" : ""}
                </option>
              ))}
            </select>
          ) : (
            <p className="text-[11px] text-[var(--status-warning)]">
              No saved address — using city-center fallback until you add one.
            </p>
          )}
        </div>
      )}

      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {!hasItems ? (
          <div className="h-full flex flex-col items-center justify-center text-center py-8 px-2">
            <img
              src="/brand/illustrations/empty-cart.svg"
              alt=""
              width={180}
              height={120}
              className="w-44 h-auto mb-3"
            />
            <p className="text-sm font-semibold text-[var(--text-primary)]">Your cart is empty</p>
            <p className="text-xs text-[var(--text-secondary)] mt-1 max-w-[210px]">
              Ask Genie for recommendations or add dishes from chat.
            </p>
          </div>
        ) : (
          <>
            <div className="pb-2 border-b border-[var(--border-default)]/70">
              <p className="text-xs text-[var(--text-secondary)]">Ordering from</p>
              <p className="font-semibold text-sm text-[var(--text-primary)]">
                {cart?.restaurant_name}
              </p>
            </div>

            {cart?.items.map((item) => (
              <div
                key={item.id}
                className="flex items-center justify-between gap-2 py-2 border-b border-[var(--border-default)]/60"
              >
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-[var(--text-primary)] truncate">
                    {item.dish_name}
                  </p>
                  <p className="tabular-price text-xs text-[var(--text-secondary)]">
                    ₹{item.unit_price} each
                  </p>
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
                    className="h-7 w-7 rounded-lg border border-[var(--border-default)] flex items-center justify-center text-[var(--text-primary)] hover:bg-[var(--surface-secondary)]"
                  >
                    <BrandIcon name="minus" size={16} />
                  </button>
                  <span className="tabular-price w-6 text-center text-xs font-semibold text-[var(--text-primary)]">
                    {item.quantity}
                  </span>
                  <button
                    type="button"
                    aria-label="Increase quantity"
                    disabled={busy}
                    onClick={() => onUpdateQuantity(item.id, item.quantity + 1)}
                    className="h-7 w-7 rounded-lg border border-[var(--border-default)] flex items-center justify-center text-[var(--text-primary)] hover:bg-[var(--surface-secondary)]"
                  >
                    <BrandIcon name="plus" size={16} />
                  </button>
                  <button
                    type="button"
                    aria-label="Remove item"
                    disabled={busy}
                    onClick={() => onRemoveItem(item.id)}
                    className="p-1 text-[var(--text-secondary)] hover:text-[var(--status-error)]"
                  >
                    <BrandIcon name="cart-remove" size={16} />
                  </button>
                </div>
              </div>
            ))}
          </>
        )}
      </div>

      {hasItems && cart && (
        <div className="p-4 border-t border-[var(--border-default)] bg-[var(--surface-primary)] space-y-3">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span className="inline-flex items-center gap-1">
              <BrandIcon name="delivery" size={16} />
              Estimated Delivery
            </span>
            <span
              className={`font-medium ${
                cart.eta_minutes !== null && cart.eta_minutes > 180
                  ? "text-[var(--status-warning)]"
                  : "text-[var(--text-primary)]"
              }`}
              title={
                cart.eta_minutes !== null && cart.eta_minutes > 180
                  ? "Restaurant is in a different city than your delivery address"
                  : undefined
              }
            >
              {cart.eta_minutes !== null
                ? cart.eta_minutes > 180
                  ? `${cart.eta_minutes} min (cross-city)`
                  : `${cart.eta_minutes} min`
                : "Calculating..."}
            </span>
          </div>

          <div className="flex items-center justify-between text-base font-semibold text-[var(--text-primary)]">
            <span>Total</span>
            <span className="tabular-price text-lg">₹{cart.total_amount}</span>
          </div>

          <div className="text-[11px] text-[var(--text-secondary)]">
            {pendingPreview
              ? "Preview active — confirm in chat to place order."
              : "Preview required before placing order."}
          </div>

          <button
            type="button"
            disabled={busy}
            onClick={onPreviewOrder}
            className="w-full min-h-[42px] rounded-xl bg-[var(--brand-accent)] hover:bg-[var(--brand-accent)]/90 disabled:opacity-50 text-[var(--brand-primary)] font-semibold text-sm py-2.5 transition shadow-xs"
          >
            Preview Order
          </button>
        </div>
      )}
    </aside>
  );
}
