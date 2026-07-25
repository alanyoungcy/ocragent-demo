"""CLI entry point for the agentic document extraction demo."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from src.agents.graph import run_extraction
from src.agents.reactive import build_document_agent
from src.config import get_settings
from src.documents import list_supported_documents

app = typer.Typer(
  name="ocr-agentdemo",
  help="Agentic document extraction demo using Landing AI ADE + LangGraph.",
)
console = Console()


@app.command()
def list_docs() -> None:
  """List documents in the raw folder."""
  settings = get_settings()
  settings.ensure_dirs()
  docs = list_supported_documents(settings.raw_dir)

  if not docs:
    console.print("[yellow]No documents found in raw/[/yellow]")
    console.print("Drop PDF or image files into the raw/ folder and try again.")
    raise typer.Exit(0)

  table = Table(title="Documents in raw/")
  table.add_column("Filename", style="cyan")
  table.add_column("Size", justify="right")
  for doc in docs:
    size_kb = doc.stat().st_size / 1024
    table.add_row(doc.name, f"{size_kb:.1f} KB")
  console.print(table)


@app.command()
def extract(
  filename: str = typer.Argument(
    ..., help="Document filename in the raw/ folder"
  ),
  schema_file: Path | None = typer.Option(
    None,
    "--schema",
    "-s",
    help="Optional JSON schema file for field extraction",
  ),
) -> None:
  """Run the extraction pipeline on a single document."""
  settings = get_settings()
  settings.ensure_dirs()

  document_path = settings.raw_dir / filename
  if not document_path.exists():
    console.print(f"[red]File not found:[/red] {document_path}")
    raise typer.Exit(1)

  schema = None
  if schema_file:
    schema = json.loads(schema_file.read_text(encoding="utf-8"))

  console.print(f"[bold]Processing[/bold] {filename} …")
  result = run_extraction(document_path, settings, schema=schema)

  console.print(f"[green]Done![/green] Output: {result.get('output_path', 'N/A')}")
  if result.get("validation_notes"):
    console.print("\n[bold]Validation notes:[/bold]")
    console.print(result["validation_notes"])


@app.command()
def extract_all() -> None:
  """Run extraction on every document in raw/."""
  settings = get_settings()
  settings.ensure_dirs()
  docs = list_supported_documents(settings.raw_dir)

  if not docs:
    console.print("[yellow]No documents found in raw/[/yellow]")
    raise typer.Exit(0)

  for doc in docs:
    console.print(f"\n[bold]Processing[/bold] {doc.name} …")
    result = run_extraction(doc, settings)
    console.print(f"  → {result.get('output_path', 'N/A')}")


@app.command()
def chat(
  message: str = typer.Argument(..., help="Question or instruction for the agent"),
) -> None:
  """Chat with the ReAct agent to explore and extract documents."""
  settings = get_settings()
  settings.ensure_dirs()

  agent = build_document_agent(settings)
  result = agent.invoke({"messages": [("user", message)]})

  last_message = result["messages"][-1]
  console.print(last_message.content)


if __name__ == "__main__":
  app()
