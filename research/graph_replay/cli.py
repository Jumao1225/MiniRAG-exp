"""Run from the repository root. All writes stay under graph_replay/runs."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
import subprocess

from core import ROOT, capture, prepare, read_json, replay, status, write_json


def demo_inputs():
    chunks, responses = {}, {}
    for i, (a, b, event, stamp) in enumerate([
        ('ALICE', 'BOB', 'lunch invitation', '20260101_10:00'),
        ('BOB', 'ALICE', 'photography invitation', '20260201_10:00'),
        ('ALICE', 'BOB', 'payment', '20260301_10:00'),
    ]):
        cid = f'chunk-demo-{i}'
        chunks[cid] = {'content': f'Time: {stamp}\n{a}: {event} involving {b}.',
                       'full_doc_id': f'doc-demo-{i}', 'chunk_order_index': 0, 'tokens': 20}
        responses[cid] = [
            f'("entity"<|>"{a}"<|>"PERSON"<|>"{a} participates in {event}.")##'
            f'("entity"<|>"{b}"<|>"PERSON"<|>"{b} participates in {event}.")##'
            f'("relationship"<|>"{a}"<|>"{b}"<|>"{a} initiates {event} with {b}."<|>"{event}"<|>1)<|COMPLETE|>',
            '<|COMPLETE|>',
        ]
    return chunks, responses


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('prepare', help='Freeze completed chunk JSON and current extraction code.')
    p.add_argument('--run', required=True)
    p.add_argument('--chunks', required=True)
    p.add_argument('--dataset-label', required=True)
    p.add_argument('--model-label', required=True)
    p.add_argument('--gleaning', type=int, default=1)
    p = sub.add_parser('capture', help='Record raw replies and normalized pre-fusion records; resumable.')
    p.add_argument('--run', required=True)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument('--responses', help='Offline JSON mapping chunk IDs to ordered reply strings.')
    group.add_argument('--provider', help='Explicit async/sync callable module:function. May call a paid API.')
    p.add_argument('--limit', type=int)
    p.add_argument('--call-timeout',type=float,default=90,help='Maximum seconds for each real extraction call.')
    p = sub.add_parser('replay', help='Build a graph offline from frozen extraction records.')
    p.add_argument('--run', required=True)
    p.add_argument('--variant', choices=['baseline', 'paired', 'assertion', 'all'], default='all')
    p.add_argument('--allow-partial', action='store_true')
    p = sub.add_parser('status')
    p.add_argument('--run', required=True)
    p = sub.add_parser('demo', help='Synthetic, standard-library-only end-to-end demonstration.')
    p.add_argument('--run', required=True)
    p = sub.add_parser('freeze-queries', help='Freeze public queries separately from evaluation-only gold.')
    p.add_argument('--run', required=True)
    p.add_argument('--queries', required=True)
    p = sub.add_parser('capture-candidates', help='Record one common candidate tape for A/B/C.')
    p.add_argument('--run', required=True)
    p.add_argument('--query-provider')
    p.add_argument('--embed-provider')
    p.add_argument('--embedding-label')
    p.add_argument('--lexical-diagnostic', action='store_true')
    p.add_argument('--top-k', type=int, default=60)
    p.add_argument('--threshold', type=float, default=0.2)
    p.add_argument('--limit', type=int)
    p = sub.add_parser('capture-events', help='Record evidence-bound local events; required for C.')
    p.add_argument('--run', required=True)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument('--responses')
    group.add_argument('--provider')
    p.add_argument('--limit', type=int)
    p = sub.add_parser('compare', help='Score complete evidence retrieval before QA.')
    p.add_argument('--run', required=True)
    p.add_argument('--groups', nargs='+', choices=['A', 'B', 'C','C_local'], default=['A', 'B', 'C'])
    p.add_argument('--tokenizer', default='whitespace')
    p.add_argument('--context-budget', type=int, default=4000)
    p.add_argument('--chunks-per-seed', type=int, default=3)
    p.add_argument('--final-chunks', type=int, default=30)
    p.add_argument('--max-paths-per-seed', type=int, default=0)
    p.add_argument('--events-per-link', type=int, default=3)
    p.add_argument('--limit', type=int)
    p.add_argument('--event-backend',choices=['legacy','context'],default='legacy')
    p = sub.add_parser('answer', help='Generate answers from already-scored evidence traces.')
    p.add_argument('--run', required=True)
    p.add_argument('--provider', required=True)
    p.add_argument('--model-label', required=True)
    p.add_argument('--groups', nargs='+', choices=['A', 'B', 'C','C_local'], default=['A', 'B', 'C'])
    p.add_argument('--limit', type=int)
    p = sub.add_parser('comparison-demo', help='Synthetic offline A/B/C wiring demonstration.')
    p.add_argument('--run', required=True)
    p = sub.add_parser('export-answers', help='Export answers with gold only after generation, for evaluation.')
    p.add_argument('--run', required=True)
    p.add_argument('--groups', nargs='+', choices=['A','B','C','C_local'], default=['A','B','C'])
    p = sub.add_parser('summarize-answers', help='Compare existing semantic judgments; does not call a model.')
    p.add_argument('--run', required=True)
    p.add_argument('--judgments', nargs='+', required=True, help='A=path.jsonl B=path.jsonl C=path.jsonl')
    p = sub.add_parser('judge-answers', help='Apply a common explicit 1/0/-1 rubric, with correct Null refusal=1.')
    p.add_argument('--run',required=True)
    p.add_argument('--provider',required=True)
    p.add_argument('--judge-label',required=True)
    p.add_argument('--groups',nargs='+',choices=['A','B','C','C_local'],default=['A','B','C'])
    p.add_argument('--limit',type=int)
    p = sub.add_parser('diagnose-datasets', help='Offline stratified two-dataset case packets and human review CSV.')
    p.add_argument('--name',required=True)
    p.add_argument('--per-dataset',type=int,default=15)
    p.add_argument('--seed',type=int,default=42)
    p = sub.add_parser('fork-run', help='Copy a completed extraction tape into an independent method run.')
    p.add_argument('--from-run',required=True)
    p.add_argument('--run',required=True)
    p = sub.add_parser('prepare-corpus', help='Freeze ALL raw corpus documents and token chunks, without gold filtering.')
    p.add_argument('--run',required=True)
    p.add_argument('--dataset',required=True,choices=['LiHua-World','MultiHop-RAG'])
    p.add_argument('--model-label',required=True)
    p.add_argument('--tokenizer-model',default='gpt-4o-mini')
    p.add_argument('--chunk-size',type=int,default=1200)
    p.add_argument('--overlap',type=int,default=100)
    for command in ['capture-common-http','capture-context','align-context']:
        p = sub.add_parser(command, help='Explicit bounded/cacheable context pipeline step; HTTP only when invoked.')
        p.add_argument('--run',required=True)
        p.add_argument('--timeout',type=float,default=180)
        p.add_argument('--interval',type=float,default=10)
        p.add_argument('--attempts',type=int,default=3)
        p.add_argument('--limit',type=int)
        if command!='capture-common-http':p.add_argument('--responses',help='Offline JSON instead of any HTTP calls.')
        if command=='align-context':
            p.add_argument('--mode',choices=['rules','model'],default='rules')
            p.add_argument('--max-pairs',type=int,default=10000)
    p = sub.add_parser('plan-context', help='Offline completeness and prospective API-call counts.')
    p.add_argument('--run',required=True)
    p.add_argument('--max-pairs',type=int,default=10000)
    p = sub.add_parser('build-context-graph', help='Offline entity-event-fact-source graph export.')
    p.add_argument('--run',required=True)
    p = sub.add_parser('export-context-pairs', help='Blinded identity-pair review sample, no model labels.')
    p.add_argument('--run',required=True)
    p.add_argument('--sample-size',type=int,default=100)
    p.add_argument('--seed',type=int,default=42)
    p = sub.add_parser('score-context-pairs', help='Offline alignment scores after manual labels exist.')
    p.add_argument('--run',required=True)
    p.add_argument('--labels',required=True)
    p = sub.add_parser('context-demo',help='Synthetic offline end-to-end context fusion and four-arm comparison.')
    p.add_argument('--run',required=True)
    args = parser.parse_args()
    if args.command == 'prepare':
        source = Path(args.chunks).resolve(strict=True)
        run = prepare(args.run, read_json(source), args.dataset_label, args.model_label, args.gleaning, str(source))
        output = {'run_directory': str(run), **status(args.run)}
    elif args.command == 'capture':
        output = await capture(args.run, read_json(Path(args.responses)) if args.responses else None, args.provider, args.limit,args.call_timeout,True)
    elif args.command == 'replay':
        variants = ['baseline', 'paired', 'assertion'] if args.variant == 'all' else [args.variant]
        output = [await replay(args.run, v, args.allow_partial) for v in variants]
    elif args.command == 'status':
        output = status(args.run)
    elif args.command == 'demo':
        chunks, responses = demo_inputs()
        run = prepare(args.run, chunks, 'synthetic-demo', 'offline-fixture', input_label='synthetic demonstration, not dataset results')
        write_json(run / 'fixture_responses.json', responses)
        await capture(args.run, responses)
        output = [await replay(args.run, v) for v in ['baseline', 'paired', 'assertion']]
    elif args.command=='context-demo':
        from context_demo import run_demo
        output=await run_demo(args.run)
    elif args.command in {'diagnose-datasets','fork-run','prepare-corpus'}:
        from diagnostics import prepare_diagnostics, fork_completed, prepare_corpus
        if args.command=='diagnose-datasets':
            output=prepare_diagnostics(args.name,args.per_dataset,args.seed)
        elif args.command=='fork-run':
            output=fork_completed(args.from_run,args.run)
        else:
            output=prepare_corpus(args.run,args.dataset,args.model_label,args.tokenizer_model,args.chunk_size,args.overlap)
            from experiment import freeze_queries
            freeze_queries(args.run,ROOT/f'dataset/{args.dataset}/qa/prepared_queries.json')
    elif args.command in {'capture-common-http','capture-context','align-context','plan-context','build-context-graph','export-context-pairs','score-context-pairs'}:
        from core import load_run
        from context_events import capture_context, capture_alignments, plan_context, build_context_graph, export_pairs, score_pairs
        if args.command=='plan-context':output=plan_context(args.run,args.max_pairs)
        elif args.command=='build-context-graph':output=await build_context_graph(args.run)
        elif args.command=='export-context-pairs':output=export_pairs(args.run,args.sample_size,args.seed)
        elif args.command=='score-context-pairs':output=score_pairs(args.run,Path(args.labels))
        else:
            client=None
            offline=read_json(Path(args.responses)) if getattr(args,'responses',None) else None
            if offline is None and (args.command!='align-context' or args.mode=='model'):
                from context_http import configure
                run,manifest,_=load_run(args.run)
                client=configure(run/'context_http',manifest['model_label'],args.timeout,args.interval,args.attempts)
            if args.command=='capture-common-http':
                output=await capture(args.run,provider_path='context_http:complete',limit=args.limit,
                    call_timeout=args.attempts*(args.timeout+90)+60,progress=True)
            elif args.command=='capture-context':
                output=await capture_context(args.run,offline,client,args.limit)
            else:
                output=await capture_alignments(args.run,offline,client,args.mode,args.limit,args.max_pairs)
    else:
        from experiment import freeze_queries, capture_candidates, compare, answer, callback
        from events import capture_events
        if getattr(args,'provider',None)=='context_http:complete' or getattr(args,'query_provider',None)=='context_http:complete':
            from core import load_run
            from context_http import configure
            run,manifest,_=load_run(args.run)
            configure(run/'context_http',manifest['model_label'])
        if args.command == 'freeze-queries':
            output = freeze_queries(args.run, args.queries)
        elif args.command == 'capture-candidates':
            output = await capture_candidates(args.run, args.query_provider, args.embed_provider,
                embedding_label=args.embedding_label, top_k=args.top_k, threshold=args.threshold,
                limit=args.limit, lexical=args.lexical_diagnostic)
        elif args.command == 'capture-events':
            output = await capture_events(args.run,
                responses=read_json(Path(args.responses)) if args.responses else None,
                callback=callback(args.provider) if args.provider else None,
                provider_label=args.provider or 'offline-events', limit=args.limit)
        elif args.command == 'compare':
            output = await compare(args.run, args.groups, args.context_budget, args.tokenizer,
                args.chunks_per_seed, args.final_chunks, args.max_paths_per_seed, args.events_per_link, args.limit,
                event_backend=args.event_backend)
        elif args.command == 'answer':
            output = await answer(args.run, args.provider, args.model_label, args.groups, args.limit)
        elif args.command == 'comparison-demo':
            from comparison_demo import run_demo
            output = await run_demo(args.run)
        elif args.command == 'export-answers':
            from experiment import export_answers
            output = export_answers(args.run,args.groups)
        elif args.command == 'summarize-answers':
            from experiment import summarize_answers
            output = summarize_answers(args.run,dict(item.split('=',1) for item in args.judgments))
        elif args.command == 'judge-answers':
            from experiment import judge_answers
            output = await judge_answers(args.run,args.provider,args.judge_label,args.groups,args.limit)
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    # Baseline uses set iteration. A fixed seed is necessary for position/order replay.
    # Restart only this isolated CLI process, never any baseline process.
    if os.environ.get('PYTHONHASHSEED') != '0':
        env = dict(os.environ, PYTHONHASHSEED='0')
        sys.exit(subprocess.call([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]], env=env))
    try:
        asyncio.run(main())
    except (ValueError, FileExistsError, FileNotFoundError, KeyError, TimeoutError) as exc:
        print(f'ERROR: {type(exc).__name__}: {str(exc) or "Operation exceeded the configured call timeout."}', file=sys.stderr)
        sys.exit(2)
