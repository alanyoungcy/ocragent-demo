"use client";

import type { WorkspaceMode } from "@/lib/types";

const MODES: { id: WorkspaceMode; label: string }[] = [
  { id: "parse", label: "Parse" },
  { id: "extract", label: "Extract" },
  { id: "chat", label: "Chat" },
];

type Props = {
  mode: WorkspaceMode;
  onChange: (mode: WorkspaceMode) => void;
  busy?: boolean;
};

export function ModeTabs({ mode, onChange, busy }: Props) {
  return (
    <div className="mode-tabs" role="tablist" aria-label="Processing modes">
      {MODES.map((item) => (
        <button
          key={item.id}
          type="button"
          role="tab"
          aria-selected={mode === item.id}
          className={`mode-tab ${mode === item.id ? "is-active" : ""}`}
          disabled={busy}
          onClick={() => onChange(item.id)}
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}
