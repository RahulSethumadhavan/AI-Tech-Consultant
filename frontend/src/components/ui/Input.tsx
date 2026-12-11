import * as React from "react";
import { cn } from "@/lib/utils";

export interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
  hint?: string;
}

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ className, label, error, hint, id, ...props }, ref) => {
    const generatedId = React.useId();
    const inputId = id ?? generatedId;

    return (
      <div className="w-full space-y-1">
        {label && (
          <label htmlFor={inputId} className="block text-xs font-medium text-[#0F172A]">
            {label}
          </label>
        )}
        <input
          ref={ref}
          id={inputId}
          className={cn(
            "flex h-9 w-full rounded-md border bg-[#FFFFFF] px-3 py-1.5 text-sm text-[#0F172A] placeholder:text-[#64748B]",
            "border-[#E2E8F0] focus:outline-none focus:border-[#2563EB] focus:ring-2 focus:ring-[#2563EB]/15",
            "disabled:cursor-not-allowed disabled:bg-[#F8FAFC] disabled:text-[#64748B]",
            error && "border-[#DC2626] focus:border-[#DC2626] focus:ring-[#DC2626]/15",
            className
          )}
          {...props}
        />
        {error && <p className="text-xs text-[#DC2626]">{error}</p>}
        {!error && hint && <p className="text-xs text-[#64748B]">{hint}</p>}
      </div>
    );
  }
);

Input.displayName = "Input";
