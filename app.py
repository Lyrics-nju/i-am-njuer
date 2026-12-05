from datetime import date
from decimal import Decimal, InvalidOperation
from functools import wraps
from io import BytesIO
import json
import mimetypes
import os
from pathlib import Path
import secrets

from flask import Flask, abort, flash, g, jsonify, redirect, render_template, request, send_file, session, url_for
import pyodbc
from werkzeug.security import check_password_hash, generate_password_hash

from campus_ui import BADGES, CATEGORIES, adjacent_month, checked_month, local_next, local_today, publish
from db import insert, lock_account, one, rows, transaction
from photos import import_photo, suggest
from rules import evaluations, reconcile

mimetypes.add_type('image/webp', '.webp')
app = Flask(__name__)
secret = os.getenv('NJU_SECRET')
if not secret:
    secret_file = Path(__file__).parent / '.runtime' / 'secret'
    secret_file.parent.mkdir(exist_ok=True)
    try:
        with secret_file.open('x', encoding='ascii') as target:
            target.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    secret = secret_file.read_text(encoding='ascii')
app.config.update(SECRET_KEY=secret, MAX_CONTENT_LENGTH=50*1024*1024,
                  SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=os.getenv('NJU_SECURE_COOKIES') == '1')

RULES = {'landmark':'指定景观','scene':'指定场景','places':'不同景观','campuses':'不同校区',
         'memories':'记忆数量','combination':'地点及场景'}
KINDS = {'landmark':'新景观','achievement':'公共成就','supplement':'资料补充'}
STATUS = {'pending':'待审核','approved':'已通过','rejected':'已驳回'}


def field(key, limit, required=False):
    value = request.form.get(key, '').strip()
    if len(value.encode('utf-16-le')) > 2*limit or (required and not value):
        raise ValueError('请检查必填字段及文字长度。')
    return value


def day(key):
    value = request.form.get(key)
    try:
        return date.fromisoformat(value) if value else None
    except ValueError as exc:
        raise ValueError('请输入有效日期。') from exc


def record_coordinates(record):
    if 'latitude' not in request.form and 'longitude' not in request.form:
        return (record.latitude, record.longitude) if record else (None, None)
    raw = [request.form.get(key, '').strip() for key in ('latitude', 'longitude')]
    if not any(raw):
        return None, None
    if not all(raw) or max(map(len, raw)) > 25:
        raise ValueError('定位信息不完整，请重新定位。')
    try:
        latitude, longitude = map(Decimal, raw)
    except InvalidOperation as exc:
        raise ValueError('定位坐标无效，请重新定位。') from exc
    if not latitude.is_finite() or not longitude.is_finite() or not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError('定位坐标无效，请重新定位。')
    return latitude.quantize(Decimal('.000001')), longitude.quantize(Decimal('.000001'))


def ident(key):
    return request.form.get(key, type=int) or None


def need(view):
    @wraps(view)
    def guarded(*args, **kwargs):
        if not g.user:
            return redirect(url_for('auth', next=request.full_path.rstrip('?')))
        return view(*args, **kwargs)
    return guarded


@app.before_request
def identity():
    if request.endpoint=='static':
        return
    g.csrf = session.setdefault('csrf', secrets.token_hex(24))
    g.user = None
    g.has_unread = False
    if request.method == 'POST' and not secrets.compare_digest(request.form.get('csrf',''), g.csrf):
        abort(400)
    if session.get('uid'):
        with transaction() as conn:
            g.user = one(conn,"""SELECT id,display_name,role,avatar_choice,
                CONVERT(bit,CASE WHEN avatar_image IS NULL THEN 0 ELSE 1 END) AS has_avatar
                FROM Account WHERE id=?""",session['uid'])
            if g.user and request.method=='GET' and request.endpoint not in {
                'photo','community_photo','shared_photo','proposal_image','account_avatar'
            }:
                g.has_unread = bool(one(conn,"""SELECT TOP 1 1 FROM v_account_notice n
                    WHERE n.owner_id=? AND NOT EXISTS (SELECT 1 FROM AccountNoticeRead r
                    WHERE r.account_id=n.owner_id AND r.kind=n.kind AND r.event_id=n.event_id)""",g.user.id))
    if request.path.startswith('/admin') and (not g.user or g.user.role != 'admin'):
        abort(403)


