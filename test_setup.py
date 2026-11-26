# SPDX-License-Identifier: MPL-2.0
import unittest
from unittest.mock import patch,MagicMock
import mail_setup as ms
from core import Mail
class SetupTests(unittest.TestCase):
    def test_known_domains(self):
        for a,p in [('a@gmail.com','Gmail'),('a@ya.ru','Яндекс'),('a@bk.ru','Mail'),('a@icloud.com','iCloud')]:
            self.assertEqual(ms.provider_for(a),p); self.assertEqual(ms.preset(a)['provider'],p)
    def test_yandex_preset(self):
        cfg=ms.preset('example-test@yandex.com')
        self.assertEqual(cfg['imap'],'imap.yandex.ru')
        self.assertEqual(cfg['smtp'],'smtp.yandex.ru')
        self.assertEqual(cfg['imap_user'],'example-test')
        self.assertEqual(cfg['smtp_user'],'example-test')
        self.assertEqual(ms.preset('a@example.org','Яндекс')['imap_user'],'a@example.org')
    @patch('core.imaplib.IMAP4_SSL')
    def test_imap_error_stage(self,imap):
        import imaplib
        imap.return_value.__enter__.return_value.login.side_effect=imaplib.IMAP4.error('test error')
        with self.assertRaisesRegex(RuntimeError,'IMAP .*отклонил вход'):
            Mail(ms.preset('a@yandex.ru'),'test').test_connection()
    @patch('core.smtplib.SMTP_SSL')
    @patch('core.imaplib.IMAP4_SSL')
    def test_smtp_error_stage(self,imap,smtp):
        import smtplib
        imap.return_value.__enter__.return_value.select.return_value=('OK',[])
        smtp.return_value.__enter__.return_value.login.side_effect=smtplib.SMTPAuthenticationError(535,b'failure')
        with self.assertRaisesRegex(RuntimeError,'SMTP .*535'):
            Mail(ms.preset('a@yandex.ru'),'test').test_connection()
    def test_unknown_no_guesses(self):
        self.assertIsNone(ms.preset('a@example.org'))
    def test_explicit_provider(self):
        self.assertEqual(ms.preset('a@example.org','Gmail')['smtp'],'smtp.gmail.com')
    def test_custom(self):
        self.assertEqual(ms.custom('a@example.org','imap.example.org','smtp.example.org',993,587,'a')['smtp_user'],'a')
        with self.assertRaises(ValueError):ms.custom('a@example.org','imap.example.org','smtp.example.org',993,25,'a')
    def test_icloud(self):
        cfg=ms.preset('a@icloud.com')
        self.assertEqual(cfg['imap_user'],'a'); self.assertEqual(cfg['smtp_port'],587)
    @patch('core.smtplib.SMTP')
    def test_starttls_before_login(self,smtp):
        s=smtp.return_value.__enter__.return_value
        with Mail(ms.preset('a@icloud.com'),'not-a-real-secret').smtp_connection():pass
        self.assertEqual([c[0] for c in s.method_calls],['ehlo','starttls','ehlo','login'])
    @patch('core.smtplib.SMTP_SSL')
    @patch('core.imaplib.IMAP4_SSL')
    def test_connection_readonly_no_send(self,imap,smtp):
        i=imap.return_value.__enter__.return_value;i.select.return_value=('OK',[])
        s=smtp.return_value.__enter__.return_value
        Mail(ms.preset('a@gmail.com'),'not-a-real-secret').test_connection()
        i.select.assert_called_once_with('INBOX',readonly=True);s.send_message.assert_not_called()
    def test_no_recipients(self):
        self.assertEqual(Mail(ms.preset('a@gmail.com'),'test').send({},[]),([],[]))
if __name__=='__main__':unittest.main()
