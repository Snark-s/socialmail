# SPDX-License-Identifier: MPL-2.0
import unittest,tempfile
from pathlib import Path
from email.message import EmailMessage
from PIL import Image
from core import Store
from protocol import mail,parse
import email_readers as er
import friend_groups as fg
import rich_content as rich

class EmailReaders(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.s=Store(Path(self.tmp.name)/'state.json');self.s.d['email']='owner@example.org'
        self.a='reader@example.org';self.entry=er.invite(self.s.d,self.a);self.inv=er.invitation(self.s.d['email'],self.a,self.entry)
    def reply(self,msg,text,author=None,mid='1',auto=False):
        m=EmailMessage();m['From']=author or self.a;m['To']=self.s.d['email'];m['Subject']='Re: '+str(msg['Subject']);m['Message-ID']='<'+mid+'@example.org>'
        if auto:m['Auto-Submitted']='auto-replied'
        m.set_content(text);return m.as_bytes()
    def join(self):
        self.assertTrue(er.receive(self.s,self.reply(self.inv,'Подписаться\n\n> Original')))
    def post(self):
        e=self.s.make('post',{'text':'Hello','media':[]});self.s.record(e);self.s.d.setdefault('audiences',{})[e['id']]=[self.a];self.s.save()
        return e,er.publication(e,self.a,self.entry)
    def test_opt_in(self):
        self.assertEqual(fg.recipients(self.s.d,'all'),[])
        self.assertFalse(er.receive(self.s,self.reply(self.inv,'Subscribe',author='other@example.org')))
        self.assertFalse(er.receive(self.s,self.reply(self.inv,'Subscribe',auto=True)))
        self.join();self.assertEqual(fg.recipients(self.s.d,'all'),[self.a]);self.assertNotIn(self.a,self.s.d['pins'])
        self.assertFalse(er.receive(self.s,self.reply(self.inv,'Subscribe')))
    def test_comment_and_unsubscribe(self):
        self.join();e,m=self.post()
        raw=self.reply(m,'My reply\n\n> Quoted post',mid='2')
        self.assertTrue(er.receive(self.s,raw));self.assertFalse(er.receive(self.s,raw))
        self.assertFalse(any(x['kind']=='mail_comment' for x in self.s.d['events'].values()))
        k=next(iter(self.s.d['email_comments_pending']))
        c=er.approve(self.s,k)
        self.assertEqual(c['payload'],{'post':e['id'],'text':'My reply'})
        self.assertNotIn(self.a,str(c))
        self.assertEqual(parse(mail(c,'friend@example.org').as_bytes()),c)
        self.assertTrue(er.receive(self.s,self.reply(m,'Unsubscribe',mid='3')))
        self.assertFalse(er.active(self.s.d,self.a));self.assertFalse(er.receive(self.s,self.reply(m,'Again',mid='4')))
    def test_no_access_to_other_post(self):
        self.join();e,m=self.post();self.s.d['audiences'][e['id']]=[]
        self.assertFalse(er.receive(self.s,self.reply(m,'Text',mid='2')))
    def test_new_invite_invalidates_old(self):
        er.invite(self.s.d,self.a)
        self.assertFalse(er.receive(self.s,self.reply(self.inv,'Subscribe')))
    def test_rich_mail(self):
        p=self.s.make('post',rich.payload([rich.encode_image(Image.new('RGB',(100,100),'blue'))]))
        m=er.publication(p,self.a,self.entry)
        self.assertIsNotNone(m.get_body(('html',)))
        self.assertTrue(any(x.get_content_type()=='image/jpeg' for x in m.walk()))
        self.assertIsNone(parse(m.as_bytes()))
    def test_signed_upgrade_available(self):
        self.join();other=Store(Path(self.tmp.name)/'reader.json');other.d['email']=self.a
        e=other.make('follow',{},self.s.d['email']);self.assertTrue(self.s.receive(e))
        self.assertIn(e,self.s.requests())
if __name__=='__main__':unittest.main()
