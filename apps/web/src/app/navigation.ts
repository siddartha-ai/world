import {
  BrainCircuit,
  CloudLightning,
  Code,
  Cpu,
  Earth,
  Flag,
  FlaskConical,
  History,
  Landmark,
  Network,
  Share2,
  Radio,
  ShieldAlert,
  Ship,
  TrendingUp,
} from "lucide-react";
import type { Section } from "@/features/shell";

/*
 * The application's sections, in navigation order. `status` says whether the
 * section is built: a "coming-soon" section renders an honest placeholder page
 * (what it will hold and where it is on the roadmap) and never sample data.
 *
 * To ship a section: set its status to "available" and add its lazy page in
 * routes.tsx.
 */

export const SECTIONS: readonly Section[] = [
  {
    id: "overview",
    path: "/",
    label: "Global Overview",
    icon: Earth,
    group: "monitor",
    status: "available",
    summary: "The globe, the latest events and the state of every data source at a glance.",
  },
  {
    id: "live",
    path: "/live",
    label: "Live Intelligence",
    icon: Radio,
    group: "monitor",
    status: "coming-soon",
    summary: "Search, filter and inspect every ingested event and its source records.",
    roadmap: "Phase 2: events core and the globe",
  },
  {
    id: "countries",
    path: "/countries",
    label: "Country Intelligence",
    icon: Flag,
    group: "monitor",
    status: "available",
    summary:
      "A sourced profile for every country: events by topic, timeline, relations and comparison.",
  },
  {
    id: "geopolitics",
    path: "/geopolitics",
    label: "Geopolitics",
    icon: Landmark,
    group: "domains",
    status: "coming-soon",
    summary: "Conflicts, diplomacy and political events with linked news coverage.",
    roadmap: "Phase 3: news and geospatial context",
  },
  {
    id: "finance",
    path: "/finance",
    label: "Finance",
    icon: TrendingUp,
    group: "domains",
    status: "coming-soon",
    summary: "Economic indicators and market data, each value labelled with its source and delay.",
    roadmap: "Phase 5: financial information",
  },
  {
    id: "cyber",
    path: "/cyber",
    label: "Cyber Intelligence",
    icon: ShieldAlert,
    group: "domains",
    status: "coming-soon",
    summary: "Vulnerabilities, advisories and known-exploited flags with source links.",
    roadmap: "Phase 6: cybersecurity intelligence",
  },
  {
    id: "climate",
    path: "/climate",
    label: "Climate & Disasters",
    icon: CloudLightning,
    group: "domains",
    status: "coming-soon",
    summary: "Official weather alerts, forecasts and natural hazards.",
    roadmap: "Phase 4: weather",
  },
  {
    id: "maritime",
    path: "/maritime",
    label: "Maritime & Trade",
    icon: Ship,
    group: "domains",
    status: "coming-soon",
    summary: "Shipping, ports and trade flows.",
  },
  {
    id: "infrastructure",
    path: "/infrastructure",
    label: "Infrastructure",
    icon: Network,
    group: "domains",
    status: "coming-soon",
    summary: "Energy, transport and communications infrastructure and their disruptions.",
  },
  {
    id: "technology",
    path: "/technology",
    label: "Technology",
    icon: Cpu,
    group: "domains",
    status: "coming-soon",
    summary: "Technology sector developments and outages.",
  },
  {
    id: "ai-intelligence",
    path: "/ai-intelligence",
    label: "AI Intelligence",
    icon: BrainCircuit,
    group: "analysis",
    status: "available",
    summary: "Questions answered from stored source records, with citations and stated limits.",
    roadmap: "Phase 7: AI-powered event analysis",
  },
  {
    id: "impact-graph",
    path: "/impact-graph",
    label: "Impact Graph",
    icon: Share2,
    group: "analysis",
    status: "available",
    summary:
      "How events relate to countries, organizations, industries and each other, with the evidence for every link.",
  },
  {
    id: "scenario-lab",
    path: "/scenario-lab",
    label: "Scenario Lab",
    icon: FlaskConical,
    group: "analysis",
    status: "available",
    summary:
      "Hypothetical what-if scenarios from transparent, deterministic models, with best, base and worst cases.",
  },
  {
    id: "replay",
    path: "/replay",
    label: "Historical Replay",
    icon: History,
    group: "analysis",
    status: "available",
    summary:
      "Replay recorded events over a chosen period on a timeline and the globe, with source coverage gaps marked.",
  },
  {
    id: "developers",
    path: "/developers",
    label: "Developer Platform",
    icon: Code,
    group: "platform",
    status: "available",
    summary: "The WorldNexus REST API: its contract, interactive documentation and status.",
  },
];

export function sectionById(id: string): Section {
  const section = SECTIONS.find((s) => s.id === id);
  if (!section) throw new Error(`Unknown section: ${id}`);
  return section;
}
