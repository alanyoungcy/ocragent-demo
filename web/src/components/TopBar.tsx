"use client";

type Props = {
  filename?: string;
  pageLabel?: string;
  onPrev?: () => void;
  onNext?: () => void;
  providerLabel?: string;
};

export function TopBar({ filename, pageLabel, onPrev, onNext, providerLabel }: Props) {
  return (
    <header className="top-bar">
      <div className="brand-block">
        <div className="brand-mark" aria-hidden>
          <span className="brand-mark-inner" />
        </div>
        <div className="brand-text">
          <p className="brand-name">Capco</p>
          <h1 className="product-title">Agentic Document Processing</h1>
        </div>
      </div>

      <div className="doc-meta">
        <span className="doc-name" title={filename}>
          {filename || "No document selected"}
        </span>
        {pageLabel ? (
          <div className="page-nav">
            <button type="button" className="ghost-btn" onClick={onPrev} aria-label="Previous page">
              ‹
            </button>
            <span>{pageLabel}</span>
            <button type="button" className="ghost-btn" onClick={onNext} aria-label="Next page">
              ›
            </button>
          </div>
        ) : null}
      </div>

      <div className="top-bar-right">
        {providerLabel ? <span className="provider-badge">{providerLabel}</span> : null}
        <a
          className="capco-link"
          href="https://www.capco.com/Industries/wealth-and-asset-management"
          target="_blank"
          rel="noreferrer"
        >
          Wealth & Asset Management
        </a>
      </div>
    </header>
  );
}
