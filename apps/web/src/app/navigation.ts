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
    status: "available",
    summary: "Search, filter and inspect every ingested event and its source records.",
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
    status: "available",
    summary:
      "Conflicts, diplomacy, elections and protests: reported events and the headlines about them.",
  },
  {
    id: "finance",
    path: "/finance",
    label: "Finance",
    icon: TrendingUp,
    group: "domains",
    status: "available",
    summary:
      "Headlines on economies, central banks, markets and trade in money, by country and outlet.",
  },
  {
    id: "cyber",
    path: "/cyber",
    label: "Cyber Intelligence",
    icon: ShieldAlert,
    group: "domains",
    status: "available",
    summary:
      "Vulnerabilities known to be exploited, and headlines on attacks, breaches and outages.",
  },
  {
    id: "climate",
    path: "/climate",
    label: "Climate & Disasters",
    icon: CloudLightning,
    group: "domains",
    status: "available",
    summary:
      "Earthquakes, severe weather and other natural hazards, with the headlines about them.",
  },
  {
    id: "maritime",
    path: "/maritime",
    label: "Maritime & Trade",
    icon: Ship,
    group: "domains",
    status: "available",
    summary: "Headlines on shipping, ports, sea lanes, tariffs and trade between countries.",
  },
  {
    id: "infrastructure",
    path: "/infrastructure",
    label: "Infrastructure",
    icon: Network,
    group: "domains",
    status: "available",
    summary: "Headlines on power, transport and communications networks and their disruptions.",
  },
  {
    id: "technology",
    path: "/technology",
    label: "Technology",
    icon: Cpu,
    group: "domains",
    status: "available",
    summary: "Headlines on AI, chips, software, space and the companies behind them.",
  },
  {
    id: "ai-intelligence",
    path: "/ai-intelligence",
    label: "AI Intelligence",
    icon: BrainCircuit,
    group: "analysis",
    status: "available",
    summary: "Questions answered from stored source records, with citations and stated limits.",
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
