import type { NewsTopic } from "@/features/news";

/*
 * What each domain page shows. The seven pages share one layout; they differ in
 * the headlines' topic, the event feeds beside them and what is not connected yet.
 */

export interface DomainFeed {
  id: string;
  title: string;
  /** Event categories, from the canonical taxonomy. */
  categories: readonly string[];
  /** Only events from these providers. */
  sources?: readonly string[];
  /** Show the newest whatever the time range (a list that changes every few days). */
  anyTime?: boolean;
  limit?: number;
  emptyDescription: string;
}

export interface Domain {
  topic: NewsTopic;
  /** Counted in the "Events" tile and opened by "Show on the globe". */
  categories: readonly string[];
  /**
   * Always shown, with an explanation when empty. A page without feeds has no event
   * source yet; its events (from a plugin, say) appear once there are any.
   */
  feeds: readonly DomainFeed[];
  /** Providers this page draws on, by slug: their state is shown on the page. */
  providers: readonly string[];
  /** What a reader might expect here and will not find, in one plain sentence. */
  notConnected?: string;
}

export const HEADLINES_PROVIDER = "gdelt-articles";

export const DOMAINS: Record<NewsTopic, Domain> = {
  geopolitics: {
    topic: "geopolitics",
    categories: ["geopolitics"],
    feeds: [
      {
        id: "events",
        title: "Reported events",
        categories: ["geopolitics"],
        limit: 10,
        emptyDescription: "Events coded from news reports appear here when GDELT events are on.",
      },
    ],
    providers: ["gdelt-events", HEADLINES_PROVIDER],
  },
  finance: {
    topic: "finance",
    categories: ["finance"],
    feeds: [],
    providers: [HEADLINES_PROVIDER],
    notConnected:
      "Prices, exchange rates and economic indicators are not connected, so this page shows no market numbers of its own.",
  },
  cyber: {
    topic: "cyber",
    categories: ["cybersecurity"],
    feeds: [
      {
        id: "exploited",
        title: "Known exploited vulnerabilities",
        categories: ["cybersecurity"],
        sources: ["cisa-kev"],
        anyTime: true,
        limit: 6,
        emptyDescription:
          "The newest entries of CISA's catalog, whatever the time range, appear here when it is on.",
      },
      {
        id: "critical",
        title: "New critical vulnerabilities",
        categories: ["cybersecurity"],
        sources: ["nvd-cves"],
        limit: 8,
        emptyDescription:
          "Vulnerabilities published in this time range and rated critical appear here when the National Vulnerability Database is on.",
      },
    ],
    providers: ["cisa-kev", "nvd-cves", HEADLINES_PROVIDER],
    notConnected:
      "The lists hold vulnerabilities that CISA has confirmed as exploited or that are rated critical, not every published one.",
  },
  climate: {
    topic: "climate",
    categories: ["natural-disaster", "weather"],
    feeds: [
      {
        id: "alerts",
        title: "Cyclones, floods and droughts",
        categories: ["tropical-cyclone", "flood", "drought", "volcanic-eruption", "tsunami"],
        sources: ["gdacs-alerts"],
        anyTime: true,
        limit: 8,
        emptyDescription:
          "Disasters that GDACS follows, whenever they began, appear here when it is on.",
      },
      {
        id: "weather",
        title: "Severe weather",
        categories: ["weather"],
        limit: 8,
        emptyDescription:
          "Official warnings and forecasts of violent weather appear here when a weather source is on and reports any.",
      },
      {
        id: "hazards",
        title: "Earthquakes and natural hazards",
        categories: ["natural-disaster"],
        limit: 8,
        emptyDescription: "Hazards appear here when an earthquake or disaster source is on.",
      },
    ],
    providers: ["gdacs-alerts", "usgs-earthquakes", "nws-alerts", "open-meteo", HEADLINES_PROVIDER],
    notConnected:
      "Official weather warnings cover the United States only; other countries' warning services are not connected.",
  },
  maritime: {
    topic: "maritime",
    categories: ["maritime"],
    feeds: [],
    providers: [HEADLINES_PROVIDER],
    notConnected: "Ship positions, port calls and trade statistics are not connected.",
  },
  infrastructure: {
    topic: "infrastructure",
    categories: ["infrastructure", "energy", "aviation"],
    feeds: [],
    providers: [HEADLINES_PROVIDER],
    notConnected:
      "Live outage maps and network status are not connected; outages here are those that made the news.",
  },
  technology: {
    topic: "technology",
    categories: ["technology"],
    feeds: [],
    providers: [HEADLINES_PROVIDER],
  },
};

/** Events of a domain without feeds of its own, shown only when there are some. */
export function otherEventsFeed(domain: Domain): DomainFeed {
  return {
    id: "events",
    title: "Reported events",
    categories: domain.categories,
    limit: 8,
    emptyDescription: "",
  };
}

/** The setting that turns a provider on, as named in .env.example. */
export function enableSetting(slug: string): string {
  return `PROVIDER_${slug.toUpperCase().replaceAll("-", "_")}_ENABLED=true`;
}
