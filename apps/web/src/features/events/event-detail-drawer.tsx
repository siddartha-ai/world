import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import {
  Drawer,
  DrawerBody,
  DrawerContent,
  DrawerDescription,
  DrawerFooter,
  DrawerHeader,
  DrawerTitle,
} from "@/components/ui/drawer";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { ApiError } from "@/lib/api";
import { useEvent } from "./api";
import { EventDetailView } from "./event-detail";

interface EventDetailDrawerProps {
  eventId: string | null;
  onClose: () => void;
  /** Extra actions in the footer, e.g. a link to the full event page. */
  actions?: ReactNode;
  /** False keeps the page behind at full brightness, for views that show the event too. */
  dim?: boolean;
}

/** Event details in a side drawer, loaded from the API when an id is set. */
export function EventDetailDrawer({ eventId, onClose, actions, dim }: EventDetailDrawerProps) {
  const event = useEvent(eventId);
  return (
    <Drawer
      open={eventId !== null}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DrawerContent side="right" size="md" dim={dim}>
        <DrawerHeader>
          <DrawerTitle>Event details</DrawerTitle>
          <DrawerDescription>From stored source records</DrawerDescription>
        </DrawerHeader>
        <DrawerBody>
          {event.isPending ? (
            <LoadingState label="Loading event…" />
          ) : event.isError ? (
            <ErrorState
              title={
                event.error instanceof ApiError && event.error.status === 404
                  ? "This event no longer exists"
                  : "The event could not be loaded"
              }
              reference={event.error instanceof ApiError ? event.error.requestId : undefined}
              action={
                <Button size="sm" variant="outline" onClick={() => void event.refetch()}>
                  Retry
                </Button>
              }
            />
          ) : (
            <EventDetailView event={event.data} />
          )}
        </DrawerBody>
        {actions ? <DrawerFooter>{actions}</DrawerFooter> : null}
      </DrawerContent>
    </Drawer>
  );
}
