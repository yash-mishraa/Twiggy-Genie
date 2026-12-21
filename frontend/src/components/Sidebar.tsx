"use client";

import { useEffect, useState } from "react";
import {
  Address,
  ConversationSummary,
  DietType,
  PreferenceMemory,
  UserProfile,
} from "@/lib/types";
import { BrandIcon } from "./BrandIcon";
import LineSidebar from "./reactbits/LineSidebar";

const ALLERGENS = ["peanut", "dairy", "gluten", "tree_nut", "soy", "egg", "shellfish"];
const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

interface SidebarProps {
  conversations: ConversationSummary[];
  activeConversationId: string | null;
  profile: UserProfile | null;
  addresses?: Address[];
  preferenceMemory?: PreferenceMemory | null;
  openSettingsTab?: "diet" | "addresses" | "memory" | null;
  onSettingsHandled?: () => void;
  onNewConversation: () => void;
  onSelectConversation: (id: string) => void;
  onDeleteConversation: (id: string) => void;
  onUpdateProfile: (payload: {
    diet: DietType;
    allergens: string[];
    default_budget: number | null;
  }) => Promise<void>;
  onCreateAddress?: (payload: {
    label: string;
    address_line: string;
    city: string;
    is_default: boolean;
  }) => Promise<void>;
  onUpdateAddress?: (
    addressId: string,
    payload: {
      label: string;
      address_line: string;
      city: string;
      is_default: boolean;
    }
  ) => Promise<void>;
  onSetDefaultAddress?: (addressId: string) => Promise<void>;
  onDeleteAddress?: (addressId: string) => Promise<void>;
  onUpdatePreferences?: (payload: {
    explicit_likes: string[];
    explicit_dislikes: string[];
  }) => Promise<void>;
  onClearPreferences?: () => Promise<void>;
  onLogout: () => void;
  onCloseMobile?: () => void;
}

