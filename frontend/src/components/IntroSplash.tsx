"use client";

import { useEffect, useState } from "react";
import BlurText from "./reactbits/BlurText";
import PrismaticBurst from "./reactbits/PrismaticBurst";
import ShinyText from "./reactbits/ShinyText";
import StarBorder from "./reactbits/StarBorder";

interface IntroSplashProps {
  onComplete: () => void;
}

export function IntroSplash({ onComplete }: IntroSplashProps) {
  const [exiting, setExiting] = useState(false);

  const handleEnter = () => {
    if (exiting) return;
    setExiting(true);
    window.setTimeout(onComplete, 380);
  };

  useEffect(() => {
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    const timer = window.setTimeout(handleEnter, reduce ? 900 : 3000);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div
      className={`fixed inset-0 z-50 bg-[#173D34] flex items-center justify-center overflow-hidden transition-opacity duration-500 ${
        exiting ? "opacity-0 pointer-events-none" : "opacity-100"
      }`}
      onClick={handleEnter}
      role="region"
      aria-label="Twiggy Genie Intro"
    >
      <div className="absolute inset-0">
        <PrismaticBurst
          colors={["#597854", "#B9CF9A", "#F5B585", "#173D34"]}
          animationType="rotate3d"
          intensity={2.1}
          speed={0.45}
          zoom={1.05}
          rayWidth={1.15}
          glow={0.35}
          grain={0.65}
          mouseInteraction
          clickBurst
          intro
        />
      </div>

      <div
        className="relative z-10 flex flex-col items-center text-center px-6 max-w-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-5 p-3.5 rounded-3xl bg-[#122D27]/70 border border-[#B9CF9A]/25 backdrop-blur-md shadow-2xl">
          <img
            src="/brand/logos/twiggy-genie-symbol.svg"
            alt="Twiggy Genie"
            width={56}
            height={56}
            className="w-14 h-14"
          />
        </div>

        <BlurText
          text="Twiggy Genie"
          effect="blur"
          animateBy="words"
          direction="top"
          trigger="load"
          delay={120}
          stepDuration={0.4}
          blur={12}
          distance={28}
          className="font-display text-4xl sm:text-5xl font-semibold tracking-tight text-[#FBF8F1] justify-center"
        />

        <div className="mt-3 mb-8">
          <ShinyText
            text="Thoughtful food ordering, grounded in real local kitchens."
            color="#CAD7C8"
            shineColor="#F5B585"
            speed={2.4}
            shineWidth={45}
            className="text-sm sm:text-base font-medium"
          />
        </div>

        <StarBorder
          onClick={handleEnter}
          color="#F5B585"
          trailColor="#B9CF9A"
          backgroundColor="#122D27"
          textColor="#FBF8F1"
          borderColor="rgba(185, 207, 154, 0.3)"
          radius={999}
          glow={0.75}
          sparkle
          className="text-sm font-semibold px-7 py-3"
        >
          Enter Twiggy Genie
        </StarBorder>
      </div>
    </div>
  );
}
