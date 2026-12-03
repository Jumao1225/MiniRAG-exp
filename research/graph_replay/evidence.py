"""Offline evidence coverage scoring; no retrieval, model calls, or semantic judging.

``load_queries(path)`` accepts this repository's prepared query lists, the original
LiHua ID-keyed object, and original MultiHop lists. ``evaluate_retrieval`` consumes
loaded queries, retrieval traces, and a frozen MiniRAG chunk store. Traces must be
keyed by query ID (never question text) and contain ``selected_chunk_ids`` or
``chunk_ids``. A missing trace is an explicit zero, not silently dropped.

Primary coverage units are LiHua timestamped messages and MultiHop documents.
Any selected chunk from a unit counts as coverage; this does not demonstrate that
the answer-bearing sentence was selected. Conservative coverage of *all chunks*
mapped to gold units is reported separately and is not a fact-level gold label.
Gold information is consumed only here, after retrieval has completed.
"""

from collections import defaultdict
from datetime import datetime
import html
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit, urlunsplit


def normalize_timestamp(value):
    """Return YYYYMMDD_HH:MM, or None for malformed/impossible timestamps."""
    if not isinstance(value, str):
        return None
    value = re.sub(r"^\s*Time:\s*", "", value, flags=re.I).strip()
    match = re.fullmatch(r"(\d{8})[_ T](\d{2}):?(\d{2})(?::00)?", value)
    if match:
        value = "{}_{}:{}".format(*match.groups())
    else:
        match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})[ T_](\d{2}):(\d{2})(?::00)?", value)
        if not match:
            return None
        year, month, day, hour, minute = match.groups()
        value = f"{year}{month}{day}_{hour}:{minute}"
    try:
        datetime.strptime(value, "%Y%m%d_%H:%M")
    except ValueError:
        return None
    return value


def _url(value):
    if not isinstance(value, str) or not value.strip():
        return None
    parts = urlsplit(html.unescape(value.strip()))
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        return None
    # Retain query strings and path: distinct reporting URLs must not be merged.
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path, parts.query, ""))


def _normalize_queries(value):
    if isinstance(value, dict):
        rows = []
        for query_id, row in value.items():
            if not isinstance(row, dict):
                raise ValueError("Every query must be an object.")
            if "id" in row and str(row["id"]) != str(query_id):
                raise ValueError("Query mapping key and row ID disagree.")
            rows.append(dict(row, id=str(query_id)))
    elif isinstance(value, list):
        rows = value
    else:
        raise ValueError("Expected query list or ID-keyed query object.")
    normalized, seen = [], set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError("Every query must be an object.")
        query_id = str(row.get("id", row.get("query_id", index)))
        if not query_id or query_id in seen:
            raise ValueError(f"Empty or duplicate query ID: {query_id!r}")
        seen.add(query_id)
        normalized.append(dict(row, id=query_id,
                               question=row.get("question", row.get("query", "")),
                               type=row.get("type", row.get("question_type", "unknown"))))
    return normalized


def load_queries(path_or_rows):
    """Load JSON or normalize in-memory rows, preserving duplicate question text."""
    if isinstance(path_or_rows, (str, Path)):
        with Path(path_or_rows).open(encoding="utf-8-sig") as handle:
            path_or_rows = json.load(handle)
    return _normalize_queries(path_or_rows)


def _trace_rows(traces):
    if isinstance(traces, dict):
        rows = []
        for query_id, row in traces.items():
            if isinstance(row, list):
                row = {"selected_chunk_ids": row}
            if not isinstance(row, dict):
                raise ValueError("Every trace must be an object or chunk ID list.")
            row_id = row.get("id", row.get("query_id", query_id))
            if str(row_id) != str(query_id):
                raise ValueError("Trace mapping key and row ID disagree.")
            rows.append(dict(row, id=str(query_id)))
    elif isinstance(traces, list):
        rows = traces
    else:
        raise ValueError("Expected trace list or ID-keyed trace object.")
    result = {}
    for row in rows:
        if not isinstance(row, dict) or ("id" not in row and "query_id" not in row):
            raise ValueError("Each trace needs an explicit id or query_id.")
        query_id = str(row.get("id", row.get("query_id")))
        if query_id in result:
            raise ValueError(f"Duplicate trace ID: {query_id}")
        selected = row.get("selected_chunk_ids", row.get("chunk_ids"))
        if not isinstance(selected, list) or any(not isinstance(cid, str) for cid in selected):
            raise ValueError(f"Trace {query_id} needs a list of selected_chunk_ids or chunk_ids.")
        result[query_id] = dict(row, selected_chunk_ids=list(dict.fromkeys(selected)))
    return result


