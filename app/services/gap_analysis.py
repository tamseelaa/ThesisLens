"""Deterministic research gap analysis, theme co-occurrence, and evidence indicators."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np

from app.services.embeddings import DEFAULT_EMBEDDING_MODEL
from app.services.retrieval import BaseReranker, retrieve_relevant_theses

# Calibrated thresholds for intfloat/multilingual-e5-small on Metropolia theses:
# Unrelated pairs typically score ~0.78-0.82; genuinely related theses score >= 0.84.
STRONG_MEAN_SIM = 0.855
WEAK_MEAN_SIM = 0.825
STRONG_MIN_RECORDS = 5
WEAK_MIN_RECORDS = 2


def _parse_list(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()]
    if not raw:
        return []
    try:
        parsed = json.loads(str(raw))
        if isinstance(parsed, list):
            return [str(x).strip() for x in parsed if str(x).strip()]
    except (json.JSONDecodeError, TypeError):
        pass
    return [str(raw).strip()] if str(raw).strip() else []


def normalize_theme(raw_theme: str) -> str:
    """Normalize a keyword or subject string into a canonical lowercase theme."""
    cleaned = " ".join(raw_theme.lower().split()).strip()
    if (
        "degree programme" in cleaned
        or "tutkinto-ohjelma" in cleaned
        or "koulutusohjelma" in cleaned
        or "master's degree" in cleaned
        or "(in english)" in cleaned
        or cleaned in {"opinnäytteet", "opinnäytetyöt", "opinnäytetyö", "theses", "thesis"}
    ):
        return ""
    return cleaned


def extract_themes(theses: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract normalized theme counts and supporting thesis references from retrieved records."""
    theme_counts: Counter[str] = Counter()
    theme_theses: dict[str, list[dict[str, Any]]] = defaultdict(list)
    per_thesis_themes: dict[int, list[str]] = {}
    theses_with_themes = 0

    for thesis in theses:
        raw_items = _parse_list(thesis.get("keywords")) + _parse_list(thesis.get("subject"))
        unique_themes: list[str] = []
        seen: set[str] = set()
        for item in raw_items:
            norm = normalize_theme(item)
            if norm and len(norm) > 1 and norm not in seen:
                seen.add(norm)
                unique_themes.append(norm)

        tid = int(thesis["thesis_id"])
        per_thesis_themes[tid] = unique_themes
        if unique_themes:
            theses_with_themes += 1
            for theme in unique_themes:
                theme_counts[theme] += 1
                theme_theses[theme].append(
                    {
                        "thesis_id": tid,
                        "oai_id": thesis["oai_id"],
                        "title": thesis["title"],
                        "source_url": thesis["source_url"],
                    }
                )

    ranked_themes = [
        {
            "theme": theme,
            "count": count,
            "supporting_theses": theme_theses[theme][:5],
        }
        for theme, count in theme_counts.most_common()
    ]

    return {
        "themes": ranked_themes,
        "theme_counts": dict(theme_counts),
        "per_thesis_themes": per_thesis_themes,
        "theses_with_themes": theses_with_themes,
        "total_theses": len(theses),
    }


