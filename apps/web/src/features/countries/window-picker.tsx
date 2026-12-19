import { Button } from "@/components/ui/button";
import { windowLabel } from "./labels";

/** Choose the period a profile covers. */
export function WindowPicker({
  value,
  options,
  onChange,
}: {
  value: number;
  options: readonly number[];
  onChange: (days: number) => void;
}) {
  return (
    <div role="group" aria-label="Period" className="flex gap-1">
      {options.map((days) => (
        <Button
          key={days}
          size="xs"
          variant={days === value ? "secondary" : "ghost"}
          aria-pressed={days === value}
          title={windowLabel(days)}
          onClick={() => {
            onChange(days);
          }}
        >
          {days === 365 ? "1Y" : `${String(days)}D`}
        </Button>
      ))}
    </div>
  );
}
