import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { type Extraction, extractInvestigation, startInvestigation } from "../../api/investigations";
import { ErrorNotice } from "../../ui/states";

export function Composer({ canRun }: { canRun: boolean }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const [draft, setDraft] = useState<Extraction | null>(null);
  const [newErrorString, setNewErrorString] = useState("");
  const startingRef = useRef(false);

  const extract = useMutation({
    mutationFn: (raw: string) => extractInvestigation(raw),
    onSuccess: (result) => {
      setDraft(result);
      setNewErrorString("");
      start.reset();
    },
  });

  const start = useMutation({
    mutationFn: (body: { question: string; extraction: Extraction }) => startInvestigation(body),
    onSuccess: (started) => {
      void client.invalidateQueries({ queryKey: ["investigations"] });
      setText("");
      setDraft(null);
      navigate(`/investigations/${started.id}`);
    },
    onSettled: () => {
      startingRef.current = false;
    },
  });

  const handleExtract = (event: FormEvent) => {
    event.preventDefault();
    if (!canRun || extract.isPending || !text.trim()) return;
    extract.mutate(text.trim());
  };

  const handleConfirm = (event: FormEvent) => {
    event.preventDefault();
    if (!canRun || !draft || startingRef.current || start.isPending) return;
    startingRef.current = true;
    const normalized: Extraction = {
      service: draft.service?.trim() || null,
      environment: draft.environment?.trim() || null,
      alert_name: draft.alert_name?.trim() || null,
      error_strings: draft.error_strings.map((item) => item.trim()).filter(Boolean),
      window: {
        start: draft.window.start.trim(),
        end: draft.window.end.trim(),
        source: draft.window.source,
      },
    };
    start.mutate({ question: text.trim(), extraction: normalized });
  };

  const addErrorString = () => {
    const clean = newErrorString.trim();
    if (!clean || !draft) return;
    if (!draft.error_strings.includes(clean)) {
      setDraft({ ...draft, error_strings: [...draft.error_strings, clean] });
    }
    setNewErrorString("");
  };

  const removeErrorString = (index: number) => {
    if (!draft) return;
    setDraft({
      ...draft,
      error_strings: draft.error_strings.filter((_, i) => i !== index),
    });
  };

  if (draft) {
    return (
      <section className="inv-panel inv-composer" aria-labelledby="composer-confirm-heading">
        <div className="inv-panel-header">
          <div>
            <h2 id="composer-confirm-heading">Review extracted details</h2>
            <p className="muted inv-panel-hint">Check or edit the entities and time window before starting.</p>
          </div>
          <button
            type="button"
            className="button"
            disabled={start.isPending}
            onClick={() => {
              setDraft(null);
              start.reset();
            }}
          >
            Edit prompt
          </button>
        </div>

        <p className="inv-composer-prompt">{text.trim()}</p>

        <form className="inv-composer-confirm" onSubmit={handleConfirm} noValidate>
          <div className="inv-composer-grid">
            <div className="inv-field">
              <label htmlFor="composer-service">Service</label>
              <input
                id="composer-service"
                type="text"
                className="inv-input"
                value={draft.service ?? ""}
                placeholder="None detected"
                disabled={!canRun || start.isPending}
                onChange={(event) => setDraft({ ...draft, service: event.target.value || null })}
              />
            </div>

            <div className="inv-field">
              <label htmlFor="composer-environment">Environment</label>
              <input
                id="composer-environment"
                type="text"
                className="inv-input"
                value={draft.environment ?? ""}
                placeholder="None detected"
                disabled={!canRun || start.isPending}
                onChange={(event) => setDraft({ ...draft, environment: event.target.value || null })}
              />
            </div>

            <div className="inv-field">
              <label htmlFor="composer-alert">Alert name</label>
              <input
                id="composer-alert"
                type="text"
                className="inv-input"
                value={draft.alert_name ?? ""}
                placeholder="None detected"
                disabled={!canRun || start.isPending}
                onChange={(event) => setDraft({ ...draft, alert_name: event.target.value || null })}
              />
            </div>
          </div>

          <div className="inv-field">
            <label htmlFor="composer-error-input">Error strings</label>
            {draft.error_strings.length > 0 && (
              <ul className="inv-chip-list" aria-label="Extracted error strings">
                {draft.error_strings.map((err, index) => (
                  <li key={`${err}-${index}`} className="inv-chip">
                    <code>{err}</code>
                    <button
                      type="button"
                      className="inv-chip-remove"
                      aria-label={`Remove ${err}`}
                      disabled={!canRun || start.isPending}
                      onClick={() => removeErrorString(index)}
                    >
                      ×
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <div className="inv-inline-form">
              <input
                id="composer-error-input"
                type="text"
                className="inv-input"
                value={newErrorString}
                placeholder="Add an error string"
                disabled={!canRun || start.isPending}
                onChange={(event) => setNewErrorString(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    addErrorString();
                  }
                }}
              />
              <button
                type="button"
                className="button"
                disabled={!canRun || start.isPending || !newErrorString.trim()}
                onClick={addErrorString}
              >
                Add
              </button>
            </div>
          </div>

          <div className="inv-window-section">
            <div className="inv-panel-header">
              <span className="inv-field-label">Time window (UTC)</span>
              <span className={`inv-badge window-${draft.window.source}`}>
                {draft.window.source === "explicit" ? "Explicit" : "Inferred"}
              </span>
            </div>
            <div className="inv-composer-window-grid">
              <div className="inv-field">
                <label htmlFor="composer-window-start">Window start</label>
                <input
                  id="composer-window-start"
                  type="text"
                  className="inv-input inv-mono-input"
                  value={draft.window.start}
                  disabled={!canRun || start.isPending}
                  onChange={(event) =>
                    setDraft({
                      ...draft,
                      window: { ...draft.window, start: event.target.value, source: "explicit" },
                    })
                  }
                />
              </div>
              <div className="inv-field">
                <label htmlFor="composer-window-end">Window end</label>
                <input
                  id="composer-window-end"
                  type="text"
                  className="inv-input inv-mono-input"
                  value={draft.window.end}
                  disabled={!canRun || start.isPending}
                  onChange={(event) =>
                    setDraft({
                      ...draft,
                      window: { ...draft.window, end: event.target.value, source: "explicit" },
                    })
                  }
                />
              </div>
            </div>
          </div>

          {start.isError && <ErrorNotice error={start.error} />}

          <div className="inv-composer-actions">
            <button
              type="button"
              className="button"
              disabled={start.isPending}
              onClick={() => {
                setDraft(null);
                start.reset();
              }}
            >
              Back
            </button>
            <button type="submit" className="button primary" disabled={!canRun || start.isPending}>
              {start.isPending ? "Starting…" : "Confirm & start"}
            </button>
          </div>
        </form>
      </section>
    );
  }

  return (
    <section className="inv-panel inv-composer" aria-labelledby="composer-heading">
      <div className="inv-panel-header">
        <div>
          <h2 id="composer-heading">Start an investigation</h2>
          <p className="muted inv-panel-hint">
            Ask a question or paste a Grafana alert to extract entities and a time window.
          </p>
        </div>
      </div>

      <form className="inv-composer-form" onSubmit={handleExtract} noValidate>
        <label htmlFor="composer-input" className="sr-only">
          Question or pasted incident
        </label>
        <textarea
          id="composer-input"
          className="inv-textarea"
          rows={3}
          value={text}
          placeholder='Ask a question or paste an alert, e.g. StalePrices on orders-sync, last 20 min: "cache miss"'
          disabled={!canRun || extract.isPending}
          onChange={(event) => setText(event.target.value)}
        />

        {!canRun && (
          <p className="muted inv-panel-hint">You do not have permission to start an investigation.</p>
        )}

        {extract.isError && <ErrorNotice error={extract.error} />}

        <div className="inv-composer-actions">
          <button
            type="submit"
            className="button primary"
            disabled={!canRun || extract.isPending || !text.trim()}
          >
            {extract.isPending ? "Extracting…" : "Extract & review"}
          </button>
        </div>
      </form>
    </section>
  );
}
