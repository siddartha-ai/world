import { render, screen } from "@testing-library/react";
import { Button } from "./button";
import { EmptyState, ErrorState, LoadingState } from "./states";

describe("state components", () => {
  it("announces loading politely", () => {
    render(<LoadingState label="Loading sources" />);
    const status = screen.getByRole("status");
    expect(status).toHaveTextContent("Loading sources");
    expect(status).toHaveAttribute("aria-live", "polite");
  });

  it("renders an empty state with its title, description and action", () => {
    render(
      <EmptyState
        kind="no-results"
        title="No matches"
        description="Try a wider time range."
        action={<Button>Clear filters</Button>}
      />,
    );
    expect(screen.getByText("No matches")).toBeInTheDocument();
    expect(screen.getByText("Try a wider time range.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Clear filters" })).toBeInTheDocument();
  });

  it("announces errors as alerts and shows the reference", () => {
    render(<ErrorState description="The API did not respond." reference="req-123" />);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Something went wrong");
    expect(alert).toHaveTextContent("The API did not respond.");
    expect(alert).toHaveTextContent("Reference req-123");
  });
});
