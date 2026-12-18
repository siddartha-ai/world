import { cva, type VariantProps } from "class-variance-authority";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  [
    "inline-flex max-w-full shrink-0 items-center gap-1 whitespace-nowrap rounded-sm border font-medium",
    "[&_svg]:size-3 [&_svg]:shrink-0",
  ],
  {
    variants: {
      tone: {
        neutral: "border-border bg-surface-3 text-foreground-muted",
        accent: "border-transparent bg-accent-subtle text-accent-subtle-foreground",
        success: "border-transparent bg-success-subtle text-success",
        warning: "border-transparent bg-warning-subtle text-warning",
        danger: "border-transparent bg-danger-subtle text-danger",
        info: "border-transparent bg-info-subtle text-info",
        outline: "border-border bg-transparent text-foreground-muted",
      },
      size: {
        sm: "h-4 px-1 text-2xs",
        md: "h-5 px-1.5 text-xs",
      },
    },
    defaultVariants: { tone: "neutral", size: "md" },
  },
);

export interface BadgeProps extends ComponentProps<"span">, VariantProps<typeof badgeVariants> {}

/**
 * A short, non-interactive label: a status, a category, a count. The text
 * carries the meaning; color only reinforces it.
 */
export function Badge({ className, tone, size, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ tone, size }), className)} {...props} />;
}
