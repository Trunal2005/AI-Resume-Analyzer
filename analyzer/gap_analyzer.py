"""Employment Gap & Overlap Timeline Explainer with Constructive Tips (Issue #205).

Detects unexplained employment gaps (>3 months) and overlapping dates from
resume text or structured role timelines, providing clear, non-punitive
feedback and constructive framing suggestions.
"""

from datetime import date
import re
from typing import Any, Dict, List, Optional, Tuple, Union

MONTH_MAP: Dict[str, int] = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

PRESENT_TOKENS = {"present", "current", "now", "ongoing", "till date", "to date"}

EXPERIENCE_HEADINGS = {
    "experience", "work experience", "professional experience",
    "employment history", "work history", "employment",
    "career history", "internships", "internship",
}

NON_EXPERIENCE_HEADINGS = {
    "education", "academic background", "skills", "technical skills",
    "projects", "certifications", "achievements", "summary",
    "professional summary", "objective", "languages", "interests",
    "publications", "contact", "contact information",
}

EXPLANATION_KEYWORDS: Dict[str, str] = {
    "sabbatical": "sabbatical",
    "parental": "parental or family leave",
    "maternity": "parental or family leave",
    "paternity": "parental or family leave",
    "caregiving": "caregiving responsibilities",
    "caregiver": "caregiving responsibilities",
    "family": "family responsibilities",
    "freelance": "freelance or consulting work",
    "consulting": "freelance or consulting work",
    "consultant": "freelance or consulting work",
    "independent": "independent project work",
    "study": "education or upskilling",
    "degree": "education or upskilling",
    "mba": "education or upskilling",
    "bootcamp": "education or upskilling",
    "fellowship": "fellowship or research",
    "volunteer": "volunteering",
    "career break": "career break",
    "health": "personal or health leave",
    "relocation": "relocation",
}

_MONTH_NAME_PATTERN = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
)
_SINGLE_DATE_PATTERN = (
    rf"(?:{_MONTH_NAME_PATTERN}\s*,?\s*\d{{4}}"
    rf"|\d{{4}}-\d{{1,2}}"
    rf"|\d{{1,2}}/\d{{4}}"
    rf"|\d{{4}})"
)
_END_DATE_PATTERN = rf"(?:{_SINGLE_DATE_PATTERN}|Present|Current|Now|Ongoing|Till\s+Date|To\s+Date)"
_DATE_RANGE_RE = re.compile(
    rf"(?P<start>{_SINGLE_DATE_PATTERN})\s*(?:-|–|—|\bto\b)\s*(?P<end>{_END_DATE_PATTERN})",
    re.IGNORECASE,
)


def _parse_single_date(
    token: str,
    is_end: bool = False,
    reference_date: Optional[date] = None,
) -> Optional[Tuple[date, bool]]:
    """Parse a single date string into (date_at_month_start, is_current)."""
    cleaned = re.sub(r"\s+", " ", (token or "").strip().strip(","))
    if not cleaned:
        return None

    ref = reference_date or date.today()
    lower = cleaned.lower()
    if lower in PRESENT_TOKENS:
        return date(ref.year, ref.month, 1), True

    # Month Name + Year (e.g., "Jan 2020", "September, 2021")
    m = re.match(rf"^({_MONTH_NAME_PATTERN})\s*,?\s*(\d{{4}})$", cleaned, re.IGNORECASE)
    if m:
        month = MONTH_MAP[m.group(1).lower()]
        year = int(m.group(2))
        return date(year, month, 1), False

    # YYYY-MM
    m = re.match(r"^(\d{4})-(\d{1,2})$", cleaned)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
        if 1 <= month <= 12:
            return date(year, month, 1), False

    # MM/YYYY
    m = re.match(r"^(\d{1,2})/(\d{4})$", cleaned)
    if m:
        month, year = int(m.group(1)), int(m.group(2))
        if 1 <= month <= 12:
            return date(year, month, 1), False

    # Year only (YYYY)
    m = re.match(r"^(\d{4})$", cleaned)
    if m:
        year = int(m.group(1))
        month = 12 if is_end else 1
        return date(year, month, 1), False

    return None


def _month_diff(start: date, end: date) -> int:
    """Return signed month difference (end - start) in whole months."""
    return (end.year - start.year) * 12 + (end.month - start.month)


def _format_month(d: date) -> str:
    """Format a date as 'Mon YYYY'."""
    return d.strftime("%b %Y")


def _classify_role_type(title: str) -> str:
    """Classify role type from title/context for tailored overlap tips."""
    lower = (title or "").lower()
    if "intern" in lower:
        return "internship"
    if any(tok in lower for tok in ("part-time", "part time", "freelance", "contract", "consultant", "teaching assistant")):
        return "part_time_or_contract"
    if "volunteer" in lower:
        return "volunteer"
    return "full_time"


