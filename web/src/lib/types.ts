export type WorkspaceMode = "parse" | "extract" | "chat";

export type RegionBox = {
  xmin: number;
  ymin: number;
  xmax: number;
  ymax: number;
};

export type DocumentRegion = {
  id: string;
  type: string;
  page: number;
  box: RegionBox;
  preview: string;
};

export type DocumentSummary = {
  id: string;
  filename: string;
  status: string;
  has_markdown: boolean;
  has_extraction: boolean;
  region_count?: number;
  pages_done?: number | null;
  page_count?: number | null;
  provider?: string;
  parse_provider?: string | null;
  error: string;
  updated_at: number;
  busy?: boolean;
};

export type DocumentDetail = DocumentSummary & {
  markdown: string;
  parse_metadata: Record<string, unknown>;
  regions?: DocumentRegion[];
  extracted_fields: Record<string, unknown>;
  validation_notes: string;
  output_path: string;
  chat_history: ChatMessage[];
};

export type ChatMessage = {
  role: "user" | "assistant" | string;
  content: string;
};

export type SchemaItem = {
  id: string;
  filename: string;
  schema: Record<string, unknown>;
};
