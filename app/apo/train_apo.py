"""
APO Training Script for Buyer Agent Prompts.

This script orchestrates the APO training process:
1. Load training dataset
2. Initialize APO algorithm
3. Run optimization iterations
4. Save optimized prompts

Usage:
    # Use sample dataset
    python -m app.apo.train_apo
    
    # Use custom dataset
    python -m app.apo.train_apo --dataset data/training_dataset.json
    
    # Specify prompt to optimize
    python -m app.apo.train_apo --prompt report_generation
    
    # Full options
    python -m app.apo.train_apo --dataset data/my_dataset.json --prompt all --iterations 10 --dry-run
"""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from app.apo.prompt_templates import (
    PROMPT_REGISTRY, 
    get_prompt, 
    save_optimized_prompt,
    PromptTemplate
)
from app.apo.dataset_utils import (
    load_training_dataset, 
    create_sample_dataset, 
    validate_dataset,
    split_dataset,
    save_training_dataset
)
from app.apo.reward_function import get_reward_function
from app.helpers.product_helpers import serialize_products
from app.config.config import llm


def generate_report_with_prompt(
    prompt_template: str,
    user_request: str,
    products_json: str,
    system_prompt: str = ""
) -> str:
    """
    Generate a report using the given prompt template.
    
    Args:
        prompt_template: The prompt template to use
        user_request: User's request
        products_json: JSON string of products
        system_prompt: Optional system prompt
        
    Returns:
        Generated report string
    """
    from langchain_core.prompts import ChatPromptTemplate
    
    # Escape braces for LangChain
    products_escaped = products_json.replace("{", "{{").replace("}", "}}")
    
    # Format the prompt
    formatted_prompt = prompt_template.replace("{user_request}", user_request)
    formatted_prompt = formatted_prompt.replace("{products_json}", products_escaped)
    
    # Create messages
    messages = []
    if system_prompt:
        messages.append(("system", system_prompt))
    messages.append(("human", formatted_prompt))
    
    prompt = ChatPromptTemplate.from_messages(messages)
    chain = prompt | llm
    
    response = chain.invoke({})
    return response.content


def evaluate_prompt_on_dataset(
    prompt_template: str,
    dataset: List[Dict[str, Any]],
    prompt_name: str,
    system_prompt: str = "",
    max_samples: int = 10
) -> Dict[str, Any]:
    """
    Evaluate a prompt template on a dataset.
    
    Args:
        prompt_template: The prompt template to evaluate
        dataset: List of training examples
        prompt_name: Name of the prompt (for selecting reward function)
        system_prompt: Optional system prompt
        max_samples: Maximum samples to evaluate (to save API calls)
        
    Returns:
        Dict with evaluation results
    """
    reward_function = get_reward_function(prompt_name)
    
    total_reward = 0.0
    results = []
    
    samples_to_evaluate = dataset[:max_samples]
    
    for idx, task in enumerate(samples_to_evaluate):
        try:
            # Serialize products
            products_json = serialize_products(task.get("product_list", []))
            
            # Generate report
            generated = generate_report_with_prompt(
                prompt_template,
                task.get("user_request", ""),
                products_json,
                system_prompt
            )
            
            # Compute reward
            reward = reward_function(generated, task, use_llm_judge=False)  # Rule-based only for speed
            
            total_reward += reward
            results.append({
                "idx": idx,
                "user_request": task.get("user_request", "")[:50],
                "reward": reward,
                "generated_length": len(generated)
            })
            
            print(f"  Sample {idx + 1}/{len(samples_to_evaluate)}: reward={reward:.3f}")
            
        except Exception as e:
            print(f"  Sample {idx + 1}: Error - {e}")
            results.append({
                "idx": idx,
                "error": str(e),
                "reward": 0.0
            })
    
    avg_reward = total_reward / max(len(samples_to_evaluate), 1)
    
    return {
        "avg_reward": avg_reward,
        "total_samples": len(samples_to_evaluate),
        "results": results
    }


