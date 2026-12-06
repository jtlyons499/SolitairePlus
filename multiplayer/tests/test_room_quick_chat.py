import unittest
from types import SimpleNamespace as S
import random
from room_quick_chat import BubbleState, quick_reply, QUICK_LINES

class QuickTests(unittest.TestCase):
    def test_bubbles_local_and_no_replay(self):
        b=BubbleState();rows=[dict(seq=1,name='A',text='old')]
        self.assertIsNone(b.update(1,rows,['A'],0))
        rows.append(dict(seq=2,name='A',text='new'))
        self.assertEqual(b.update(1,rows,['A'],1),(0,'new'))
        self.assertIsNone(b.update(1,rows,['A'],2,False))
        self.assertIsNone(b.update(1,rows,['A'],3,True))
    def test_expiry_and_ambiguous_name(self):
        b=BubbleState();b.update(1,[],['A'],0)
        rows=[dict(seq=1,name='A',text='hi')]
        self.assertIsNone(b.update(1,rows,['A','A'],1))
        rows.append(dict(seq=2,name='A',text='hi'))
        self.assertEqual(b.update(1,rows,['A'],2),(0,'hi'))
        self.assertIsNone(b.update(1,rows,['A'],3502))
    def test_reply_human_exclusion_and_cooldown(self):
        a=S(game=S(hand_number=1,hand_seat_indexes=[0,1,2],npc_busted=[False,False],npcs=[{},{}]),humans={0:0,4:1},names=['Host','Guest','NPC'],banter=S(next_at=0,rng=random.Random(1)))
        self.assertEqual(quick_reply(a,4,QUICK_LINES[0],0)[0],'NPC')
        self.assertIsNone(quick_reply(a,4,QUICK_LINES[0],100))
        a.humans[5]=2
        self.assertIsNone(quick_reply(a,4,QUICK_LINES[0],6000))
