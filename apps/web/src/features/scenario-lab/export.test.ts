import { fileStem, scenarioCsv, scenarioMarkdown } from "./export";
import { RUN, SAVED } from "./fixtures";

describe("scenario exports", () => {
  it("writes every case, metric and period as CSV rows marked hypothetical", () => {
    const lines = scenarioCsv(RUN).trim().split("\n");
    expect(lines[0]).toBe(
      "scenario,model,model_version,hypothetical,case,metric,unit,period,period_unit,value",
    );
    expect(lines).toHaveLength(1 + 3 * 2 * 3);
    expect(lines[2]).toBe("unsaved,fixture_shock,1,true,best,cost_pct,% vs baseline,1,month,2");
  });

  it("quotes and neutralises user text in CSV", () => {
    const csv = scenarioCsv(RUN, { name: '=HYPERLINK("x"), "quoted"' });
    expect(csv.split("\n")[1]).toMatch(/^"'=HYPERLINK\(""x""\), ""quoted"""/);
  });

  it("writes a Markdown report with the disclaimer, inputs, cases and assumptions", () => {
    const md = scenarioMarkdown(SAVED, {
      name: SAVED.name,
      notes: SAVED.notes,
      id: SAVED.id,
      reproduced: true,
    });
    expect(md).toContain("# FIXTURE saved \\| scenario");
    expect(md).toContain("> **Hypothetical.** FIXTURE disclaimer: not a forecast.");
    expect(md).toContain("`fixture_shock` version 1");
    expect(md).toContain("- Countries: India");
    expect(md).toContain("| Shock size | 50% | 30% to 80% |");
    expect(md).toContain("| Costs (headline) | +2% | +4% | +8% |");
    expect(md).toContain("| Shock size | +2.4% | +6.4% | 4 |");
    expect(md).toContain("- Reproduced from stored inputs: yes");
    expect(md).toContain("- FIXTURE assumption: everything is linear.");
  });

  it("names files after the scenario and marks them hypothetical", () => {
    expect(fileStem("Oil +50% / EU", "x")).toBe("oil-50-eu-hypothetical");
    expect(fileStem(undefined, "oil_price_shock")).toBe("oil-price-shock-hypothetical");
  });
});
