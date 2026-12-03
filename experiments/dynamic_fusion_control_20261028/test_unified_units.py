import unittest
from unified_units import pack,schedule,render_units

def unit(name,turn):return dict(id=name,answer_turn_id=turn)

class Packing(unittest.TestCase):
    def test_channel_reservation(self):
        self.assertEqual([x['id'] for x in schedule([unit('d1','1'),unit('d2','2')],[unit('r1','3')])],['d1','r1','d2'])
    def test_atomic_overbudget_group_not_split(self):
        u=[dict(unit('large','1'),cost=20),dict(unit('small','2'),cost=4)]
        result=pack(u,lambda us:sum(x['cost'] for x in us),lambda x:x,5,0)
        self.assertEqual([x['id'] for x in result['selected']],['small'])
    def test_shared_reply_not_double_reserved(self):
        u=[unit('direct','1'),unit('reply','1'),unit('next','2')]
        self.assertEqual(len(pack(u,lambda us:len(us),lambda x:x,5,0)['selected']),2)
    def test_empty_returns_frozen_fallback(self):
        self.assertEqual(pack([],str,len,10,'fallback')['context'],'fallback')
    def test_shared_quote_rendered_once(self):
        atom=dict(doc_id='d',start=1,end=2,speaker='s',required_chunks=['c'],quote='UNIQUE')
        us=[dict(kind='direct',members=[atom]),dict(kind='reply',members=[atom])]
        self.assertEqual(render_units(us,'sources',['c']).count('UNIQUE'),1)

if __name__=='__main__':unittest.main()
