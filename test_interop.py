# SPDX-License-Identifier: MPL-2.0
import unittest
from email import policy
from email.parser import BytesParser
from protocol import event, new_key, mail, parse, message_id

class InteropTests(unittest.TestCase):
    def setUp(self):
        self.a='alice@example.org'; self.b='bob@example.net'; self.c='carol@example.com'
        self.ak=new_key(); self.bk=new_key(); self.ck=new_key()
        self.p=event(self.ak,self.a,'post',{'text':'Привет','media':['https://example.org/image.png']})
        self.q=event(self.bk,self.b,'comment',{'post':self.p['id'],'parent':None,'text':'Красиво!'},self.a)
    def decoded(self,e,to,known=None):
        raw=mail(e,to,known).as_bytes(); self.assertEqual(parse(raw),e)
        return BytesParser(policy=policy.default).parsebytes(raw)
    def test_post_and_reply_thread(self):
        p=self.decoded(self.p,self.b); q=self.decoded(self.q,self.a)
        self.assertEqual(q['In-Reply-To'],p['Message-ID']); self.assertEqual(q['References'],p['Message-ID'])
        self.assertEqual(q['Subject'],'Re: '+p['Subject']); self.assertIn('Красиво!',q.get_body().get_content())
        self.assertIn('mailto:',p['List-Unsubscribe']); self.assertEqual(p['To'],self.b)
    def test_nested_reply(self):
        r=event(self.ck,self.c,'comment',{'post':self.p['id'],'parent':self.q['id'],'text':'Да'},self.a)
        m=self.decoded(r,self.a,{self.q['id']:self.q}); root=message_id(self.p['id'],self.a); parent=message_id(self.q['id'],self.b)
        self.assertEqual(m['In-Reply-To'],parent); self.assertEqual(m['References'],root+' '+parent)
    def test_reaction_and_relay(self):
        r=event(self.bk,self.b,'react',{'post':self.p['id'],'reaction':'like'},self.a)
        m=self.decoded(r,self.a); parts=[p for p in m.walk() if p.get_content_disposition()=='reaction']
        self.assertEqual(len(parts),1); self.assertEqual(parts[0].get_content().strip(),'👍')
        self.assertEqual(m['In-Reply-To'],message_id(self.p['id'],self.a))
        relay=event(self.ak,self.a,'relay',{'event':r}); m=self.decoded(relay,self.c)
        self.assertFalse(any(p.get_content_disposition()=='reaction' for p in m.walk()))
        self.assertIn(self.b,m.get_body().get_content())
    def test_relay_comment_plain_text(self):
        r=event(self.ak,self.a,'relay',{'event':self.q}); m=self.decoded(r,self.c)
        self.assertIn('Красиво!',m.get_body().get_content()); self.assertIn(self.b,m.get_body().get_content())
    def test_unlike_not_positive_reaction(self):
        r=event(self.bk,self.b,'react',{'post':self.p['id'],'reaction':'unlike'},self.a)
        m=self.decoded(r,self.a); self.assertFalse(any(p.get_content_disposition()=='reaction' for p in m.walk()))
    def test_ordinary_mail_is_not_signed_event(self):
        self.assertIsNone(parse(b'From: bob@example.net\r\nTo: alice@example.org\r\nSubject: Re: post\r\n\r\nordinary reply'))
if __name__=='__main__': unittest.main()
