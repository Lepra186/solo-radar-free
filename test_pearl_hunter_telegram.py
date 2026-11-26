import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from pearl_hunter_telegram import api, paired_chat, private_create, private_read, deliver, TOKEN, CHAT

FAKE='123456:'+ 'a'*30

def update(chat=123, kind='private', text='/pair abc'):
    return {'message':{'text':text,'chat':{'id':chat,'type':kind},'from':{'id':chat,'is_bot':False}}}

class TelegramTests(unittest.TestCase):
    def test_pair_private_and_unique(self):
        self.assertEqual(paired_chat([update(),update(123)],'abc'),123)
        for rows in ([update(kind='group')],[update(text='/pair bad')],[update(),update(456)]):
            with self.assertRaises(ValueError): paired_chat(rows,'abc')
    def test_private_files(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/TOKEN
            private_create(p,FAKE)
            self.assertEqual(private_read(p),FAKE)
            self.assertEqual(p.stat().st_mode & 0o777,0o600)
            with self.assertRaises(FileExistsError): private_create(p,'other')
            p.chmod(0o644)
            with self.assertRaises(ValueError): private_read(p)
            link=Path(d)/'link'; link.symlink_to(p)
            with self.assertRaises(OSError): private_read(link)
    def test_send_fixed_recipient(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); private_create(p/TOKEN,FAKE); private_create(p/CHAT,'123')
            calls=[]
            deliver(p,lambda _: 'SHADOW',lambda *a:calls.append(a))
            self.assertEqual(calls,[(FAKE,'sendMessage',{'chat_id':123,'text':'SHADOW'})])
    def test_http_request_and_sanitized_error(self):
        def opener(req,timeout):
            self.assertEqual(req.get_method(),'POST')
            self.assertEqual(json.loads(req.data),{'chat_id':123})
            return io.BytesIO(b'{"ok":true,"result":{}}')
        self.assertEqual(api(FAKE,'sendMessage',{'chat_id':123},opener),{})
        def bad(*a,**k): raise OSError(FAKE)
        with self.assertRaisesRegex(RuntimeError,'Telegram API unavailable') as e: api(FAKE,'sendMessage',{},bad)
        self.assertNotIn(FAKE,str(e.exception))
    def test_api_allowlist(self):
        with self.assertRaises(ValueError): api(FAKE,'deleteWebhook',{})
        with self.assertRaises(ValueError): api('bad','sendMessage',{})

    def test_bot_identity_and_webhook(self):
        from pearl_hunter_telegram import bot_identity, PairError
        calls=[]
        def request(token,method,payload):
            calls.append(method)
            return {'username':'PearlTestBot'} if method=='getMe' else {'url':''}
        self.assertEqual(bot_identity(FAKE,request),'PearlTestBot')
        self.assertEqual(calls,['getMe','getWebhookInfo'])
        def webhook(token,method,payload):
            return {'username':'PearlTestBot'} if method=='getMe' else {'url':'https://example.org/private'}
        with self.assertRaisesRegex(PairError,'webhook') as e:
            bot_identity(FAKE,webhook)
        self.assertNotIn('example.org',str(e.exception))

    def test_http_code_without_token(self):
        from urllib.error import HTTPError
        from pearl_hunter_telegram import TelegramError
        def denied(req,timeout):
            raise HTTPError(req.full_url,401,'Unauthorized',{},None)
        with self.assertRaisesRegex(TelegramError,'HTTP 401') as e:
            api(FAKE,'getMe',{},denied)
        self.assertNotIn(FAKE,str(e.exception))
