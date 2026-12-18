import { render, screen } from "@testing-library/react";
import { SEVERITY_LEVELS, SEVERITY_LABELS } from "@/lib/severity";
import { SeverityBadge } from "./severity";

describe("SeverityBadge", () => {
  it.each(SEVERITY_LEVELS)("names the %s level in text, not only color", (level) => {
    render(<SeverityBadge level={level} />);
    expect(screen.getByText(SEVERITY_LABELS[level])).toBeVisible();
    expect(screen.getByText(SEVERITY_LABELS[level]).parentElement).toHaveTextContent(
      `Severity: ${SEVERITY_LABELS[level]}`,
    );
  });

  it("keeps the label for screen readers in compact form", () => {
    const { container } = render(<SeverityBadge level="severe" compact />);
    expect(container).toHaveTextContent("Severity: Severe");
    expect(screen.getByText("Severe")).toHaveClass("sr-only");
  });
});
