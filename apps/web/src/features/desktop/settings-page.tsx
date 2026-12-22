import { ExternalLink } from "lucide-react";
import { useId, useState, type SyntheticEvent } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardHeading,
  CardTitle,
} from "@/components/ui/card";
import { EmptyState } from "@/components/ui/states";
import { PageContainer, PageHeader } from "@/features/shell";
import { api, unwrap } from "@/lib/api";
import { desktopBridge, type DesktopBridge, type DesktopSettings } from "@/lib/desktop";
import { safeExternalUrl } from "@/lib/url";
import {
  useCheckForUpdates,
  useClearApiKey,
  useCredentialStatus,
  useDesktopInfo,
  useDesktopSettings,
  useSaveDesktopSettings,
  useSetApiKey,
} from "./api";
import { credentialText, updateText } from "./labels";

const INPUT =
  "h-8 min-w-0 flex-1 rounded-md border border-border bg-surface-1 px-2 text-sm text-foreground placeholder:text-foreground-subtle focus-visible:focus-ring";

/** Desktop app settings (ADR-0042): server, API key, notifications, updates. */
export function DesktopSettingsPage() {
  const bridge = desktopBridge();
  return (
    <PageContainer>
      <PageHeader
        title="Desktop settings"
        description="Settings for this desktop app. They are kept on this computer only."
      />
      {bridge ? (
        <DesktopSettingsForm bridge={bridge} />
      ) : (
        <EmptyState
          kind="empty"
          title="Only in the desktop app"
          description="These settings belong to the WorldNexus desktop app. In a browser there is nothing to set here."
        />
      )}
    </PageContainer>
  );
}

function DesktopSettingsForm({ bridge }: { bridge: DesktopBridge }) {
  const settings = useDesktopSettings(bridge);
  if (!settings.data) return null;
  return (
    <div className="grid max-w-3xl gap-3">
      <ServerCard bridge={bridge} settings={settings.data} />
      <ApiKeyCard bridge={bridge} />
      <PreferencesCard bridge={bridge} settings={settings.data} />
      <AboutCard bridge={bridge} />
    </div>
  );
}

function ServerCard({ bridge, settings }: { bridge: DesktopBridge; settings: DesktopSettings }) {
  const id = useId();
  const [value, setValue] = useState(settings.serverUrl ?? "");
  const [check, setCheck] = useState<string | null>(null);
  const save = useSaveDesktopSettings(bridge);
  const error = save.data && !save.data.ok ? save.data.error : null;

  async function testConnection() {
    setCheck("Checking…");
    try {
      const health = await unwrap(api.GET("/api/v1/health"));
      setCheck(`Connected to WorldNexus ${health.version}.`);
    } catch {
      setCheck("The server did not answer as a WorldNexus server.");
    }
  }

  function onSubmit(event: SyntheticEvent) {
    event.preventDefault();
    setCheck(null);
    save.mutate(
      { serverUrl: value },
      {
        onSuccess: (result) => {
          if (result.ok) void testConnection();
        },
      },
    );
  }

  return (
    <Card aria-labelledby={`${id}-title`}>
      <CardHeader>
        <CardHeading>
          <CardTitle id={`${id}-title`}>Server</CardTitle>
          <CardDescription>
            The WorldNexus server this app reads from: your own deployment, or http://localhost:8000
            for local development. Other machines need https://.
          </CardDescription>
        </CardHeading>
      </CardHeader>
      <CardContent className="flex flex-col gap-2">
        <form onSubmit={onSubmit} className="flex flex-wrap items-center gap-2">
          <label htmlFor={`${id}-url`} className="sr-only">
            Server address
          </label>
          <input
            id={`${id}-url`}
            type="url"
            inputMode="url"
            autoComplete="url"
            spellCheck={false}
            placeholder="https://worldnexus.example.org"
            value={value}
            onChange={(event) => {
              setValue(event.target.value);
            }}
            aria-invalid={error ? true : undefined}
            aria-describedby={`${id}-status`}
            className={INPUT}
          />
          <Button type="submit" size="md" variant="primary" loading={save.isPending}>
            Save
          </Button>
        </form>
        <p id={`${id}-status`} role="status" className="type-small text-foreground-muted">
          {error ??
            check ??
            (settings.serverUrl ? `Using ${settings.serverUrl}.` : "No server set yet.")}
        </p>
      </CardContent>
    </Card>
  );
}

