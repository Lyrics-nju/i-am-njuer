from pathlib import Path

from app import (app, abort, date, day, field, flash, g, ident, json, lock_account, need,
                 one, owned, places, redirect, render_template, request, rows, scenes,
                 transaction, insert, url_for, import_photo, reconcile, evaluations, BytesIO, send_file, RULES)


CATALOGUE_PHOTOS = {}
for entry in json.loads((Path(__file__).parent / 'data/landmark-photos.json').read_text(encoding='utf-8')):
    CATALOGUE_PHOTOS.setdefault((entry['campus'], entry['name']), []).append(entry)


@app.template_global()
def atlas_photo_url(picture):
    return url_for('static', filename='art/campus/' + picture['thumbnail'])


@app.route('/albums',methods=['GET','POST'])
@need
def albums():
    owner = g.user.id
    with transaction(owner) as conn:
        if request.method=='POST':
            lock_account(conn,owner)
            kind = request.form.get('kind')
            if kind not in ('theme','year','graduate'):
                abort(400)
            aid = insert(conn,'INSERT Album(owner_id,name,kind) OUTPUT inserted.id VALUES(?,?,?)',owner,field('name',100,True),kind)
            if kind=='year':
                year = ident('year')
                if not year or not 1900<=year<=9999:
                    raise ValueError('请填写有效的回顾年份。')
                conn.execute('INSERT AlbumMemory SELECT ?,id,ROW_NUMBER() OVER(ORDER BY happened,id) FROM v_my_memory WHERE YEAR(happened)=?',aid,year)
            return redirect(url_for('album',aid=aid))
        items = rows(conn,"""SELECT a.*,p.cover,(SELECT COUNT(*) FROM AlbumMemory WHERE album_id=a.id) total
            FROM Album a OUTER APPLY(SELECT MIN(id) cover FROM Photo WHERE memory_id=a.cover_id) p
            WHERE owner_id=? ORDER BY a.id DESC""",owner)
    return render_template('albums.html',items=items,year=date.today().year)


@app.route('/albums/<int:aid>',methods=['GET','POST'])
@need
def album(aid):
    owner = g.user.id
    with transaction(owner) as conn:
        if request.method=='POST':
            lock_account(conn,owner)
        item = one(conn,'SELECT * FROM Album WHERE id=? AND owner_id=?',aid,owner)
        if not item:
            abort(404)
        if request.method=='POST':
            if request.form.get('action')=='delete':
                conn.execute('DELETE FROM Album WHERE id=?',aid)
                return redirect(url_for('albums'))
            selected = list(dict.fromkeys(request.form.getlist('memory',type=int)))
            cover = ident('cover')
            for mid in selected:
                owned(conn,mid)
            if cover and cover not in selected:
                raise ValueError('封面必须来自已选记忆。')
            selected.sort(key=lambda mid:(request.form.get('pos-'+str(mid),999999,type=int),mid))
            conn.execute('UPDATE Album SET name=?,cover_id=? WHERE id=?',field('name',100,True),cover,aid)
            conn.execute('DELETE FROM AlbumMemory WHERE album_id=?',aid)
            for index,mid in enumerate(selected,1):
                conn.execute('INSERT AlbumMemory VALUES(?,?,?)',aid,mid,index)
            flash('纪念册已更新。')
            return redirect(url_for('album',aid=aid))
        items = rows(conn,"""SELECT m.*,a.position,p.cover FROM v_my_memory m
            LEFT JOIN AlbumMemory a ON a.memory_id=m.id AND a.album_id=?
            OUTER APPLY(SELECT MIN(id) cover FROM Photo WHERE memory_id=m.id) p
            ORDER BY CASE WHEN a.position IS NULL THEN 1 ELSE 0 END,a.position,m.happened DESC,m.id DESC""",aid)
    return render_template('album.html',item=item,records=items)


