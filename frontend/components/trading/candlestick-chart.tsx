"use client";

import { BarChart3 } from "lucide-react";
import { useMemo } from "react";

import type { DemoCandle } from "@/types/contract";
import { formatDecimal } from "@/lib/utils";
import { EmptyState } from "@/components/ui/empty-state";

const WIDTH = 960;
const HEIGHT = 400;
const PAD_TOP = 16;
const PAD_BOTTOM = 22;
const PAD_RIGHT = 72;
const PAD_LEFT = 8;
const VOLUME_HEIGHT = 52;
const COLORS = {
  up: "#2ee6a6",
  down: "#ff5c6c",
  grid: "#1b212b",
  text: "#5d6778",
  volumeUp: "#12c98d33",
  volumeDown: "#ff5c6c33",
};

const TIME_LABEL = new Intl.DateTimeFormat("en-GB", {
  timeZone: "UTC",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

/**
 * Candlestick chart.
 *
 * Geometry requires numeric screen coordinates, so prices are converted to `number` **only** to
 * compute pixels. No financial value is derived, summed, or displayed from that conversion; the
 * labels are formatted from the original decimal strings where possible.
 */
export function CandlestickChart({ candles, symbol }: { candles: DemoCandle[]; symbol: string }) {
  const model = useMemo(() => {
    if (candles.length === 0) return null;

    const highs: number[] = [];
    const lows: number[] = [];
    const volumes: number[] = [];
    for (const candle of candles) {
      highs.push(Number(candle.high));
      lows.push(Number(candle.low));
      volumes.push(Number(candle.volume));
    }

    const rawMax = Math.max(...highs);
    const rawMin = Math.min(...lows);
    const padding = (rawMax - rawMin) * 0.08 || rawMax * 0.01 || 1;
    const max = rawMax + padding;
    const min = rawMin - padding;
    const plotBottom = HEIGHT - PAD_BOTTOM - VOLUME_HEIGHT - 10;
    const plotHeight = plotBottom - PAD_TOP;
    const usableWidth = WIDTH - PAD_LEFT - PAD_RIGHT;
    const step = usableWidth / candles.length;
    const bodyWidth = Math.max(1.5, step * 0.58);
    const maxVolume = Math.max(...volumes) || 1;

    const priceToY = (price: number) => PAD_TOP + ((max - price) / (max - min)) * plotHeight;

    const gridPrices = Array.from({ length: 5 }, (_, index) => min + ((max - min) * index) / 4);

    const bars = candles.map((candle, index) => {
      const open = Number(candle.open);
      const close = Number(candle.close);
      const high = Number(candle.high);
      const low = Number(candle.low);
      const volume = Number(candle.volume);
      const x = PAD_LEFT + index * step + step / 2;
      const rising = close >= open;
      const bodyTop = priceToY(Math.max(open, close));
      const bodyHeight = Math.max(1, Math.abs(priceToY(Math.min(open, close)) - bodyTop));
      return {
        key: `${candle.time}-${index}`,
        x,
        high,
        low,
        open,
        close,
        rising,
        bodyTop,
        bodyHeight,
        volumeHeight: Math.max(1, (volume / maxVolume) * VOLUME_HEIGHT),
        label: TIME_LABEL.format(new Date(candle.time)),
        closeLabel: formatDecimal(candle.close, { maxFractionDigits: 2, minFractionDigits: 2 }),
      };
    });

    const last = bars[bars.length - 1];

    return {
      step,
      bodyWidth,
      priceToY,
      gridPrices,
      bars,
      lastY: last ? last.close : 0,
      lastClose: last?.close ?? 0,
      lastLabel: last?.label ?? "",
      firstLabel: bars[0]?.label ?? "",
      midLabel: bars[Math.floor(bars.length / 2)]?.label ?? "",
      plotBottom,
    };
  }, [candles]);

  if (!model) {
    return (
      <EmptyState
        icon={<BarChart3 className="h-6 w-6" aria-hidden />}
        title="No chart data"
        description="Candle data is not part of the documented API contract yet, so no chart can be drawn against the real backend."
      />
    );
  }

  return (
    <svg
      viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      className="h-[320px] w-full sm:h-[380px]"
      role="img"
      aria-label={`Demo candlestick chart for ${symbol}`}
      preserveAspectRatio="none"
    >
      <title>{`Demo candlestick chart for ${symbol}`}</title>

      {model.gridPrices.map((price) => {
        const y = model.priceToY(price);
        return (
          <g key={price}>
            <line
              x1={PAD_LEFT}
              x2={WIDTH - PAD_RIGHT}
              y1={y}
              y2={y}
              stroke={COLORS.grid}
              strokeDasharray="2 4"
              strokeWidth="1"
            />
            <text
              x={WIDTH - PAD_RIGHT + 8}
              y={y + 3}
              fill={COLORS.text}
              fontSize="10"
              fontFamily="ui-monospace, monospace"
            >
              {formatDecimal(price.toFixed(2), { maxFractionDigits: 2, minFractionDigits: 2 })}
            </text>
          </g>
        );
      })}

      {model.bars.map((bar) => (
        <g key={bar.key}>
          <line
            x1={bar.x}
            x2={bar.x}
            y1={model.priceToY(bar.high)}
            y2={model.priceToY(bar.low)}
            stroke={bar.rising ? COLORS.up : COLORS.down}
            strokeWidth="1"
          />
          <rect
            x={bar.x - model.bodyWidth / 2}
            y={bar.bodyTop}
            width={model.bodyWidth}
            height={bar.bodyHeight}
            fill={bar.rising ? COLORS.up : COLORS.down}
            rx="0.5"
          />
          <rect
            x={bar.x - model.bodyWidth / 2}
            y={HEIGHT - PAD_BOTTOM - bar.volumeHeight}
            width={model.bodyWidth}
            height={bar.volumeHeight}
            fill={bar.rising ? COLORS.volumeUp : COLORS.volumeDown}
          />
        </g>
      ))}

      <line
        x1={PAD_LEFT}
        x2={WIDTH - PAD_RIGHT}
        y1={model.priceToY(model.lastClose)}
        y2={model.priceToY(model.lastClose)}
        stroke={COLORS.up}
        strokeDasharray="4 4"
        strokeWidth="1"
        opacity="0.7"
      />
      <rect
        x={WIDTH - PAD_RIGHT + 2}
        y={model.priceToY(model.lastClose) - 8}
        width={PAD_RIGHT - 6}
        height="16"
        fill={COLORS.up}
        rx="2"
      />
      <text
        x={WIDTH - PAD_RIGHT + 6}
        y={model.priceToY(model.lastClose) + 3}
        fill="#04130e"
        fontSize="10"
        fontFamily="ui-monospace, monospace"
      >
        {model.bars[model.bars.length - 1]?.closeLabel ?? ""}
      </text>

      <text x={PAD_LEFT} y={HEIGHT - 4} fill={COLORS.text} fontSize="10">
        {model.firstLabel}
      </text>
      <text x={WIDTH / 2} y={HEIGHT - 4} fill={COLORS.text} fontSize="10" textAnchor="middle">
        {model.midLabel}
      </text>
      <text x={WIDTH - PAD_RIGHT} y={HEIGHT - 4} fill={COLORS.text} fontSize="10" textAnchor="end">
        {model.lastLabel} UTC
      </text>
    </svg>
  );
}
