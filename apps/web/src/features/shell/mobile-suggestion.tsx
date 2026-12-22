import { Smartphone, X } from "lucide-react";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { createLocalStore, useLocalStore } from "@/lib/local-store";

const store = createLocalStore("worldnexus.mobile-hint-dismissed.v1", (raw) => raw === "true");

/**
 * A one-line pointer to the mobile companion, shown in the desktop shell on
 * phone-width screens only (CSS, so nothing measures the window). Dismissible.
 */
export function MobileSuggestion() {
  const dismissed = useLocalStore(store);
  if (dismissed) return null;
  return (
    <div className="flex shrink-0 items-center gap-2 border-b border-border-subtle bg-accent-subtle px-3 py-1 text-sm text-accent-subtle-foreground md:hidden">
      <Smartphone aria-hidden="true" className="size-4 shrink-0" />
      <Link
        to="/m"
        className="min-h-11 flex-1 content-center font-medium underline-offset-2 hover:underline focus-visible:focus-ring"
      >
        Open the mobile view, built for phones
      </Link>
      <Button
        variant="ghost"
        size="icon"
        className="size-11"
        aria-label="Dismiss mobile view suggestion"
        onClick={() => {
          store.set(() => true);
        }}
      >
        <X aria-hidden="true" />
      </Button>
    </div>
  );
}
