"""GitHub / Project Bullet Impact & Tech-Stack Depth Scorer (Issue #206).

Evaluates each project entry for problem statement/architecture clarity,
tech-stack specificity, and measurable outcome/scale signals, returning
per-project scores and actionable improvement tips.
"""

import re
from typing import Any, Dict, List, Optional, Union

PROJECT_HEADINGS = {
    "projects", "personal projects", "academic projects", "key projects",
    "technical projects", "featured projects", "project experience",
    "open source", "open source projects", "github projects",
}

NON_PROJECT_HEADINGS = {
    "experience", "work experience", "professional experience",
    "employment history", "work history", "education", "academic background",
    "skills", "technical skills", "certifications", "achievements",
    "summary", "professional summary", "objective", "languages",
    "interests", "publications", "contact", "contact information",
    "internships", "internship",
}

TECH_KEYWORDS = {
    "python", "javascript", "typescript", "java", "go", "golang", "rust", "c++", "c#",
    "react", "next.js", "nextjs", "vue", "angular", "svelte", "tailwind",
    "node.js", "nodejs", "express", "fastapi", "flask", "django", "spring boot",
    "postgresql", "postgres", "mysql", "mongodb", "redis", "sqlite", "elasticsearch", "dynamodb",
    "docker", "kubernetes", "k8s", "terraform", "aws", "gcp", "azure", "vercel",
    "graphql", "rest api", "grpc", "websocket", "websockets", "kafka", "rabbitmq", "celery",
    "pytorch", "tensorflow", "scikit-learn", "langchain", "openai", "huggingface",
    "github actions", "ci/cd", "nginx", "linux", "git", "playwright", "pytest",
}

VAGUE_STACK_PHRASES = (
    "various technologies", "modern tech stack", "multiple tools",
    "different frameworks", "latest technologies", "cutting-edge tech",
    "etc.", "and more",
)

PROBLEM_FRAMING_RE = re.compile(
    r"\b(?:built\s+to|designed\s+to|developed\s+to|created\s+to|solves?|solving|"
    r"addresses?|addressing|automated?|automates?|automating|enables?|enabling|eliminates?|"
    r"helps?\s+\w+\s+to|for\s+(?:managing|tracking|analyzing|detecting|monitoring|scheduling))\b",
    re.IGNORECASE,
)

ARCHITECTURE_TERMS = {
    "architecture", "pipeline", "microservice", "microservices", "monorepo",
    "rest api", "graphql", "webhook", "webhooks", "websocket", "websockets",
    "caching", "cache", "queue", "worker", "async", "asynchronous",
    "authentication", "oauth", "jwt", "rbac", "schema", "indexing",
    "sharding", "load balancing", "rate limiting", "ci/cd", "containerized",
    "event-driven", "pub/sub", "etl", "rag", "vector database",
}

METRIC_PATTERN_RE = re.compile(
    r"(?:"
    r"\b\d+(?:\.\d+)?\s*%"
    r"|\b\d+(?:\.\d+)?x\b"
    r"|<\s*\d+(?:\.\d+)?\s*(?:ms|s|sec|seconds?)\b"
    r"|\b\d+(?:,\d{3})*(?:\.\d+)?\+?\s*(?:ms|s|sec|seconds?|users?|requests?|req/s|rps|qps|stars?|forks?|downloads?|records?|rows?|files?|endpoints?|tests?|hours?|days?)\b"
    r"|\$\s*\d+(?:,\d{3})*(?:\.\d+)?[kKmM]?"
    r"|\b\d+(?:\.\d+)?\s*[kKmMbB]\+?\s*(?:users?|requests?|rows?|records?|events?|downloads?|views?)\b"
    r")",
    re.IGNORECASE,
)

OUTCOME_VERBS_RE = re.compile(
    r"\b(?:reduced|reducing|cut|cutting|decreased|decreasing|lowered|lowering|"
    r"improved|improving|increased|increasing|boosted|boosting|accelerated|accelerating|"
    r"sped\s+up|scaled|scaling|served|serving|processed|processing|handled|handling|"
    r"achieved|saved|saving|eliminated|eliminating|deployed|published|adopted)\b",
    re.IGNORECASE,
)

