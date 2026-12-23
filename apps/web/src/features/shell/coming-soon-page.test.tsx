import { screen } from "@testing-library/react";
import { Radio } from "lucide-react";
import { renderRoutes } from "../../../tests/render";
import { ComingSoonPage } from "./coming-soon-page";
import type { Section } from "./section";

const section: Section = {
  id: "example",
  path: "/example",
  label: "Example section",
  icon: Radio,
  group: "domains",
  status: "coming-soon",
  summary: "What it will show.",
  roadmap: "Phase 9: an example",
};

it("says that a section is not built and where it is planned, without sample data", () => {
  renderRoutes(
    [{ path: "/example", element: <ComingSoonPage section={section} /> }],
    "/example?range=7d",
  );
  expect(screen.getByRole("heading", { level: 1, name: "Example section" })).toBeInTheDocument();
  expect(screen.getByText("Example section is not available yet")).toBeInTheDocument();
  expect(screen.getByText(/Phase 9: an example/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Go to Global Overview" })).toHaveAttribute(
    "href",
    "/?range=7d",
  );
});