function ApiKeyCard({ bridge }: { bridge: DesktopBridge }) {
  const id = useId();
  const [value, setValue] = useState("");
  const status = useCredentialStatus(bridge);
  const set = useSetApiKey(bridge);
  const clear = useClearApiKey(bridge);
  const error = set.data && !set.data.ok ? set.data.error : null;

  function onSubmit(event: SyntheticEvent) {
    event.preventDefault();
    set.mutate(value, {
      onSuccess: (result) => {
        if (result.ok) setValue("");
      },
    });
  }

  return (
    <Card aria-labelledby={`${id}-title`}>
      <CardHeader>
        <CardHeading>
          <CardTitle id={`${id}-title`}>API key</CardTitle>
          <CardDescription>
            Optional. Servers that require keys, or give keys higher limits, accept one here. The
            app adds it to requests itself; pages never see it, and it cannot be shown again.
          </CardDescription>
        </CardHeading>
        {status.data ? (
          <Badge tone={status.data.storage === "keychain" ? "neutral" : "warning"}>
            {status.data.storage === "keychain" ? "System keychain" : "Session only"}
          </Badge>
        ) : null}
      </CardHeader>
      <CardContent className="flex flex-col gap-2">
        <form onSubmit={onSubmit} className="flex flex-wrap items-center gap-2">
          <label htmlFor={`${id}-key`} className="sr-only">
            API key
          </label>
          <input
            id={`${id}-key`}
            type="password"
            autoComplete="off"
            spellCheck={false}
            placeholder={status.data?.stored ? "Replace the stored key" : "wnk_…"}
            value={value}
            onChange={(event) => {
              setValue(event.target.value);
            }}
            aria-invalid={error ? true : undefined}
            aria-describedby={`${id}-status`}
            className={INPUT}
          />
          <Button type="submit" variant="primary" disabled={!value.trim()} loading={set.isPending}>
            Save key
          </Button>
          {status.data?.stored ? (
            <Button
              type="button"
              variant="outline"
              loading={clear.isPending}
              onClick={() => {
                clear.mutate();
              }}
            >
              Remove key
            </Button>
          ) : null}
        </form>
        <p id={`${id}-status`} role="status" className="type-small text-foreground-muted">
          {error ?? (status.data ? credentialText(status.data) : "")}
        </p>
      </CardContent>
    </Card>
  );
}

function PreferencesCard({
  bridge,
  settings,
}: {
  bridge: DesktopBridge;
  settings: DesktopSettings;
}) {
  const id = useId();
  const save = useSaveDesktopSettings(bridge);
  const check = useCheckForUpdates(bridge);
  const update = check.data;
  const updateUrl = update?.status === "available" ? safeExternalUrl(update.url) : null;
  return (
    <Card aria-labelledby={`${id}-title`}>
      <CardHeader>
        <CardHeading>
          <CardTitle id={`${id}-title`}>Notifications and updates</CardTitle>
        </CardHeading>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <label className="flex items-start gap-2 text-sm text-foreground">
          <input
            type="checkbox"
            checked={settings.notifications}
            onChange={(event) => {
              save.mutate({ notifications: event.target.checked });
            }}
            className="mt-0.5 size-4 accent-accent-solid focus-visible:focus-ring"
          />
          <span>
            Notify me about new events in my saved watchlists
            <span className="block type-small text-foreground-muted">
              Checked every five minutes while the app is running, also when it is in the
              background.
            </span>
          </span>
        </label>
        <label className="flex items-start gap-2 text-sm text-foreground">
          <input
            type="checkbox"
            checked={settings.checkForUpdates}
            onChange={(event) => {
              save.mutate({ checkForUpdates: event.target.checked });
            }}
            className="mt-0.5 size-4 accent-accent-solid focus-visible:focus-ring"
          />
          <span>
            Check for new versions once a day
            <span className="block type-small text-foreground-muted">
              Asks GitHub for the latest WorldNexus release. Nothing is downloaded or installed
              automatically.
            </span>
          </span>
        </label>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            variant="outline"
            loading={check.isPending}
            onClick={() => {
              check.mutate();
            }}
          >
            Check for updates now
          </Button>
          <p role="status" className="type-small text-foreground-muted">
            {update ? updateText(update) : null}
          </p>
          {updateUrl ? (
            <a
              href={updateUrl}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-sm text-accent underline-offset-2 hover:underline focus-visible:focus-ring"
            >
              Open the release page
              <ExternalLink aria-hidden="true" className="size-3.5" />
            </a>
          ) : null}
        </div>
        {save.data && !save.data.ok ? (
          <p role="alert" className="type-small text-danger">
            {save.data.error}
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}

function AboutCard({ bridge }: { bridge: DesktopBridge }) {
  const id = useId();
  const info = useDesktopInfo(bridge);
  if (!info.data) return null;
  const releases = safeExternalUrl(info.data.releasesPage);
  return (
    <Card aria-labelledby={`${id}-title`}>
      <CardHeader>
        <CardHeading>
          <CardTitle id={`${id}-title`}>About</CardTitle>
        </CardHeading>
      </CardHeader>
      <CardContent className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-foreground-muted">
        <span>
          WorldNexus desktop {info.data.version} ({info.data.platform})
        </span>
        {releases ? (
          <a
            href={releases}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-accent underline-offset-2 hover:underline focus-visible:focus-ring"
          >
            Releases
            <ExternalLink aria-hidden="true" className="size-3.5" />
          </a>
        ) : null}
      </CardContent>
    </Card>
  );
}