def find_theme_intersections(
    per_thesis_themes: dict[int, list[str]],
    theme_counts: dict[str, int],
    min_theme_count: int = 3,
    max_pair_count: int = 1,
) -> list[dict[str, Any]]:
    """Identify established theme pairs that co-occur rarely (underexplored intersections)."""
    established = sorted(
        theme for theme, count in theme_counts.items() if count >= min_theme_count
    )
    if len(established) < 2:
        return []

    established_set = set(established)
    pair_counts: Counter[tuple[str, str]] = Counter()
    pair_theses: dict[tuple[str, str], list[int]] = defaultdict(list)

    for tid, themes in per_thesis_themes.items():
        relevant = sorted(t for t in set(themes) if t in established_set)
        for a, b in combinations(relevant, 2):
            pair = (a, b)
            pair_counts[pair] += 1
            pair_theses[pair].append(tid)

    intersections: list[dict[str, Any]] = []
    for a, b in combinations(established, 2):
        co_count = pair_counts.get((a, b), 0)
        if co_count <= max_pair_count:
            intersections.append(
                {
                    "theme_a": a,
                    "theme_b": b,
                    "theme_a_count": theme_counts[a],
                    "theme_b_count": theme_counts[b],
                    "co_occurrence_count": co_count,
                    "supporting_thesis_ids": pair_theses.get((a, b), []),
                    "category": "underexplored_intersection",
                }
            )

    intersections.sort(
        key=lambda item: (
            item["co_occurrence_count"],
            -(item["theme_a_count"] + item["theme_b_count"]),
        )
    )
    return intersections[:10]


def calculate_representation(
    theses: list[dict[str, Any]],
    theme_data: dict[str, Any],
    intersections: list[dict[str, Any]],
    low_rep_threshold: int = 2,
) -> dict[str, Any]:
    """Identify low-representation themes and summarize dataset limitations."""
    low_rep = [
        {
            "theme": t["theme"],
            "count": t["count"],
            "supporting_theses": t["supporting_theses"],
            "category": "low_representation",
        }
        for t in theme_data["themes"]
        if t["count"] <= low_rep_threshold
    ][:10]

    total = len(theses)
    with_themes = theme_data["theses_with_themes"]
    theme_coverage = round(100.0 * with_themes / total, 1) if total else 0.0
    notes: list[str] = []
    if total == 0:
        notes.append("No matching theses found in the indexed Metropolia dataset.")
    elif theme_coverage < 60.0:
        notes.append(
            f"Only {theme_coverage}% of retrieved theses contain keyword/subject metadata; "
            "theme counts should be treated as partial signals."
        )
    notes.append(
        "Observations reflect only the indexed 2,119-thesis Metropolia sample in ThesisLens, "
        "not global research novelty."
    )

    return {
        "low_representation": low_rep,
        "underexplored_intersections": intersections,
        "theme_coverage_pct": theme_coverage,
        "limitations": notes,
    }


