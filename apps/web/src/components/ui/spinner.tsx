import type { SVGProps } from "react";
import { cn } from "@/lib/utils";

interface SpinnerProps extends Omit<SVGProps<SVGSVGElement>, "children"> {
  /** Pixel size of the square icon. */
  size?: number;
}

/**
 * A decorative progress ring. It is hidden from assistive technology: pair it
 * with visible or visually hidden text inside a `role="status"` region
 * (LoadingState does this).
 */
export function Spinner({ size = 16, className, ...props }: SpinnerProps) {
  return (
    <svg
      aria-hidden="true"
      focusable="false"
      viewBox="0 0 16 16"
      width={size}
      height={size}
      fill="none"
      className={cn("shrink-0 animate-spin motion-reduce:animate-none", className)}
      {...props}
    >
      <circle cx="8" cy="8" r="6.5" stroke="currentColor" strokeOpacity="0.25" strokeWidth="1.5" />
      <path
        d="M14.5 8A6.5 6.5 0 0 0 8 1.5"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}
