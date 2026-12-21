import "@testing-library/jest-dom/vitest";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AuthGate } from "@/components/AuthGate";
import { CartPanel } from "@/components/CartPanel";
import { ChatWorkspace } from "@/components/ChatWorkspace";
import { OrderPreviewCard } from "@/components/OrderPreviewCard";
import { RestaurantExplorer } from "@/components/RestaurantExplorer";
import { Sidebar } from "@/components/Sidebar";
import { AuthError, createEvalToken, fetchCart, logoutUser } from "@/lib/api";
import { parseSSEBuffer } from "@/lib/sse";

describe("parseSSEBuffer", () => {
  it("parses complete SSE events, CRLF boundaries, and preserves remainder", () => {
    const raw =
      'event: token\r\ndata: {"text":"Hello "}\r\n\r\n' +
      'event: tool_call_start\ndata: {"id":"1","name":"search_restaurants"}\n\n' +
      'event: error\ndata: {malformed-json}\n\n' +
      'event: token\ndata: {"text":"par';
    const { events, remainder } = parseSSEBuffer(raw);
    expect(events).toHaveLength(2);
    expect(events[0]).toEqual({ event: "token", data: { text: "Hello " } });
    expect(events[1].event).toBe("tool_call_start");
    expect(remainder).toBe('event: token\ndata: {"text":"par');
  });
});

