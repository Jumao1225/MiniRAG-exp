"""Apply cache-only retrieval repairs after the answer worker has exited."""
import argparse
from pathlib import Path
import shutil

import paired


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    run = paired.RUN
    originals = run / "retrieval"
    backup = run / "retrieval_repair" / "before"
    seal_path = run / "retrieval_seal.json"
    seal = paired.read(seal_path)
    updates = {}
    for source in sorted((run / "retrieval_repair" / "retrieval").glob("*.json")):
        target = originals / source.name
        if paired.sha(target) != seal[source.stem]:
            raise ValueError(f"Unsealed original trace: {source.stem}")
        before, after = paired.read(target), paired.read(source)
        if set(before) != set(after):
            raise ValueError(f"Arm mismatch: {source.stem}")
        for arm in before:
            if "error" not in before[arm] and before[arm] != after[arm]:
                raise ValueError(f"Successful trace changed: {source.stem}/{arm}")
        repaired = [arm for arm in before if "error" in before[arm]
                    and "error" not in after[arm] and after[arm].get("context")]
        pending = [arm for arm in before if "error" in before[arm] and arm not in repaired]
        print(f"{source.stem}: repaired={repaired} pending={pending}")
        if repaired:
            updates[target] = {**before, **{arm: after[arm] for arm in repaired}}
    if not args.apply or not updates:
        return
    if len(updates) != 3:
        raise ValueError("Wait for all three replay traces before applying")
    queries = paired.verify_dev("dev_queries.json")
    index = run / "index"
    if paired.seal_index(index) != paired.read(run / "protocol.json")["index"]:
        raise ValueError("Index seal mismatch")
    backup.mkdir(parents=True, exist_ok=False)
    for path in (seal_path, run / "sources.json", run / "answer_summary.json", *updates):
        shutil.copyfile(path, backup / path.name)
    for target, value in updates.items():
        paired.write(target, value)
        seal[target.stem] = paired.sha(target)
    paired.evidence_metrics(index, queries)
    paired.write(seal_path, seal)


if __name__ == "__main__":
    main()
