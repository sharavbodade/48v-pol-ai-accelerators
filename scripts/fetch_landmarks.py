#!/usr/bin/env python3
"""Fetch targeted landmark papers from OpenAlex (TLVR, Switching Bus, 48V VRM, STC) and merge."""

import json
import subprocess
import urllib.parse
from pathlib import Path

QUERIES = [
    ("tlvr_vt", "Trans-Inductor Voltage Regulator coupled inductor transient"),
    ("switching_bus_tpel", "The Switching Bus Converter 48-V-to-1-V"),
    ("stc_48v_12v", "Switched Tank Converter 48V 12V data center"),
    ("lego_pol", "LEGO-PoL 48V 1V voltage regulator"),
    ("dickson_squared", "Dickson-Squared hybrid switched-capacitor 48V 1V"),
    ("48v_vrm_cpes", "48V VRM data center two-stage sigma converter"),
]


def reconstruct_abstract(inv_idx):
    if not inv_idx:
        return ""
    words = [(pos, word) for word, positions in inv_idx.items() for pos in positions]
    words.sort(key=lambda x: x[0])
    return " ".join(w for _, w in words)


def fetch_openalex(query, per_page=6):
    params = urllib.parse.urlencode({
        "search": query,
        "per-page": per_page,
        "filter": "from_publication_date:2015-01-01",
    })
    url = f"https://api.openalex.org/works?{params}"
    res = subprocess.run(
        ["curl", "-sS", "-H", "User-Agent: mailto:ee-research-study@example.org", url],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return json.loads(res.stdout)


def main():
    base_path = Path("/Users/sharavbodade/.gemini/antigravity/scratch/48v-pol-ai-accelerators/scripts/openalex_candidates.json")
    existing = json.loads(base_path.read_text())
    seen = {d["doi"]: d for d in existing}

    added = []
    for tag, q in QUERIES:
        data = fetch_openalex(q, per_page=6)
        for work in data.get("results", []):
            doi = work.get("doi")
            if not doi:
                continue
            doi_clean = doi.replace("https://doi.org/", "").strip()
            if doi_clean in seen:
                if tag not in seen[doi_clean]["tags"]:
                    seen[doi_clean]["tags"].append(tag)
                continue
            loc = work.get("primary_location") or {}
            src = loc.get("source") or {}
            entry = {
                "doi": doi_clean,
                "doi_url": doi,
                "openalex_id": work.get("id"),
                "title": work.get("title", ""),
                "year": work.get("publication_year"),
                "venue": src.get("display_name", ""),
                "authors": [a.get("author", {}).get("display_name", "") for a in work.get("authorships", [])],
                "cited_by_count": work.get("cited_by_count", 0),
                "is_oa": (work.get("open_access") or {}).get("is_oa", False),
                "oa_url": (work.get("open_access") or {}).get("oa_url"),
                "abstract": reconstruct_abstract(work.get("abstract_inverted_index")),
                "tags": [tag],
            }
            seen[doi_clean] = entry
            added.append(entry)

    out = list(seen.values())
    base_path.write_text(json.dumps(out, indent=2))
    print(f"Added {len(added)} landmark candidates (total={len(out)}):")
    for idx, d in enumerate(added, start=len(existing)):
        ab_len = len(d.get("abstract") or "")
        print(f"[{idx:2d}] ({d['year']}, cit={d['cited_by_count']:3d}, ab={ab_len:4d}) {d['tags']} | {d['venue']} | {d['title']} | {d['doi']}")


if __name__ == "__main__":
    main()
