"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, Clock, MapPin } from "lucide-react";
import { OrderPreview } from "@/lib/types";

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

  return (
    <div className="bg-white rounded-xl border-2 border-orange-200 p-4 shadow-xs space-y-3">
      <div className="flex items-center justify-between">
        <div>
          <span className="text-[11px] font-semibold uppercase tracking-wide text-orange-600">
            Order Preview Ready
          </span>
          <h4 className="font-bold text-slate-900">{preview.restaurant_name}</h4>
        </div>
        <span className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 bg-slate-100 px-2.5 py-1 rounded-full">
          <Clock className="h-3.5 w-3.5" />
          {preview.eta_minutes} min ETA
        </span>
      </div>

      <div className="divide-y divide-slate-100 text-xs">
        {preview.items.map((item) => (
          <div key={item.dish_id} className="py-1.5 flex justify-between text-slate-700">
            <span>
              {item.quantity}x {item.dish_name}
            </span>
            <span className="font-medium text-slate-900">₹{item.line_total}</span>
          </div>
        ))}
      </div>

      <div className="flex items-center justify-between pt-2 border-t border-slate-200 text-sm font-bold text-slate-900">
        <span>Total</span>
        <span>₹{preview.total_amount}</span>
      </div>

      {preview.delivery_address?.address_line && (
        <div className="flex items-start gap-1.5 text-xs text-slate-500">
          <MapPin className="h-3.5 w-3.5 shrink-0 mt-0.5" />
          <span>{preview.delivery_address.address_line}</span>
        </div>
      )}

      {preview.requires_high_value_confirmation && (
        <div className="rounded-lg bg-amber-50 border border-amber-200 p-3 space-y-2">
          <div className="flex items-center gap-2 text-xs font-semibold text-amber-800">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>
              High-value order: exceeds ₹{preview.high_value_threshold_inr}
            </span>
          </div>
          <label className="flex items-center gap-2 text-xs text-amber-900 cursor-pointer">
            <input
              type="checkbox"
              checked={ackHighValue}
              onChange={(e) => setAckHighValue(e.target.checked)}
              className="rounded border-amber-300 text-orange-500 focus:ring-orange-500"
            />
            <span>I explicitly confirm placing this ₹{preview.total_amount} order.</span>
          </label>
        </div>
      )}

      <button
        type="button"
        disabled={!canSubmit}
        onClick={handleConfirm}
        className="w-full rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white font-semibold text-xs py-2.5 transition flex items-center justify-center gap-1.5"
      >
        <CheckCircle2 className="h-4 w-4" />
        {submitting ? "Placing Order..." : "Confirm & Place Order"}
      </button>
    </div>
  );
}
