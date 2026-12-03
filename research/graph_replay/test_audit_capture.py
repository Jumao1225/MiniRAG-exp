"""Checks that an audit binds model replies to the parsed, sourced records."""
import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import audit_capture as audit
import core
from runtime import load_runtime


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='test-audit-', dir=Path(__file__).parent)
        self.patch = patch.object(core, 'RUNS', Path(self.temp.name))
        self.patch.start()
        self.cid = 'chunk-example'
        self.chunks = {self.cid: {'content': 'Time: 20260408_08:38\nAlice: bakery.', 'full_doc_id': 'doc-example'}}
        self.run = core.prepare('case', self.chunks, 'fixture', 'agnes-2.5-flash')
        self.manifest = core.read_json(self.run/'manifest.json')
        replies = ['("entity"<|>"ALICE"<|>"PERSON"<|>"Alice.")##("entity"<|>"BAKERY"<|>"ORGANIZATION"<|>"Bakery.")##("relationship"<|>"ALICE"<|>"BAKERY"<|>"Alice works at bakery."<|>"employment"<|>1)<|COMPLETE|>', '<|COMPLETE|>']
        self.pack = asyncio.run(core.extract_chunk(load_runtime(self.run/'source'), self.cid,
            self.chunks[self.cid], self.manifest, lambda cid, turn, *_: replies[turn]))
        self.ledger = {'destination': audit.APPROVED_BASE, 'model': 'agnes-2.5-flash', 'chunk_id': self.cid, 'requests': []}
        for turn, call in enumerate(self.pack['calls']):
            payload = {'model': 'agnes-2.5-flash', 'messages': call['history_messages']+[{'role': 'user', 'content': call['prompt']}]}
            self.ledger['requests'].append({'turn': turn, 'status': 'returned', 'payload_sha256': core.digest(core.canonical(payload)), 'content': call['response']})

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def save(self, pilot=False):
        source = 'approved_probe/extraction_pack.json' if pilot else f'http_capture/requests/{self.cid}.json'
        ledger_path = self.run/('approved_probe/requests.json' if pilot else source)
        core.write_json(ledger_path, self.ledger)
        if pilot:
            core.write_json(self.run/source, self.pack)
        core.write_json(self.run/'imports'/f'{self.cid}.json', {'source': source,
            'pack_sha256': self.pack['pack_sha256'], 'request_ledger_sha256': core.digest(ledger_path.read_bytes()) if pilot else core.digest(core.canonical(self.ledger))})

    def test_both_historical_file_hash_and_current_canonical_hash(self):
        for pilot in [False, True]:
            self.save(pilot)
            self.assertEqual(audit.verify_lineage(self.run, self.pack, 'agnes-2.5-flash'), self.ledger)

    def test_changed_response_is_detected_even_with_updated_ledger_hash(self):
        self.ledger['requests'][1]['content'] = 'different reply'
        self.save()
        with self.assertRaisesRegex(ValueError, 'differs from parsed'):
            audit.verify_lineage(self.run, self.pack, 'agnes-2.5-flash')

    def test_message_dates_are_explicitly_not_event_times(self):
        second = dict(self.pack['relations'][0], source_id='chunk-second', description='different fact',
                      observations={'chat_timestamps': ['20260509_01:00']})
        packs = {'a': self.pack, 'b': {'entities': [], 'relations': [second]}}
        result = audit.merge_exposure(packs)
        self.assertEqual(result['endpoint_pairs']['counts']['multiple_sources_and_message_dates'], 1)
        self.assertIn('Message dates are not event times', result['interpretation'])


if __name__ == '__main__':
    unittest.main()
