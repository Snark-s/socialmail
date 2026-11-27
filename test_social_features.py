# SPDX-License-Identifier: MPL-2.0
import unittest,tempfile,io
from pathlib import Path
from PIL import Image
from core import Store
from protocol import mail,parse,event,new_key
import rich_content as rich
import social_features as social
import lifecycle as life

class SocialTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.a,self.b,self.c=[Store(Path(self.tmp.name)/n) for n in 'abc']
        for s,n in zip((self.a,self.b,self.c),'abc'):s.d['email']=n+'@example.org'
        self.a.d['following'][self.b.d['email']]='pending'
        q=self.a.make('follow',{},self.b.d['email']);self.b.receive(q);self.b.pin(q);self.b.d['followers'][self.a.d['email']]='active'
        self.assertTrue(self.a.receive(self.b.make('accept',{},self.a.d['email'])))
    def test_profile(self):
        p=self.a.make('profile',{'name':'Alice','bio':'About me','revision':1})
        self.a.record(p)
        self.assertTrue(self.b.receive(parse(mail(p,self.b.d['email']).as_bytes())))
        self.assertEqual(social.name(self.b.d,self.a.d['email']),'Alice')
        self.assertFalse(self.c.receive(p))
        older=self.a.make('profile',{'name':'Old','bio':'','revision':1})
        newer=self.a.make('profile',{'name':'New','bio':'','revision':2})
        self.b.receive(newer);self.b.receive(older)
        self.assertEqual(social.name(self.b.d,self.a.d['email']),'New')
        with self.assertRaises(ValueError):self.a.make('profile',{'name':'x'*81,'bio':'','revision':3})
    def test_direct_message(self):
        e=self.a.make('direct_message',{'text':'Hello privately'},self.b.d['email']);self.a.record(e)
        self.assertTrue(social.can_message(self.a.d,self.b.d['email']))
        self.assertTrue(social.can_message(self.b.d,self.a.d['email']))
        self.assertTrue(self.b.receive(parse(mail(e,self.b.d['email']).as_bytes())))
        self.assertFalse(self.c.receive(e));self.assertFalse(self.b.receive(e))
        self.assertEqual(social.conversation(self.a.d,self.b.d['email']),[e])
        self.assertEqual(social.conversation(self.b.d,self.a.d['email']),[e])
        self.assertEqual(social.posts(self.b.d,self.a.d['email']),[])
        self.assertFalse(life.archive(self.b.d,self.a.d['email']))
        with self.assertRaises(ValueError):mail(e,self.c.d['email'])
        self.b.d['followers'].pop(self.a.d['email'])
        self.assertFalse(self.b.receive(self.a.make('direct_message',{'text':'later'},self.b.d['email'])))
        self.assertFalse(social.can_message(self.b.d,self.a.d['email']))
    def test_album(self):
        img=rich.encode_image(Image.new('RGB',(100,100),'blue'))
        payload=rich.payload([img]);payload['album']='Travel'
        e=self.b.make('post',payload);self.b.record(e)
        self.b.d['post_scopes']={e['id']:{'mode':'group','group':'Friends'}}
        self.assertTrue(self.a.receive(parse(mail(e,self.a.d['email']).as_bytes())))
        self.assertEqual(social.albums(self.a.d,self.b.d['email']),{'Travel':[e]})
        self.assertEqual(social.albums(self.c.d,self.b.d['email']),{})
        self.assertEqual(life.archive(self.b.d,self.a.d['email']),[])
        with self.assertRaises(ValueError):self.b.make('post',{'text':'no image','media':[],'album':'Bad'})
        deleted=self.b.make('delete_post',{'post':e['id']});self.assertTrue(self.a.receive(deleted))
        self.assertEqual(social.albums(self.a.d,self.b.d['email']),{})
if __name__=='__main__':unittest.main()
