"use client";

import type { DocumentSummary } from "@/lib/types";

type Props = {
  documents: DocumentSummary[];
  selectedId: string | null;
  busyId?: string | null;
  onSelect: (id: string) => void;
  onUpload: (file: File) => void;
};

export function FilesDrawer({
  documents,
  selectedId,
  busyId,
  onSelect,
  onUpload,
}: Props) {
  return (
    <aside className="files-drawer">
      <div className="files-header">
        <span>Files ({documents.length})</span>
        <label className="upload-btn upload-btn-labeled" title="Upload PDF">
          <input
            type="file"
            accept=".pdf,.png,.jpg,.jpeg,.tiff,.tif,.webp"
            hidden
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) onUpload(file);
              e.target.value = "";
            }}
          />
          <span className="upload-btn-icon" aria-hidden>
            ↑
          </span>
          <span>Upload</span>
        </label>
      </div>
      <div className="files-list">
        {documents.map((doc) => {
          const active = doc.id === selectedId;
          const busy = doc.id === busyId || doc.status === "parsing" || doc.status === "extracting";
          return (
            <button
              key={doc.id}
              type="button"
              className={`file-chip ${active ? "is-active" : ""}`}
              onClick={() => onSelect(doc.id)}
              title={doc.filename}
            >
              <span className="file-thumb">
                {busy ? <span className="progress-ring" /> : <span className="file-icon">PDF</span>}
              </span>
              <span className="file-meta">
                <span className="file-name">{doc.filename}</span>
                <span className="file-status">
                  {busy
                    ? doc.status === "extracting"
                      ? "Extracting…"
                      : doc.pages_done && doc.page_count
                        ? `Parsing ${doc.pages_done}/${doc.page_count}`
                        : "Parsing…"
                    : doc.has_extraction
                      ? "Extracted"
                      : doc.has_markdown
                        ? `Parsed${doc.region_count ? ` · ${doc.region_count} boxes` : ""}`
                        : doc.status}
                </span>
              </span>
            </button>
          );
        })}
        {documents.length === 0 ? (
          <p className="muted files-empty">No files yet — use Upload to add a statement.</p>
        ) : null}
      </div>
    </aside>
  );
}
