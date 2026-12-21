export type DietType = "veg" | "nonveg" | "jain" | "eggetarian";

export interface UserProfile {
  user_id: string;
  diet: DietType;
  allergens: string[];
  default_budget: number | null;
}

export interface CartItem {
  id: string;
  dish_id: string;
  dish_name: string;
  unit_price: number;
  quantity: number;
  line_total: number;
}

export interface Cart {
  id: string;
  restaurant_id: string | null;
  restaurant_name: string | null;
  items: CartItem[];
  total_amount: number;
  eta_minutes: number | null;
  requires_high_value_confirmation: boolean;
}

export interface DishSummary {
  dish_id: string;
  name: string;
  restaurant_id: string;
  restaurant_name: string;
  city: string;
  cuisine: string;
  restaurant_rating: number;
  is_open: boolean;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
  estimated_eta_minutes: number | null;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  restaurant_id: string;
  restaurant_name: string;
  items: {
    dish_id: string;
    dish_name: string;
    unit_price: number;
    quantity: number;
    line_total: number;
  }[];
  total_amount: number;
  eta_minutes: number;
  delivery_address?: {
    label?: string;
    address_line?: string;
    city?: string;
  };
  delivery_address_snapshot?: {
    label?: string;
    address_line?: string;
    city?: string;
  };
  diet_checked: string;
  allergens_checked: string[];
  requires_high_value_confirmation: boolean;
  high_value_threshold_inr: number;
}

export interface Order {
  id: string;
  restaurant_id: string;
  restaurant_name: string;
  status: string;
  total_amount: number;
  eta_minutes: number;
  created_at: string;
  items: {
    dish_id: string;
    dish_name: string;
    unit_price: number;
    quantity: number;
  }[];
}

export interface ToolTrace {
  id: string;
  name: string;
  description: string;
  arguments?: Record<string, unknown>;
  result?: Record<string, unknown>;
  status: "running" | "done" | "error";
}

export interface ChatRestaurantCard {
  restaurant_id: string;
  restaurant_name: string;
  cuisine: string;
  city: string;
  restaurant_rating: number;
  is_open: boolean;
  estimated_eta_minutes: number | null;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
  toolTraces?: ToolTrace[];
  restaurants?: ChatRestaurantCard[];
  dishes?: DishSummary[];
  preview?: OrderPreview;
  orderPlaced?: Order;
}

export interface ConversationSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface Restaurant {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  latitude: number;
  longitude: number;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
}

export interface Dish {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
}

export interface SSEFrame {
  event: string;
  data: Record<string, unknown>;
}

export interface Address {
  id: string;
  label: string;
  address_line: string;
  city: string;
  latitude: number;
  longitude: number;
  is_default: boolean;
}

export interface PreferenceMemory {
  user_id: string;
  cuisine_scores: Record<string, number>;
  dish_scores: Record<string, number>;
  restaurant_scores: Record<string, number>;
  spice_scores: Record<string, number>;
  veg_preference: string | null;
  avg_spend: number | null;
  order_count: number;
  explicit_likes: string[];
  explicit_dislikes: string[];
}

export interface GroupParticipant {
  id: string;
  user_id: string;
  display_name: string;
  role: "host" | "member";
  subtotal: number;
}

export interface GroupItem {
  id: string;
  participant_id: string;
  user_id: string;
  participant_name: string;
  dish_id: string;
  dish_name: string;
  unit_price: number;
  quantity: number;
  line_total: number;
  special_instructions: string | null;
}

export interface GroupOrder {
  id: string;
  host_user_id: string;
  join_code: string;
  title: string;
  restaurant_id: string | null;
  restaurant_name: string | null;
  status: "OPEN" | "LOCKED" | "ORDERED" | "CANCELLED" | "EXPIRED";
  expires_at: string;
  final_order_id: string | null;
  participants: GroupParticipant[];
  items: GroupItem[];
  subtotal: number;
  delivery_fee: number;
  taxes: number;
  discount: number;
  total_amount: number;
  host_funded: boolean;
}
