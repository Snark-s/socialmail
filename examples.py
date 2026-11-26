# SPDX-License-Identifier: MPL-2.0
from pathlib import Path
from protocol import event,new_key,mail
p=event(new_key(),'alice@example.org','post',{'text':'Привет, друзья!','media':['https://example.org/photo.jpg']})
Path('example.eml').write_bytes(mail(p,'bob@example.org').as_bytes())
print('example.eml (not sent)')
