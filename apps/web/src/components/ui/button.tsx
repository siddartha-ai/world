import { cva, type VariantProps } from "class-variance-authority";
import { Slot } from "radix-ui";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";
import { Spinner } from "./spinner";

const buttonVariants = cva(
  [
    "relative inline-flex shrink-0 items-center justify-center gap-1.5 whitespace-nowrap select-none",
    "rounded-md border font-medium transition-colors duration-100",
    "focus-visible:focus-ring",
    "disabled:pointer-events-none disabled:opacity-50 aria-disabled:pointer-events-none aria-disabled:opacity-50",
    "[&_svg]:pointer-events-none [&_svg]:shrink-0",
  ],
  {
    variants: {
      variant: {
        primary:
          "border-transparent bg-accent-solid text-accent-solid-foreground hover:bg-accent-solid-hover",
        secondary:
          "border-border bg-surface-3 text-foreground hover:border-border-strong hover:bg-surface-2",
        outline:
          "border-border bg-transparent text-foreground hover:border-border-strong hover:bg-surface-3",
        ghost:
          "border-transparent bg-transparent text-foreground-muted hover:bg-surface-3 hover:text-foreground",
        danger:
          "border-transparent bg-danger-solid text-danger-solid-foreground hover:bg-danger-solid-hover",
        link: "h-auto border-transparent px-0 text-accent underline-offset-2 hover:underline",
      },
      size: {
        xs: "h-6 px-2 text-xs [&_svg]:size-3",
        sm: "h-7 px-2.5 text-sm [&_svg]:size-3.5",
        md: "h-8 px-3 text-sm [&_svg]:size-4",
        lg: "h-9 px-4 text-base [&_svg]:size-4",
        "icon-xs": "size-6 [&_svg]:size-3",
        "icon-sm": "size-7 [&_svg]:size-3.5",
        icon: "size-8 [&_svg]:size-4",
      },
    },
    defaultVariants: { variant: "secondary", size: "md" },
  },
);

export interface ButtonProps extends ComponentProps<"button">, VariantProps<typeof buttonVariants> {
  /** Render the child element (a link, for example) with button styling. */
  asChild?: boolean;
  /** Shows a spinner, sets aria-busy and blocks clicks while keeping the label. */
  loading?: boolean;
}

/**
 * The command element. Icon-only sizes need an `aria-label`. Defaults to
 * `type="button"` so a button inside a form never submits by accident.
 */
export function Button({
  className,
  variant,
  size,
  asChild = false,
  loading = false,
  disabled,
  children,
  type,
  ...props
}: ButtonProps) {
  const classes = cn(buttonVariants({ variant, size }), className);
  if (asChild) {
    return (
      <Slot.Root className={classes} {...props}>
        {children}
      </Slot.Root>
    );
  }
  return (
    <button
      type={type ?? "button"}
      className={classes}
      disabled={disabled === true || loading}
      aria-busy={loading || undefined}
      {...props}
    >
      {loading ? <Spinner size={14} /> : null}
      {children}
    </button>
  );
}
