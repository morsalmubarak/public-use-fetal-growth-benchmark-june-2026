#!/usr/bin/env python3
"""Convert the complete markdown audit trail into a standalone Overleaf LaTeX file.

This is intentionally small and local: it handles the markdown patterns used by
docs/provenance/complete_analysis_audit_trail.md, including headings, bullets,
numbered lists, fenced code blocks, inline code, and pipe tables.
"""

from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "provenance" / "complete_analysis_audit_trail.md"
DESTINATIONS = [
    ROOT / "docs" / "provenance" / "complete_analysis_audit_trail.tex",
    ROOT / "deliverables" / "bca_fetal_growth_submission_package" / "complete_analysis_audit_trail.tex",
    ROOT / "deliverables" / "bca_fetal_growth_submission_package" / "provenance" / "complete_analysis_audit_trail.tex",
]


def escape_latex(text: str) -> str:
    """Escape ordinary prose for LaTeX."""
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
        "<": r"\textless{}",
        ">": r"\textgreater{}",
    }
    return "".join(replacements.get(ch, ch) for ch in text)


def detokenized_texttt(text: str) -> str:
    """Typeset inline code robustly."""
    if not text:
        return r"\texttt{}"
    return r"\texttt{\detokenize{" + text.replace("}", r"\}") + "}}"


def inline_markup(text: str) -> str:
    """Convert inline code spans and escape everything else."""
    parts = text.split("`")
    out: list[str] = []
    for index, part in enumerate(parts):
        if index % 2:
            out.append(detokenized_texttt(part))
        else:
            out.append(escape_latex(part))
    return "".join(out)


def strip_heading_number(title: str) -> str:
    return re.sub(r"^\d+(?:\.\d+)*(?:\.)?\s+", "", title).strip()


def split_table_row(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [cell.strip() for cell in line.split("|")]


def is_table_separator(line: str) -> bool:
    cells = split_table_row(line)
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell.strip()) for cell in cells)


def table_column_spec(n_cols: int) -> str:
    if n_cols <= 1:
        width = "0.92\\linewidth"
    elif n_cols == 2:
        width = "0.430\\linewidth"
    elif n_cols == 3:
        width = "0.285\\linewidth"
    elif n_cols == 4:
        width = "0.210\\linewidth"
    elif n_cols == 5:
        width = "0.165\\linewidth"
    else:
        width = f"{0.860 / n_cols:.3f}\\linewidth"
    col = r">{\RaggedRight\arraybackslash}p{" + width + "}"
    return " ".join([col] * n_cols)


def render_table(lines: list[str]) -> list[str]:
    header = split_table_row(lines[0])
    rows = [split_table_row(line) for line in lines[2:]]
    n_cols = len(header)
    spec = table_column_spec(n_cols)
    rendered = [
        r"\begingroup",
        r"\scriptsize",
        r"\setlength{\tabcolsep}{2pt}",
        r"\renewcommand{\arraystretch}{1.15}",
        r"\begin{longtable}{" + spec + "}",
        r"\toprule",
        " & ".join(inline_markup(cell) for cell in header) + r" \\",
        r"\midrule",
        r"\endfirsthead",
        r"\toprule",
        " & ".join(inline_markup(cell) for cell in header) + r" \\",
        r"\midrule",
        r"\endhead",
    ]
    for row in rows:
        row = row + [""] * (n_cols - len(row))
        rendered.append(" & ".join(inline_markup(cell) for cell in row[:n_cols]) + r" \\")
    rendered.extend([r"\bottomrule", r"\end{longtable}", r"\endgroup"])
    return rendered


def close_list(out: list[str], list_state: str | None) -> str | None:
    if list_state == "itemize":
        out.append(r"\end{itemize}")
    elif list_state == "enumerate":
        out.append(r"\end{enumerate}")
    return None


