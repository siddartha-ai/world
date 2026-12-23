import { Radio } from "lucide-react";
import { Card, CardContent, CardHeader, CardHeading, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { ProviderHealthBadge, useProviders } from "@/features/system-status";
import { formatRelative } from "@/lib/format";
import { safeExternalUrl } from "@/lib/url";
import { enableSetting } from "./config";

interface SourceStatusProps {
  slugs: readonly string[];
  notConnected?: string;
}

/** The providers behind a page: on or off, working or not, and how to turn one on. */
export function SourceStatus({ slugs, notConnected }: SourceStatusProps) {
  const providers = useProviders();
  const known = slugs.flatMap((slug) => providers.data?.find((p) => p.slug === slug) ?? []);
  return (
    <Card>
      <CardHeader>
        <CardHeading>
          <CardTitle className="flex items-center gap-1.5">
            <Radio aria-hidden="true" className="size-4 text-foreground-subtle" />
            Sources for this page
          </CardTitle>
        </CardHeading>
      </CardHeader>
      <CardContent className="p-0">
        {providers.isPending ? (
          <div className="p-3" aria-label="Loading sources">
            <Skeleton className="h-9 w-full" />
          </div>
        ) : providers.data === undefined ? (
          <p className="px-3 py-3 type-small text-foreground-muted">
            Source status is unavailable right now.
          </p>
        ) : known.length === 0 ? (
          <p className="px-3 py-3 type-small text-foreground-muted">
            None of this page&apos;s sources is installed on this server.
          </p>
        ) : (
          <ul className="divide-y divide-border-subtle">
            {known.map((provider) => {
              const href = safeExternalUrl(provider.homepage_url);
              return (
                <li key={provider.slug} className="flex flex-col gap-0.5 px-3 py-2">
                  <span className="flex items-center justify-between gap-2">
                    {href ? (
                      <a
                        href={href}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="truncate type-body text-foreground underline-offset-2 hover:underline focus-visible:focus-ring"
                      >
                        {provider.name}
                      </a>
                    ) : (
                      <span className="truncate type-body text-foreground">{provider.name}</span>
                    )}
                    {provider.enabled ? (
                      <ProviderHealthBadge status={provider.health.status} />
                    ) : (
                      <Badge tone="outline">Off</Badge>
                    )}
                  </span>
                  <span className="type-small break-words text-foreground-subtle">
                    {provider.enabled ? (
                      provider.health.last_success_at ? (
                        `Fetched ${formatRelative(provider.health.last_success_at)}`
                      ) : (
                        "Not fetched yet"
                      )
                    ) : (
                      <>
                        To turn it on, add <code>{enableSetting(provider.slug)}</code> to .env and
                        restart.
                      </>
                    )}
                  </span>
                </li>
              );
            })}
          </ul>
        )}
        {notConnected ? (
          <p className="border-t border-border-subtle px-3 py-2 type-small text-foreground-muted">
            {notConnected}
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}
