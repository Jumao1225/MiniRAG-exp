"""Run the unmodified public PARIS JAR with a finite resource budget."""
import argparse,hashlib,json,subprocess,time
from pathlib import Path
BASE=Path(__file__).resolve().parent
parser=argparse.ArgumentParser();parser.add_argument('--output',choices=['paris','paris_replay'],default='paris')
args=parser.parse_args()
folder=BASE/'data/paris';out=BASE/'runs/v1'/args.output;out.mkdir(parents=True,exist_ok=True)
config=folder/('settings.ini' if args.output=='paris' else 'settings_replay.ini')
config.write_text('\n'.join([
    'resultTSV = '+(out/'tsv').as_posix(),
    'factstore1 = '+(folder/'kb1.nt').as_posix(),
    'factstore2 = '+(folder/'kb2.nt').as_posix(),
    'home = '+(out/'log').as_posix(),
    'endIteration = 10','nThreads = 4','shuffleEntities = false',
    'literalDistance = identity','parallelFileLoad = false'])+'\n',encoding='utf-8')
for n in ['tsv','log']:(out/n).mkdir(exist_ok=True)
cmd=['D:/java/jdk-17.0.12/bin/java.exe','-Xmx4g','-jar',str(folder/'paris.jar'),str(config)]
if (out/'runtime.json').exists():
    history=out/'attempt_history.json'
    records=json.loads(history.read_text()) if history.exists() else []
    records.append(dict(runtime=json.loads((out/'runtime.json').read_text()),console=(out/'console.log').read_text(encoding='utf-8',errors='replace')))
    history.write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
start=time.perf_counter()
with (out/'console.log').open('w',encoding='utf-8') as log:
    try:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=900)
        status=dict(exit_code=proc.returncode,timed_out=False)
    except subprocess.TimeoutExpired:status=dict(exit_code=None,timed_out=True)
status.update(command=cmd,seconds=time.perf_counter()-start,timeout_seconds=900,
    jar_sha256=hashlib.sha256((folder/'paris.jar').read_bytes()).hexdigest(),
    jar_url='https://raw.githubusercontent.com/dig-team/PARIS/main/paris.jar',
    source_gold_read=False,training_links_read=False,reference_links_read=False)
(out/'runtime.json').write_text(json.dumps(status,indent=2),encoding='utf-8')
print(json.dumps(status,indent=2))
if status['exit_code']!=0:raise SystemExit(1)