def compute_evidence_indicators(
    theses: list[dict[str, Any]],
    relevant_sim_threshold: float = WEAK_MEAN_SIM,
) -> dict[str, Any]:
    """Compute side-by-side evidence quality components and rule-based Strong/Weak/Insufficient label."""
    if not theses:
        return {
            "mean_similarity": 0.0,
            "max_similarity": 0.0,
            "distinct_records": 0,
            "supporting_records": 0,
            "year_min": None,
            "year_max": None,
            "year_spread": 0,
            "metadata_completeness_pct": 0.0,
            "label": "Insufficient",
            "rationale": "No theses retrieved for this query.",
        }

    sims = [float(t.get("similarity", 0.0)) for t in theses]
    top_sims = sims[: min(5, len(sims))]
    mean_sim = round(sum(top_sims) / len(top_sims), 4)
    max_sim = round(max(sims), 4)
    supporting = [
        t
        for t in theses
        if float(t.get("similarity", 0.0)) >= relevant_sim_threshold or t.get("fts_matched")
    ]

    years = sorted(
        int(str(t["publication_date"])[:4])
        for t in supporting
        if t.get("publication_date") and str(t["publication_date"])[:4].isdigit()
    )
    year_min = years[0] if years else None
    year_max = years[-1] if years else None
    year_spread = (year_max - year_min) if (year_min is not None and year_max is not None) else 0

    completeness_scores = []
    for t in supporting:
        has_abs = 1 if (t.get("abstract") or "").strip() else 0
        has_kw = 1 if (_parse_list(t.get("keywords")) or _parse_list(t.get("subject"))) else 0
        has_prog = 1 if (t.get("degree_program") or "").strip() else 0
        completeness_scores.append((has_abs + has_kw + has_prog) / 3.0)
    completeness_pct = (
        round(100.0 * sum(completeness_scores) / len(completeness_scores), 1)
        if completeness_scores
        else 0.0
    )

    fts_hits = sum(1 for t in theses[:10] if t.get("fts_matched"))

    if len(supporting) >= STRONG_MIN_RECORDS and (
        mean_sim >= STRONG_MEAN_SIM or (mean_sim >= WEAK_MEAN_SIM and fts_hits >= 3)
    ):
        label = "Strong"
        match_word = "match" if fts_hits == 1 else "matches"
        rationale = (
            f"{len(supporting)} supporting theses found with top-5 mean similarity {mean_sim:.3f} "
            f"and {fts_hits} lexical keyword {match_word}."
        )
    elif len(supporting) >= WEAK_MIN_RECORDS and (mean_sim >= WEAK_MEAN_SIM or fts_hits >= 1):
        label = "Weak"
        rec_word = "record" if len(supporting) == 1 else "records"
        rationale = (
            f"Limited evidence: {len(supporting)} loosely/moderately related {rec_word} "
            f"(top-5 mean similarity {mean_sim:.3f}); treat patterns cautiously."
        )
    else:
        label = "Insufficient"
        rec_word = "record" if len(supporting) == 1 else "records"
        rationale = (
            f"Insufficient evidence in the indexed dataset (top-5 mean similarity {mean_sim:.3f}, "
            f"{len(supporting)} supporting {rec_word} above threshold)."
        )

    return {
        "mean_similarity": mean_sim,
        "max_similarity": max_sim,
        "distinct_records": len(theses),
        "supporting_records": len(supporting),
        "year_min": year_min,
        "year_max": year_max,
        "year_spread": year_spread,
        "metadata_completeness_pct": completeness_pct,
        "label": label,
        "rationale": rationale,
    }


def build_proposal_template(
    query: str,
    related_theses: list[dict[str, Any]],
    theme_data: dict[str, Any],
    representation: dict[str, Any],
    evidence: dict[str, Any],
) -> dict[str, Any]:
    """Build the 9-section structured proposal skeleton from deterministic analysis."""
    top_themes = [t["theme"] for t in theme_data["themes"][:5]]
    intersections = representation["underexplored_intersections"]
    low_rep = representation["low_representation"]

    if evidence["label"] == "Insufficient":
        opportunity = (
            "Insufficient supporting theses in the indexed Metropolia collection to propose "
            "a grounded research gap."
        )
    elif intersections:
        first = intersections[0]
        opportunity = (
            f"Underexplored intersection in indexed Metropolia theses: '{first['theme_a']}' "
            f"({first['theme_a_count']} theses) and '{first['theme_b']}' ({first['theme_b_count']} theses) "
            f"co-occur in only {first['co_occurrence_count']} record(s)."
        )
    elif low_rep:
        first_low = low_rep[0]
        opportunity = (
            f"Low-representation theme within retrieved results: '{first_low['theme']}' "
            f"appears in {first_low['count']} retrieved record(s)."
        )
    else:
        opportunity = "Established topic area with multiple overlapping themes; refine scope to a specific sub-domain."

    refs = [
        {
            "oai_id": t["oai_id"],
            "title": t["title"],
            "publication_date": t["publication_date"],
            "similarity": t["similarity"],
            "source_url": t["source_url"],
        }
        for t in related_theses[:5]
    ]

    return {
        "research_title": f"Exploratory Study: {query}",
        "background": (
            f"Preliminary evidence scan across {evidence['supporting_records']} supporting Metropolia theses "
            f"(out of {evidence['distinct_records']} candidates checked; evidence level: {evidence['label']})."
        ),
        "observed_research_landscape": (
            f"Top observed themes: {', '.join(top_themes)}."
            if top_themes
            else "No recurring keyword/subject themes detected in the retrieved set."
        ),
        "potential_research_opportunity": opportunity,
        "research_question": (
            f"What applied research directions around '{query}' remain underexplored across "
            f"{', '.join(top_themes[:3])} in Metropolia's thesis archive?"
            if evidence["label"] != "Insufficient" and top_themes
            else (
                f"What applied research opportunities exist for '{query}' within Metropolia's thesis context?"
                if evidence["label"] != "Insufficient"
                else "Refused/deferred: gather broader sources before formulating a thesis question."
            )
        ),
        "objectives": [
            "Map existing Metropolia thesis methodologies in the retrieved evidence set.",
            "Validate whether the observed low co-occurrence reflects a genuine local RDI need.",
            "Design a scoped empirical or prototype evaluation.",
        ],
        "suggested_methodology": "Pending Day 4 grounded LLM synthesis (or manual scoping from cited records).",
        "supporting_thesis_references": refs,
        "limitations": representation["limitations"],
        "evidence_level": evidence["label"],
    }


