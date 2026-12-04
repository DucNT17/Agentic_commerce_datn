"use client";

import {
  BookmarkCheckIcon,
  BookmarkIcon,
  ExternalLinkIcon,
  ShieldCheckIcon,
  ShoppingBagIcon,
  SlidersHorizontalIcon,
} from "lucide-react";
import { useState } from "react";
import type { CommerceProductCard, CommerceResultsPayload } from "@/lib/types";
import { toast } from "./toast";

const CRITERIA_LABELS: Record<string, string> = {
  performance: "Hiệu năng",
  camera: "Camera",
  battery: "Pin",
  display: "Màn hình",
  ram: "RAM",
  storage: "Lưu trữ",
  ram_storage: "RAM/ROM",
  value: "Giá trị",
  build: "Thiết kế",
  portability: "Di động",
};

const SOURCE_BADGES: Record<string, string> = {
  tiki: "bg-sky-500/10 text-sky-600 dark:text-sky-400",
  lazada: "bg-indigo-500/10 text-indigo-600 dark:text-indigo-400",
  ebay: "bg-amber-500/10 text-amber-700 dark:text-amber-400",
};

function formatVnd(amount: number): string {
  if (!amount || amount <= 0) {
    return "Liên hệ";
  }
  return `${new Intl.NumberFormat("vi-VN").format(Math.round(amount))}đ`;
}

