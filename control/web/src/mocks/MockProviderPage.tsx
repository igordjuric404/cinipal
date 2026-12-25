import { useQueryClient } from "@tanstack/react-query";
import { useNavigate, useSearchParams } from "react-router";
import { SESSION_KEY } from "../auth/session";
import { localPath } from "../auth/SignInPage";
import { type AccountName, ACCOUNTS, signInAs } from "./accounts";

export const MOCK_PROVIDER_PATH = "/mock/identity-provider";

/** Stands in for the organization's identity provider when the app runs on mock data. */
export function MockProviderPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const client = useQueryClient();

  const choose = async (name: AccountName) => {
    signInAs(name);
    await client.resetQueries({ queryKey: SESSION_KEY });
    await navigate(localPath(params.get("return_to")), { replace: true });
  };

  return (
    <main className="sign-in">
      <div className="sign-in-panel">
        <p className="mock-flag">Mock sign-in provider</p>
        <h1>Choose an account</h1>
        <button type="button" className="button wide" onClick={() => void choose("admin")}>
          {ACCOUNTS.admin.email} (Admin)
        </button>
        <button type="button" className="button wide" onClick={() => void choose("member")}>
          {ACCOUNTS.member.email} (Member)
        </button>
      </div>
    </main>
  );
}
