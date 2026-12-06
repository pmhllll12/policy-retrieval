"""로그인 페이지용 작은 웹 서버 (파이썬 표준 라이브러리만 사용).

실행:
    python web/server.py                 # http://127.0.0.1:8780
    python web/server.py --port 9000
    python web/server.py --add-user me@example.com 홍길동   # 비밀번호는 입력창에서 받음

계정은 web/users.json 에 저장된다(비밀번호는 PBKDF2 해시로만 저장).
users.json 이 없으면 web/seed_users.json 의 데모 계정으로 새로 만든다.
"""
import argparse
import getpass
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
PUBLIC = HERE / "public"
USERS_FILE = HERE / "users.json"
SEED_FILE = HERE / "seed_users.json"

COOKIE = "sid"
SESSION_TTL = 60 * 60 * 8            # 일반 로그인: 8시간
REMEMBER_TTL = 60 * 60 * 24 * 30     # 로그인 상태 유지: 30일
MAX_FAILS, LOCK_SECONDS = 5, 5 * 60  # 5번 틀리면 5분 잠금
ITERATIONS = 200_000
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png"}

lock = threading.Lock()
sessions = {}   # sid -> {"email", "expires"}
fails = {}      # email -> [count, first_fail_time]


# ---------------------------------------------------------------- 계정
def hash_pw(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS)
    return salt, digest.hex()


def load_users():
    if not USERS_FILE.exists():
        seed = json.loads(SEED_FILE.read_text(encoding="utf-8"))
        users = []
        for u in seed:
            salt, h = hash_pw(u["password"])
            users.append({"email": u["email"].lower(), "name": u["name"], "salt": salt, "hash": h})
        save_users(users)
        print(f"[init] {SEED_FILE.name} 의 데모 계정 {len(users)}개로 {USERS_FILE.name} 를 만들었습니다.")
    return json.loads(USERS_FILE.read_text(encoding="utf-8"))["users"]


def save_users(users):
    USERS_FILE.write_text(json.dumps({"users": users}, ensure_ascii=False, indent=2), encoding="utf-8")


def check_login(email, password):
    for u in load_users():
        if u["email"] == email:
            _, h = hash_pw(password, u["salt"])
            return u if hmac.compare_digest(h, u["hash"]) else None
    hash_pw(password)  # 없는 계정이어도 같은 시간이 걸리게
    return None


# ---------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = "LoginDemo/1.0"

    # --- 도우미
    def session(self):
        jar = cookies.SimpleCookie(self.headers.get("Cookie", ""))
        sid = jar[COOKIE].value if COOKIE in jar else None
        with lock:
            s = sessions.get(sid)
            if s and s["expires"] < time.time():
                sessions.pop(sid, None)
                s = None
        return sid, s

    def send(self, code, body=b"", ctype="text/plain; charset=utf-8", headers=()):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def json(self, code, obj, headers=()):
        self.send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8", headers)

    def redirect(self, where):
        self.send(302, headers=[("Location", where)])

    def file(self, name):
        path = (PUBLIC / name).resolve()
        if PUBLIC not in path.parents or not path.is_file():
            return self.send(404, "없는 페이지입니다".encode())
        self.send(200, path.read_bytes(), TYPES.get(path.suffix, "application/octet-stream"))

    def read_json(self):
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return None  # 다른 사이트의 폼 전송(CSRF) 막기
        n = int(self.headers.get("Content-Length") or 0)
        if n > 10_000:
            return None
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return None

    def log_message(self, fmt, *args):
        print(f"[{self.log_date_time_string()}] {fmt % args}")

    # --- GET
    def do_GET(self):
        path = urlparse(self.path).path
        _, s = self.session()
        if path == "/":
            return self.redirect("/app" if s else "/login")
        if path == "/login":
            return self.redirect("/app") if s else self.file("login.html")
        if path == "/app":
            return self.file("app.html") if s else self.redirect("/login")
        if path == "/api/me":
            if not s:
                return self.json(401, {"error": "로그인이 필요합니다."})
            u = next((u for u in load_users() if u["email"] == s["email"]), None)
            return self.json(200, {"email": s["email"], "name": u["name"] if u else s["email"]})
        if path.startswith("/static/"):
            return self.file(path[len("/static/"):])
        self.send(404, "없는 페이지입니다".encode())

    # --- POST
    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/login":
            return self.login()
        if path == "/api/logout":
            sid, _ = self.session()
            with lock:
                sessions.pop(sid, None)
            return self.json(200, {"ok": True}, [("Set-Cookie", f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax")])
        self.send(404)

    def login(self):
        data = self.read_json()
        if data is None:
            return self.json(400, {"error": "잘못된 요청입니다."})
        email = str(data.get("email", "")).strip().lower()
        password = str(data.get("password", ""))
        remember = bool(data.get("remember"))
        if not EMAIL_RE.match(email):
            return self.json(400, {"error": "이메일 형식을 확인해 주세요.", "field": "email"})
        if not password:
            return self.json(400, {"error": "비밀번호를 입력해 주세요.", "field": "password"})

        now = time.time()
        with lock:
            cnt, first = fails.get(email, (0, now))
            if now - first > LOCK_SECONDS:
                cnt, first = 0, now
            if cnt >= MAX_FAILS:
                wait = int(LOCK_SECONDS - (now - first)) // 60 + 1
                return self.json(429, {"error": f"로그인에 여러 번 실패했습니다. 약 {wait}분 뒤에 다시 시도해 주세요."})

        user = check_login(email, password)
        if not user:
            with lock:
                fails[email] = (cnt + 1, first)
                left = MAX_FAILS - cnt - 1
            msg = "이메일 또는 비밀번호가 올바르지 않습니다."
            if 0 < left <= 2:
                msg += f" ({left}번 더 틀리면 5분 동안 잠깁니다)"
            return self.json(401, {"error": msg})

        ttl = REMEMBER_TTL if remember else SESSION_TTL
        sid = secrets.token_urlsafe(32)
        with lock:
            fails.pop(email, None)
            sessions[sid] = {"email": email, "expires": now + ttl}
        cookie = f"{COOKIE}={sid}; Path=/; HttpOnly; SameSite=Lax"
        if remember:
            cookie += f"; Max-Age={ttl}"
        self.json(200, {"ok": True, "redirect": "/app"}, [("Set-Cookie", cookie)])


def add_user(email, name):
    email = email.strip().lower()
    if not EMAIL_RE.match(email):
        raise SystemExit("이메일 형식이 올바르지 않습니다.")
    pw = getpass.getpass("비밀번호: ")
    if len(pw) < 8 or pw != getpass.getpass("비밀번호 확인: "):
        raise SystemExit("비밀번호가 8자 미만이거나 서로 다릅니다.")
    users = [u for u in load_users() if u["email"] != email]
    salt, h = hash_pw(pw)
    users.append({"email": email, "name": name, "salt": salt, "hash": h})
    save_users(users)
    print(f"{email} 계정을 저장했습니다.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8780)
    ap.add_argument("--add-user", nargs=2, metavar=("EMAIL", "NAME"))
    a = ap.parse_args()
    if a.add_user:
        return add_user(*a.add_user)
    load_users()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"로그인 서버: http://127.0.0.1:{a.port}  (Ctrl+C 로 종료)")
    srv.serve_forever()


if __name__ == "__main__":
    main()
