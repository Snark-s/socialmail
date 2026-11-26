# SPDX-License-Identifier: MPL-2.0
import unittest,io,tempfile
from pathlib import Path
from PIL import Image
from protocol import event,new_key,mail,parse
import rich_content as rich
from core import Store

class RichTests(unittest.TestCase):
    def sample(self):
        im=Image.new('RGB',(800,500),'#126c89')
        b=rich.encode_image(im);b['caption']='Подпись'
        return [{'type':'heading','text':'Заголовок <script>'},{'type':'paragraph','text':'Начало'},b,{'type':'quote','text':'После изображения'},{'type':'list','text':'Первый\nВторой'},{'type':'link','url':'https://example.org','caption':'Сайт'}]
    def test_order_and_mail(self):
        blocks=self.sample()
        e=event(new_key(),'a@example.org','post',rich.payload(blocks))
        m=mail(e,'b@example.org')
        self.assertEqual(parse(m.as_bytes()),e)
        rendered=m.get_body(preferencelist=('html',)).get_content()
        self.assertIn('&lt;script&gt;',rendered)
        self.assertLess(rendered.index('Начало'),rendered.index('<img'))
        self.assertLess(rendered.index('<img'),rendered.index('После изображения'))
        self.assertEqual(len([p for p in m.walk() if p.get_content_type()=='image/jpeg']),1)
    def test_plain_compatibility(self):
        p=rich.payload([{'type':'paragraph','text':'hello'}])
        self.assertEqual(p,{'text':'hello','media':[]})
    def test_unsafe_link(self):
        with self.assertRaises(ValueError):rich.payload([{'type':'link','url':'javascript:alert(1)','caption':''}])
    def test_remote_images_no_autoload(self):
        html,attachments=rich.mail_html([{'type':'image_url','url':'https://example.org/photo.jpg','caption':'Фото'}],'id')
        self.assertNotIn('<img',html);self.assertEqual(attachments,[])
    def test_bad_image(self):
        b=self.sample()[2];b['data']='YWJj'
        with self.assertRaises(Exception):rich.payload([b])
    def test_tampered_projection(self):
        p=rich.payload(self.sample());p['text']='wrong'
        with self.assertRaises(ValueError):event(new_key(),'a@example.org','post',p)
    def test_alpha(self):
        b=rich.encode_image(Image.new('RGBA',(40,40),(255,0,0,80)))
        self.assertEqual(b['mime'],'image/png');rich.validate([b])
    def test_saved(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'state.json';s=Store(p);s.d['email']='a@example.org'
            e=s.make('post',rich.payload(self.sample()));s.record(e)
            self.assertEqual(Store(p).d['events'][e['id']],e)
if __name__=='__main__':unittest.main()
