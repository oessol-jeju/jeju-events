#!/usr/bin/env python3
"""비밀번호로 잠근 정적 페이지(docs/montpellier 등)를 풀고 다시 잠근다.

  풀기:  python3 tools/lockpage.py open  docs/montpellier/index.html  원본.html
  잠그기: python3 tools/lockpage.py lock  원본.html  docs/montpellier/index.html  [--img-dir 사진폴더]

- 비밀번호는 실행할 때 물어본다(파일·명령줄에 남기지 않는다).
- lock 은 원본 HTML 안의 상대경로 사진(src="img/xxx.jpg" 같은 것)을 --img-dir 에서 찾아
  data URI 로 넣는다. 사진 파일을 docs/ 에 따로 두지 않아야 비밀번호 없이 열리지 않는다.
- 암호: PBKDF2-SHA256 100만 회 → AES-256-GCM. 브라우저 WebCrypto 로 푼다.
- 원본 HTML 은 저장소에 올리지 말 것(공개 저장소).
"""
import sys, os, re, base64, getpass, argparse
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lockpage_template.html')
MIME = {'.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp'}


def kdf(pw, salt, n):
    return PBKDF2HMAC(hashes.SHA256(), 32, salt, n).derive(pw.encode())


def do_open(locked, out, pw):
    s = open(locked, encoding='utf-8').read()
    m = re.search(r'const D=\{s:"([^"]+)",i:"([^"]+)",n:(\d+),c:"([^"]+)"\}', s)
    if not m:
        sys.exit('잠긴 페이지 형식이 아님: ' + locked)
    salt, iv, n, ct = base64.b64decode(m.group(1)), base64.b64decode(m.group(2)), int(m.group(3)), base64.b64decode(m.group(4))
    open(out, 'w', encoding='utf-8').write(AESGCM(kdf(pw, salt, n)).decrypt(iv, ct, None).decode('utf-8'))
    print('풀림 →', out)


def do_lock(src_path, out, pw, img_dir):
    src = open(src_path, encoding='utf-8').read()
    if img_dir:
        def emb(m):
            name = m.group(2)
            p = os.path.join(img_dir, os.path.basename(name))
            if not os.path.exists(p):
                return m.group(0)
            mime = MIME.get(os.path.splitext(p)[1].lower(), 'application/octet-stream')
            return m.group(1) + 'data:%s;base64,%s' % (mime, base64.b64encode(open(p, 'rb').read()).decode())
        src = re.sub(r'((?:src|href)=")((?:\./)?img/[^"]+)', emb, src)
        left = re.findall(r'(?:src|href)="((?:\./)?img/[^"]+)"', src)
        if left:
            sys.exit('사진을 못 찾음: %s' % left)
    salt, iv, n = os.urandom(16), os.urandom(12), 1000000
    ct = AESGCM(kdf(pw, salt, n)).encrypt(iv, src.encode('utf-8'), None)
    b = lambda x: base64.b64encode(x).decode()
    page = open(TEMPLATE, encoding='utf-8').read()
    page = page.replace('@@S@@', b(salt)).replace('@@I@@', b(iv)).replace('@@N@@', str(n)).replace('@@C@@', b(ct))
    open(out, 'w', encoding='utf-8').write(page)
    print('잠금 →', out, '(%.1f MB)' % (len(page) / 1e6))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['open', 'lock'])
    ap.add_argument('src'); ap.add_argument('out')
    ap.add_argument('--img-dir')
    a = ap.parse_args()
    pw = os.environ.get('LOCKPAGE_PW') or getpass.getpass('비밀번호: ')
    (do_open(a.src, a.out, pw) if a.mode == 'open' else do_lock(a.src, a.out, pw, a.img_dir))
