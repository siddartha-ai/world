import { cva, type VariantProps } from "class-variance-authority";
import { X } from "lucide-react";
import { Dialog as DialogPrimitive } from "radix-ui";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";
import { Button } from "./button";

/*
 * A panel that slides in from a screen edge, for detail views and filters
 * that keep the page context visible. Built on the same accessible dialog
 * primitive as Dialog: focus trap, Escape to close, focus restored on close.
 * Below the `sm` breakpoint side drawers take the full width.
 */

export const Drawer = DialogPrimitive.Root;
export const DrawerTrigger = DialogPrimitive.Trigger;
export const DrawerClose = DialogPrimitive.Close;

const drawerContentVariants = cva(
  [
    "fixed z-50 flex flex-col border-border bg-overlay text-foreground shadow-overlay",
    "focus-visible:outline-none",
  ],
  {
    variants: {
      side: {
        right: [
          "inset-y-0 right-0 h-dvh w-full border-l",
          "data-[state=open]:animate-slide-in-right data-[state=closed]:animate-slide-out-right",
        ],
        left: [
          "inset-y-0 left-0 h-dvh w-full border-r",
          "data-[state=open]:animate-slide-in-left data-[state=closed]:animate-slide-out-left",
        ],
        bottom: [
          "inset-x-0 bottom-0 max-h-[85dvh] w-full rounded-t-lg border-t",
          "data-[state=open]:animate-slide-in-bottom data-[state=closed]:animate-slide-out-bottom",
        ],
      },
      size: {
        sm: "",
        md: "",
        lg: "",
      },
    },
    compoundVariants: [
      { side: ["left", "right"], size: "sm", className: "sm:max-w-sm" },
      { side: ["left", "right"], size: "md", className: "sm:max-w-md" },
      { side: ["left", "right"], size: "lg", className: "sm:max-w-2xl" },
    ],
    defaultVariants: { side: "right", size: "md" },
  },
);

export interface DrawerContentProps
  extends
    ComponentProps<typeof DialogPrimitive.Content>,
    VariantProps<typeof drawerContentVariants> {
  showClose?: boolean;
  /** Darkens the page behind. Turn off where the page shows what the drawer is about. */
  dim?: boolean;
}

export function DrawerContent({
  className,
  side,
  size,
  showClose = true,
  dim = true,
  children,
  ...props
}: DrawerContentProps) {
  return (
    <DialogPrimitive.Portal>
      <DialogPrimitive.Overlay
        className={cn(
          "fixed inset-0 z-40 data-[state=closed]:animate-fade-out data-[state=open]:animate-fade-in",
          dim && "bg-scrim",
        )}
      />
      <DialogPrimitive.Content
        className={cn(drawerContentVariants({ side, size }), className)}
        {...props}
      >
        {children}
        {showClose ? (
          <DialogPrimitive.Close asChild>
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label="Close"
              className="absolute top-2 right-2"
            >
              <X aria-hidden="true" />
            </Button>
          </DialogPrimitive.Close>
        ) : null}
      </DialogPrimitive.Content>
    </DialogPrimitive.Portal>
  );
}

export function DrawerHeader({ className, ...props }: ComponentProps<"div">) {
  return (
    <div
      className={cn("flex flex-col gap-1 border-b border-border-subtle py-3 pr-12 pl-4", className)}
      {...props}
    />
  );
}

export function DrawerTitle({ className, ...props }: ComponentProps<typeof DialogPrimitive.Title>) {
  return <DialogPrimitive.Title className={cn("type-heading", className)} {...props} />;
}

export function DrawerDescription({
  className,
  ...props
}: ComponentProps<typeof DialogPrimitive.Description>) {
  return (
    <DialogPrimitive.Description
      className={cn("type-small text-foreground-muted", className)}
      {...props}
    />
  );
}

export function DrawerBody({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("min-h-0 flex-1 overflow-y-auto px-4 py-3", className)} {...props} />;
}

export function DrawerFooter({ className, ...props }: ComponentProps<"div">) {
  return (
    <div
      className={cn(
        "flex items-center justify-end gap-2 border-t border-border-subtle px-4 py-3",
        className,
      )}
      {...props}
    />
  );
}