GITHUB_URL_RE = re.compile(r"https?://(?:www\.)?github\.com/[^\s)|,]+", re.IGNORECASE)
BULLET_PREFIX_RE = re.compile(r"^(?:[-*•▪◦]|\d+[.)])\s+")


def _extract_project_lines(text: str) -> List[str]:
    """Extract lines from project sections if known headings exist, else all lines."""
    raw_lines = (text or "").splitlines()
    has_known_headings = any(
        re.sub(r"[:\-–—]+$", "", line.strip()).strip().lower() in (PROJECT_HEADINGS | NON_PROJECT_HEADINGS)
        for line in raw_lines if line.strip()
    )
    if not has_known_headings:
        return raw_lines

    selected: List[str] = []
    in_projects = False
    for line in raw_lines:
        stripped = line.strip()
        if not stripped:
            if in_projects:
                selected.append("")
            continue
        normalized_heading = re.sub(r"[:\-–—]+$", "", stripped).strip().lower()
        if normalized_heading in PROJECT_HEADINGS:
            in_projects = True
            continue
        if normalized_heading in NON_PROJECT_HEADINGS:
            in_projects = False
            continue
        if in_projects:
            selected.append(line)
    return selected


def parse_project_entries(text: Optional[str]) -> List[Dict[str, Any]]:
    """Parse project entries (title, bullets/text, optional GitHub URL) from plain text."""
    if not text or not text.strip():
        return []

    lines = _extract_project_lines(text)
    entries: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None

    def _flush() -> None:
        nonlocal current
        if current and (current["title"] or current["bullets"]):
            combined = " ".join([current["title"]] + current["bullets"]).strip()
            gh = GITHUB_URL_RE.search(combined)
            current["github_url"] = gh.group(0) if gh else None
            entries.append(current)
        current = None

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            # Blank line separates project blocks when we already have bullets
            if current and current["bullets"]:
                _flush()
            continue

        is_bullet = bool(BULLET_PREFIX_RE.match(stripped))
        clean_line = BULLET_PREFIX_RE.sub("", stripped).strip()

        if is_bullet:
            if current is None:
                current = {"title": f"Project {len(entries) + 1}", "bullets": []}
            current["bullets"].append(clean_line)
        else:
            if current is not None and current["bullets"]:
                _flush()
            if current is None:
                current = {"title": clean_line, "bullets": []}
            else:
                # Non-bullet continuation line
                current["bullets"].append(clean_line)

    _flush()
    return entries


