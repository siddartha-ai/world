import { MapPin } from "lucide-react";
import { useId } from "react";
import { REGIONS } from "./regions";

/** Geographic filter: an approximate region box (see regions.ts). */
export function RegionSelect({
  value,
  onChange,
}: {
  value: string;
  onChange: (region: string) => void;
}) {
  const id = useId();
  return (
    <div className="relative flex items-center">
      <label htmlFor={id} className="sr-only">
        Region
      </label>
      <MapPin
        aria-hidden="true"
        className="pointer-events-none absolute left-2 size-3.5 text-foreground-muted"
      />
      <select
        id={id}
        value={value}
        onChange={(e) => {
          onChange(e.target.value);
        }}
        className="h-7 cursor-pointer appearance-none rounded-md border border-border bg-transparent pr-2.5 pl-7 text-sm text-foreground hover:border-border-strong hover:bg-surface-3 focus-visible:focus-ring"
      >
        {REGIONS.map((r) => (
          <option key={r.id} value={r.id}>
            {r.label}
          </option>
        ))}
      </select>
    </div>
  );
}
