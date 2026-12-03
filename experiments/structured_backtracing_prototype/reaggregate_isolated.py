"""Phase 2.1: Zero-retrieval-cost re-aggregation on cached all66_prune_mini_v2 trajectories.

Hypothesis:
- When 2-way isolated decomposition was triggered (early_pruned=False and len(branches) >= 2),
  passing noisy B0_root (30-chunk single-turn) cards alongside isolated B1/B2 cards polluted
  Root Backtracing on multi-event questions (e.g., Q10, Q39, Q49).
- Re-aggregating using ONLY isolated B1/B2 (plus any entity_fallback_result) + deterministic
  symbolic temporal arithmetic should recover those cases with zero extra retrieval cost.
- For early_pruned=True or single-branch questions, reuse the cached v2 answer directly.
"""

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_prototype import call_chat, load_api_config, read_json, write_json
from run_prune_mini import ROOT_BACKTRACE_SYSTEM, compute_temporal_facts

RUNS_ROOT = Path(__file__).resolve().parent / "runs"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-run", default="all66_prune_mini_v2")
    ap.add_argument("--dst-run", default="all66_prune_mini_v2_isolated")
    ap.add_argument("--interval", type=float, default=6.0)
    args = ap.parse_args()

    base_url, model, api_key = load_api_config()
    src_dir = RUNS_ROOT / args.src_run
    dst_dir = RUNS_ROOT / args.dst_run
    dst_dir.mkdir(parents=True, exist_ok=True)

    files = sorted(src_dir.glob("Q*_prune_mini.json"), key=lambda p: int(p.stem.split("_")[0][1:]))
    reagg_count = 0
    reused_count = 0

    for f in files:
        out_file = dst_dir / f.name
        if out_file.exists():
            print(f"[CACHE] {f.name}", flush=True)
            continue

        rec = read_json(f)
        branches = rec.get("branches") or []
        qid = rec["query_id"]
        question = rec["question"]

        # Only re-aggregate when 2-way isolated branches exist and both have evidence cards
        isolated_payload = []
        for b in branches:
            if not str(b.get("branch_id", "")).startswith("B"):
                continue
            entry = {
                "branch_id": b["branch_id"],
                "sub_query": b["sub_query"],
                "leaf_confidence": b.get("leaf_confidence"),
                "leaf_result": b.get("leaf_result"),
            }
            if b.get("entity_fallback_used") and "fallback_result" in b:
                entry["entity_fallback_result"] = b["fallback_result"]
            isolated_payload.append(entry)

        has_isolated_cards = any(
            isinstance(e.get("leaf_result"), dict) and e["leaf_result"].get("evidence_cards")
            for e in isolated_payload
        )

        if not rec.get("early_pruned") and len(isolated_payload) >= 2 and has_isolated_cards:
            temporal_facts = compute_temporal_facts(isolated_payload)
            print(f"[REAGG] Q{qid} using {len(isolated_payload)} isolated branches (dropped B0_root) ...", flush=True)
            agg_res = call_chat(
                base_url,
                model,
                api_key,
                ROOT_BACKTRACE_SYSTEM,
                (
                    f"Original Question:\n{question}\n\n"
                    f"Isolated Branch Leaf Results (Bottom-Up Backtracing):\n"
                    f"{json.dumps(isolated_payload, ensure_ascii=False, indent=2)}\n\n"
                    f"Verified Symbolic Temporal Arithmetic (TRUST THESE EXACT CALCULATIONS):\n"
                    f"{json.dumps(temporal_facts, ensure_ascii=False, indent=2)}"
                ),
                max_tokens=4096,
                request_logprobs=True,
            )
            new_rec = dict(rec)
            new_rec["method"] = "prune_mini_depth2_isolated_backtrace"
            new_rec["reaggregated_without_b0"] = True
            new_rec["v2_answer"] = rec.get("answer")
            new_rec["answer"] = agg_res["content"]
            new_rec["root_token_confidence"] = agg_res["token_confidence"]
            write_json(out_file, new_rec)
            reagg_count += 1
            print(f"[DONE]  Q{qid} | conf={agg_res['token_confidence']}", flush=True)
            if args.interval > 0:
                time.sleep(args.interval)
        else:
            new_rec = dict(rec)
            new_rec["reaggregated_without_b0"] = False
            write_json(out_file, new_rec)
            reused_count += 1

    print(f"\nFinished v2.1 isolated re-aggregation: reaggregated={reagg_count}, reused={reused_count}")


if __name__ == "__main__":
    main()
