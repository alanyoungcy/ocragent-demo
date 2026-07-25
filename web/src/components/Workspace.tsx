"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  chatDocument,
  extractDocument,
  getDocument,
  getRuntimeConfig,
  listDocuments,
  listSchemas,
  parseDocument,
  uploadDocument,
} from "@/lib/api";
import type {
  ChatMessage,
  DocumentDetail,
  DocumentSummary,
  SchemaItem,
  WorkspaceMode,
} from "@/lib/types";
import { ChatPanel } from "@/components/ChatPanel";
import { ExtractPanel } from "@/components/ExtractPanel";
import { FilesDrawer } from "@/components/FilesDrawer";
import { ModeTabs } from "@/components/ModeTabs";
import { ParsePanel } from "@/components/ParsePanel";
import { TopBar } from "@/components/TopBar";

const DocumentViewer = dynamic(
  () =>
    import("@/components/DocumentViewer").then((mod) => mod.DocumentViewer),
  {
    ssr: false,
    loading: () => (
      <div className="viewer empty-viewer">
        <div className="spinner" />
        <p className="muted">Loading document viewer…</p>
      </div>
    ),
  },
);

function isJobStatus(status?: string) {
  return status === "parsing" || status === "extracting";
}

export function Workspace() {
  const [mode, setMode] = useState<WorkspaceMode>("parse");
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<DocumentDetail | null>(null);
  const [schemas, setSchemas] = useState<SchemaItem[]>([]);
  const [schemaId, setSchemaId] = useState<string | null>(null);
  const [schema, setSchema] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [page, setPage] = useState(1);
  const [pageCount, setPageCount] = useState(0);
  const [selectedRegionId, setSelectedRegionId] = useState<string | null>(null);
  const [providerLabel, setProviderLabel] = useState("");
  const [chatBusy, setChatBusy] = useState(false);
  const selectedIdRef = useRef<string | null>(null);

  useEffect(() => {
    selectedIdRef.current = selectedId;
  }, [selectedId]);

  const applyProviderLabel = useCallback(
    (provider?: string | null, ocrModel?: string | null, parseMeta?: Record<string, unknown>) => {
      const live =
        provider ||
        (typeof parseMeta?.provider === "string" ? parseMeta.provider : "") ||
        "";
      if (!live) return;
      const ocr =
        ocrModel ||
        (typeof parseMeta?.model === "string" ? parseMeta.model : null) ||
        live;
      const device =
        typeof parseMeta?.device === "string" ? ` · ${parseMeta.device}` : "";
      setProviderLabel(
        live === "deepseek" ? `DeepSeek OCR · ${ocr}${device}` : `ADE · ${ocr}`,
      );
    },
    [],
  );

  const refreshList = useCallback(async () => {
    const docs = await listDocuments();
    setDocuments(docs);
    return docs;
  }, []);

  const refreshConfig = useCallback(async () => {
    try {
      const runtime = await getRuntimeConfig();
      applyProviderLabel(runtime.provider, runtime.ocr_model || null);
      return runtime;
    } catch {
      return null;
    }
  }, [applyProviderLabel]);

  const applyDetail = useCallback(
    (doc: DocumentDetail) => {
      const nextRegions = doc.regions || [];
      setDetail({ ...doc, regions: nextRegions });
      setChatMessages(doc.chat_history || []);
      if (!nextRegions.length) setSelectedRegionId(null);
      applyProviderLabel(doc.provider, null, doc.parse_metadata);
      if (doc.error) setError(doc.error);
      else setError("");
    },
    [applyProviderLabel],
  );

  useEffect(() => {
    (async () => {
      try {
        const [docs, schemaList] = await Promise.all([listDocuments(), listSchemas()]);
        setDocuments(docs);
        setSchemas(schemaList);
        await refreshConfig();
        const preferred =
          schemaList.find((s) => s.id === "brokerage_statement") || schemaList[0];
        if (preferred) {
          setSchemaId(preferred.id);
          setSchema(preferred.schema);
        }
        if (docs.length > 0) {
          setSelectedId(docs[0].id);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load documents");
      }
    })();
  }, [refreshConfig]);

  useEffect(() => {
    const id = window.setInterval(() => {
      void refreshConfig();
    }, 30_000);
    const onFocus = () => {
      void refreshConfig();
    };
    window.addEventListener("focus", onFocus);
    return () => {
      window.clearInterval(id);
      window.removeEventListener("focus", onFocus);
    };
  }, [refreshConfig]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      setChatMessages([]);
      setSelectedRegionId(null);
      setPage(1);
      setPageCount(0);
      return;
    }
    setSelectedRegionId(null);
    setPage(1);
    (async () => {
      try {
        const doc = await getDocument(selectedId);
        applyDetail(doc);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load document");
      }
    })();
  }, [selectedId, applyDetail]);

  // Poll list + selected doc while any job is running (live page regions / markdown)
  const anyJobRunning =
    documents.some((d) => d.busy || isJobStatus(d.status)) ||
    isJobStatus(detail?.status);

  useEffect(() => {
    if (!anyJobRunning) return;

    const tick = async () => {
      try {
        const docs = await listDocuments();
        setDocuments(docs);
        const currentId = selectedIdRef.current;
        if (!currentId) return;
        const row = docs.find((d) => d.id === currentId);
        if (
          row &&
          (row.busy ||
            isJobStatus(row.status) ||
            (detail?.status && isJobStatus(detail.status) && row.status === "ready"))
        ) {
          const doc = await getDocument(currentId);
          if (selectedIdRef.current === currentId) {
            applyDetail(doc);
          }
        }
      } catch {
        /* ignore poll errors */
      }
    };

    const id = window.setInterval(() => {
      void tick();
    }, 1200);
    void tick();
    return () => window.clearInterval(id);
  }, [anyJobRunning, applyDetail, detail?.status]);

  const selected = documents.find((d) => d.id === selectedId) || null;
  const regions = detail?.regions || [];
  const selectedBusy =
    Boolean(selected?.busy) || isJobStatus(selected?.status) || isJobStatus(detail?.status);
  const parseProgress =
    detail?.status === "parsing"
      ? {
          pagesDone: Number(detail.parse_metadata?.pages_done || detail.pages_done || 0),
          pageCount: Number(detail.parse_metadata?.page_count || detail.page_count || 0),
        }
      : null;

  const onUpload = async (file: File) => {
    setError("");
    try {
      const uploaded = await uploadDocument(file);
      await refreshList();
      setSelectedId(uploaded.id);
      setMode("parse");
      await refreshConfig();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    }
  };

  const onParse = async () => {
    if (!selectedId || selectedBusy) return;
    setError("");
    setSelectedRegionId(null);
    setDetail((prev) =>
      prev
        ? {
            ...prev,
            status: "parsing",
            regions: [],
            markdown: "",
            busy: true,
            pages_done: 0,
          }
        : prev,
    );
    try {
      const started = await parseDocument(selectedId);
      applyDetail(started);
      await refreshList();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Parse failed");
      await refreshList();
    }
  };

  const onExtract = async () => {
    if (!selectedId || !schema || selectedBusy) return;
    setError("");
    setDetail((prev) =>
      prev
        ? {
            ...prev,
            status: prev.has_markdown || prev.markdown ? "extracting" : "parsing",
            busy: true,
          }
        : prev,
    );
    try {
      const started = await extractDocument(selectedId, schema);
      applyDetail(started);
      await refreshList();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Extract failed");
      await refreshList();
    }
  };

  const onChat = async (message: string) => {
    if (!selectedId || selectedBusy) return;
    const prior = chatMessages;
    setChatMessages([...prior, { role: "user", content: message }]);
    setChatBusy(true);
    setError("");
    try {
      const result = await chatDocument(selectedId, message, prior);
      setChatMessages(result.history);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Chat failed");
      setChatMessages(prior);
    } finally {
      setChatBusy(false);
    }
  };

  const onSelectSchema = (id: string) => {
    setSchemaId(id);
    const found = schemas.find((s) => s.id === id);
    if (found) setSchema(found.schema);
  };

  const onPageChange = useCallback((nextPage: number, total: number) => {
    setPageCount(total);
    setPage(nextPage);
  }, []);

  const chatReady = Boolean(detail?.has_markdown || detail?.has_extraction || detail?.markdown);
  const pageLabel =
    pageCount > 0 ? `${page} / ${pageCount}` : selectedId ? "…" : undefined;

  return (
    <div className="workspace">
      <TopBar
        filename={selected?.filename}
        pageLabel={pageLabel}
        providerLabel={providerLabel}
        onPrev={() => setPage((p) => Math.max(1, p - 1))}
        onNext={() => setPage((p) => (pageCount ? Math.min(pageCount, p + 1) : p + 1))}
      />

      <div className="workspace-toolbar">
        <ModeTabs mode={mode} onChange={setMode} busy={false} />
        {selectedBusy ? (
          <span className="busy-pill">
            {detail?.status === "parsing"
              ? parseProgress?.pageCount
                ? `Parsing page ${parseProgress.pagesDone}/${parseProgress.pageCount}…`
                : "Parsing…"
              : detail?.status === "extracting"
                ? "Extracting…"
                : "Working…"}
          </span>
        ) : null}
      </div>

      <div className="workspace-main">
        <div className="left-column">
          <DocumentViewer
            docId={selectedId}
            filename={selected?.filename}
            regions={regions}
            selectedRegionId={selectedRegionId}
            onSelectRegion={setSelectedRegionId}
            page={page}
            onPageChange={onPageChange}
            onUpload={onUpload}
            showOverlays={mode === "parse" || regions.length > 0}
          />
          <FilesDrawer
            documents={documents}
            selectedId={selectedId}
            busyId={null}
            onSelect={setSelectedId}
            onUpload={onUpload}
          />
        </div>

        <div className="right-column">
          {mode === "parse" ? (
            <ParsePanel
              markdown={detail?.markdown || ""}
              regions={regions}
              selectedRegionId={selectedRegionId}
              onSelectRegion={setSelectedRegionId}
              loading={selectedBusy && detail?.status === "parsing"}
              progress={parseProgress}
              error={error}
              onParse={onParse}
              hasDocument={Boolean(selectedId)}
            />
          ) : null}
          {mode === "extract" ? (
            <ExtractPanel
              schemas={schemas}
              selectedSchemaId={schemaId}
              onSelectSchema={onSelectSchema}
              schema={schema}
              onSchemaChange={setSchema}
              extractedFields={detail?.extracted_fields || null}
              validationNotes={detail?.validation_notes || ""}
              loading={selectedBusy && detail?.status === "extracting"}
              error={error}
              hasDocument={Boolean(selectedId)}
              onExtract={onExtract}
            />
          ) : null}
          {mode === "chat" ? (
            <ChatPanel
              messages={chatMessages}
              loading={chatBusy}
              error={error}
              ready={chatReady && !selectedBusy}
              onSend={onChat}
            />
          ) : null}
        </div>
      </div>
    </div>
  );
}
