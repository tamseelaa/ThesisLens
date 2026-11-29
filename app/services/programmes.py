"""Two-tier Degree-Programme Finder: direct thesis metadata first, curated inferred matches second."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np

from app.models.database import get_connection, init_db
from app.services.embeddings import DEFAULT_EMBEDDING_MODEL, encode_passages, encode_query
from app.services.retrieval import calculate_similarity

# Curated fallback list aligned with Metropolia's actual degree programmes observed in Theseus
CURATED_PROGRAMMES = [
    {
        "code": "ict",
        "name": "Information and Communications Technology",
        "school": "School of Smart Solutions",
        "level": "Bachelor / Master",
        "description": "Software engineering, AI, machine learning, IoT, cloud computing, mobile development, and cybersecurity.",
        "keywords": ["ai", "machine learning", "iot", "software", "cloud", "cybersecurity", "edge ai", "mobile"],
        "source_url": "https://www.metropolia.fi/en/academics/bachelors-degrees/information-technology",
        "last_verified": "2026-11-29",
    },
    {
        "code": "automation-eng",
        "name": "Automation Engineering",
        "school": "School of Smart Solutions",
        "level": "Bachelor / Master",
        "description": "Industrial automation, robotics, control systems, PLC programming, and predictive maintenance.",
        "keywords": ["automation", "robotics", "control", "manufacturing", "predictive maintenance", "plc"],
        "source_url": "https://www.metropolia.fi/en/academics/bachelors-degrees",
        "last_verified": "2026-11-29",
    },
    {
        "code": "energy-env-eng",
        "name": "Energy and Environmental Engineering",
        "school": "School of Clean and Sustainable Solutions",
        "level": "Bachelor / Master",
        "description": "Renewable energy, solar power, smart grids, energy efficiency, circular economy, and sustainability.",
        "keywords": ["energy", "solar", "smart grid", "sustainability", "circular economy", "environment"],
        "source_url": "https://www.metropolia.fi/en/academics/bachelors-degrees",
        "last_verified": "2026-11-29",
    },
    {
        "code": "construction-eng",
        "name": "Civil and Construction Engineering",
        "school": "School of Real Estate and Construction",
        "level": "Bachelor / Master",
        "description": "Sustainable construction, BIM, smart buildings, HVAC, building services, and project management.",
        "keywords": ["construction", "bim", "smart buildings", "hvac", "lvi", "rakentaminen"],
        "source_url": "https://www.metropolia.fi/en/academics/bachelors-degrees",
        "last_verified": "2026-11-29",
    },
    {
        "code": "industrial-mgmt",
        "name": "Industrial Management",
        "school": "School of Industrial Engineering",
        "level": "Bachelor / Master",
        "description": "Operations management, supply chain, lean processes, digital twins, and AI adoption in industry.",
        "keywords": ["industrial management", "operations", "supply chain", "lean", "digital twin", "logistics"],
        "source_url": "https://www.metropolia.fi/en/academics/bachelors-degrees",
        "last_verified": "2026-11-29",
    },
    {
        "code": "nursing",
        "name": "Nursing",
        "school": "School of Health Care",
        "level": "Bachelor / Master",
        "description": "Clinical nursing, patient safety, acute care, health technology, and nursing orientation.",
        "keywords": ["nursing", "hoitotyö", "healthcare", "patient", "clinical", "sairaanhoitaja"],
        "source_url": "https://www.metropolia.fi/en/academics/bachelors-degrees",
        "last_verified": "2026-11-29",
    },
    {
        "code": "social-sciences",
        "name": "Social Sciences",
        "school": "School of Well-being",
        "level": "Bachelor / Master",
        "description": "Social services, early childhood education, rehabilitation, and community well-being.",
        "keywords": ["social services", "sosiaaliala", "varhaiskasvatus", "wellbeing", "counseling"],
        "source_url": "https://www.metropolia.fi/en/academics/bachelors-degrees",
        "last_verified": "2026-11-29",
    },
    {
        "code": "business-mgmt",
        "name": "Business Management, Administration and Marketing",
        "school": "Metropolia Business School",
        "level": "Bachelor / Master",
        "description": "Business administration, marketing analytics, leadership, e-commerce, and international logistics.",
        "keywords": ["business", "marketing", "leadership", "johtaminen", "logistics", "management"],
        "source_url": "https://www.metropolia.fi/en/academics/bachelors-degrees",
        "last_verified": "2026-11-29",
    },
    {
        "code": "biotech-food",
        "name": "Biotechnology, Food Industry",
        "school": "School of Clean and Sustainable Solutions",
        "level": "Bachelor",
        "description": "Bioprocesses, laboratory diagnostics, IVD regulatory compliance, chemistry, and food technology.",
        "keywords": ["biotechnology", "ivd", "laboratory", "chemistry", "food", "diagnostics"],
        "source_url": "https://www.metropolia.fi/en/academics/bachelors-degrees",
        "last_verified": "2026-11-29",
    },
    {
        "code": "media-design",
        "name": "Media",
        "school": "School of Culture and Creative Industries",
        "level": "Bachelor / Master",
        "description": "Digital media, XR/3D visualization, animation, audiovisual production, music, and UX design.",
        "keywords": ["media", "design", "xr", "animation", "audio", "music", "ux"],
        "source_url": "https://www.metropolia.fi/en/academics/bachelors-degrees",
        "last_verified": "2026-11-29",
    },
]


def seed_curated_programmes(db_path: str | Path) -> int:
    """Seed the curated ~10-programme reference table in SQLite, removing stale codes."""
    init_db(db_path)
    valid_codes = [p["code"] for p in CURATED_PROGRAMMES]
    placeholders = ",".join("?" for _ in valid_codes)
    with get_connection(db_path) as conn:
        conn.execute(f"DELETE FROM programmes WHERE code NOT IN ({placeholders})", valid_codes)
        for prog in CURATED_PROGRAMMES:
            conn.execute(
                """
                INSERT INTO programmes (code, name, school, level, description, keywords, source_url, last_verified)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(code) DO UPDATE SET
                    name = excluded.name,
                    school = excluded.school,
                    level = excluded.level,
                    description = excluded.description,
                    keywords = excluded.keywords,
                    source_url = excluded.source_url,
                    last_verified = excluded.last_verified
                """,
                (
                    prog["code"],
                    prog["name"],
                    prog["school"],
                    prog["level"],
                    prog["description"],
                    json.dumps(prog["keywords"], ensure_ascii=False),
                    prog["source_url"],
                    prog["last_verified"],
                ),
            )
        conn.commit()
        return int(conn.execute("SELECT COUNT(*) FROM programmes").fetchone()[0])


def find_programmes(
    query: str,
    related_theses: list[dict[str, Any]],
    db_path: str | Path,
    model_name: str = DEFAULT_EMBEDDING_MODEL,
    query_encoder: Optional[Callable[[str, str], np.ndarray]] = None,
    passage_encoder: Optional[Callable[[list[str], str], np.ndarray]] = None,
    top_inferred: int = 3,
    min_inferred_similarity: float = 0.80,
    themes: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Return direct metadata programme associations separately from inferred semantic matches."""
    direct_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for thesis in related_theses:
        raw_prog = (thesis.get("degree_program") or "").strip()
        if not raw_prog:
            continue
        for part in [p.strip() for p in raw_prog.split(";") if p.strip()]:
            direct_groups[part].append(
                {
                    "oai_id": thesis["oai_id"],
                    "title": thesis["title"],
                    "source_url": thesis["source_url"],
                    "similarity": thesis.get("similarity", 0.0),
                }
            )

    direct_matches = [
        {
            "programme": name,
            "match_type": "direct_metadata",
            "thesis_count": len(records),
            "supporting_theses": records[:5],
        }
        for name, records in sorted(direct_groups.items(), key=lambda kv: len(kv[1]), reverse=True)
    ]

    seed_curated_programmes(db_path)
    with get_connection(db_path) as conn:
        prog_rows = [dict(r) for r in conn.execute("SELECT * FROM programmes ORDER BY id").fetchall()]

    inferred_matches: list[dict[str, Any]] = []
    if prog_rows and query.strip():
        q_enc = query_encoder or encode_query
        p_enc = passage_encoder or encode_passages

        combined_query = query.strip()
        if themes:
            combined_query = f"{combined_query} ({', '.join(themes[:5])})"

        prog_texts = [
            f"{p['name']} ({p['school']}): {p['description']} Keywords: {', '.join(json.loads(p['keywords'] or '[]'))}"
            for p in prog_rows
        ]
        q_vec = q_enc(combined_query, model_name)
        p_vecs = p_enc(prog_texts, model_name)
        sims = calculate_similarity(q_vec, p_vecs)

        ranked_idx = np.argsort(-sims)[:top_inferred]
        for idx in ranked_idx:
            sim_val = float(sims[int(idx)])
            if sim_val < min_inferred_similarity:
                continue
            p = prog_rows[int(idx)]
            inferred_matches.append(
                {
                    "programme": p["name"],
                    "school": p["school"],
                    "level": p["level"],
                    "match_type": "related (inferred)",
                    "similarity": round(sim_val, 4),
                    "description": p["description"],
                    "source_url": p["source_url"],
                    "last_verified": p["last_verified"],
                }
            )

    return {
        "direct_matches": direct_matches,
        "inferred_matches": inferred_matches,
        "note": "Direct matches come from thesis metadata; inferred matches are semantic similarities to official programme descriptions and do not imply supervision.",
    }
