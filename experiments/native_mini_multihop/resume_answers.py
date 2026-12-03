"""Resume the sealed answer experiment with a larger judge completion budget."""
import argparse
import asyncio
import json
import os
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import paired
from openai import AsyncOpenAI, APIConnectionError, APIStatusError
from httpx import Timeout
from reproduce.model_config import _wait_api_slot, model_settings

CAPS = (2048, 4096)


def retry_delay(error, attempt):
    delay = min(900, 30 * 2 ** attempt)
    if getattr(error, "status_code", None) != 429:
        return delay
    value = error.response.headers.get("Retry-After")
    if value:
        try:
            return max(delay, float(value))
        except ValueError:
            try:
                return max(delay, (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())
            except (ValueError, TypeError):
                pass
    return delay


def parse_judge(content):
    text = (content or "").strip()
    if text.startswith("```json") and text.endswith("```"):
        text = text[7:-3].strip()
    elif text.startswith("```") and text.endswith("```"):
        text = text[3:-3].strip()
    data = json.loads(text)
    if not isinstance(data, dict) or any(type(data.get(field)) is not bool
                                         for field in ("correct", "supported")):
        raise ValueError("Judge response lacks the two boolean verdicts")
    return {field: data[field] for field in ("correct", "supported")}


class ResumeModel(paired.ModelCache):
    def __init__(self):
        super().__init__()
        self.cooldown = 0
        settings = model_settings()
        self.client = AsyncOpenAI(base_url=settings["MODEL_BASE_URL"],
                                  api_key=settings["MODEL_API_KEY"],
                                  timeout=Timeout(300, connect=20), max_retries=0)

    async def __call__(self, prompt, system_prompt=None, history_messages=None, **kwargs):
        if system_prompt != paired.JUDGE:
            return await super().__call__(prompt, system_prompt, history_messages, **kwargs)
        old_key = paired.digest([self.settings, prompt, system_prompt, [],
                                 dict(temperature=0, max_tokens=256)])
        old = paired.RUN / "responses" / f"{old_key}.json"
        if old.exists():
            try:
                verdict = parse_judge(paired.read(old)["response"])
            except ValueError:
                pass
            else:
                self.hits += 1
                return json.dumps(verdict)

        attempts = [(cap, False, False) for cap in CAPS]
        attempts.extend([(CAPS[-1], True, False), (CAPS[-1], True, True)])
        for cap, json_mode, refresh in attempts:
            payload = dict(model=self.settings["MODEL_NAME"], temperature=0, max_tokens=cap,
                           messages=[dict(role="system", content=system_prompt),
                                     dict(role="user", content=prompt)])
            if json_mode:
                payload["response_format"] = {"type": "json_object"}
            key = paired.digest([self.settings, payload])
            if refresh:
                key = paired.digest([key, "invalid-output-retry"])
            path = paired.RUN / "judge_recovery" / f"{key}.json"
            receipt = paired.read(path) if path.exists() else None
            if receipt is None:
                for attempt in range(7):
                    await asyncio.sleep(max(0, self.cooldown - asyncio.get_running_loop().time()))
                    await asyncio.to_thread(_wait_api_slot)
                    self.requests += 1
                    try:
                        response = await self.client.chat.completions.create(**payload)
                        break
                    except (APIConnectionError, APIStatusError) as error:
                        status = getattr(error, "status_code", None)
                        if status is not None and status not in (408, 429) and status < 500:
                            raise
                        delay = retry_delay(error, attempt)
                        self.cooldown = asyncio.get_running_loop().time() + delay
                        print(
                            f"judge retry status={status} error={type(error).__name__} "
                            f"cause={type(error.__cause__).__name__} "
                            f"attempt={attempt + 1} cooldown={delay:.0f}s",
                            flush=True,
                        )
                        if attempt == 6 or (status is None and attempt == 2):
                            raise
                choice = response.choices[0] if response.choices else None
                receipt = {
                    "cap": cap, "finish_reason": choice.finish_reason if choice else None,
                    "content": choice.message.content if choice else None,
                    "usage": response.usage.model_dump() if response.usage else None,
                }
                paired.write(path, receipt)
            else:
                self.hits += 1
            if receipt["finish_reason"] not in ("stop", None):
                continue
            try:
                return json.dumps(parse_judge(receipt["content"]))
            except ValueError:
                continue
        raise ValueError("Judge returned no valid verdict after the JSON-mode retry")


async def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--pilot", type=int, default=0)
    args = cli.parse_args()
    run = paired.RUN
    original = paired.read(run / "protocol.json")
    for name, checksum in original["code"].items():
        if paired.sha(paired.ROOT / name) != checksum:
            raise ValueError(f"Original experiment source changed: {name}")
    queries = paired.verify_dev("dev_queries.json")
    if original["questions"] != paired.sha(paired.DATA / "dev_queries.json"):
        raise ValueError("Development questions changed")
    seal = paired.read(run / "retrieval_seal.json")
    if set(seal) != {q["qid"] for q in queries} or any(
        paired.sha(run / "retrieval" / f"{qid}.json") != checksum for qid, checksum in seal.items()
    ):
        raise ValueError("Retrieval seal mismatch")
    model = ResumeModel()
    if model.settings != original["model"]:
        raise ValueError("Model or endpoint changed")
    try:
        if args.pilot:
            gold = {q["qid"]: q["answer"] for q in paired.verify_dev("dev_evaluation.json")}
            checked = 0
            failed = 0
            for q in queries:
                qid = q["qid"]
                path = run / "answers" / f"{qid}.json"
                if not path.exists():
                    continue
                traces = paired.read(run / "retrieval" / path.name)
                for arm, row in paired.read(path).items():
                    if row.get("failure") != "judge":
                        continue
                    context = traces[arm]["context"]
                    prompt = json.dumps(dict(question=q["question"], reference=gold[qid],
                                             candidate=row["answer"],
                                             sources=context.split("-----Sources-----", 1)[1] if context else ""),
                                        ensure_ascii=False)
                    checked += 1
                    try:
                        result = await model(prompt, system_prompt=paired.JUDGE)
                        print(f"pilot {qid}/{arm} {result}", flush=True)
                    except ValueError as error:
                        failed += 1
                        print(f"pilot {qid}/{arm} {error}", flush=True)
                    if checked == args.pilot:
                        print(f"pilot valid {checked-failed}/{checked}", flush=True)
                        if failed:
                            raise RuntimeError("Pilot did not validate all requested judgments")
                        return
            raise ValueError("Too few failed judgments for the requested pilot")
        seal_hash = paired.sha(run / "retrieval_seal.json")
        code_hash = paired.sha(Path(__file__))
        paired.freeze(run / f"judge_recovery_protocol_{seal_hash[:12]}_{code_hash[:12]}.json", {
            "original_protocol": paired.sha(run / "protocol.json"),
            "retrieval_seal": seal_hash,
            "code": code_hash,
            "judge": paired.JUDGE, "temperature": 0, "completion_limits": list(CAPS),
            "invalid_output_fallback": "JSON object response format",
            "reuse": "preserve existing valid judgments and generated answers",
        })
        await paired.answers(queries, model)
    finally:
        await model.client.close()


if __name__ == "__main__":
    asyncio.run(main())
