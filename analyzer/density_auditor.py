"""Section-Level Density, Sentence Variety & Jargon Balance Scorer (Issue #203).

Measures per-section word density, bullet length variance (and repeated bullet
starters), and technical-vs-filler word balance to highlight overly dense or
repetitive resumes without altering original text.
"""

from collections import Counter
import math
import re
from typing import Any, Dict, List, Optional, Tuple

from analyzer.section_detector import extract_sections
from analyzer.skills_extractor import _SKILL_PATTERNS

SECTION_TITLES: Dict[str, str] = {
    "contact_info": "Contact Information",
    "summary": "Professional Summary",
    "objective": "Objective",
    "education": "Education",
    "experience": "Work Experience",
    "skills": "Skills",
    "projects": "Projects",
    "certifications": "Certifications",
    "achievements": "Achievements",
    "languages": "Languages",
    "interests": "Interests",
    "publications": "Publications",
    "internships": "Internships",
}

FILLER_WORDS = {
    "very", "really", "just", "basically", "actually", "various", "multiple",
    "several", "effectively", "successfully", "utilize", "utilized", "helped",
    "assisted", "things", "stuff", "responsible", "motivated", "passionate",
    "simply", "literally", "extremely", "highly", "great", "good", "also",
    "etc", "hardworking", "synergy", "dynamic",
}

BULLET_PREFIX_RE = re.compile(r"^[•▪●◦■\-*]+\s+")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9+#.-]*")


