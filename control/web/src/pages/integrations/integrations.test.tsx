import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { ApiError } from "../../api/client";
import {
  type Connection,
  createConnection,
  listConnections,
  revokeConnection,
  rotateConnection,
  testConnection,
} from "../../api/connections";
import { signInAs } from "../../mocks/accounts";
import { db } from "../../mocks/db";
import { renderApp } from "../../test/render";
import { server } from "../../test/setup";

const statusOf = (call: Promise<unknown>) =>
  call.then(
    () => 200,
    (error: ApiError) => error.status,
  );

describe("Integrations setup page (M04-15)", () => {
  it("lets an org admin connect local Grafana, run a read-only test, and never exposes saved tokens", async () => {
    const secret = "glsa_live_super_secret_token_42";
    const { user } = renderApp("/integrations", "admin");

    expect(await screen.findByRole("heading", { name: "Integrations" })).toBeVisible();
    expect(await screen.findByRole("article", { name: "Grafana connection" })).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Connect Grafana" }));
    const nameInput = screen.getByLabelText("Connection name");
    const urlInput = screen.getByLabelText("Grafana URL");
    const tokenInput = screen.getByLabelText("Service account token");
    expect(tokenInput).toHaveAttribute("type", "password");

    await user.clear(nameInput);
    await user.type(nameInput, "Local Demo Grafana");
    await user.clear(urlInput);
    await user.type(urlInput, "http://localhost:3000");
    await user.type(tokenInput, secret);
    await user.click(screen.getByRole("button", { name: "Connect and verify" }));

    expect(await screen.findByText(/Connected Local Demo Grafana/)).toBeVisible();
    const card = await screen.findByRole("article", { name: "Local Demo Grafana connection" });
    expect(within(card).getByText("Read-only")).toBeVisible();
    expect(within(card).getByText("Healthy")).toBeVisible();
    expect(document.body.textContent).not.toContain(secret);

    await user.click(within(card).getByRole("button", { name: "Test" }));
    expect(await within(card).findByText(/Read-only test passed/)).toBeVisible();
    expect(document.body.textContent).not.toContain(secret);

    const listed = await listConnections();
    expect(JSON.stringify(listed)).not.toContain(secret);
  });

  it("shows a redacted error on failed connect and leaves existing working connections intact", async () => {
    const badSecret = "glsa_bad_token_999";
    const { user } = renderApp("/integrations", "admin");
    await screen.findByRole("article", { name: "Grafana connection" });
    const countBefore = db.connections.length;

    await user.click(screen.getByRole("button", { name: "Connect Grafana" }));
    await user.type(screen.getByLabelText("Service account token"), badSecret);
    await user.click(screen.getByRole("button", { name: "Connect and verify" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Grafana refused the token (401).");
    expect(alert).toHaveTextContent("Existing working connections were left unchanged.");
    expect(document.body.textContent).not.toContain(badSecret);
    expect(db.connections).toHaveLength(countBefore);

    const existingCard = screen.getByRole("article", { name: "Grafana connection" });
    expect(within(existingCard).getByText("Healthy")).toBeVisible();
  });

  it("keeps an existing working connection intact after a failed rotation and heals on valid rotation", async () => {
    const badSecret = "glsa_bad_rotation_777";
    const goodSecret = "glsa_good_rotation_888";
    const { user } = renderApp("/integrations", "admin");

    const grafanaCard = await screen.findByRole("article", { name: "Grafana connection" });
    await user.click(within(grafanaCard).getByRole("button", { name: "Rotate token" }));
    await user.type(within(grafanaCard).getByLabelText("New token for Grafana"), badSecret);
    await user.click(within(grafanaCard).getByRole("button", { name: "Rotate and verify" }));

    const alert = await within(grafanaCard).findByRole("alert");
    expect(alert).toHaveTextContent("Grafana refused the token (401).");
    expect(alert).toHaveTextContent("Existing connection remains intact.");
    expect(within(grafanaCard).getByText("Healthy")).toBeVisible();
    expect(document.body.textContent).not.toContain(badSecret);

    // Now rotate a failed connection (Sentry) with a valid token and confirm it becomes Healthy.
    const sentryCard = screen.getByRole("article", { name: "Sentry connection" });
    expect(within(sentryCard).getByText("Failed")).toBeVisible();
    expect(within(sentryCard).getByText("The token was refused (401).")).toBeVisible();

    await user.click(within(sentryCard).getByRole("button", { name: "Rotate token" }));
    await user.type(within(sentryCard).getByLabelText("New token for Sentry"), goodSecret);
    await user.click(within(sentryCard).getByRole("button", { name: "Rotate and verify" }));

    await waitFor(() => expect(within(sentryCard).getByText("Healthy")).toBeVisible());
    expect(within(sentryCard).getByText(/Credential rotated and verified/)).toBeVisible();
    expect(document.body.textContent).not.toContain(goodSecret);
  });

  it("refreshes a stale connection via test and blocks queries after revocation", async () => {
    const { user } = renderApp("/integrations", "admin");

    const githubCard = await screen.findByRole("article", { name: "GitHub connection" });
    expect(within(githubCard).getByText("Stale")).toBeVisible();
    await user.click(within(githubCard).getByRole("button", { name: "Test" }));
    await waitFor(() => expect(within(githubCard).getByText("Healthy")).toBeVisible());

    await user.click(within(githubCard).getByRole("button", { name: "Revoke" }));
    expect(within(githubCard).getByText(/Active queries will stop working immediately/)).toBeVisible();
    await user.click(within(githubCard).getByRole("button", { name: "Confirm revoke" }));

    await waitFor(() => expect(within(githubCard).getByText("Revoked")).toBeVisible());
    expect(within(githubCard).getByRole("button", { name: "Test" })).toBeDisabled();
    expect(within(githubCard).getByRole("button", { name: "Rotate token" })).toBeDisabled();
    expect(within(githubCard).queryByRole("button", { name: "Revoke" })).not.toBeInTheDocument();

    expect(await statusOf(testConnection("conn-2"))).toBe(409);
    expect(await statusOf(rotateConnection("conn-2", "glsa_after_revoke"))).toBe(409);
  });

  it("hides setup actions from non-admins and blocks direct setup API calls with 403", async () => {
    renderApp("/integrations", "member");

    expect(await screen.findByRole("heading", { name: "Integrations" })).toBeVisible();
    expect(screen.getByText(/Only organization admins can connect, test, rotate, or revoke/)).toBeVisible();
    expect(await screen.findByRole("article", { name: "Grafana connection" })).toBeVisible();

    expect(screen.queryByRole("button", { name: "Connect Grafana" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Test" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Rotate token" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Revoke" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Available adapters" })).not.toBeInTheDocument();

    signInAs("member");
    expect(
      await statusOf(
        createConnection({
          vendor: "grafana",
          name: "Member Grafana",
          url: "http://localhost:3000",
          token: "glsa_member_attempt",
        }),
      ),
    ).toBe(403);
    expect(await statusOf(testConnection("conn-1"))).toBe(403);
    expect(await statusOf(rotateConnection("conn-1", "glsa_member_rotate"))).toBe(403);
    expect(await statusOf(revokeConnection("conn-1"))).toBe(403);
  });

  it("isolates connections per org so admins cannot view or mutate another org's connections", async () => {
    const foreignConnection = {
      id: "conn-other-org",
      org_id: "00000000-0000-4000-8000-000000000099",
      vendor: "grafana" as const,
      name: "Other Org Grafana",
      url: "https://other-org.grafana.test",
      access: "read_only" as const,
      health: "healthy" as const,
      last_checked_at: new Date().toISOString(),
      last_error: null,
      token: "planted-other-org-secret",
    } as Connection & Record<string, unknown>;
    db.connections.push(foreignConnection);

    renderApp("/integrations", "admin");
    await screen.findByRole("article", { name: "Grafana connection" });
    expect(screen.queryByText("Other Org Grafana")).not.toBeInTheDocument();
    expect(document.body.textContent).not.toContain("planted-other-org-secret");

    signInAs("admin");
    const listed = await listConnections();
    expect(listed.items.map((item) => item.id)).not.toContain("conn-other-org");
    expect(await statusOf(testConnection("conn-other-org"))).toBe(404);
    expect(await statusOf(rotateConnection("conn-other-org", "glsa_hijack"))).toBe(404);
    expect(await statusOf(revokeConnection("conn-other-org"))).toBe(404);
    expect(foreignConnection.health).toBe("healthy");
  });

  it("filters connections by health and handles error and empty states", async () => {
    const { user } = renderApp("/integrations", "admin");
    await screen.findByRole("article", { name: "Grafana connection" });

    const filters = within(screen.getByRole("group", { name: "Filter by health" }));
    await user.click(filters.getByRole("button", { name: /Failed/ }));
    expect(screen.getByRole("article", { name: "Sentry connection" })).toBeVisible();
    expect(screen.queryByRole("article", { name: "Grafana connection" })).not.toBeInTheDocument();

    await user.click(filters.getByRole("button", { name: /Revoked/ }));
    expect(screen.getByText("No revoked integrations")).toBeVisible();

    server.use(
      http.get("/api/v1/connections", () =>
        HttpResponse.json({ error: { code: "internal", message: "Connection store down." } }, { status: 500 }),
      ),
    );
    const { user: user2 } = renderApp("/integrations", "admin");
    const retry = await screen.findByRole("button", { name: "Try again" }, { timeout: 4000 });
    expect(screen.getByRole("alert")).toHaveTextContent("Connection store down.");

    server.use(http.get("/api/v1/connections", () => HttpResponse.json({ items: [], next_cursor: null })));
    await user2.click(retry);
    expect(await screen.findByText("No integrations connected")).toBeVisible();
  });

  it("supports expanded catalog setup (Datadog/PagerDuty/AWS/K8s/Opsgenie), detail drawer, custom MCP, webhooks, and Slack behavior", async () => {
    const { user } = renderApp("/integrations", "admin");
    const grafanaCard = await screen.findByRole("article", { name: "Grafana connection" });

    // Open detail drawer and verify health checks + scopes + test connection.
    await user.click(within(grafanaCard).getByRole("button", { name: "Details" }));
    const drawer = await screen.findByRole("dialog", { name: "Grafana details" });
    expect(within(drawer).getByText("Health checks")).toBeVisible();
    expect(within(drawer).getByText("datasources:read")).toBeVisible();
    await user.click(within(drawer).getByRole("button", { name: "Run test connection" }));
    expect(await within(drawer).findByText(/All read-only health probes passed/)).toBeVisible();
    await user.click(within(drawer).getByRole("button", { name: "Close" }));

    // Expanded catalog includes Datadog, PagerDuty, AWS, Kubernetes, Opsgenie.
    expect(screen.getByRole("button", { name: "Configure Datadog" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Configure PagerDuty" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Configure AWS" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Configure Kubernetes" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Configure Opsgenie" })).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Configure PagerDuty" }));
    expect(await screen.findByRole("heading", { name: "Connect PagerDuty" })).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Cancel" }));

    // Custom MCP, Alert webhooks, and Slack channel behavior tabs.
    expect(await screen.findByText("internal-runbooks-mcp")).toBeVisible();
    await user.click(screen.getByRole("tab", { name: "Alert webhooks" }));
    expect(await screen.findByText("Grafana Alertmanager Primary")).toBeVisible();
    await user.click(screen.getByRole("tab", { name: "Slack channel behavior" }));
    expect(await screen.findByLabelText("Incident channel prefix")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Save Slack behavior" }));
    expect(await screen.findByText("Slack channel behavior saved")).toBeVisible();
  });

  it("filters and configures the 26-vendor connector catalog across monitoring, observability, chat, incident, and ticketing", async () => {
    const { user } = renderApp("/integrations", "admin");
    expect(await screen.findByRole("heading", { name: "Available adapters (26)" })).toBeVisible();

    // Filter by ChatOps category
    const categoryGroup = screen.getByRole("group", { name: "Filter adapters by category" });
    await user.click(within(categoryGroup).getByRole("button", { name: "ChatOps" }));
    expect(screen.getByRole("button", { name: "Configure Microsoft Teams" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Configure Discord" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Configure Mattermost" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Configure Prometheus" })).not.toBeInTheDocument();

    // Search for Prometheus across All categories
    await user.click(within(categoryGroup).getByRole("button", { name: "All" }));
    const search = screen.getByRole("searchbox", { name: "Search adapters" });
    await user.type(search, "Prometheus");
    expect(screen.getByRole("button", { name: "Configure Prometheus" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Configure Discord" })).not.toBeInTheDocument();

    // Configure Prometheus end-to-end
    await user.click(screen.getByRole("button", { name: "Configure Prometheus" }));
    expect(await screen.findByRole("heading", { name: "Connect Prometheus" })).toBeVisible();
    await user.type(screen.getByLabelText("Bearer token"), "prom_live_valid_token");
    await user.click(screen.getByRole("button", { name: "Connect and verify" }));
    expect(await screen.findByText(/Connected Prometheus Prod/)).toBeVisible();
  });

  it("supports M05-02 webhook setup: one-time token display, rotate, health check, and Incident Channels create webhook", async () => {
    const { user } = renderApp("/integrations", "admin");
    expect(await screen.findByText("internal-runbooks-mcp")).toBeVisible();

    // Incident Channels tab exposes Create webhook action (REQ-WEB-054) that pre-selects auto-join webhook.
    await user.click(screen.getByRole("tab", { name: "Slack channel behavior" }));
    await user.click(await screen.findByRole("button", { name: "Create webhook" }));
    expect(screen.getByRole("tabpanel", { name: "Alert webhooks" })).toBeVisible();
    expect(screen.getByLabelText("Alert source")).toHaveValue("incident_channel");

    // Create an incident channel auto-join webhook and verify the one-time token banner.
    await user.type(screen.getByLabelText("Endpoint name"), "Incident Auto-Join");
    await user.click(screen.getByRole("button", { name: "Create webhook" }));

    const tokenBanner = await screen.findByRole("region", { name: "One-time webhook token" });
    const firstToken = within(tokenBanner).getByTestId("webhook-once-token").textContent ?? "";
    expect(firstToken.length).toBeGreaterThan(20);
    expect(within(tokenBanner).getByText(/\/hooks\/channels\//)).toBeVisible();
    await user.click(within(tokenBanner).getByRole("button", { name: "Dismiss token" }));
    expect(screen.queryByRole("region", { name: "One-time webhook token" })).not.toBeInTheDocument();

    // Rotate token on the newly created webhook -> shows a different one-time token.
    const row = screen.getByText("Incident Auto-Join").closest(".integrations-ops-row") as HTMLElement;
    await user.click(within(row).getByRole("button", { name: "Rotate token" }));
    const rotatedBanner = await screen.findByRole("region", { name: "One-time webhook token" });
    const secondToken = within(rotatedBanner).getByTestId("webhook-once-token").textContent ?? "";
    expect(secondToken).not.toBe(firstToken);
    await user.click(within(rotatedBanner).getByRole("button", { name: "Dismiss token" }));

    // Run template health check: missing `time` reports error naming `time`, valid payload passes.
    await user.click(within(row).getByRole("button", { name: "Test" }));
    const payloadBox = within(row).getByLabelText("Sample JSON payload");
    await user.clear(payloadBox);
    await user.click(payloadBox);
    await user.paste('{"id":"a1","action":"fire"}');
    await user.click(within(row).getByRole("button", { name: "Run health check" }));
    expect(await within(row).findByText(/Missing or invalid required field: time/)).toBeVisible();

    await user.clear(payloadBox);
    await user.click(payloadBox);
    await user.paste('{"id":"a1","time":"2026-12-25T10:00:00Z","action":"fire"}');
    await user.click(within(row).getByRole("button", { name: "Run health check" }));
    expect(await within(row).findByText(/Health check passed/)).toBeVisible();
  });
});
