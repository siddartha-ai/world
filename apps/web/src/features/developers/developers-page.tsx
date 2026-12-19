import { Code, ExternalLink, RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardActions,
  CardContent,
  CardDescription,
  CardHeader,
  CardHeading,
  CardTitle,
} from "@/components/ui/card";
import { DataTable, type DataTableColumn } from "@/components/ui/data-table";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { PageContainer, PageHeader } from "@/features/shell";
import {
  ProviderHealthBadge,
  HEALTH_LABELS,
  useLiveness,
  useProviders,
  useReadiness,
  type ProviderStatus,
} from "@/features/system-status";
import { ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { safeExternalUrl } from "@/lib/url";

const API_LINKS = [
  {
    href: "/api/v1/docs",
    label: "Interactive reference",
    detail: "Swagger UI: try every endpoint",
  },
  { href: "/api/v1/redoc", label: "Reference", detail: "ReDoc: read the full contract" },
  {
    href: "/api/v1/openapi.json",
    label: "OpenAPI document",
    detail: "The machine-readable contract (OpenAPI 3.1)",
  },
] as const;

export function DevelopersPage() {
  return (
    <PageContainer>
      <PageHeader
        title="Developer Platform"
        icon={<Code aria-hidden="true" />}
        description="WorldNexus is API-first: everything this interface shows comes from the REST API under /api/v1, which you can call directly."
      />
      <div className="grid gap-4 lg:grid-cols-2">
        <ApiStatusCard />
        <ApiLinksCard />
      </div>
      <ProvidersCard />
    </PageContainer>
  );
}

function ApiStatusCard() {
  const liveness = useLiveness();
  const readiness = useReadiness();
  return (
    <Card aria-labelledby="api-status-title">
      <CardHeader>
        <CardHeading>
          <CardTitle id="api-status-title">API status</CardTitle>
          <CardDescription>Liveness and readiness, checked every minute</CardDescription>
        </CardHeading>
        <CardActions>
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label="Check API status now"
            onClick={() => {
              void liveness.refetch();
              void readiness.refetch();
            }}
          >
            <RefreshCw aria-hidden="true" />
          </Button>
        </CardActions>
      </CardHeader>
      <CardContent>
        {liveness.isPending || readiness.isPending ? (
          <div className="flex flex-col gap-2" aria-busy="true">
            <Skeleton className="h-5 w-40" />
            <Skeleton className="h-5 w-56" />
          </div>
        ) : liveness.isError ? (
          <ErrorState
            density="compact"
            title="The API is not reachable"
            description="Start the stack with make dev, then check again."
            reference={liveness.error instanceof ApiError ? liveness.error.requestId : undefined}
          />
        ) : (
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
            <dt className="text-foreground-subtle">Version</dt>
            <dd className="type-data text-foreground">{liveness.data.version}</dd>
            <dt className="text-foreground-subtle">Environment</dt>
            <dd className="text-foreground">{liveness.data.environment}</dd>
            <dt className="text-foreground-subtle">Readiness</dt>
            <dd>
              {readiness.isError ? (
                <Badge tone="danger">Unknown</Badge>
              ) : (
                <Badge tone={readiness.data.status === "ok" ? "success" : "danger"}>
                  {readiness.data.status === "ok" ? "Ready" : "Not ready"}
                </Badge>
              )}
            </dd>
            {readiness.data
              ? Object.entries(readiness.data.checks).map(([name, check]) => (
                  <div key={name} className="contents">
                    <dt className="text-foreground-subtle capitalize">{name}</dt>
                    <dd className="flex items-center gap-2">
                      <Badge tone={check.status === "ok" ? "success" : "danger"}>
                        {check.status === "ok" ? "OK" : "Unavailable"}
                      </Badge>
                      <span className="type-data text-foreground-subtle">
                        {check.latency_ms.toFixed(1)} ms
                      </span>
                    </dd>
                  </div>
                ))
              : null}
          </dl>
        )}
      </CardContent>
    </Card>
  );
}

function ApiLinksCard() {
  return (
    <Card aria-labelledby="api-docs-title">
      <CardHeader>
        <CardHeading>
          <CardTitle id="api-docs-title">API documentation</CardTitle>
          <CardDescription>Generated from the running API</CardDescription>
        </CardHeading>
      </CardHeader>
      <CardContent className="p-0">
        <ul className="divide-y divide-border-subtle">
          {API_LINKS.map((link) => (
            <li key={link.href}>
              <a
                href={link.href}
                target="_blank"
                rel="noreferrer"
                className="flex items-center gap-3 px-3 py-2.5 hover:bg-surface-3 focus-visible:focus-ring"
              >
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className="text-sm text-accent">{link.label}</span>
                  <span className="type-small text-foreground-subtle">{link.detail}</span>
                </span>
                <code className="type-data text-foreground-muted max-sm:hidden">{link.href}</code>
                <ExternalLink aria-hidden="true" className="size-3.5 text-foreground-subtle" />
                <span className="sr-only">(opens in a new tab)</span>
              </a>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

const providerColumns: DataTableColumn<ProviderStatus>[] = [
  {
    id: "name",
    header: "Provider",
    cell: (p) => (
      <div className="flex min-w-0 flex-col">
        <span className="truncate text-foreground">{p.name}</span>
        <span className="type-data text-foreground-subtle">{p.slug}</span>
      </div>
    ),
    sortValue: (p) => p.name,
  },
  {
    id: "domain",
    header: "Domain",
    cell: (p) => p.domain,
    sortValue: (p) => p.domain,
    hideBelow: "md",
  },
  {
    id: "health",
    header: "Status",
    cell: (p) => <ProviderHealthBadge status={p.health.status} />,
    sortValue: (p) => HEALTH_LABELS[p.health.status],
  },
  {
    id: "last-success",
    header: "Last success",
    cell: (p) =>
      p.health.last_success_at ? (
        <span className="type-data">{formatDateTime(p.health.last_success_at)}</span>
      ) : (
        <span className="text-foreground-subtle">Never</span>
      ),
    sortValue: (p) => p.health.last_success_at,
    hideBelow: "sm",
  },
  {
    id: "license",
    header: "License",
    cell: (p) => {
      const licenseUrl = safeExternalUrl(p.attribution.license_url);
      return licenseUrl ? (
        <a
          href={licenseUrl}
          target="_blank"
          rel="noreferrer"
          className="text-accent underline-offset-2 hover:underline"
        >
          {p.attribution.license}
        </a>
      ) : (
        p.attribution.license
      );
    },
    hideBelow: "lg",
  },
];

function ProvidersCard() {
  const providers = useProviders();
  return (
    <Card aria-labelledby="providers-title">
      <CardHeader>
        <CardHeading>
          <CardTitle id="providers-title">Data providers</CardTitle>
          <CardDescription>
            External sources, their licenses and their health as observed from real fetches
          </CardDescription>
        </CardHeading>
      </CardHeader>
      <CardContent className="p-0">
        <DataTable
          caption="Data providers"
          className="rounded-none border-0"
          columns={providerColumns}
          rows={providers.data ?? []}
          getRowId={(p) => p.slug}
          loading={providers.isPending}
          defaultSort={{ columnId: "name", direction: "asc" }}
          error={
            providers.isError ? (
              <ErrorState
                density="compact"
                title="Providers could not be loaded"
                reference={
                  providers.error instanceof ApiError ? providers.error.requestId : undefined
                }
                action={
                  <Button size="xs" variant="outline" onClick={() => void providers.refetch()}>
                    Retry
                  </Button>
                }
              />
            ) : undefined
          }
          emptyState={<EmptyState density="compact" title="No providers are registered" />}
        />
      </CardContent>
    </Card>
  );
}