def optimize_prompt_simple(
    prompt_name: str,
    dataset: List[Dict[str, Any]],
    num_iterations: int = 5,
    samples_per_iteration: int = 5
) -> Dict[str, Any]:
    """
    Simple APO-style optimization without the full Agent Lightning framework.
    
    This is a simplified version that:
    1. Evaluates current prompt
    2. Uses LLM to generate critique
    3. Uses LLM to rewrite prompt based on critique
    4. Repeats for num_iterations
    
    Note: For full APO capabilities, use run_apo_training() with Agent Lightning.
    """
    from app.apo.prompt_templates import BUYER_SYSTEM_PROMPT
    
    current_prompt = get_prompt(prompt_name)
    current_template = current_prompt.template
    system_prompt = BUYER_SYSTEM_PROMPT.template
    
    best_template = current_template
    best_reward = 0.0
    
    history = []
    
    print(f"\n🚀 Starting optimization for '{prompt_name}'")
    print(f"   Iterations: {num_iterations}, Samples/iteration: {samples_per_iteration}")
    print("-" * 60)
    
    for iteration in range(num_iterations):
        print(f"\n📍 Iteration {iteration + 1}/{num_iterations}")
        
        # 1. Evaluate current prompt
        eval_results = evaluate_prompt_on_dataset(
            current_template,
            dataset,
            prompt_name,
            system_prompt,
            max_samples=samples_per_iteration
        )
        
        current_reward = eval_results["avg_reward"]
        print(f"   Current avg reward: {current_reward:.3f}")
        
        # Track best
        if current_reward > best_reward:
            best_reward = current_reward
            best_template = current_template
        
        # 2. Generate critique
        critique = _generate_critique(current_template, eval_results)
        print(f"   Critique: {critique[:100]}...")
        
        # 3. Rewrite prompt based on critique
        new_template = _rewrite_prompt(current_template, critique)
        
        if new_template and new_template != current_template:
            current_template = new_template
            print(f"   ✅ Prompt updated (length: {len(new_template)})")
        else:
            print(f"   ⏭️ No significant changes")
        
        history.append({
            "iteration": iteration + 1,
            "avg_reward": current_reward,
            "template_length": len(current_template)
        })
    
    print("\n" + "=" * 60)
    print(f"🎉 Optimization complete!")
    print(f"   Best reward: {best_reward:.3f}")
    print(f"   Best template length: {len(best_template)}")
    
    return {
        "prompt_name": prompt_name,
        "original_template": get_prompt(prompt_name).template,
        "optimized_template": best_template,
        "best_reward": best_reward,
        "history": history
    }


def _generate_critique(prompt_template: str, eval_results: Dict[str, Any]) -> str:
    """Generate a critique of the current prompt based on evaluation results."""
    avg_reward = eval_results.get("avg_reward", 0.5)
    
    critique_prompt = f"""Bạn là chuyên gia về prompt engineering. Phân tích prompt sau và đưa ra nhận xét để cải thiện.

## PROMPT HIỆN TẠI ##
---
{prompt_template[:2000]}
---

## KẾT QUẢ ĐÁNH GIÁ ##
- Điểm trung bình: {avg_reward:.2f}/1.0

## YÊU CẦU ##
Đưa ra 2-3 điểm CẦN CẢI THIỆN cụ thể để prompt tạo ra báo cáo tốt hơn.
Tập trung vào:
1. Cấu trúc báo cáo có rõ ràng không?
2. Hướng dẫn có cụ thể không?
3. Có thiếu section quan trọng nào không?

Trả lời ngắn gọn, mỗi điểm 1 dòng.
"""
    
    try:
        response = llm.invoke(critique_prompt)
        return response.content
    except Exception as e:
        return f"Could not generate critique: {e}"


def _rewrite_prompt(prompt_template: str, critique: str) -> str:
    """Rewrite the prompt based on the critique."""
    rewrite_prompt = f"""Bạn là chuyên gia prompt engineering. Cải thiện prompt dựa trên nhận xét.

## PROMPT GỐC ##
---
{prompt_template}
---

## NHẬN XÉT CẦN CẢI THIỆN ##
{critique}

## YÊU CẦU ##
Viết lại prompt đã được cải thiện. Giữ nguyên các placeholder như {{user_request}}, {{products_json}}.
CHỈ trả về prompt mới, không giải thích.
"""
    
    try:
        response = llm.invoke(rewrite_prompt)
        new_prompt = response.content
        
        # Validate that placeholders are preserved
        if "{user_request}" not in new_prompt and "user_request" not in new_prompt:
            print("   ⚠️ Warning: user_request placeholder missing, keeping original")
            return prompt_template
        
        return new_prompt
    except Exception as e:
        print(f"   ⚠️ Rewrite failed: {e}")
        return prompt_template


