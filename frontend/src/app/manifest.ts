import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Twiggy Genie — AI Food Ordering",
    short_name: "Twiggy Genie",
    description: "Conversational AI food-ordering assistant with server-enforced dietary and order safeguards.",
    start_url: "/",
    display: "standalone",
    background_color: "#FBF8F1",
    theme_color: "#173D34",
    icons: [
      {
        src: "/brand/app/icon-192.png",
        sizes: "192x192",
        type: "image/png",
      },
      {
        src: "/brand/app/icon-512.png",
        sizes: "512x512",
        type: "image/png",
      },
      {
        src: "/brand/app/icon-maskable-512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "maskable",
      },
    ],
  };
}
