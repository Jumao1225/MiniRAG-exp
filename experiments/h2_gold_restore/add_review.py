"""Append explicit source-review notes; never infer verdicts from Gold polarity."""
import json
import sys
from pathlib import Path

path=Path(__file__).with_name('review_notes.json')
rows=json.loads(path.read_text(encoding='utf-8'))
new=json.loads(sys.stdin.read())
assert not ({r['case_id'] for r in rows}&{r['case_id'] for r in new})
rows.extend(new)
path.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
