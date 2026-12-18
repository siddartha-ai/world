import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/states";
import { PageContainer } from "./page";

export function NotFoundPage() {
  return (
    <PageContainer>
      <h1 className="sr-only">Page not found</h1>
      <EmptyState
        kind="no-results"
        title="This page does not exist"
        description="The address may be mistyped, or the page may have moved."
        action={
          <Button asChild variant="outline" size="sm">
            <Link to="/">Go to Global Overview</Link>
          </Button>
        }
      />
    </PageContainer>
  );
}
