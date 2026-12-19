import { Network } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Drawer,
  DrawerBody,
  DrawerContent,
  DrawerDescription,
  DrawerHeader,
  DrawerTitle,
  DrawerTrigger,
} from "@/components/ui/drawer";
import { CorrelationsPanel } from "./correlations-panel";

/** A button that opens one event's knowledge graph in a side drawer. */
export function CorrelationsDrawer({
  eventId,
  label = "Related events",
}: {
  eventId: string;
  label?: string;
}) {
  return (
    <Drawer>
      <DrawerTrigger asChild>
        <Button size="xs" variant="ghost">
          <Network aria-hidden="true" />
          {label}
        </Button>
      </DrawerTrigger>
      <DrawerContent size="lg">
        <DrawerHeader>
          <DrawerTitle>Related events</DrawerTitle>
          <DrawerDescription>
            Cross-category correlations, how well each is supported, and why.
          </DrawerDescription>
        </DrawerHeader>
        <DrawerBody>
          <CorrelationsPanel eventId={eventId} />
        </DrawerBody>
      </DrawerContent>
    </Drawer>
  );
}
