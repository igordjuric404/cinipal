import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { ACCOUNTS } from "../../mocks/accounts";
import { renderApp } from "../../test/render";
import { server } from "../../test/setup";
import { citationLinkProps } from "./ReportMarkdown";

describe("Investigation run view (M04-11)", () => {
  it("renders theories, evidence trail and report with new-tab citation links for a completed investigation", async () => {
    renderApp("/investigations/inv-1006", "member");

    expect(await screen.findByRole("heading", { name: "Stale prices for supplier northwind" })).toBeVisible();
    expect(screen.getByText("Completed")).toBeVisible();

    const theories = screen.getByRole("region", { name: /Theories/ });
    expect(within(theories).getByText("The price cache was not rebuilt")).toBeVisible();
    expect(within(theories).getByText("Confirmed")).toBeVisible();
    expect(within(theories).getByText("The supplier feed is down")).toBeVisible();
    expect(within(theories).getByText("Ruled out")).toBeVisible();

    const evidence = screen.getByRole("region", { name: /Evidence trail/ });
    expect(within(evidence).getByText("Price age reached 47 minutes; the limit is 15")).toBeVisible();
    expect(within(evidence).getByText('max(price_age_seconds{supplier="northwind"}) / 60')).toBeVisible();
    expect(within(evidence).getByText("The cache rebuild failed at the last deploy")).toBeVisible();

    const report = screen.getByRole("region", { name: "Report" });
    expect(within(report).getByText(/was not rebuilt after the last deploy/)).toBeVisible();
    expect(within(report).getByText("Rebuild the price cache.")).toBeVisible();

    const citationLinks = within(report).getAllByRole("link");
    expect(citationLinks.length).toBeGreaterThanOrEqual(4);
    for (const link of citationLinks) {
      expect(link).toHaveAttribute("target", "_blank");
      expect(link).toHaveAttribute("rel", "noopener noreferrer");
      expect(link.getAttribute("href")).toMatch(/^\/citations\/cit-[12]$/);
    }

    const inlineOne = within(report).getByRole("link", { name: "[1]" });
    expect(inlineOne).toHaveAttribute("href", "/citations/cit-1");
    expect(inlineOne).toHaveAttribute("target", "_blank");
    expect(inlineOne).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("builds safe new-tab citation link attributes", () => {
    expect(citationLinkProps({ id: "cit-1", label: "1", title: "Cache rebuild failure" })).toEqual({
      href: "/citations/cit-1",
      target: "_blank",
      rel: "noopener noreferrer",
      title: "Cache rebuild failure",
    });
  });

  it("steers a running investigation, hides steer on completed runs, and surfaces 409 conflicts", async () => {
    const { user } = renderApp("/investigations/inv-1007", "admin");

    expect(await screen.findByRole("heading", { name: "Order queue backlog keeps growing" })).toBeVisible();
    const steerSection = screen.getByRole("region", { name: "Steer" });
    const input = within(steerSection).getByLabelText("Steer message");
    await user.type(input, "Check consumer group lag");
    await user.click(within(steerSection).getByRole("button", { name: "Steer" }));

    expect(await within(steerSection).findByText("Check consumer group lag")).toBeVisible();
    expect(within(steerSection).getByText("Queued")).toBeVisible();

    server.use(
      http.post("/api/v1/investigations/inv-1007/steer", () =>
        HttpResponse.json(
          { error: { code: "conflict", message: "No turn is running, so there is nothing to steer." } },
          { status: 409 },
        ),
      ),
    );
    await user.type(input, "Too late");
    await user.click(within(steerSection).getByRole("button", { name: "Steer" }));
    expect(await within(steerSection).findByRole("alert")).toHaveTextContent("No turn is running");
  });

  it("does not show an active Steer form on a completed investigation and allows @-mention follow-ups", async () => {
    const { user } = renderApp("/investigations/inv-1006", "member");

    expect(await screen.findByRole("heading", { name: "Stale prices for supplier northwind" })).toBeVisible();
    const steerSection = screen.getByRole("region", { name: "Steer" });
    expect(within(steerSection).queryByRole("button", { name: "Steer" })).not.toBeInTheDocument();
    expect(within(steerSection).getByText(/while an investigation turn is running/i)).toBeVisible();

    const followUp = screen.getByRole("region", { name: "@-mention" });
    await user.type(within(followUp).getByLabelText("Follow-up question"), "Did any other supplier go stale?");
    await user.click(within(followUp).getByRole("button", { name: "Ask" }));

    expect(await within(followUp).findByText("Did any other supplier go stale?")).toBeVisible();
    expect(within(followUp).getByText("Queued")).toBeVisible();
  });

  it("opens the report ⋯ menu with Reinvestigate alert as first default item and starts a new run", async () => {
    const { router, user } = renderApp("/investigations/inv-1006", "member");

    expect(await screen.findByRole("heading", { name: "Stale prices for supplier northwind" })).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Report menu" }));

    const menu = screen.getByRole("menu", { name: "Report actions" });
    const items = within(menu).getAllByRole("menuitem");
    expect(items[0]).toHaveTextContent("Reinvestigate alert");
    expect(items[0]).toHaveTextContent("Default");

    await user.click(items[0]!);

    expect(await screen.findByText("Started a new investigation from the previous run.")).toBeVisible();
    expect(router.state.location.pathname).toMatch(/^\/investigations\/inv-\d+$/);
    expect(router.state.location.pathname).not.toBe("/investigations/inv-1006");
    expect(screen.getByText("Parent investigation")).toBeVisible();
    expect(screen.getByText("Reinvestigation of")).toBeVisible();
    expect(screen.getAllByRole("link", { name: "inv-1006" }).length).toBeGreaterThanOrEqual(2);
  });

  it("updates thumbs up and down feedback in place", async () => {
    const { user } = renderApp("/investigations/inv-1006", "member");

    expect(await screen.findByRole("heading", { name: "Stale prices for supplier northwind" })).toBeVisible();
    const up = screen.getByRole("button", { name: "Thumbs up" });
    const down = screen.getByRole("button", { name: "Thumbs down" });

    expect(up).toHaveAttribute("aria-pressed", "true");
    expect(down).toHaveAttribute("aria-pressed", "false");

    await user.click(down);
    expect(await screen.findByText("Marked not helpful.")).toBeVisible();
    expect(down).toHaveAttribute("aria-pressed", "true");
    expect(up).toHaveAttribute("aria-pressed", "false");

    await user.click(screen.getByRole("button", { name: "Add feedback note" }));
    await user.type(screen.getByLabelText("Feedback note"), "Missed the deploy SHA");
    await user.click(screen.getByRole("button", { name: "Save note" }));
    expect(await screen.findByText("Feedback note saved.")).toBeVisible();
  });

  it("hides Steer, @-mention, Report menu and feedback buttons without investigations.run", async () => {
    server.use(
      http.get("/auth/me", () =>
        HttpResponse.json({
          user: { id: ACCOUNTS.member.id, email: ACCOUNTS.member.email },
          org_id: "00000000-0000-4000-8000-000000000001",
          role: "member",
          permissions: ["investigations.read_own"],
          expires_at: new Date(Date.now() + 30 * 60_000).toISOString(),
        }),
      ),
    );

    renderApp("/investigations/inv-1006", "member");

    expect(await screen.findByRole("heading", { name: "Stale prices for supplier northwind" })).toBeVisible();
    expect(screen.getByRole("region", { name: "Report" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Thumbs up" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Thumbs down" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Report menu" })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Steer" })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "@-mention" })).not.toBeInTheDocument();
  });

  it("shows not found when visibility denies access (404)", async () => {
    renderApp("/investigations/inv-1004", "member");
    expect(await screen.findByText("Investigation not found")).toBeVisible();
    expect(screen.getByRole("link", { name: "Back to Investigations" })).toHaveAttribute("href", "/investigations");
  });
});

describe("Citation route (/citations/:id)", () => {
  it("displays stored query text, result hash and investigation link", async () => {
    renderApp("/citations/cit-1", "member");

    expect(await screen.findByRole("heading", { name: "The cache rebuild failed at the last deploy" })).toBeVisible();
    expect(screen.getByText('{service_name="orders-sync"} |= "price cache"')).toBeVisible();
    expect(screen.getByText("9f2c41d07ab3e6685c1f")).toBeVisible();
    expect(screen.getByRole("link", { name: "inv-1006" })).toHaveAttribute("href", "/investigations/inv-1006");
  });

  it("shows not found for a missing or unauthorized citation", async () => {
    renderApp("/citations/cit-missing", "member");
    expect(await screen.findByText("Citation not found")).toBeVisible();
  });
});
