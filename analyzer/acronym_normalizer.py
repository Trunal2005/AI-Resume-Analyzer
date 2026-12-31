"""Industry & Role-Specific Keyword Synonym & Acronym Normalizer (Issue #204).

Provides bidirectional acronym/synonym expansion, regional spelling
normalization (UK/US and hyphenated variants), and context-safe matching
to avoid false positives on non-technical acronyms (e.g., '100 ml', '3 pm').
"""

import re
from typing import Any, Dict, List, Optional, Set, Tuple

# Canonical concept -> list of acronyms, aliases, and regional variants
EQUIVALENCE_GROUPS: List[Tuple[str, List[str]]] = [
    ("Machine Learning", ["ML", "Machine-Learning"]),
    ("Deep Learning", ["DL", "Deep-Learning"]),
    ("Natural Language Processing", ["NLP"]),
    ("Artificial Intelligence", ["AI"]),
    ("Computer Vision", ["CV"]),
    ("Large Language Model", ["LLM", "LLMs", "Large Language Models"]),
    ("Retrieval-Augmented Generation", ["RAG", "Retrieval Augmented Generation"]),
    ("Data Science", ["DS"]),
    ("Data Analysis", ["Data Analytics"]),
    ("Exploratory Data Analysis", ["EDA"]),
    ("CI/CD", ["Continuous Integration", "Continuous Delivery", "Continuous Deployment", "CICD", "CI CD"]),
    ("Kubernetes", ["K8s"]),
    ("Amazon Web Services", ["AWS"]),
    ("Google Cloud Platform", ["GCP", "Google Cloud"]),
    ("Microsoft Azure", ["Azure"]),
    ("Infrastructure as Code", ["IaC"]),
    ("Site Reliability Engineering", ["SRE"]),
    ("Object-Oriented Programming", ["OOP", "OOPs", "Object Oriented Programming"]),
    ("Data Structures and Algorithms", ["DSA", "Data Structures & Algorithms"]),
    ("REST API", ["RESTful API", "REST", "Representational State Transfer"]),
    ("Application Programming Interface", ["API", "APIs"]),
    ("Database Management System", ["DBMS"]),
    ("Structured Query Language", ["SQL"]),
    ("PostgreSQL", ["Postgres", "Postgre SQL"]),
    ("JavaScript", ["JS", "ECMAScript"]),
    ("TypeScript", ["TS"]),
    ("Test-Driven Development", ["TDD"]),
    ("User Experience", ["UX"]),
    ("User Interface", ["UI"]),
    ("Quality Assurance", ["QA"]),
    ("Software Development Life Cycle", ["SDLC"]),
    ("Product Management", ["PM", "Product Manager"]),
]

# Regional / spelling variants (bidirectional)
REGIONAL_SYNONYM_GROUPS: List[Tuple[str, List[str]]] = [
    ("optimization", ["optimisation"]),
    ("optimize", ["optimise"]),
    ("visualization", ["visualisation"]),
    ("visualize", ["visualise"]),
    ("analyze", ["analyse"]),
    ("analyzing", ["analysing"]),
    ("modeling", ["modelling"]),
    ("containerization", ["containerisation"]),
    ("organization", ["organisation"]),
    ("customization", ["customisation"]),
    ("behavioral", ["behavioural"]),
    ("frontend", ["front-end", "front end"]),
    ("backend", ["back-end", "back end"]),
    ("fullstack", ["full-stack", "full stack"]),
    ("microservices", ["micro-services"]),
]

# Short acronyms that can collide with ordinary non-tech units/phrases
CONTEXT_GUARDED_ACRONYMS: Set[str] = {"ml", "pm", "cv", "ds", "dl", "ai", "qa"}


def _build_lookup() -> Tuple[Dict[str, str], Dict[str, List[str]]]:
    """Build term->canonical and canonical->all_variants lookups."""
    term_to_canonical: Dict[str, str] = {}
    canonical_to_variants: Dict[str, List[str]] = {}

    for canonical, variants in EQUIVALENCE_GROUPS + REGIONAL_SYNONYM_GROUPS:
        all_forms = [canonical] + list(variants)
        canonical_to_variants[canonical] = list(dict.fromkeys(all_forms))
        for form in all_forms:
            term_to_canonical[form.lower()] = canonical

    return term_to_canonical, canonical_to_variants


_TERM_TO_CANONICAL, _CANONICAL_TO_VARIANTS = _build_lookup()


