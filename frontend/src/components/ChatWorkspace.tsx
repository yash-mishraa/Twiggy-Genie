"use client";

import { useEffect, useRef, useState } from "react";
import { ChatMessage } from "@/lib/types";
import { BrandIcon } from "./BrandIcon";
import { DishCard } from "./DishCard";
import { OrderPreviewCard } from "./OrderPreviewCard";
import AnimatedContent from "./reactbits/AnimatedContent";
import BlurText from "./reactbits/BlurText";
import ShinyText from "./reactbits/ShinyText";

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
  onOpenBudgetSettings?: () => void;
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
  onOpenBudgetSettings,
}: ChatWorkspaceProps) {
  const [input, setInput] = useState("");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [expandedTraces, setExpandedTraces] = useState<Record<string, boolean>>({});
  const [addingDishId, setAddingDishId] = useState<string | null>(null);
  const [recording, setRecording] = useState(false);
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const [voiceReplyEnabled, setVoiceReplyEnabled] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const recognitionRef = useRef<{ stop: () => void; abort: () => void } | null>(null);
  const voiceAbortedRef = useRef(false);
  const spokenIdsRef = useRef<Set<string>>(new Set());
  const scrollRef = useRef<HTMLDivElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = scrollRef.current;
    if (!el || typeof requestAnimationFrame === "undefined") return;
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    if (reduce) {
      el.scrollTop = el.scrollHeight;
      return;
    }
    let raf = 0;
    const step = () => {
      const target = el.scrollHeight - el.clientHeight;
      const diff = target - el.scrollTop;
      if (diff <= 1) {
        el.scrollTop = target;
        return;
      }
      el.scrollTop += Math.max(1, diff * 0.08);
      raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [messages, streaming]);

  useEffect(() => {
    if (typeof document === "undefined") return;
    const onVisibilityChange = () => {
      if (document.hidden) {
        if (recognitionRef.current) {
          voiceAbortedRef.current = true;
          recognitionRef.current.abort();
          recognitionRef.current = null;
          setRecording(false);
        }
        if (typeof window !== "undefined" && window.speechSynthesis) {
          window.speechSynthesis.cancel();
          setSpeaking(false);
        }
      }
    };
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      document.removeEventListener("visibilitychange", onVisibilityChange);
      if (recognitionRef.current) {
        voiceAbortedRef.current = true;
        recognitionRef.current.abort();
        recognitionRef.current = null;
      }
      if (typeof window !== "undefined" && window.speechSynthesis) {
        window.speechSynthesis.cancel();
      }
    };
  }, []);

  useEffect(() => {
    if (!voiceReplyEnabled || streaming || typeof window === "undefined") return;
    const synth = window.speechSynthesis;
    if (!synth) return;
    const last = [...messages]
      .reverse()
      .find((m) => m.role === "assistant" && m.content.trim() && !m.id.startsWith("status-"));
    if (!last || spokenIdsRef.current.has(last.id)) return;
    spokenIdsRef.current.add(last.id);
    const plain = last.content.replace(/[*_`#>-]/g, " ").replace(/\s+/g, " ").trim();
    if (!plain) return;
    const utter = new SpeechSynthesisUtterance(plain);
    utter.onstart = () => setSpeaking(true);
    utter.onend = () => setSpeaking(false);
    utter.onerror = () => setSpeaking(false);
    synth.cancel();
    synth.speak(utter);
  }, [messages, streaming, voiceReplyEnabled]);

  const stopSpeaking = () => {
    if (typeof window !== "undefined" && window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }
    setSpeaking(false);
  };

  const startVoiceInput = () => {
    if (typeof window === "undefined" || recognitionRef.current) return;
    setVoiceError(null);
    voiceAbortedRef.current = false;
    const win = window as unknown as {
      SpeechRecognition?: new () => {
        lang: string;
        interimResults: boolean;
        onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
        onerror: ((e: { error?: string }) => void) | null;
        onend: (() => void) | null;
        start: () => void;
        stop: () => void;
        abort: () => void;
      };
      webkitSpeechRecognition?: new () => {
        lang: string;
        interimResults: boolean;
        onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
        onerror: ((e: { error?: string }) => void) | null;
        onend: (() => void) | null;
        start: () => void;
        stop: () => void;
        abort: () => void;
      };
    };
    const SR = win.SpeechRecognition ?? win.webkitSpeechRecognition;
    if (!SR) {
      setVoiceError("Voice input is not supported in this browser.");
      return;
    }
    try {
      const rec = new SR();
      rec.lang = "en-IN";
      rec.interimResults = false;
      let captured = "";
      rec.onresult = (event) => {
        const transcript = event.results?.[0]?.[0]?.transcript?.trim() ?? "";
        if (transcript && transcript !== captured) {
          captured = transcript;
          setInput((prev) => (prev.trim() ? `${prev.trim()} ${transcript}` : transcript));
        }
      };
      rec.onerror = (event) => {
        setRecording(false);
        recognitionRef.current = null;
        if (event.error === "not-allowed") {
          setVoiceError("Microphone permission denied. Allow mic access to use voice input.");
        } else if (event.error === "network" || event.error === "service-not-allowed") {
          setVoiceError(
            "Speech recognition service is unavailable in this embedded browser. Open http://localhost:3000 in Google Chrome or Safari for live voice input, or type below."
          );
        } else if (event.error === "no-speech") {
          setVoiceError("No speech detected. Please speak clearly and try again.");
        } else if (event.error === "audio-capture") {
          setVoiceError("No microphone found. Check your audio input device.");
        } else if (event.error !== "aborted") {
          setVoiceError(`Voice recognition failed (${event.error ?? "unknown"}).`);
        }
      };
      rec.onend = () => {
        setRecording(false);
        recognitionRef.current = null;
        if (!captured && !voiceAbortedRef.current) {
          setVoiceError((prev) => prev ?? "No speech captured. Please try again.");
        }
      };
      recognitionRef.current = rec;
      setRecording(true);
      rec.start();
    } catch {
      setRecording(false);
      setVoiceError("Could not start microphone recording.");
    }
  };

  const stopVoiceInput = () => {
    recognitionRef.current?.stop();
    setRecording(false);
  };

  const cancelVoiceInput = () => {
    voiceAbortedRef.current = true;
    recognitionRef.current?.abort();
    recognitionRef.current = null;
    setRecording(false);
  };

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
    try {
      await navigator.clipboard?.writeText(text);
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 1500);
    } catch {
      // ignore clipboard permission errors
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

  return (
    <div className="flex-1 flex flex-col min-h-0 bg-[var(--surface-primary)]">
      <div
        ref={scrollRef}
        aria-live="polite"
        className="flex-1 overflow-y-auto px-4 sm:px-6 py-6 space-y-5"
      >
        {loadingHistory ? (
          <div className="max-w-3xl mx-auto space-y-4">
            <div className="h-12 w-2/3 rounded-2xl bg-white border border-[var(--border-default)] animate-pulse" />
            <div className="h-20 w-3/4 rounded-2xl bg-white border border-[var(--border-default)] animate-pulse" />
          </div>
        ) : messages.length === 0 ? (
          <div className="max-w-2xl mx-auto pt-6 sm:pt-10 text-center space-y-5">
            <img
              src="/brand/assistant/welcome.svg"
              alt="Twiggy Genie assistant"
              width={240}
              height={160}
              className="w-60 h-auto mx-auto"
            />
            <div className="space-y-1.5">
              <BlurText
                text="What are you craving today?"
                effect="blur"
                animateBy="words"
                direction="top"
                trigger="load"
                delay={70}
                stepDuration={0.32}
                blur={6}
                distance={18}
                className="font-display text-2xl sm:text-3xl text-[var(--text-primary)] justify-center"
              />
              <ShinyText
                text="Tell Genie your budget, spice preference, or delivery time — dietary & allergen guardrails are always protected."
                color="#53645A"
                shineColor="#173D34"
                speed={3.2}
                shineWidth={35}
                className="text-sm max-w-lg mx-auto"
              />
            </div>
            <img
              src="/brand/decor/table-divider.svg"
              alt=""
              aria-hidden="true"
              width={200}
              height={24}
              className="w-40 h-auto mx-auto opacity-60"
            />
            <AnimatedContent
              trigger="mount"
              distance={16}
              duration={0.45}
              stagger={0.07}
              className="grid sm:grid-cols-3 gap-2.5 text-left"
            >
              {SUGGESTED_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => onSend(prompt)}
                  className="bg-white hover:border-[var(--brand-primary)] border border-[var(--border-default)] rounded-xl p-3.5 text-xs text-[var(--text-primary)] transition shadow-xs cursor-pointer"
                >
                  {prompt}
                </button>
              ))}
            </AnimatedContent>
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
              .map((msg, idx, visibleMsgs) => {
                const isLastMsg = idx === visibleMsgs.length - 1;
                const isThinking = streaming && msg.role === "assistant" && !msg.content && isLastMsg;
                const isStreamingText =
                  streaming && msg.role === "assistant" && Boolean(msg.content) && isLastMsg;
                return (
                  <div
                    key={msg.id}
                    className={`flex flex-col ${msg.role === "user" ? "items-end" : "items-start"}`}
                  >
                    <div className="flex items-start gap-2.5 max-w-[92%] sm:max-w-[84%]">
                      {msg.role === "assistant" && (
                        <img
                          src="/brand/assistant/avatar.svg"
                          alt=""
                          aria-hidden="true"
                          width={32}
                          height={32}
                          className={`h-8 w-8 rounded-full border bg-white shrink-0 mt-0.5 transition-all ${
                            isThinking || isStreamingText
                              ? "border-[var(--brand-accent)] ring-2 ring-[var(--brand-accent)]/45 animate-pulse"
                              : "border-[var(--border-default)]"
                          }`}
                        />
                      )}
                      <div
                        className={`rounded-2xl px-4 py-3 text-sm shadow-xs ${
                          msg.role === "user"
                            ? "bg-[var(--brand-primary)] text-[#FBF8F1] rounded-br-xs"
                            : "bg-white text-[var(--text-primary)] border border-[var(--border-default)] rounded-bl-xs"
                        }`}
                      >
                        {msg.toolTraces && msg.toolTraces.length > 0 && (
                          <div className="mb-2.5 space-y-1.5">
                            {msg.toolTraces.map((trace) => {
                              const open = Boolean(expandedTraces[trace.id]);
                              return (
                                <div
                                  key={trace.id}
                                  className="rounded-xl bg-[var(--surface-primary)] border border-[var(--border-default)] px-2.5 py-1.5 text-xs text-[var(--text-secondary)]"
                                >
                                  <button
                                    type="button"
                                    onClick={() =>
                                      setExpandedTraces((p) => ({ ...p, [trace.id]: !open }))
                                    }
                                    className="w-full flex items-center justify-between gap-2 text-left"
                                  >
                                    <span className="flex items-center gap-1.5 font-medium text-[var(--text-primary)]">
                                      <BrandIcon
                                        name={trace.status === "running" ? "loading" : "sliders"}
                                        size={16}
                                        className={
                                          trace.status === "running"
                                            ? "animate-spin text-[var(--brand-primary)]"
                                            : "text-[var(--brand-organic)]"
                                        }
                                      />
                                      {trace.description}
                                    </span>
                                    <span className="text-[11px] font-medium shrink-0">
                                      {open ? "Hide" : "Details"}
                                    </span>
                                  </button>
                                  {open && trace.result && (
                                    <pre className="mt-1.5 text-[11px] bg-white rounded-lg p-2 overflow-x-auto border border-[var(--border-default)] max-h-40">
                                      {JSON.stringify(trace.result, null, 2)}
                                    </pre>
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        )}

                        {isThinking ? (
                          <div className="space-y-2.5 py-0.5 min-w-[200px]">
                            <div className="flex items-center gap-2.5 text-xs">
                              <span className="inline-flex items-center gap-1" aria-hidden="true">
                                <span className="genie-dot h-2 w-2 rounded-full bg-[var(--brand-primary)]" />
                                <span className="genie-dot h-2 w-2 rounded-full bg-[var(--brand-primary)]" />
                                <span className="genie-dot h-2 w-2 rounded-full bg-[var(--brand-primary)]" />
                              </span>
                              <ShinyText
                                text="Genie is thinking..."
                                color="#53645A"
                                shineColor="#173D34"
                                speed={1.6}
                                shineWidth={50}
                                className="font-medium"
                              />
                            </div>
                            <div className="space-y-1.5" aria-hidden="true">
                              <div className="h-2 w-44 rounded-full bg-[var(--surface-secondary)] animate-pulse" />
                              <div className="h-2 w-32 rounded-full bg-[var(--surface-secondary)] animate-pulse" />
                            </div>
                          </div>
                        ) : (
                          <div className="whitespace-pre-wrap leading-relaxed">
                            {msg.content}
                            {isStreamingText && (
                              <span
                                aria-hidden="true"
                                className="inline-block w-2 h-2 ml-1.5 rounded-full bg-[var(--brand-accent)] animate-pulse align-middle"
                              />
                            )}
                          </div>
                        )}

                        {msg.role === "assistant" && msg.content && (
                          <div className="mt-2 pt-1.5 border-t border-[var(--border-default)]/60 flex items-center justify-between text-[11px] text-[var(--text-secondary)]">
                            <span>{msg.timestamp}</span>
                            <button
                              type="button"
                              onClick={() => handleCopy(msg.id, msg.content)}
                              className="inline-flex items-center gap-1 hover:text-[var(--text-primary)]"
                            >
                              {copiedId === msg.id ? (
                                <>
                                  <BrandIcon
                                    name="success"
                                    size={16}
                                    className="text-[var(--status-success)]"
                                  />
                                  Copied
                                </>
                              ) : (
                                <>
                                  <BrandIcon name="order" size={16} />
                                  Copy
                                </>
                              )}
                            </button>
                          </div>
                        )}
                        {msg.role === "user" && (
                          <div className="mt-1 text-[10px] text-[#CAD7C8] text-right">
                            {msg.timestamp}
                          </div>
                        )}
                      </div>
                    </div>

                    {msg.restaurants && msg.restaurants.length > 0 && (
                      <div className="mt-2.5 w-full sm:pl-[42px] grid sm:grid-cols-2 gap-2.5">
                        {msg.restaurants.slice(0, 8).map((r) => (
                          <button
                            key={r.restaurant_id}
                            type="button"
                            onClick={() =>
                              onSend(
                                `Show me all dishes from ${r.restaurant_name} (${r.restaurant_id})`
                              )
                            }
                            className="group text-left bg-white rounded-2xl border border-[var(--border-default)] p-4 shadow-xs hover:border-[var(--brand-primary)] transition flex flex-col justify-between gap-2.5 cursor-pointer"
                          >
                            <div className="flex items-start justify-between gap-2">
                              <div>
                                <h4 className="font-semibold text-sm text-[var(--text-primary)]">
                                  {r.restaurant_name}
                                </h4>
                                <p className="text-xs text-[var(--text-secondary)] mt-0.5">
                                  {r.cuisine} · {r.city}
                                </p>
                              </div>
                              <span
                                className={`px-2 py-0.5 rounded-full text-[11px] font-semibold shrink-0 ${
                                  r.is_open
                                    ? "bg-[var(--brand-secondary)]/50 text-[var(--brand-primary)]"
                                    : "bg-[var(--surface-secondary)] text-[var(--text-secondary)]"
                                }`}
                              >
                                {r.is_open ? "Open" : "Closed"}
                              </span>
                            </div>
                            <div className="flex items-center justify-between text-xs pt-2 border-t border-[var(--border-default)]/60">
                              <span className="text-[var(--text-secondary)]">
                                ★ {r.restaurant_rating.toFixed(1)}
                                {r.estimated_eta_minutes !== null
                                  ? ` · ${r.estimated_eta_minutes} min ETA`
                                  : ""}
                              </span>
                              <span className="font-semibold text-[var(--brand-primary)] group-hover:translate-x-0.5 transition-transform">
                                View Menu →
                              </span>
                            </div>
                          </button>
                        ))}
                      </div>
                    )}

                    {msg.dishes && msg.dishes.length > 0 && (
                      <div className="mt-2.5 w-full sm:pl-[42px] grid sm:grid-cols-2 gap-2.5">
                        {msg.dishes.slice(0, 12).map((dish) => (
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
                      <div className="mt-2.5 w-full sm:pl-[42px]">
                        <div className="max-w-lg">
                          <OrderPreviewCard
                            preview={msg.preview}
                            onConfirm={onConfirmOrder}
                            disabled={
                              pendingConfirmationId !== undefined &&
                              pendingConfirmationId !== msg.preview.confirmation_id
                            }
                          />
                        </div>
                      </div>
                    )}

                    {msg.orderPlaced && (
                      <div className="mt-2.5 w-full sm:pl-[42px]">
                        <div className="max-w-lg rounded-2xl bg-[var(--brand-secondary)]/30 border border-[var(--brand-organic)]/40 p-4 text-xs text-[var(--text-primary)] space-y-2">
                        <div className="flex items-center gap-3">
                          <img
                            src="/brand/illustrations/order-success.svg"
                            alt=""
                            width={60}
                            height={40}
                            className="w-14 h-auto shrink-0"
                          />
                          <div className="min-w-0 flex-1">
                            <p className="font-semibold flex items-center gap-1.5">
                              <BrandIcon
                                name="success"
                                size={16}
                                className="text-[var(--status-success)] shrink-0"
                              />
                              Order Placed ({msg.orderPlaced.status})
                            </p>
                            <p className="tabular-price text-[var(--text-secondary)] mt-0.5">
                              {msg.orderPlaced.restaurant_name} • ₹{msg.orderPlaced.total_amount} •
                              ETA {msg.orderPlaced.eta_minutes} min
                            </p>
                          </div>
                        </div>
                        {(onTrackOrder || onCancelOrder) && (
                          <div className="flex items-center gap-2 pt-1">
                            {onTrackOrder && (
                              <button
                                type="button"
                                onClick={() => void onTrackOrder(msg.orderPlaced!.id)}
                                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-[var(--border-default)] text-[var(--text-primary)] hover:bg-[var(--surface-secondary)] font-medium"
                              >
                                <BrandIcon name="refresh" size={16} />
                                Refresh Status
                              </button>
                            )}
                            {onCancelOrder &&
                              (msg.orderPlaced.status === "PLACED" ||
                                msg.orderPlaced.status === "ACCEPTED") && (
                                <button
                                  type="button"
                                  onClick={() => void onCancelOrder(msg.orderPlaced!.id)}
                                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-[var(--status-error)]/30 text-[var(--status-error)] hover:bg-[#A03938]/10 font-medium"
                                >
                                  <BrandIcon name="cancel" size={16} />
                                  Cancel Order
                                </button>
                              )}
                          </div>
                        )}
                      </div>
                      </div>
                    )}
                  </div>
                );
              })}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      {error && (
        <div
          role="alert"
          className="mx-4 sm:mx-6 mb-2 rounded-xl bg-[#A03938]/10 border border-[var(--status-error)]/30 px-3.5 py-2.5 text-xs text-[var(--status-error)] flex flex-wrap items-center justify-between gap-2"
        >
          <div className="inline-flex items-start gap-2">
            <BrandIcon name="error" size={16} className="shrink-0 mt-0.5" />
            <div>
              <span>{error}</span>
              {/budget/i.test(error) && (
                <span className="block text-[11px] text-[var(--text-secondary)] mt-0.5">
                  You capped your default budget. Change your preference to add this item.
                </span>
              )}
            </div>
          </div>
          <div className="flex items-center gap-3 shrink-0">
            {/budget/i.test(error) && onOpenBudgetSettings && (
              <button
                type="button"
                onClick={onOpenBudgetSettings}
                className="px-2.5 py-1 rounded-lg bg-[var(--brand-primary)] text-white font-semibold hover:opacity-95 transition cursor-pointer"
              >
                Change Budget
              </button>
            )}
            {onRetry && !streaming && (
              <button
                type="button"
                onClick={onRetry}
                className="font-semibold underline cursor-pointer"
              >
                Retry
              </button>
            )}
          </div>
        </div>
      )}

      <div className="p-3 sm:p-4 bg-white border-t border-[var(--border-default)] space-y-2">
        <div className="max-w-3xl mx-auto flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex items-center gap-2">
            {recording ? (
              <>
                <span className="inline-flex items-center gap-1.5 text-[var(--status-error)] font-semibold">
                  ● Listening...
                </span>
                <button
                  type="button"
                  onClick={stopVoiceInput}
                  className="px-2.5 py-1 rounded-lg bg-[var(--brand-primary)] text-white font-medium"
                >
                  Stop Mic
                </button>
                <button
                  type="button"
                  onClick={cancelVoiceInput}
                  className="px-2.5 py-1 rounded-lg border border-[var(--border-default)] text-[var(--text-secondary)]"
                >
                  Cancel
                </button>
              </>
            ) : (
              <button
                type="button"
                aria-label="Start voice input"
                onClick={startVoiceInput}
                disabled={streaming}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-[var(--border-default)] text-[var(--text-primary)] hover:bg-[var(--surface-secondary)] disabled:opacity-50 font-medium"
              >
                <BrandIcon name="voice" size={16} />
                <span>Voice Input</span>
              </button>
            )}
            <button
              type="button"
              aria-pressed={voiceReplyEnabled}
              onClick={() => {
                if (voiceReplyEnabled) stopSpeaking();
                setVoiceReplyEnabled((v) => !v);
              }}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border font-medium ${
                voiceReplyEnabled
                  ? "bg-[var(--brand-secondary)]/50 border-[var(--brand-organic)] text-[var(--brand-primary)]"
                  : "border-[var(--border-default)] text-[var(--text-secondary)]"
              }`}
            >
              <span>{voiceReplyEnabled ? "Voice Replies: On" : "Voice Replies: Off"}</span>
            </button>
            {speaking && (
              <button
                type="button"
                onClick={stopSpeaking}
                className="px-2.5 py-1 rounded-lg border border-[var(--status-error)]/40 text-[var(--status-error)] font-medium"
              >
                Stop Speaking
              </button>
            )}
          </div>
          {voiceError && (
            <span role="status" className="text-[var(--status-warning)]">
              {voiceError}
            </span>
          )}
        </div>

        <div className="max-w-3xl mx-auto flex items-end gap-2">
          <textarea
            rows={2}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask Genie to find dishes, update cart, or preview order..."
            className="flex-1 resize-none rounded-xl border border-[var(--border-default)] bg-[var(--surface-primary)]/40 px-3.5 py-2 text-sm text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--brand-primary)] max-h-32"
          />
          {streaming ? (
            <button
              type="button"
              onClick={onStop}
              aria-label="Stop generation"
              className="min-h-[42px] rounded-xl bg-[var(--brand-primary)] hover:opacity-95 text-[var(--surface-primary)] px-4 py-2.5 text-sm font-medium flex items-center gap-1.5"
            >
              <BrandIcon name="cancel" size={16} />
              Stop
            </button>
          ) : (
            <button
              type="button"
              disabled={!input.trim()}
              onClick={submit}
              aria-label="Send message"
              className="min-h-[42px] rounded-xl bg-[var(--brand-primary)] hover:opacity-95 disabled:opacity-40 text-[var(--surface-primary)] px-4 py-2.5 text-sm font-medium flex items-center gap-1.5 transition"
            >
              <BrandIcon name="chat" size={16} />
              Send
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
