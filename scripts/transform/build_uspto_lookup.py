"""USPTO assignee lookup: extract assignees and candidate names for company matching."""
from __future__ import annotations

import logging
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))

try:
    from thefuzz import process, fuzz
except ImportError:  # pragma: no cover
    process = None  # type: ignore[assignment]
    fuzz = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

NS = {
    "patent": "urn:us:gov:doc:uspto:patent",
}


def parse_padx_files(xml_files: list[Path], limit: Optional[int] = None) -> pd.DataFrame:
    rows = []
    for i, path in enumerate(xml_files, 1):
        if limit and i > limit:
            break
        try:
            tree = ET.parse(path)
        except ET.ParseError:
            continue
        root = tree.getroot()
        for doc in root.findall(".//patent:assignment", NS) or root.findall(".//assignment"):
            doc_id = doc.attrib.get("docID", "")
            recorded = doc.attrib.get(" recorded", "")
            for assignor in doc.findall(".//patent:assignor", NS) or doc.findall(".//assignor"):
                for assignee in doc.findall(".//patent:assignee", NS) or doc.findall(".//assignee"):
                    name = (assignee.findtext("patent:name", default="", namespaces=NS) or "").strip()
                    if not name:
                        continue
                    rows.append(
                        {
                            "doc_id": doc_id,
                            "recorded_date": recorded,
                            "assignee_name": name,
                        }
                    )
    logger.info("Parsed USPTO assignee rows: %d", len(rows))
    return pd.DataFrame(rows)


def score_candidates(
    assignee_name: str,
    sec_names: dict,
    min_score: int = 85,
    limit: int = 3,
) -> list[dict]:
    results = []
    matches = process.extract(
        assignee_name.lower(),
        list(sec_names.keys()),
        scorer=fuzz.token_set_ratio,
        limit=limit,
    )
    for match_name, score, _ in matches:
        if score < min_score:
            continue
        results.append(
            {
                "assignee_name": assignee_name,
                "matched_name": match_name,
                "score": score,
                "company_id": sec_names[match_name],
            }
        )
    return results


# Equivalent input contract expected from scripts/transform/build_uspto_lookup.py.
