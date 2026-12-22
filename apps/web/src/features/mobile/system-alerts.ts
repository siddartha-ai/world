import { useMemo } from "react";
import {
  deriveNotifications,
  useProviders,
  useReadiness,
  type SystemNotification,
} from "@/features/system-status";

/** System notifications (API readiness, provider health), the same ones the desktop bell shows. */
export function useDeriveSystemAlerts(): SystemNotification[] {
  const readiness = useReadiness();
  const providers = useProviders();
  return useMemo(
    () =>
      deriveNotifications({
        readiness: readiness.data,
        readinessFailed: readiness.isError,
        providers: providers.data,
      }),
    [readiness.data, readiness.isError, providers.data],
  );
}