@app.get('/explore')
def explore():
    owner = g.user.id if g.user else None
    with transaction() as conn:
        items = rows(conn,"""SELECT l.*,
            (SELECT COUNT(*) FROM LandmarkFavorite WHERE landmark_id=l.id) saves,
            (SELECT COUNT(*) FROM LandmarkFavorite WHERE landmark_id=l.id AND owner_id=?) saved,
            (SELECT COUNT(DISTINCT p.memory_id) FROM Photo p JOIN Memory m ON m.id=p.memory_id WHERE p.landmark_id=l.id AND p.confirmed=1 AND m.owner_id=?) visited,
            (SELECT MIN(id) FROM Proposal WHERE landmark_id=l.id AND status='approved' AND allow_public=1 AND image IS NOT NULL) cover
            FROM v_public_landmark l ORDER BY saves DESC,l.name""",owner,owner)
        labels = scenes(conn)
    f = dict(request.args)
    found = [i for i in items if
             (not f.get('campus') or i.campus==f['campus']) and
             (not f.get('category') or i.category==f['category']) and
             (not f.get('season') or (f['season'] in i.season or '四季' in i.season)) and
             (not f.get('q') or f['q'].lower() in (i.name+i.description+i.location).lower()) and
             (not f.get('visited') or bool(i.visited)==(f['visited']=='yes')) and
             (not f.get('saved') or i.saved)]
    cover_order = {name: order for order, name in enumerate((
        '北大楼', '杜厦图书馆', '苏州校园风光', '香雪海', '左涤江天文台', '尚园樱花'
    ))}
    def photo_order(item):
        pictures = CATALOGUE_PHOTOS.get((item.campus,item.name), [])
        return (not (pictures or item.cover),
                not (pictures and pictures[0].get('url')),
                -item.saves, cover_order.get(item.name,len(cover_order)))
    found.sort(key=photo_order)
    featured_key = {'鼓楼': ('鼓楼','北大楼'), '浦口': ('浦口','南大之星'),
                    '苏州': ('苏州','苏州校园风光')}.get(f.get('campus'), ('仙林','杜厦图书馆'))
    featured = next((item for item in found if (item.campus,item.name) == featured_key), None)
    featured_pictures = CATALOGUE_PHOTOS.get(featured_key, [])
    featured_photo = next((picture for picture in featured_pictures if picture.get('feature')),
                          next(iter(featured_pictures), None)) if featured else None
    campus_order = {'鼓楼': 0, '仙林': 1, '浦口': 2, '苏州': 3}
    campuses = sorted({i.campus for i in items}, key=lambda name: (campus_order.get(name, len(campus_order)), name))
    return render_template('explore.html',items=found,filters=f,photos=CATALOGUE_PHOTOS,
                           featured=featured,featured_photo=featured_photo,campuses=campuses,
                           categories=sorted({i.category for i in items}),scenes=labels)


@app.get('/explore/<int:lid>')
def landmark(lid):
    owner = g.user.id if g.user else None
    with transaction() as conn:
        item = one(conn,'SELECT * FROM v_public_landmark WHERE id=?',lid)
        if not item:
            abort(404)
        saved = one(conn,'SELECT 1 FROM LandmarkFavorite WHERE owner_id=? AND landmark_id=?',owner,lid)
        visited = one(conn,'SELECT COUNT(DISTINCT p.memory_id) FROM Photo p JOIN Memory m ON m.id=p.memory_id WHERE p.landmark_id=? AND p.confirmed=1 AND m.owner_id=?',lid,owner)[0]
        media = rows(conn,"""SELECT p.id,p.title,p.payload,a.display_name,CASE WHEN image IS NULL THEN 0 ELSE 1 END has_image
            FROM Proposal p JOIN Account a ON a.id=p.owner_id WHERE p.landmark_id=? AND p.status='approved' AND p.allow_public=1 ORDER BY p.id""",lid)
        related = rows(conn,'SELECT name,description,icon FROM RuleVersion WHERE landmark_id=? AND active=1 AND hidden=0',lid)
    return render_template('landmark.html',item=item,saved=saved,visited=visited,media=[(r,json.loads(r.payload)) for r in media],related=related,
                           photos=CATALOGUE_PHOTOS.get((item.campus,item.name),[]))