def _extract_bullets(text: str) -> List[str]:
    """Extract bullet lines, or fall back to non-empty content lines (>= 3 words)."""
    bullets: List[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if BULLET_PREFIX_RE.match(line):
            cleaned = BULLET_PREFIX_RE.sub("", line).strip()
            if cleaned:
                bullets.append(cleaned)
    return bullets


def _measure_section_density(
    sections: Dict[str, str],
    total_words: int,
) -> Tuple[List[Dict[str, Any]], int]:
    """Compute per-section word density metrics and count dense sections."""
    metrics: List[Dict[str, Any]] = []
    dense_count = 0
    non_empty_count = sum(1 for v in sections.values() if (v or "").strip())

    for key, raw_text in sections.items():
        text = (raw_text or "").strip()
        if not text:
            continue

        norm_key = str(key).strip().lower()
        title = SECTION_TITLES.get(norm_key, str(key).strip().title())
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        word_count = len(WORD_RE.findall(text))
        line_count = len(lines)
        bullet_count = len(_extract_bullets(text))
        avg_words_per_line = round(word_count / line_count, 1) if line_count else 0.0
        max_words_per_line = max((len(WORD_RE.findall(ln)) for ln in lines), default=0)
        share_pct = round((word_count / total_words) * 100, 1) if total_words else 0.0

        if norm_key != "skills" and (
            avg_words_per_line > 24.0
            or max_words_per_line >= 35
            or (non_empty_count >= 3 and share_pct > 55.0 and word_count >= 80)
        ):
            status = "Dense"
            dense_count += 1
        elif word_count < 5:
            status = "Sparse"
        else:
            status = "Balanced"

        metrics.append({
            "section": norm_key,
            "title": title,
            "word_count": word_count,
            "line_count": line_count,
            "bullet_count": bullet_count,
            "avg_words_per_line": avg_words_per_line,
            "word_share_percent": share_pct,
            "density_status": status,
        })

    return metrics, dense_count


def _measure_bullet_variety(resume_text: str) -> Dict[str, Any]:
    """Measure bullet length variance and detect repetitive starter words."""
    bullets = _extract_bullets(resume_text)
    if not bullets:
        return {
            "bullet_count": 0,
            "avg_bullet_words": 0.0,
            "min_bullet_words": 0,
            "max_bullet_words": 0,
            "variance": 0.0,
            "std_dev": 0.0,
            "variety_rating": "No Bullets",
            "repeated_starters": [],
        }

    lengths = [len(WORD_RE.findall(b)) for b in bullets]
    lengths = [ln for ln in lengths if ln > 0]
    if not lengths:
        return {
            "bullet_count": 0,
            "avg_bullet_words": 0.0,
            "min_bullet_words": 0,
            "max_bullet_words": 0,
            "variance": 0.0,
            "std_dev": 0.0,
            "variety_rating": "No Bullets",
            "repeated_starters": [],
        }

    mean_len = sum(lengths) / len(lengths)
    variance = sum((x - mean_len) ** 2 for x in lengths) / len(lengths)
    std_dev = math.sqrt(variance)

    starters = Counter()
    for b in bullets:
        m = WORD_RE.match(b)
        if m:
            starters[m.group(0).lower()] += 1
    repeated_starters = [
        {"word": word, "count": count}
        for word, count in starters.most_common()
        if count >= 3
    ]

    if len(lengths) >= 3 and std_dev < 1.5:
        rating = "Too Uniform"
    elif std_dev > 14.0 or max(lengths) > 38:
        rating = "Too Erratic"
    else:
        rating = "Balanced Variety"

    return {
        "bullet_count": len(lengths),
        "avg_bullet_words": round(mean_len, 1),
        "min_bullet_words": min(lengths),
        "max_bullet_words": max(lengths),
        "variance": round(variance, 2),
        "std_dev": round(std_dev, 2),
        "variety_rating": rating,
        "repeated_starters": repeated_starters,
    }


def _measure_jargon_balance(resume_text: str, total_words: int) -> Dict[str, Any]:
    """Compare technical skill term density against filler/fluff word density."""
    if total_words == 0:
        return {
            "technical_hits": 0,
            "filler_hits": 0,
            "technical_to_filler_ratio": 0.0,
            "technical_density_percent": 0.0,
            "filler_density_percent": 0.0,
            "balance_status": "No Content",
            "top_filler_words": [],
        }

    technical_hits = 0
    for _skill, patterns in _SKILL_PATTERNS:
        for pat in patterns:
            technical_hits += len(pat.findall(resume_text))

    words_lower = [w.lower().strip(".,;:") for w in WORD_RE.findall(resume_text)]
    filler_counts = Counter(w for w in words_lower if w in FILLER_WORDS)
    filler_hits = sum(filler_counts.values())

    tech_density = round((technical_hits / total_words) * 100, 1)
    filler_density = round((filler_hits / total_words) * 100, 1)

    if filler_hits > 0:
        ratio = round(technical_hits / filler_hits, 2)
    else:
        ratio = float(technical_hits) if technical_hits > 0 else 0.0

    if filler_hits > technical_hits and filler_hits >= 2 or filler_density > 6.0:
        status = "Filler Heavy"
    elif tech_density > 35.0 and total_words >= 20:
        status = "Technical Heavy"
    else:
        status = "Balanced"

    top_filler = [
        {"word": word, "count": count}
        for word, count in filler_counts.most_common(5)
    ]

    return {
        "technical_hits": technical_hits,
        "filler_hits": filler_hits,
        "technical_to_filler_ratio": ratio,
        "technical_density_percent": tech_density,
        "filler_density_percent": filler_density,
        "balance_status": status,
        "top_filler_words": top_filler,
    }


def audit_resume_density(
    resume_text: Optional[str],
    resume_sections: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Audit section word density, bullet length variety, and technical-vs-filler balance."""
    raw = (resume_text or "").strip()
    if not raw:
        return {
            "density_score": 0,
            "rating": "No Content",
            "total_words": 0,
            "section_metrics": [],
            "bullet_variety": _measure_bullet_variety(""),
            "jargon_balance": _measure_jargon_balance("", 0),
            "recommendations": ["Upload or paste resume content to run density and balance checks."],
        }

    total_words = len(WORD_RE.findall(raw))
    raw_sections = resume_sections if resume_sections is not None else extract_sections(raw)
    section_metrics, dense_count = _measure_section_density(raw_sections, total_words)
    bullet_variety = _measure_bullet_variety(raw)
    jargon_balance = _measure_jargon_balance(raw, total_words)

    score = 100
    score -= min(30, dense_count * 10)
    if bullet_variety["variety_rating"] == "Too Uniform":
        score -= 10
    elif bullet_variety["variety_rating"] == "Too Erratic":
        score -= 15
    score -= min(15, len(bullet_variety["repeated_starters"]) * 5)

    if jargon_balance["balance_status"] == "Filler Heavy":
        score -= 20
    elif jargon_balance["balance_status"] == "Technical Heavy":
        score -= 10
    elif jargon_balance["filler_hits"] >= 3:
        score -= 5

    density_score = max(0, min(100, score))

    if density_score >= 85:
        rating = "Well-Balanced & Scannable"
    elif density_score >= 65:
        rating = "Good (Minor Density Tweaks)"
    elif density_score >= 40:
        rating = "Dense or Repetitive"
    else:
        rating = "Needs Restructuring"

    recommendations: List[str] = []
    if dense_count > 0:
        dense_names = [m["title"] for m in section_metrics if m["density_status"] == "Dense"]
        recommendations.append(
            f"Trim or split dense lines in: {', '.join(dense_names)} (aim for <= 24 words per line)."
        )
    if bullet_variety["variety_rating"] == "Too Uniform":
        recommendations.append(
            "Vary bullet lengths slightly by pairing concise result lines with one-line technical context."
        )
    elif bullet_variety["variety_rating"] == "Too Erratic":
        recommendations.append(
            "Break up overly long bullets so most lines stay in a scannable 10-25 word range."
        )
    if bullet_variety["repeated_starters"]:
        words = [item["word"] for item in bullet_variety["repeated_starters"]]
        recommendations.append(
            f"Diversify repeated bullet opener(s): {', '.join(words)}."
        )
    if jargon_balance["balance_status"] == "Filler Heavy":
        filler_list = [f["word"] for f in jargon_balance["top_filler_words"][:4]]
        recommendations.append(
            f"Reduce filler wording ({', '.join(filler_list)}) and replace with concrete technical skills and metrics."
        )
    elif jargon_balance["balance_status"] == "Technical Heavy":
        recommendations.append(
            "Balance dense technical terms with short outcome explanations so non-technical reviewers can scan easily."
        )
    if not recommendations:
        recommendations.append(
            "Strong readability balance! Sections are well-proportioned, bullet rhythm varies naturally, and technical terms outweigh filler."
        )

    return {
        "density_score": density_score,
        "rating": rating,
        "total_words": total_words,
        "section_metrics": section_metrics,
        "bullet_variety": bullet_variety,
        "jargon_balance": jargon_balance,
        "recommendations": recommendations,
    }