@app.after_request
def headers(response):
    response.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
        'Referrer-Policy':'no-referrer','Content-Security-Policy':
        "default-src 'self'; img-src 'self' blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"})
    if app.config['SESSION_COOKIE_SECURE']:
        response.headers['Strict-Transport-Security'] = 'max-age=86400'
    return response


@app.errorhandler(ValueError)
def invalid(err):
    if request.endpoint=='memory_edit' and request.accept_mimetypes.best=='application/json':
        return jsonify(error=str(err)),400
    if request.endpoint in {'auth','memory_edit','albums','album','badges','workshop','photo_action','memory_action','profile'}:
        flash(str(err),'error')
        if request.endpoint in {'photo_action','memory_action'}:
            return redirect(url_for('memory',mid=request.view_args['mid']))
        target = request.path
        return redirect(target)
    return render_template('error.html',code=400,message=str(err)),400


@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(413)
def error(err):
    return render_template('error.html',code=err.code),err.code


@app.errorhandler(pyodbc.IntegrityError)
def integrity(err):
    app.logger.info('SQL integrity rejection: %s',err.args[0])
    return render_template('error.html',code=409),409


@app.context_processor
def labels():
    return dict(kinds=KINDS,statuses=STATUS,rules=RULES,nav_badges=BADGES,categories=CATEGORIES,
                journal_today=local_today())


@app.route('/auth',methods=['GET','POST'])
def auth():
    if request.method == 'POST':
        name = field('username',40,True).lower()
        password = request.form.get('password','')
        if not 8 <= len(password) <= 128:
            raise ValueError('密码长度须为 8 至 128 个字符。')
        with transaction() as conn:
            account = one(conn,'SELECT * FROM Account WHERE username=?',name)
            if request.form.get('action') == 'register':
                if account:
                    raise ValueError('该用户名已使用。')
                uid = insert(conn,'INSERT Account(username,display_name,password_hash) OUTPUT inserted.id VALUES(?,?,?)',
                             name,field('display_name',60) or name,generate_password_hash(password))
            elif account and check_password_hash(account.password_hash,password):
                uid = account.id
            else:
                raise ValueError('用户名或密码有误。')
        session.clear()
        session['uid'] = uid
        return redirect(local_next(request.form.get('next')) or url_for('landing'))
    return render_template('auth.html',next_url=local_next(request.args.get('next')))


@app.post('/logout')
def logout():
    session.clear()
    return redirect(url_for('landing'))


def owned(conn, mid):
    row = one(conn,'SELECT * FROM v_my_memory WHERE id=?',mid)
    if not row:
        abort(404)
    return row


def places(conn):
    return rows(conn,'SELECT * FROM v_public_landmark ORDER BY campus,name')


def apply_photo_hint(candidate,hint,place_ids):
    if hint == []:
        candidate['vision_checked'] = True
    elif isinstance(hint,list) and len(hint)==2 and all(isinstance(part,str) for part in hint):
        lid = place_ids.get(tuple(hint))
        if lid:
            candidate['vision_checked'] = True
            candidate['places'] = list(dict.fromkeys([lid,*candidate.get('places',[])]))[:3]


def scenes(conn):
    return rows(conn,'SELECT id,name FROM Tag WHERE is_scene=1 ORDER BY name')


def tagged(conn,mid):
    return rows(conn,'SELECT t.name FROM MemoryTag mt JOIN Tag t ON t.id=mt.tag_id WHERE mt.memory_id=? ORDER BY t.name',mid)


