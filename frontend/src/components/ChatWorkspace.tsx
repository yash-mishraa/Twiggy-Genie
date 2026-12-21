"use client";

import { useEffect, useRef, useState } from "react";
import {
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Copy,
  Loader2,
  Send,
  Sparkles,
  Square,
  Wrench,
} from "lucide-react";
import { ChatMessage } from "@/lib/types";
import { DishCard } from "./DishCard";
import { OrderPreviewCard } from "./OrderPreviewCard";

const SUGGESTED_PROMPTS = [
  "Find me something spicy under ₹300 that arrives within 30 minutes.",
  "Show top-rated South Indian dishes near me.",
  "What is in my cart right now?",
];

interface ChatWorkspaceProps {
  messages: ChatMessage[];
  streaming: boolean;
  loadingHistory?: boolean;
  error: string | null;
  onSend: (text: string) => void;
  onRetry?: () => void;
  onStop: () => void;
  onAddDish: (dishId: string) => Promise<void>;
  onConfirmOrder: (confirmationId: string, highValueAck: boolean) => Promise<void>;
  pendingConfirmationId?: string | null;
  onTrackOrder?: (orderId: string) => Promise<void>;
  onCancelOrder?: (orderId: string) => Promise<void>;
}

export function ChatWorkspace({
  messages,
  streaming,
  loadingHistory,
  error,
  onSend,
  onRetry,
  onStop,
  onAddDish,
  onConfirmOrder,
  pendingConfirmationId,
  onTrackOrder,
  onCancelOrder,
}: ChatWorkspaceProps) {
  const [input, setInput] = useState("");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [expandedTraces, setExpandedTraces] = useState<Record<string, boolean>>({});
  const [addingDishId, setAddingDishId] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView?.({ behavior: "smooth" });
  }, [messages, streaming]);

  const submit = () => {
    const trimmed = input.trim();
    if (!trimmed || streaming) return;
    setInput("");
    onSend(trimmed);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  };

  const handleCopy = async (id: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  const handleAdd = async (dishId: string) => {
    setAddingDishId(dishId);
    try {
      await onAddDish(dishId);
    } finally {
      setAddingDishId(null);
    }
  };

  return (
    <div className="flex-1 flex flex-col min-h-0 bg-slate-50">
      <div
        aria-live="polite"
        className="flex-1 overflow-y-auto px-4 sm:px-6 py-6 space-y-5"
      >
        {loadingHistory ? (
          <div className="max-w-3xl mx-auto space-y-4">
            <div className="h-12 w-2/3 rounded-2xl bg-white border border-slate-200 animate-pulse" />
            <div className="h-20 w-3/4 rounded-2xl bg-white border border-slate-200 animate-pulse" />
          </div>
        ) : messages.length === 0 ? (
          <div className="max-w-2xl mx-auto pt-8 sm:pt-14 text-center space-y-6">
            <div className="inline-flex h-14 w-14 rounded-2xl bg-orange-100 text-orange-600 items-center justify-center">
              <Sparkles className="h-7 w-7" />
            </div>
            <div>
              <h2 className="text-2xl font-bold text-slate-900">What are you craving today?</h2>
              <p className="text-sm text-slate-600 mt-1.5">
                Tell Genie your budget, spice preference, or delivery time. Your dietary and
                allergen guardrails are always protected.
              </p>
            </div>
            <div className="grid sm:grid-cols-3 gap-2.5 text-left">
              {SUGGESTED_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => onSend(prompt)}
                  className="bg-white hover:border-orange-300 border border-slate-200 rounded-xl p-3 text-xs text-slate-700 hover:text-slate-900 transition shadow-xs"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="max-w-3xl mx-auto space-y-5">
            {messages
              .filter(
                (msg) =>
                  msg.role === "user" ||
                  Boolean(msg.content) ||
                  streaming ||
                  Boolean(msg.toolTraces?.length) ||
                  Boolean(msg.preview) ||
                  Boolean(msg.orderPlaced)
              )
              .map((msg) => (
              <div
                key={msg.id}
                className={`flex flex-col ${msg.role === "user" ? "items-end" : "items-start"}`}
              >
                <div
                  className={`max-w-[88%] sm:max-w-[80%] rounded-2xl px-4 py-3 text-sm shadow-xs ${
                    msg.role === "user"
                      ? "bg-slate-900 text-white rounded-br-xs"
                      : "bg-white text-slate-800 border border-slate-200 rounded-bl-xs"
                  }`}
                >
                  {msg.toolTraces && msg.toolTraces.length > 0 && (
                    <div className="mb-2.5 space-y-1.5">
                      {msg.toolTraces.map((trace) => {
                        const open = Boolean(expandedTraces[trace.id]);
                        return (
                          <div
                            key={trace.id}
                            className="rounded-xl bg-slate-50 border border-slate-200 px-2.5 py-1.5 text-xs text-slate-600"
                          >
                            <button
                              type="button"
                              onClick={() =>
                                setExpandedTraces((p) => ({ ...p, [trace.id]: !open }))
                              }
                              className="w-full flex items-center justify-between gap-2 text-left"
                            >
                              <span className="flex items-center gap-1.5 font-medium">
                                {trace.status === "running" ? (
                                  <Loader2 className="h-3.5 w-3.5 animate-spin text-orange-500" />
                                ) : (
                                  <Wrench className="h-3.5 w-3.5 text-slate-400" />
                                )}
                                {trace.description}
                              </span>
                              {open ? (
                                <ChevronDown className="h-3.5 w-3.5 shrink-0" />
                              ) : (
                                <ChevronRight className="h-3.5 w-3.5 shrink-0" />
                              )}
                            </button>
                            {open && trace.result && (
                              <pre className="mt-1.5 text-[11px] bg-white rounded-lg p-2 overflow-x-auto border border-slate-100 max-h-40">
                                {JSON.stringify(trace.result, null, 2)}
                              </pre>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}

                  <div className="whitespace-pre-wrap leading-relaxed">
                    {msg.content || (streaming && msg.role === "assistant" ? "..." : "")}
                  </div>

                  {msg.role === "assistant" && msg.content && (
                    <div className="mt-2 pt-1.5 border-t border-slate-100 flex items-center justify-between text-[11px] text-slate-400">
                      <span>{msg.timestamp}</span>
                      <button
                        type="button"
                        onClick={() => handleCopy(msg.id, msg.content)}
                        className="inline-flex items-center gap-1 hover:text-slate-700"
                      >
                        {copiedId === msg.id ? (
                          <>
                            <Check className="h-3 w-3 text-emerald-600" />
                            Copied
                          </>
                        ) : (
                          <>
                            <Copy className="h-3 w-3" />
                            Copy
                          </>
                        )}
                      </button>
                    </div>
                  )}
                  {msg.role === "user" && (
                    <div className="mt-1 text-[10px] text-slate-400 text-right">
                      {msg.timestamp}
                    </div>
                  )}
                </div>

                {msg.dishes && msg.dishes.length > 0 && (
                  <div className="mt-2.5 w-full grid sm:grid-cols-2 gap-2.5">
                    {msg.dishes.slice(0, 4).map((dish) => (
                      <DishCard
                        key={dish.dish_id}
                        dish={dish}
                        onAdd={handleAdd}
                        adding={addingDishId === dish.dish_id}
                      />
                    ))}
                  </div>
                )}

                {msg.preview && !msg.orderPlaced && (
                  <div className="mt-2.5 w-full max-w-md">
                    <OrderPreviewCard
                      preview={msg.preview}
                      onConfirm={onConfirmOrder}
                      disabled={
                        pendingConfirmationId !== undefined &&
                        pendingConfirmationId !== msg.preview.confirmation_id
                      }
                    />
                  </div>
                )}

                {msg.orderPlaced && (
                  <div className="mt-2.5 w-full max-w-md rounded-xl bg-emerald-50 border border-emerald-200 p-3.5 text-xs text-emerald-900 space-y-2">
                    <div className="flex items-center gap-2.5">
                      <CheckCircle2 className="h-5 w-5 text-emerald-600 shrink-0" />
                      <div className="min-w-0 flex-1">
                        <p className="font-bold">
                          Order Placed ({msg.orderPlaced.status})
                        </p>
                        <p className="text-emerald-700">
                          {msg.orderPlaced.restaurant_name} • ₹{msg.orderPlaced.total_amount} • ETA{" "}
                          {msg.orderPlaced.eta_minutes} min
                        </p>
                      </div>
                    </div>
                    {(onTrackOrder || onCancelOrder) && (
                      <div className="flex items-center gap-2 pt-1">
                        {onTrackOrder && (
                          <button
                            type="button"
                            onClick={() => void onTrackOrder(msg.orderPlaced!.id)}
                            className="px-2.5 py-1 rounded-lg bg-white border border-emerald-200 text-emerald-800 hover:bg-emerald-100 font-medium"
                          >
                            Refresh Status
                          </button>
                        )}
                        {onCancelOrder &&
                          (msg.orderPlaced.status === "PLACED" ||
                            msg.orderPlaced.status === "ACCEPTED") && (
                            <button
                              type="button"
                              onClick={() => void onCancelOrder(msg.orderPlaced!.id)}
                              className="px-2.5 py-1 rounded-lg bg-white border border-rose-200 text-rose-700 hover:bg-rose-50 font-medium"
                            >
                              Cancel Order
                            </button>
                          )}
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      {error && (
        <div
          role="alert"
          className="mx-4 sm:mx-6 mb-2 rounded-xl bg-rose-50 border border-rose-200 px-3.5 py-2 text-xs text-rose-700 flex items-center justify-between gap-2"
        >
          <span>{error}</span>
          {onRetry && !streaming && (
            <button
              type="button"
              onClick={onRetry}
              className="font-semibold underline shrink-0 hover:text-rose-900"
            >
              Retry
            </button>
          )}
        </div>
      )}

      <div className="p-3 sm:p-4 bg-white border-t border-slate-200">
        <div className="max-w-3xl mx-auto flex items-end gap-2">
          <textarea
            rows={2}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask Genie to find dishes, update cart, or preview order..."
            className="flex-1 resize-none rounded-xl border border-slate-200 px-3.5 py-2 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-orange-500 max-h-32"
          />
          {streaming ? (
            <button
              type="button"
              onClick={onStop}
              aria-label="Stop generation"
              className="rounded-xl bg-slate-800 hover:bg-slate-900 text-white px-4 py-2.5 text-sm font-medium flex items-center gap-1.5"
            >
              <Square className="h-4 w-4 fill-current" />
              Stop
            </button>
          ) : (
            <button
              type="button"
              disabled={!input.trim()}
              onClick={submit}
              aria-label="Send message"
              className="rounded-xl bg-orange-500 hover:bg-orange-600 disabled:opacity-40 text-white px-4 py-2.5 text-sm font-medium flex items-center gap-1.5 transition"
            >
              <Send className="h-4 w-4" />
              Send
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
