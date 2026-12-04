from io import BytesIO

from PIL import Image, ImageOps

from app import (
    abort, app, field, flash, g, lock_account, need, one, redirect,
    render_template, request, rows, send_file, transaction, url_for,
)
from photos import import_photo


AVATARS = {'a': '北大楼印章', 'b': '银杏手账', 'c': '校园邮戳'}


def avatar_file(upload):
    data, _, _ = import_photo(upload)
    with Image.open(BytesIO(data)) as photo:
        fitted = ImageOps.fit(photo, (384, 384), Image.Resampling.LANCZOS)
    output = BytesIO()
    fitted.save(output, 'JPEG', quality=86, optimize=True)
    return output.getvalue()


@app.route('/profile', methods=['GET','POST'])
@need
def profile():
    if request.method == 'POST':
        action = request.form.get('action')
        with transaction(g.user.id) as conn:
            lock_account(conn,g.user.id)
            if action == 'profile':
                conn.execute('UPDATE Account SET display_name=?,bio=? WHERE id=?',
                             field('display_name',60,True),field('bio',180),g.user.id)
                flash('个人资料已保存。')
            elif action == 'avatar':
                picked = request.form.get('avatar')
                if picked in AVATARS:
                    conn.execute('UPDATE Account SET avatar_choice=?,avatar_image=NULL WHERE id=?',
                                 picked,g.user.id)
                elif picked == 'custom':
                    upload = request.files.get('avatar_photo')
                    if upload and upload.filename:
                        conn.execute('UPDATE Account SET avatar_image=? WHERE id=?',avatar_file(upload),g.user.id)
                    elif not one(conn,'SELECT 1 FROM Account WHERE id=? AND avatar_image IS NOT NULL',g.user.id):
                        raise ValueError('请先选一张头像照片。')
                else:
                    raise ValueError('请选一个头像。')
                flash('头像已更新。')
            else:
                abort(400)
        return redirect(url_for('profile'))
    with transaction(g.user.id) as conn:
        details = one(conn,'SELECT username,bio,created_at FROM Account WHERE id=?',g.user.id)
    return render_template('profile.html',details=details,avatars=AVATARS)


@app.get('/avatar/<int:uid>')
def account_avatar(uid):
    viewer = g.user.id if g.user else None
    with transaction() as conn:
        avatar = one(conn,"""SELECT a.avatar_image FROM Account a
            WHERE a.id=? AND a.avatar_image IS NOT NULL AND (a.id=? OR EXISTS (
                SELECT 1 FROM Memory m JOIN CommunityPost p ON p.memory_id=m.id WHERE m.owner_id=a.id
            ))""",uid,viewer)
    if not avatar:
        abort(404)
    return send_file(BytesIO(avatar.avatar_image),mimetype='image/jpeg',conditional=False)


@app.get('/notifications')
@need
def notifications():
    only_unread = request.args.get('filter') == 'unread'
    page = max(1,min(request.args.get('page',1,type=int),1000))
    with transaction(g.user.id) as conn:
        entries = rows(conn,"""SELECT n.kind,n.event_id,n.title,n.description,n.decision,
               DATEADD(hour,8,n.created_at) AS happened,r.event_id AS read_id
            FROM v_account_notice n LEFT JOIN AccountNoticeRead r
                 ON r.account_id=n.owner_id AND r.kind=n.kind AND r.event_id=n.event_id
            WHERE n.owner_id=? AND (?=0 OR r.event_id IS NULL)
            ORDER BY n.created_at DESC,n.kind DESC,n.event_id DESC
            OFFSET ? ROWS FETCH NEXT 21 ROWS ONLY""",g.user.id,int(only_unread),(page-1)*20)
    return render_template('notifications.html', entries=entries[:20], page=page,
                           more=len(entries)>20, only_unread=only_unread)


@app.post('/notifications/read')
@need
def notification_read():
    action = request.form.get('action')
    entry_kind = request.form.get('kind',type=int)
    entry_id = request.form.get('event_id',type=int)
    owner = g.user.id
    with transaction(owner) as conn:
        lock_account(conn,owner)
        if action == 'all':
            conn.execute("""INSERT AccountNoticeRead(account_id,kind,event_id)
                SELECT n.owner_id,n.kind,n.event_id FROM v_account_notice n
                WHERE n.owner_id=? AND NOT EXISTS (SELECT 1 FROM AccountNoticeRead r
                    WHERE r.account_id=n.owner_id AND r.kind=n.kind AND r.event_id=n.event_id)""",owner)
            return redirect(url_for('notifications'))
        if action != 'open' or entry_kind not in (1,2) or entry_id is None:
            abort(400)
        if not one(conn,'SELECT 1 FROM v_account_notice WHERE owner_id=? AND kind=? AND event_id=?',
                   owner,entry_kind,entry_id):
            abort(404)
        conn.execute("""INSERT AccountNoticeRead(account_id,kind,event_id)
            SELECT ?,?,? WHERE NOT EXISTS (
                SELECT 1 FROM AccountNoticeRead WHERE account_id=? AND kind=? AND event_id=?
            )""",owner,entry_kind,entry_id,owner,entry_kind,entry_id)
    return redirect(url_for('badges' if entry_kind==1 else 'workshop'))
