#!/usr/bin/env python3
"""Verify selected paper DOIs via Crossref API + OpenAlex metadata and generate paper/references.bib."""

import json
import re
import subprocess
import urllib.parse
from pathlib import Path

SELECTED_INDICES = [
    35, 0, 2, 8,          # Cluster 1: 48V AI data center architectures & VPD
    41, 28, 29, 39, 36,   # Cluster 2: Two-stage 48V->12V IBC + multiphase buck
    18, 23, 83, 60,       # Cluster 3: Direct 48V->1V & comparative benchmarks
    87, 13, 74, 72, 79,   # Cluster 4: Hybrid SC / Dickson / Switching Bus / LEGO-PoL
    22, 82,               # Cluster 5: GaN-based 48V->1V converters
    66, 71,               # Cluster 6: TLVR multiphase buck & series-cap TLVR
]


def norm(s):
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def query_crossref(doi):
    url = f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='')}"
    res = subprocess.run(
        ["curl", "-sS", "-H", "User-Agent: ee-research-study/1.0 (mailto:ee-research-study@example.org)", url],
        capture_output=True,
        text=True,
        timeout=25,
    )
    if res.returncode != 0 or not res.stdout.strip().startswith("{"):
        return None
    data = json.loads(res.stdout)
    if data.get("status") != "ok":
        return None
    return data.get("message")


def make_bibkey(authors, year, title, used):
    first = "unknown"
    if authors:
        parts = authors[0].replace(",", " ").split()
        first = re.sub(r"[^a-z]", "", parts[-1].lower()) if parts else "unknown"
    words = [re.sub(r"[^a-z0-9]", "", w.lower()) for w in title.split()]
    stop = {"a", "an", "the", "for", "of", "in", "on", "with", "to", "and", "from", "based"}
    kw = next((w for w in words if len(w) > 2 and w not in stop), "paper")
    base = f"{first}{year}{kw}"
    key = base
    n = 2
    while key in used:
        key = f"{base}{chr(96+n)}"
        n += 1
    used.add(key)
    return key


def format_authors_bib(cr_authors, oa_authors):
    if cr_authors:
        out = []
        for a in cr_authors:
            fam = a.get("family", "").strip()
            giv = a.get("given", "").strip()
            if fam and giv:
                out.append(f"{fam}, {giv}")
            elif fam:
                out.append(fam)
        if out:
            return " and ".join(out)
    return " and ".join(oa_authors)


def main():
    root = Path("/Users/sharavbodade/.gemini/antigravity/scratch/48v-pol-ai-accelerators")
    candidates = json.loads((root / "scripts/openalex_candidates.json").read_text())

    verified = []
    used_keys = set()
    bib_entries = []

    for idx in SELECTED_INDICES:
        oa = candidates[idx]
        doi = oa["doi"]
        cr = query_crossref(doi)

        cr_title = ""
        cr_venue = ""
        cr_year = oa["year"]
        cr_type = "article"
        cr_vol = ""
        cr_issue = ""
        cr_pages = ""
        cr_authors = []
        verified_via = "OpenAlex"
        title_match = False

        if cr:
            cr_title = (cr.get("title") or [""])[0]
            cr_venue = (cr.get("container-title") or [""])[0] or oa["venue"]
            dp = cr.get("published-print") or cr.get("published-online") or cr.get("issued") or {}
            parts = dp.get("date-parts", [[oa["year"]]])
            if parts and parts[0]:
                cr_year = parts[0][0]
            cr_type = cr.get("type", "article")
            cr_vol = cr.get("volume", "")
            cr_issue = cr.get("issue", "")
            cr_pages = cr.get("page", "")
            cr_authors = cr.get("author", [])
            n_oa = norm(oa["title"])
            n_cr = norm(cr_title)
            title_match = (n_oa == n_cr) or (n_oa in n_cr) or (n_cr in n_oa)
            if title_match:
                verified_via = "Crossref+OpenAlex"
            else:
                verified_via = f"Crossref(title_diff)+OpenAlex"
        else:
            cr_title = oa["title"]
            cr_venue = oa["venue"]

        bib_authors = format_authors_bib(cr_authors, oa["authors"])
        display_authors = [
            f"{a.get('given', '')} {a.get('family', '')}".strip()
            for a in cr_authors
        ] if cr_authors else oa["authors"]

        bibkey = make_bibkey(display_authors, cr_year, cr_title or oa["title"], used_keys)

        entry = {
            "bibkey": bibkey,
            "doi": doi,
            "doi_url": f"https://doi.org/{doi}",
            "title": cr_title or oa["title"],
            "authors": display_authors,
            "year": cr_year,
            "venue": cr_venue or oa["venue"],
            "volume": cr_vol,
            "issue": cr_issue,
            "pages": cr_pages,
            "type": cr_type,
            "cited_by_count": oa["cited_by_count"],
            "is_oa": oa["is_oa"],
            "oa_url": oa["oa_url"],
            "verified_via": verified_via,
            "abstract": oa["abstract"],
        }
        verified.append(entry)

        # Build BibTeX
        if "proceedings" in cr_type:
            btype = "inproceedings"
            venue_field = "booktitle"
        elif "arxiv" in doi.lower():
            btype = "misc"
            venue_field = "howpublished"
        else:
            btype = "article"
            venue_field = "journal"

        lines = [f"@{btype}{{{bibkey},"]
        lines.append(f"  author = {{{bib_authors}}},")
        lines.append(f"  title = {{{{{entry['title']}}}}},")
        if btype == "misc":
            lines.append(f"  howpublished = {{arXiv preprint}},")
        else:
            lines.append(f"  {venue_field} = {{{entry['venue']}}},")
        lines.append(f"  year = {{{entry['year']}}},")
        if cr_vol:
            lines.append(f"  volume = {{{cr_vol}}},")
        if cr_issue:
            lines.append(f"  number = {{{cr_issue}}},")
        if cr_pages:
            lines.append(f"  pages = {{{cr_pages}}},")
        lines.append(f"  doi = {{{doi}}},")
        lines.append(f"  url = {{https://doi.org/{doi}}}")
        lines.append("}")
        bib_entries.append("\n".join(lines))

        status = "OK" if "Crossref" in verified_via else "OA-ONLY"
        print(f"[{status:7s}] {bibkey:22s} | {entry['year']} | {doi} | {entry['title'][:70]}")

    (root / "scripts/verified_papers.json").write_text(json.dumps(verified, indent=2))
    (root / "paper/references.bib").write_text("\n\n".join(bib_entries) + "\n")
    print(f"\nVerified {len(verified)} papers. Wrote scripts/verified_papers.json and paper/references.bib.")


if __name__ == "__main__":
    main()
