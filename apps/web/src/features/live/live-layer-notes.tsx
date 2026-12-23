import { safeExternalUrl } from "@/lib/url";
import type { LiveLayer } from "./use-live-layers";

/** List items for the globe's key: what each live layer shows and its source, or why it is missing. */
export function LiveLayerNotes({ layers }: { layers: readonly LiveLayer[] }) {
  const disabled = layers.filter((layer) => layer.state === "disabled");
  return (
    <>
      {layers.map((layer) => {
        if (layer.state === "waiting") return <li key={layer.id}>{layer.name}: no recent data</li>;
        if (layer.state === "error")
          return <li key={layer.id}>{layer.name}: could not be loaded</li>;
        if (layer.state !== "shown" || !layer.credit) return null;
        const url = safeExternalUrl(layer.credit.url);
        return (
          <li key={layer.id}>
            {layer.detail}{" "}
            {url ? (
              <a
                href={url}
                target="_blank"
                rel="noreferrer"
                title={`${layer.credit.text}. License: ${layer.credit.license}`}
                className="pointer-events-auto text-accent underline-offset-2 hover:underline"
              >
                {layer.sourceName}
              </a>
            ) : (
              layer.sourceName
            )}
          </li>
        );
      })}
      {disabled.length > 0 ? (
        <li>Source not enabled: {disabled.map((layer) => layer.name.toLowerCase()).join(", ")}</li>
      ) : null}
    </>
  );
}
