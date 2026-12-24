import { ExternalLink } from "lucide-react";
import type { ReactNode } from "react";

/** One label and value of a description list with two columns. */
export function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="contents">
      <dt className="text-foreground-subtle">{label}</dt>
      <dd className="min-w-0 break-words text-foreground">{children}</dd>
    </div>
  );
}

/** A link to another site, opened in a new tab. Pass only URLs checked by safeExternalUrl. */
export function ExternalAnchor({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer noopener"
      className="inline-flex items-center gap-1 text-accent underline-offset-2 hover:underline focus-visible:focus-ring"
    >
      {children}
      <ExternalLink aria-hidden="true" className="size-3 shrink-0" />
      <span className="sr-only">(opens in a new tab)</span>
    </a>
  );
}
