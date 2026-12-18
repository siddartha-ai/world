import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "./App";

describe("App", () => {
  it("renders the application heading", () => {
    render(<App />);
    expect(screen.getByRole("heading", { level: 1, name: "WorldNexus" })).toBeInTheDocument();
  });

  it("says that no data is shown rather than showing placeholder data", () => {
    render(<App />);
    expect(screen.getByText("No data is shown yet")).toBeInTheDocument();
  });

  it("offers a skip link as the first tab stop", async () => {
    render(<App />);
    await userEvent.tab();
    expect(screen.getByRole("link", { name: "Skip to main content" })).toHaveFocus();
  });
});
