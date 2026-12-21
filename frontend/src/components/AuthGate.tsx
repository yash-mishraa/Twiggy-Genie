"use client";

import { useState } from "react";
import { createEvalToken, loginUser, registerUser } from "@/lib/api";
import { DietType } from "@/lib/types";
import { BrandIcon } from "./BrandIcon";
import AnimatedContent from "./reactbits/AnimatedContent";
import BlurText from "./reactbits/BlurText";
import ShinyText from "./reactbits/ShinyText";
import StarBorder from "./reactbits/StarBorder";
import TiltedCard from "./reactbits/TiltedCard";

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
  const [isFlipped, setIsFlipped] = useState(false);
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
    <div className="relative min-h-screen bg-[var(--surface-primary)] flex items-center justify-center p-4 sm:p-8 overflow-x-hidden">
      <img
        src="/brand/decor/plate-rings.svg"
        alt=""
        aria-hidden="true"
        width={260}
        height={160}
        className="pointer-events-none select-none fixed -bottom-10 -right-10 w-80 h-auto opacity-25"
      />
      <img
        src="/brand/decor/leaf-study.svg"
        alt=""
        aria-hidden="true"
        width={260}
        height={160}
        className="pointer-events-none select-none fixed -top-8 -left-12 w-72 h-auto opacity-20"
      />

      <div className="relative z-10 w-full max-w-5xl grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-12 items-center">
        {/* Editorial Brand Narrative */}
        <div className="lg:col-span-6 space-y-6 text-left">
          <div className="flex items-center gap-3">
            <img
              src="/brand/logos/twiggy-genie-logo.svg"
              alt="Twiggy Genie"
              width={182}
              height={40}
              className="h-10 w-auto"
            />
            <h1 className="sr-only">Twiggy Genie</h1>
          </div>

          <BlurText
            text="Dining, thoughtfully orchestrated."
            effect="blur"
            animateBy="words"
            direction="top"
            trigger="load"
            delay={90}
            stepDuration={0.35}
            blur={8}
            distance={24}
            className="font-display text-3xl sm:text-5xl font-semibold tracking-tight text-[var(--brand-primary)] leading-[1.12]"
          />

          <div className="space-y-2">
            <ShinyText
              text="120 curated kitchens · 3,000 dishes · 6 Indian cities"
              color="#53645A"
              shineColor="#173D34"
              speed={3}
              shineWidth={35}
              className="text-xs sm:text-sm uppercase tracking-[0.14em] font-semibold"
            />
            <p className="text-sm sm:text-base text-[var(--text-secondary)] max-w-lg leading-relaxed">
              Order naturally in English or Hinglish with server-enforced dietary & allergen
              guardrails, live delivery tracking, and shared group tables.
            </p>
          </div>

          <AnimatedContent
            trigger="mount"
            distance={14}
            duration={0.45}
            stagger={0.07}
            className="pt-4 border-t border-[var(--border-default)] space-y-3"
          >
            <div className="flex items-baseline gap-4">
              <span className="font-mono text-xs text-[var(--brand-organic)] shrink-0">01</span>
              <p className="text-sm text-[var(--text-secondary)]">
                <span className="font-semibold text-[var(--brand-primary)]">Allergen-safe</span>
                {" — "}Strict Veg, Jain, Eggetarian &amp; allergen exclusions enforced server-side.
              </p>
            </div>
            <div className="flex items-baseline gap-4">
              <span className="font-mono text-xs text-[var(--brand-organic)] shrink-0">02</span>
              <p className="text-sm text-[var(--text-secondary)]">
                <span className="font-semibold text-[var(--brand-primary)]">Preview first</span>
                {" — "}Every order requires an explicit confirmation &amp; ₹2,000+ check.
              </p>
            </div>
            <div className="flex items-baseline gap-4">
              <span className="font-mono text-xs text-[var(--brand-organic)] shrink-0">03</span>
              <p className="text-sm text-[var(--text-secondary)]">
                <span className="font-semibold text-[var(--brand-primary)]">Shared tables</span>
                {" — "}Collaborate live on group orders with automatic split totals.
              </p>
            </div>
          </AnimatedContent>
        </div>

        {/* Interactive Auth Surface (3D Tilted & Flippable Card) */}
        <div className="lg:col-span-6 w-full max-w-md mx-auto lg:ml-auto">
          <TiltedCard
            containerWidth="100%"
            containerHeight="620px"
            imageWidth="100%"
            imageHeight="620px"
            rotateAmplitude={6}
            scaleOnHover={1.01}
            smoothness={0.65}
            glare={0.2}
            glareColor="#F5B585"
            shadow={0.32}
            radius={28}
            showTooltip={false}
            intro={false}
            flipOnClick={false}
            flipped={isFlipped}
            onFlip={setIsFlipped}
            backContent={
              <div className="h-full w-full bg-white rounded-[28px] border border-[var(--border-default)] p-6 sm:p-7 flex flex-col justify-between overflow-y-auto">
                {isFlipped && (
                  <>
                    <div>
                      <div className="flex items-center justify-between gap-2 mb-4">
                        <button
                          type="button"
                          onClick={() => {
                            setMode("demo");
                            setError(null);
                            setIsFlipped(false);
                          }}
                          className="text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--brand-primary)] transition cursor-pointer"
                        >
                          ← Back to Quick Demo
                        </button>
                        <span className="text-[11px] uppercase tracking-[0.12em] font-semibold text-[var(--brand-organic)]">
                          Account
                        </span>
                      </div>

                      <div
                        role="tablist"
                        aria-label="Account mode"
                        className="grid grid-cols-2 gap-1 bg-[var(--surface-secondary)] p-1 rounded-xl mb-5 text-sm font-medium"
                      >
                        {(["login", "register"] as const).map((tab) => (
                          <button
                            key={tab}
                            type="button"
                            role="tab"
                            aria-selected={mode === tab}
                            onClick={() => {
                              setMode(tab);
                              setError(null);
                            }}
                            className={`py-2 rounded-lg transition cursor-pointer ${
                              mode === tab
                                ? "bg-white text-[var(--text-primary)] shadow-sm font-semibold"
                                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                            }`}
                          >
                            {tab === "login" ? "Sign In" : "Sign Up"}
                          </button>
                        ))}
                      </div>

                      <form onSubmit={handleSubmit} className="space-y-3.5">
                        <div>
                          <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1">
                            Email
                          </label>
                          <input
                            type="email"
                            required
                            value={email}
                            onChange={(e) => setEmail(e.target.value)}
                            placeholder="you@example.com"
                            className="w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-primary)]/40 px-3.5 py-2.5 text-sm text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--brand-primary)]"
                          />
                        </div>
                        <div>
                          <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1">
                            Password
                          </label>
                          <input
                            type="password"
                            required
                            minLength={8}
                            value={password}
                            onChange={(e) => setPassword(e.target.value)}
                            placeholder="Minimum 8 characters"
                            className="w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-primary)]/40 px-3.5 py-2.5 text-sm text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--brand-primary)]"
                          />
                        </div>

                        {mode === "register" && (
                          <>
                            <div className="grid grid-cols-2 gap-3">
                              <div>
                                <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1">
                                  Diet
                                </label>
                                <select
                                  value={diet}
                                  onChange={(e) => setDiet(e.target.value as DietType)}
                                  className="w-full rounded-xl border border-[var(--border-default)] px-3 py-2 text-sm bg-white text-[var(--text-primary)]"
                                >
                                  {DIETS.map((d) => (
                                    <option key={d.value} value={d.value}>
                                      {d.label}
                                    </option>
                                  ))}
                                </select>
                              </div>
                              <div>
                                <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1">
                                  City
                                </label>
                                <select
                                  value={city}
                                  onChange={(e) => setCity(e.target.value)}
                                  className="w-full rounded-xl border border-[var(--border-default)] px-3 py-2 text-sm bg-white text-[var(--text-primary)]"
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
                              <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1">
                                Default Budget (₹, optional)
                              </label>
                              <input
                                type="number"
                                min={50}
                                max={20000}
                                value={budget}
                                onChange={(e) => setBudget(e.target.value)}
                                className="tabular-price w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-primary)]/40 px-3.5 py-2 text-sm text-[var(--text-primary)]"
                              />
                            </div>

                            <div>
                              <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1.5">
                                Allergens to Exclude
                              </label>
                              <div className="flex flex-wrap gap-1.5">
                                {ALLERGENS.map((a) => {
                                  const active = allergens.includes(a);
                                  return (
                                    <button
                                      key={a}
                                      type="button"
                                      aria-pressed={active}
                                      onClick={() => toggleAllergen(a)}
                                      className={`px-2.5 py-1 rounded-full text-xs font-medium border transition cursor-pointer ${
                                        active
                                          ? "bg-[var(--brand-accent)]/25 border-[var(--brand-accent)] text-[var(--text-primary)]"
                                          : "bg-[var(--surface-primary)] border-[var(--border-default)] text-[var(--text-secondary)] hover:bg-[var(--surface-secondary)]"
                                      }`}
                                    >
                                      {a}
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
                            className="rounded-xl bg-[var(--status-error)]/10 border border-[var(--status-error)]/25 px-3 py-2 text-xs text-[var(--status-error)] flex items-start gap-2"
                          >
                            <BrandIcon name="error" size={16} className="shrink-0 mt-0.5" />
                            <span>{error}</span>
                          </div>
                        )}

                        <StarBorder
                          type="submit"
                          disabled={loading}
                          color="#F5B585"
                          trailColor="#B9CF9A"
                          backgroundColor="#173D34"
                          textColor="#FBF8F1"
                          borderColor="rgba(23, 61, 52, 0.25)"
                          radius={12}
                          glow={0.55}
                          className="w-full py-2.5 text-sm font-semibold"
                        >
                          <BrandIcon name="assistant" size={16} />
                          <span>
                            {loading
                              ? "Authenticating..."
                              : mode === "login"
                                ? "Sign In"
                                : "Create Account"}
                          </span>
                        </StarBorder>
                      </form>
                    </div>

                    <p className="mt-4 pt-3 border-t border-[var(--border-default)] text-xs text-[var(--text-secondary)] flex items-center justify-between gap-2">
                      <span>Want to try without signing up?</span>
                      <button
                        type="button"
                        onClick={() => {
                          setMode("demo");
                          setError(null);
                          setIsFlipped(false);
                        }}
                        className="font-semibold text-[var(--brand-primary)] hover:underline cursor-pointer shrink-0"
                      >
                        Quick Demo →
                      </button>
                    </p>
                  </>
                )}
              </div>
            }
          >
            <div className="h-full w-full bg-white rounded-[28px] border border-[var(--border-default)] p-6 sm:p-7 flex flex-col justify-between overflow-y-auto">
              <div>
                <div className="flex items-center justify-between gap-2 mb-5">
                  <div>
                    <span className="inline-block px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-[var(--surface-secondary)] text-[var(--brand-primary)] mb-1">
                      Quick Demo
                    </span>
                    <h2 className="font-display text-lg font-semibold text-[var(--text-primary)]">
                      Start in seconds
                    </h2>
                  </div>
                  <BrandIcon name="assistant" size={24} className="text-[var(--brand-primary)]" />
                </div>

                <form onSubmit={handleSubmit} className="space-y-4">
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1">
                        Diet
                      </label>
                      <select
                        value={diet}
                        onChange={(e) => setDiet(e.target.value as DietType)}
                        className="w-full rounded-xl border border-[var(--border-default)] px-3 py-2.5 text-sm bg-white text-[var(--text-primary)]"
                      >
                        {DIETS.map((d) => (
                          <option key={d.value} value={d.value}>
                            {d.label}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1">
                        City
                      </label>
                      <select
                        value={city}
                        onChange={(e) => setCity(e.target.value)}
                        className="w-full rounded-xl border border-[var(--border-default)] px-3 py-2.5 text-sm bg-white text-[var(--text-primary)]"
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
                    <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1">
                      Default Budget (₹, optional)
                    </label>
                    <input
                      type="number"
                      min={50}
                      max={20000}
                      value={budget}
                      onChange={(e) => setBudget(e.target.value)}
                      className="tabular-price w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-primary)]/40 px-3.5 py-2 text-sm text-[var(--text-primary)]"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1.5">
                      Allergens to Exclude
                    </label>
                    <div className="flex flex-wrap gap-1.5">
                      {ALLERGENS.map((a) => {
                        const active = allergens.includes(a);
                        return (
                          <button
                            key={a}
                            type="button"
                            aria-pressed={active}
                            onClick={() => toggleAllergen(a)}
                            className={`px-2.5 py-1 rounded-full text-xs font-medium border transition cursor-pointer ${
                              active
                                ? "bg-[var(--brand-accent)]/25 border-[var(--brand-accent)] text-[var(--text-primary)]"
                                : "bg-[var(--surface-primary)] border-[var(--border-default)] text-[var(--text-secondary)] hover:bg-[var(--surface-secondary)]"
                            }`}
                          >
                            {a}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {error && !isFlipped && (
                    <div
                      role="alert"
                      className="rounded-xl bg-[var(--status-error)]/10 border border-[var(--status-error)]/25 px-3 py-2 text-xs text-[var(--status-error)] flex items-start gap-2"
                    >
                      <BrandIcon name="error" size={16} className="shrink-0 mt-0.5" />
                      <span>{error}</span>
                    </div>
                  )}

                  <StarBorder
                    type="submit"
                    disabled={loading}
                    color="#F5B585"
                    trailColor="#B9CF9A"
                    backgroundColor="#173D34"
                    textColor="#FBF8F1"
                    borderColor="rgba(23, 61, 52, 0.25)"
                    radius={12}
                    glow={0.55}
                    className="w-full py-2.5 text-sm font-semibold"
                  >
                    <BrandIcon name="assistant" size={16} />
                    <span>{loading ? "Preparing your session..." : "Start Ordering with Genie"}</span>
                  </StarBorder>
                </form>

                <p className="mt-4 text-xs text-[var(--text-secondary)] flex items-center gap-1.5">
                  <BrandIcon name="success" size={16} className="text-[var(--status-success)] shrink-0" />
                  <span>Dietary, allergen, and order confirmation rules are enforced server-side.</span>
                </p>
              </div>

              {!isFlipped && (
                <div className="mt-4 pt-3 border-t border-[var(--border-default)] text-xs text-[var(--text-secondary)] flex items-center justify-between gap-2">
                  <span>Have an account? Flip card to</span>
                  <span className="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() => {
                        setMode("login");
                        setError(null);
                        setIsFlipped(true);
                      }}
                      className="font-semibold text-[var(--brand-primary)] hover:underline cursor-pointer"
                    >
                      Sign In
                    </button>
                    <span>or</span>
                    <button
                      type="button"
                      onClick={() => {
                        setMode("register");
                        setError(null);
                        setIsFlipped(true);
                      }}
                      className="font-semibold text-[var(--brand-primary)] hover:underline cursor-pointer"
                    >
                      Sign Up
                    </button>
                  </span>
                </div>
              )}
            </div>
          </TiltedCard>
        </div>
      </div>
    </div>
  );
}
