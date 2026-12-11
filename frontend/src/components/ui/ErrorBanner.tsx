import * as React from "react";
import { AlertCircle, Info, AlertTriangle } from "lucide-react";
import { cn } from "@/lib/utils";

export type ErrorBannerVariant = "error" | "warning" | "info";

export interface ErrorBannerProps {
  title: string;
  description?: string;
  variant?: ErrorBannerVariant;
  action?: React.ReactNode;
  className?: string;
}

const styles: Record<ErrorBannerVariant, { wrap: string; icon: React.ReactNode }> = {
  error: {
    wrap: "border-[#FECACA] bg-[#FEF2F2] text-[#991B1B]",
    icon: <AlertCircle className="h-4 w-4 text-[#DC2626] shrink-0" strokeWidth={1.5} />,
  },
  warning: {
    wrap: "border-[#FDE68A] bg-[#FFFBEB] text-[#92400E]",
    icon: <AlertTriangle className="h-4 w-4 text-[#D97706] shrink-0" strokeWidth={1.5} />,
  },
  info: {
    wrap: "border-[#BFDBFE] bg-[#EFF6FF] text-[#1E40AF]",
    icon: <Info className="h-4 w-4 text-[#2563EB] shrink-0" strokeWidth={1.5} />,
  },
};

export function ErrorBanner({
  title,
  description,
  variant = "error",
  action,
  className,
}: ErrorBannerProps) {
  const cfg = styles[variant];
  return (
    <div
      role="alert"
      className={cn(
        "flex items-center justify-between gap-3 rounded-lg border px-3.5 py-2.5 text-xs",
        cfg.wrap,
        className
      )}
    >
      <div className="flex items-start gap-2.5 min-w-0">
        <div className="mt-0.5">{cfg.icon}</div>
        <div className="min-w-0">
          <p className="font-medium">{title}</p>
          {description && <p className="mt-0.5 opacity-90 leading-relaxed">{description}</p>}
        </div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}