def analyze_topic(
    query: str,
    db_path: str | Path,
    top_k: int = 30,
    min_theme_count: int = 3,
    max_pair_count: int = 1,
    low_rep_threshold: int = 2,
    model_name: str = DEFAULT_EMBEDDING_MODEL,
    query_encoder: Optional[Callable[[str, str], np.ndarray]] = None,
    reranker: Optional[BaseReranker] = None,
) -> dict[str, Any]:
    """Run full deterministic topic, gap, and evidence analysis for a research query."""
    related = retrieve_relevant_theses(
        query=query,
        db_path=db_path,
        top_k=top_k,
        model_name=model_name,
        query_encoder=query_encoder,
        reranker=reranker,
    )
    evidence = compute_evidence_indicators(related)

    # Only analyze theses that actually pass the relevance threshold;
    # when evidence is Insufficient, withhold gap/intersection claims to avoid noise.
    supporting = [
        t
        for t in related
        if float(t.get("similarity", 0.0)) >= WEAK_MEAN_SIM or t.get("fts_matched")
    ]

    if evidence["label"] == "Insufficient":
        theme_data = {
            "themes": [],
            "theme_counts": {},
            "per_thesis_themes": {},
            "theses_with_themes": 0,
            "total_theses": len(supporting),
        }
        intersections: list[dict[str, Any]] = []
        representation = {
            "low_representation": [],
            "underexplored_intersections": [],
            "theme_coverage_pct": 0.0,
            "limitations": [
                "Insufficient relevant theses in the indexed 2,119-thesis Metropolia sample; "
                "gap analysis and theme intersections are withheld to avoid misleading results from unrelated records."
            ],
        }
        proposal_template = build_proposal_template(
            query=query,
            related_theses=supporting,
            theme_data=theme_data,
            representation=representation,
            evidence=evidence,
        )
    else:
        theme_data = extract_themes(supporting)
        intersections = find_theme_intersections(
            per_thesis_themes=theme_data["per_thesis_themes"],
            theme_counts=theme_data["theme_counts"],
            min_theme_count=min_theme_count,
            max_pair_count=max_pair_count,
        )
        representation = calculate_representation(
            theses=supporting,
            theme_data=theme_data,
            intersections=intersections,
            low_rep_threshold=low_rep_threshold,
        )
        proposal_template = build_proposal_template(
            query=query,
            related_theses=supporting,
            theme_data=theme_data,
            representation=representation,
            evidence=evidence,
        )

    return {
        "query": query,
        "thresholds": {
            "top_k": top_k,
            "min_theme_count": min_theme_count,
            "max_pair_count": max_pair_count,
            "low_rep_threshold": low_rep_threshold,
            "strong_mean_similarity": STRONG_MEAN_SIM,
            "weak_mean_similarity": WEAK_MEAN_SIM,
        },
        "evidence_indicators": evidence,
        "related_theses": supporting,
        "themes": theme_data["themes"],
        "intersections": intersections,
        "representation": representation,
        "proposal_template": proposal_template,
    }
