import type { ChatMessage, DocumentDetail, DocumentSummary, SchemaItem } from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...init?.headers,
    },
  });

  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = data.detail || JSON.stringify(data);
    } catch {
      /* ignore */
    }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }

  return res.json() as Promise<T>;
}

export function fileUrl(docId: string): string {
  return `${API_BASE}/api/documents/${docId}/file`;
}

export type RuntimeConfig = {
  provider: string;
  ocr_model?: string;
  agent_model?: string;
};

export async function getRuntimeConfig(): Promise<RuntimeConfig> {
  return request<RuntimeConfig>("/api/config");
}

export async function listDocuments(): Promise<DocumentSummary[]> {
  const data = await request<{ documents: DocumentSummary[] }>("/api/documents");
  return data.documents;
}

export async function uploadDocument(file: File): Promise<DocumentSummary> {
  const form = new FormData();
  form.append("file", file);
  return request<DocumentSummary>("/api/documents", { method: "POST", body: form });
}

export async function getDocument(docId: string): Promise<DocumentDetail> {
  return request<DocumentDetail>(`/api/documents/${docId}`);
}

export async function parseDocument(docId: string): Promise<DocumentDetail> {
  return request<DocumentDetail>(`/api/documents/${docId}/parse`, { method: "POST" });
}

export async function extractDocument(
  docId: string,
  schema: Record<string, unknown>,
): Promise<DocumentDetail> {
  return request<DocumentDetail>(`/api/documents/${docId}/extract`, {
    method: "POST",
    body: JSON.stringify({ schema }),
  });
}

export async function listSchemas(): Promise<SchemaItem[]> {
  const data = await request<{ schemas: SchemaItem[] }>("/api/schemas");
  return data.schemas;
}

export async function chatDocument(
  docId: string,
  message: string,
  history: ChatMessage[],
): Promise<{ answer: string; history: ChatMessage[] }> {
  return request(`/api/documents/${docId}/chat`, {
    method: "POST",
    body: JSON.stringify({ message, history }),
  });
}
