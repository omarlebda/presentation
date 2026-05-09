import { cn } from "@/lib/cn";
import { ButtonHTMLAttributes, forwardRef } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
}

const styles: Record<Variant, string> = {
  primary:
    "bg-fg text-bg hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed",
  secondary:
    "border bg-transparent hover:bg-fg/5 disabled:opacity-50 disabled:cursor-not-allowed",
  ghost: "bg-transparent hover:bg-fg/5",
  danger: "bg-red-600 text-white hover:bg-red-700",
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = "primary", ...props }, ref) => (
    <button
      ref={ref}
      className={cn(
        "inline-flex h-9 items-center justify-center gap-2 rounded-md px-4 text-sm font-medium transition",
        styles[variant],
        className
      )}
      {...props}
    />
  )
);
Button.displayName = "Button";