def _find_technologies(text: str) -> List[str]:
    """Return sorted unique technologies detected in project text."""
    lower = text.lower()
    found: List[str] = []
    for tech in sorted(TECH_KEYWORDS):
        # Use boundary-safe matching so 'go' doesn't match 'good' or 'c++' works cleanly
        escaped = re.escape(tech)
        if re.search(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", lower):
            found.append(tech)
    return found


def score_project_entry(entry: Union[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Score a single project entry across problem statement, tech-stack depth, and outcomes."""
    if isinstance(entry, str):
        title = entry.strip().splitlines()[0] if entry.strip() else "Untitled Project"
        bullets = [line.strip() for line in entry.strip().splitlines()[1:] if line.strip()]
        raw_text = entry.strip()
        gh_match = GITHUB_URL_RE.search(raw_text)
        github_url = gh_match.group(0) if gh_match else None
    else:
        title = str(entry.get("title") or "Untitled Project").strip()
        raw_bullets = entry.get("bullets") or entry.get("description") or []
        if isinstance(raw_bullets, str):
            bullets = [b.strip() for b in raw_bullets.splitlines() if b.strip()]
        else:
            bullets = [str(b).strip() for b in raw_bullets if str(b).strip()]
        raw_text = " ".join([title] + bullets).strip()
        github_url = entry.get("github_url")
        if not github_url:
            gh_match = GITHUB_URL_RE.search(raw_text)
            github_url = gh_match.group(0) if gh_match else None

    lower = raw_text.lower()

    # 1. Problem statement & architecture clarity (0-30)
    has_problem_framing = bool(PROBLEM_FRAMING_RE.search(raw_text))
    arch_hits = sorted(
        term for term in ARCHITECTURE_TERMS
        if re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", lower)
    )
    problem_score = 0
    if has_problem_framing:
        problem_score += 18
    problem_score += min(12, len(arch_hits) * 6)
    problem_score = min(30, problem_score)

    # 2. Tech-stack specificity & depth (0-35)
    techs = _find_technologies(raw_text)
    has_vague_stack = any(phrase in lower for phrase in VAGUE_STACK_PHRASES)
    tech_score = min(25, len(techs) * 6)
    # Depth bonus when technologies are paired with architecture/usage context rather than just listed
    if techs and (arch_hits or len(bullets) >= 1 and len(raw_text.split()) >= 14):
        tech_score += 10
    if has_vague_stack and len(techs) < 2:
        tech_score = max(0, tech_score - 8)
    tech_score = min(35, tech_score)

    # 3. Measurable outcome & scale signals (0-35)
    metrics = [m.group(0).strip() for m in METRIC_PATTERN_RE.finditer(raw_text)]
    has_outcome_verb = bool(OUTCOME_VERBS_RE.search(raw_text))
    outcome_score = 0
    if metrics:
        outcome_score += min(25, 15 + (len(metrics) - 1) * 5)
    if has_outcome_verb:
        outcome_score += 10
    outcome_score = min(35, outcome_score)

    total_score = problem_score + tech_score + outcome_score
    if total_score >= 75:
        rating = "strong"
    elif total_score >= 45:
        rating = "moderate"
    else:
        rating = "needs_detail"

    suggestions: List[str] = []
    if problem_score < 18:
        suggestions.append(
            "Clarify the problem solved and system architecture (e.g., 'Built to automate X using an async worker pipeline')."
        )
    if len(techs) < 2 or tech_score < 20:
        suggestions.append(
            "Name specific frameworks, databases, or infrastructure and explain their role (e.g., 'Redis for session caching' instead of generic stack lists)."
        )
    if not metrics:
        suggestions.append(
            "Add measurable outcomes or scale signals (e.g., latency reduction, user count, test coverage, or GitHub stars/downloads)."
        )

    return {
        "title": title,
        "github_url": github_url,
        "score": total_score,
        "rating": rating,
        "breakdown": {
            "problem_statement": problem_score,
            "tech_stack_specificity": tech_score,
            "measurable_outcomes": outcome_score,
        },
        "signals": {
            "has_problem_statement": has_problem_framing,
            "architecture_terms": arch_hits,
            "technologies": techs,
            "metrics": metrics,
        },
        "suggestions": suggestions,
    }


def score_projects(
    resume_or_projects: Union[str, List[Union[str, Dict[str, Any]]], None],
) -> Dict[str, Any]:
    """Evaluate all project entries in a resume or structured project list.

    Args:
        resume_or_projects: Plain resume text or a list of project dicts/strings.

    Returns:
        Dictionary with per-project scores, overall_score (0-100), project_count,
        deduplicated recommendations, and a concise summary.
    """
    if isinstance(resume_or_projects, str):
        entries = parse_project_entries(resume_or_projects)
    elif isinstance(resume_or_projects, list):
        entries = [e for e in resume_or_projects if e]
    else:
        entries = []

    if not entries:
        return {
            "projects": [],
            "project_count": 0,
            "overall_score": 0,
            "recommendations": [
                "Add 2-3 technical projects with a clear problem statement, specific tech stack, and measurable outcomes."
            ],
            "summary": "No project entries were detected to score.",
        }

    scored = [score_project_entry(entry) for entry in entries]
    overall_score = round(sum(p["score"] for p in scored) / len(scored))
    recommendations = list(dict.fromkeys(
        tip for project in scored for tip in project["suggestions"]
    ))

    strong_count = sum(1 for p in scored if p["rating"] == "strong")
    summary = (
        f"Evaluated {len(scored)} project(s) with an average impact score of "
        f"{overall_score}/100 ({strong_count} strong)."
    )

    return {
        "projects": scored,
        "project_count": len(scored),
        "overall_score": overall_score,
        "recommendations": recommendations,
        "summary": summary,
    }
