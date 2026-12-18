import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DataTable, type DataTableColumn } from "./data-table";
import { ErrorState } from "./states";

// Neutral test rows: they exercise the table, they do not imitate real data.
interface Row {
  id: string;
  name: string;
  count: number | null;
}

const rows: Row[] = [
  { id: "r1", name: "Row B", count: 2 },
  { id: "r2", name: "Row A", count: null },
  { id: "r3", name: "Row C", count: 10 },
];

const columns: DataTableColumn<Row>[] = [
  { id: "name", header: "Name", cell: (row) => row.name, sortValue: (row) => row.name },
  {
    id: "count",
    header: "Count",
    numeric: true,
    cell: (row) => row.count ?? "—",
    sortValue: (row) => row.count,
    hideBelow: "sm",
  },
];

function bodyRowNames() {
  const [, body] = screen.getAllByRole("rowgroup");
  if (!body) throw new Error("table body missing");
  return within(body)
    .getAllByRole("row")
    .map((row) => within(row).getAllByRole("cell")[0]?.textContent);
}

describe("DataTable", () => {
  it("is named by its caption and renders headers and cells", () => {
    render(<DataTable caption="Test rows" columns={columns} rows={rows} getRowId={(r) => r.id} />);
    const table = screen.getByRole("table", { name: "Test rows" });
    expect(within(table).getAllByRole("columnheader")).toHaveLength(2);
    expect(bodyRowNames()).toEqual(["Row B", "Row A", "Row C"]);
  });

  it("sorts ascending, descending, then back to the original order", async () => {
    render(<DataTable caption="Test rows" columns={columns} rows={rows} getRowId={(r) => r.id} />);
    const header = screen.getByRole("columnheader", { name: /Name/ });
    expect(header).toHaveAttribute("aria-sort", "none");
    const button = within(header).getByRole("button");

    await userEvent.click(button);
    expect(header).toHaveAttribute("aria-sort", "ascending");
    expect(bodyRowNames()).toEqual(["Row A", "Row B", "Row C"]);

    await userEvent.click(button);
    expect(header).toHaveAttribute("aria-sort", "descending");
    expect(bodyRowNames()).toEqual(["Row C", "Row B", "Row A"]);

    await userEvent.click(button);
    expect(header).toHaveAttribute("aria-sort", "none");
    expect(bodyRowNames()).toEqual(["Row B", "Row A", "Row C"]);
  });

  it("sorts missing values last in both directions", async () => {
    render(<DataTable caption="Test rows" columns={columns} rows={rows} getRowId={(r) => r.id} />);
    const button = within(screen.getByRole("columnheader", { name: /Count/ })).getByRole("button");
    await userEvent.click(button);
    expect(bodyRowNames()).toEqual(["Row B", "Row C", "Row A"]);
    await userEvent.click(button);
    expect(bodyRowNames()).toEqual(["Row C", "Row B", "Row A"]);
  });

  it("reports sort changes and leaves rows alone when sorting is manual", async () => {
    const onSortChange = vi.fn();
    render(
      <DataTable
        caption="Test rows"
        columns={columns}
        rows={rows}
        getRowId={(r) => r.id}
        sort={null}
        onSortChange={onSortChange}
        manualSort
      />,
    );
    await userEvent.click(
      within(screen.getByRole("columnheader", { name: /Name/ })).getByRole("button"),
    );
    expect(onSortChange).toHaveBeenCalledWith({ columnId: "name", direction: "asc" });
    expect(bodyRowNames()).toEqual(["Row B", "Row A", "Row C"]);
  });

  it("moves between rows with the arrow keys and activates with Enter", async () => {
    const onRowActivate = vi.fn();
    render(
      <DataTable
        caption="Test rows"
        columns={columns}
        rows={rows}
        getRowId={(r) => r.id}
        onRowActivate={onRowActivate}
      />,
    );
    // One tab stop for the whole body: header buttons, then the first row.
    await userEvent.tab();
    await userEvent.tab();
    await userEvent.tab();
    const bodyRows = screen.getAllByRole("row").slice(1);
    expect(bodyRows[0]).toHaveFocus();

    await userEvent.keyboard("{ArrowDown}");
    expect(bodyRows[1]).toHaveFocus();
    await userEvent.keyboard("{End}");
    expect(bodyRows[2]).toHaveFocus();
    await userEvent.keyboard("{Home}");
    expect(bodyRows[0]).toHaveFocus();
    await userEvent.keyboard("{ArrowDown}{Enter}");
    expect(onRowActivate).toHaveBeenCalledWith(rows[1]);

    await userEvent.tab();
    expect(document.body).toHaveFocus();
  });

  it("marks the active row as current", () => {
    render(
      <DataTable
        caption="Test rows"
        columns={columns}
        rows={rows}
        getRowId={(r) => r.id}
        onRowActivate={() => undefined}
        activeRowId="r3"
      />,
    );
    const current = screen.getAllByRole("row").filter((row) => row.getAttribute("aria-current"));
    expect(current).toHaveLength(1);
    expect(current[0]).toHaveAttribute("tabindex", "0");
    expect(current[0]).toHaveTextContent("Row C");
  });

  it("shows a busy table with skeleton rows and a status while loading", () => {
    render(
      <DataTable
        caption="Test rows"
        columns={columns}
        rows={rows}
        getRowId={(r) => r.id}
        loading
      />,
    );
    expect(screen.getByRole("table")).toHaveAttribute("aria-busy", "true");
    expect(screen.getByRole("status")).toHaveTextContent("Loading Test rows");
    expect(screen.queryByText("Row A")).not.toBeInTheDocument();
  });

  it("shows the empty state when there are no rows", () => {
    render(<DataTable caption="Test rows" columns={columns} rows={[]} getRowId={(r) => r.id} />);
    expect(screen.getByText("No records")).toBeInTheDocument();
  });

  it("shows the error instead of rows", () => {
    render(
      <DataTable
        caption="Test rows"
        columns={columns}
        rows={rows}
        getRowId={(r) => r.id}
        error={<ErrorState description="Request failed." />}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Request failed.");
    expect(screen.queryByText("Row A")).not.toBeInTheDocument();
  });

  it("hides low-priority columns on narrow screens via a breakpoint class", () => {
    render(<DataTable caption="Test rows" columns={columns} rows={rows} getRowId={(r) => r.id} />);
    expect(screen.getByRole("columnheader", { name: /Count/ }).className).toContain(
      "sm:table-cell",
    );
  });
});
