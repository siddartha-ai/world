import { isRouteErrorResponse, useRouteError } from "react-router";
import { Button } from "@/components/ui/button";
import { ErrorState } from "@/components/ui/states";
import { ApiError } from "@/lib/api";
import { PageContainer } from "./page";

/** Lazy chunks that fail to load usually mean the app was redeployed. */
function isChunkLoadError(error: unknown): boolean {
  return (
    error instanceof Error &&
    /dynamically imported module|Importing a module script failed|error loading/i.test(
      error.message,
    )
  );
}

/** Shown when a page throws while rendering or loading. The shell stays usable. */
export function RouteError() {
  const error = useRouteError();
  const reference = error instanceof ApiError ? error.requestId : undefined;
  let description = "This page failed to render. Other pages still work.";
  if (isRouteErrorResponse(error)) description = `${String(error.status)} ${error.statusText}`;
  else if (isChunkLoadError(error))
    description =
      "Part of the application could not be downloaded. Reload to get the latest version.";

  return (
    <PageContainer>
      <ErrorState
        title="This page could not be shown"
        description={description}
        reference={reference}
        action={
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              window.location.reload();
            }}
          >
            Reload
          </Button>
        }
      />
    </PageContainer>
  );
}