@app.post('/explore/<int:lid>/save')
@need
def landmark_save(lid):
    owner = g.user.id
    with transaction() as conn:
        lock_account(conn,owner)
        if not one(conn,'SELECT id FROM Landmark WHERE id=?',lid):
            abort(404)
        if one(conn,'SELECT 1 FROM LandmarkFavorite WHERE owner_id=? AND landmark_id=?',owner,lid):
            conn.execute('DELETE FROM LandmarkFavorite WHERE owner_id=? AND landmark_id=?',owner,lid)
        else:
            conn.execute('INSERT LandmarkFavorite VALUES(?,?)',owner,lid)
    return redirect(url_for('landmark',lid=lid))


@app.get('/footprints')
@need
def footprints():
    year = request.args.get('year',type=int)
    with transaction(g.user.id) as conn:
        counts = rows(conn,'SELECT (MONTH(happened)%12)/3 season,COUNT(*) total FROM v_my_memory WHERE happened IS NOT NULL AND (? IS NULL OR YEAR(happened)=?) GROUP BY (MONTH(happened)%12)/3',year,year)
        visited = rows(conn,"""SELECT l.name,c.name campus,COUNT(DISTINCT m.id) total FROM v_my_memory m JOIN Photo p
             ON p.memory_id=m.id JOIN Landmark l ON l.id=p.landmark_id JOIN Campus c ON l.campus_id=c.id
             WHERE p.confirmed=1 AND (? IS NULL OR YEAR(m.happened)=?) GROUP BY l.name,c.name ORDER BY total DESC,l.name""",year,year)
        tags = rows(conn,"""SELECT t.name,COUNT(*) total FROM v_my_memory m JOIN MemoryTag mt ON mt.memory_id=m.id
             JOIN Tag t ON t.id=mt.tag_id WHERE (? IS NULL OR YEAR(m.happened)=?) GROUP BY t.name ORDER BY total DESC""",year,year)
    return render_template('footprints.html',counts=counts,places=visited,tags=tags,year=year)


@app.route('/badges',methods=['GET','POST'])
@need
def badges():
    owner = g.user.id
    with transaction(owner) as conn:
        lock_account(conn,owner)
        if request.method=='POST':
            bid = ident('badge')
            if request.form.get('action')=='delete':
                conn.execute('DELETE FROM PersonalBadge WHERE id=? AND owner_id=?',bid,owner)
                return redirect(url_for('badges'))
            mid = ident('memory')
            if mid:
                owned(conn,mid)
            values = (field('name',80,True),field('description',400),field('icon',12) or '✦',day('happened'),mid)
            if bid:
                conn.execute('UPDATE PersonalBadge SET name=?,description=?,icon=?,happened=?,memory_id=? WHERE id=? AND owner_id=?',*values,bid,owner)
            else:
                conn.execute('INSERT PersonalBadge(owner_id,name,description,icon,happened,memory_id) VALUES(?,?,?,?,?,?)',owner,*values)
            return redirect(url_for('badges'))
        reconcile(conn,owner)
        collection = rows(conn,"""SELECT r.*,a.code,u.id unlocked,u.obtained_at,u.eligible FROM RuleVersion r
            JOIN Achievement a ON a.id=r.achievement_id LEFT JOIN Unlock u
            ON r.achievement_id=u.achievement_id AND u.owner_id=?
            WHERE r.id=u.rule_id OR (u.id IS NULL AND r.active=1) ORDER BY r.hidden,r.id""",owner)
        total = one(conn,'SELECT COUNT(DISTINCT owner_id) FROM Memory')[0]
        rarity = dict(rows(conn,'SELECT achievement_id,COUNT(*) FROM Unlock u WHERE eligible=1 AND EXISTS(SELECT 1 FROM Memory WHERE owner_id=u.owner_id) GROUP BY achievement_id'))
        shown, hidden = [], 0
        for rule, count, _ in evaluations(conn,owner,collection):
            if rule.hidden and not rule.unlocked:
                hidden += 1
                continue
            evidence = rows(conn,'SELECT m.id,m.title FROM Evidence e JOIN v_my_memory m ON e.memory_id=m.id WHERE e.unlock_id=?',rule.unlocked) if rule.unlocked else []
            rate = round(100*rarity.get(rule.achievement_id,0)/total,1) if total else None
            shown.append((rule,min(rule.threshold,count),evidence,rate))
        personal = rows(conn,'SELECT * FROM PersonalBadge WHERE owner_id=? ORDER BY id DESC',owner)
        records = rows(conn,'SELECT id,title,happened FROM v_my_memory ORDER BY happened DESC,id DESC')
    return render_template('badges.html',items=shown,hidden=hidden,personal=personal,records=records)