export function Sidebar({
  conversations,
  activeConversationId,
  profile,
  addresses = [],
  preferenceMemory = null,
  openSettingsTab = null,
  onSettingsHandled,
  onNewConversation,
  onSelectConversation,
  onDeleteConversation,
  onUpdateProfile,
  onCreateAddress,
  onUpdateAddress,
  onSetDefaultAddress,
  onDeleteAddress,
  onUpdatePreferences,
  onClearPreferences,
  onLogout,
  onCloseMobile,
}: SidebarProps) {
  const [editingProfile, setEditingProfile] = useState(false);
  const [modalTab, setModalTab] = useState<"diet" | "addresses" | "memory">("diet");
  const isDialogOpen = editingProfile || Boolean(openSettingsTab);
  const activeModalTab = openSettingsTab ?? modalTab;
  const [diet, setDiet] = useState<DietType>(profile?.diet ?? "veg");
  const [allergens, setAllergens] = useState<string[]>(profile?.allergens ?? []);
  const [budget, setBudget] = useState(
    profile?.default_budget != null ? String(profile.default_budget) : ""
  );
  const [saving, setSaving] = useState(false);
  const [profileError, setProfileError] = useState<string | null>(null);

  // Address form state
  const [editingAddressId, setEditingAddressId] = useState<string | null>(null);
  const [addrLabel, setAddrLabel] = useState("");
  const [addrLine, setAddrLine] = useState("");
  const [addrCity, setAddrCity] = useState("Bengaluru");
  const [addrDefault, setAddrDefault] = useState(true);

  // Memory form state
  const [likesText, setLikesText] = useState("");
  const [dislikesText, setDislikesText] = useState("");

  useEffect(() => {
    if (!isDialogOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setEditingProfile(false);
        onSettingsHandled?.();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isDialogOpen, onSettingsHandled]);

  const openEditor = (tab: "diet" | "addresses" | "memory" = "diet") => {
    if (profile) {
      setDiet(profile.diet);
      setAllergens(profile.allergens);
      setBudget(profile.default_budget != null ? String(profile.default_budget) : "");
    }
    if (preferenceMemory) {
      setLikesText(preferenceMemory.explicit_likes.join(", "));
      setDislikesText(preferenceMemory.explicit_dislikes.join(", "));
    }
    setModalTab(tab);
    setProfileError(null);
    setEditingProfile(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setProfileError(null);
    try {
      await onUpdateProfile({
        diet,
        allergens,
        default_budget: budget.trim() ? Number(budget) : null,
      });
      setEditingProfile(false);
    } catch (err) {
      setProfileError(err instanceof Error ? err.message : "Could not save preferences");
    } finally {
      setSaving(false);
    }
  };

  const resetAddressForm = () => {
    setEditingAddressId(null);
    setAddrLabel("");
    setAddrLine("");
    setAddrCity("Bengaluru");
    setAddrDefault(addresses.length === 0);
  };

  const handleSaveAddress = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!addrLabel.trim() || !addrLine.trim()) {
      setProfileError("Label and street/locality address are required.");
      return;
    }
    setSaving(true);
    setProfileError(null);
    try {
      const payload = {
        label: addrLabel.trim(),
        address_line: addrLine.trim(),
        city: addrCity,
        is_default: addrDefault,
      };
      if (editingAddressId && onUpdateAddress) {
        await onUpdateAddress(editingAddressId, payload);
      } else if (onCreateAddress) {
        await onCreateAddress(payload);
      }
      resetAddressForm();
    } catch (err) {
      setProfileError(err instanceof Error ? err.message : "Could not save address");
    } finally {
      setSaving(false);
    }
  };

  const handleSaveMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!onUpdatePreferences) return;
    setSaving(true);
    setProfileError(null);
    try {
      const likes = likesText
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const dislikes = dislikesText
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      await onUpdatePreferences({ explicit_likes: likes, explicit_dislikes: dislikes });
    } catch (err) {
      setProfileError(err instanceof Error ? err.message : "Could not update memory");
    } finally {
      setSaving(false);
    }
  };

  const topEntries = (scores: Record<string, number>) =>
    Object.entries(scores)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 3)
      .map(([k]) => k);

  return (
    <aside className="h-full flex flex-col bg-[#173D34] text-[#FBF8F1]">
      <div className="p-4 border-b border-[#57736A]/45 flex items-center justify-between gap-2">
        <img
          src="/brand/logos/twiggy-genie-logo-dark.svg"
          alt="Twiggy Genie"
          width={164}
          height={36}
          className="h-9 w-auto"
        />
        {onCloseMobile && (
          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close sidebar"
            className="lg:hidden p-1 text-[#CAD7C8] hover:text-[#FBF8F1]"
          >
            <BrandIcon name="cancel" size={20} />
          </button>
        )}
      </div>

      <div className="p-3">
        <button
          type="button"
          onClick={onNewConversation}
          className="w-full min-h-[42px] rounded-xl bg-[#F5B585] hover:bg-[#F5B585]/90 text-[#173D34] font-semibold text-sm py-2.5 px-3 transition flex items-center justify-center gap-2"
        >
          <BrandIcon name="plus" size={16} />
          New Order Chat
        </button>
      </div>

      <div className="px-3 pb-2 border-b border-[#57736A]/35">
        <LineSidebar
          items={["Dietary & Budget", "Delivery Addresses", "Preference Memory"]}
          accentColor="#F5B585"
          textColor="#CAD7C8"
          markerColor="#57736A"
          markerLength={18}
          markerGap={8}
          maxShift={10}
          itemGap={8}
          fontSize={0.82}
          showIndex={false}
          activeIndex={
            editingProfile
              ? modalTab === "diet"
                ? 0
                : modalTab === "addresses"
                  ? 1
                  : 2
              : null
          }
          onItemClick={(idx) => {
            setModalTab(idx === 0 ? "diet" : idx === 1 ? "addresses" : "memory");
            setEditingProfile(true);
          }}
        />
      </div>

      <div className="flex-1 overflow-y-auto px-3 space-y-1">
        <p className="text-[11px] font-semibold uppercase tracking-wider text-[#CAD7C8] px-2 py-1">
          Conversations
        </p>
        {conversations.length === 0 ? (
          <p className="text-xs text-[#CAD7C8]/80 px-2 py-2">No previous chats yet.</p>
        ) : (
          conversations.map((conv) => {
            const active = conv.id === activeConversationId;
            return (
              <div
                key={conv.id}
                className={`group flex items-center gap-2 rounded-xl px-2.5 py-2 text-xs transition cursor-pointer ${
                  active
                    ? "bg-[#1D3B33] text-[#FBF8F1] font-medium border border-[#57736A]/50"
                    : "text-[#CAD7C8] hover:bg-[#1D3B33]/70 hover:text-[#FBF8F1]"
                }`}
                onClick={() => onSelectConversation(conv.id)}
              >
                <BrandIcon name="chat" size={16} className="shrink-0 opacity-75" />
                <span className="truncate flex-1">{conv.title}</span>
                <button
                  type="button"
                  aria-label="Delete conversation"
                  onClick={(e) => {
                    e.stopPropagation();
                    onDeleteConversation(conv.id);
                  }}
                  className="opacity-0 group-hover:opacity-100 text-[#CAD7C8] hover:text-[#FFA8A2] transition"
                >
                  <BrandIcon name="cancel" size={16} />
                </button>
              </div>
            );
          })
        )}
      </div>

      <div className="p-3 border-t border-[#57736A]/45 space-y-2">
        {profile && (
          <button
            type="button"
            onClick={() => openEditor("diet")}
            className="w-full rounded-xl bg-[#1D3B33] hover:bg-[#1D3B33]/80 border border-[#57736A]/40 px-3 py-2 text-left transition flex items-center justify-between"
          >
            <div className="min-w-0">
              <p className="text-xs font-semibold text-[#FBF8F1] uppercase">{profile.diet}</p>
              <p className="tabular-price text-[11px] text-[#CAD7C8] truncate">
                {profile.allergens.length > 0
                  ? `No ${profile.allergens.join(", ")}`
                  : "No allergens"}{" "}
                {profile.default_budget != null ? `• ₹${profile.default_budget}` : ""}
              </p>
            </div>
            <BrandIcon name="sliders" size={16} className="text-[#B9CF9A] shrink-0" />
          </button>
        )}

        <button
          type="button"
          onClick={onLogout}
          className="w-full rounded-xl px-3 py-2 text-xs text-[#CAD7C8] hover:bg-[#1D3B33] hover:text-[#FBF8F1] transition flex items-center gap-2"
        >
          <BrandIcon name="settings" size={16} />
          Sign Out
        </button>
      </div>

      {isDialogOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="profile-dialog-title"
          className="fixed inset-0 z-50 bg-[#122D27]/65 flex items-center justify-center p-4"
        >
          <div className="bg-white text-[var(--text-primary)] rounded-2xl border border-[var(--border-default)] max-w-md w-full p-5 space-y-4 shadow-xl max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <h3 id="profile-dialog-title" className="font-display text-lg">
                Dietary Preferences
              </h3>
              <button
                type="button"
                aria-label="Close preferences"
                onClick={() => {
                  setEditingProfile(false);
                  onSettingsHandled?.();
                }}
                className="text-[var(--text-secondary)] hover:text-[var(--text-primary)] p-1"
              >
                <BrandIcon name="cancel" size={20} />
              </button>
            </div>

            <div className="grid grid-cols-3 gap-1 bg-[var(--surface-secondary)] p-1 rounded-xl text-xs font-medium">
              {(["diet", "addresses", "memory"] as const).map((tab) => (
                <button
                  key={tab}
                  type="button"
                  onClick={() => {
                    onSettingsHandled?.();
                    setModalTab(tab);
                    if (tab === "memory" && preferenceMemory) {
                      setLikesText(preferenceMemory.explicit_likes.join(", "));
                      setDislikesText(preferenceMemory.explicit_dislikes.join(", "));
                    }
                    setEditingProfile(true);
                    setProfileError(null);
                  }}
                  className={`py-1.5 rounded-lg capitalize transition ${
                    activeModalTab === tab
                      ? "bg-white text-[var(--text-primary)] shadow-xs font-semibold"
                      : "text-[var(--text-secondary)]"
                  }`}
                >
                  {tab === "diet" ? "Diet & Budget" : tab === "addresses" ? "Addresses" : "Memory"}
                </button>
              ))}
            </div>

            {profileError && (
              <p role="alert" className="text-xs text-[var(--status-error)]">
                {profileError}
              </p>
            )}

            {activeModalTab === "diet" && (
              <form onSubmit={handleSave} className="space-y-4">
                <div>
                  <label className="block text-xs font-semibold text-[var(--text-primary)] mb-1">
                    Diet
                  </label>
                  <select
                    value={diet}
                    onChange={(e) => setDiet(e.target.value as DietType)}
                    className="w-full rounded-xl border border-[var(--border-default)] px-3 py-2 text-sm bg-white"
                  >
                    <option value="veg">Vegetarian</option>
                    <option value="jain">Jain</option>
                    <option value="eggetarian">Eggetarian</option>
                    <option value="nonveg">Non-Veg</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-[var(--text-primary)] mb-1">
                    Default Budget (₹)
                  </label>
                  <input
                    type="number"
                    min={0}
                    value={budget}
                    onChange={(e) => setBudget(e.target.value)}
                    className="tabular-price w-full rounded-xl border border-[var(--border-default)] px-3 py-2 text-sm"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-[var(--text-primary)] mb-1.5">
                    Allergens
                  </label>
                  <div className="flex flex-wrap gap-1.5">
                    {ALLERGENS.map((item) => {
                      const active = allergens.includes(item);
                      return (
                        <button
                          key={item}
                          type="button"
                          onClick={() =>
                            setAllergens((prev) =>
                              prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item]
                            )
                          }
                          className={`px-2.5 py-1 rounded-full text-xs border ${
                            active
                              ? "bg-[var(--brand-accent)]/35 border-[var(--brand-accent)] text-[var(--text-primary)] font-semibold"
                              : "bg-[var(--surface-primary)] border-[var(--border-default)] text-[var(--text-secondary)]"
                          }`}
                        >
                          {item}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <button
                  type="submit"
                  disabled={saving}
                  className="w-full min-h-[42px] rounded-xl bg-[var(--brand-primary)] hover:opacity-95 text-[var(--surface-primary)] font-semibold py-2 text-sm"
                >
                  {saving ? "Saving..." : "Save Preferences"}
                </button>
              </form>
            )}

            {activeModalTab === "addresses" && (
              <div className="space-y-4">
                {addresses.length === 0 ? (
                  <p className="text-xs text-[var(--text-secondary)] bg-[var(--surface-primary)] border border-[var(--border-default)] rounded-xl p-3">
                    No saved addresses yet. Orders currently use the city-center fallback until you
                    add a delivery address below.
                  </p>
                ) : (
                  <div className="space-y-2 max-h-48 overflow-y-auto">
                    {addresses.map((addr) => (
                      <div
                        key={addr.id}
                        className="rounded-xl border border-[var(--border-default)] p-2.5 text-xs space-y-1.5"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[var(--text-primary)]">
                            {addr.label} • {addr.city}
                          </span>
                          {addr.is_default && (
                            <span className="px-2 py-0.5 rounded-full bg-[var(--brand-secondary)]/50 text-[var(--brand-primary)] text-[10px] font-semibold">
                              Default
                            </span>
                          )}
                        </div>
                        <p className="text-[var(--text-secondary)]">{addr.address_line}</p>
                        <div className="flex items-center gap-3 pt-1">
                          {!addr.is_default && onSetDefaultAddress && (
                            <button
                              type="button"
                              onClick={() => void onSetDefaultAddress(addr.id)}
                              className="font-semibold text-[var(--brand-primary)] underline"
                            >
                              Set Default
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => {
                              setEditingAddressId(addr.id);
                              setAddrLabel(addr.label);
                              setAddrLine(addr.address_line);
                              setAddrCity(addr.city);
                              setAddrDefault(addr.is_default);
                            }}
                            className="font-medium text-[var(--text-secondary)] underline"
                          >
                            Edit
                          </button>
                          {onDeleteAddress && (
                            <button
                              type="button"
                              onClick={async () => {
                                setProfileError(null);
                                try {
                                  await onDeleteAddress(addr.id);
                                } catch (err) {
                                  setProfileError(
                                    err instanceof Error ? err.message : "Could not delete address"
                                  );
                                }
                              }}
                              className="font-medium text-[var(--status-error)] underline"
                            >
                              Delete
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                <form
                  onSubmit={handleSaveAddress}
                  className="space-y-2.5 pt-2 border-t border-[var(--border-default)]"
                >
                  <p className="text-xs font-semibold text-[var(--text-primary)]">
                    {editingAddressId ? "Edit Address" : "Add Delivery Address"}
                  </p>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="text"
                      placeholder="Label (e.g. Home)"
                      value={addrLabel}
                      onChange={(e) => setAddrLabel(e.target.value)}
                      className="rounded-xl border border-[var(--border-default)] px-3 py-1.5 text-xs"
                    />
                    <select
                      value={addrCity}
                      onChange={(e) => setAddrCity(e.target.value)}
                      className="rounded-xl border border-[var(--border-default)] px-3 py-1.5 text-xs bg-white"
                    >
                      {CITIES.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>
                  <input
                    type="text"
                    placeholder="Street, area, landmark"
                    value={addrLine}
                    onChange={(e) => setAddrLine(e.target.value)}
                    className="w-full rounded-xl border border-[var(--border-default)] px-3 py-1.5 text-xs"
                  />
                  <label className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
                    <input
                      type="checkbox"
                      checked={addrDefault}
                      onChange={(e) => setAddrDefault(e.target.checked)}
                    />
                    Set as default address
                  </label>
                  <div className="flex items-center gap-2">
                    <button
                      type="submit"
                      disabled={saving}
                      className="flex-1 min-h-[38px] rounded-xl bg-[var(--brand-primary)] text-[var(--surface-primary)] font-semibold text-xs py-2"
                    >
                      {editingAddressId ? "Update Address" : "Add Address"}
                    </button>
                    {editingAddressId && (
                      <button
                        type="button"
                        onClick={resetAddressForm}
                        className="px-3 min-h-[38px] rounded-xl border border-[var(--border-default)] text-xs"
                      >
                        Cancel
                      </button>
                    )}
                  </div>
                </form>
              </div>
            )}

            {activeModalTab === "memory" && (
              <div className="space-y-4 text-xs">
                <div className="rounded-xl bg-[var(--surface-primary)] border border-[var(--border-default)] p-3 space-y-1.5">
                  <p className="font-semibold text-[var(--text-primary)]">
                    Learned from Past Orders ({preferenceMemory?.order_count ?? 0})
                  </p>
                  {preferenceMemory && preferenceMemory.order_count > 0 ? (
                    <>
                      <p className="text-[var(--text-secondary)]">
                        Top cuisines:{" "}
                        {topEntries(preferenceMemory.cuisine_scores).join(", ") || "—"}
                      </p>
                      <p className="text-[var(--text-secondary)]">
                        Frequent dishes:{" "}
                        {topEntries(preferenceMemory.dish_scores).join(", ") || "—"}
                      </p>
                      <p className="tabular-price text-[var(--text-secondary)]">
                        Typical spend:{" "}
                        {preferenceMemory.avg_spend != null
                          ? `₹${Math.round(preferenceMemory.avg_spend)}`
                          : "—"}
                      </p>
                    </>
                  ) : (
                    <p className="text-[var(--text-secondary)]">
                      No past orders yet. Completed orders softly inform future suggestions without
                      ever overriding your diet or allergens.
                    </p>
                  )}
                </div>

                <form onSubmit={handleSaveMemory} className="space-y-2.5">
                  <div>
                    <label className="block font-semibold text-[var(--text-primary)] mb-1">
                      Explicit Likes (comma-separated)
                    </label>
                    <input
                      type="text"
                      placeholder="e.g. Masala Dosa, Filter Coffee"
                      value={likesText}
                      onChange={(e) => setLikesText(e.target.value)}
                      className="w-full rounded-xl border border-[var(--border-default)] px-3 py-1.5 text-xs"
                    />
                  </div>
                  <div>
                    <label className="block font-semibold text-[var(--text-primary)] mb-1">
                      Explicit Dislikes (comma-separated)
                    </label>
                    <input
                      type="text"
                      placeholder="e.g. Mushroom, Extra Oil"
                      value={dislikesText}
                      onChange={(e) => setDislikesText(e.target.value)}
                      className="w-full rounded-xl border border-[var(--border-default)] px-3 py-1.5 text-xs"
                    />
                  </div>
                  <div className="flex items-center gap-2 pt-1">
                    <button
                      type="submit"
                      disabled={saving}
                      className="flex-1 min-h-[38px] rounded-xl bg-[var(--brand-primary)] text-[var(--surface-primary)] font-semibold text-xs py-2"
                    >
                      Save Memory
                    </button>
                    {onClearPreferences && (
                      <button
                        type="button"
                        disabled={saving}
                        onClick={async () => {
                          await onClearPreferences();
                          setLikesText("");
                          setDislikesText("");
                        }}
                        className="px-3 min-h-[38px] rounded-xl border border-[var(--status-error)]/40 text-[var(--status-error)] font-semibold text-xs"
                      >
                        Clear Memory
                      </button>
                    )}
                  </div>
                </form>
              </div>
            )}
          </div>
        </div>
      )}
    </aside>
  );
}
