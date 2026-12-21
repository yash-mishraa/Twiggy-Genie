"use client";

import { useEffect, useState } from "react";
import { ConversationSummary, DietType, UserProfile } from "@/lib/types";
import { BrandIcon } from "./BrandIcon";

const ALLERGENS = ["peanut", "dairy", "gluten", "tree_nut", "soy", "egg", "shellfish"];

interface SidebarProps {
  conversations: ConversationSummary[];
  activeConversationId: string | null;
  profile: UserProfile | null;
  onNewConversation: () => void;
  onSelectConversation: (id: string) => void;
  onDeleteConversation: (id: string) => void;
  onUpdateProfile: (payload: {
    diet: DietType;
    allergens: string[];
    default_budget: number | null;
  }) => Promise<void>;
  onLogout: () => void;
  onCloseMobile?: () => void;
}

export function Sidebar({
  conversations,
  activeConversationId,
  profile,
  onNewConversation,
  onSelectConversation,
  onDeleteConversation,
  onUpdateProfile,
  onLogout,
  onCloseMobile,
}: SidebarProps) {
  const [editingProfile, setEditingProfile] = useState(false);
  const [diet, setDiet] = useState<DietType>(profile?.diet ?? "veg");
  const [allergens, setAllergens] = useState<string[]>(profile?.allergens ?? []);
  const [budget, setBudget] = useState(
    profile?.default_budget != null ? String(profile.default_budget) : ""
  );
  const [saving, setSaving] = useState(false);
  const [profileError, setProfileError] = useState<string | null>(null);

  useEffect(() => {
    if (!editingProfile) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setEditingProfile(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [editingProfile]);

  const openEditor = () => {
    if (profile) {
      setDiet(profile.diet);
      setAllergens(profile.allergens);
      setBudget(profile.default_budget != null ? String(profile.default_budget) : "");
    }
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
            onClick={openEditor}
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

      {editingProfile && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="profile-dialog-title"
          className="fixed inset-0 z-50 bg-[#122D27]/65 flex items-center justify-center p-4"
        >
          <form
            onSubmit={handleSave}
            className="bg-white text-[var(--text-primary)] rounded-2xl border border-[var(--border-default)] max-w-sm w-full p-5 space-y-4 shadow-xl"
          >
            <div className="flex items-center justify-between">
              <h3 id="profile-dialog-title" className="font-display text-lg">
                Dietary Preferences
              </h3>
              <button
                type="button"
                aria-label="Close preferences"
                onClick={() => setEditingProfile(false)}
                className="text-[var(--text-secondary)] hover:text-[var(--text-primary)] p-1"
              >
                <BrandIcon name="cancel" size={20} />
              </button>
            </div>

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

            {profileError && (
              <p role="alert" className="text-xs text-[var(--status-error)]">
                {profileError}
              </p>
            )}

            <button
              type="submit"
              disabled={saving}
              className="w-full min-h-[42px] rounded-xl bg-[var(--brand-primary)] hover:opacity-95 text-[var(--surface-primary)] font-semibold py-2 text-sm"
            >
              {saving ? "Saving..." : "Save Preferences"}
            </button>
          </form>
        </div>
      )}
    </aside>
  );
}
