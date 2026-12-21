"use client";

import { useEffect, useState } from "react";
import {
  LogOut,
  MessageSquare,
  Plus,
  SlidersHorizontal,
  Trash2,
  UtensilsCrossed,
  X,
} from "lucide-react";
import { ConversationSummary, DietType, UserProfile } from "@/lib/types";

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
    setEditingProfile(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await onUpdateProfile({
        diet,
        allergens,
        default_budget: budget.trim() ? Number(budget) : null,
      });
      setEditingProfile(false);
    } finally {
      setSaving(false);
    }
  };

  return (
    <aside className="h-full flex flex-col bg-slate-900 text-slate-100">
      <div className="p-4 border-b border-slate-800 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="h-9 w-9 rounded-xl bg-orange-500 text-white flex items-center justify-center">
            <UtensilsCrossed className="h-5 w-5" />
          </div>
          <div>
            <span className="font-bold text-sm tracking-tight block">Twiggy Genie</span>
            <span className="text-[11px] text-slate-400">Food Ordering AI</span>
          </div>
        </div>
        {onCloseMobile && (
          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close sidebar"
            className="lg:hidden p-1 text-slate-400 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        )}
      </div>

      <div className="p-3">
        <button
          type="button"
          onClick={onNewConversation}
          className="w-full rounded-xl bg-orange-500 hover:bg-orange-600 text-white font-medium text-sm py-2.5 px-3 transition flex items-center justify-center gap-2"
        >
          <Plus className="h-4 w-4" />
          New Order Chat
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-3 space-y-1">
        <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 px-2 py-1">
          Conversations
        </p>
        {conversations.length === 0 ? (
          <p className="text-xs text-slate-500 px-2 py-2">No previous chats yet.</p>
        ) : (
          conversations.map((conv) => {
            const active = conv.id === activeConversationId;
            return (
              <div
                key={conv.id}
                className={`group flex items-center gap-2 rounded-xl px-2.5 py-2 text-xs transition cursor-pointer ${
                  active
                    ? "bg-slate-800 text-white font-medium"
                    : "text-slate-300 hover:bg-slate-800/60"
                }`}
                onClick={() => onSelectConversation(conv.id)}
              >
                <MessageSquare className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                <span className="truncate flex-1">{conv.title}</span>
                <button
                  type="button"
                  aria-label="Delete conversation"
                  onClick={(e) => {
                    e.stopPropagation();
                    onDeleteConversation(conv.id);
                  }}
                  className="opacity-0 group-hover:opacity-100 text-slate-400 hover:text-rose-400 transition"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          })
        )}
      </div>

      <div className="p-3 border-t border-slate-800 space-y-2">
        {profile && (
          <button
            type="button"
            onClick={openEditor}
            className="w-full rounded-xl bg-slate-800 hover:bg-slate-700 px-3 py-2 text-left transition flex items-center justify-between"
          >
            <div className="min-w-0">
              <p className="text-xs font-medium text-white uppercase">{profile.diet}</p>
              <p className="text-[11px] text-slate-400 truncate">
                {profile.allergens.length > 0
                  ? `No ${profile.allergens.join(", ")}`
                  : "No allergens"}{" "}
                {profile.default_budget != null ? `• ₹${profile.default_budget}` : ""}
              </p>
            </div>
            <SlidersHorizontal className="h-4 w-4 text-slate-400 shrink-0" />
          </button>
        )}

        <button
          type="button"
          onClick={onLogout}
          className="w-full rounded-xl px-3 py-2 text-xs text-slate-300 hover:bg-slate-800 hover:text-white transition flex items-center gap-2"
        >
          <LogOut className="h-4 w-4" />
          Sign Out
        </button>
      </div>

      {editingProfile && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="profile-dialog-title"
          className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4"
        >
          <form
            onSubmit={handleSave}
            className="bg-white text-slate-900 rounded-2xl max-w-sm w-full p-5 space-y-4 shadow-xl"
          >
            <div className="flex items-center justify-between">
              <h3 id="profile-dialog-title" className="font-bold text-base">
                Dietary Preferences
              </h3>
              <button
                type="button"
                aria-label="Close preferences"
                onClick={() => setEditingProfile(false)}
                className="text-slate-400 hover:text-slate-700 p-1"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Diet</label>
              <select
                value={diet}
                onChange={(e) => setDiet(e.target.value as DietType)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm bg-white"
              >
                <option value="veg">Vegetarian</option>
                <option value="jain">Jain</option>
                <option value="eggetarian">Eggetarian</option>
                <option value="nonveg">Non-Veg</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Default Budget (₹)
              </label>
              <input
                type="number"
                min={0}
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1.5">Allergens</label>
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
                          ? "bg-orange-50 border-orange-300 text-orange-700 font-medium"
                          : "bg-slate-50 border-slate-200 text-slate-600"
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
              className="w-full rounded-xl bg-orange-500 hover:bg-orange-600 text-white font-semibold py-2 text-sm"
            >
              {saving ? "Saving..." : "Save Preferences"}
            </button>
          </form>
        </div>
      )}
    </aside>
  );
}