@app.get('/memories')
@need
def home():
    owner = g.user.id
    terms, args = ['m.owner_id=?'], [owner]
    filters = {key:value for key,value in request.args.items() if value}
    today = local_today()
    selected = checked_month(filters.get('period',''))
    archive = bool(filters.get('favorite'))
    if selected is None and (not filters or set(filters) <= {'page'}):
        selected = today.replace(day=1)
    if selected is not None and not archive:
        terms.extend(['YEAR(happened)=?', 'MONTH(happened)=?'])
        args.extend([selected.year,selected.month])
    if filters.get('anniversary') and not archive:
        terms.extend(['MONTH(happened)=?', 'DAY(happened)=?'])
        args.extend([today.month,today.day])
    q = request.args.get('q','').strip()[:100]
    if q:
        terms.append('(CHARINDEX(?,title)>0 OR CHARINDEX(?,body)>0 OR CHARINDEX(?,location)>0)')
        args.extend([q]*3)
    for key, expr in [('year','YEAR(happened)'),('month','MONTH(happened)'),('season','(MONTH(happened)%12)/3')]:
        value = request.args.get(key,type=int)
        if value is not None:
            terms.append(expr+'=?')
            args.append(value)
    if filters.get('term') in ('spring','fall'):
        terms.append('MONTH(happened) BETWEEN ? AND ?')
        args.extend((2,8) if filters['term']=='spring' else (9,12))
    if filters.get('undated'):
        terms.append('happened IS NULL')
    if filters.get('favorite'):
        terms.append('favorite=1')
    if filters.get('place'):
        terms.append('EXISTS(SELECT 1 FROM Photo WHERE memory_id=m.id AND confirmed=1 AND landmark_id=?)')
        args.append(request.args.get('place',type=int))
    if filters.get('tag'):
        terms.append('EXISTS(SELECT 1 FROM MemoryTag mt JOIN Tag t ON t.id=mt.tag_id WHERE mt.memory_id=m.id AND t.name=?)')
        args.append(filters['tag'][:40])
    page = max(1,min(request.args.get('page',1,type=int),100000))
    filters.pop('page',None)
    new_id = session.pop('new_memory',None)
    pending_photos = []
    with transaction(owner) as conn:
        records = rows(conn,"""SELECT m.*,p.cover FROM Memory m
            OUTER APPLY(SELECT TOP 1 id cover FROM Photo WHERE memory_id=m.id ORDER BY is_cover DESC,id) p WHERE """ + ' AND '.join(terms) +
            ' ORDER BY happened DESC,m.id DESC OFFSET ? ROWS FETCH NEXT 25 ROWS ONLY',*args,(page-1)*24)
        has_memories = bool(one(conn,'SELECT TOP 1 id FROM v_my_memory'))
        pinned = None
        if not archive and not (set(filters) - {'period','all'}):
            pinned = one(conn,"""SELECT m.*,p.cover FROM v_my_memory m JOIN MemoryPin mp ON mp.memory_id=m.id
                OUTER APPLY(SELECT TOP 1 id cover FROM Photo WHERE memory_id=m.id ORDER BY is_cover DESC,id) p
                WHERE mp.owner_id=?""",owner)
        catalogue = places(conn)
        tags = rows(conn,'SELECT DISTINCT t.name FROM Tag t JOIN MemoryTag mt ON t.id=mt.tag_id JOIN v_my_memory m ON m.id=mt.memory_id ORDER BY t.name')
        if new_id:
            pending_photos = [p.id for p in rows(conn,"""SELECT p.id,p.candidate FROM Photo p
                JOIN v_my_memory m ON m.id=p.memory_id WHERE m.id=? AND p.landmark_id IS NULL AND p.confirmed=0""",new_id)
                if not json.loads(p.candidate or '{}').get('vision_checked')]
    visible = [entry for entry in records[:24] if not pinned or entry.id != pinned.id]
    return render_template('home.html',records=visible,page=page,more=len(records)>24,filters=filters,
                           has_memories=has_memories,places=catalogue,tags=tags,pinned=pinned,
                           selected=selected,archive=archive,new_id=new_id,pending_photos=pending_photos,
                           previous=adjacent_month(selected,-1) if selected else None,
                           following=adjacent_month(selected,1) if selected else None)


