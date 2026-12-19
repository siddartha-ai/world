import { FileSearch } from "lucide-react";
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
import { EvidencePanel } from "./evidence-panel";

/** A button that opens the evidence panel for one event in a side drawer. */
export function EvidenceDrawer({
  eventId,
  label = "Evidence",
}: {
  eventId: string;
  label?: string;
}) {
  return (
    <Drawer>
      <DrawerTrigger asChild>
        <Button size="xs" variant="ghost">
          <FileSearch aria-hidden="true" />
          {label}
        </Button>
      </DrawerTrigger>
      <DrawerContent size="lg">
        <DrawerHeader>
          <DrawerTitle>Evidence</DrawerTitle>
          <DrawerDescription>
            Claims about this event and the stored records behind each one.
          </DrawerDescription>
        </DrawerHeader>
        <DrawerBody>
          <EvidencePanel eventId={eventId} />
        </DrawerBody>
      </DrawerContent>
    </Drawer>
  );
}
