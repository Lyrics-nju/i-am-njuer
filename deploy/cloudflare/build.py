"""Build a Wrangler bundle from the same Flask routes, templates and artwork as the SQL Server app."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
import tomllib
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BUILD = ROOT / '.runtime' / 'cloudflare-build'
SRC = BUILD / 'src'


def change(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError(f'Expected one source occurrence of {old!r}')
    return text.replace(old, new)


def stage_sources():
    SRC.mkdir(parents=True, exist_ok=True)
    for name in ('account_ui','app','campus_ui','community','photos','rules','seed','views'):
        shutil.copyfile(ROOT / f'{name}.py', SRC / f'{name}.py')
    for name in ('db.py','cloud_auth.py','nju_password.mjs','njuer.py'):
        shutil.copyfile(HERE / name, SRC / name)
    shutil.copyfile(HERE / 'njuer.toml', BUILD / 'wrangler.toml')
    shutil.copytree(ROOT / 'static', BUILD / 'public' / 'static', dirs_exist_ok=True)
    data = {
        'TEMPLATES': {p.name: p.read_text(encoding='utf-8') for p in (ROOT / 'templates').glob('*.html')},
        'CATALOGUE': json.loads((ROOT / 'data' / 'landmark-photos.json').read_text(encoding='utf-8')),
        'ACHIEVEMENTS': json.loads((ROOT / 'data' / 'achievement-drafts.json').read_text(encoding='utf-8')),
        'SCHEMA': (HERE / 'cloud-schema.sql').read_text(encoding='utf-8'),
    }
    (SRC / 'bundled_data.py').write_text(''.join(f'{name} = {value!r}\n' for name,value in data.items()), encoding='utf-8')

    path = SRC / 'app.py'
    app = path.read_text(encoding='utf-8')
    app = change(app, 'import pyodbc\n', '')
    app = change(app, 'from db import insert,', 'from db import IntegrityError, insert,')
    app = change(app, '@app.errorhandler(pyodbc.IntegrityError)', '@app.errorhandler(IntegrityError)')
    app = change(app, 'from werkzeug.security import check_password_hash, generate_password_hash',
                 'from cloud_auth import check_password_hash, generate_password_hash')
    start = app.index('secret = os.getenv(')
    end = app.index('\nRULES =', start)
    app = app[:start] + '''from jinja2 import DictLoader
from bundled_data import TEMPLATES
app.jinja_loader = DictLoader(TEMPLATES)
app.config.update(MAX_CONTENT_LENGTH=50*1024*1024, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=True)
''' + app[end:]
    path.write_text(app, encoding='utf-8')

    path = SRC / 'views.py'
    views = path.read_text(encoding='utf-8')
    views = change(views, "json.loads((Path(__file__).parent / 'data/landmark-photos.json').read_text(encoding='utf-8'))", 'CATALOGUE')
    path.write_text('from bundled_data import CATALOGUE\n' + views, encoding='utf-8')

    path = SRC / 'seed.py'
    seed = path.read_text(encoding='utf-8')
    seed = change(seed, "json.loads((ROOT/'data/achievement-drafts.json').read_text(encoding='utf-8'))", 'ACHIEVEMENTS')
    start = seed.index('    schema = ', seed.index('def initialize('))
    end = seed.index('    with transaction() as conn:', start)
    seed = seed[:start] + '    from db import initialize_schema\n    initialize_schema()\n' + seed[end:]
    path.write_text('from bundled_data import ACHIEVEMENTS\n' + seed, encoding='utf-8')


def wheel(package):
    selected = next(w for w in package['wheels'] if 'wasm32' in w['url'] or 'none-any' in w['url'])
    expected = selected['hashes']['sha256']
    cache = BUILD / 'wheel-cache' / (expected + '.whl')
    if cache.exists():
        data = cache.read_bytes()
        if sha256(data).hexdigest() == expected:
            return data
    url = selected['url']
    mirrors = [url]
    if 'cdn.jsdelivr.net/' in url:
        mirrors += [url.replace('cdn.jsdelivr.net', mirror) for mirror in ('gcore.jsdelivr.net','fastly.jsdelivr.net')]
    for source in mirrors:
        result = subprocess.run(['curl','-fsSL','--connect-timeout','10','--max-time','75',source],capture_output=True)
        if not result.returncode and sha256(result.stdout).hexdigest() == expected:
            cache.write_bytes(result.stdout)
            return result.stdout
    raise RuntimeError(f"Could not download the verified wheel for {package['name']}")


def stage_dependencies():
    vendor = BUILD / 'python_modules'
    vendor.mkdir(exist_ok=True)
    (BUILD / 'wheel-cache').mkdir(exist_ok=True)
    packages = tomllib.loads((HERE / 'pylock.toml').read_text(encoding='utf-8'))['packages']
    with ThreadPoolExecutor(max_workers=6) as pool:
        for package in pool.map(wheel, packages):
            with ZipFile(BytesIO(package)) as archive:
                archive.extractall(vendor)
    (vendor / 'pyvenv.cfg').touch()


if __name__ == '__main__':
    stage_sources()
    stage_dependencies()
    print(BUILD)
