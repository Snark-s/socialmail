# SPDX-License-Identifier: MPL-2.0
"""Provider presets. No credentials are sent to a discovery service."""
import re
from protocol import address

PROVIDERS = {
    'Gmail': (('gmail.com','googlemail.com'), 'imap.gmail.com', 'smtp.gmail.com', 465,
              'https://myaccount.google.com/apppasswords',
              'Включи двухэтапную проверку в Google и создай пароль приложения Socialmail. Вставь его сюда.'),
    'Яндекс': (('yandex.ru','yandex.com','ya.ru','yandex.by','yandex.kz'), 'imap.yandex.ru', 'smtp.yandex.ru', 465,
               'https://id.yandex.ru/security/app-passwords',
               'В настройках Яндекс Почты включи IMAP и пароли приложений/OAuth-токены. Создай пароль приложения типа «Почта».'),
    'Mail': (('mail.ru','inbox.ru','list.ru','bk.ru','internet.ru'), 'imap.mail.ru', 'smtp.mail.ru', 465,
             'https://help.mail.ru/mail/faq/password/external/',
             'Создай пароль для внешнего приложения в настройках безопасности Mail.'),
    'iCloud': (('icloud.com','me.com','mac.com'), 'imap.mail.me.com', 'smtp.mail.me.com', 587,
               'https://account.apple.com/',
               'Создай пароль приложения в аккаунте Apple.'),
}
def provider_for(email):
    domain=email.strip().lower().rsplit('@',1)[-1]
    return next((name for name, p in PROVIDERS.items() if domain in p[0]), 'Другая почта')
def preset(email, provider=None):
    email=address(email)
    provider=provider or provider_for(email)
    if provider not in PROVIDERS: return None
    _, imap, smtp, port, _, _ = PROVIDERS[provider]
    return dict(email=email,provider=provider,imap=imap,smtp=smtp,imap_port=993,smtp_port=port,
                imap_user=email.split('@')[0] if provider=='iCloud' or (provider=='Яндекс' and email.split('@')[1] in PROVIDERS['Яндекс'][0]) else email,
                smtp_user=email.split('@')[0] if provider=='Яндекс' and email.split('@')[1] in PROVIDERS['Яндекс'][0] else email)
def custom(email, imap, smtp, imap_port, smtp_port, login):
    email=address(email)
    for host in (imap,smtp):
        if not re.fullmatch(r'[A-Za-z0-9.-]+',host) or '.' not in host: raise ValueError('Укажи корректные имена почтовых серверов.')
    ip,sp=int(imap_port),int(smtp_port)
    if not 1<=ip<=65535 or sp not in (465,587): raise ValueError('Для отправки поддерживаются защищённые порты 465 и 587.')
    return dict(email=email,provider='Другая почта',imap=imap,smtp=smtp,imap_port=ip,smtp_port=sp,
                imap_user=login or email,smtp_user=login or email)
def vault():
    # Only the operating-system Windows credential store, never a plaintext fallback.
    from keyring.backends.Windows import WinVaultKeyring
    return WinVaultKeyring()
def get_saved(email):
    return vault().get_password('Socialmail',email)
def remember(email, code):
    vault().set_password('Socialmail',email,code)
def forget(email):
    v=vault()
    if v.get_password('Socialmail',email) is not None: v.delete_password('Socialmail',email)
