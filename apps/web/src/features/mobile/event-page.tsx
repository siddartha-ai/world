import { ArrowLeft, Monitor } from "lucide-react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { Button } from "@/components/ui/button";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { eventHeadline, EventDetailView, useEvent } from "@/features/events";
import { ApiError } from "@/lib/api";
import { useDocumentTitle } from "@/lib/use-document-title";
import { MobilePage } from "./ui";

/** One event's details on a phone: the shared detail view, full width, with a back button. */
export function MobileEventPage() {
  const { eventId = "" } = useParams();
  const event = useEvent(eventId);
  const navigate = useNavigate();
  const location = useLocation();
  useDocumentTitle(event.data ? eventHeadline(event.data) : "Event");
  const canGoBack = location.key !== "default";

  return (
    <MobilePage>
      <Button
        variant="ghost"
        className="min-h-11 self-start"
        onClick={() => {
          if (canGoBack) void navigate(-1);
          else void navigate("/m");
        }}
      >
        <ArrowLeft aria-hidden="true" />
        Back
      </Button>
      {event.isPending ? (
        <LoadingState label="Loading event…" />
      ) : event.isError ? (
        <ErrorState
          title={
            event.error instanceof ApiError && event.error.status === 404
              ? "Event not found"
              : "The event could not be loaded"
          }
          description={event.error.message}
        />
      ) : (
        <>
          <EventDetailView event={event.data} />
          <Link
            to={`/events/${event.data.id}`}
            className="flex min-h-11 items-center justify-center gap-2 rounded-md border border-border text-sm font-medium text-foreground hover:bg-surface-3 focus-visible:focus-ring"
          >
            <Monitor aria-hidden="true" className="size-4" />
            Evidence, related events and analysis (desktop view)
          </Link>
        </>
      )}
    </MobilePage>
  );
}
