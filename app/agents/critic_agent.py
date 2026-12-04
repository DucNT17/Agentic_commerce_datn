"""Deterministic Grounding & Factuality Critic for BuyerAgent outputs.

Verifies generated shopping reports and comparisons against the actual retrieved
``product_list`` and Python-computed ``scored_products`` with zero extra LLM latency:
- Checks all cited Markdown URLs belong to retrieved products (catches hallucinated links)
- Checks cited weighted scores against system-computed totals (catches invented/altered scores)
- Checks product coverage and structural completeness
"""

import re
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from loguru import logger

from app.graph.activity import emit_activity
from app.graph.state import AgentState

_MARKDOWN_LINK_RE = re.compile(r"(?<!!)\[[^\]]+\]\((https?://[^)\s]+)\)")
_WEIGHTED_SCORE_RE = re.compile(r"\*\*(\d+(?:\.\d+)?)/10\*\*")


def _as_dict(item: Any) -> Dict[str, Any]:
    if isinstance(item, dict):
        return item
    if hasattr(item, "model_dump"):
        return item.model_dump()
    return dict(getattr(item, "__dict__", {}))


def _normalize_url(url: str) -> str:
    parsed = urlparse(url.strip())
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{parsed.path.rstrip('/')}"


def evaluate_report_grounding(
    report: str,
    product_list: Optional[List[Any]] = None,
    scored_products: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Deterministically verify factual grounding of a generated shopping report.

    Returns a structured dict containing ``grounding_score`` (0.0-1.0),
    ``invalid_urls``, ``score_mismatches``, ``product_coverage``, and ``issues``.
    """
    if not report or not report.strip():
        return {
            "grounding_score": 0.0,
            "verified_url_count": 0,
            "invalid_urls": [],
            "score_mismatches": [],
            "product_coverage": 0.0,
            "issues": ["Báo cáo trống."],
        }

    products = [_as_dict(p) for p in (product_list or [])]
    if not products:
        return {
            "grounding_score": 1.0,
            "verified_url_count": 0,
            "invalid_urls": [],
            "score_mismatches": [],
            "product_coverage": 1.0,
            "issues": [],
        }

    issues: List[str] = []

    # 1. URL Grounding check (weight: 0.40)
    known_urls = {
        _normalize_url(str(p["url"]))
        for p in products
        if p.get("url") and str(p["url"]).startswith(("http://", "https://"))
    }
    cited_urls = _MARKDOWN_LINK_RE.findall(report)
    invalid_urls: List[str] = []
    verified_url_count = 0
    for url in cited_urls:
        norm = _normalize_url(url)
        if norm in known_urls:
            verified_url_count += 1
        else:
            invalid_urls.append(url)

    if cited_urls:
        url_score = verified_url_count / len(cited_urls)
    else:
        url_score = 0.5  # No links cited when products exist
        issues.append("Báo cáo không gắn link sản phẩm nào từ dữ liệu truy xuất.")

    if invalid_urls:
        issues.append(f"Phát hiện {len(invalid_urls)} đường link không nằm trong product_list.")

    # 2. Score Consistency check (weight: 0.35)
    cited_totals = [round(float(m), 1) for m in _WEIGHTED_SCORE_RE.findall(report)]
    score_mismatches: List[float] = []
    if scored_products:
        expected_totals = {
            round(float(s["weighted_total"]), 1)
            for s in scored_products
            if "weighted_total" in s
        }
        if cited_totals:
            for val in cited_totals:
                if val not in expected_totals:
                    score_mismatches.append(val)
            score_consistency = max(0.0, 1.0 - (len(score_mismatches) / len(cited_totals)))
            if score_mismatches:
                issues.append(
                    f"Phát hiện điểm tổng không khớp bảng hệ thống: {score_mismatches[:5]}."
                )
        else:
            score_consistency = 0.7
    else:
        # No scores computed by system: report must NOT invent weighted totals
        if cited_totals:
            score_mismatches = cited_totals
            score_consistency = 0.0
            issues.append("Hệ thống chưa chấm điểm nhưng báo cáo vẫn tự ghi điểm tổng.")
        else:
            score_consistency = 1.0

    # 3. Product coverage check (weight: 0.25)
    report_lower = report.lower()
    target_pool = products[:5]
    mentioned = 0
    for p in target_pool:
        name = str(p.get("name") or "").strip().lower()
        if not name:
            continue
        snippet = name[:18]
        if snippet in report_lower:
            mentioned += 1
    product_coverage = mentioned / max(len(target_pool), 1)
    if product_coverage < 0.4:
        issues.append(f"Tỷ lệ đề cập sản phẩm truy xuất thấp ({mentioned}/{len(target_pool)}).")

    grounding_score = round(
        (url_score * 0.40) + (score_consistency * 0.35) + (product_coverage * 0.25),
        3,
    )

    return {
        "grounding_score": grounding_score,
        "verified_url_count": verified_url_count,
        "invalid_urls": invalid_urls,
        "score_mismatches": score_mismatches,
        "product_coverage": round(product_coverage, 3),
        "issues": issues,
    }


def critic_node(state: AgentState) -> Dict[str, Any]:
    """LangGraph Critic node: deterministic grounding audit after BuyerAgent."""
    logger.info("--- NODE: CRITIC (Grounding Audit) ---")

    messages = state.get("messages") or []
    report = state.get("final_report") or (
        getattr(messages[-1], "content", "") if messages else ""
    )
    product_list = state.get("product_list") or []
    scored_products = state.get("scored_products") or []

    audit = evaluate_report_grounding(
        report=report,
        product_list=product_list,
        scored_products=scored_products,
    )

    critique_text = "; ".join(audit["issues"]) if audit["issues"] else None
    emit_activity(
        "critic",
        "Kiểm định độ xác thực link & điểm số",
        status="done",
        kind="tool",
        tool="grounding-critic",
        detail=f"Độ xác thực dữ liệu: {round(audit['grounding_score'] * 100)}%",
    )
    logger.info(
        "Critic audit done: grounding_score={} verified_urls={} issues={}",
        audit["grounding_score"],
        audit["verified_url_count"],
        len(audit["issues"]),
    )

    return {
        "critique": critique_text,
        "grounding_report": audit,
        "previous_agent": "critic_agent",
    }
