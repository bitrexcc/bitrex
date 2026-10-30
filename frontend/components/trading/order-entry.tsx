"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2 } from "lucide-react";
import { useForm, useWatch } from "react-hook-form";

import type { Instrument, OrderSide, OrderType } from "@/types/contract";
import { formatDecimal } from "@/lib/utils";
import { orderEntrySchema, type OrderEntryValues } from "@/features/auth/schemas";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";

export interface OrderDraft {
  side: OrderSide;
  type: OrderType;
  quantity: string;
  price?: string;
  triggerPrice?: string;
  takeProfit?: string;
  stopLoss?: string;
  leverage: number;
}

const TYPE_OPTIONS = [
  { value: "LIMIT", label: "Limit" },
  { value: "MARKET", label: "Market" },
  { value: "STOP_MARKET", label: "Stop market" },
  { value: "TAKE_PROFIT_MARKET", label: "Take profit market" },
];

/**
 * Order entry collects an intent and performs shape validation only. Margin, fees, notional,
 * precision, leverage limits and liquidation are the backend's responsibility; this component sends
 * what the user typed and renders the server's answer.
 */
export function OrderEntry({
  instrument,
  tradingEnabled,
  submitting,
  serverError,
  onSubmit,
  onRetry,
}: {
  instrument: Instrument;
  tradingEnabled: boolean;
  submitting: boolean;
  serverError: unknown;
  onSubmit: (draft: OrderDraft) => Promise<void>;
  onRetry?: () => void;
}) {
  const {
    register,
    handleSubmit,
    control,
    setValue,
    setError,
    formState: { errors },
  } = useForm<OrderEntryValues>({
    resolver: zodResolver(orderEntrySchema),
    defaultValues: {
      side: "BUY",
      type: "LIMIT",
      quantity: "",
      price: "",
      triggerPrice: "",
      takeProfit: "",
      stopLoss: "",
      leverage: 5,
    },
  });

  const side = useWatch({ control, name: "side" });
  const type = useWatch({ control, name: "type" });
  const isMarket = type === "MARKET";
  const needsTrigger = type === "STOP_MARKET" || type === "TAKE_PROFIT_MARKET";

  const submit = handleSubmit(async (values) => {
    if (type === "LIMIT" && !values.price) {
      setError("price", { message: "Price is required for limit orders" });
      return;
    }
    if (needsTrigger && !values.triggerPrice) {
      setError("triggerPrice", { message: "Trigger price is required for this order type" });
      return;
    }
    await onSubmit({
      side: values.side,
      type: values.type,
      quantity: values.quantity.trim(),
      ...(values.price ? { price: values.price.trim() } : {}),
      ...(values.triggerPrice ? { triggerPrice: values.triggerPrice.trim() } : {}),
      ...(values.takeProfit ? { takeProfit: values.takeProfit.trim() } : {}),
      ...(values.stopLoss ? { stopLoss: values.stopLoss.trim() } : {}),
      leverage: values.leverage,
    });
  });

  return (
    <form className="space-y-3" onSubmit={submit} noValidate>
      <div className="grid grid-cols-2 gap-1 rounded-md border border-line bg-canvas p-1">
        <button
          type="button"
          aria-pressed={side === "BUY"}
          onClick={() => setValue("side", "BUY")}
          className={
            side === "BUY"
              ? "rounded bg-brand py-1.5 text-xs font-semibold text-brand-ink"
              : "rounded py-1.5 text-xs text-muted hover:text-foreground"
          }
        >
          Buy / Long
        </button>
        <button
          type="button"
          aria-pressed={side === "SELL"}
          onClick={() => setValue("side", "SELL")}
          className={
            side === "SELL"
              ? "rounded bg-negative py-1.5 text-xs font-semibold text-white"
              : "rounded py-1.5 text-xs text-muted hover:text-foreground"
          }
        >
          Sell / Short
        </button>
      </div>

      <Field label="Order type" htmlFor="order-type">
        <Select
          id="order-type"
          value={type}
          onValueChange={(value) => setValue("type", value as OrderEntryValues["type"])}
          options={TYPE_OPTIONS}
        />
      </Field>

      <Field
        label={`Price${isMarket ? " (market)" : ""}`}
        htmlFor="order-price"
        error={errors.price?.message}
        hint={
          isMarket
            ? "Market orders execute at the backend's price."
            : `Tick size ${formatDecimal(instrument.priceTickSize)}`
        }
      >
        <Input
          id="order-price"
          inputMode="decimal"
          placeholder={isMarket ? "—" : "0.00"}
          disabled={isMarket}
          aria-invalid={Boolean(errors.price)}
          {...register("price")}
        />
      </Field>

      {needsTrigger ? (
        <Field label="Trigger price" htmlFor="order-trigger" error={errors.triggerPrice?.message}>
          <Input
            id="order-trigger"
            inputMode="decimal"
            placeholder="0.00"
            aria-invalid={Boolean(errors.triggerPrice)}
            {...register("triggerPrice")}
          />
        </Field>
      ) : null}

      <Field
        label="Quantity"
        htmlFor="order-quantity"
        error={errors.quantity?.message}
        hint={`Step ${formatDecimal(instrument.quantityStepSize)} ${instrument.baseAsset} · min ${formatDecimal(instrument.minQuantity)}`}
      >
        <Input
          id="order-quantity"
          inputMode="decimal"
          placeholder="0.000"
          aria-invalid={Boolean(errors.quantity)}
          {...register("quantity")}
        />
      </Field>

      <div className="grid grid-cols-2 gap-2">
        <Field label="Take profit" htmlFor="order-tp" error={errors.takeProfit?.message}>
          <Input
            id="order-tp"
            inputMode="decimal"
            placeholder="optional"
            {...register("takeProfit")}
          />
        </Field>
        <Field label="Stop loss" htmlFor="order-sl" error={errors.stopLoss?.message}>
          <Input
            id="order-sl"
            inputMode="decimal"
            placeholder="optional"
            {...register("stopLoss")}
          />
        </Field>
      </div>

      <Field
        label="Leverage"
        htmlFor="order-leverage"
        error={errors.leverage?.message}
        hint={`Configured maximum ${instrument.maxLeverage}×`}
      >
        <Input
          id="order-leverage"
          type="number"
          min={1}
          max={instrument.maxLeverage}
          step={1}
          aria-invalid={Boolean(errors.leverage)}
          {...register("leverage", { valueAsNumber: true })}
        />
      </Field>

      {serverError ? (
        <div
          role="alert"
          className="rounded border border-negative/30 bg-negative/10 px-2.5 py-2 text-xs text-negative"
        >
          <p>{(serverError as { message?: string }).message ?? "The order was rejected."}</p>
          {onRetry ? (
            <button
              type="button"
              onClick={onRetry}
              className="mt-1 text-[0.6875rem] text-negative underline"
            >
              Retry with a new idempotency key
            </button>
          ) : null}
        </div>
      ) : null}

      <Button
        type="submit"
        className="w-full"
        variant={side === "BUY" ? "primary" : "danger"}
        disabled={!tradingEnabled || submitting}
      >
        {submitting ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : null}
        {submitting
          ? "Submitting…"
          : tradingEnabled
            ? side === "BUY"
              ? "Open long"
              : "Open short"
            : "Trading disabled"}
      </Button>

      <p className="text-[0.625rem] leading-relaxed text-faint">
        Margin, fees, notional checks and liquidation price are computed by the backend. Position
        and margin modes remain an open decision, so no mode is sent.
      </p>
    </form>
  );
}
