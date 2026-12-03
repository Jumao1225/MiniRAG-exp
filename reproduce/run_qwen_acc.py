"""Resume the Qwen baseline and report ACC only after full dataset coverage."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import atexit

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "logs"
WORK = ROOT / "LiHua-World-qwen3b-fp16"
ANSWERS = LOGS / "qwen3b_fp16_lihua.csv"
STATUS = LOGS / "qwen3b_fp16_pipeline_status.json"
PREFIX = "qwen3b_fp16"


def status(stage, **details):
    payload = {"stage": stage, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **details}
    temporary = STATUS.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(STATUS)
    print(json.dumps(payload, ensure_ascii=False), flush=True)


def run(stage, arguments):
    status(stage)
    log_name = "index_run" if stage == "index" else stage
    with (LOGS / f"{PREFIX}_{log_name}.log").open("a", encoding="utf-8") as log:
        subprocess.run([sys.executable, "-u", *arguments], cwd=ROOT,
                       stdout=log, stderr=subprocess.STDOUT, check=True)


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    global WORK, ANSWERS, STATUS, PREFIX
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wait-index-pid", type=int)
    parser.add_argument("--embedding-profile", choices=("bge_m3", "minilm"),
                        default="bge_m3", help="Historical run defaults to BGE; select minilm for a separate new run")
    parser.add_argument("--repo-qwen-generation", action="store_true",
                        help="Use the reference HF wrapper's 512-token cap and Qwen sampling defaults")
    args = parser.parse_args()
    if args.embedding_profile == "minilm":
        PREFIX = "qwen3b_minilm"
        WORK = ROOT / "LiHua-World-qwen3b-minilm"
        ANSWERS = LOGS / "qwen3b_minilm_lihua.csv"
        STATUS = LOGS / "qwen3b_minilm_pipeline_status.json"
    os.chdir(ROOT)
    LOGS.mkdir(exist_ok=True)
    import psutil
    lock = LOGS / f"{PREFIX}_pipeline.lock"
    if lock.exists():
        previous = int(lock.read_text(encoding="utf-8"))
        if psutil.pid_exists(previous):
            raise RuntimeError(f"Pipeline lock belongs to a live process: {previous}; inspect before restarting")
        lock.unlink()
    with lock.open("x", encoding="utf-8") as stream:
        stream.write(str(os.getpid()))
    atexit.register(lambda: lock.unlink(missing_ok=True))
    os.environ["LLM_PROFILE"] = "qwen"
    os.environ["EMBEDDING_PROFILE"] = args.embedding_profile
    os.environ["LLM_REQUEST_INTERVAL"] = "0"
    os.environ["QWEN_LLM_MAX_ASYNC"] = "8"
    os.environ["QWEN_REPO_GENERATION"] = "1" if args.repo_qwen_generation else "0"
    manifest = LOGS / f"{PREFIX}_run_manifest.json"
    configuration = {"embedding_profile": args.embedding_profile,
                     "repo_qwen_generation": args.repo_qwen_generation,
                     "working_directory": str(WORK), "answers": str(ANSWERS),
                     "client_concurrency": 8, "top_k": 60,
                     "chunk_tokens": 1200, "chunk_overlap": 100,
                     "model": "qwen2.5-3b-instruct", "backend": "LM Studio GGUF FP16",
                     "evaluation": "Qwen same-model automatic 1/0/-1 judging",
                     "strict_paper_reproduction": False,
                     "remaining_differences": ["GGUF/API instead of Transformers HF",
                        "Qwen graph extraction instead of reference Step_0 gpt-4o-mini",
                        "Repository top_k=60 (up to 30 chunks), not paper top-5/6000-token budget",
                        "Qwen self-judge instead of an independently matched original judge"]}
    if manifest.exists():
        old = json.loads(manifest.read_text(encoding="utf-8"))
        if old != configuration:
            raise RuntimeError("Saved run manifest differs; use a separate experiment directory")
    else:
        manifest.write_text(json.dumps(configuration, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.wait_index_pid:
        import psutil
        try:
            process = psutil.Process(args.wait_index_pid)
            if not any(arg.replace("\\", "/").endswith("/Step_0_index.py")
                       for arg in process.cmdline()):
                raise ValueError("PID does not belong to the index script")
            status("waiting_for_existing_index", pid=process.pid)
            while process.is_running():
                try:
                    process.wait(timeout=30)
                    break
                except psutil.TimeoutExpired:
                    pass
        except psutil.NoSuchProcess:
            pass
    else:
        run("index", ["reproduce/Step_0_index.py", "--workingdir", str(WORK)])

    expected = {
        "doc-" + hashlib.md5(p.read_text(encoding="utf-8").strip().replace("\x00", "").encode()).hexdigest()
        for p in (ROOT / "dataset/LiHua-World/data").rglob("*.txt")
    }
    indexed = json.loads((WORK / "kv_store_full_docs.json").read_text(encoding="utf-8"))
    missing = expected - indexed.keys()
    if not expected or missing:
        raise RuntimeError(f"Index incomplete: {len(missing)} of {len(expected)} unique documents missing")
    run("qa", ["reproduce/Step_1_QA.py", "--workingdir", str(WORK),
               "--outputpath", str(ANSWERS)])
    gold = rows(ROOT / "dataset/LiHua-World/qa/query_set.csv")
    predictions = rows(ANSWERS)
    if (len(gold) != len(predictions) or
            any((a["Question"], a["Gold Answer"]) != (b["Question"], b["Gold Answer"])
                for a, b in zip(gold, predictions))):
        raise RuntimeError("Question coverage or order does not match the source dataset")
    if any(not r["minirag"].strip() or r["minirag"].strip() == "Error" for r in predictions):
        raise RuntimeError("Missing or failed answers; full ACC cannot be reported")
    run("lexical", ["reproduce/evaluate_results.py", "--input", str(ANSWERS)])
    run("semantic", ["reproduce/evaluate_semantic.py", "--input", str(ANSWERS)])
    summary = json.loads(ANSWERS.with_suffix(".semantic.summary.json").read_text(encoding="utf-8"))
    if summary["rows"] != len(gold):
        raise RuntimeError("Semantic evaluation coverage is incomplete")
    result = {**summary, "ACC": summary["correct_rate"], "complete": True,
              "indexed_unique_documents": len(expected),
              "limitation": "Qwen2.5-3B-Instruct judges its own answers; automatic provisional ACC, not independent or human evaluation.",
              "embedding_profile": args.embedding_profile,
              "run_manifest": str(manifest),
              "protocol": "1/0/-1 semantic rubric; Qwen generation and same-model judging. Historical BGE run increased LM Studio context after overflow; MiniLM run uses a separate index."}
    target = LOGS / f"{PREFIX}_acc.json"
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    status("complete", ACC=result["ACC"], rows=len(gold), result=str(target))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        status("failed", error=str(exc), complete=False)
        raise
