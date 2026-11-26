# Socialmail: совместимость, 26 ноября 2026

Цель: открытые стандарты, отсутствие обязательных серверов, рекламы, рекомендаций и неявного расширения аудитории. Общий SMTP/IMAP сам по себе не означает совместимости социальных операций.

| Источник | Что использовать | Граница |
|---|---|---|
| Re:social, Emile van Bergen, 2024 | Почта как основное хранилище, MIME, папки, обычные ответы | В статье нет полного wire format; не принимаем алгоритмическое распространение |
| Mr. Privacy / SocialBar, Stanford | SMTP/IMAP, локальный индекс, внешний хостинг медиа | Историческая собственная модель объектов |
| Epistol | Лента и обычные почтовые цепочки | Не отдельный социальный протокол |
| Delta Chat / chatmail | Опыт доставки, шифрование, группы | Отдельный протокол; не выдавать себя за Delta Chat |
| Raven Social | Явное подтверждение отправки | Собственный федеративный сервис |
| Mailing lists | List-Id, List-Post, List-Subscribe, List-Unsubscribe | Использовать только реальные рассылки |
| ActivityStreams 2.0 | Модель событий | Не требовать HTTP inbox/outbox, WebFinger или ActivityPub |

## 0.2
- RFC 5322: In-Reply-To, References, темы веток, читаемые пересланные комментарии.
- RFC 9078 (Experimental): прямой like имеет дополнительную UTF-8 MIME-часть с Content-Disposition: reaction. Relay и unlike не объявляются положительной реакцией ретранслятора.
- RFC 2369: mailto List-Unsubscribe. Пока обычную отписку обрабатывает человек; подписанную — клиент. RFC 8058 не реализован.
- Wire v1 не изменён. Сторонние клиенты и реальные провайдеры не испытаны.

## План
1. Импорт обычных ответов и реакций по References/In-Reply-To с явной маркировкой отсутствия подписи Socialmail. Не доверять From как криптографическому удостоверению личности.
2. Сообщества: стандартные почтовые рассылки Mailman/Sympa; импорт с явным согласием и модерацией.
3. IMAP: журнал событий и состояния, UID/UIDVALIDITY, дедупликация, разрешение конфликтов, восстановление на чистой установке; ключи только в защищённых резервных копиях.
4. ActivityStreams: post → Create/Note, comment → Create/Note с inReplyTo, follow → Follow, accept → Accept, unfollow → Undo(Follow), like → Like, unlike → Undo(Like). Relay — транспорт, не Announce. Для точного обратимого отображения нужны устойчивые actor ID и ссылки на исходные Follow/Like. Не расширять аудиторию приватных сообщений.
5. OpenPGP RFC 9580 / Autocrypt: исследовать отдельное расширение шифрования; не смешивать Ed25519 и OpenPGP.
6. OAuth, реальные испытания двух отдельных тестовых ящиков, лимиты, независимый второй клиент и векторы подписи.

## Источники
- https://schrijfsels.substack.com/p/can-social-media-be-built-on-top-241
- https://mobisocial.stanford.edu/papers/mrprivacy.pdf
- https://andjar.github.io/epistol/
- https://github.com/deltachat/spec/blob/master/spec.md
- https://delta.chat/en/help
- https://www.w3.org/TR/activitystreams-core/
- https://www.w3.org/TR/activitypub/
- https://www.rfc-editor.org/rfc/rfc5322
- https://www.rfc-editor.org/rfc/rfc9078
- https://www.rfc-editor.org/rfc/rfc2369
- https://www.rfc-editor.org/rfc/rfc2919
- https://docs.autocrypt.org/level1.html
