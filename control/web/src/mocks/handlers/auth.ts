import { http, HttpResponse } from "msw";
import type { Providers } from "../../api/auth";
import { ensureCsrfCookie, signOutMock, toMe } from "../accounts";
import { MOCK_PROVIDER_PATH } from "../MockProviderPage";
import { route } from "../http";

export const handlers = [
  http.get("/auth/providers", () => {
    ensureCsrfCookie();
    const answer: Providers = {
      oidc: { enabled: true, login_url: MOCK_PROVIDER_PATH, problem: null },
      local: { enabled: false },
    };
    return HttpResponse.json(answer);
  }),
  route("get", "/auth/me", {}, ({ me }) => toMe(me)),
  http.post("/auth/logout", () => {
    signOutMock();
    return new HttpResponse(null, { status: 204 });
  }),
];
