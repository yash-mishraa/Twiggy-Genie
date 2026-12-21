import { SVGProps } from "react";

const ICON_PATHS = {
  allergen:
    "M8 5c2-3 7-3 9 1 1 2 0 4 2 6 3 5-3 11-8 7-2-2-2-4-5-5-4-2-3-8 2-9z M10 7l.1.1m4 3 .1.1m1 5 .1.1m-5-3 .1.1",
  assistant:
    "M4 20c3-6 8-7 11-12 M6 17C1 10 9 5 16 6c0 8-4 12-10 11z M19 3v6m-3-3h6",
  bell: "M4 17h16l-2-4v-3a6 6 0 0 0-12 0v3z M10 20h4",
  cancel: "M5 5l14 14M19 5 5 19",
  "cart-add": "M3 4h2l2 11h12l2-8h-4 M9 19h.1m8 0h.1 M12 4v6M9 7h6",
  "cart-remove": "M3 4h2l2 11h12l2-8h-4 M9 19h.1m8 0h.1 M9 7h6",
  cart: "M3 4h2l2 11h12l2-8H6 M9 19h.1m8 0h.1",
  chat: "M4 5h16v12H9l-5 4z M8 10h.1m4 0h.1m4 0h.1",
  compass: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z M16 8l-2 6-6 2 2-6z",
  confirm: "M7 5H5v16h14V5h-2 M9 3h6v4H9z M8 14l3 3 5-6",
  delivery: "M3 6h11v11H3z M14 10h4l3 4v3h-7 M6 19h.1m12 0h.1",
  dish: "M3 17h18 M5 17a7 7 0 0 1 14 0 M12 7v3 M5 20h14",
  error: "M12 3a9 9 0 1 0 .01 18A9 9 0 0 0 12 3z M9 9l6 6m0-6-6 6",
  grid: "M4 4h6v6H4z M14 4h6v6h-6z M4 14h6v6H4z M14 14h6v6h-6z",
  home: "M3 10l9-7 9 7v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z M9 21v-7h6v7",
  leaf: "M5 19c-5-8 1-13 14-14 0 10-5 15-12 13 M4 21l9-10",
  loading: "M20 12a8 8 0 1 1-8-8m4 1 2 2",
  location:
    "M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0z M12 8a2 2 0 1 0 0 4 2 2 0 0 0 0-4z",
  menu: "M6 3h13v18H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z M8 8h7m-7 4h7m-7 4h4",
  minus: "M5 12h14",
  nonveg:
    "M15 4a5 5 0 0 1 4 8c-2 3-5 2-7 3l-3 3a2 2 0 1 1-3 2 2 2 0 1 1-2-3l3-3c1-2 0-5 3-8 1-1 3-2 5-2z",
  order: "M7 5H5v16h14V5h-2 M9 3h6v4H9z M8 11h8m-8 4h6",
  plus: "M12 5v14M5 12h14",
  profile: "M12 4a4 4 0 1 0 .01 8A4 4 0 0 0 12 4z M4 20a8 6 0 0 1 16 0",
  refresh: "M20 9a8 8 0 1 0 0 6 M20 4v5h-5",
  search: "M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13z M16 16l4 4",
  settings:
    "M10 3h4l1 3 3 1 3 3v4l-3 3-3 1-1 3h-4l-1-3-3-1-3-3v-4l3-3 3-1z M12 9a3 3 0 1 0 .01 6A3 3 0 0 0 12 9z",
  sliders: "M4 7h5m4 0h7M4 17h10m4 0h2 M9 4v6m5 4v6",
  success: "M12 3a9 9 0 1 0 .01 18A9 9 0 0 0 12 3z M8 12l3 3 5-6",
  tracking: "M4 19h2a5 5 0 0 0 0-10H5m10 10h5 M16 15l4 4-4 4 M6 6 3 9l3 3",
  voice: "M10 4h4v10h-4z M6 11v1a6 6 0 0 0 12 0v-1 M12 18v3m-3 0h6",
  warning: "M12 3 22 21H2z M12 9v5m0 3h.1",
} as const;

export type BrandIconName = keyof typeof ICON_PATHS;

interface BrandIconProps extends Omit<SVGProps<SVGSVGElement>, "name"> {
  name: BrandIconName;
  size?: 16 | 20 | 24 | 32;
}

export function BrandIcon({
  name,
  size = 20,
  className = "",
  ...rest
}: BrandIconProps) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.65}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={className}
      {...rest}
    >
      <path d={ICON_PATHS[name]} />
    </svg>
  );
}