def run_apo_training(
    dataset_path: Optional[str] = None,
    prompt_name: str = "report_generation",
    output_dir: str = "data/optimized_prompts",
    n_iterations: int = 5,
    samples_per_iteration: int = 5,
    dry_run: bool = False
):
    """
    Main function to run APO training.
    
    Args:
        dataset_path: Path to training dataset JSON file
        prompt_name: Name of prompt to optimize ("all" for all prompts)
        output_dir: Directory to save optimized prompts
        n_iterations: Number of optimization iterations
        samples_per_iteration: Samples to evaluate per iteration
        dry_run: If True, only evaluate current prompts without optimizing
    """
    print("=" * 60)
    print("🚀 APO Training for Buyer Agent Prompts")
    print("=" * 60)
    
    # 1. Load dataset
    if dataset_path and Path(dataset_path).exists():
        print(f"\n📂 Loading dataset from {dataset_path}")
        dataset = load_training_dataset(dataset_path)
    else:
        print("\n📂 Using sample dataset (no custom dataset provided)")
        dataset = create_sample_dataset()
        
        # Save sample dataset for reference
        sample_path = Path(__file__).parent.parent / "data" / "sample_training_dataset.json"
        save_training_dataset(dataset, str(sample_path))
    
    # Validate dataset
    is_valid, errors = validate_dataset(dataset)
    if not is_valid:
        print(f"❌ Dataset validation failed:")
        for err in errors[:5]:
            print(f"   - {err}")
        return
    
    print(f"✅ Dataset loaded: {len(dataset)} examples")
    
    # 2. Determine which prompts to optimize
    if prompt_name == "all":
        prompts_to_optimize = list(PROMPT_REGISTRY.keys())
    else:
        if prompt_name not in PROMPT_REGISTRY:
            print(f"❌ Unknown prompt: {prompt_name}")
            print(f"   Available: {list(PROMPT_REGISTRY.keys())}")
            return
        prompts_to_optimize = [prompt_name]
    
    print(f"\n🎯 Prompts to optimize: {prompts_to_optimize}")
    
    # 3. Dry run mode - just evaluate
    if dry_run:
        print("\n🔍 DRY RUN MODE - Evaluating current prompts...")
        
        for name in prompts_to_optimize:
            prompt = get_prompt(name)
            from app.apo.prompt_templates import BUYER_SYSTEM_PROMPT
            
            print(f"\n📊 Evaluating '{name}'...")
            eval_results = evaluate_prompt_on_dataset(
                prompt.template,
                dataset,
                name,
                BUYER_SYSTEM_PROMPT.template,
                max_samples=min(5, len(dataset))
            )
            print(f"   Average reward: {eval_results['avg_reward']:.3f}")
        
        return
    
    # 4. Run optimization
    all_results = {}
    
    for name in prompts_to_optimize:
        result = optimize_prompt_simple(
            name,
            dataset,
            num_iterations=n_iterations,
            samples_per_iteration=samples_per_iteration
        )
        all_results[name] = result
        
        # Save optimized prompt
        if result["best_reward"] > 0:
            output_path = save_optimized_prompt(name, result["optimized_template"])
            print(f"   💾 Saved to: {output_path}")
    
    # 5. Save training results
    results_path = Path(__file__).parent.parent / "data" / "optimized_prompts" / "training_results.json"
    results_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(results_path, "w", encoding="utf-8") as f:
        json.dump({
            "timestamp": datetime.now().isoformat(),
            "prompts_optimized": prompts_to_optimize,
            "iterations": n_iterations,
            "samples_per_iteration": samples_per_iteration,
            "results": {
                name: {
                    "best_reward": r["best_reward"],
                    "history": r["history"]
                }
                for name, r in all_results.items()
            }
        }, f, ensure_ascii=False, indent=2)
    
    print(f"\n📊 Results saved to: {results_path}")
    print("\n✨ APO Training Complete!")


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="APO Training for Buyer Agent Prompts",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Evaluate current prompts (dry run)
  python -m app.apo.train_apo --dry-run
  
  # Optimize report generation prompt
  python -m app.apo.train_apo --prompt report_generation
  
  # Optimize all prompts
  python -m app.apo.train_apo --prompt all --iterations 10
  
  # Use custom dataset
  python -m app.apo.train_apo --dataset data/my_dataset.json
        """
    )
    
    parser.add_argument(
        "--dataset", 
        type=str, 
        default=None,
        help="Path to training dataset JSON file"
    )
    parser.add_argument(
        "--prompt", 
        type=str, 
        default="report_generation",
        help="Prompt to optimize: 'report_generation', 'comparison_only', 'follow_up_query', or 'all'"
    )
    parser.add_argument(
        "--output", 
        type=str, 
        default="data/optimized_prompts",
        help="Output directory for optimized prompts"
    )
    parser.add_argument(
        "--iterations", 
        type=int, 
        default=5,
        help="Number of optimization iterations"
    )
    parser.add_argument(
        "--samples", 
        type=int, 
        default=5,
        help="Samples to evaluate per iteration"
    )
    parser.add_argument(
        "--dry-run", 
        action="store_true",
        help="Only evaluate current prompts without optimizing"
    )
    
    args = parser.parse_args()
    
    run_apo_training(
        dataset_path=args.dataset,
        prompt_name=args.prompt,
        output_dir=args.output,
        n_iterations=args.iterations,
        samples_per_iteration=args.samples,
        dry_run=args.dry_run
    )


if __name__ == "__main__":
    main()
