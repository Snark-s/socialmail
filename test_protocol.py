# SPDX-License-Identifier: MPL-2.0
import unittest,tempfile, pathlib, copy
from core import Store
from protocol import *
class Tests(unittest.TestCase):
    def test_flow(self):
        with tempfile.TemporaryDirectory() as t:
            a,b,c=[Store(pathlib.Path(t)/f'{x}.json') for x in 'abc']
            for x,s in zip('abc',(a,b,c)):s.d['email']=x+'@example.org'
            for s in (b,c):
                f=s.make('follow',{},a.d['email']);s.d['following'][a.d['email']]='pending';self.assertTrue(a.receive(parse(mail(f,a.d['email']).as_bytes())));a.pin(f);a.d['followers'][s.d['email']]='active';self.assertTrue(s.receive(a.make('accept',{},s.d['email'])))
            p=a.make('post',{'text':'Привет!','media':['https://example.org/photo.jpg']});a.d.setdefault('audiences',{})[p['id']]=[b.d['email'],c.d['email']];a.record(p)
            for s in (b,c):self.assertTrue(s.receive(parse(mail(p,s.d['email']).as_bytes())));self.assertFalse(s.receive(p))
            q=b.make('comment',{'text':'Привет','post':p['id'],'parent':None},a.d['email']);self.assertTrue(a.receive(q));r=a.make('relay',{'event':q});self.assertTrue(c.receive(r));self.assertIn(q['id'],c.d['events'])
            self.assertTrue(a.receive(b.make('unfollow',{},a.d['email'])));self.assertNotIn(b.d['email'],a.d['followers'])
            fake=copy.deepcopy(p);fake['payload']['text']='Подмена';self.assertRaises(ValueError,verify,fake)
            evil=event(new_key(),a.d['email'],'post',{'text':'fake','media':[]});self.assertRaises(ValueError,c.receive,evil)
    def test_no_unsolicited(self):
        with tempfile.TemporaryDirectory() as t:
            a=Store(pathlib.Path(t)/'a');a.d['email']='a@example.org';p=event(new_key(),'b@example.org','post',{'text':'spam','media':[]});self.assertFalse(a.receive(p))
    def test_wrong_target(self):
        with tempfile.TemporaryDirectory() as t:
            a=Store(pathlib.Path(t)/'a');a.d['email']='a@example.org';e=event(new_key(),'b@example.org','follow',{},'c@example.org');self.assertFalse(a.receive(e))
if __name__=='__main__':unittest.main()
