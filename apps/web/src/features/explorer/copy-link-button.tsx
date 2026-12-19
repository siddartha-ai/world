import { Check, Link2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";

/** Copies `url` to the clipboard and says so for a moment (and to screen readers). */
export function CopyLinkButton({ url }: { url: string }) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  useEffect(() => {
    if (state === "idle") return;
    const timer = window.setTimeout(() => {
      setState("idle");
    }, 2000);
    return () => {
      window.clearTimeout(timer);
    };
  }, [state]);
  return (
    <>
      <Button
        size="sm"
        variant="outline"
        onClick={() => {
          void navigator.clipboard.writeText(url).then(
            () => {
              setState("copied");
            },
            () => {
              setState("failed");
            },
          );
        }}
      >
        {state === "copied" ? <Check aria-hidden="true" /> : <Link2 aria-hidden="true" />}
        {state === "copied" ? "Link copied" : "Copy link"}
      </Button>
      <span role="status" className="sr-only">
        {state === "copied"
          ? "Link copied to the clipboard"
          : state === "failed"
            ? "Could not copy the link"
            : ""}
      </span>
      {state === "failed" ? (
        <span className="type-small text-danger">Copy failed; use the address bar.</span>
      ) : null}
    </>
  );
}
