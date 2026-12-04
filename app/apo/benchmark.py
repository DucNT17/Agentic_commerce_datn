"""Quantitative Evaluation Benchmark for Baseline vs. APO-Optimized Prompts.

Runs a reproducible held-out evaluation split and measures:
- Structure / Format compliance
- Factual Grounding score (URL validity, score faithfulness, product coverage)
- Hallucination rates (invalid URL rate, score mismatch rate)
- Optional LLM-as-a-Judge score
- Average generation latency (ms)

Usage (from repository root):
    uv run --project app python -m app.apo.benchmark --prompt report_generation --max-samples 10
"""

import argparse
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from loguru import logger

from app.apo.dataset_utils import create_sample_dataset, load_training_dataset, split_dataset
from app.apo.prompt_templates import BUYER_SYSTEM_PROMPT, get_prompt
from app.apo.reward_function import compute_report_reward_detailed
from app.helpers.product_helpers import serialize_products

OPTIMIZED_DIR = Path(__file__).parent.parent / "data" / "optimized_prompts"


def summarize_evaluations(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate per-sample detailed evaluation dicts into summary metrics."""
    if not records:
        return {
            "samples": 0,
            "avg_total_reward": 0.0,
            "avg_structure": 0.0,
            "avg_grounding": 0.0,
            "avg_llm_judge": None,
            "invalid_url_rate": 0.0,
            "score_mismatch_rate": 0.0,
            "avg_latency_ms": 0.0,
        }

    n = len(records)
    llm_scores = [r["llm_judge"] for r in records if r.get("llm_judge") is not None]
    invalid_url_cases = sum(1 for r in records if r.get("grounding_details", {}).get("invalid_urls"))
    mismatch_cases = sum(1 for r in records if r.get("grounding_details", {}).get("score_mismatches"))

    return {
        "samples": n,
        "avg_total_reward": round(sum(r["total"] for r in records) / n, 4),
        "avg_structure": round(sum(r["structure"] for r in records) / n, 4),
        "avg_grounding": round(sum(r["grounding"] for r in records) / n, 4),
        "avg_llm_judge": round(sum(llm_scores) / len(llm_scores), 4) if llm_scores else None,
        "invalid_url_rate": round(invalid_url_cases / n, 4),
        "score_mismatch_rate": round(mismatch_cases / n, 4),
        "avg_latency_ms": round(sum(r.get("latency_ms", 0.0) for r in records) / n, 1),
    }


def format_benchmark_markdown(
    prompt_name: str,
    baseline_summary: Dict[str, Any],
    optimized_summary: Optional[Dict[str, Any]] = None,
) -> str:
    """Render a thesis-ready Markdown comparison table."""
    lines = [
        f"## Benchmark Evaluation: `{prompt_name}`",
        "",
        "| Metric | Baseline | APO Optimized | Delta |",
        "|--------|----------|---------------|-------|",
    ]

    metrics = [
        ("Total Reward (0-1)", "avg_total_reward", True),
        ("Structure Compliance", "avg_structure", True),
        ("Grounding / Factuality", "avg_grounding", True),
        ("LLM-as-a-Judge", "avg_llm_judge", True),
        ("Invalid URL Rate (lower better)", "invalid_url_rate", False),
        ("Score Mismatch Rate (lower better)", "score_mismatch_rate", False),
        ("Avg Latency (ms)", "avg_latency_ms", False),
    ]

    for label, key, _higher_better in metrics:
        base_val = baseline_summary.get(key)
        opt_val = optimized_summary.get(key) if optimized_summary else None
        base_str = "N/A" if base_val is None else str(base_val)
        opt_str = "N/A" if opt_val is None else str(opt_val)
        if isinstance(base_val, (int, float)) and isinstance(opt_val, (int, float)):
            diff = round(opt_val - base_val, 4)
            delta_str = f"{diff:+}"
        else:
            delta_str = "-"
        lines.append(f"| {label} | {base_str} | {opt_str} | {delta_str} |")

    return "\n".join(lines)


def run_benchmark(
    prompt_name: str = "report_generation",
    dataset_path: Optional[str] = None,
    max_samples: int = 10,
    use_llm_judge: bool = False,
) -> Dict[str, Any]:
    from app.apo.train_apo import generate_report_with_prompt

    if dataset_path and Path(dataset_path).exists():
        dataset = load_training_dataset(dataset_path)
    else:
        default_ds = Path(__file__).parent.parent / "data" / "training_dataset.json"
        dataset = load_training_dataset(str(default_ds)) if default_ds.exists() else create_sample_dataset()

    _, eval_split = split_dataset(dataset, train_ratio=0.7)
    eval_samples = (eval_split or dataset)[:max_samples]

    baseline_template = get_prompt(prompt_name).template
    system_prompt = BUYER_SYSTEM_PROMPT.template
    optimized_file = OPTIMIZED_DIR / f"{prompt_name}.txt"
    optimized_template = optimized_file.read_text(encoding="utf-8") if optimized_file.exists() else None

    def _eval_template(template: str, label: str) -> Dict[str, Any]:
        records: List[Dict[str, Any]] = []
        for idx, task in enumerate(eval_samples, 1):
            products_json = serialize_products(task.get("product_list", []))
            started = time.perf_counter()
            generated = generate_report_with_prompt(
                template,
                task.get("user_request", ""),
                products_json,
                system_prompt,
            )
            latency_ms = (time.perf_counter() - started) * 1000
            detailed = compute_report_reward_detailed(
                generated_report=generated,
                task=task,
                use_llm_judge=use_llm_judge,
            )
            detailed["latency_ms"] = round(latency_ms, 1)
            records.append(detailed)
            logger.info(
                "[{}] Sample {}/{}: total={} structure={} grounding={} latency={}ms",
                label,
                idx,
                len(eval_samples),
                detailed["total"],
                detailed["structure"],
                detailed["grounding"],
                detailed["latency_ms"],
            )
        return summarize_evaluations(records)

    baseline_summary = _eval_template(baseline_template, "baseline")
    optimized_summary = _eval_template(optimized_template, "apo") if optimized_template else None

    markdown = format_benchmark_markdown(prompt_name, baseline_summary, optimized_summary)
    report = {
        "timestamp": datetime.now().isoformat(),
        "prompt_name": prompt_name,
        "eval_samples": len(eval_samples),
        "use_llm_judge": use_llm_judge,
        "baseline": baseline_summary,
        "optimized": optimized_summary,
        "markdown": markdown,
    }

    output_path = OPTIMIZED_DIR / f"benchmark_{prompt_name}.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Saved benchmark report to {}", output_path)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark Baseline vs APO Prompts")
    parser.add_argument("--prompt", default="report_generation")
    parser.add_argument("--dataset", default=None)
    parser.add_argument("--max-samples", type=int, default=10)
    parser.add_argument("--use-llm-judge", action="store_true")
    args = parser.parse_args()
    result = run_benchmark(
        prompt_name=args.prompt,
        dataset_path=args.dataset,
        max_samples=args.max_samples,
        use_llm_judge=args.use_llm_judge,
    )
    logger.info("\n{}", result["markdown"])


if __name__ == "__main__":
    main()
