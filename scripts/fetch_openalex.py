#!/usr/bin/env python3
"""Query OpenAlex API for 48V-to-PoL power delivery literature and save raw results."""

import json
import subprocess
import urllib.parse
from pathlib import Path

QUERIES = [
    ("48v_pol_arch", "48V point of load data center AI accelerator power architecture"),
    ("hybrid_sc_48v", "48V to 1V hybrid switched capacitor Dickson converter"),
    ("switching_bus", "48V to 1V switching bus converter data center"),
    ("tlvr_multiphase", "trans-inductor voltage regulator TLVR multiphase buck"),
    ("gan_48v_pol", "GaN 48V to 1V OR 48V to 12V converter data center"),
    ("series_cap_buck", "series capacitor buck 48V 1V multiphase"),
    ("ibc_48v_12v", "48V to 12V intermediate bus converter switched tank LLC data center"),
    ("direct_48v_buck", "direct 48V to 1V buck converter high step down ratio"),
]


def reconstruct_abstract(inv_idx):
    if not inv_idx:
        return ""
    words = []
    for word, positions in inv_idx.items():
        for pos in positions:
            words.append((pos, word))
    words.sort(key=lambda x: x[0])
    return " ".join(w for _, w in words)


def fetch_openalex(query, per_page=15):
    params = urllib.parse.urlencode({
        "search": query,
        "per-page": per_page,
        "filter": "from_publication_date:2016-01-01",
    })
    url = f"https://api.openalex.org/works?{params}"
    res = subprocess.run(
        ["curl", "-sS", "-H", "User-Agent: mailto:ee-research-study@example.org", url],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    data = json.loads(res.stdout)
    if "results" not in data:
        print(f"  WARN: OpenAlex response keys={list(data.keys())} msg={str(data)[:200]}")
    return data


def main():
    seen = {}
    for tag, q in QUERIES:
        print(f"Searching OpenAlex [{tag}]: {q}")
        data = fetch_openalex(q, per_page=12)
        for work in data.get("results", []):
            doi = work.get("doi")
            if not doi:
                continue
            doi_clean = doi.replace("https://doi.org/", "").strip()
            if doi_clean in seen:
                seen[doi_clean]["tags"].append(tag)
                continue
            venue = ""
            loc = work.get("primary_location") or {}
            src = loc.get("source") or {}
            venue = src.get("display_name", "")
            authors = [
                a.get("author", {}).get("display_name", "")
                for a in work.get("authorships", [])
            ]
            seen[doi_clean] = {
                "doi": doi_clean,
                "doi_url": doi,
                "openalex_id": work.get("id"),
                "title": work.get("title", ""),
                "year": work.get("publication_year"),
                "venue": venue,
                "authors": authors,
                "cited_by_count": work.get("cited_by_count", 0),
                "is_oa": (work.get("open_access") or {}).get("is_oa", False),
                "oa_url": (work.get("open_access") or {}).get("oa_url"),
                "abstract": reconstruct_abstract(work.get("abstract_inverted_index")),
                "tags": [tag],
            }

    out_path = Path("/Users/sharavbodade/.gemini/antigravity/scratch/48v-pol-ai-accelerators/scripts/openalex_candidates.json")
    out_path.write_text(json.dumps(list(seen.values()), indent=2))
    print(f"Saved {len(seen)} unique candidates with DOIs to {out_path}")


if __name__ == "__main__":
    main()
