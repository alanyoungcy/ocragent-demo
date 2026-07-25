"use client";

import { useMemo, useState } from "react";
import type { SchemaItem } from "@/lib/types";

type Props = {
  schemas: SchemaItem[];
  selectedSchemaId: string | null;
  onSelectSchema: (id: string) => void;
  schema: Record<string, unknown> | null;
  onSchemaChange: (schema: Record<string, unknown>) => void;
  extractedFields: Record<string, unknown> | null;
  validationNotes: string;
  loading: boolean;
  error?: string;
  hasDocument: boolean;
  onExtract: () => void;
};

function SchemaFields({ schema }: { schema: Record<string, unknown> }) {
  const properties = (schema.properties || {}) as Record<
    string,
    { type?: string; description?: string }
  >;
  const keys = Object.keys(properties);

  if (keys.length === 0) {
    return <p className="muted">No fields in schema.</p>;
  }

  return (
    <ul className="schema-fields">
      {keys.map((key) => (
        <li key={key} className="schema-field">
          <div className="schema-field-head">
            <code>{key}</code>
            <span className="type-pill">{properties[key]?.type || "any"}</span>
          </div>
          {properties[key]?.description ? (
            <p className="muted">{properties[key].description}</p>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

export function ExtractPanel({
  schemas,
  selectedSchemaId,
  onSelectSchema,
  schema,
  onSchemaChange,
  extractedFields,
  validationNotes,
  loading,
  error,
  hasDocument,
  onExtract,
}: Props) {
  const [refinePrompt, setRefinePrompt] = useState("");
  const [rawOpen, setRawOpen] = useState(false);

  const jsonPreview = useMemo(
    () => (extractedFields ? JSON.stringify(extractedFields, null, 2) : ""),
    [extractedFields],
  );

  const applyRefineHint = () => {
    if (!schema || !refinePrompt.trim()) return;
    // Demo-friendly: append description note into schema root description
    const next = {
      ...schema,
      description: `${(schema.description as string) || "Extraction schema"}. Refinement: ${refinePrompt.trim()}`,
    };
    onSchemaChange(next);
    setRefinePrompt("");
  };

  return (
    <section className="panel extract-panel">
      <div className="extract-grid">
        <div className="extract-results">
          <div className="panel-toolbar">
            <div>
              <h2>Extraction</h2>
              <p className="muted">Structured fields from the parsed document</p>
            </div>
            <button
              type="button"
              className="primary-btn"
              disabled={!hasDocument || !schema || loading}
              onClick={onExtract}
            >
              {loading ? "Extracting…" : "Extract"}
            </button>
          </div>

          {error ? <p className="error-banner">{error}</p> : null}

          <div className="panel-body">
            {loading && !extractedFields ? (
              <div className="loading-stage">
                <div className="spinner" />
                <p>Extracting with schema…</p>
              </div>
            ) : extractedFields ? (
              <>
                <pre className="json-view">{jsonPreview}</pre>
                {validationNotes ? (
                  <details className="meta-block">
                    <summary>Validation notes</summary>
                    <p>{validationNotes}</p>
                  </details>
                ) : null}
              </>
            ) : (
              <div className="empty-state">
                <p>Choose a schema and run Extract to show structured OCR output.</p>
              </div>
            )}
          </div>
        </div>

        <div className="schema-editor">
          <div className="panel-toolbar compact">
            <h3>Schema</h3>
            <select
              value={selectedSchemaId || ""}
              onChange={(e) => onSelectSchema(e.target.value)}
              className="schema-select"
            >
              {schemas.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.filename}
                </option>
              ))}
            </select>
          </div>

          {schema ? <SchemaFields schema={schema} /> : null}

          <div className="refine-box">
            <input
              type="text"
              placeholder="Describe how you want to refine schema…"
              value={refinePrompt}
              onChange={(e) => setRefinePrompt(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") applyRefineHint();
              }}
            />
            <button type="button" className="ghost-btn" onClick={applyRefineHint}>
              Apply
            </button>
          </div>

          <button
            type="button"
            className="text-btn"
            onClick={() => setRawOpen((v) => !v)}
          >
            {rawOpen ? "Hide raw JSON" : "Edit raw JSON"}
          </button>
          {rawOpen && schema ? (
            <textarea
              className="schema-raw"
              value={JSON.stringify(schema, null, 2)}
              onChange={(e) => {
                try {
                  onSchemaChange(JSON.parse(e.target.value));
                } catch {
                  /* allow invalid while typing */
                }
              }}
            />
          ) : null}
        </div>
      </div>
    </section>
  );
}