@app.route('/memory/new',methods=['GET','POST'])
@app.route('/memory/<int:mid>/edit',methods=['GET','POST'])
@need
def memory_edit(mid=None):
    owner = g.user.id
    with transaction(owner) as conn:
        if request.method=='POST':
            lock_account(conn,owner)
        record = owned(conn,mid) if mid else None
        initial = one(conn,'SELECT id,name FROM Landmark WHERE id=?',request.args.get('place',type=int))
        if request.method=='GET':
            return render_template('memory_edit.html',record=record,initial=initial,places=places(conn),today=local_today(),
                                   tags=', '.join(row.name for row in tagged(conn,mid)) if mid else '')
        uploads = [f for f in request.files.getlist('photos') if f.filename]
        hint_text = request.form.get('landmark_hints','')
        try:
            hints = json.loads(hint_text) if len(hint_text)<=1500 and hint_text else None
        except ValueError:
            hints = None
        if not isinstance(hints,list) or len(hints)!=len(uploads):
            hints = [None]*len(uploads)
        hint_places = {(p.campus,p.name):p.id for p in places(conn)} if any(hints) else {}
        existing = {r.digest for r in rows(conn,'SELECT digest FROM Photo WHERE memory_id=?',mid)} if mid else set()
        if len(uploads)+len(existing)>6:
            raise ValueError('每条记忆最多保存 6 张照片。')
        title, body = field('title',100), field('body',4000)
        if not (title or body or uploads or existing):
            raise ValueError('写点文字或添加照片后再保存。')
        happened = day('happened')
        selected_place = one(conn,'SELECT name FROM Landmark WHERE id=?',ident('place'))
        location = field('location',120) or (selected_place.name if selected_place else '')
        latitude, longitude = record_coordinates(record)
        values = (title,body,happened,field('mood',24),location,latitude,longitude)
        creating = mid is None
        if mid:
            conn.execute('DELETE FROM CommunityPost WHERE memory_id=?',mid)
            conn.execute('UPDATE Memory SET title=?,body=?,happened=?,mood=?,location=?,latitude=?,longitude=?,share_token=NULL WHERE id=?',*values,mid)
        else:
            mid = insert(conn,'INSERT Memory(owner_id,title,body,happened,mood,location,latitude,longitude) OUTPUT inserted.id VALUES(?,?,?,?,?,?,?,?)',owner,*values)
        conn.execute('DELETE FROM MemoryTag WHERE memory_id=?',mid)
        tags = {t.strip() for t in field('tags',500).replace('，',',').split(',') if t.strip()}
        if len(tags)>12 or any(len(t.encode('utf-16-le'))>80 for t in tags):
            raise ValueError('最多 12 个标签，每个最多 40 个字符。')
        for tag in sorted(tags,key=str.casefold):
            row = one(conn,'SELECT id FROM Tag WITH(UPDLOCK,HOLDLOCK) WHERE name=?',tag)
            tid = row.id if row else insert(conn,'INSERT Tag(name) OUTPUT inserted.id VALUES(?)',tag)
            if not one(conn,'SELECT 1 FROM MemoryTag WHERE memory_id=? AND tag_id=?',mid,tid):
                conn.execute('INSERT MemoryTag VALUES(?,?)',mid,tid)
        cover_index = request.form.get('cover_index',type=int)
        for index, upload in enumerate(uploads):
            data,digest,taken = import_photo(upload)
            if digest not in existing:
                try:
                    candidate = json.loads(suggest(conn,data))
                except (OSError, ValueError):
                    app.logger.warning('Photo suggestions could not be generated',exc_info=True)
                    candidate = {}
                apply_photo_hint(candidate,hints[index],hint_places)
                if index == cover_index:
                    conn.execute('UPDATE Photo SET is_cover=0 WHERE memory_id=? AND is_cover=1',mid)
                conn.execute("INSERT Photo(memory_id,data,mime,digest,taken,candidate,is_cover) VALUES(?,?,'image/jpeg',?,?,?,?)",
                             mid,data,digest,taken,json.dumps(candidate,ensure_ascii=False),index == cover_index)
                existing.add(digest)
        reconcile(conn,owner)
    if creating and request.form.get('return_to_wall'):
        session['new_memory'] = mid
        destination = url_for('home',period=happened.strftime('%Y-%m') if happened else None,
                              undated='1' if not happened else None)
        if request.accept_mimetypes.best=='application/json':
            return jsonify(destination=destination),201
        return redirect(destination)
    flash('记忆已保存。')
    return redirect(url_for('memory',mid=mid))


