import { EmptyState } from "@/components/ui/states";
import { TooltipProvider } from "@/components/ui/tooltip";

export function App() {
  return (
    <TooltipProvider>
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-overlay focus:px-3 focus:py-2 focus:text-sm focus:text-foreground focus:focus-ring"
      >
        Skip to main content
      </a>
      <div className="flex min-h-dvh flex-col">
        <header className="flex h-11 shrink-0 items-center gap-3 border-b border-border-subtle bg-surface-1 px-4">
          <h1 className="type-label text-foreground">WorldNexus</h1>
        </header>
        <main
          id="main"
          tabIndex={-1}
          className="flex flex-1 items-center justify-center p-4 focus:outline-none"
        >
          <EmptyState
            kind="unavailable"
            title="No data is shown yet"
            description="The development environment is running. Data views arrive in later roadmap phases."
          />
        </main>
      </div>
    </TooltipProvider>
  );
}
