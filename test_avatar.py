# SPDX-License-Identifier: MPL-2.0
import tempfile,unittest
from pathlib import Path
from PIL import Image
from core import Store
from protocol import mail,parse
import avatar_codec as av

class AvatarTests(unittest.TestCase):
    def test_signed_avatar(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);a=Store(p/'a.json');b=Store(p/'b.json')
            a.d['email']='a@example.org';b.d['email']='b@example.org'
            pic=p/'photo.png';Image.new('RGB',(320,240),'teal').save(pic)
            data=av.encode(pic);self.assertEqual(av.decode(data).size,(160,160))
            e=a.make('avatar',{'image':data,'revision':1})
            self.assertEqual(parse(mail(e,b.d['email']).as_bytes()),e)
            self.assertFalse(b.receive(e))
            b.d['following'][a.d['email']]='pending'
            self.assertTrue(b.receive(a.make('accept',{},b.d['email'])))
            self.assertTrue(b.receive(e));self.assertFalse(b.receive(e))
            self.assertTrue(b.receive(a.make('avatar',{'image':'','revision':2})))
            with self.assertRaises(ValueError):a.make('avatar',{'image':'invalid','revision':3})
            with self.assertRaises(ValueError):a.make('avatar',{'image':'','revision':0})
if __name__=='__main__':unittest.main()
