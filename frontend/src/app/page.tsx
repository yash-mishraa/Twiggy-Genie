"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AuthGate } from "@/components/AuthGate";
import { BrandIcon } from "@/components/BrandIcon";
import { CartPanel } from "@/components/CartPanel";
import { ChatWorkspace } from "@/components/ChatWorkspace";
import { GroupOrderPanel } from "@/components/GroupOrderPanel";
import { IntroSplash } from "@/components/IntroSplash";
import ClickSpark from "@/components/reactbits/ClickSpark";
import { RestaurantExplorer } from "@/components/RestaurantExplorer";
import { Sidebar } from "@/components/Sidebar";
import {
  AuthError,
  addCartItem,
  cancelOrderApi,
  clearCart,
  clearPreferencesApi,
  confirmOrderApi,
  createAddressApi,
  deleteAddressApi,
  deleteConversation,
  fetchAddresses,
  fetchCart,
  fetchPreferences,
  fetchProfile,
  getConversationDetail,
  listConversations,
  logoutUser,
  previewOrderApi,
  removeCartItem,
  setDefaultAddressApi,
  streamAgentChat,
  streamOrderUpdates,
  trackOrderApi,
  updateAddressApi,
  updateCartItem,
  updatePreferencesApi,
  updateProfile,
} from "@/lib/api";
import {
  Address,
  Cart,
  ChatMessage,
  ChatRestaurantCard,
  ConversationSummary,
  DietType,
  DishSummary,
  Order,
  OrderPreview,
  PreferenceMemory,
  ToolTrace,
  UserProfile,
} from "@/lib/types";

const TOKEN_STORAGE_KEY = "twiggy_genie_token";