def normalize_term(term: Optional[str]) -> str:
    """Return the canonical normalized form for a keyword, acronym, or regional variant."""
    cleaned = re.sub(r"\s+", " ", (term or "").strip())
    if not cleaned:
        return ""
    return _TERM_TO_CANONICAL.get(cleaned.lower(), cleaned)


def expand_equivalents(term: Optional[str]) -> List[str]:
    """Return all bidirectional equivalents (acronyms, full forms, regional variants) for a term."""
    cleaned = re.sub(r"\s+", " ", (term or "").strip())
    if not cleaned:
        return []

    canonical = normalize_term(cleaned)
    variants = _CANONICAL_TO_VARIANTS.get(canonical, [cleaned])
    if cleaned.lower() not in {v.lower() for v in variants}:
        variants = variants + [cleaned]
    return list(dict.fromkeys(variants))


def are_terms_equivalent(term_a: Optional[str], term_b: Optional[str]) -> bool:
    """Return True if two terms normalize to the same canonical concept."""
    norm_a = normalize_term(term_a)
    norm_b = normalize_term(term_b)
    if not norm_a or not norm_b:
        return False
    return norm_a.lower() == norm_b.lower()


def _is_context_safe_match(variant: str, text: str, match: re.Match) -> bool:
    """Filter out false-positive short acronym matches such as '100 ml', '3 pm', or 'my CV'."""
    v_lower = variant.lower()
    if v_lower not in CONTEXT_GUARDED_ACRONYMS:
        return True

    matched_surface = match.group(0)
    start, end = match.start(), match.end()
    before = text[max(0, start - 20):start].lower()
    after = text[end:min(len(text), end + 20)].lower()

    if v_lower == "ml":
        if re.search(r"(?:\d|mg/|/)\s*$", before) or re.match(r"^\s*/\s*min\b", after):
            return False

    if v_lower == "pm":
        if re.search(r"(?:\d|am/|/)\s*$", before):
            return False

    if v_lower == "cv":
        if re.search(r"\b(?:my|your|the|attached|upload|resume|curriculum)\s*$", before):
            return False
        if re.match(r"^\s+(?:attached|enclosed|and\s+cover)\b", after):
            return False

    # Ultra-short 2-letter acronyms in lowercase prose must appear in tech/list context
    if len(v_lower) == 2 and matched_surface.islower():
        if not (re.search(r"[,/|:(]\s*$", before) or re.match(r"^\s*[,/|):]", after)):
            return False

    return True


def find_term_in_text(term: Optional[str], text: Optional[str]) -> Optional[str]:
    """Return the matched surface variant if `term` or any equivalent appears context-safely."""
    raw_text = text or ""
    if not raw_text.strip():
        return None

    for variant in expand_equivalents(term):
        escaped = re.escape(variant)
        pattern = re.compile(rf"(?<![\w.]){escaped}(?!\w)", re.IGNORECASE)
        for match in pattern.finditer(raw_text):
            if _is_context_safe_match(variant, raw_text, match):
                return match.group(0)

    return None


def normalize_text_terms(text: Optional[str]) -> Dict[str, Any]:
    """Extract all canonical normalized concepts and surface matches present in text."""
    raw = (text or "").strip()
    if not raw:
        return {"canonical_terms": [], "matches": {}}

    found_terms: List[str] = []
    matches: Dict[str, str] = {}

    for canonical, _variants in EQUIVALENCE_GROUPS + REGIONAL_SYNONYM_GROUPS:
        surface = find_term_in_text(canonical, raw)
        if surface:
            found_terms.append(canonical)
            matches[canonical] = surface

    return {
        "canonical_terms": found_terms,
        "matches": matches,
    }


def match_keywords_with_normalization(
    required_terms: Optional[List[str]],
    resume_text: Optional[str],
) -> Dict[str, Any]:
    """Match required keywords against resume_text using bidirectional normalization."""
    cleaned_required = [str(t).strip() for t in (required_terms or []) if str(t).strip()]
    if not cleaned_required:
        return {
            "matched": [],
            "missing": [],
            "synonym_matches": [],
            "match_percentage": 0,
        }

    matched: List[str] = []
    missing: List[str] = []
    synonym_matches: List[Dict[str, str]] = []

    for req in cleaned_required:
        surface = find_term_in_text(req, resume_text)
        if surface:
            matched.append(req)
            if surface.lower() != req.lower():
                synonym_matches.append({
                    "required": req,
                    "matched_as": surface,
                    "canonical": normalize_term(req),
                })
        else:
            missing.append(req)

    pct = round((len(matched) / len(cleaned_required)) * 100)
    return {
        "matched": matched,
        "missing": missing,
        "synonym_matches": synonym_matches,
        "match_percentage": pct,
    }
