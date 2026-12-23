import { formatInteger } from "@/lib/format";
import type { NewsStats } from "./api";

interface MentionedCountriesProps {
  countries: NewsStats["countries"];
  onSelect: (code: string) => void;
}

/** The countries most headlines' articles mention. Choosing one filters the page. */
export function MentionedCountries({ countries, onSelect }: MentionedCountriesProps) {
  const max = Math.max(1, ...countries.map((c) => c.stories));
  return (
    <ul className="flex flex-col">
      {countries.map((country) => {
        const name = country.name ?? country.code;
        return (
          <li key={country.code}>
            <button
              type="button"
              onClick={() => {
                onSelect(country.code);
              }}
              aria-label={`${name}: ${formatInteger(country.stories)} headlines. Show only this country`}
              className="flex w-full flex-col gap-1 px-3 py-1.5 text-left hover:bg-surface-3 focus-visible:focus-ring"
            >
              <span className="flex justify-between gap-2 type-small">
                <span className="truncate text-foreground">{name}</span>
                <span className="text-foreground-muted tabular-nums">
                  {formatInteger(country.stories)}
                </span>
              </span>
              <span aria-hidden="true" className="h-1 rounded-xs bg-chart-grid">
                <span
                  className="block h-full rounded-xs bg-chart-1"
                  style={{ width: `${String((country.stories / max) * 100)}%` }}
                />
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
