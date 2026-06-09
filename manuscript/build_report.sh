#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

pdflatex main.tex
bibtex main || true
pdflatex main.tex
pdflatex main.tex

pdflatex supplement.tex
bibtex supplement || true
pdflatex supplement.tex
pdflatex supplement.tex

