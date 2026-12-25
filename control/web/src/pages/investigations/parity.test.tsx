import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderApp } from "../../test/render";
import { buildInvestigationsCsv } from "./InvestigationsChart";
import type { EnrichedInvestigation } from "./types";

describe("Wave 1B Investigations & Citations parity", () => {
  it("renders chart, tab counts, multi-facet filters, expandable alert labels, and CSV builder on /investigations", async () => {
    const { user } = renderApp("/investigations", "admin");

    // Tab counts on Investigations and Alerts (populated once queries resolve)
    const invTab = await screen.findByRole("tab", { name: /Investigations/i });
    const alertsTab = screen.getByRole("tab", { name: /Alerts/i });
    await waitFor(() => {
      expect(invTab.textContent).toMatch(/Investigations\s*\d+/);
      expect(alertsTab.textContent).toMatch(/Alerts\s*\d+/);
    });

    // Time range picker buttons
    expect(screen.getByRole("button", { name: "24h" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "7d" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "30d" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Custom" }));
    expect(screen.getByLabelText("Start date")).toBeInTheDocument();
    expect(screen.getByLabelText("End date")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "30d" }));

    // Interactive bar chart: click a bar to filter by day, then clear
    const chartSection = screen.getByRole("region", { name: /Investigations over time/i });
    const bars = within(chartSection).getAllByRole("button");
    expect(bars.length).toBeGreaterThan(0);
    await user.click(bars[bars.length - 1]!);
    expect(screen.getByRole("button", { name: /Clear day filter/i })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Clear day filter/i }));

    // Multi-facet filters + search
    await user.selectOptions(screen.getByLabelText("Filter by status"), "running");
    expect(await screen.findByText(/OrderQueueBacklog/)).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Filter by status"), "all");

    await user.type(screen.getByLabelText("Search investigations"), "Stale prices");
    expect(await screen.findByText(/Stale prices for supplier northwind/)).toBeInTheDocument();

    // Expandable row reveals alert labels (source, namespace, cluster, rule_id)
    const expandBtn = screen.getAllByRole("button", { name: /Expand labels for/i })[0]!;
    await user.click(expandBtn);
    expect(screen.getByText("namespace")).toBeInTheDocument();
    expect(screen.getByText("cluster")).toBeInTheDocument();
    expect(screen.getByText("rule_id")).toBeInTheDocument();

    // CSV export helper
    const sample: EnrichedInvestigation = {
      id: "inv-1",
      title: 'Stale "prices", check',
      service: "orders-sync",
      status: "completed",
      source: "alert",
      started_by: { id: "worker", email: "worker@cinipal.local" },
      created_at: "2026-12-25T10:00:00Z",
      closed_at: "2026-12-25T10:05:00Z",
      alert_id: "alert-1",
      severity: "critical",
      depth_mode: "default",
      alert_labels: {
        source: "grafana",
        namespace: "prod-orders",
        cluster: "eu-west-1a",
        rule_id: "stale-prices",
      },
    };
    const csv = buildInvestigationsCsv([sample]);
    expect(csv).toContain("id,title,service,status,severity,depth_mode,source");
    expect(csv).toContain('"Stale ""prices"", check"');
    expect(csv).toContain("prod-orders,eu-west-1a,stale-prices");
  });

  it("supports Composer depth mode, reference time/timezone, skills, and quick-fill prompts", async () => {
    const { user } = renderApp("/investigations", "admin");

    const textarea = (await screen.findByLabelText("Question or pasted incident")) as HTMLTextAreaElement;

    // Toggle Lightning depth mode
    const lightningBtn = screen.getByRole("button", { name: "Lightning" });
    await user.click(lightningBtn);
    expect(lightningBtn).toHaveAttribute("aria-pressed", "true");

    // Reference time & timezone
    await user.selectOptions(screen.getByLabelText("Timezone"), "America/New_York");
    expect((screen.getByLabelText("Timezone") as HTMLSelectElement).value).toBe("America/New_York");

    // Attach skill chip
    const skillBtn = screen.getByRole("button", { name: /Redis Lock Check/i });
    await user.click(skillBtn);
    expect(skillBtn).toHaveAttribute("aria-pressed", "true");

    // Quick-fill from Recent Escalations
    const quickFillBtn = screen.getByRole("button", { name: /OrderQueueBacklog/i });
    await user.click(quickFillBtn);
    expect(textarea.value).toContain("OrderQueueBacklog");
  });

  it("renders live streaming agents, in-thread action approval, and steer applied feedback on running inv-1007", async () => {
    const { user } = renderApp("/investigations/inv-1007", "admin");

    // Live streaming + Parallel Agent Activity
    expect(await screen.findByLabelText("Live streaming progress")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Parallel Agent Activity/i })).toBeInTheDocument();
    expect(screen.getByText("Metrics Agent")).toBeInTheDocument();
    expect(screen.getByText("Logs Agent")).toBeInTheDocument();

    // In-thread Action Approval card
    expect(screen.getByRole("region", { name: /Action approval: Restart orders-sync queue consumer/i })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Approve" }));
    await waitFor(() => {
      expect(screen.getAllByText(/approved/i).length).toBeGreaterThan(0);
    });

    // Steer applied-state feedback
    await user.type(screen.getByLabelText("Steer message"), "Check consumer rebalance timeout");
    await user.click(screen.getByRole("button", { name: "Steer" }));
    expect(await screen.findByText("Applied", {}, { timeout: 3000 })).toBeInTheDocument();
  });

  it("renders structured RCA with tables/charts, triage & escalation, follow-ups, compare, postmortem, issue tracking, and saved notes on inv-1006", async () => {
    const { user } = renderApp("/investigations/inv-1006", "admin");

    // Confidence badge + Markdown table & inline chart
    expect(await screen.findByText(/94% confidence/i)).toBeInTheDocument();
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getByRole("figure", { name: /Price age/i })).toBeInTheDocument();

    // Hoverable citation preview trigger
    const citationLink = screen.getByRole("link", { name: "[1]" });
    await user.hover(citationLink);
    expect(await screen.findByRole("tooltip")).toBeInTheDocument();

    // Triage banner + Escalation decision card
    expect(screen.getByLabelText("Triage result")).toBeInTheDocument();
    expect(screen.getByLabelText("Escalation decision")).toBeInTheDocument();
    const helpfulBtn = screen.getByRole("button", { name: "Helpful" });
    await user.click(helpfulBtn);
    await waitFor(() => {
      expect(helpfulBtn).toHaveAttribute("aria-pressed", "true");
    });

    // Real persisted follow-up Q&A via /followups + teammate @-mention
    await user.click(screen.getByRole("button", { name: "@orders-oncall" }));
    await user.type(screen.getByLabelText("Follow-up question"), "Did cache hit ratio recover?");
    await user.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByText(/Based on the .* collected evidence items/i)).toBeInTheDocument();

    // Track as issue (creates a real /issues/:id record and supports Unlink)
    await user.click(screen.getByRole("button", { name: "Track as issue" }));
    const issueLink = await screen.findByRole("link", { name: /Tracked: ISS-\d+/ });
    expect(issueLink).toHaveAttribute("href", expect.stringMatching(/^\/issues\//));
    await user.click(screen.getByRole("button", { name: "Unlink" }));
    expect(await screen.findByRole("button", { name: "Track as issue" })).toBeInTheDocument();

    // Postmortem draft modal
    await user.click(screen.getByRole("button", { name: "Postmortem draft" }));
    expect(await screen.findByRole("dialog", { name: /Postmortem:/i })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Close" }));

    // Compare runs modal
    await user.click(screen.getByRole("button", { name: "Compare runs" }));
    expect(await screen.findByRole("dialog", { name: /Compare investigation runs/i })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Close" }));

    // Saved feedback note displays cleanly
    await user.click(screen.getByRole("button", { name: "Thumbs up" }));
    await user.click(await screen.findByRole("button", { name: "Add feedback note" }));
    await user.type(screen.getByLabelText("Feedback note"), "Pinpointed deploy #4182 immediately");
    await user.click(screen.getByRole("button", { name: "Save note" }));
    expect(await screen.findByText(/Pinpointed deploy #4182 immediately/)).toBeInTheDocument();

    // Unified timeline filter
    const timelineRegion = screen.getByRole("region", { name: /Timeline \+ Evidence \+ Actions/i });
    expect(within(timelineRegion).getByRole("button", { name: "Evidence" })).toBeInTheDocument();
    await user.click(within(timelineRegion).getByRole("button", { name: "Actions" }));
  });

  it("renders Prometheus SVG sparkline chart and external link on /citations/cit-2", async () => {
    renderApp("/citations/cit-2", "admin");
    expect(await screen.findByRole("heading", { name: /Prometheus metric series/i })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /Prometheus sparkline/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Open in Prometheus Explore/i })).toHaveAttribute(
      "target",
      "_blank",
    );
  });

  it("renders Loki log lines, level filter, and external link on /citations/cit-1", async () => {
    const { user } = renderApp("/citations/cit-1", "admin");
    expect(await screen.findByRole("heading", { name: /Loki log lines/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Open in Loki Explore/i })).toHaveAttribute("target", "_blank");
    await user.click(screen.getByRole("button", { name: "ERROR" }));
    expect(screen.getAllByText("ERROR").length).toBeGreaterThanOrEqual(2);
  });
});
