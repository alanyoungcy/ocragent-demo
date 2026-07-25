"use client";

import { useEffect, useMemo, useState } from "react";
import { fileUrl } from "@/lib/api";
import type { DocumentRegion } from "@/lib/types";
import "react-pdf/dist/Page/AnnotationLayer.css";
import "react-pdf/dist/Page/TextLayer.css";

type PdfModule = typeof import("react-pdf");

type Props = {
  docId: string | null;
  filename?: string;
  regions?: DocumentRegion[];
  selectedRegionId?: string | null;
  onSelectRegion?: (id: string | null) => void;
  page: number;
  onPageChange?: (page: number, total: number) => void;
  onUpload?: (file: File) => void;
  showOverlays?: boolean;
};

function regionClass(type: string, selected: boolean): string {
  const base = `region-box region-${(type || "unknown").toLowerCase().replace(/\s+/g, "-")}`;
  return selected ? `${base} is-selected` : base;
}

export function DocumentViewer({
  docId,
  filename,
  regions = [],
  selectedRegionId,
  onSelectRegion,
  page,
  onPageChange,
  onUpload,
  showOverlays = true,
}: Props) {
  const [pdf, setPdf] = useState<PdfModule | null>(null);
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [loadError, setLoadError] = useState("");
  const [loading, setLoading] = useState(false);
  const [numPages, setNumPages] = useState(0);
  const [pageWidth, setPageWidth] = useState(520);

  // Load react-pdf only in the browser (avoids DOMMatrix SSR crash)
  useEffect(() => {
    let cancelled = false;
    (async () => {
      const mod = await import("react-pdf");
      mod.pdfjs.GlobalWorkerOptions.workerSrc = `https://unpkg.com/pdfjs-dist@${mod.pdfjs.version}/build/pdf.worker.min.mjs`;
      if (!cancelled) setPdf(mod);
    })().catch((err) => {
      if (!cancelled) {
        setLoadError(err instanceof Error ? err.message : "Failed to load PDF viewer");
      }
    });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const node = document.querySelector(".viewer") as HTMLElement | null;
    if (!node) return;
    const update = () => setPageWidth(Math.max(280, node.clientWidth - 24));
    update();
    const observer = new ResizeObserver(update);
    observer.observe(node);
    return () => observer.disconnect();
  }, [docId]);

  useEffect(() => {
    if (!docId) {
      setObjectUrl(null);
      setLoadError("");
      setNumPages(0);
      return;
    }

    let revoked = false;
    let createdUrl: string | null = null;
    const controller = new AbortController();

    setLoading(true);
    setLoadError("");
    setObjectUrl(null);

    (async () => {
      try {
        const res = await fetch(fileUrl(docId), { signal: controller.signal });
        if (!res.ok) throw new Error(`Failed to load file (${res.status})`);
        const blob = await res.blob();
        const typed =
          blob.type === "application/pdf" || (filename || "").toLowerCase().endsWith(".pdf")
            ? new Blob([blob], { type: "application/pdf" })
            : blob;
        createdUrl = URL.createObjectURL(typed);
        if (!revoked) setObjectUrl(createdUrl);
      } catch (err) {
        if (controller.signal.aborted) return;
        setLoadError(err instanceof Error ? err.message : "Could not load document");
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    })();

    return () => {
      revoked = true;
      controller.abort();
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [docId, filename]);

  const pageRegions = useMemo(
    () => regions.filter((r) => r.page === page),
    [regions, page],
  );

  useEffect(() => {
    if (!selectedRegionId) return;
    const match = regions.find((r) => r.id === selectedRegionId);
    if (match && match.page !== page) {
      onPageChange?.(match.page, numPages || match.page);
    }
  }, [selectedRegionId, regions, page, numPages, onPageChange]);

  if (!docId) {
    return (
      <div className="viewer empty-viewer">
        <p className="viewer-empty-title">Document workspace</p>
        <p className="muted">
          Upload a brokerage statement PDF to begin OCR, or pick a file from the drawer below.
        </p>
        {onUpload ? (
          <label className="upload-dropzone">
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
            <span className="upload-dropzone-title">Upload PDF</span>
            <span className="muted">Click to choose a file</span>
          </label>
        ) : null}
      </div>
    );
  }

  const isPdf = (filename || "").toLowerCase().endsWith(".pdf");
  const Document = pdf?.Document;
  const Page = pdf?.Page;

  return (
    <div className="viewer">
      {loading || (isPdf && !pdf) ? (
        <div className="loading-stage viewer-loading">
          <div className="spinner" />
          <p>{loading ? "Loading document…" : "Starting PDF viewer…"}</p>
        </div>
      ) : null}
      {loadError ? <p className="error-banner viewer-error">{loadError}</p> : null}

      {!loading && objectUrl && isPdf && Document && Page ? (
        <div className="pdf-scroll">
          <Document
            file={objectUrl}
            loading={<div className="muted">Rendering PDF…</div>}
            onLoadSuccess={({ numPages: total }) => {
              setNumPages(total);
              onPageChange?.(Math.min(page, total) || 1, total);
            }}
            onLoadError={(err) => setLoadError(err.message)}
          >
            <div className="pdf-page-wrap" style={{ width: pageWidth }}>
              <Page
                pageNumber={page}
                width={pageWidth}
                renderAnnotationLayer={false}
                renderTextLayer={false}
              />
              {showOverlays ? (
                <div className="region-layer" aria-hidden={!pageRegions.length}>
                  {pageRegions.map((region) => {
                    const { xmin, ymin, xmax, ymax } = region.box;
                    const selected = region.id === selectedRegionId;
                    return (
                      <button
                        key={region.id}
                        type="button"
                        className={regionClass(region.type, selected)}
                        style={{
                          left: `${xmin * 100}%`,
                          top: `${ymin * 100}%`,
                          width: `${Math.max(0, xmax - xmin) * 100}%`,
                          height: `${Math.max(0, ymax - ymin) * 100}%`,
                        }}
                        title={`${region.type}: ${region.preview || region.id}`}
                        onClick={() => onSelectRegion?.(selected ? null : region.id)}
                      >
                        <span className="region-label">{region.type}</span>
                      </button>
                    );
                  })}
                </div>
              ) : null}
            </div>
          </Document>
          {regions.length > 0 ? (
            <div className="region-legend">
              <span className="legend-swatch text" /> Text
              <span className="legend-swatch table" /> Table
              <span className="legend-swatch figure" /> Figure
              <span className="muted">{pageRegions.length} on this page</span>
            </div>
          ) : (
            <p className="muted region-hint">Run Parse to box layout regions on the page.</p>
          )}
        </div>
      ) : null}

      {!loading && objectUrl && !isPdf ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={objectUrl} alt={filename || "Document"} className="image-frame" />
      ) : null}
    </div>
  );
}
