import { api } from "../../api/client";
import type {
  ActionProposal,
  EnrichedInvestigation,
  EscalationDecision,
  FollowUpItem,
  ParityStartInvestigation,
  PostmortemDraft,
  TrackedIssue,
  TriageResult,
} from "./types";

const BASE = "/api/v1/investigations";

export const startInvestigationWithOptions = (body: ParityStartInvestigation) =>
  api.post<EnrichedInvestigation>(BASE, body);

export const postFollowUp = (
  id: string,
  body: { question: string; request_key?: string; asked_by?: string; selection_quote?: string | null; mentions?: string[] },
) => api.post<FollowUpItem>(`${BASE}/${id}/followups`, body);

export const decideActionProposal = (
  id: string,
  proposalId: string,
  decision: "approve" | "reject" | "always_allow",
) => api.post<ActionProposal>(`${BASE}/${id}/actions/${proposalId}`, { decision });

export const continueTriageInvestigation = (id: string) =>
  api.post<{ triage: TriageResult; investigation: EnrichedInvestigation }>(`${BASE}/${id}/triage/continue`);

export const sendEscalationFeedback = (id: string, value: "helpful" | "noisy") =>
  api.post<EscalationDecision>(`${BASE}/${id}/escalation/feedback`, { value });

export const trackInvestigationIssue = (id: string) =>
  api.post<TrackedIssue>(`${BASE}/${id}/issue`);

export const unlinkInvestigationIssue = (id: string) =>
  api.post<{ unlinked: boolean }>(`${BASE}/${id}/issue/unlink`);

export const generatePostmortemDraft = (id: string) =>
  api.post<PostmortemDraft>(`${BASE}/${id}/postmortem`);