@app.get('/memory/<int:mid>')
@need
def memory(mid):
    with transaction(g.user.id) as conn:
        record = owned(conn,mid)
        photos = rows(conn,'SELECT id,taken,landmark_id,confirmed,candidate,is_cover FROM Photo WHERE memory_id=? ORDER BY is_cover DESC,id',mid)
        catalogue = places(conn)
        place_ids = {item.id for item in catalogue}
        suggested_places, scene_hints, pending_vision, selected = {}, {}, set(), {}
        for p in photos:
            raw = json.loads(p.candidate or '{}')
            if not p.confirmed and not p.landmark_id:
                suggested = next((i for i in raw.get('places',[]) if i in place_ids),None)
                if suggested:
                    suggested_places[p.id] = suggested
                if not raw.get('vision_checked'):
                    pending_vision.add(p.id)
            scene_hints[p.id] = raw.get('scenes',[])
            selected[p.id] = {r.tag_id for r in rows(conn,'SELECT tag_id FROM PhotoTag WHERE photo_id=?',p.id)}
        return render_template('memory.html',record=record,photos=photos,places=catalogue,scenes=scenes(conn),selected=selected,
            suggested_places=suggested_places,scene_hints=scene_hints,pending_vision=pending_vision,tags=tagged(conn,mid),
            pinned=one(conn,'SELECT 1 FROM MemoryPin WHERE memory_id=? AND owner_id=?',mid,g.user.id),
            public_post=one(conn,'SELECT category FROM CommunityPost WHERE memory_id=?',mid),
            related=rows(conn,"""SELECT DISTINCT l.id,l.name FROM Photo p JOIN Landmark l ON l.id=p.landmark_id
                            WHERE p.memory_id=? AND p.confirmed=1""",mid),
            achievements=rows(conn,"""SELECT r.name FROM Evidence e JOIN Unlock u ON u.id=e.unlock_id
                 JOIN RuleVersion r ON r.id=u.rule_id WHERE e.memory_id=? AND u.owner_id=? AND u.eligible=1""",mid,g.user.id),
            token=one(conn,'SELECT share_token FROM Memory WHERE id=?',mid)[0],
            albums=rows(conn,'SELECT a.id,a.name,am.position FROM Album a LEFT JOIN AlbumMemory am ON am.album_id=a.id AND am.memory_id=? WHERE owner_id=?',mid,g.user.id))


@app.post('/memory/<int:mid>/<action>')
@need
def memory_action(mid,action):
    owner = g.user.id
    with transaction(owner) as conn:
        lock_account(conn,owner)
        record = owned(conn,mid)
        if action=='favorite':
            conn.execute('UPDATE Memory SET favorite=? WHERE id=?',not record.favorite,mid)
        elif action=='pin':
            pinned = one(conn,'SELECT memory_id FROM MemoryPin WHERE owner_id=?',owner)
            conn.execute('DELETE FROM MemoryPin WHERE owner_id=?',owner)
            if not pinned or pinned.memory_id!=mid:
                conn.execute('INSERT MemoryPin(owner_id,memory_id) VALUES(?,?)',owner,mid)
        elif action=='publish':
            flash(publish(conn,mid))
        elif action=='share':
            token = one(conn,'SELECT share_token FROM Memory WHERE id=?',mid)[0]
            conn.execute('UPDATE Memory SET share_token=? WHERE id=?',None if token else secrets.token_hex(16),mid)
        elif action=='delete':
            conn.execute('UPDATE Album SET cover_id=NULL WHERE cover_id=?',mid)
            conn.execute('UPDATE PersonalBadge SET memory_id=NULL WHERE memory_id=?',mid)
            conn.execute('DELETE FROM Memory WHERE id=?',mid)
            reconcile(conn,owner)
            flash('记忆已删除。')
            return redirect(url_for('home'))
        elif action=='albums':
            chosen = set(request.form.getlist('album',type=int))
            for a in rows(conn,'SELECT id FROM Album WHERE owner_id=?',owner):
                existing = one(conn,'SELECT 1 FROM AlbumMemory WHERE album_id=? AND memory_id=?',a.id,mid)
                if a.id in chosen and not existing:
                    conn.execute('INSERT AlbumMemory SELECT ?,?,COALESCE(MAX(position),0)+1 FROM AlbumMemory WHERE album_id=?',a.id,mid,a.id)
                if existing and a.id not in chosen:
                    conn.execute('UPDATE Album SET cover_id=NULL WHERE id=? AND cover_id=?',a.id,mid)
                    conn.execute('DELETE FROM AlbumMemory WHERE album_id=? AND memory_id=?',a.id,mid)
            flash('已更新相册收录。')
        else:
            abort(404)
    if action=='favorite':
        target = local_next(request.form.get('return_path'))
        if target and target.split('?',1)[0]==url_for('home'):
            return redirect(target)
    return redirect(url_for('memory',mid=mid))


