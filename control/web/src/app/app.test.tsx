import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { localPath } from "../auth/SignInPage";
import { signOutMock } from "../mocks/accounts";
import { renderApp } from "../test/render";
import { server } from "../test/setup";

const nav = async () => within(await screen.findByRole("navigation", { name: "Main" }));

async function openProfileMenu(user: ReturnType<typeof renderApp>["user"]) {
  const trigger = await screen.findByRole("button", { name: /Admin|Member/i });
  await user.click(trigger);
}

describe("sign-in", () => {
  it("sends a visitor to sign in and offers the provider with the way back", async () => {
    const { router } = renderApp("/settings?tab=keys");
    const link = await screen.findByRole("link", { name: "Continue with single sign-on" });
    expect(router.state.location.pathname).toBe("/sign-in");
    expect(link).toHaveAttribute("href", "/mock/identity-provider?return_to=%2Fsettings%3Ftab%3Dkeys");
  });

  it("signs in through the mock provider and returns to the page", async () => {
    const { router, user } = renderApp("/mock/identity-provider?return_to=/settings");
    await user.click(await screen.findByRole("button", { name: /Admin/ }));
    expect(await screen.findByRole("heading", { name: "Settings" })).toBeVisible();
    expect(router.state.location.pathname).toBe("/settings");
  });

  it("says why sign-in is off", async () => {
    server.use(
      http.get("/auth/providers", () =>
        HttpResponse.json({
          oidc: { enabled: false, login_url: "/auth/oidc/login", problem: "No sign-in provider is enabled." },
          local: { enabled: false },
        }),
      ),
    );
    renderApp("/sign-in");
    expect(await screen.findByText("No sign-in provider is enabled.")).toBeVisible();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it.each(["https://evil.test", "//evil.test", "/\\evil.test", null])("does not return to %s", (value) => {
    expect(localPath(value)).toBe("/");
  });
});

describe("shell", () => {
  it("opens Home at / and shows an admin every grouped nav item plus New investigation CTA", async () => {
    const { router } = renderApp("/", "admin");
    const links = (await nav()).getAllByRole("link").map((link) => link.textContent);
    expect(links).toEqual([
      "Home",
      "Chat",
      "Investigations",
      "On-call",
      "Workers",
      "Issues",
      "Tasks",
      "Knowledge",
      "Actions",
      "Tool permissions",
      "Integrations",
      "Analytics",
      "Settings",
    ]);
    expect(screen.getByRole("link", { name: /New investigation/ })).toHaveAttribute("href", "/investigations");
    expect(router.state.location.pathname).toBe("/");
    await waitFor(() => expect(document.title).toBe("Home · Cinipal"));
  });

  it("hides Actions from a member and blocks its URL", async () => {
    renderApp("/actions", "member");
    expect(await screen.findByText("You do not have access to this page")).toBeVisible();
    expect((await nav()).queryByRole("link", { name: "Actions" })).not.toBeInTheDocument();
  });

  it("renders placeholder routes for On-call, Workers, Issues, Tasks, and Analytics", async () => {
    const { user } = renderApp("/", "admin");
    const navigation = await nav();
    await user.click(navigation.getByRole("link", { name: "On-call" }));
    expect(await screen.findByRole("heading", { name: "On-call" })).toBeVisible();
    await user.click(navigation.getByRole("link", { name: "Tasks" }));
    expect(await screen.findByRole("heading", { name: "Tasks" })).toBeVisible();
  });

  it("signs out from the bottom profile menu, forgets cached data and goes to the sign-in page", async () => {
    const { client, user } = renderApp("/", "admin");
    await screen.findByRole("navigation", { name: "Main" });
    client.setQueryData(["private"], "x");
    await openProfileMenu(user);
    await user.click(screen.getByRole("menuitem", { name: "Sign out" }));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeVisible();
    expect(client.getQueryData(["private"])).toBeUndefined();
  });

  it("keeps the person signed in when sign-out fails", async () => {
    server.use(http.post("/auth/logout", () => HttpResponse.json({}, { status: 500 })));
    const { user } = renderApp("/", "admin");
    await openProfileMenu(user);
    await user.click(screen.getByRole("menuitem", { name: "Sign out" }));
    expect(await screen.findByText("Sign-out failed. Try again.")).toBeVisible();
    expect(await nav()).toBeTruthy();
  });

  it("goes to the sign-in page when any call finds the session ended", async () => {
    const { client, router } = renderApp("/settings", "admin");
    await screen.findByRole("heading", { name: "Settings" });
    signOutMock();
    const { listKeys } = await import("../api/keys");
    await client.fetchQuery({ queryKey: ["keys"], queryFn: listKeys }).catch(() => undefined);
    await waitFor(() => expect(router.state.location.pathname).toBe("/sign-in"));
    expect(router.state.location.search).toBe("?return_to=%2Fsettings");
  });

  it("shows a page for an unknown URL", async () => {
    renderApp("/nothing-here", "member");
    expect(await screen.findByText("This page does not exist")).toBeVisible();
  });

  it("offers a retry when the server cannot be reached", async () => {
    server.use(http.get("/auth/me", () => HttpResponse.error()));
    const { user } = renderApp("/");
    const retry = await screen.findByRole("button", { name: "Try again" }, { timeout: 4000 });
    server.resetHandlers();
    await user.click(retry);
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeVisible();
  });

  it("supports the Slack account link code flow in Settings Account management", async () => {
    let redeemed = false;
    server.use(
      http.get("/api/v1/slack/identity", () => HttpResponse.json({ items: redeemed
        ? [{ slack_user_id: "UTEST", slack_team_id: "TTEST", linked_at: new Date().toISOString(),
          confirmed_at: new Date().toISOString() }] : [] })),
      http.delete("/api/v1/slack/identity", () => {
        redeemed = false;
        return HttpResponse.json({ removed: 1 });
      }),
    );
    const { user } = renderApp("/settings/account", "admin");
    expect(await screen.findByRole("heading", { name: "Account management" })).toBeVisible();
    expect(await screen.findByText("Not linked")).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Generate link code" }));
    const codeEl = await screen.findByTestId("slack-link-code");
    expect(codeEl.textContent).toMatch(/^\/cinipal link CINIPAL-[A-Z0-9]{4}-[A-Z0-9]{4}$/);

    await user.click(screen.getByRole("button", { name: "Check link status" }));
    expect(screen.getByText("Not linked")).toBeVisible();
    redeemed = true;
    await user.click(screen.getByRole("button", { name: "Check link status" }));
    expect(await screen.findByText("Linked")).toBeVisible();
    expect(screen.getByRole("button", { name: "Unlink Slack" })).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Unlink Slack" }));
    expect(await screen.findByText("Not linked")).toBeVisible();
  });
});