@app.get('/')
def landing():
    entries = []
    with transaction(g.user.id if g.user else None) as conn:
        if g.user:
            entries = rows(conn,"""WITH strips AS (
                   SELECT m.id,m.title,p.cover,m.favorite,MAX(CONVERT(int,m.favorite)) OVER() any_favorites
                   FROM v_my_memory m
                   CROSS APPLY(SELECT TOP 1 id cover FROM Photo WHERE memory_id=m.id ORDER BY is_cover DESC,id) p
               )
               SELECT TOP 12 id,title,cover FROM strips WHERE favorite=any_favorites
               ORDER BY CASE WHEN favorite=1 THEN id END DESC,NEWID()""")
        if not entries:
            catalog = {(item.campus,item.name):item for item in places(conn)}
            sequence = [('鼓楼','北大楼'),('仙林','杜厦图书馆'),('苏州','苏州校园风光'),
                        ('鼓楼','大礼堂'),('浦口','南大之星'),('仙林','香雪海'),('仙林','左涤江天文台')]
            campus_photos = [(catalog[key], CATALOGUE_PHOTOS[key][0]) for key in sequence
                             if key in catalog and key in CATALOGUE_PHOTOS]
        else:
            campus_photos = []
    return render_template('landing.html',entries=entries,campus_photos=campus_photos)


@app.get('/njuers')
def feed():
    from campus_ui import CATEGORIES
    category = request.args.get('category','')
    if category and category not in CATEGORIES:
        abort(404)
    page = max(1,min(request.args.get('page',1,type=int),1000))
    with transaction() as conn:
        items = rows(conn,"""SELECT c.memory_id,c.category,c.published_at,m.title,m.body,a.display_name,a.id AS account_id,a.avatar_choice,
            CONVERT(bit,CASE WHEN a.avatar_image IS NULL THEN 0 ELSE 1 END) AS has_avatar,p.cover
            FROM CommunityPost c JOIN Memory m ON m.id=c.memory_id JOIN Account a ON a.id=m.owner_id
            CROSS APPLY(SELECT TOP 1 id cover FROM Photo WHERE memory_id=m.id ORDER BY is_cover DESC,id) p
            WHERE (?='' OR c.category=?) ORDER BY c.published_at DESC,c.memory_id DESC
            OFFSET ? ROWS FETCH NEXT 25 ROWS ONLY""", category,category,(page-1)*24)
    return render_template('feed.html',items=items[:24],category=category,more=len(items)>24,page=page)


@app.get('/njuers/<int:mid>')
def community_detail(mid):
    with transaction() as conn:
        post = one(conn,"""SELECT c.memory_id,c.category,c.published_at,m.title,m.body,m.happened,a.display_name,a.id AS account_id,a.avatar_choice,
            CONVERT(bit,CASE WHEN a.avatar_image IS NULL THEN 0 ELSE 1 END) AS has_avatar
            FROM CommunityPost c JOIN Memory m ON m.id=c.memory_id JOIN Account a ON a.id=m.owner_id
            WHERE c.memory_id=?""",mid)
        if not post:
            abort(404)
        photos = rows(conn,'SELECT id FROM Photo WHERE memory_id=? ORDER BY is_cover DESC,id',mid)
    return render_template('feed_detail.html',post=post,photos=photos)


@app.get('/njuers/<int:mid>/photo/<int:pid>')
def community_photo(mid,pid):
    with transaction() as conn:
        photo = one(conn,"""SELECT p.data FROM Photo p JOIN CommunityPost c ON p.memory_id=c.memory_id
                 WHERE c.memory_id=? AND p.id=?""",mid,pid)
    if not photo:
        abort(404)
    response = send_file(BytesIO(photo.data),mimetype='image/jpeg',conditional=False)
    response.cache_control.no_store = True
    return response
