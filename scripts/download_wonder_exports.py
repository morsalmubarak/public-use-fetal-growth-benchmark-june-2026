#!/usr/bin/env python3
"""Download CDC WONDER aggregate exports through the official XML API."""

from __future__ import annotations

import csv
import subprocess
import time
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "cdc_wonder_exports"
REQ = OUT / "api_requests"
XML = OUT / "api_xml"


class WonderFormParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.params: dict[str, list[str]] = {}
        self._select_name: str | None = None
        self._select_values: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {k: v if v is not None else "" for k, v in attrs}
        if tag == "input":
            name = attr.get("name")
            if not name or not self._keep_name(name):
                return
            typ = attr.get("type", "").lower()
            value = attr.get("value", "")
            if typ in {"radio", "checkbox"} and "checked" not in attr:
                return
            self.params.setdefault(name, []).append(value)
        elif tag == "select":
            name = attr.get("name")
            self._select_name = name if name and self._keep_name(name) else None
            self._select_values = []
        elif tag == "option" and self._select_name:
            if "selected" in attr:
                self._select_values.append(attr.get("value", ""))

    def handle_endtag(self, tag: str) -> None:
        if tag == "select" and self._select_name:
            if self._select_values:
                self.params[self._select_name] = self._select_values
            self._select_name = None
            self._select_values = []

    @staticmethod
    def _keep_name(name: str) -> bool:
        prefixes = ("B_", "F_", "I_", "M_", "O_", "V_", "VM_")
        return name.startswith(prefixes)


def run_curl(args: list[str], output: Path | None = None) -> str:
    cmd = ["curl", "-fsSL", *args]
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        cmd.extend(["-o", str(output)])
    result = subprocess.run(cmd, cwd=ROOT, capture_output=output is None, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"curl failed with exit {result.returncode}: {' '.join(cmd)}\n{result.stderr}")
    return result.stdout if output is None else ""


def fetch_request_form(url: str, db: str) -> str:
    cookies = OUT / f"{db}.cookies"
    about_html = OUT / f"{db}_about.html"
    form_html = OUT / f"{db}_request_form.html"
    run_curl(["-c", str(cookies), "-b", str(cookies), url], about_html)
    run_curl(
        [
            "-c",
            str(cookies),
            "-b",
            str(cookies),
            "-d",
            "stage=about&action-I+Agree=I+Agree",
            f"https://wonder.cdc.gov/controller/datarequest/{db}",
        ],
        form_html,
    )
    return form_html.read_text(encoding="utf-8", errors="replace")


def set_param(params: dict[str, list[str]], name: str, values: str | list[str]) -> None:
    params[name] = [values] if isinstance(values, str) else values


def params_to_xml(params: dict[str, list[str]], path: Path) -> None:
    params = dict(params)
    params["accept_datause_restrictions"] = ["true"]
    root = ET.Element("request-parameters")
    for name in sorted(params):
        p = ET.SubElement(root, "parameter")
        n = ET.SubElement(p, "name")
        n.text = name
        values = list(dict.fromkeys(params[name]))
        for value in values:
            v = ET.SubElement(p, "value")
            v.text = value
    ET.indent(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def post_wonder(db: str, request_xml: Path, response_xml: Path) -> None:
    response_xml.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "curl",
        "-sSL",
        "--data-urlencode",
        f"request_xml@{request_xml}",
        f"https://wonder.cdc.gov/controller/datarequest/{db}",
        "-o",
        str(response_xml),
        "-w",
        "%{http_code}",
    ]
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    http = result.stdout.strip()
    if result.returncode != 0 or http != "200":
        detail = response_xml.read_text(errors="replace") if response_xml.exists() else result.stderr
        raise RuntimeError(f"WONDER API failed for {db} with HTTP {http}: {detail[:2000]}")


