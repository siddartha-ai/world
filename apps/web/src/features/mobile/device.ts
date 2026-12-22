import { useEffect } from "react";

/*
 * Hints for lower-powered or metered devices. Both are optional browser APIs;
 * when they are missing the app assumes a capable device.
 */

interface NetworkInformationLike {
  saveData?: boolean;
}

/** True when the user asked for reduced data use or the device has very few cores. */
export function isLowPowerDevice(nav: Navigator = navigator): boolean {
  const connection = (nav as Navigator & { connection?: NetworkInformationLike }).connection;
  if (connection?.saveData === true) return true;
  return typeof nav.hardwareConcurrency === "number" && nav.hardwareConcurrency > 0
    ? nav.hardwareConcurrency <= 2
    : false;
}

/** Sets the document title for a mobile page. */
export function useDocumentTitle(title: string) {
  useEffect(() => {
    document.title = `${title} · WorldNexus`;
  }, [title]);
}
