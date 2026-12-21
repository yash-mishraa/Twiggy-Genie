import { parseSSEBuffer } from "./sse";
import {
  Address,
  Cart,
  ConversationSummary,
  DietType,
  Dish,
  GroupOrder,
  Order,
  OrderPreview,
  PreferenceMemory,
  Restaurant,
  SSEFrame,
  UserProfile,
} from "./types";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "";

function authHeaders(token: string): HeadersInit {
  return {
    "Content-Type": "application/json",
    Authorization: `Bearer ${token}`,
  };
}

async function safeFetch(input: string, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(input, init);
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    const target = API_BASE_URL || "same-origin /api";
    throw new Error(
      `Unable to reach Twiggy Genie API at ${target}. Please ensure the backend server is running.`
    );
  }
}

export class AuthError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "AuthError";
  }
}

async function handleJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as {
        detail?: string | { message?: string };
      };
      if (typeof body.detail === "string") message = body.detail;
      else if (body.detail && typeof body.detail.message === "string") {
        message = body.detail.message;
      }
    } catch {
      // keep default message
    }
    if (res.status === 401) {
      throw new AuthError(message);
    }
    throw new Error(message);
  }
  return (await res.json()) as T;
}

export async function createEvalToken(payload: {
  diet: DietType;
  allergens: string[];
  city: string;
  budget: number | null;
}): Promise<string> {
  const res = await safeFetch(`${API_BASE_URL}/api/eval/token`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await handleJson<{ token: string }>(res);
  return data.token;
}

export async function registerUser(payload: {
  email: string;
  password: string;
  diet: DietType;
  allergens: string[];
  city: string;
  default_budget: number | null;
}): Promise<string> {
  const res = await safeFetch(`${API_BASE_URL}/api/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await handleJson<{ token: string }>(res);
  return data.token;
}

export async function loginUser(email: string, password: string): Promise<string> {
  const res = await safeFetch(`${API_BASE_URL}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  const data = await handleJson<{ token: string }>(res);
  return data.token;
}

export async function logoutUser(token: string): Promise<{ revoked: boolean }> {
  try {
    const res = await safeFetch(`${API_BASE_URL}/api/auth/logout`, {
      method: "POST",
      headers: authHeaders(token),
    });
    return { revoked: res.ok };
  } catch {
    return { revoked: false };
  }
}

export async function fetchRestaurants(params?: {
  city?: string;
  cuisine?: string;
  is_open?: boolean;
  limit?: number;
  offset?: number;
}): Promise<{ total: number; items: Restaurant[] }> {
  const qs = new URLSearchParams();
  if (params?.city) qs.set("city", params.city);
  if (params?.cuisine) qs.set("cuisine", params.cuisine);
  if (params?.is_open !== undefined) qs.set("is_open", String(params.is_open));
  qs.set("limit", String(params?.limit ?? 24));
  qs.set("offset", String(params?.offset ?? 0));
  const res = await safeFetch(`${API_BASE_URL}/api/restaurants?${qs.toString()}`);
  return handleJson<{ total: number; items: Restaurant[] }>(res);
}

export async function fetchRestaurantMenu(
  restaurantId: string
): Promise<{ total: number; items: Dish[] }> {
  const res = await safeFetch(`${API_BASE_URL}/api/restaurants/${restaurantId}/menu?limit=50`);
  return handleJson<{ total: number; items: Dish[] }>(res);
}

export async function fetchProfile(token: string): Promise<UserProfile> {
  const res = await safeFetch(`${API_BASE_URL}/api/me/profile`, {
    headers: authHeaders(token),
  });
  return handleJson<UserProfile>(res);
}

export async function updateProfile(
  token: string,
  payload: Partial<Pick<UserProfile, "diet" | "allergens" | "default_budget">>
): Promise<UserProfile> {
  const res = await safeFetch(`${API_BASE_URL}/api/me/profile`, {
    method: "PATCH",
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  return handleJson<UserProfile>(res);
}

export async function fetchCart(token: string): Promise<Cart> {
  const res = await safeFetch(`${API_BASE_URL}/api/cart`, {
    headers: authHeaders(token),
  });
  return handleJson<Cart>(res);
}

export async function addCartItem(
  token: string,
  dishId: string,
  quantity = 1,
  replaceCart = false
): Promise<Cart> {
  const res = await safeFetch(`${API_BASE_URL}/api/cart/items`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({ dish_id: dishId, quantity, replace_cart: replaceCart }),
  });
  return handleJson<Cart>(res);
}

export async function updateCartItem(
  token: string,
  itemId: string,
  quantity: number
): Promise<Cart> {
  const res = await safeFetch(`${API_BASE_URL}/api/cart/items/${itemId}`, {
    method: "PATCH",
    headers: authHeaders(token),
    body: JSON.stringify({ quantity }),
  });
  return handleJson<Cart>(res);
}

export async function removeCartItem(token: string, itemId: string): Promise<Cart> {
  const res = await safeFetch(`${API_BASE_URL}/api/cart/items/${itemId}`, {
    method: "DELETE",
    headers: authHeaders(token),
  });
  return handleJson<Cart>(res);
}

export async function clearCart(token: string): Promise<Cart> {
  const res = await safeFetch(`${API_BASE_URL}/api/cart`, {
    method: "DELETE",
    headers: authHeaders(token),
  });
  return handleJson<Cart>(res);
}

export async function previewOrderApi(
  token: string,
  addressId?: string | null
): Promise<OrderPreview> {
  const res = await safeFetch(`${API_BASE_URL}/api/orders/preview`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify(addressId ? { address_id: addressId } : {}),
  });
  return handleJson<OrderPreview>(res);
}

export async function confirmOrderApi(
  token: string,
  confirmationId: string,
  highValueAcknowledged: boolean
): Promise<Order> {
  const res = await safeFetch(`${API_BASE_URL}/api/orders/confirm`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({
      confirmation_id: confirmationId,
      high_value_acknowledged: highValueAcknowledged,
    }),
  });
  return handleJson<Order>(res);
}

export async function trackOrderApi(token: string, orderId: string): Promise<Order> {
  const res = await safeFetch(`${API_BASE_URL}/api/orders/${orderId}`, {
    headers: authHeaders(token),
  });
  return handleJson<Order>(res);
}

export async function cancelOrderApi(token: string, orderId: string): Promise<Order> {
  const res = await safeFetch(`${API_BASE_URL}/api/orders/${orderId}/cancel`, {
    method: "POST",
    headers: authHeaders(token),
  });
  return handleJson<Order>(res);
}

export async function listConversations(token: string): Promise<ConversationSummary[]> {
  const res = await safeFetch(`${API_BASE_URL}/api/agent/conversations`, {
    headers: authHeaders(token),
  });
  return handleJson<ConversationSummary[]>(res);
}

export async function getConversationDetail(
  token: string,
  conversationId: string
): Promise<{
  id: string;
  title: string;
  messages: {
    id: string;
    role: string;
    content: string;
    created_at: string;
    tool_calls_json?: { id: string; name: string; arguments: Record<string, unknown> }[] | null;
    tool_results_json?: { id: string; name: string; result: Record<string, unknown> }[] | null;
  }[];
}> {
  const res = await safeFetch(`${API_BASE_URL}/api/agent/conversations/${conversationId}`, {
    headers: authHeaders(token),
  });
  return handleJson(res);
}

export async function deleteConversation(token: string, conversationId: string): Promise<void> {
  const res = await safeFetch(`${API_BASE_URL}/api/agent/conversations/${conversationId}`, {
    method: "DELETE",
    headers: authHeaders(token),
  });
  if (!res.ok) throw new Error(`Failed to delete conversation (${res.status})`);
}

export async function streamAgentChat(
  token: string,
  message: string,
  conversationId: string | null,
  onEvent: (frame: SSEFrame) => void,
  signal?: AbortSignal
): Promise<void> {
  const res = await safeFetch(`${API_BASE_URL}/api/agent/chat`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({ message, conversation_id: conversationId }),
    signal,
  });

  if (!res.ok || !res.body) {
    throw new Error(`Chat request failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let receivedComplete = false;
  let receivedError = false;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parsed = parseSSEBuffer(buffer);
    buffer = parsed.remainder;
    for (const evt of parsed.events) {
      if (evt.event === "message_complete") receivedComplete = true;
      if (evt.event === "error") receivedError = true;
      onEvent(evt);
    }
  }
  if (buffer.trim()) {
    const tail = parseSSEBuffer(`${buffer}\n\n`);
    for (const evt of tail.events) {
      if (evt.event === "message_complete") receivedComplete = true;
      if (evt.event === "error") receivedError = true;
      onEvent(evt);
    }
  }
  if (!receivedComplete && !receivedError) {
    onEvent({
      event: "error",
      data: { code: "STREAM_INTERRUPTED", message: "Response stream ended unexpectedly." },
    });
  }
}

export async function fetchAddresses(token: string): Promise<Address[]> {
  const res = await safeFetch(`${API_BASE_URL}/api/me/addresses`, {
    headers: authHeaders(token),
  });
  return handleJson<Address[]>(res);
}

export async function createAddressApi(
  token: string,
  payload: {
    label: string;
    address_line: string;
    city: string;
    is_default: boolean;
  }
): Promise<Address> {
  const res = await safeFetch(`${API_BASE_URL}/api/me/addresses`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  return handleJson<Address>(res);
}

export async function updateAddressApi(
  token: string,
  addressId: string,
  payload: {
    label?: string;
    address_line?: string;
    city?: string;
    is_default?: boolean;
  }
): Promise<Address> {
  const res = await safeFetch(`${API_BASE_URL}/api/me/addresses/${addressId}`, {
    method: "PUT",
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  return handleJson<Address>(res);
}

export async function setDefaultAddressApi(
  token: string,
  addressId: string
): Promise<Address> {
  const res = await safeFetch(`${API_BASE_URL}/api/me/addresses/${addressId}/default`, {
    method: "POST",
    headers: authHeaders(token),
  });
  return handleJson<Address>(res);
}

export async function deleteAddressApi(token: string, addressId: string): Promise<void> {
  const res = await safeFetch(`${API_BASE_URL}/api/me/addresses/${addressId}`, {
    method: "DELETE",
    headers: authHeaders(token),
  });
  if (!res.ok) {
    await handleJson(res);
  }
}

export async function fetchPreferences(token: string): Promise<PreferenceMemory> {
  const res = await safeFetch(`${API_BASE_URL}/api/me/preferences`, {
    headers: authHeaders(token),
  });
  return handleJson<PreferenceMemory>(res);
}

export async function updatePreferencesApi(
  token: string,
  payload: { explicit_likes?: string[]; explicit_dislikes?: string[] }
): Promise<PreferenceMemory> {
  const res = await safeFetch(`${API_BASE_URL}/api/me/preferences`, {
    method: "PATCH",
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  return handleJson<PreferenceMemory>(res);
}

export async function clearPreferencesApi(token: string): Promise<PreferenceMemory> {
  const res = await safeFetch(`${API_BASE_URL}/api/me/preferences`, {
    method: "DELETE",
    headers: authHeaders(token),
  });
  return handleJson<PreferenceMemory>(res);
}

export async function streamOrderUpdates(
  token: string,
  onEvent: (frame: SSEFrame) => void,
  signal?: AbortSignal
): Promise<void> {
  const res = await safeFetch(`${API_BASE_URL}/api/orders/stream`, {
    headers: { Authorization: `Bearer ${token}` },
    signal,
  });
  if (!res.ok || !res.body) {
    throw new Error(`Order stream failed (${res.status})`);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parsed = parseSSEBuffer(buffer);
    buffer = parsed.remainder;
    for (const evt of parsed.events) {
      onEvent(evt);
    }
  }
}

export async function fetchGroupsApi(token: string): Promise<GroupOrder[]> {
  const res = await safeFetch(`${API_BASE_URL}/api/groups`, {
    headers: authHeaders(token),
  });
  return handleJson<GroupOrder[]>(res);
}

export async function createGroupApi(
  token: string,
  payload: { title: string; display_name: string }
): Promise<GroupOrder> {
  const res = await safeFetch(`${API_BASE_URL}/api/groups`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  return handleJson<GroupOrder>(res);
}

export async function joinGroupApi(
  token: string,
  payload: { join_code: string; display_name: string }
): Promise<GroupOrder> {
  const res = await safeFetch(`${API_BASE_URL}/api/groups/join`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  return handleJson<GroupOrder>(res);
}

export async function getGroupApi(token: string, groupId: string): Promise<GroupOrder> {
  const res = await safeFetch(`${API_BASE_URL}/api/groups/${groupId}`, {
    headers: authHeaders(token),
  });
  return handleJson<GroupOrder>(res);
}

export async function addGroupItemApi(
  token: string,
  groupId: string,
  payload: { dish_id: string; quantity: number; special_instructions?: string }
): Promise<GroupOrder> {
  const res = await safeFetch(`${API_BASE_URL}/api/groups/${groupId}/items`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  return handleJson<GroupOrder>(res);
}

export async function removeGroupItemApi(
  token: string,
  groupId: string,
  itemId: string
): Promise<GroupOrder> {
  const res = await safeFetch(`${API_BASE_URL}/api/groups/${groupId}/items/${itemId}`, {
    method: "DELETE",
    headers: authHeaders(token),
  });
  return handleJson<GroupOrder>(res);
}

export async function leaveGroupApi(token: string, groupId: string): Promise<void> {
  const res = await safeFetch(`${API_BASE_URL}/api/groups/${groupId}/leave`, {
    method: "POST",
    headers: authHeaders(token),
  });
  if (!res.ok) await handleJson(res);
}

export async function lockGroupApi(token: string, groupId: string): Promise<GroupOrder> {
  const res = await safeFetch(`${API_BASE_URL}/api/groups/${groupId}/lock`, {
    method: "POST",
    headers: authHeaders(token),
  });
  return handleJson<GroupOrder>(res);
}

export async function cancelGroupApi(token: string, groupId: string): Promise<GroupOrder> {
  const res = await safeFetch(`${API_BASE_URL}/api/groups/${groupId}/cancel`, {
    method: "POST",
    headers: authHeaders(token),
  });
  return handleJson<GroupOrder>(res);
}

export async function previewGroupApi(
  token: string,
  groupId: string,
  addressId?: string | null
): Promise<OrderPreview> {
  const res = await safeFetch(`${API_BASE_URL}/api/groups/${groupId}/preview`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify(addressId ? { address_id: addressId } : {}),
  });
  return handleJson<OrderPreview>(res);
}

export async function confirmGroupApi(
  token: string,
  groupId: string,
  confirmationId: string,
  highValueAcknowledged: boolean
): Promise<Order> {
  const res = await safeFetch(`${API_BASE_URL}/api/groups/${groupId}/confirm`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({
      confirmation_id: confirmationId,
      high_value_acknowledged: highValueAcknowledged,
    }),
  });
  return handleJson<Order>(res);
}
