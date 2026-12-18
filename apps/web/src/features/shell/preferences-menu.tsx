import { Settings2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { usePreferences, type MotionPreference, type ThemePreference } from "@/lib/preferences";

const THEME_OPTIONS: { value: ThemePreference; label: string }[] = [
  { value: "dark", label: "Dark" },
  { value: "light", label: "Light" },
  { value: "system", label: "Match system" },
];

const MOTION_OPTIONS: { value: MotionPreference; label: string }[] = [
  { value: "system", label: "Match system" },
  { value: "reduce", label: "Reduce motion" },
  { value: "full", label: "Allow motion" },
];

function isTheme(value: string): value is ThemePreference {
  return THEME_OPTIONS.some((o) => o.value === value);
}
function isMotion(value: string): value is MotionPreference {
  return MOTION_OPTIONS.some((o) => o.value === value);
}

/** Theme and motion preferences, stored in this browser. */
export function PreferencesMenu() {
  const { preferences, setPreference } = usePreferences();
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label="Preferences">
          <Settings2 aria-hidden="true" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-56">
        <DropdownMenuLabel>Theme</DropdownMenuLabel>
        <DropdownMenuRadioGroup
          value={preferences.theme}
          onValueChange={(value) => {
            if (isTheme(value)) setPreference("theme", value);
          }}
        >
          {THEME_OPTIONS.map((o) => (
            <DropdownMenuRadioItem key={o.value} value={o.value}>
              {o.label}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
        <DropdownMenuSeparator />
        <DropdownMenuLabel>Motion</DropdownMenuLabel>
        <DropdownMenuRadioGroup
          value={preferences.motion}
          onValueChange={(value) => {
            if (isMotion(value)) setPreference("motion", value);
          }}
        >
          {MOTION_OPTIONS.map((o) => (
            <DropdownMenuRadioItem key={o.value} value={o.value}>
              {o.label}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
        <DropdownMenuSeparator />
        <p className="px-2 py-1.5 type-small text-foreground-subtle">Saved in this browser only.</p>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
