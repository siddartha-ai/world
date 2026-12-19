import { Link } from "react-router";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardHeading,
  CardTitle,
} from "@/components/ui/card";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { useCountryProfiles } from "@/features/countries";

const DAYS = 365;

function categoryName(slug: string): string {
  const words = slug.replaceAll("-", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** Recorded events for the scenario's countries, kept visibly apart from the model. */
export function ObservationsPanel({
  countries,
  categories,
}: {
  countries: { code: string; name: string }[];
  categories: string[];
}) {
  const results = useCountryProfiles(
    countries.map((c) => c.code),
    DAYS,
  );
  return (
    <Card>
      <CardHeader>
        <CardHeading>
          <CardTitle>Recorded observations</CardTitle>
          <CardDescription>
            Stored events from connected sources over the last {DAYS} days, in categories related to
            this scenario. Observed data, shown for context. The model does not use it.
          </CardDescription>
        </CardHeading>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {countries.length === 0 ? (
          <EmptyState
            density="compact"
            title="No countries selected"
            description="Add a country to see what WorldNexus has recorded there."
          />
        ) : (
          countries.map((country, i) => {
            const result = results[i];
            if (!result || result.isPending)
              return <Skeleton key={country.code} className="h-12" />;
            if (result.isError) {
              return (
                <ErrorState
                  key={country.code}
                  density="compact"
                  title={`Could not load ${country.name}`}
                />
              );
            }
            const counts = result.data.overview.by_category.filter((c) =>
              categories.includes(c.category),
            );
            return (
              <div key={country.code} className="flex flex-col gap-1 text-sm">
                <Link
                  to={`/countries/${country.code}?days=${String(DAYS)}`}
                  className="font-medium text-accent hover:underline focus-visible:focus-ring"
                >
                  {country.name}
                </Link>
                {counts.length > 0 ? (
                  <ul className="flex flex-wrap gap-x-4 gap-y-1 text-foreground-muted">
                    {counts.map((c) => (
                      <li key={c.category}>
                        {categoryName(c.category)}: {c.events} events
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-foreground-muted">
                    No recorded events in {categories.map(categoryName).join(", ").toLowerCase()}.
                  </p>
                )}
              </div>
            );
          })
        )}
      </CardContent>
    </Card>
  );
}
