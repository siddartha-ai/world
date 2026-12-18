import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Button } from "./button";
import { Tooltip, TooltipProvider } from "./tooltip";

describe("Tooltip", () => {
  it("opens on keyboard focus, describes its trigger and closes on Escape", async () => {
    render(
      <TooltipProvider>
        <Tooltip content="Reload the list">
          <Button size="icon" aria-label="Refresh">
            ↻
          </Button>
        </Tooltip>
      </TooltipProvider>,
    );

    await userEvent.tab();
    const trigger = screen.getByRole("button", { name: "Refresh" });
    expect(trigger).toHaveFocus();
    expect(await screen.findByRole("tooltip")).toHaveTextContent("Reload the list");
    expect(trigger).toHaveAccessibleDescription("Reload the list");

    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });
});