export function CommerceResults({ data }: { data: CommerceResultsPayload }) {
  const [savedUrls, setSavedUrls] = useState<Record<string, boolean>>({});
  const [savingUrl, setSavingUrl] = useState<string | null>(null);
  const [expandedScores, setExpandedScores] = useState<Record<number, boolean>>(
    { 1: true, 2: true, 3: true }
  );

  if (!data.products.length) {
    return null;
  }

  const handleSaveWatchlist = async (product: CommerceProductCard) => {
    if (savedUrls[product.url] || savingUrl === product.url) {
      return;
    }
    setSavingUrl(product.url);
    try {
      const response = await fetch("/api/watchlist", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          product_name: product.name,
          product_url: product.url,
          image_url: product.imageUrl ?? null,
          source: product.source,
          current_price: product.priceVnd,
        }),
      });
      if (!response.ok) {
        throw new Error("Không thể lưu sản phẩm");
      }
      setSavedUrls((prev) => ({ ...prev, [product.url]: true }));
      toast({
        type: "success",
        description: `Đã thêm "${product.name.slice(0, 45)}" vào danh sách theo dõi giá.`,
      });
    } catch {
      toast({
        type: "error",
        description: "Không thể lưu vào danh sách theo dõi. Vui lòng thử lại.",
      });
    } finally {
      setSavingUrl(null);
    }
  };

  return (
    <section
      aria-label="Thẻ sản phẩm và điểm đánh giá"
      className="mt-2 rounded-xl border bg-card/60 p-3 shadow-xs md:p-4"
    >
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 font-semibold text-sm">
            <ShoppingBagIcon className="size-4 text-primary" />
            Sản phẩm nổi bật ({data.products.length})
          </span>
          <span className="inline-flex items-center gap-1 rounded-full bg-primary/10 px-2.5 py-0.5 font-medium text-primary text-xs">
            <SlidersHorizontalIcon className="size-3" />
            {data.profileLabel}
          </span>
        </div>

        {typeof data.groundingScore === "number" && (
          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/10 px-2.5 py-0.5 font-medium text-emerald-700 text-xs dark:text-emerald-400">
            <ShieldCheckIcon className="size-3.5" />
            Độ xác thực dữ liệu: {Math.round(data.groundingScore * 100)}%
          </span>
        )}
      </div>

      {data.relaxationNotes.length > 0 && (
        <div className="mb-3 rounded-lg bg-muted/60 px-3 py-2 text-muted-foreground text-xs">
          {data.relaxationNotes.join(" • ")}
        </div>
      )}

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {data.products.map((product) => {
          const criteriaEntries = Object.entries(product.criteriaScores || {});
          const isSaved = Boolean(savedUrls[product.url]);
          const isExpanded = Boolean(expandedScores[product.rank]);
          const sourceClass =
            SOURCE_BADGES[product.source.toLowerCase()] ||
            "bg-muted text-muted-foreground";

          return (
            <div
              className="flex flex-col justify-between gap-3 rounded-lg border bg-background p-3 transition-shadow hover:shadow-sm"
              key={`${product.source}-${product.url}-${product.rank}`}
            >
              <div className="flex gap-3">
                <div className="relative flex size-16 shrink-0 items-center justify-center overflow-hidden rounded-md border bg-muted/40">
                  {product.imageUrl ? (
                    // biome-ignore lint/performance/noImgElement: external marketplace thumbnails have arbitrary domains
                    <img
                      alt={product.name}
                      className="size-full object-contain p-1"
                      loading="lazy"
                      src={product.imageUrl}
                    />
                  ) : (
                    <ShoppingBagIcon className="size-6 text-muted-foreground/60" />
                  )}
                  <span className="absolute top-0.5 left-0.5 rounded bg-foreground/85 px-1.5 py-0.5 font-bold text-[10px] text-background">
                    #{product.rank}
                  </span>
                </div>

                <div className="min-w-0 flex-1">
                  <div className="mb-1 flex items-center gap-1.5">
                    <span
                      className={`rounded px-1.5 py-0.5 font-medium text-[10px] uppercase ${sourceClass}`}
                    >
                      {product.source}
                    </span>
                    {product.brand && (
                      <span className="truncate text-muted-foreground text-xs">
                        {product.brand}
                      </span>
                    )}
                    {typeof product.weightedTotal === "number" && (
                      <span className="ml-auto shrink-0 rounded-md bg-primary px-1.5 py-0.5 font-semibold text-primary-foreground text-xs">
                        {product.weightedTotal.toFixed(1)}/10
                      </span>
                    )}
                  </div>

                  <a
                    className="line-clamp-2 font-medium text-sm leading-snug hover:text-primary hover:underline"
                    href={product.url}
                    rel="noopener noreferrer"
                    target="_blank"
                  >
                    {product.name}
                  </a>

                  <div className="mt-1 font-semibold text-primary text-sm">
                    {formatVnd(product.priceVnd)}
                  </div>
                </div>
              </div>

              {criteriaEntries.length > 0 && (
                <div>
                  <button
                    className="mb-1.5 text-muted-foreground text-xs hover:text-foreground"
                    onClick={() =>
                      setExpandedScores((prev) => ({
                        ...prev,
                        [product.rank]: !prev[product.rank],
                      }))
                    }
                    type="button"
                  >
                    {isExpanded
                      ? "Ẩn chi tiết điểm tiêu chí"
                      : "Xem chi tiết điểm tiêu chí"}
                  </button>

                  {isExpanded && (
                    <div className="space-y-1.5">
                      {criteriaEntries.map(([key, score]) => {
                        const pct = Math.min(100, Math.max(0, score * 10));
                        return (
                          <div
                            className="grid grid-cols-[76px_1fr_34px] items-center gap-2 text-xs"
                            key={key}
                          >
                            <span className="truncate text-muted-foreground">
                              {CRITERIA_LABELS[key] || key}
                            </span>
                            <div className="h-1.5 overflow-hidden rounded-full bg-muted">
                              <div
                                className="h-full rounded-full bg-primary transition-all"
                                style={{ width: `${pct}%` }}
                              />
                            </div>
                            <span className="text-right font-medium tabular-nums">
                              {score.toFixed(1)}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}

              <div className="flex items-center justify-between gap-2 border-t pt-2">
                <a
                  className="inline-flex items-center gap-1 font-medium text-primary text-xs hover:underline"
                  href={product.url}
                  rel="noopener noreferrer"
                  target="_blank"
                >
                  Xem sản phẩm
                  <ExternalLinkIcon className="size-3" />
                </a>

                <button
                  className="inline-flex items-center gap-1 rounded-md border px-2 py-1 text-xs transition-colors hover:bg-muted disabled:opacity-50"
                  disabled={isSaved || savingUrl === product.url}
                  onClick={() => handleSaveWatchlist(product)}
                  type="button"
                >
                  {isSaved ? (
                    <>
                      <BookmarkCheckIcon className="size-3.5 text-emerald-600" />
                      Đã theo dõi
                    </>
                  ) : (
                    <>
                      <BookmarkIcon className="size-3.5" />
                      Theo dõi giá
                    </>
                  )}
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