def convert_markdown(md: str) -> str:
    lines = md.splitlines()
    out: list[str] = []
    in_code = False
    list_state: str | None = None
    skip_first_h1 = True
    i = 0

    while i < len(lines):
        line = lines[i].rstrip()

        if line.startswith("```"):
            list_state = close_list(out, list_state)
            if not in_code:
                out.append(r"\begin{lstlisting}")
                in_code = True
            else:
                out.append(r"\end{lstlisting}")
                in_code = False
            i += 1
            continue

        if in_code:
            out.append(line)
            i += 1
            continue

        if line.startswith("|") and i + 1 < len(lines) and is_table_separator(lines[i + 1]):
            list_state = close_list(out, list_state)
            table_lines = [line, lines[i + 1].rstrip()]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i].rstrip())
                i += 1
            out.extend(render_table(table_lines))
            continue

        if not line.strip():
            list_state = close_list(out, list_state)
            out.append("")
            i += 1
            continue

        heading = re.match(r"^(#{1,4})\s+(.*)$", line)
        if heading:
            list_state = close_list(out, list_state)
            level = len(heading.group(1))
            title = strip_heading_number(heading.group(2))
            if level == 1 and skip_first_h1:
                skip_first_h1 = False
                i += 1
                continue
            command = {1: "section", 2: "section", 3: "subsection", 4: "subsubsection"}[level]
            out.append("\\" + command + "{" + inline_markup(title) + "}")
            i += 1
            continue

        bullet = re.match(r"^\s*-\s+(.*)$", line)
        if bullet:
            if list_state != "itemize":
                list_state = close_list(out, list_state)
                out.append(r"\begin{itemize}")
                list_state = "itemize"
            out.append(r"\item " + inline_markup(bullet.group(1)))
            i += 1
            continue

        numbered = re.match(r"^\s*\d+\.\s+(.*)$", line)
        if numbered:
            if list_state != "enumerate":
                list_state = close_list(out, list_state)
                out.append(r"\begin{enumerate}")
                list_state = "enumerate"
            out.append(r"\item " + inline_markup(numbered.group(1)))
            i += 1
            continue

        list_state = close_list(out, list_state)
        out.append(inline_markup(line) + r"\par")
        i += 1

    close_list(out, list_state)
    if in_code:
        out.append(r"\end{lstlisting}")
    return "\n".join(out)


def preamble() -> str:
    return r"""\documentclass[10pt]{article}
\usepackage[letterpaper,margin=0.7in]{geometry}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage{lmodern}
\usepackage{textcomp}
\usepackage{xcolor}
\usepackage{hyperref}
\usepackage{url}
\usepackage{booktabs}
\usepackage{longtable}
\usepackage{array}
\usepackage{ragged2e}
\usepackage{enumitem}
\usepackage{listings}
\usepackage{fancyhdr}
\usepackage{titlesec}
\usepackage{microtype}

\hypersetup{
  colorlinks=true,
  linkcolor=blue!55!black,
  urlcolor=blue!55!black,
  citecolor=blue!55!black
}

\lstset{
  basicstyle=\ttfamily\footnotesize,
  breaklines=true,
  breakatwhitespace=false,
  columns=fullflexible,
  keepspaces=true,
  showstringspaces=false,
  frame=single,
  framerule=0.2pt,
  rulecolor=\color{black!30},
  xleftmargin=0pt,
  xrightmargin=0pt
}

\setlist{nosep,leftmargin=*}
\setlength{\parindent}{0pt}
\setlength{\parskip}{5pt}
\setlength{\emergencystretch}{3em}
\titlespacing*{\section}{0pt}{1.2em}{0.45em}
\titlespacing*{\subsection}{0pt}{0.9em}{0.35em}
\pagestyle{fancy}
\fancyhf{}
\lhead{Complete Analysis Audit Trail}
\rhead{\thepage}
\sloppy

\title{\textbf{Complete Analysis Audit Trail}\\
\large Binary Cellular Analysis Proxy-Equation Public-Data Fetal-Growth Analysis}
\author{Morsal Mubarak}
\date{Prepared for audit and reproducibility review: 2026-05-19}

\begin{document}
\maketitle
\begin{abstract}
This standalone Overleaf document is the LaTeX/PDF version of
\texttt{complete\_analysis\_audit\_trail.md}. It preserves the complete audit
trail for the public-data fetal-growth analysis: data sources, raw file
inventory, fixed-width extraction, inclusion criteria, model construction,
statistical analysis, table and figure lineage, provenance checks, and
regeneration commands.
\end{abstract}
\tableofcontents
\newpage
"""


def main() -> int:
    md = SOURCE.read_text(encoding="utf-8")
    body = convert_markdown(md)
    tex = preamble() + "\n" + body + "\n\\end{document}\n"
    for destination in DESTINATIONS:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(tex, encoding="utf-8")
        print(destination)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
