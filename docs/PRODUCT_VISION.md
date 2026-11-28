# ThesisLens for Metropolia — Product Vision

## Problem Statement
Metropolia University of Applied Sciences produces thousands of bachelor's and master's theses archived in Theseus.fi. However, discovering what Metropolia has already investigated, which degree programmes are involved, and which topic intersections remain underexplored requires manually searching and reading scattered records.

## Product Concept
**ThesisLens** is an evidence-grounded research intelligence and opportunity discovery platform for Metropolia students, researchers, and RDI staff.

### Core Question Answered
> *What research has Metropolia already conducted in this area, which degree programmes are associated with it, and what potentially underexplored research directions could be worth investigating?*

## Key Design Principles
1. **Real Data First:** Grounded in live Metropolia thesis metadata harvested via Theseus OAI-PMH (`xoai`), never synthetic or fabricated records.
2. **Local-First & Privacy-Aware:** Semantic embeddings and local LLM inference (Ollama) run locally by default so confidential user research ideas are never sent to external APIs without explicit user consent.
3. **Deterministic Analysis Before LLM Synthesis:** Topic themes and underexplored intersections are computed deterministically from keyword/subject co-occurrence counts; the LLM only words hypotheses from the validated evidence packet.
4. **Honest Scope & Refusal:** The system identifies potential opportunities within the indexed Metropolia dataset—it never claims global research novelty, and refuses or qualifies answers when evidence is weak or absent.
