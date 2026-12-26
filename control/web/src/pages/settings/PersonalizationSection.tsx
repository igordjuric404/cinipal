import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useMemo, useState } from "react";
import { getPersonalInstructions, type Preferences, savePersonalInstructions, savePreferences } from "../../api/settings";
import { ErrorNotice, Loading } from "../../ui/states";
import { formatDateTime, listTimezones, PREFERENCES_KEY, usePreferences } from "./time";

const SAMPLE_ISO = "2026-12-25T15:30:00Z";
const INSTRUCTIONS_KEY = ["me", "instructions"] as const;

function PersonalInstructionsForm() {
  const client = useQueryClient();
  const query = useQuery({ queryKey: INSTRUCTIONS_KEY, queryFn: getPersonalInstructions });
  const [draft, setDraft] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: savePersonalInstructions,
    onSuccess: (updated) => {
      client.setQueryData(INSTRUCTIONS_KEY, updated);
      setDraft(null);
    },
  });

  if (query.isPending) return <Loading label="Loading personal instructions" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;
  const value = draft ?? query.data.body;

  return (
    <form className="settings-card settings-form" onSubmit={(event) => {
      event.preventDefault();
      save.mutate(value);
    }}>
      <div className="settings-field">
        <label htmlFor="personal-instructions">Instructions for Cinipal</label>
        <p className="muted" id="personal-instructions-help">
          Apply your preferences to investigations you run in Slack and on the web.
          In Slack channels, channel instructions take precedence.
        </p>
        <textarea
          id="personal-instructions"
          aria-describedby="personal-instructions-help"
          className="settings-select"
          rows={5}
          value={value}
          disabled={save.isPending}
          onChange={(event) => {
            save.reset();
            setDraft(event.target.value);
          }}
        />
      </div>
      {save.isError && <ErrorNotice error={save.error} />}
      <div className="settings-actions">
        <button type="submit" className="button primary" disabled={value === query.data.body || save.isPending}>
          {save.isPending ? "Saving…" : "Save instructions"}
        </button>
        {save.isSuccess && <span className="settings-saved" role="status">Instructions saved</span>}
      </div>
    </form>
  );
}

export function PersonalizationSection() {
  const client = useQueryClient();
  const query = usePreferences();
  const [draft, setDraft] = useState<Preferences | null>(null);
  const [savedNotice, setSavedNotice] = useState(false);

  const current = draft ?? query.data;
  const timezones = useMemo(() => listTimezones(current?.timezone), [current?.timezone]);

  const save = useMutation({
    mutationFn: (body: Preferences) => savePreferences(body),
    onSuccess: (updated) => {
      client.setQueryData(PREFERENCES_KEY, updated);
      setDraft(null);
      setSavedNotice(true);
    },
    onError: () => {
      setSavedNotice(false);
    },
  });

  if (query.isPending) return <Loading label="Loading personalization" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;

  const value = draft ?? query.data;
  const isDirty = value.timezone !== query.data.timezone || value.hour24 !== query.data.hour24;

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(value);
  };

  return (
    <section className="settings-section" aria-labelledby="settings-personalization-heading">
      <div className="settings-section-head">
        <div>
          <h2 id="settings-personalization-heading">Personalization</h2>
          <p className="settings-lead">Choose your investigation and date formatting preferences across Cinipal.</p>
        </div>
      </div>

      {save.isError && <ErrorNotice error={save.error} />}

      <form className="settings-card settings-form" onSubmit={onSubmit}>
        <div className="settings-field">
          <label htmlFor="pref-timezone">Timezone</label>
          <select
            id="pref-timezone"
            className="settings-select"
            value={value.timezone}
            disabled={save.isPending}
            onChange={(event) => {
              setSavedNotice(false);
              setDraft({ ...value, timezone: event.target.value });
            }}
          >
            {timezones.map((tz) => (
              <option key={tz} value={tz}>
                {tz}
              </option>
            ))}
          </select>
        </div>

        <label className="settings-checkbox" htmlFor="pref-hour24">
          <input
            id="pref-hour24"
            type="checkbox"
            checked={value.hour24}
            disabled={save.isPending}
            onChange={(event) => {
              setSavedNotice(false);
              setDraft({ ...value, hour24: event.target.checked });
            }}
          />
          <span>Use 24-hour time</span>
        </label>

        <div className="settings-preview">
          <span className="muted">Time format preview</span>
          <span className="settings-preview-value" data-testid="time-preview">
            {formatDateTime(SAMPLE_ISO, value)}
          </span>
        </div>

        <div className="settings-actions">
          <button type="submit" className="button primary" disabled={!isDirty || save.isPending}>
            {save.isPending ? "Saving…" : "Save preferences"}
          </button>
          {savedNotice && (
            <span className="settings-saved" role="status">
              Preferences saved
            </span>
          )}
        </div>
      </form>
      <PersonalInstructionsForm />
    </section>
  );
}
