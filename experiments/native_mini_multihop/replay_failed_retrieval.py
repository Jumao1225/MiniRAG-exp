"""Replay failed native retrieval arms using only their original parse cache."""
import asyncio
import shutil

import paired


async def main():
    run = paired.RUN
    stage = run / "retrieval_repair"
    sealed = paired.read(run / "retrieval_seal.json")
    queries = paired.verify_dev("dev_queries.json")
    failures = []
    for query in queries:
        name = f"{query['qid']}.json"
        source = run / "retrieval" / name
        rows = paired.read(source)
        if any("error" in row for row in rows.values()):
            if paired.sha(source) != sealed[query["qid"]]:
                raise ValueError(f"Unsealed retrieval trace: {name}")
            failures.append(query)
            target = stage / "retrieval" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                shutil.copyfile(source, target)

    model = paired.ModelCache()
    if model.settings != paired.read(run / "protocol.json")["model"]:
        raise ValueError("Model or endpoint changed")

    async def cached_parse(prompt):
        key = paired.digest([model.settings, prompt, None, [], {}])
        path = run / "responses" / f"{key}.json"
        return paired.read(path)["response"]

    paired.RUN = stage
    await paired.retrieve(run / "index", failures, cached_parse)


if __name__ == "__main__":
    asyncio.run(main())
