import { Badge } from "@/components/ui/badge";
import type { ProviderHealth } from "./api";
import { HEALTH_LABELS, HEALTH_TONES } from "./health";

export function ProviderHealthBadge({ status }: { status: ProviderHealth }) {
  return <Badge tone={HEALTH_TONES[status]}>{HEALTH_LABELS[status]}</Badge>;
}