def _chunk_index(chunks):
    if not isinstance(chunks, dict):
        raise ValueError("Expected frozen chunk ID -> chunk object mapping.")
    by_doc, doc_times, by_url, doc_urls = defaultdict(set), defaultdict(set), defaultdict(set), defaultdict(set)
    own_times, time_chunks = {}, defaultdict(set)
    for cid, row in chunks.items():
        if not isinstance(cid, str) or not isinstance(row, dict) or not isinstance(row.get("content"), str):
            raise ValueError(f"Invalid chunk: {cid}")
        doc = str(row.get("full_doc_id") or cid)
        by_doc[doc].add(cid)
        times = {normalize_timestamp(value) for value in
                 re.findall(r"^\s*Time:\s*([^\r\n]+)", row["content"], re.M | re.I)} - {None}
        own_times[cid] = times
        doc_times[doc].update(times)
        urls = re.findall(r"^\s*url:\s*(\S+)", row["content"], re.M | re.I)
        if isinstance(row.get("url"), str):
            urls.append(row["url"])
        if isinstance(row.get("metadata"), dict) and isinstance(row["metadata"].get("url"), str):
            urls.append(row["metadata"]["url"])
        doc_urls[doc].update(filter(None, map(_url, urls)))
    for doc, cids in by_doc.items():
        for url in doc_urls[doc]:
            by_url[url].update(cids)
        for cid in cids:
            # A header can be absent in continuation chunks of a single message.
            # Do not propagate all timestamps across a multi-message document.
            times = own_times[cid] or (doc_times[doc] if len(doc_times[doc]) == 1 else set())
            for timestamp in times:
                time_chunks[timestamp].add(cid)
    return by_doc, by_url, time_chunks


def _gold_units(query, by_doc, by_url, time_chunks):
    evidence = query.get("evidence", query.get("evidence_list"))
    units, unresolved = {}, []
    is_multihop = (isinstance(evidence, list) and any(isinstance(x, dict) for x in evidence)) or \
        "evidence_doc_ids" in query or str(query["type"]).endswith("_query")
    if is_multihop:
        # Prepared manifest IDs are doc_####; MiniRAG full_doc_id can be hashed.
        # URLs identify the same document without assuming those IDs are equal.
        doc_ids = query.get("evidence_doc_ids", [])
        if not isinstance(doc_ids, list):
            raise ValueError("evidence_doc_ids must be a list.")
        if doc_ids and all(str(doc) in by_doc for doc in doc_ids):
            for doc in dict.fromkeys(str(doc) for doc in doc_ids):
                units[f"doc:{doc}"] = set(by_doc[doc])
        elif isinstance(evidence, list) and evidence:
            for index, row in enumerate(evidence):
                url = _url(row.get("url")) if isinstance(row, dict) else None
                if url:
                    key = f"url:{url}"
                    if key not in units:
                        units[key] = set(by_url.get(url, ()))
                    if not units[key]:
                        unresolved.append(key)
                else:
                    unresolved.append(f"evidence[{index}]:missing_or_invalid_url")
        else:
            for doc in dict.fromkeys(str(doc) for doc in doc_ids):
                key = f"doc:{doc}"
                units[key] = set(by_doc.get(doc, ()))
                if not units[key]:
                    unresolved.append(key)
        level = "document"
    else:
        values = evidence if isinstance(evidence, list) else str(evidence or "").split("<and>")
        for value in values:
            timestamp = normalize_timestamp(value)
            key = f"time:{timestamp}" if timestamp else f"invalid_timestamp:{value}"
            units[key] = set(time_chunks.get(timestamp, ()))
            if not units[key]:
                unresolved.append(key)
        level = "message"
    if not units and not unresolved:
        unresolved.append("no_gold_evidence")
    return level, units, list(dict.fromkeys(unresolved))


