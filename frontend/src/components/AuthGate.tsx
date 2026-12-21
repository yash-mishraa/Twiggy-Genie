"use client";

import { useState } from "react";
import { createEvalToken, loginUser, registerUser } from "@/lib/api";
import { DietType } from "@/lib/types";
import { BrandIcon } from "./BrandIcon";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const ALLERGENS = ["peanut", "dairy", "gluten", "tree_nut", "soy", "egg", "shellfish"];
const DIETS: { value: DietType; label: string }[] = [
  { value: "veg", label: "Vegetarian" },
  { value: "jain", label: "Jain" },
  { value: "eggetarian", label: "Eggetarian" },
  { value: "nonveg", label: "Non-Veg" },
];

interface AuthGateProps {
  onAuthenticated: (token: string) => void;
}

export function AuthGate({ onAuthenticated }: AuthGateProps) {
  const [mode, setMode] = useState<"demo" | "login" | "register">("demo");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>(["peanut"]);
  const [city, setCity] = useState("Bengaluru");
  const [budget, setBudget] = useState("600");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleAllergen = (item: string) => {
    setAllergens((prev) =>
      prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item]
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const parsedBudget = budget.trim() ? Number(budget) : null;
      let token: string;
      if (mode === "demo") {
        token = await createEvalToken({ diet, allergens, city, budget: parsedBudget });
      } else if (mode === "login") {
        token = await loginUser(email, password);
      } else {
        token = await registerUser({
          email,
          password,
          diet,
          allergens,
          city,
          default_budget: parsedBudget,
        });
      }
      onAuthenticated(token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="relative min-h-screen bg-[var(--surface-primary)] flex items-center justify-center p-4 overflow-hidden">
      <img
        src="/brand/decor/plate-rings.svg"
        alt=""
        aria-hidden="true"
        width={260}
        height={160}
        className="pointer-events-none select-none fixed -bottom-8 -right-8 w-80 h-auto opacity-30"
      />
      <img
        src="/brand/decor/leaf-study.svg"
        alt=""
        aria-hidden="true"
        width={260}
        height={160}
        className="pointer-events-none select-none fixed -top-6 -left-10 w-72 h-auto opacity-25"
      />

      <div className="relative z-10 w-full max-w-md bg-white rounded-2xl shadow-sm border border-[var(--border-default)] p-6 sm:p-8">
        <div className="mb-6">
          <img
            src="/brand/logos/twiggy-genie-logo.svg"
            alt="Twiggy Genie"
            width={182}
            height={40}
            className="h-10 w-auto"
          />
          <h1 className="sr-only">Twiggy Genie</h1>
          <p className="text-xs text-[var(--text-secondary)] mt-2">
            AI-powered conversational food ordering
          </p>
        </div>

        <div
          role="tablist"
          aria-label="Authentication mode"
          className="grid grid-cols-3 gap-1 bg-[var(--surface-secondary)] p-1 rounded-xl mb-6 text-sm font-medium"
        >
          {(["demo", "login", "register"] as const).map((tab) => (
            <button
              key={tab}
              type="button"
              role="tab"
              aria-selected={mode === tab}
              onClick={() => {
                setMode(tab);
                setError(null);
              }}
              className={`py-2 min-h-[40px] rounded-lg capitalize transition ${
                mode === tab
                  ? "bg-white text-[var(--text-primary)] shadow-xs font-semibold"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              {tab === "demo" ? "Quick Demo" : tab === "login" ? "Sign In" : "Sign Up"}
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode !== "demo" && (
            <>
              <div>
                <label className="block text-xs font-semibold text-[var(--text-primary)] mb-1">
                  Email
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-primary)]/40 px-3 py-2 text-sm text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--brand-primary)]"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[var(--text-primary)] mb-1">
                  Password
                </label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Minimum 8 characters"
                  className="w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-primary)]/40 px-3 py-2 text-sm text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--brand-primary)]"
                />
              </div>
            </>
          )}

          {mode !== "login" && (
            <>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-[var(--text-primary)] mb-1">
                    Diet
                  </label>
                  <select
                    value={diet}
                    onChange={(e) => setDiet(e.target.value as DietType)}
                    className="w-full rounded-xl border border-[var(--border-default)] px-3 py-2 text-sm text-[var(--text-primary)] bg-white focus:outline-none focus:ring-2 focus:ring-[var(--brand-primary)]"
                  >
                    {DIETS.map((d) => (
                      <option key={d.value} value={d.value}>
                        {d.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-[var(--text-primary)] mb-1">
                    City
                  </label>
                  <select
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    className="w-full rounded-xl border border-[var(--border-default)] px-3 py-2 text-sm text-[var(--text-primary)] bg-white focus:outline-none focus:ring-2 focus:ring-[var(--brand-primary)]"
                  >
                    {CITIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-[var(--text-primary)] mb-1">
                  Default Budget (₹, optional)
                </label>
                <input
                  type="number"
                  min={0}
                  max={100000}
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                  className="tabular-price w-full rounded-xl border border-[var(--border-default)] px-3 py-2 text-sm text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--brand-primary)]"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-[var(--text-primary)] mb-1.5">
                  Allergens to Exclude
                </label>
                <div className="flex flex-wrap gap-1.5">
                  {ALLERGENS.map((item) => {
                    const active = allergens.includes(item);
                    return (
                      <button
                        key={item}
                        type="button"
                        onClick={() => toggleAllergen(item)}
                        className={`px-2.5 py-1 rounded-full text-xs font-medium border transition ${
                          active
                            ? "bg-[var(--brand-accent)]/35 border-[var(--brand-accent)] text-[var(--text-primary)] font-semibold"
                            : "bg-[var(--surface-primary)] border-[var(--border-default)] text-[var(--text-secondary)] hover:bg-[var(--surface-secondary)]"
                        }`}
                      >
                        {item}
                      </button>
                    );
                  })}
                </div>
              </div>
            </>
          )}

          {error && (
            <div
              role="alert"
              className="rounded-xl bg-[#A03938]/10 border border-[var(--status-error)]/30 px-3 py-2 text-xs text-[var(--status-error)] flex items-center gap-2"
            >
              <BrandIcon name="error" size={16} className="shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full min-h-[44px] rounded-xl bg-[var(--brand-primary)] hover:opacity-95 disabled:opacity-60 text-[var(--surface-primary)] font-semibold py-2.5 text-sm transition flex items-center justify-center gap-2 shadow-xs"
          >
            <BrandIcon name="assistant" size={16} />
            {loading
              ? "Connecting..."
              : mode === "demo"
              ? "Start Ordering with Genie"
              : mode === "login"
              ? "Sign In"
              : "Create Account"}
          </button>
        </form>

        <div className="mt-5 pt-4 border-t border-[var(--border-default)] flex items-center gap-2 text-xs text-[var(--text-secondary)]">
          <BrandIcon name="confirm" size={16} className="text-[var(--status-success)] shrink-0" />
          <span>Dietary, allergen, and order confirmation rules are enforced server-side.</span>
        </div>
      </div>
    </div>
  );
}
