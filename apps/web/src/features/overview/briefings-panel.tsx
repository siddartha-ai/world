import { FileText } from "lucide-react";
import { Link } from "react-router";
import { Card, CardContent, CardHeader, CardHeading, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/states";

/**
 * Intelligence briefings are not generated yet (no briefing service or API
 * exists), so this panel says so and points to the analyst, which answers
 * questions grounded in stored events.
 */
export function BriefingsPanel() {
  return (
    <Card>
      <CardHeader>
        <CardHeading>
          <CardTitle className="flex items-center gap-1.5">
            <FileText aria-hidden="true" className="size-4 text-foreground-subtle" />
            Intelligence briefings
          </CardTitle>
        </CardHeading>
      </CardHeader>
      <CardContent className="p-0">
        <EmptyState
          kind="unavailable"
          density="compact"
          title="Briefings are coming soon"
          description={
            <>
              Scheduled briefings are not generated yet. Meanwhile, ask the{" "}
              <Link
                to="/ai-intelligence"
                className="text-accent underline-offset-2 hover:underline"
              >
                AI analyst
              </Link>{" "}
              about the events shown here.
            </>
          }
        />
      </CardContent>
    </Card>
  );
}