def _summary(rows):
    scored = [row for row in rows if row["status"] == "scored"]
    count = len(scored)
    return {
        "query_count": len(rows),
        "scored_count": count,
        "null_excluded_count": sum(row["status"] == "null_excluded" for row in rows),
        "unresolved_gold_excluded_count": sum(row["status"] == "unresolved_gold_excluded" for row in rows),
        "missing_trace_count": sum(row["missing_trace"] for row in rows),
        "scored_missing_trace_count": sum(row["missing_trace"] for row in scored),
        "average_recall": sum(row["recall"] for row in scored) / count if count else None,
        "all_evidence_success_rate": sum(row["all_evidence"] for row in scored) / count if count else None,
        "all_evidence_success_count": sum(row["all_evidence"] for row in scored),
        "all_mapped_chunks_average_recall": sum(row["mapped_chunk_recall"] for row in scored) / count if count else None,
        "all_mapped_chunks_success_rate": sum(row["all_mapped_chunks"] for row in scored) / count if count else None,
    }


def evaluate_retrieval(queries, traces, chunks):
    """Return JSON-serializable, ID-based evidence coverage without side effects.

    Unresolvable gold excludes the whole query rather than shrinking its gold set.
    Unknown predicted chunks cannot cover evidence and are reported explicitly.
    Optional trace budget_tokens/token_budget and selected_tokens/context_tokens
    are retained for budget auditing; scoring never truncates a retrieval result.
    """
    queries = _normalize_queries(queries)
    traces = _trace_rows(traces)
    by_doc, by_url, time_chunks = _chunk_index(chunks)
    per_query, by_type, budgets, violations = [], defaultdict(list), set(), []
    for query in queries:
        query_id = query["id"]
        trace = traces.get(query_id)
        selected = set(trace["selected_chunk_ids"]) if trace is not None else set()
        row = {"id": query_id, "type": str(query["type"]), "missing_trace": trace is None,
               "selected_chunk_count": len(selected),
               "unknown_selected_chunk_ids": sorted(selected - set(chunks))}
        budget = trace.get("budget_tokens", trace.get("token_budget")) if trace else None
        tokens = trace.get("selected_tokens", trace.get("context_tokens")) if trace else None
        if budget is not None:
            if not isinstance(budget, (int, float)) or isinstance(budget, bool) or not math.isfinite(budget) or budget < 0:
                raise ValueError(f"Invalid token budget for query {query_id}.")
            budgets.add(budget)
            row["budget_tokens"] = budget
        if tokens is not None:
            if not isinstance(tokens, (int, float)) or isinstance(tokens, bool) or not math.isfinite(tokens) or tokens < 0:
                raise ValueError(f"Invalid selected token count for query {query_id}.")
            row["selected_tokens"] = tokens
        if budget is not None and tokens is not None and tokens > budget:
            violations.append(query_id)
        if str(query["type"]).strip().lower() in {"null", "null_query", "unanswerable"}:
            row["status"] = "null_excluded"
        else:
            level, units, unresolved = _gold_units(query, by_doc, by_url, time_chunks)
            row.update(evidence_level=level, gold_unit_count=len(units), unresolved_gold=unresolved)
            if unresolved:
                row["status"] = "unresolved_gold_excluded"
            else:
                hits = sorted(key for key, cids in units.items() if selected & cids)
                gold_chunks = set().union(*units.values())
                row.update(status="scored", covered_gold_units=hits,
                           missed_gold_units=sorted(set(units) - set(hits)),
                           recall=len(hits) / len(units), all_evidence=len(hits) == len(units),
                           mapped_gold_chunk_count=len(gold_chunks),
                           mapped_chunk_recall=len(selected & gold_chunks) / len(gold_chunks),
                           all_mapped_chunks=gold_chunks <= selected)
        per_query.append(row)
        by_type[row["type"]].append(row)
    known_ids = {query["id"] for query in queries}
    return {"schema": "minirag-evidence-coverage/1", **_summary(per_query),
            "by_type": {kind: _summary(rows) for kind, rows in sorted(by_type.items())},
            "trace_row_count": len(traces), "extra_trace_ids": sorted(set(traces) - known_ids),
            "budget_tokens_values": sorted(budgets), "token_budget_violation_ids": violations,
            "coverage_note": "Message/document presence only, not fact-level or answer-span recall. "
                             "All-mapped-chunks is a conservative diagnostic, not semantic gold.",
            "per_query": per_query}