@app.post('/memory/<int:mid>/photo/<int:pid>/<action>')
@need
def photo_action(mid,pid,action):
    owner = g.user.id
    with transaction(owner) as conn:
        lock_account(conn,owner)
        record = owned(conn,mid)
        selected_photo = one(conn,'SELECT candidate,confirmed,landmark_id FROM Photo WHERE id=? AND memory_id=?',pid,mid)
        if not selected_photo:
            abort(404)
        if action=='suggest':
            candidate = json.loads(selected_photo.candidate or '{}')
            if not (selected_photo.confirmed or selected_photo.landmark_id or candidate.get('vision_checked')):
                raw_hint = request.form.get('hint','')
                try:
                    hint = json.loads(raw_hint) if len(raw_hint)<=250 else None
                except ValueError:
                    hint = None
                apply_photo_hint(candidate,hint,{(p.campus,p.name):p.id for p in places(conn)} if hint else {})
                if candidate.get('vision_checked'):
                    conn.execute('UPDATE Photo SET candidate=? WHERE id=?',json.dumps(candidate,ensure_ascii=False),pid)
            return '',204
        if action=='delete':
            if not (record.title or record.body) and one(conn,'SELECT COUNT(*) FROM Photo WHERE memory_id=?',mid)[0]==1:
                raise ValueError('请先添加文字，或删除整条记忆。')
            conn.execute('DELETE FROM CommunityPost WHERE memory_id=?',mid)
            conn.execute('DELETE FROM Photo WHERE id=?',pid)
            conn.execute('UPDATE Memory SET share_token=NULL WHERE id=?',mid)
        elif action=='cover':
            conn.execute('UPDATE Photo SET is_cover=0 WHERE memory_id=? AND is_cover=1',mid)
            conn.execute('UPDATE Photo SET is_cover=1 WHERE id=?',pid)
        elif action=='annotate':
            checkin = ident('checkin_landmark')
            lid = checkin or ident('landmark')
            landmark = one(conn,'SELECT name FROM Landmark WHERE id=?',lid) if lid else None
            if lid and not landmark:
                abort(400)
            confirmed = bool(checkin) or request.form.get('confirmed')=='yes'
            candidate = json.loads(selected_photo.candidate or '{}')
            candidate.pop('places',None)
            candidate['vision_checked'] = True
            conn.execute('UPDATE Photo SET landmark_id=?,taken=?,confirmed=?,candidate=? WHERE id=?',
                         lid,day('taken'),confirmed,json.dumps(candidate,ensure_ascii=False),pid)
            conn.execute('DELETE FROM PhotoTag WHERE photo_id=?',pid)
            for tag in set(request.form.getlist('scene',type=int)):
                conn.execute('INSERT PhotoTag SELECT ?,id FROM Tag WHERE id=? AND is_scene=1',pid,tag)
        else:
            abort(404)
        unlocked = reconcile(conn,owner)
    if action=='annotate':
        message = f'已在{landmark.name}打卡。' if confirmed and landmark else '照片标注已保存。'
        if unlocked:
            message += ' 解锁成就「' + '」「'.join(unlocked) + '」。'
        flash(message)
    return redirect(url_for('memory',mid=mid))


@app.get('/photo/<int:pid>')
@need
def photo(pid):
    with transaction() as conn:
        row = one(conn,'SELECT p.data FROM Photo p JOIN Memory m ON m.id=p.memory_id WHERE p.id=? AND m.owner_id=?',pid,g.user.id)
    if not row:
        abort(404)
    return send_file(BytesIO(row.data),mimetype='image/jpeg')


@app.get('/shared/<token>')
def shared(token):
    if len(token)!=32:
        abort(404)
    with transaction() as conn:
        record = one(conn,'SELECT id,title,body,happened FROM Memory WHERE share_token=?',token)
        if not record:
            abort(404)
        return render_template('shared.html',record=record,photos=rows(conn,'SELECT id FROM Photo WHERE memory_id=?',record.id),token=token)


@app.get('/shared/<token>/photo/<int:pid>')
def shared_photo(token,pid):
    if len(token)!=32:
        abort(404)
    with transaction() as conn:
        row = one(conn,'SELECT p.data FROM Photo p JOIN Memory m ON m.id=p.memory_id WHERE p.id=? AND m.share_token=?',pid,token)
    if not row:
        abort(404)
    return send_file(BytesIO(row.data),mimetype='image/jpeg')
