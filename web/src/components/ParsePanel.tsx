"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeRaw from "rehype-raw";
import rehypeSanitize, { defaultSchema } from "rehype-sanitize";
import type { DocumentRegion } from "@/lib/types";

/** Allow DeepSeek HTML tables/structure while still sanitizing scripts. */
const sanitizeSchema = {
  ...defaultSchema,
  tagNames: [
    ...(defaultSchema.tagNames || []),
    "table",
    "thead",
    "tbody",
    "tfoot",
    "tr",
    "th",
    "td",
    "colgroup",
    "col",
    "caption",
    "div",
    "span",
    "section",
    "article",
    "figure",
    "figcaption",
    "img",
    "br",
    "hr",
    "sup",
    "sub",
    "u",
  ],
  attributes: {
    ...defaultSchema.attributes,
    table: ["className", "class", "style", "border", "cellpadding", "cellspacing", "width"],
    td: ["className", "class", "style", "colSpan", "rowSpan", "align", "valign", "width"],
    th: ["className", "class", "style", "colSpan", "rowSpan", "align", "valign", "width", "scope"],
    tr: ["className", "class", "style"],
    col: ["span", "width", "style"],
    img: [...(defaultSchema.attributes?.img || []), "src", "alt", "title", "width", "height"],
    "*": [...((defaultSchema.attributes || {})["*"] || []), "className", "class", "style"],
  },
};

type Props = {
  markdown: string;
  regions: DocumentRegion[];
  selectedRegionId: string | null;
  onSelectRegion: (id: string | null) => void;
  loading: boolean;
  progress?: { pagesDone: number; pageCount: number } | null;
  error?: string;
  onParse: () => void;
  hasDocument: boolean;
};

export function ParsePanel({
  markdown,
  regions,
  selectedRegionId,
  onSelectRegion,
  loading,
  progress,
  error,
  onParse,
  hasDocument,
}: Props) {
  const progressLabel =
    progress && progress.pageCount > 0
      ? `Parsing page ${progress.pagesDone}/${progress.pageCount}…`
      : "Parsing…";

  return (
    <section className="panel parse-panel">
      <div className="panel-toolbar">
        <div>
          <h2>OCR Parse</h2>
          <p className="muted">
            Layout-aware Markdown + grounded regions
            {regions.length ? ` · ${regions.length} boxes` : ""}
            {loading && progress?.pageCount
              ? ` · page ${progress.pagesDone}/${progress.pageCount}`
              : ""}
          </p>
        </div>
        <button
          type="button"
          className="primary-btn"
          disabled={!hasDocument || loading}
          onClick={onParse}
        >
          {loading ? progressLabel : markdown ? "Re-parse" : "Parse"}
        </button>
      </div>

      {error ? <p className="error-banner">{error}</p> : null}

      {regions.length > 0 ? (
        <div className="region-list">
          {regions.map((region, index) => {
            const active = region.id === selectedRegionId;
            return (
              <button
                key={region.id}
                type="button"
                className={`region-chip region-${region.type.toLowerCase()} ${active ? "is-active" : ""}`}
                onClick={() => onSelectRegion(active ? null : region.id)}
                title={region.preview || region.id}
              >
                <span className="region-chip-id">
                  {index + 1}.{region.type}
                </span>
                <span className="region-chip-page">p{region.page}</span>
              </button>
            );
          })}
        </div>
      ) : null}

      <div className="panel-body">
        {loading && !markdown ? (
          <div className="loading-stage">
            <div className="spinner" />
            <p>{progressLabel} Regions appear after each page.</p>
          </div>
        ) : markdown ? (
          <>
            {loading ? (
              <p className="muted" style={{ marginBottom: "0.75rem" }}>
                {progressLabel} Showing pages completed so far.
              </p>
            ) : null}
            <div className="markdown-body">
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                rehypePlugins={[rehypeRaw, [rehypeSanitize, sanitizeSchema]]}
              >
                {markdown}
              </ReactMarkdown>
            </div>
          </>
        ) : (
          <div className="empty-state">
            <p>Run Parse to demonstrate OCR and box out layout areas on the PDF.</p>
          </div>
        )}
      </div>
    </section>
  );
}
