import { api } from "../../api/client";

export interface SettingsChannelBinding {
  id: string;
  channel: string;
  service_scope: string;
  routing_mode: "auto_investigate" | "triage_only" | "ask_only";
  post_runbook_draft: boolean;
  enabled: boolean;
}

export interface ChannelManagementSettings {
  workspace_name: string;
  socket_mode_status: "connected" | "degraded";
  incident_prefix: string;
  default_hub_channel: string;
  auto_archive_after_hours: number;
  invite_oncall_automatically: boolean;
  bindings: SettingsChannelBinding[];
}

export interface ConnectorGatewaySummary {
  gateway_version: string;
  egress_mode: string;
  credential_vault: string;
  rotation_cadence_days: number;
  write_gate_enforced: boolean;
  active_tunnels: {
    id: string;
    name: string;
    region: string;
    status: "online" | "degraded";
    latency_ms: number;
  }[];
}

export const getChannelSettings = () => api.get<ChannelManagementSettings>("/api/v1/settings/channels");

export const saveChannelSettings = (body: ChannelManagementSettings) =>
  api.put<ChannelManagementSettings>("/api/v1/settings/channels", body);

export const getConnectorGateway = () => api.get<ConnectorGatewaySummary>("/api/v1/settings/connectors/gateway");
