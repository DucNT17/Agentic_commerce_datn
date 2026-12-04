"use client";

import {
  BotIcon,
  CheckCircle2Icon,
  ChevronDownIcon,
  ChevronRightIcon,
  Loader2Icon,
  WrenchIcon,
} from "lucide-react";
import { useEffect, useState } from "react";
import type { AgentActivityStep } from "@/lib/types";

export function AgentActivityTimeline({
  steps,
  isRunning,
  fallbackLabel,
}: {
  steps: AgentActivityStep[];
  isRunning: boolean;
  fallbackLabel?: string;
}) {
  const [expanded, setExpanded] = useState(true);

  useEffect(() => {
    if (isRunning) {
      setExpanded(true);
    }
  }, [isRunning]);

  if (!steps.length && !isRunning) {
    return null;
  }

  const activeStep = [...steps]
    .reverse()
    .find((step) => step.status === "running");
  const toolCount = steps.filter((step) => step.kind === "tool").length;
  const doneCount = steps.filter((step) => step.status === "done").length;

  const headerTitle = isRunning
    ? activeStep
      ? activeStep.tool
        ? `${activeStep.label} (${activeStep.tool})`
        : activeStep.label
      : fallbackLabel || "Đang phân tích yêu cầu..."
    : `Quá trình xử lý Multi-Agent (${doneCount || steps.length} bước${toolCount ? ` • ${toolCount} công cụ` : ""})`;

  return (
    <div
      className="w-full rounded-xl border bg-muted/35 text-sm shadow-2xs"
      data-testid="agent-activity-timeline"
    >
      <button
        className="flex w-full items-center justify-between gap-2 px-3 py-2.5 text-left transition-colors hover:bg-muted/60"
        onClick={() => setExpanded((prev) => !prev)}
        type="button"
      >
        <div className="flex min-w-0 items-center gap-2">
          {isRunning ? (
            <Loader2Icon className="size-4 shrink-0 animate-spin text-primary" />
          ) : (
            <CheckCircle2Icon className="size-4 shrink-0 text-emerald-500" />
          )}
          <span className="truncate font-medium text-xs md:text-sm">
            {headerTitle}
          </span>
        </div>

        <span className="shrink-0 text-muted-foreground">
          {expanded ? (
            <ChevronDownIcon className="size-4" />
          ) : (
            <ChevronRightIcon className="size-4" />
          )}
        </span>
      </button>

      {expanded && steps.length > 0 && (
        <div className="border-t px-3 py-2.5">
          <ol className="space-y-2">
            {steps.map((step) => {
              const isStepRunning = step.status === "running";
              const isTool = step.kind === "tool";

              return (
                <li
                  className="flex items-start gap-2.5 text-xs"
                  key={step.id}
                >
                  <div className="mt-0.5 shrink-0">
                    {isStepRunning ? (
                      <Loader2Icon className="size-3.5 animate-spin text-primary" />
                    ) : (
                      <CheckCircle2Icon className="size-3.5 text-emerald-500" />
                    )}
                  </div>

                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span
                        className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-medium text-[10px] ${
                          isTool
                            ? "bg-amber-500/15 text-amber-700 dark:text-amber-300"
                            : "bg-primary/10 text-primary"
                        }`}
                      >
                        {isTool ? (
                          <WrenchIcon className="size-2.5" />
                        ) : (
                          <BotIcon className="size-2.5" />
                        )}
                        {isTool ? "Tool" : "Agent"}
                      </span>

                      <span
                        className={
                          isStepRunning
                            ? "font-medium text-foreground"
                            : "text-foreground/90"
                        }
                      >
                        {step.label}
                      </span>

                      {step.tool && (
                        <code className="rounded bg-muted px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
                          {step.tool}
                        </code>
                      )}
                    </div>

                    {step.detail && (
                      <p className="mt-0.5 text-[11px] text-muted-foreground">
                        {step.detail}
                      </p>
                    )}
                  </div>
                </li>
              );
            })}
          </ol>
        </div>
      )}
    </div>
  );
}
