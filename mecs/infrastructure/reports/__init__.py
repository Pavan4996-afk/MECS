from __future__ import annotations

from enum import Enum

from mecs.domain.entities import ReportData
from mecs.infrastructure.reports.csv_export import render_csv
from mecs.infrastructure.reports.html import render_html
from mecs.infrastructure.reports.json_export import render_json
from mecs.infrastructure.reports.markdown import render_markdown
from mecs.infrastructure.reports.pdf import render_pdf


class ReportFormat(str, Enum):
    MARKDOWN = "markdown"
    HTML = "html"
    CSV = "csv"
    JSON = "json"
    PDF = "pdf"

    @property
    def label(self) -> str:
        return {
            ReportFormat.MARKDOWN: "Markdown (.md)",
            ReportFormat.HTML: "HTML (.html)",
            ReportFormat.CSV: "CSV (.csv)",
            ReportFormat.JSON: "JSON (.json)",
            ReportFormat.PDF: "PDF (.pdf)",
        }[self]


_EXTENSIONS: dict[ReportFormat, str] = {
    ReportFormat.MARKDOWN: ".md",
    ReportFormat.HTML: ".html",
    ReportFormat.CSV: ".csv",
    ReportFormat.JSON: ".json",
    ReportFormat.PDF: ".pdf",
}


def extension_for(fmt: ReportFormat) -> str:
    return _EXTENSIONS[fmt]


def render(data: ReportData, fmt: ReportFormat) -> str | bytes:
    if fmt is ReportFormat.MARKDOWN:
        return render_markdown(data)
    if fmt is ReportFormat.HTML:
        return render_html(data)
    if fmt is ReportFormat.CSV:
        return render_csv(data)
    if fmt is ReportFormat.JSON:
        return render_json(data)
    if fmt is ReportFormat.PDF:
        return render_pdf(data)
    raise ValueError(f"unknown report format: {fmt}")


__all__ = [
    "ReportFormat",
    "extension_for",
    "render",
    "render_csv",
    "render_html",
    "render_json",
    "render_markdown",
    "render_pdf",
]