function formatTime(iso?: string): string {
  const date = iso ? new Date(iso) : new Date();
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export default function HomePage() {
  const [token, setToken] = useState<string | null>(null);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [pendingPreview, setPendingPreview] = useState<OrderPreview | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [cartBusy, setCartBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [mobileCartOpen, setMobileCartOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [cartCollapsed, setCartCollapsed] = useState(false);
  const [activeTab, setActiveTab] = useState<"chat" | "explore" | "group">("chat");
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [lastPrompt, setLastPrompt] = useState<string | null>(null);
  const [addresses, setAddresses] = useState<Address[]>([]);
  const [selectedAddressId, setSelectedAddressId] = useState<string | null>(null);
  const [preferenceMemory, setPreferenceMemory] = useState<PreferenceMemory | null>(null);
  const [openSettingsTab, setOpenSettingsTab] = useState<"diet" | "addresses" | "memory" | null>(
    null
  );
  const [pendingSwitchDishId, setPendingSwitchDishId] = useState<string | null>(null);
  const [showIntro, setShowIntro] = useState(true);
  const abortRef = useRef<AbortController | null>(null);
  const seenOrderEventsRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setMobileSidebarOpen(false);
        setMobileCartOpen(false);
        setPendingSwitchDishId(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const loadWorkspace = useCallback(async (authToken: string) => {
    try {
      const [prof, userCart, convs, addrs, prefs] = await Promise.all([
        fetchProfile(authToken),
        fetchCart(authToken),
        listConversations(authToken),
        fetchAddresses(authToken),
        fetchPreferences(authToken),
      ]);
      setToken(authToken);
      setProfile(prof);
      setCart(userCart);
      setConversations(convs);
      setAddresses(addrs);
      const def = addrs.find((a) => a.is_default) ?? addrs[0] ?? null;
      setSelectedAddressId(def?.id ?? null);
      setPreferenceMemory(prefs);
    } catch {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
      setToken(null);
    }
  }, []);

  useEffect(() => {
    const saved = localStorage.getItem(TOKEN_STORAGE_KEY);
    if (!saved) return;
    let active = true;
    Promise.all([
      fetchProfile(saved),
      fetchCart(saved),
      listConversations(saved),
      fetchAddresses(saved),
      fetchPreferences(saved),
    ])
      .then(([prof, userCart, convs, addrs, prefs]) => {
        if (!active) return;
        setToken(saved);
        setProfile(prof);
        setCart(userCart);
        setConversations(convs);
        setAddresses(addrs);
        const def = addrs.find((a) => a.is_default) ?? addrs[0] ?? null;
        setSelectedAddressId(def?.id ?? null);
        setPreferenceMemory(prefs);
      })
      .catch(() => {
        if (!active) return;
        localStorage.removeItem(TOKEN_STORAGE_KEY);
        setToken(null);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!token) return;
    let active = true;
    let controller = new AbortController();
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

    const connect = () => {
      if (!active) return;
      controller = new AbortController();
      void streamOrderUpdates(
        token,
        (frame) => {
          if (frame.event === "orders_snapshot") {
            const orders = (frame.data.orders as Order[] | undefined) ?? [];
            const byId = new Map(orders.map((o) => [o.id, o]));
            setMessages((prev) =>
              prev.map((m) => {
                const updated = m.orderPlaced ? byId.get(m.orderPlaced.id) : undefined;
                return updated ? { ...m, orderPlaced: updated } : m;
              })
            );
          } else if (frame.event === "order_status") {
            const orderId = String(frame.data.id ?? frame.data.order_id ?? "");
            const newStatus = String(frame.data.status ?? "");
            const restName = String(frame.data.restaurant_name ?? "Restaurant");
            const msgText = String(frame.data.message ?? `Order status: ${newStatus}`);
            const key = `${orderId}:${newStatus}`;
            if (!orderId || !newStatus) return;

            setMessages((prev) => {
              const updated = prev.map((m) =>
                m.orderPlaced?.id === orderId
                  ? { ...m, orderPlaced: { ...m.orderPlaced, status: newStatus } }
                  : m
              );
              if (newStatus === "PLACED" || seenOrderEventsRef.current.has(key)) {
                return updated;
              }
              seenOrderEventsRef.current.add(key);
              return [
                ...updated,
                {
                  id: `status-${orderId}-${newStatus}`,
                  role: "assistant",
                  content: `Order update (${restName}): ${msgText}`,
                  timestamp: formatTime(),
                },
              ];
            });
          }
        },
        controller.signal
      ).catch(() => {
        if (active) {
          reconnectTimer = setTimeout(connect, 2500);
        }
      });
    };

    connect();
    return () => {
      active = false;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      controller.abort();
    };
  }, [token]);

  const handleAuthenticated = (newToken: string) => {
    localStorage.setItem(TOKEN_STORAGE_KEY, newToken);
    setToken(newToken);
    void loadWorkspace(newToken);
  };

  const handleLogout = useCallback(() => {
    if (token) {
      void logoutUser(token);
    }
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    setToken(null);
    setProfile(null);
    setCart(null);
    setConversations([]);
    setMessages([]);
    setActiveConvId(null);
    setPendingPreview(null);
    setAddresses([]);
    setSelectedAddressId(null);
    setPreferenceMemory(null);
    seenOrderEventsRef.current.clear();
    setError(null);
  }, [token]);

  const handleActionError = useCallback(
    (err: unknown, fallback: string) => {
      if (err instanceof AuthError) {
        handleLogout();
        return;
      }
      setError(err instanceof Error ? err.message : fallback);
    },
    [handleLogout]
  );

  const handleSelectConversation = async (id: string) => {
    if (!token) return;
    setMobileSidebarOpen(false);
    setActiveTab("chat");
    setLoadingHistory(true);
    setError(null);
    try {
      const detail = await getConversationDetail(token, id);
      setActiveConvId(detail.id);
      setMessages(
        detail.messages
          .filter((m) => m.role === "user" || m.role === "assistant")
          .map((m) => ({
            id: m.id,
            role: m.role as "user" | "assistant",
            content: m.content,
            timestamp: formatTime(m.created_at),
            toolTraces: m.tool_results_json?.map((tr) => ({
              id: tr.id,
              name: tr.name,
              description: `Ran ${tr.name}`,
              result: tr.result,
              status: "done" as const,
            })),
          }))
      );
    } catch (err) {
      handleActionError(err, "Could not load conversation");
    } finally {
      setLoadingHistory(false);
    }
  };

  const handleDeleteConversation = async (id: string) => {
    if (!token) return;
    setError(null);
    try {
      await deleteConversation(token, id);
      setConversations((prev) => prev.filter((c) => c.id !== id));
      if (activeConvId === id) {
        setActiveConvId(null);
        setMessages([]);
      }
    } catch (err) {
      handleActionError(err, "Could not delete conversation");
    }
  };

  const handleSend = async (text: string, isRetry = false) => {
    if (!token || streaming) return;
    setLastPrompt(text);
    setActiveTab("chat");
    setError(null);
    const userMsg: ChatMessage = {
      id: `user-${Date.now()}`,
      role: "user",
      content: text,
      timestamp: formatTime(),
    };
    const assistantId = `assistant-${Date.now()}`;
    const assistantMsg: ChatMessage = {
      id: assistantId,
      role: "assistant",
      content: "",
      timestamp: formatTime(),
      toolTraces: [],
    };
    setMessages((prev) => {
      if (isRetry && prev.length >= 2) {
        const last = prev[prev.length - 1];
        const prevUser = prev[prev.length - 2];
        if (
          last.role === "assistant" &&
          !last.content &&
          prevUser.role === "user" &&
          prevUser.content === text
        ) {
          return [...prev.slice(0, -1), assistantMsg];
        }
      }
      return [...prev, userMsg, assistantMsg];
    });
    setStreaming(true);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      await streamAgentChat(
        token,
        text,
        activeConvId,
        (frame) => {
          if (frame.event === "message_start" && typeof frame.data.conversation_id === "string") {
            setActiveConvId(frame.data.conversation_id);
          } else if (frame.event === "token" && typeof frame.data.text === "string") {
            const delta = frame.data.text;
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantId ? { ...m, content: m.content + delta } : m))
            );
          } else if (frame.event === "tool_call_start") {
            const trace: ToolTrace = {
              id: String(frame.data.id ?? Date.now()),
              name: String(frame.data.name ?? "tool"),
              description: String(frame.data.description ?? "Running tool..."),
              arguments: (frame.data.arguments as Record<string, unknown>) ?? {},
              status: "running",
            };
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? { ...m, toolTraces: [...(m.toolTraces ?? []), trace] }
                  : m
              )
            );
          } else if (frame.event === "tool_call_result") {
            const callId = String(frame.data.id ?? "");
            const toolName = String(frame.data.name ?? "");
            const result = (frame.data.result as Record<string, unknown>) ?? {};
            const hasError = "error" in result;
            const isCityFollowUp =
              /^(bengaluru|bangalore|mumbai|delhi|hyderabad|chennai|pune)$/i.test(text.trim());
            const prevUserText = isCityFollowUp
              ? (messages.filter((m) => m.role === "user").at(-1)?.content ?? text)
              : text;
            const wantsRestaurantsOnly =
              /\b(restaurant|restaurants|places|open now|what'?s open|whats open)\b/i.test(
                prevUserText
              ) &&
              !/\b(dish|dishes|menu|food|eat|spicy|sweet|under\s*₹?\d+|biryani|paneer|dosa|curry|chaat|tikka|meal|snacks)\b/i.test(
                prevUserText
              );

            let restaurants: ChatRestaurantCard[] | undefined;
            let dishes: DishSummary[] | undefined;

            if (toolName === "search_restaurants" && Array.isArray(result.items)) {
              const items = result.items as DishSummary[];
              if (wantsRestaurantsOnly) {
                const seen = new Set<string>();
                restaurants = [];
                for (const item of items) {
                  if (!seen.has(item.restaurant_id)) {
                    seen.add(item.restaurant_id);
                    restaurants.push({
                      restaurant_id: item.restaurant_id,
                      restaurant_name: item.restaurant_name,
                      cuisine: item.cuisine,
                      city: item.city,
                      restaurant_rating: item.restaurant_rating,
                      is_open: item.is_open,
                      estimated_eta_minutes: item.estimated_eta_minutes,
                    });
                  }
                }
              } else {
                dishes = items;
              }
            } else if (toolName === "get_menu" && Array.isArray(result.dishes)) {
              const rid = String(result.restaurant_id ?? "");
              const rname = String(result.restaurant_name ?? "");
              const isOpen = Boolean(result.is_open ?? true);
              dishes = (result.dishes as Record<string, unknown>[])
                .filter((d) => d.eligible_for_user !== false)
                .map((d) => ({
                  dish_id: String(d.id ?? ""),
                  name: String(d.name ?? ""),
                  restaurant_id: rid,
                  restaurant_name: rname,
                  city: "",
                  cuisine: "",
                  restaurant_rating: 0,
                  is_open: isOpen,
                  veg_type: (d.veg_type as DishSummary["veg_type"]) ?? "veg",
                  jain_friendly: Boolean(d.jain_friendly),
                  spice_level: Number(d.spice_level ?? 0),
                  allergens: Array.isArray(d.allergens) ? (d.allergens as string[]) : [],
                  price: Number(d.price ?? 0),
                  prep_minutes: Number(d.prep_minutes ?? 15),
                  rating: Number(d.rating ?? 0),
                  estimated_eta_minutes: null,
                }));
            }

            setMessages((prev) =>
              prev.map((m) => {
                if (m.id !== assistantId) return m;
                return {
                  ...m,
                  restaurants: restaurants ?? m.restaurants,
                  dishes: dishes ?? m.dishes,
                  toolTraces: m.toolTraces?.map((t) =>
                    t.id === callId
                      ? { ...t, result, status: hasError ? "error" : "done" }
                      : t
                  ),
                };
              })
            );
          } else if (frame.event === "cart_updated") {
            void fetchCart(token).then(setCart).catch(() => undefined);
            setPendingPreview(null);
          } else if (frame.event === "order_preview") {
            const preview = frame.data as unknown as OrderPreview;
            setPendingPreview(preview);
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantId ? { ...m, preview } : m))
            );
          } else if (frame.event === "order_placed") {
            const raw = frame.data as Record<string, unknown>;
            const order = {
              ...(raw as unknown as Order),
              id: String(raw.id ?? raw.order_id ?? ""),
            };
            setPendingPreview(null);
            void fetchCart(token).then(setCart).catch(() => undefined);
            void fetchPreferences(token).then(setPreferenceMemory).catch(() => undefined);
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantId ? { ...m, orderPlaced: order } : m))
            );
          } else if (frame.event === "error") {
            setError(String(frame.data.message ?? "Agent error"));
          }
        },
        controller.signal
      );
      const convs = await listConversations(token);
      setConversations(convs);

      // If the user asked for restaurants and the model answered from prior turn context without re-running search_restaurants,
      // surface the restaurant cards from the latest search_restaurants tool trace in the conversation.
      const asksRestaurants =
        /\b(restaurant|restaurants|places|open now|what'?s open|whats open)\b/i.test(text) &&
        !/\b(dish|dishes|menu|food|eat|spicy|sweet|under\s*₹?\d+|biryani|paneer|dosa|curry|chaat|tikka|meal|snacks)\b/i.test(
          text
        );
      if (asksRestaurants) {
        setMessages((prev) => {
          const targetMsg = prev.find((m) => m.id === assistantId);
          if (!targetMsg || targetMsg.restaurants?.length || targetMsg.dishes?.length) return prev;
          let fallbackItems: DishSummary[] | null = null;
          for (let i = prev.length - 1; i >= 0; i--) {
            const trace = prev[i].toolTraces?.find(
              (t) =>
                t.name === "search_restaurants" &&
                t.result &&
                Array.isArray((t.result as Record<string, unknown>).items)
            );
            if (trace?.result) {
              fallbackItems = (trace.result as Record<string, unknown>).items as DishSummary[];
              break;
            }
          }
          if (!fallbackItems?.length) return prev;
          const seen = new Set<string>();
          const cards: ChatRestaurantCard[] = [];
          for (const item of fallbackItems) {
            if (!seen.has(item.restaurant_id)) {
              seen.add(item.restaurant_id);
              cards.push({
                restaurant_id: item.restaurant_id,
                restaurant_name: item.restaurant_name,
                cuisine: item.cuisine,
                city: item.city,
                restaurant_rating: item.restaurant_rating,
                is_open: item.is_open,
                estimated_eta_minutes: item.estimated_eta_minutes,
              });
            }
          }
          return prev.map((m) => (m.id === assistantId ? { ...m, restaurants: cards } : m));
        });
      }
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        handleActionError(err, "Streaming failed");
      }
    } finally {
      setStreaming(false);
      abortRef.current = null;
    }
  };

  const handleAddDish = async (dishId: string) => {
    if (!token) return;
    setCartBusy(true);
    setError(null);
    try {
      const updated = await addCartItem(token, dishId, 1, false);
      setCart(updated);
      setPendingPreview(null);
    } catch (err) {
      if (err instanceof AuthError) {
        handleLogout();
        return;
      }
      const msg = err instanceof Error ? err.message : "Failed to add item";
      if (msg.includes("replace_cart=true")) {
        setPendingSwitchDishId(dishId);
        return;
      }
      setError(msg);
    } finally {
      setCartBusy(false);
    }
  };

  const handleConfirmSwitchCart = async () => {
    if (!token || !pendingSwitchDishId) return;
    const dishId = pendingSwitchDishId;
    setPendingSwitchDishId(null);
    setCartBusy(true);
    setError(null);
    try {
      const replaced = await addCartItem(token, dishId, 1, true);
      setCart(replaced);
      setPendingPreview(null);
    } catch (replaceErr) {
      handleActionError(replaceErr, "Failed to replace cart");
    } finally {
      setCartBusy(false);
    }
  };

  const handleUpdateQty = async (itemId: string, qty: number) => {
    if (!token) return;
    setCartBusy(true);
    setError(null);
    try {
      setCart(await updateCartItem(token, itemId, qty));
      setPendingPreview(null);
    } catch (err) {
      handleActionError(err, "Could not update quantity");
    } finally {
      setCartBusy(false);
    }
  };

  const handleRemoveItem = async (itemId: string) => {
    if (!token) return;
    setCartBusy(true);
    setError(null);
    try {
      setCart(await removeCartItem(token, itemId));
      setPendingPreview(null);
    } catch (err) {
      handleActionError(err, "Could not remove item");
    } finally {
      setCartBusy(false);
    }
  };

  const handleClearCart = async () => {
    if (!token) return;
    setCartBusy(true);
    setError(null);
    try {
      setCart(await clearCart(token));
      setPendingPreview(null);
    } catch (err) {
      handleActionError(err, "Could not clear cart");
    } finally {
      setCartBusy(false);
    }
  };

  const handlePreviewOrder = async () => {
    if (!token) return;
    setCartBusy(true);
    setError(null);
    try {
      const preview = await previewOrderApi(token, selectedAddressId);
      setPendingPreview(preview);
      setActiveTab("chat");
      setMessages((prev) => [
        ...prev,
        {
          id: `preview-${Date.now()}`,
          role: "assistant",
          content: `Here is your order preview from ${preview.restaurant_name}. Please confirm to place the order.`,
          timestamp: formatTime(),
          preview,
        },
      ]);
      setMobileCartOpen(false);
    } catch (err) {
      handleActionError(err, "Could not preview order");
    } finally {
      setCartBusy(false);
    }
  };

  const handleConfirmOrder = async (confirmationId: string, highValueAck: boolean) => {
    if (!token) return;
    setError(null);
    try {
      const order = await confirmOrderApi(token, confirmationId, highValueAck);
      setPendingPreview(null);
      setCart(await fetchCart(token));
      void fetchPreferences(token).then(setPreferenceMemory).catch(() => undefined);
      setMessages((prev) => [
        ...prev,
        {
          id: `order-${Date.now()}`,
          role: "assistant",
          content: `Order ${order.id} placed successfully!`,
          timestamp: formatTime(),
          orderPlaced: order,
        },
      ]);
    } catch (err) {
      handleActionError(err, "Order confirmation failed");
    }
  };

  const handleTrackOrder = async (orderId: string) => {
    if (!token) return;
    setError(null);
    try {
      const updated = await trackOrderApi(token, orderId);
      setMessages((prev) =>
        prev.map((m) =>
          m.orderPlaced?.id === orderId ? { ...m, orderPlaced: updated } : m
        )
      );
    } catch (err) {
      handleActionError(err, "Could not refresh order status");
    }
  };

  const handleCancelOrder = async (orderId: string) => {
    if (!token) return;
    setError(null);
    try {
      const updated = await cancelOrderApi(token, orderId);
      setMessages((prev) =>
        prev.map((m) =>
          m.orderPlaced?.id === orderId ? { ...m, orderPlaced: updated } : m
        )
      );
    } catch (err) {
      handleActionError(err, "Could not cancel order");
    }
  };
  const handleUpdateProfile = async (payload: {
    diet: DietType;
    allergens: string[];
    default_budget: number | null;
  }) => {
    if (!token) return;
    setError(null);
    try {
      const updated = await updateProfile(token, payload);
      setProfile(updated);
      setPendingPreview(null);
    } catch (err) {
      handleActionError(err, "Could not update preferences");
      throw err;
    }
  };

  const refreshAddresses = async (authToken: string) => {
    const addrs = await fetchAddresses(authToken);
    setAddresses(addrs);
    setSelectedAddressId((prev) =>
      prev && addrs.some((a) => a.id === prev)
        ? prev
        : (addrs.find((a) => a.is_default) ?? addrs[0] ?? null)?.id ?? null
    );
  };

  const handleCreateAddress = async (payload: {
    label: string;
    address_line: string;
    city: string;
    is_default: boolean;
  }) => {
    if (!token) return;
    const created = await createAddressApi(token, payload);
    await refreshAddresses(token);
    if (payload.is_default || created.is_default) {
      setSelectedAddressId(created.id);
    }
    setPendingPreview(null);
  };

  const handleUpdateAddress = async (
    addressId: string,
    payload: {
      label: string;
      address_line: string;
      city: string;
      is_default: boolean;
    }
  ) => {
    if (!token) return;
    await updateAddressApi(token, addressId, payload);
    await refreshAddresses(token);
    setPendingPreview(null);
  };

  const handleSetDefaultAddress = async (addressId: string) => {
    if (!token) return;
    await setDefaultAddressApi(token, addressId);
    setSelectedAddressId(addressId);
    await refreshAddresses(token);
    setPendingPreview(null);
  };

  const handleDeleteAddress = async (addressId: string) => {
    if (!token) return;
    await deleteAddressApi(token, addressId);
    await refreshAddresses(token);
    setPendingPreview(null);
  };

  const handleUpdatePreferences = async (payload: {
    explicit_likes: string[];
    explicit_dislikes: string[];
  }) => {
    if (!token) return;
    setPreferenceMemory(await updatePreferencesApi(token, payload));
  };

  const handleClearPreferences = async () => {
    if (!token) return;
    setPreferenceMemory(await clearPreferencesApi(token));
  };

  if (!token) {
    return (
      <ClickSpark
        sparkColor={["#F5B585", "#B9CF9A", "#597854"]}
        sparkCount={7}
        sparkSize={10}
        sparkRadius={24}
        duration={420}
      >
        {showIntro && <IntroSplash onComplete={() => setShowIntro(false)} />}
        <AuthGate onAuthenticated={handleAuthenticated} />
      </ClickSpark>
    );
  }

  return (
    <ClickSpark
      sparkColor={["#F5B585", "#B9CF9A", "#597854"]}
      sparkCount={7}
      sparkSize={10}
      sparkRadius={22}
      duration={400}
      style={{ height: "100vh", overflow: "hidden" }}
    >
    <div className="h-screen flex overflow-hidden bg-[var(--surface-primary)]">
      <div
        className={`hidden lg:block shrink-0 overflow-hidden transition-all duration-300 ease-out ${
          sidebarCollapsed ? "w-0 opacity-0" : "w-68 opacity-100"
        }`}
      >
        <div className="w-68 h-full">
          <Sidebar
          conversations={conversations}
          activeConversationId={activeConvId}
          profile={profile}
          addresses={addresses}
          preferenceMemory={preferenceMemory}
          openSettingsTab={openSettingsTab}
          onSettingsHandled={() => setOpenSettingsTab(null)}
          onNewConversation={() => {
            setActiveConvId(null);
            setMessages([]);
            setError(null);
            setActiveTab("chat");
          }}
          onSelectConversation={(id) => {
            setActiveTab("chat");
            void handleSelectConversation(id);
          }}
          onDeleteConversation={handleDeleteConversation}
          onUpdateProfile={handleUpdateProfile}
          onCreateAddress={handleCreateAddress}
          onUpdateAddress={handleUpdateAddress}
          onSetDefaultAddress={handleSetDefaultAddress}
          onDeleteAddress={handleDeleteAddress}
          onUpdatePreferences={handleUpdatePreferences}
          onClearPreferences={handleClearPreferences}
          onLogout={handleLogout}
        />
        </div>
      </div>

      {mobileSidebarOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div className="w-72 h-full">
            <Sidebar
              conversations={conversations}
              activeConversationId={activeConvId}
              profile={profile}
              addresses={addresses}
              preferenceMemory={preferenceMemory}
              openSettingsTab={openSettingsTab}
              onSettingsHandled={() => setOpenSettingsTab(null)}
              onNewConversation={() => {
                setActiveConvId(null);
                setMessages([]);
                setError(null);
                setActiveTab("chat");
                setMobileSidebarOpen(false);
              }}
              onSelectConversation={(id) => {
                setActiveTab("chat");
                setMobileSidebarOpen(false);
                void handleSelectConversation(id);
              }}
              onDeleteConversation={handleDeleteConversation}
              onUpdateProfile={handleUpdateProfile}
              onCreateAddress={handleCreateAddress}
              onUpdateAddress={handleUpdateAddress}
              onSetDefaultAddress={handleSetDefaultAddress}
              onDeleteAddress={handleDeleteAddress}
              onUpdatePreferences={handleUpdatePreferences}
              onClearPreferences={handleClearPreferences}
              onLogout={handleLogout}
              onCloseMobile={() => setMobileSidebarOpen(false)}
            />
          </div>
          <div className="flex-1 bg-slate-900/50" onClick={() => setMobileSidebarOpen(false)} />
        </div>
      )}

      <main className="flex-1 flex flex-col min-w-0">
        <header className="h-14 bg-white border-b border-[var(--border-default)] px-3 sm:px-4 flex items-center justify-between gap-2 shrink-0">
          <div className="flex items-center gap-2 sm:gap-3">
            <button
              type="button"
              aria-label="Open menu"
              onClick={() => setMobileSidebarOpen(true)}
              className="lg:hidden p-2 rounded-lg text-[var(--text-primary)] hover:bg-[var(--surface-secondary)] min-h-[40px] min-w-[40px] flex items-center justify-center"
            >
              <BrandIcon name="menu" size={20} />
            </button>
            <button
              type="button"
              aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              onClick={() => setSidebarCollapsed((v) => !v)}
              className="hidden lg:inline-flex items-center justify-center p-2 rounded-lg text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--surface-secondary)] transition cursor-pointer"
            >
              <svg
                width="18"
                height="18"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.75"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
                className={`transition-transform duration-300 ${sidebarCollapsed ? "rotate-180" : ""}`}
              >
                <rect x="3" y="4" width="18" height="16" rx="2" />
                <path d="M9 4v16" />
                <path d="M15 10l-2 2 2 2" />
              </svg>
            </button>
            <img
              src="/brand/logos/twiggy-genie-symbol.svg"
              alt=""
              aria-hidden="true"
              width={28}
              height={28}
              className="hidden sm:block lg:hidden h-7 w-7"
            />
            <h1 className="hidden sm:block font-display text-[var(--text-primary)] text-base sm:text-lg whitespace-nowrap">
              Twiggy Genie
            </h1>
          </div>

          <nav aria-label="Workspace mode" className="flex items-center gap-1 bg-[var(--surface-secondary)] p-1 rounded-xl text-xs font-medium shrink-0">
            <button
              type="button"
              onClick={() => setActiveTab("chat")}
              className={`inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-lg whitespace-nowrap transition ${
                activeTab === "chat"
                  ? "bg-white text-[var(--text-primary)] shadow-xs font-semibold"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              <BrandIcon name="chat" size={16} className="shrink-0" />
              <span>Chat</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("explore")}
              className={`inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-lg whitespace-nowrap transition ${
                activeTab === "explore"
                  ? "bg-white text-[var(--text-primary)] shadow-xs font-semibold"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              <BrandIcon name="compass" size={16} className="shrink-0" />
              <span>Explore</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("group")}
              className={`inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-lg whitespace-nowrap transition ${
                activeTab === "group"
                  ? "bg-white text-[var(--text-primary)] shadow-xs font-semibold"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              <BrandIcon name="order" size={16} className="shrink-0" />
              <span>Group</span>
            </button>
          </nav>

          <div className="flex items-center gap-1">
            <button
              type="button"
              aria-label={cartCollapsed ? "Expand cart" : "Collapse cart"}
              title={cartCollapsed ? "Expand cart" : "Collapse cart"}
              onClick={() => setCartCollapsed((v) => !v)}
              className="hidden lg:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--surface-secondary)] transition cursor-pointer whitespace-nowrap shrink-0"
            >
              <BrandIcon name="cart" size={16} />
              <span>{cartCollapsed ? "Show Cart" : "Hide Cart"}</span>
              {cart && cart.items.length > 0 && (
                <span className="tabular-price px-1.5 py-0.5 rounded-full bg-[var(--brand-accent)] text-[var(--brand-primary)] text-[10px] font-bold">
                  {cart.items.reduce((acc, i) => acc + i.quantity, 0)}
                </span>
              )}
            </button>
            <button
              type="button"
              aria-label="Open cart"
              onClick={() => setMobileCartOpen(true)}
              className="lg:hidden relative p-2 rounded-lg text-[var(--text-primary)] hover:bg-[var(--surface-secondary)] min-h-[40px] min-w-[40px] flex items-center justify-center"
            >
              <BrandIcon name="cart" size={20} />
              {cart && cart.items.length > 0 && (
                <span className="tabular-price absolute -top-0.5 -right-0.5 h-4 w-4 rounded-full bg-[var(--brand-accent)] text-[var(--brand-primary)] text-[10px] font-bold flex items-center justify-center">
                  {cart.items.reduce((acc, i) => acc + i.quantity, 0)}
                </span>
              )}
            </button>
          </div>
        </header>

        {error && activeTab === "explore" && (
          <div
            role="alert"
            className="mx-4 mt-3 rounded-xl bg-[#A03938]/10 border border-[var(--status-error)]/30 px-3.5 py-2.5 text-xs text-[var(--status-error)] flex flex-wrap items-center justify-between gap-2"
          >
            <div>
              <span>{error}</span>
              {/budget/i.test(error) && (
                <span className="block text-[11px] text-[var(--text-secondary)] mt-0.5">
                  You capped your default budget. Change your preference to add this item.
                </span>
              )}
            </div>
            <div className="flex items-center gap-3 shrink-0">
              {/budget/i.test(error) && (
                <button
                  type="button"
                  onClick={() => setOpenSettingsTab("diet")}
                  className="px-2.5 py-1 rounded-lg bg-[var(--brand-primary)] text-white font-semibold hover:opacity-95 transition cursor-pointer"
                >
                  Change Budget
                </button>
              )}
              <button
                type="button"
                onClick={() => setError(null)}
                className="font-semibold underline cursor-pointer"
              >
                Dismiss
              </button>
            </div>
          </div>
        )}

        {activeTab === "explore" ? (
          <RestaurantExplorer
            onAddDish={handleAddDish}
            defaultCity={
              addresses.find((a) => a.id === selectedAddressId)?.city ??
              addresses.find((a) => a.is_default)?.city ??
              ""
            }
          />
        ) : activeTab === "group" ? (
          <GroupOrderPanel
            token={token}
            currentUserId={profile?.user_id ?? null}
            selectedAddressId={selectedAddressId}
            onOrderPlaced={(order) => {
              setActiveTab("chat");
              setMessages((prev) => [
                ...prev,
                {
                  id: `group-order-${order.id}`,
                  role: "assistant",
                  content: `Group order ${order.id} placed successfully!`,
                  timestamp: formatTime(),
                  orderPlaced: order,
                },
              ]);
              void fetchPreferences(token).then(setPreferenceMemory).catch(() => undefined);
            }}
          />
        ) : (
          <ChatWorkspace
            messages={messages}
            streaming={streaming}
            loadingHistory={loadingHistory}
            error={error}
            onSend={handleSend}
            onRetry={lastPrompt ? () => void handleSend(lastPrompt, true) : undefined}
            onStop={() => abortRef.current?.abort()}
            onAddDish={handleAddDish}
            onConfirmOrder={handleConfirmOrder}
            pendingConfirmationId={pendingPreview?.confirmation_id ?? null}
            onTrackOrder={handleTrackOrder}
            onCancelOrder={handleCancelOrder}
            onOpenBudgetSettings={() => setOpenSettingsTab("diet")}
          />
        )}
      </main>

      <div
        className={`hidden lg:block shrink-0 overflow-hidden transition-all duration-300 ease-out ${
          cartCollapsed ? "w-0 opacity-0" : "w-80 opacity-100"
        }`}
      >
        <div className="w-80 h-full">
          <CartPanel
          cart={cart}
          profile={profile}
          pendingPreview={pendingPreview}
          addresses={addresses}
          selectedAddressId={selectedAddressId}
          onSelectAddress={(id) => {
            setSelectedAddressId(id);
            setPendingPreview(null);
          }}
          onManageAddresses={() => setOpenSettingsTab("addresses")}
          onUpdateQuantity={handleUpdateQty}
          onRemoveItem={handleRemoveItem}
          onClearCart={handleClearCart}
          onPreviewOrder={handlePreviewOrder}
          busy={cartBusy}
        />
        </div>
      </div>

      {mobileCartOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex justify-end">
          <div className="flex-1 bg-slate-900/50" onClick={() => setMobileCartOpen(false)} />
          <div className="w-80 max-w-[90vw] h-full">
            <CartPanel
              cart={cart}
              profile={profile}
              pendingPreview={pendingPreview}
              addresses={addresses}
              selectedAddressId={selectedAddressId}
              onSelectAddress={(id) => {
                setSelectedAddressId(id);
                setPendingPreview(null);
              }}
              onManageAddresses={() => {
                setMobileCartOpen(false);
                setOpenSettingsTab("addresses");
              }}
              onUpdateQuantity={handleUpdateQty}
              onRemoveItem={handleRemoveItem}
              onClearCart={handleClearCart}
              onPreviewOrder={handlePreviewOrder}
              busy={cartBusy}
              onCloseMobile={() => setMobileCartOpen(false)}
            />
          </div>
        </div>
      )}
      {pendingSwitchDishId && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="switch-cart-title"
        >
          <div className="w-full max-w-sm rounded-2xl border border-[var(--border-default)] bg-white p-5 shadow-xl space-y-3">
            <h3
              id="switch-cart-title"
              className="font-display text-base font-semibold text-[var(--text-primary)]"
            >
              Replace your current cart?
            </h3>
            <p className="text-sm text-[var(--text-secondary)]">
              Your cart already has items from{" "}
              <span className="font-medium text-[var(--text-primary)]">
                {cart?.restaurant_name ?? "another restaurant"}
              </span>
              . Twiggy orders are from one restaurant at a time. Clear it and add this dish?
            </p>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setPendingSwitchDishId(null)}
                className="px-3 py-1.5 rounded-lg border border-[var(--border-default)] text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-primary)]"
              >
                Keep Current Cart
              </button>
              <button
                type="button"
                disabled={cartBusy}
                onClick={() => void handleConfirmSwitchCart()}
                className="px-3 py-1.5 rounded-lg bg-[var(--brand-primary)] text-white text-xs font-semibold hover:opacity-95 disabled:opacity-50"
              >
                Replace Cart
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
    </ClickSpark>
  );
}
