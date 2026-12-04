import account_ui  # Register profile and notification routes.
from views import (app, abort, day, field, flash, g, ident, json, need, one, places, redirect,
                   render_template, request, rows, scenes, transaction, insert, url_for,
                   import_photo, BytesIO, send_file, RULES)


def rule_form(conn):
    kind = request.form.get('rule')
    threshold = ident('threshold')
    start,end = day('start'),day('end')
    if kind not in RULES or not threshold or not 1<=threshold<=1000 or (start and end and start>end):
        raise ValueError('请检查规则模板、目标数量与日期范围。')
    lid = ident('landmark') if kind in ('landmark','combination') else None
    tid = ident('tag') if kind in ('scene','combination') else None
    if kind in ('landmark','combination') and not one(conn,'SELECT id FROM Landmark WHERE id=?',lid):
        raise ValueError('请选择已收录景观。')
    if kind in ('scene','combination') and not one(conn,'SELECT id FROM Tag WHERE id=? AND is_scene=1',tid):
        raise ValueError('请选择场景标签。')
    return dict(rule=kind,threshold=threshold,landmark=lid,tag=tid,start=str(start) if start else None,
                end=str(end) if end else None,icon=field('icon',12) or '✦',
                description=field('description',400,True),hidden=request.form.get('hidden')=='yes')


