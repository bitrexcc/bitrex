import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { OrderEntry } from "@/components/trading/order-entry";
import { INSTRUMENTS } from "@/lib/api/mock/fixtures";

const INSTRUMENT = INSTRUMENTS[0]!;

describe("OrderEntry", () => {
  it("disables submission when trading is disabled by the API", () => {
    render(
      <OrderEntry
        instrument={INSTRUMENT}
        tradingEnabled={false}
        submitting={false}
        serverError={null}
        onSubmit={vi.fn()}
      />,
    );

    expect(screen.getByRole("button", { name: /trading disabled/i })).toBeDisabled();
  });

  it("blocks a limit order without a price before calling the API", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(
      <OrderEntry
        instrument={INSTRUMENT}
        tradingEnabled
        submitting={false}
        serverError={null}
        onSubmit={onSubmit}
      />,
    );

    fireEvent.change(screen.getByLabelText("Quantity"), { target: { value: "0.010" } });
    fireEvent.click(screen.getByRole("button", { name: /open long/i }));

    expect(await screen.findByText("Price is required for limit orders")).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("submits the intent with leverage when the form is valid", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(
      <OrderEntry
        instrument={INSTRUMENT}
        tradingEnabled
        submitting={false}
        serverError={null}
        onSubmit={onSubmit}
      />,
    );

    fireEvent.change(screen.getByLabelText("Price"), { target: { value: "65000.00" } });
    fireEvent.change(screen.getByLabelText("Quantity"), { target: { value: "0.010" } });
    fireEvent.click(screen.getByRole("button", { name: /open long/i }));

    await waitFor(() =>
      expect(onSubmit).toHaveBeenCalledWith({
        side: "BUY",
        type: "LIMIT",
        quantity: "0.010",
        price: "65000.00",
        leverage: 5,
      }),
    );
  });
});
