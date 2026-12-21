"use client";

import { useState } from "react";
import { OrderPreview } from "@/lib/types";
import { BrandIcon } from "./BrandIcon";
import BorderGlow from "./reactbits/BorderGlow";
import StarBorder from "./reactbits/StarBorder";

interface OrderPreviewCardProps {
  preview: OrderPreview;
  onConfirm: (confirmationId: string, highValueAcknowledged: boolean) => Promise<void>;
  disabled?: boolean;
}

export function OrderPreviewCard({ preview, onConfirm, disabled }: OrderPreviewCardProps) {
  const [ackHighValue, setAckHighValue] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const handleConfirm = async () => {
    setSubmitting(true);
    try {
      await onConfirm(preview.confirmation_id, ackHighValue);
    } finally {
      setSubmitting(false);
    }
  };

  const canSubmit =
    !disabled &&
    !submitting &&
    (!preview.requires_high_value_confirmation || ackHighValue);

  const deliveryAddr = preview.delivery_address ?? preview.delivery_address_snapshot;

  return (
    <BorderGlow
      backgroundColor="#FFFFFF"
      borderRadius={18}
      colors={["#B9CF9A", "#F5B585", "#597854"]}
      glowColor="28 84 74"
      glowRadius={22}
      glowIntensity={0.4}
      fillOpacity={0.14}
    >
    <div className="overflow-hidden rounded-[18px]">
      <div className="bg-[var(--surface-secondary)]/80 px-4 py-3 border-b border-[var(--border-default)] flex items-center justify-between gap-2">
        <div>
          <span className="text-[10px] font-bold uppercase tracking-[0.12em] text-[var(--status-warning)]">
            Order Preview Ready
          </span>
          <h4 className="font-display text-base font-semibold text-[var(--text-primary)]">
            {preview.restaurant_name}
          </h4>
        </div>
        <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--text-primary)] bg-white border border-[var(--border-default)] px-2.5 py-1 rounded-full shrink-0">
          <BrandIcon name="delivery" size={16} />
          {preview.eta_minutes} min ETA
        </span>
      </div>

      <div className="p-4 space-y-3">
        <div className="divide-y divide-[var(--border-default)]/60 text-xs">
          {preview.items.map((item) => (
            <div
              key={item.dish_id}
              className="py-2 flex justify-between items-center text-[var(--text-secondary)]"
            >
              <span>
                <span className="font-semibold text-[var(--text-primary)]">{item.quantity}×</span>{" "}
                {item.dish_name}
              </span>
              <span className="tabular-price font-semibold text-[var(--text-primary)]">
                ₹{item.line_total}
              </span>
            </div>
          ))}
        </div>

        <div className="flex items-center justify-between pt-2.5 border-t border-[var(--border-default)] text-sm font-semibold text-[var(--text-primary)]">
          <span>Order Total</span>
          <span className="tabular-price text-lg font-bold">₹{preview.total_amount}</span>
        </div>

        {deliveryAddr?.address_line && (
          <div className="flex items-start gap-2 rounded-xl bg-[var(--surface-primary)] border border-[var(--border-default)]/70 px-3 py-2 text-xs text-[var(--text-secondary)]">
            <BrandIcon name="location" size={16} className="shrink-0 mt-0.5 text-[var(--brand-primary)]" />
            <span>
              {deliveryAddr.label ? (
                <span className="font-medium text-[var(--text-primary)]">{deliveryAddr.label}: </span>
              ) : null}
              {deliveryAddr.address_line}
            </span>
          </div>
        )}

        {preview.requires_high_value_confirmation && (
          <div className="rounded-xl bg-[var(--brand-accent)]/25 border border-[var(--brand-accent)] p-3 space-y-2">
            <div className="flex items-center gap-2 text-xs font-semibold text-[var(--text-primary)]">
              <BrandIcon name="warning" size={16} className="text-[var(--status-warning)] shrink-0" />
              <span>
                High-value order: exceeds ₹{preview.high_value_threshold_inr}
              </span>
            </div>
            <label className="flex items-center gap-2 text-xs text-[var(--text-primary)] cursor-pointer">
              <input
                type="checkbox"
                checked={ackHighValue}
                onChange={(e) => setAckHighValue(e.target.checked)}
                className="rounded border-[var(--border-default)] text-[var(--brand-primary)] focus:ring-[var(--brand-primary)]"
              />
              <span>I explicitly confirm placing this ₹{preview.total_amount} order.</span>
            </label>
          </div>
        )}

        <StarBorder
          type="button"
          disabled={!canSubmit}
          onClick={handleConfirm}
          color="#F5B585"
          trailColor="#B9CF9A"
          backgroundColor="#29613D"
          textColor="#FBF8F1"
          borderColor="rgba(41, 97, 61, 0.35)"
          radius={12}
          glow={0.5}
          className="w-full min-h-[42px] font-semibold text-xs py-2.5"
        >
          <BrandIcon name="confirm" size={16} />
          <span>{submitting ? "Placing Order..." : "Confirm & Place Order"}</span>
        </StarBorder>
      </div>
    </div>
    </BorderGlow>
  );
}