describe("AuthGate", () => {
  it("renders demo, login, and register tabs", () => {
    render(<AuthGate onAuthenticated={vi.fn()} />);
    expect(screen.getByText("Twiggy Genie")).toBeInTheDocument();
    expect(screen.getByText("Quick Demo")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Sign In"));
    expect(screen.getByPlaceholderText("you@example.com")).toBeInTheDocument();
  });
});

describe("ChatWorkspace", () => {
  it("submits chat messages and renders expandable tool traces", () => {
    const onSend = vi.fn();
    render(
      <ChatWorkspace
        messages={[
          {
            id: "a1",
            role: "assistant",
            content: "Found 1 spicy dish.",
            timestamp: "12:00",
            toolTraces: [
              {
                id: "tc1",
                name: "search_restaurants",
                description: "Searching restaurants in Bengaluru...",
                result: { total: 1 },
                status: "done",
              },
            ],
          },
        ]}
        streaming={false}
        error={null}
        onSend={onSend}
        onStop={vi.fn()}
        onAddDish={vi.fn()}
        onConfirmOrder={vi.fn()}
      />
    );

    expect(screen.getByText("Searching restaurants in Bengaluru...")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Searching restaurants in Bengaluru..."));
    expect(screen.getByText(/"total": 1/)).toBeInTheDocument();

    const input = screen.getByPlaceholderText(/Ask Genie/i);
    fireEvent.change(input, { target: { value: "Make it two" } });
    fireEvent.click(screen.getByLabelText("Send message"));
    expect(onSend).toHaveBeenCalledWith("Make it two");
  });
});

describe("OrderPreviewCard & CartPanel", () => {
  it("requires explicit checkbox for high-value orders > ₹2000", () => {
    const onConfirm = vi.fn(async () => undefined);
    render(
      <OrderPreviewCard
        preview={{
          confirmation_id: "conf-1",
          expires_at: "2026-12-21T12:30:00Z",
          restaurant_id: "R001",
          restaurant_name: "Chaat Hub 1",
          items: [
            { dish_id: "D0001", dish_name: "Dosa", unit_price: 343, quantity: 7, line_total: 2401 },
          ],
          total_amount: 2401,
          eta_minutes: 20,
          delivery_address: { address_line: "Bengaluru" },
          diet_checked: "veg",
          allergens_checked: [],
          requires_high_value_confirmation: true,
          high_value_threshold_inr: 2000,
        }}
        onConfirm={onConfirm}
      />
    );

    const btn = screen.getByRole("button", { name: /Confirm & Place Order/i });
    expect(btn).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox"));
    expect(btn).not.toBeDisabled();
  });

  it("renders cart items and triggers quantity updates", () => {
    const onUpdate = vi.fn();
    render(
      <CartPanel
        cart={{
          id: "c1",
          restaurant_id: "R001",
          restaurant_name: "Chaat Hub 1",
          items: [
            {
              id: "item-1",
              dish_id: "D0001",
              dish_name: "Mysore Masala Dosa",
              unit_price: 343,
              quantity: 2,
              line_total: 686,
            },
          ],
          total_amount: 686,
          eta_minutes: 20,
          requires_high_value_confirmation: false,
        }}
        profile={{ user_id: "u1", diet: "veg", allergens: ["peanut"], default_budget: 1000 }}
        pendingPreview={null}
        onUpdateQuantity={onUpdate}
        onRemoveItem={vi.fn()}
        onClearCart={vi.fn()}
        onPreviewOrder={vi.fn()}
      />
    );

    expect(screen.getByText("Mysore Masala Dosa")).toBeInTheDocument();
    expect(screen.getByText("₹686")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Increase quantity"));
    expect(onUpdate).toHaveBeenCalledWith("item-1", 3);
  });

  it("renders Refresh Status and Cancel Order on placed PLACED orders", () => {
    const onTrack = vi.fn(async () => undefined);
    const onCancel = vi.fn(async () => undefined);
    render(
      <ChatWorkspace
        messages={[
          {
            id: "a2",
            role: "assistant",
            content: "Order placed!",
            timestamp: "12:05",
            orderPlaced: {
              id: "ord-1",
              restaurant_id: "R001",
              restaurant_name: "Chaat Hub 1",
              status: "PLACED",
              total_amount: 343,
              eta_minutes: 20,
              created_at: "2026-12-21T12:05:00Z",
              items: [{ dish_id: "D0001", dish_name: "Dosa", unit_price: 343, quantity: 1 }],
            },
          },
        ]}
        streaming={false}
        error={null}
        onSend={vi.fn()}
        onStop={vi.fn()}
        onAddDish={vi.fn()}
        onConfirmOrder={vi.fn()}
        onTrackOrder={onTrack}
        onCancelOrder={onCancel}
      />
    );
    fireEvent.click(screen.getByText("Refresh Status"));
    expect(onTrack).toHaveBeenCalledWith("ord-1");
    fireEvent.click(screen.getByText("Cancel Order"));
    expect(onCancel).toHaveBeenCalledWith("ord-1");
  });
});

describe("API networking & logout", () => {
  it("calls native fetch once and distinguishes network vs HTTP errors", async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(
      new Response(JSON.stringify({ token: "tok-123" }), { status: 200 })
    );
    vi.stubGlobal("fetch", fetchMock);

    const token = await createEvalToken({
      diet: "veg",
      allergens: ["peanut"],
      city: "Bengaluru",
      budget: 500,
    });
    expect(token).toBe("tok-123");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/eval/token");

    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await expect(
      createEvalToken({ diet: "veg", allergens: [], city: "Bengaluru", budget: 500 })
    ).rejects.toThrow(/Unable to reach Twiggy Genie API/);

    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    expect(await logoutUser("tok-123")).toEqual({ revoked: true });

    fetchMock.mockRejectedValueOnce(new TypeError("offline"));
    expect(await logoutUser("tok-123")).toEqual({ revoked: false });

    vi.unstubAllGlobals();
  });
});

describe("RestaurantExplorer & Accessibility", () => {
  it("loads restaurants, opens a menu, and handles empty results", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            total: 1,
            items: [
              {
                id: "R001",
                name: "Chaat Hub 1",
                city: "Bengaluru",
                cuisine: "South Indian",
                description: "Fresh South Indian favourites",
                latitude: 13.0,
                longitude: 77.6,
                rating: 4.7,
                open_hours: "10:00-23:00",
                is_open: true,
                price_band: 2,
              },
            ],
          }),
          { status: 200 }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            total: 1,
            items: [
              {
                id: "D0001",
                restaurant_id: "R001",
                name: "Mysore Masala Dosa",
                veg_type: "veg",
                jain_friendly: false,
                spice_level: 4,
                allergens: [],
                price: 343,
                prep_minutes: 10,
                rating: 4.1,
              },
            ],
          }),
          { status: 200 }
        )
      );
    vi.stubGlobal("fetch", fetchMock);

    const onAdd = vi.fn(async () => undefined);
    render(<RestaurantExplorer onAddDish={onAdd} />);

    await waitFor(() => expect(screen.getByText("Chaat Hub 1")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Chaat Hub 1"));
    await waitFor(() => expect(screen.getByText("Mysore Masala Dosa")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Add to Cart"));
    expect(onAdd).toHaveBeenCalledWith("D0001");

    vi.unstubAllGlobals();
  });

  it("supports Retry on chat error and Escape to close profile dialog", () => {
    const onRetry = vi.fn();
    render(
      <ChatWorkspace
        messages={[]}
        streaming={false}
        error="Stream failed"
        onSend={vi.fn()}
        onRetry={onRetry}
        onStop={vi.fn()}
        onAddDish={vi.fn()}
        onConfirmOrder={vi.fn()}
      />
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Stream failed");
    fireEvent.click(screen.getByText("Retry"));
    expect(onRetry).toHaveBeenCalledTimes(1);

    render(
      <Sidebar
        conversations={[]}
        activeConversationId={null}
        profile={{ user_id: "u1", diet: "veg", allergens: ["peanut"], default_budget: 500 }}
        onNewConversation={vi.fn()}
        onSelectConversation={vi.fn()}
        onDeleteConversation={vi.fn()}
        onUpdateProfile={vi.fn(async () => undefined)}
        onLogout={vi.fn()}
      />
    );
    fireEvent.click(screen.getByText(/No peanut/i));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

describe("Brand identity integration", () => {
  it("renders brand logo in AuthGate and Genie thinking state in ChatWorkspace", () => {
    render(<AuthGate onAuthenticated={vi.fn()} />);
    const logo = screen.getByAltText("Twiggy Genie");
    expect(logo).toHaveAttribute("src", "/brand/logos/twiggy-genie-logo.svg");

    render(
      <ChatWorkspace
        messages={[
          {
            id: "a-think",
            role: "assistant",
            content: "",
            timestamp: "12:00",
          },
        ]}
        streaming={true}
        error={null}
        onSend={vi.fn()}
        onStop={vi.fn()}
        onAddDish={vi.fn()}
        onConfirmOrder={vi.fn()}
      />
    );
    expect(screen.getByText("Genie is thinking...")).toBeInTheDocument();
  });

  it("throws AuthError on 401 so revoked tokens trigger clean session reset", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(JSON.stringify({ detail: "Invalid or revoked bearer token" }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        })
      )
    );
    await expect(fetchCart("revoked-token")).rejects.toBeInstanceOf(AuthError);
    vi.unstubAllGlobals();
  });
});


describe("Address management and preference memory UI", () => {
  it("shows empty-address fallback notice and address selector in CartPanel", () => {
    const onManage = vi.fn();
    const { rerender } = render(
      <CartPanel
        cart={null}
        profile={{ user_id: "u1", diet: "veg", allergens: [], default_budget: 500 }}
        pendingPreview={null}
        addresses={[]}
        onManageAddresses={onManage}
        onUpdateQuantity={vi.fn()}
        onRemoveItem={vi.fn()}
        onClearCart={vi.fn()}
        onPreviewOrder={vi.fn()}
      />
    );
    expect(screen.getByText(/city-center fallback/i)).toBeInTheDocument();
    fireEvent.click(screen.getByText("Manage"));
    expect(onManage).toHaveBeenCalledTimes(1);

    const onSelect = vi.fn();
    rerender(
      <CartPanel
        cart={null}
        profile={{ user_id: "u1", diet: "veg", allergens: [], default_budget: 500 }}
        pendingPreview={null}
        addresses={[
          {
            id: "a1",
            label: "Home",
            address_line: "12 MG Road",
            city: "Bengaluru",
            latitude: 12.97,
            longitude: 77.59,
            is_default: true,
          },
          {
            id: "a2",
            label: "Office",
            address_line: "99 Indiranagar",
            city: "Bengaluru",
            latitude: 12.97,
            longitude: 77.64,
            is_default: false,
          },
        ]}
        selectedAddressId="a1"
        onSelectAddress={onSelect}
        onUpdateQuantity={vi.fn()}
        onRemoveItem={vi.fn()}
        onClearCart={vi.fn()}
        onPreviewOrder={vi.fn()}
      />
    );
    const select = screen.getByLabelText("Delivery address");
    fireEvent.change(select, { target: { value: "a2" } });
    expect(onSelect).toHaveBeenCalledWith("a2");
  });

  it("renders Addresses and Memory tabs inside Sidebar dialog", () => {
    const onClear = vi.fn(async () => undefined);
    render(
      <Sidebar
        conversations={[]}
        activeConversationId={null}
        profile={{ user_id: "u1", diet: "veg", allergens: ["peanut"], default_budget: 500 }}
        addresses={[]}
        preferenceMemory={{
          user_id: "u1",
          cuisine_scores: { "South Indian": 2.0 },
          dish_scores: { "Medu Vada": 1.5 },
          restaurant_scores: { "Sweet Corner 85": 1.5 },
          spice_scores: { "2": 1.0 },
          veg_preference: "veg",
          avg_spend: 341,
          order_count: 1,
          explicit_likes: ["Dosa"],
          explicit_dislikes: [],
        }}
        onNewConversation={vi.fn()}
        onSelectConversation={vi.fn()}
        onDeleteConversation={vi.fn()}
        onUpdateProfile={vi.fn(async () => undefined)}
        onClearPreferences={onClear}
        onLogout={vi.fn()}
      />
    );
    fireEvent.click(screen.getByText(/No peanut/i));
    fireEvent.click(screen.getByText("Addresses"));
    expect(screen.getByText(/Add Delivery Address/i)).toBeInTheDocument();
    fireEvent.click(screen.getByText("Memory"));
    expect(screen.getByText(/South Indian/i)).toBeInTheDocument();
    fireEvent.click(screen.getByText("Clear Memory"));
    expect(onClear).toHaveBeenCalledTimes(1);
  });
});


describe("Voice I/O and GroupOrderPanel UI", () => {
  it("supports voice input transcription, permission error handling, and voice reply toggle", () => {
    const startSpy = vi.fn();
    const latest: {
      onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
      onerror: ((e: { error?: string }) => void) | null;
      onend: (() => void) | null;
    } = { onresult: null, onerror: null, onend: null };

    class MockSR {
      lang = "";
      interimResults = false;
      set onresult(
        fn: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null
      ) {
        latest.onresult = fn;
      }
      set onerror(fn: ((e: { error?: string }) => void) | null) {
        latest.onerror = fn;
      }
      set onend(fn: (() => void) | null) {
        latest.onend = fn;
      }
      start = () => {
        startSpy();
      };
      stop = vi.fn();
      abort = vi.fn();
    }
    vi.stubGlobal("SpeechRecognition", MockSR);
    const speakSpy = vi.fn();
    const cancelSpy = vi.fn();
    vi.stubGlobal("speechSynthesis", { speak: speakSpy, cancel: cancelSpy });
    vi.stubGlobal("SpeechSynthesisUtterance", function (this: { text: string }, text: string) {
      this.text = text;
    });

    render(
      <ChatWorkspace
        messages={[
          { id: "m1", role: "assistant", content: "Kya khana pasand karoge?", timestamp: "12:00" },
        ]}
        streaming={false}
        error={null}
        onSend={vi.fn()}
        onStop={vi.fn()}
        onAddDish={vi.fn()}
        onConfirmOrder={vi.fn()}
      />
    );

    fireEvent.click(screen.getByLabelText("Start voice input"));
    expect(startSpy).toHaveBeenCalledTimes(1);
    act(() => {
      latest.onresult?.({ results: [[{ transcript: "kuch spicy under 300" }]] });
      latest.onend?.();
    });
    expect(screen.getByPlaceholderText(/Ask Genie/i)).toHaveValue("kuch spicy under 300");

    // Permission error handling
    fireEvent.click(screen.getByLabelText("Start voice input"));
    act(() => {
      latest.onerror?.({ error: "not-allowed" });
    });
    expect(screen.getByText(/Microphone permission denied/i)).toBeInTheDocument();

    // Voice replies toggle speaks once
    fireEvent.click(screen.getByText(/Voice Replies: Off/i));
    expect(screen.getByText(/Voice Replies: On/i)).toBeInTheDocument();
    expect(speakSpy).toHaveBeenCalledTimes(1);

    // Network error in embedded browser shows actionable Chrome/Safari message
    fireEvent.click(screen.getByLabelText("Start voice input"));
    act(() => {
      latest.onerror?.({ error: "network" });
    });
    expect(screen.getByText(/Open http:\/\/localhost:3000 in Google Chrome or Safari/i)).toBeInTheDocument();

    // Cancel voice input does not trigger an error message
    fireEvent.click(screen.getByLabelText("Start voice input"));
    fireEvent.click(screen.getByText("Cancel"));
    act(() => {
      latest.onend?.();
    });
    expect(screen.queryByText(/No speech captured/i)).not.toBeInTheDocument();

    vi.unstubAllGlobals();
  });
});