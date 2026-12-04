from contextvars import ContextVar
from hmac import compare_digest
import secrets

from werkzeug.wrappers import Request
from workers import import_from_javascript, wsgi

prepared_auth = ContextVar('njuer-prepared-auth',default=None)
METHOD = 'scrypt:32768:8:1'


async def derive(password, salt):
    digest = import_from_javascript('nju_password.mjs').passwordDigest(password,salt)
    return f'{METHOD}${salt}${digest}'


async def prepare(app, req, env, body, storage):
    if len(body) > 32768:
        return None
    request = Request(wsgi.build_environ(req,env,body))
    form = request.form
    session = app.session_interface.open_session(app,request)
    token = session.get('csrf','') if session is not None else ''
    if not token or not compare_digest(token.encode(),form.get('csrf','').encode()):
        return None
    username = form.get('username','').strip().lower()
    password = form.get('password','')
    if not username or len(username.encode('utf-16-le'))>80 or not 8<=len(password)<=128:
        return None
    if form.get('action') == 'register':
        return None,await derive(password,secrets.token_hex(16))
    result = storage.sql.exec('SELECT password_hash FROM Account WHERE username=?',username).toArray()
    if not result:
        return None
    saved = result[0]['password_hash']
    method,salt,_ = saved.split('$',2)
    if method != METHOD:
        return None
    return saved,await derive(password,salt)


def generate_password_hash(password):
    result = prepared_auth.get()
    if result is None or result[0] is not None:
        raise ValueError('无法处理本次注册。请刷新页面后重试。')
    return result[1]


def check_password_hash(saved,password):
    result = prepared_auth.get()
    return bool(result and result[0]==saved and compare_digest(result[1],saved))