def response_to_tsv(response_xml: Path, output_tsv: Path) -> int:
    tree = ET.parse(response_xml)
    root = tree.getroot()
    messages = [m.text or "" for m in root.findall(".//message")]
    if messages and root.find(".//data-table") is None:
        raise RuntimeError("\n".join(messages))

    byvars = list(dict.fromkeys(v.attrib.get("code", "") for v in root.findall(".//byvariables/variable")))
    measures = list(dict.fromkeys(m.attrib.get("code", "") for m in root.findall(".//measure-selections/measure")))

    lookup: dict[str, str] = {}
    for v in root.findall(".//dataset/variable"):
        if "code" in v.attrib:
            lookup[v.attrib["code"]] = v.attrib.get("label", v.attrib["code"])
        for h in v.findall("hier-level"):
            if "code" in h.attrib:
                lookup[h.attrib["code"]] = h.attrib.get("label", h.attrib["code"])
    for m in root.findall(".//dataset/measure"):
        if "code" in m.attrib:
            lookup[m.attrib["code"]] = m.attrib.get("label", m.attrib["code"])

    columns = [lookup.get(c, c) for c in byvars + measures]
    n_by = len(byvars)
    n_cols = len(columns)
    last_labels = [""] * n_by
    rows: list[list[str]] = []

    for r in root.findall(".//data-table/r"):
        cells = list(r.findall("c"))
        if any("dt" in c.attrib for c in cells):
            continue
        labels: list[str] = []
        values: list[str] = []
        for c in cells:
            if "l" in c.attrib:
                labels.append(c.attrib["l"])
            if "v" in c.attrib:
                values.append(c.attrib["v"])
            for child in list(c):
                if "v" in child.attrib:
                    values.append(child.attrib["v"])
        if not labels and not values:
            continue
        if len(labels) < n_by:
            labels = last_labels[: n_by - len(labels)] + labels
        labels = labels[:n_by]
        for i, value in enumerate(labels):
            if value:
                last_labels[i] = value
        row = labels + values
        row += [""] * (n_cols - len(row))
        rows.append(row[:n_cols])

    output_tsv.parent.mkdir(parents=True, exist_ok=True)
    with output_tsv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter="\t")
        writer.writerow(columns)
        writer.writerows(rows)
    return len(rows)


def build_query(spec: dict[str, object]) -> tuple[Path, Path, Path]:
    db = str(spec["db"])
    html = fetch_request_form(str(spec["url"]), db)
    parser = WonderFormParser()
    parser.feed(html)
    params = parser.params
    for key, value in spec["overrides"].items():  # type: ignore[union-attr]
        set_param(params, key, value)  # type: ignore[arg-type]
    request_xml = REQ / f"{spec['slug']}.xml"
    response_xml = XML / f"{spec['slug']}.xml"
    output_tsv = OUT / f"{spec['slug']}.txt"
    params_to_xml(params, request_xml)
    return request_xml, response_xml, output_tsv


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    specs = [
        {
            "slug": "natality_expanded_2016_2024_ga_bw_sex_singletons",
            "db": "D149",
            "url": "https://wonder.cdc.gov/natality-expanded-current.html",
            "overrides": {
                "B_1": "D149.V20",
                "B_2": "D149.V34",
                "B_3": "D149.V41",
                "B_4": "D149.V3",
                "B_5": "*None*",
                "O_oe_gestation": "D149.V34",
                "O_weight": "D149.V41",
                "V_D149.V20": "*All*",
                "V_D149.V7": "1",
                "O_show_totals": "true",
                "O_show_zeros": "false",
                "O_show_suppressed": "false",
                "O_title": "Natality expanded 2016-2024 by OE gestational age, birthweight, sex, singletons",
            },
        },
        {
            "slug": "linked_birth_infant_death_expanded_2017_2023_ga_bw_sex_singletons",
            "db": "D159",
            "url": "https://wonder.cdc.gov/lbd-current-expanded.html",
            "overrides": {
                "B_1": "D159.V9",
                "B_2": "D159.V32",
                "B_3": "D159.V41",
                "B_4": "D159.V3",
                "B_5": "*None*",
                "O_oe_gestation": "D159.V32",
                "O_weight": "D159.V41",
                "V_D159.V9": "*All*",
                "V_D159.V15": "1",
                "O_show_totals": "true",
                "O_show_zeros": "false",
                "O_show_suppressed": "false",
                "O_title": "Linked birth infant death expanded 2017-2023 by OE gestational age, birthweight, sex, singletons",
            },
        },
        {
            "slug": "fetal_deaths_expanded_2014_2024_ga_weight_sex_singletons",
            "db": "D150",
            "url": "https://wonder.cdc.gov/fetal-deaths-expanded-current.html",
            "overrides": {
                "B_1": "D150.V20",
                "B_2": "D150.V100",
                "B_3": "D150.V101",
                "B_4": "D150.V3",
                "B_5": "*None*",
                "O_gestation": "D150.V100",
                "O_weight": "D150.V101",
                "V_D150.V20": "*All*",
                "V_D150.V7": "1",
                "O_show_totals": "true",
                "O_show_zeros": "false",
                "O_show_suppressed": "false",
                "O_title": "Fetal deaths expanded 2014-2024 by OE gestational age, delivery weight, sex, singletons",
            },
        },
    ]

    for i, spec in enumerate(specs, start=1):
        print(f"[{i}/{len(specs)}] Building WONDER request: {spec['slug']}", flush=True)
        request_xml, response_xml, output_tsv = build_query(spec)
        if i > 1:
            print("Waiting 16 seconds for CDC WONDER API rate limit...", flush=True)
            time.sleep(16)
        print(f"[{i}/{len(specs)}] Querying CDC WONDER {spec['db']}", flush=True)
        post_wonder(str(spec["db"]), request_xml, response_xml)
        rows = response_to_tsv(response_xml, output_tsv)
        print(f"[{i}/{len(specs)}] Wrote {rows} rows to {output_tsv.relative_to(ROOT)}", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
