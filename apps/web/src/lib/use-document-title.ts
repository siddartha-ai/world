import { useEffect } from "react";

/** Names the browser tab after what a page shows; null leaves the title as it is. */
export function useDocumentTitle(title: string | null) {
  useEffect(() => {
    if (title !== null) document.title = `${title} · WorldNexus`;
  }, [title]);
}
