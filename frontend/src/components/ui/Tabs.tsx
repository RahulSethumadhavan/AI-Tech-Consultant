"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

export interface TabItem {
  id: string;
  label: string;
  count?: number;
}

export interface TabsProps {
  tabs: TabItem[];
  value: string;
  onChange: (id: string) => void;
  className?: string;
}

export function Tabs({ tabs, value, onChange, className }: TabsProps) {
  return (
    <div className={cn("inline-flex items-center gap-1 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-1", className)}>
      {tabs.map((tab) => {
        const active = tab.id === value;
        return (
          <button
            key={tab.id}
            type="button"
            onClick={() => onChange(tab.id)}
            className={cn(
              "inline-flex items-center gap-1.5 rounded px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer",
              active
                ? "bg-[#FFFFFF] text-[#0F172A] shadow-xs border border-[#E2E8F0]"
                : "text-[#64748B] hover:text-[#0F172A] border border-transparent"
            )}
          >
            <span>{tab.label}</span>
            {typeof tab.count === "number" && (
              <span
                className={cn(
                  "rounded px-1.5 py-0.2 text-[11px] font-mono tabular-nums",
                  active ? "bg-[#EFF6FF] text-[#2563EB]" : "bg-[#E2E8F0]/70 text-[#64748B]"
                )}
              >
                {tab.count}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
