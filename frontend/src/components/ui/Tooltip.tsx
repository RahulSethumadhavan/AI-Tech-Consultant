"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

export interface TooltipProps {
  content: string;
  children: React.ReactNode;
  side?: "top" | "bottom" | "right";
  className?: string;
}

export function Tooltip({ content, children, side = "top", className }: TooltipProps) {
  const positionClass =
    side === "bottom"
      ? "top-full left-1/2 -translate-x-1/2 mt-1.5"
      : side === "right"
        ? "left-full top-1/2 -translate-y-1/2 ml-2"
        : "bottom-full left-1/2 -translate-x-1/2 mb-1.5";

  return (
    <span className={cn("relative inline-flex group", className)}>
      {children}
      <span
        role="tooltip"
        className={cn(
          "pointer-events-none absolute z-50 whitespace-nowrap rounded bg-[#0F172A] px-2 py-1 text-[11px] font-medium text-white",
          "opacity-0 transition-opacity duration-150 group-hover:opacity-100 shadow-sm",
          positionClass
        )}
      >
        {content}
      </span>
    </span>
  );
}