def publish_rule(conn,aid,version,title,p):
    conn.execute("""INSERT RuleVersion(achievement_id,version,name,description,icon,hidden,kind,threshold,landmark_id,tag_id,start_date,end_date)
         VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",aid,version,title,p['description'],p['icon'],p['hidden'],p['rule'],
         p['threshold'],p['landmark'],p['tag'],p['start'],p['end'])


@app.route('/workshop',methods=['GET','POST'])
@need
def workshop():
    owner = g.user.id
    with transaction(owner) as conn:
        if request.method=='POST':
            kind = request.form.get('kind')
            if kind not in ('landmark','achievement','supplement'):
                abort(400)
            title = field('title',80,True)
            allow_public = request.form.get('public')=='yes'
            allow_reference = request.form.get('reference')=='yes'
            blob = None
            if kind=='achievement':
                payload = rule_form(conn)
                allow_public = allow_reference = False
            else:
                payload = dict(description=field('description',1200,True),season=field('season',40))
                if kind=='landmark':
                    cid = ident('campus')
                    if not one(conn,'SELECT id FROM Campus WHERE id=?',cid):
                        raise ValueError('请选择校区。')
                    payload.update(campus=cid,location=field('location',160,True),category=field('category',30) or '建筑')
                else:
                    lid = ident('landmark')
                    if not one(conn,'SELECT id FROM Landmark WHERE id=?',lid):
                        raise ValueError('请选择要补充的景观。')
                    payload['landmark']=lid
                upload = request.files.get('photo')
                if upload and upload.filename:
                    if not (allow_public or allow_reference):
                        raise ValueError('请为这张照片选择至少一种用途，或移除照片。')
                    blob,_,_ = import_photo(upload)
                if kind=='supplement' and not allow_public and not blob:
                    raise ValueError('请选择公开展示，或上传授权参考照片。')
            retry = ident('retry')
            if retry:
                if not one(conn,"SELECT id FROM Proposal WHERE id=? AND owner_id=? AND status='rejected'",retry,owner):
                    abort(404)
                payload['resubmitted_from']=retry
            conn.execute('INSERT Proposal(owner_id,kind,title,payload,image,allow_public,allow_reference) VALUES(?,?,?,?,?,?,?)',
                         owner,kind,title,json.dumps(payload,ensure_ascii=False),blob,allow_public,allow_reference)
            flash('投稿已提交。')
            return redirect(url_for('workshop'))
        items = rows(conn,"""SELECT p.id,p.kind,p.title,p.payload,p.status,p.allow_public,p.allow_reference,r.reason,
            (SELECT COUNT(*) FROM Unlock u WHERE u.achievement_id=p.achievement_id AND eligible=1) unlocks
            FROM Proposal p LEFT JOIN Review r ON r.proposal_id=p.id WHERE p.owner_id=? ORDER BY p.id DESC""",owner)
        retry = next((p for p in items if p.id==request.args.get('retry',type=int) and p.status=='rejected'),None)
        return render_template('workshop.html',items=items,retry=retry,data=json.loads(retry.payload) if retry else {},
            choices=places(conn),campuses=rows(conn,'SELECT * FROM Campus ORDER BY name'),scenes=scenes(conn),
            chosen=request.args.get('place',type=int))


@app.post('/proposal/<int:pid>/revoke')
@need
def revoke(pid):
    column = {'public':'allow_public','reference':'allow_reference'}.get(request.form.get('mode'))
    if not column:
        abort(400)
    with transaction() as conn:
        conn.execute('UPDATE Proposal SET '+column+'=0 WHERE id=? AND owner_id=?',pid,g.user.id)
    flash('授权已撤回。')
    return redirect(url_for('workshop'))


@app.get('/proposal/<int:pid>/image')
def proposal_image(pid):
    with transaction() as conn:
        p = one(conn,'SELECT image,status,allow_public,owner_id FROM Proposal WHERE id=? AND image IS NOT NULL',pid)
    if not p or not ((p.status=='approved' and p.allow_public) or
        (g.user and (g.user.id==p.owner_id or (g.user.role=='admin' and p.status=='pending')))):
        abort(404)
    return send_file(BytesIO(p.image),mimetype='image/jpeg')


@app.get('/admin')
def admin():
    with transaction(g.user.id) as conn:
        pending = rows(conn,"""SELECT p.id,p.title,p.kind,p.payload,p.allow_public,p.allow_reference,
            CASE WHEN p.image IS NULL THEN 0 ELSE 1 END has_image,a.display_name
            FROM v_review_queue q JOIN Proposal p ON p.id=q.id JOIN Account a ON a.id=p.owner_id ORDER BY q.created_at""")
        history = rows(conn,"""SELECT TOP 30 p.title,r.decision,r.reason,r.reviewed_at,a.display_name FROM Review r
            JOIN Proposal p ON p.id=r.proposal_id JOIN Account a ON a.id=r.reviewer_id ORDER BY r.id DESC""")
        accounts = rows(conn,'SELECT id,username,display_name,role FROM Account ORDER BY id')
        badges = rows(conn,"""SELECT r.*,a.code FROM RuleVersion r JOIN Achievement a ON a.id=r.achievement_id
            WHERE r.version=(SELECT MAX(version) FROM RuleVersion WHERE achievement_id=a.id) ORDER BY a.id""")
        return render_template('admin.html',items=[(p,json.loads(p.payload)) for p in pending],history=history,
            accounts=accounts,choices=places(conn),scenes=scenes(conn),badges=badges)


@app.post('/admin/review/<int:pid>')
def review(pid):
    choice = request.form.get('decision')
    if choice not in ('approved','rejected'):
        abort(400)
    reason = field('reason',400,choice=='rejected')
    with transaction() as conn:
        p = one(conn,'SELECT * FROM Proposal WITH(UPDLOCK,HOLDLOCK) WHERE id=?',pid)
        if not p or p.status!='pending':
            abort(404)
        payload = json.loads(p.payload)
        lid = aid = None
        if choice=='approved':
            if p.kind=='landmark':
                if one(conn,'SELECT id FROM Landmark WITH(UPDLOCK,HOLDLOCK) WHERE campus_id=? AND name=?',payload['campus'],p.title):
                    flash('同校区存在同名景观，请驳回并说明原因。','error')
                    return redirect(url_for('admin'))
                lid = insert(conn,'INSERT Landmark(campus_id,name,category,location,description,season,contributor_id) OUTPUT inserted.id VALUES(?,?,?,?,?,?,?)',
                    payload['campus'],p.title,payload['category'],payload['location'],payload['description'],payload['season'],p.owner_id)
            elif p.kind=='supplement':
                lid = payload['landmark']
            else:
                aid = insert(conn,'INSERT Achievement(code,author_id) OUTPUT inserted.id VALUES(?,?)','proposal-'+str(pid),p.owner_id)
                publish_rule(conn,aid,1,p.title,payload)
        conn.execute('UPDATE Proposal SET status=?,landmark_id=?,achievement_id=? WHERE id=?',choice,lid,aid,pid)
        conn.execute('INSERT Review(proposal_id,reviewer_id,decision,reason) VALUES(?,?,?,?)',pid,g.user.id,choice,reason)
    return redirect(url_for('admin'))


@app.post('/admin/account/<int:uid>')
def role(uid):
    value = request.form.get('role')
    if value not in ('member','admin') or uid==g.user.id:
        abort(400)
    with transaction() as conn:
        conn.execute('UPDATE Account SET role=? WHERE id=?',value,uid)
    return redirect(url_for('admin'))


@app.post('/admin/catalog')
def admin_catalog():
    name = field('name',40,True)
    with transaction() as conn:
        if request.form.get('kind')=='campus':
            conn.execute('INSERT Campus(name) VALUES(?)',name)
        elif one(conn,'SELECT id FROM Tag WITH(UPDLOCK,HOLDLOCK) WHERE name=?',name):
            conn.execute('UPDATE Tag SET is_scene=1 WHERE name=?',name)
        else:
            conn.execute('INSERT Tag(name,is_scene) VALUES(?,1)',name)
    return redirect(url_for('admin'))


@app.post('/admin/place/<int:lid>')
def landmark_edit(lid):
    with transaction() as conn:
        conn.execute('UPDATE Landmark SET name=?,category=?,description=?,location=?,season=? WHERE id=?',
            field('title',80,True),field('category',30,True),field('description',1800,True),field('location',160),field('season',40),lid)
    return redirect(url_for('landmark',lid=lid))


@app.post('/admin/rule/<int:aid>')
def admin_rules(aid):
    action = request.form.get('action')
    with transaction() as conn:
        if not one(conn,'SELECT id FROM Achievement WITH(UPDLOCK,HOLDLOCK) WHERE id=?',aid):
            abort(404)
        old = one(conn,'SELECT TOP 1 * FROM RuleVersion WHERE achievement_id=? ORDER BY version DESC',aid)
        conn.execute('UPDATE RuleVersion SET active=0 WHERE achievement_id=? AND active=1',aid)
        if action=='version':
            publish_rule(conn,aid,old.version+1,field('title',80,True),rule_form(conn))
        elif action=='rename':
            conn.execute("""INSERT RuleVersion(achievement_id,version,name,description,icon,hidden,kind,threshold,landmark_id,tag_id,start_date,end_date)
                SELECT achievement_id,version+1,?,?,?,hidden,kind,threshold,landmark_id,tag_id,start_date,end_date FROM RuleVersion WHERE id=?""",
                field('title',80,True),field('description',400,True),field('icon',12) or '✦',old.id)
        elif action!='disable':
            abort(400)
    return redirect(url_for('admin'))
