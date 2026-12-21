import type { Metadata, Viewport } from "next";
import { Fraunces, Inter } from "next/font/google";
import "./globals.css";

const fraunces = Fraunces({
  weight: "400",
  subsets: ["latin"],
  variable: "--font-fraunces",
});

const inter = Inter({
  weight: ["400", "500", "600"],
  subsets: ["latin"],
  variable: "--font-inter",
});

export const metadata: Metadata = {
  title: "Twiggy Genie — AI Food Ordering",
  description:
    "Conversational AI food ordering powered by Twiggy Genie with server-enforced dietary, allergen, and order confirmation safeguards.",
};

export const viewport: Viewport = {
  themeColor: "#173D34",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${fraunces.variable} ${inter.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