def _extract_experience_lines(text: str) -> List[str]:
    """Extract lines from experience/internship sections if headings exist, else all lines."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    has_known_headings = any(
        re.sub(r"[:\-–—]+$", "", line).strip().lower() in (EXPERIENCE_HEADINGS | NON_EXPERIENCE_HEADINGS)
        for line in lines
    )
    if not has_known_headings:
        return lines

    selected: List[str] = []
    in_experience = False
    for line in lines:
        normalized_heading = re.sub(r"[:\-–—]+$", "", line).strip().lower()
        if normalized_heading in EXPERIENCE_HEADINGS:
            in_experience = True
            continue
        if normalized_heading in NON_EXPERIENCE_HEADINGS:
            in_experience = False
            continue
        if in_experience:
            selected.append(line)
    return selected


def parse_timeline_entries(
    text: Optional[str],
    reference_date: Optional[date] = None,
) -> List[Dict[str, Any]]:
    """Extract role timeline entries from plain resume text."""
    if not text or not text.strip():
        return []

    lines = _extract_experience_lines(text)
    entries: List[Dict[str, Any]] = []

    for idx, line in enumerate(lines):
        match = _DATE_RANGE_RE.search(line)
        if not match:
            continue

        start_parsed = _parse_single_date(match.group("start"), is_end=False, reference_date=reference_date)
        end_parsed = _parse_single_date(match.group("end"), is_end=True, reference_date=reference_date)
        if not start_parsed or not end_parsed:
            continue

        start_dt, _ = start_parsed
        end_dt, is_current = end_parsed
        if start_dt > end_dt:
            continue

        # Derive role title from non-date text on the same line or preceding line
        title_part = (line[:match.start()] + " " + line[match.end():]).strip(" |•-–—(),")
        if not title_part and idx > 0 and not _DATE_RANGE_RE.search(lines[idx - 1]):
            title_part = lines[idx - 1].strip(" |•-–—")
        title = title_part or f"Role {len(entries) + 1}"

        entries.append({
            "title": title,
            "start_date": start_dt,
            "end_date": end_dt,
            "is_current": is_current,
            "role_type": _classify_role_type(title),
        })

    return entries


def _normalize_structured_entries(
    entries: List[Dict[str, Any]],
    reference_date: Optional[date] = None,
) -> List[Dict[str, Any]]:
    """Normalize caller-supplied structured role dictionaries."""
    normalized: List[Dict[str, Any]] = []
    for idx, item in enumerate(entries):
        raw_start = item.get("start_date") or item.get("start")
        raw_end = item.get("end_date") or item.get("end") or "Present"

        if isinstance(raw_start, date):
            start_dt = date(raw_start.year, raw_start.month, 1)
        else:
            parsed = _parse_single_date(str(raw_start or ""), is_end=False, reference_date=reference_date)
            if not parsed:
                continue
            start_dt = parsed[0]

        if isinstance(raw_end, date):
            end_dt = date(raw_end.year, raw_end.month, 1)
            is_current = False
        else:
            parsed = _parse_single_date(str(raw_end), is_end=True, reference_date=reference_date)
            if not parsed:
                continue
            end_dt, is_current = parsed

        if start_dt > end_dt:
            continue

        title = str(item.get("title") or item.get("role") or f"Role {idx + 1}").strip()
        role_type = str(item.get("role_type") or _classify_role_type(title))
        normalized.append({
            "title": title,
            "start_date": start_dt,
            "end_date": end_dt,
            "is_current": is_current,
            "role_type": role_type,
        })
    return normalized


def _detect_gap_explanation(raw_text: str) -> Optional[str]:
    """Check whether resume text includes common career-break explanations."""
    lower = (raw_text or "").lower()
    for keyword, label in EXPLANATION_KEYWORDS.items():
        if re.search(rf"\b{re.escape(keyword)}\b", lower):
            return label
    return None


def _build_gap_tip(duration_months: int, explanation: Optional[str]) -> str:
    """Return a constructive, non-punitive framing tip for an employment gap."""
    if explanation:
        return (
            f"This {duration_months}-month gap appears related to {explanation}. "
            "Consider adding a brief one-line timeline entry (e.g., 'Career Break — "
            f"{explanation.capitalize()}') so recruiters and ATS tools see the context clearly."
        )
    if duration_months <= 6:
        return (
            f"A {duration_months}-month transition is common and rarely raises concerns. "
            "If helpful, mention any upskilling, coursework, or independent projects from this period."
        )
    return (
        f"For this {duration_months}-month gap, consider adding a concise, neutral entry "
        "covering freelance work, certifications, caregiving, or independent projects to frame "
        "the period constructively without over-explaining."
    )


def _build_overlap_tip(role_a: Dict[str, Any], role_b: Dict[str, Any], duration_months: int) -> str:
    """Return a constructive framing tip for overlapping role dates."""
    types = {role_a["role_type"], role_b["role_type"]}
    if "internship" in types or "part_time_or_contract" in types or "volunteer" in types:
        return (
            f"'{role_a['title']}' and '{role_b['title']}' overlap by {duration_months} month(s). "
            "Explicitly label the internship, part-time, or contract role (e.g., 'Part-Time' or "
            "'Concurrent') so reviewers know it was intentional and not a date typo."
        )
    return (
        f"'{role_a['title']}' and '{role_b['title']}' overlap by {duration_months} month(s). "
        "If these roles were concurrent (such as consulting alongside a full-time role), add "
        "'(Part-Time)' or '(Concurrent)' to clarify; otherwise verify the start/end months."
    )


def analyze_employment_timeline(
    resume_or_entries: Union[str, List[Dict[str, Any]], None],
    min_gap_months: int = 3,
    reference_date: Optional[date] = None,
) -> Dict[str, Any]:
    """Analyze employment timeline for gaps (>min_gap_months) and overlapping dates.

    Args:
        resume_or_entries: Plain resume text or list of role dicts with start/end dates.
        min_gap_months: Minimum gap in months before flagging (default: 3, i.e. >3 months).
        reference_date: Optional reference date for 'Present'/'Current' roles.

    Returns:
        Dictionary containing parsed roles, detected gaps, overlaps, constructive
        tips, and a non-punitive timeline summary.
    """
    raw_text = resume_or_entries if isinstance(resume_or_entries, str) else ""
    if isinstance(resume_or_entries, list):
        roles = _normalize_structured_entries(resume_or_entries, reference_date=reference_date)
    elif isinstance(resume_or_entries, str):
        roles = parse_timeline_entries(resume_or_entries, reference_date=reference_date)
    else:
        roles = []

    if not roles:
        return {
            "roles": [],
            "gaps": [],
            "overlaps": [],
            "tips": [
                "Include clear 'Month YYYY - Month YYYY' dates on each role so reviewers "
                "and ATS parsers can follow your career timeline accurately."
            ],
            "summary": "No dated employment entries were detected to analyze.",
            "has_unexplained_gaps": False,
            "has_overlaps": False,
        }

    sorted_roles = sorted(roles, key=lambda r: (r["start_date"], r["end_date"]))
    explanation_hint = _detect_gap_explanation(raw_text)

    gaps: List[Dict[str, Any]] = []
    overlaps: List[Dict[str, Any]] = []

    # Track the role with the furthest end date so concurrent roles do not create false gaps
    active_anchor = sorted_roles[0]

    for idx in range(1, len(sorted_roles)):
        curr = sorted_roles[idx]
        prev = sorted_roles[idx - 1]

        # Check overlap against any earlier role whose end_date extends past curr.start_date
        for prior in sorted_roles[:idx]:
            overlap_months = _month_diff(curr["start_date"], prior["end_date"])
            if overlap_months > 0:
                overlap_end = min(prior["end_date"], curr["end_date"])
                actual_overlap = _month_diff(curr["start_date"], overlap_end)
                if actual_overlap > 0:
                    overlaps.append({
                        "roles": [prior["title"], curr["title"]],
                        "overlap_start": _format_month(curr["start_date"]),
                        "overlap_end": _format_month(overlap_end),
                        "duration_months": actual_overlap,
                        "tip": _build_overlap_tip(prior, curr, actual_overlap),
                    })

        gap_months = _month_diff(active_anchor["end_date"], curr["start_date"])
        if gap_months > min_gap_months:
            explained = explanation_hint is not None
            gaps.append({
                "start_date": _format_month(active_anchor["end_date"]),
                "end_date": _format_month(curr["start_date"]),
                "duration_months": gap_months,
                "explained": explained,
                "explanation_hint": explanation_hint,
                "between_roles": [active_anchor["title"], curr["title"]],
                "tip": _build_gap_tip(gap_months, explanation_hint),
            })

        if curr["end_date"] > active_anchor["end_date"]:
            active_anchor = curr
        elif prev["end_date"] > active_anchor["end_date"]:
            active_anchor = prev

    tips = list(dict.fromkeys(
        [g["tip"] for g in gaps] + [o["tip"] for o in overlaps]
    ))
    unexplained_count = sum(1 for g in gaps if not g["explained"])

    if not gaps and not overlaps:
        summary = (
            f"Analyzed {len(sorted_roles)} role(s): your timeline is continuous "
            "with no unexplained gaps (>3 months) or overlapping dates."
        )
    else:
        parts = [f"Analyzed {len(sorted_roles)} role(s):"]
        if gaps:
            parts.append(
                f"found {len(gaps)} employment gap(s) over {min_gap_months} months "
                f"({unexplained_count} unexplained)"
            )
        if overlaps:
            parts.append(f"found {len(overlaps)} overlapping date period(s)")
        parts.append("See constructive framing tips to present your timeline clearly.")
        summary = " ".join(parts)

    formatted_roles = [
        {
            "title": r["title"],
            "start_date": _format_month(r["start_date"]),
            "end_date": "Present" if r["is_current"] else _format_month(r["end_date"]),
            "is_current": r["is_current"],
            "role_type": r["role_type"],
        }
        for r in sorted_roles
    ]

    return {
        "roles": formatted_roles,
        "gaps": gaps,
        "overlaps": overlaps,
        "tips": tips,
        "summary": summary,
        "has_unexplained_gaps": unexplained_count > 0,
        "has_overlaps": len(overlaps) > 0,
    }
