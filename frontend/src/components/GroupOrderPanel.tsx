"use client";

import { useEffect, useState } from "react";
import {
  addGroupItemApi,
  cancelGroupApi,
  confirmGroupApi,
  createGroupApi,
  fetchGroupsApi,
  getGroupApi,
  joinGroupApi,
  leaveGroupApi,
  lockGroupApi,
  previewGroupApi,
  removeGroupItemApi,
} from "@/lib/api";
import { GroupOrder, Order, OrderPreview } from "@/lib/types";
import { BrandIcon } from "./BrandIcon";
import { OrderPreviewCard } from "./OrderPreviewCard";

interface GroupOrderPanelProps {
  token: string;
  currentUserId: string | null;
  selectedAddressId: string | null;
  onOrderPlaced: (order: Order) => void;
}

export function GroupOrderPanel({
  token,
  currentUserId,
  selectedAddressId,
  onOrderPlaced,
}: GroupOrderPanelProps) {
  const [groups, setGroups] = useState<GroupOrder[]>([]);
  const [activeGroup, setActiveGroup] = useState<GroupOrder | null>(null);
  const [title, setTitle] = useState("Team Lunch");
  const [displayName, setDisplayName] = useState("Host");
  const [joinCode, setJoinCode] = useState("");
  const [joinName, setJoinName] = useState("Guest");
  const [dishId, setDishId] = useState("D0001");
  const [qty, setQty] = useState(1);
  const [instructions, setInstructions] = useState("");
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchGroupsApi(token)
      .then((list) => {
        if (!active) return;
        setGroups(list);
        setActiveGroup((prev) =>
          prev ? list.find((g) => g.id === prev.id) ?? list[0] ?? null : list[0] ?? null
        );
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Could not load group orders");
      });
    return () => {
      active = false;
    };
  }, [token]);

  const runAction = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Group action failed");
    } finally {
      setBusy(false);
    }
  };

  const isHost = Boolean(activeGroup && currentUserId && activeGroup.host_user_id === currentUserId);

  return (
    <section className="flex-1 overflow-y-auto p-4 sm:p-6 bg-[var(--surface-primary)]">
      <div className="max-w-4xl mx-auto space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-display text-xl text-[var(--text-primary)]">Group Ordering</h2>
            <p className="text-xs text-[var(--text-secondary)]">
              Create or join a shared order. Host locks and funds the consolidated checkout.
            </p>
          </div>
          {activeGroup && (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void runAction(async () => {
                  const refreshed = await getGroupApi(token, activeGroup.id);
                  setActiveGroup(refreshed);
                })
              }
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white border border-[var(--border-default)] text-xs font-medium text-[var(--text-primary)]"
            >
              <BrandIcon name="refresh" size={16} />
              Refresh Group
            </button>
          )}
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-xl bg-[#A03938]/10 border border-[var(--status-error)]/30 px-3.5 py-2 text-xs text-[var(--status-error)] flex items-center justify-between"
          >
            <span>{error}</span>
            <button type="button" onClick={() => setError(null)} className="underline font-semibold">
              Dismiss
            </button>
          </div>
        )}

        <div className="grid sm:grid-cols-2 gap-4">
          <div className="bg-white rounded-2xl border border-[var(--border-default)] p-4 space-y-3">
            <h3 className="font-semibold text-sm text-[var(--text-primary)]">Create Group Order</h3>
            <div className="grid grid-cols-2 gap-2">
              <input
                type="text"
                aria-label="Group title"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Group title"
                className="rounded-xl border border-[var(--border-default)] px-3 py-1.5 text-xs"
              />
              <input
                type="text"
                aria-label="Host display name"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="Your name"
                className="rounded-xl border border-[var(--border-default)] px-3 py-1.5 text-xs"
              />
            </div>
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void runAction(async () => {
                  const created = await createGroupApi(token, {
                    title,
                    display_name: displayName,
                  });
                  setGroups((prev) => [created, ...prev]);
                  setActiveGroup(created);
                  setPreview(null);
                })
              }
              className="w-full min-h-[38px] rounded-xl bg-[var(--brand-primary)] text-[var(--surface-primary)] font-semibold text-xs py-2"
            >
              Create Group
            </button>
          </div>

          <div className="bg-white rounded-2xl border border-[var(--border-default)] p-4 space-y-3">
            <h3 className="font-semibold text-sm text-[var(--text-primary)]">Join Group Order</h3>
            <div className="grid grid-cols-2 gap-2">
              <input
                type="text"
                aria-label="Join code"
                value={joinCode}
                onChange={(e) => setJoinCode(e.target.value)}
                placeholder="Enter join code"
                className="rounded-xl border border-[var(--border-default)] px-3 py-1.5 text-xs"
              />
              <input
                type="text"
                aria-label="Guest display name"
                value={joinName}
                onChange={(e) => setJoinName(e.target.value)}
                placeholder="Your name"
                className="rounded-xl border border-[var(--border-default)] px-3 py-1.5 text-xs"
              />
            </div>
            <button
              type="button"
              disabled={busy || !joinCode.trim()}
              onClick={() =>
                void runAction(async () => {
                  const joined = await joinGroupApi(token, {
                    join_code: joinCode.trim(),
                    display_name: joinName,
                  });
                  setGroups((prev) => [joined, ...prev.filter((g) => g.id !== joined.id)]);
                  setActiveGroup(joined);
                  setJoinCode("");
                  setPreview(null);
                })
              }
              className="w-full min-h-[38px] rounded-xl bg-[var(--brand-secondary)] text-[var(--brand-primary)] font-semibold text-xs py-2"
            >
              Join with Code
            </button>
          </div>
        </div>

        {groups.length > 1 && (
          <div className="flex flex-wrap gap-2">
            {groups.map((g) => (
              <button
                key={g.id}
                type="button"
                onClick={() => {
                  setActiveGroup(g);
                  setPreview(null);
                }}
                className={`px-3 py-1.5 rounded-xl text-xs font-medium border ${
                  activeGroup?.id === g.id
                    ? "bg-[var(--brand-primary)] text-white border-[var(--brand-primary)]"
                    : "bg-white text-[var(--text-primary)] border-[var(--border-default)]"
                }`}
              >
                {g.title} ({g.status})
              </button>
            ))}
          </div>
        )}

        {activeGroup && (
          <div className="bg-white rounded-2xl border border-[var(--border-default)] p-5 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="font-display text-lg text-[var(--text-primary)]">
                    {activeGroup.title}
                  </h3>
                  <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-[var(--surface-secondary)] text-[var(--text-primary)]">
                    {activeGroup.status}
                  </span>
                </div>
                <p className="text-xs text-[var(--text-secondary)] mt-1">
                  Join code:{" "}
                  <code className="font-mono font-semibold text-[var(--text-primary)]">
                    {activeGroup.join_code}
                  </code>
                  {activeGroup.restaurant_name && ` • Restaurant: ${activeGroup.restaurant_name}`}
                </p>
              </div>
              <div className="text-right">
                <p className="text-[11px] text-[var(--text-secondary)]">Host-funded total</p>
                <p className="tabular-price text-lg font-bold text-[var(--text-primary)]">
                  ₹{activeGroup.total_amount}
                </p>
              </div>
            </div>

            <div className="grid sm:grid-cols-2 gap-3">
              <div className="rounded-xl bg-[var(--surface-primary)] border border-[var(--border-default)] p-3 space-y-1.5 text-xs">
                <p className="font-semibold text-[var(--text-primary)]">
                  Participants ({activeGroup.participants.length}) — Informational Split
                </p>
                {activeGroup.participants.map((p) => (
                  <div key={p.id} className="flex justify-between text-[var(--text-secondary)]">
                    <span>
                      {p.display_name} ({p.role})
                    </span>
                    <span className="tabular-price font-medium text-[var(--text-primary)]">
                      ₹{p.subtotal}
                    </span>
                  </div>
                ))}
              </div>

              {activeGroup.status === "OPEN" && (
                <div className="rounded-xl bg-[var(--surface-primary)] border border-[var(--border-default)] p-3 space-y-2 text-xs">
                  <p className="font-semibold text-[var(--text-primary)]">Add Your Dish</p>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      aria-label="Group dish ID"
                      value={dishId}
                      onChange={(e) => setDishId(e.target.value)}
                      placeholder="Dish ID (e.g. D0001)"
                      className="flex-1 rounded-lg border border-[var(--border-default)] bg-white px-2.5 py-1.5"
                    />
                    <input
                      type="number"
                      min={1}
                      max={20}
                      aria-label="Group dish quantity"
                      value={qty}
                      onChange={(e) => setQty(Number(e.target.value) || 1)}
                      className="w-16 rounded-lg border border-[var(--border-default)] bg-white px-2 py-1.5"
                    />
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <input
                      type="text"
                      value={instructions}
                      onChange={(e) => setInstructions(e.target.value)}
                      placeholder="Special instructions (optional)"
                      className="min-w-0 flex-1 rounded-lg border border-[var(--border-default)] bg-white px-2.5 py-1.5"
                    />
                    <button
                      type="button"
                      disabled={busy || !dishId.trim()}
                      onClick={() =>
                        void runAction(async () => {
                          const updated = await addGroupItemApi(token, activeGroup.id, {
                            dish_id: dishId.trim(),
                            quantity: qty,
                            special_instructions: instructions.trim() || undefined,
                          });
                          setActiveGroup(updated);
                          setInstructions("");
                        })
                      }
                      className="px-3 py-1.5 rounded-lg bg-[var(--brand-primary)] text-white font-semibold whitespace-nowrap shrink-0"
                    >
                      Add Item
                    </button>
                  </div>
                </div>
              )}
            </div>

            {activeGroup.items.length > 0 && (
              <div className="divide-y divide-[var(--border-default)]/60 text-xs">
                {activeGroup.items.map((item) => {
                  const canRemove =
                    activeGroup.status === "OPEN" &&
                    (isHost || item.user_id === currentUserId);
                  return (
                    <div key={item.id} className="py-2 flex items-center justify-between gap-2">
                      <div>
                        <span className="font-medium text-[var(--text-primary)]">
                          {item.quantity}x {item.dish_name}
                        </span>
                        <span className="text-[var(--text-secondary)]">
                          {" "}
                          — by {item.participant_name}
                          {item.special_instructions ? ` (${item.special_instructions})` : ""}
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="tabular-price font-semibold">₹{item.line_total}</span>
                        {canRemove && (
                          <button
                            type="button"
                            onClick={() =>
                              void runAction(async () => {
                                setActiveGroup(
                                  await removeGroupItemApi(token, activeGroup.id, item.id)
                                );
                              })
                            }
                            className="text-[var(--status-error)] underline"
                          >
                            Remove
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-[var(--border-default)]">
              {activeGroup.status === "OPEN" && isHost && (
                <button
                  type="button"
                  disabled={busy || activeGroup.items.length === 0}
                  onClick={() =>
                    void runAction(async () => {
                      setActiveGroup(await lockGroupApi(token, activeGroup.id));
                    })
                  }
                  className="px-3.5 py-2 rounded-xl bg-[var(--brand-accent)] text-[var(--brand-primary)] font-semibold text-xs disabled:opacity-50"
                >
                  Lock Group Order
                </button>
              )}

              {activeGroup.status === "LOCKED" && isHost && !preview && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    void runAction(async () => {
                      setPreview(
                        await previewGroupApi(token, activeGroup.id, selectedAddressId)
                      );
                    })
                  }
                  className="px-3.5 py-2 rounded-xl bg-[var(--brand-primary)] text-white font-semibold text-xs"
                >
                  Preview Group Checkout
                </button>
              )}

              {(activeGroup.status === "OPEN" || activeGroup.status === "LOCKED") && isHost && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    void runAction(async () => {
                      setActiveGroup(await cancelGroupApi(token, activeGroup.id));
                      setPreview(null);
                    })
                  }
                  className="px-3.5 py-2 rounded-xl border border-[var(--status-error)]/40 text-[var(--status-error)] font-semibold text-xs"
                >
                  Cancel Group
                </button>
              )}

              {activeGroup.status === "OPEN" && !isHost && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    void runAction(async () => {
                      await leaveGroupApi(token, activeGroup.id);
                      setGroups((prev) => prev.filter((g) => g.id !== activeGroup.id));
                      setActiveGroup(null);
                    })
                  }
                  className="px-3.5 py-2 rounded-xl border border-[var(--border-default)] text-xs font-medium"
                >
                  Leave Group
                </button>
              )}
            </div>

            {preview && activeGroup.status === "LOCKED" && (
              <OrderPreviewCard
                preview={preview}
                onConfirm={async (cid, hvAck) => {
                  const placed = await confirmGroupApi(token, activeGroup.id, cid, hvAck);
                  setPreview(null);
                  setActiveGroup(await getGroupApi(token, activeGroup.id));
                  onOrderPlaced(placed);
                }}
              />
            )}
          </div>
        )}
      </div>
    </section>
  );
}
