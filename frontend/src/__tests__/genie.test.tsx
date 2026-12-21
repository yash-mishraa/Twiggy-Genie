import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AuthGate } from "@/components/AuthGate";
import { CartPanel } from "@/components/CartPanel";
import { ChatWorkspace } from "@/components/ChatWorkspace";
import { OrderPreviewCard } from "@/components/OrderPreviewCard";
import { createEvalToken, logoutUser } from "@/lib/api";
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
