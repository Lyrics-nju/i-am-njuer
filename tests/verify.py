"""Run against a local seeded SQL Server. Test accounts and all test writes are cleaned up."""
from io import BytesIO
import json
from pathlib import Path
import re
import secrets
import sys
from time import perf_counter

from PIL import Image, ImageDraw

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from community import app
from db import one, transaction
from seed import create_admin

checks = []
suffix = secrets.token_hex(5)
member_name = 'verify-' + suffix
other_name = member_name + '-other'
admin_name = member_name + '-admin'
password = secrets.token_urlsafe(18)


def checked(label, condition):
    assert condition, label
    checks.append(label)
    print('PASS', label, flush=True)


def get(client, path, code=200):
    response = client.get(path)
    assert response.status_code == code,(path,response.status_code,response.get_data(as_text=True)[-750:])
    return response.get_data(as_text=True) if not response.mimetype.startswith('image/') else ''


def post(client, path, fields=None, code=302):
    with client.session_transaction() as session:
        token = session['csrf']
    response = client.post(path,data={'csrf':token,**(fields or {})})
    assert response.status_code == code,(path,response.status_code,response.get_data(as_text=True)[-750:])
    return response.location


def get_profile_redirect(client):
    response = client.get('/profile')
    assert response.status_code == 302
    return response.location


def photo(index):
    img = Image.new('RGB',(240,150), (235,160-index*10,38+index*25))
    draw = ImageDraw.Draw(img)
    for n in range(index+2):
        draw.rectangle((n*22,10+n*8,24+n*25,38+n*10),fill=(15*n,30,60))
    out = BytesIO()
    img.save(out,'PNG')
    out.seek(0)
    return out,'fixture.png'


def test():
    app.testing = True
    member, other, admin, guest = [app.test_client() for _ in range(4)]
    for client,name,action in [(member,member_name,'register'),(other,other_name,'register'),(admin,admin_name,'login')]:
        get(client,'/auth')
        post(client,'/auth',{'username':name,'password':password,'action':action})
        get(client,'/')
    get(member,'/admin',403)
    get(admin,'/admin')
    get(guest,'/explore')
    checked('注册、登录、公共图鉴与角色权限', True)
    assert '/auth?next=/profile' == get_profile_redirect(guest)
    assert 'avatar-b.webp' in get(member,'/profile')
    post(member,'/profile',{'action':'profile','display_name':'纸上测试','bio':'个人资料验证'})
    assert '个人资料验证' in get(member,'/profile')
    post(member,'/profile',{'action':'avatar','avatar':'a'})
    assert 'avatar-a.webp' in get(member,'/').split('masthead-account',1)[1].split('</nav>',1)[0]
    post(member,'/profile',{'action':'avatar','avatar':'custom','avatar_photo':photo(0)})
    with member.session_transaction() as login_session:
        avatar_url = f"/avatar/{login_session['uid']}"
    private_avatar = member.get(avatar_url)
    with Image.open(BytesIO(private_avatar.get_data())) as normalized:
        assert normalized.size == (384,384) and not normalized.getexif()
    get(guest,avatar_url,404)
    checked('个人资料、默认头像、自定义头像与未公开账号隔离',True)
    assert member.post('/memory/new',data={'title':'blocked'}).status_code==400
    checked('缺失 CSRF 被拒绝', True)
    memory = post(member,'/memory/new',{'title':'旧日记忆','body':'测试关键词','happened':'2024-03-03','tags':'课程-'+suffix})
    mid = int(memory.rsplit('/',1)[1])
    get(other,memory,404)
    get(admin,memory,404)
    checked('纯文字保存、旧日期与关键词检索、管理员私人访问隔离',
            '旧日记忆' in get(member,'/memories?q=测试关键词&year=2024&tag=课程-'+suffix) and '旧日记忆' not in get(member,'/memories?year=2025'))
    post(member,memory+'/edit',{'title':'改过的标题','body':'测试关键词','happened':'2024-03-03'})
    post(member,memory+'/favorite')
    checked('编辑与收藏', '改过的标题' in get(member,'/memories?favorite=1'))
    a = post(member,'/albums',{'kind':'year','name':'2024 回顾','year':'2024'})
    b = post(member,'/albums',{'kind':'graduate','name':'毕业册'})
    aid,bid = int(a.rsplit('/',1)[1]),int(b.rsplit('/',1)[1])
    post(member,memory+'/albums',{'album':[str(aid),str(bid)]})
    checked('同一记忆多相册、年度回顾及封面排序', all('改过的标题' in get(member,path) for path in (a,b)))
    post(member,b,{'name':'毕业册','memory':str(mid),'cover':str(mid),'pos-'+str(mid):'1'})
    get(other,b,404)
    post(member,'/badges',{'name':'个人纪念验证','memory':mid,'happened':'2024-03-03'})
    checked('私人成就归属','个人纪念验证' in get(member,'/badges') and '个人纪念验证' not in get(other,'/badges'))

    with transaction() as conn:
        lid,cid = one(conn,"SELECT id,campus_id FROM Landmark WHERE name=N'北大楼'")
        scene = one(conn,"SELECT id FROM Tag WHERE name=N'夕阳晚霞'")[0]
    last_photo = None
    for index,month in enumerate((3,6,9,12)):
        record_url = post(member,'/memory/new',{'title':'验收照片 '+str(index),'photos':photo(index),'happened':f'2025-{month:02}-08'})
        record_id = int(record_url.rsplit('/',1)[1])
        body = get(member,record_url)
        last_photo = int(re.search(r'/photo/(\d+)',body).group(1))
        get(other,f'/photo/{last_photo}',404)
        get(admin,f'/photo/{last_photo}',404)
        if index == 0:
            suggestion = f'{record_url}/photo/{last_photo}/suggest'
            hint = {'hint':json.dumps(['鼓楼','北大楼'],ensure_ascii=False)}
            post(other,suggestion,hint,404)
            post(member,suggestion,hint,204)
            body = get(member,record_url)
            checked('后台地点建议只对照片主人可用，预填后仍待确认',
                    ' selected>' in body.split(f'<option value="{lid}"',1)[1].split('</option>',1)[0]
                    and 'value="yes" checked' not in body)
            assert '已解锁' not in get(member,'/badges').split('初识南大',1)[1].split('</details>',1)[0]
        post(member,f'{record_url}/photo/{last_photo}/annotate',
             {'scene':scene,'taken':f'2025-{month:02}-08','landmark':lid,'confirmed':'yes'})
        if index == 0:
            assert '已在北大楼打卡。' in get(member,record_url)
        collection = get(member,'/badges')
        assert ('南雍四季' in collection)==(index==3), index
        if index == 0:
            assert all('已解锁' in collection.split(label,1)[1].split('</details>',1)[0] for label in ['初识南大','追光者'])
            post(member,f'{record_url}/photo/{last_photo}/annotate',{'landmark':lid,'scene':scene,'taken':'2025-03-08','confirmed':'yes'})
    with transaction() as conn:
        uid = one(conn,'SELECT id FROM Account WHERE username=?',member_name)[0]
        count = one(conn,"SELECT COUNT(*) FROM Evidence e JOIN Unlock u ON e.unlock_id=u.id JOIN Achievement a ON a.id=u.achievement_id WHERE u.owner_id=? AND a.code='seasons'",uid)[0]
        north_count = one(conn,"SELECT COUNT(*) FROM Unlock u JOIN Achievement a ON a.id=u.achievement_id WHERE u.owner_id=? AND a.code='north'",uid)[0]
    checked('照片确认后可多项解锁，重复确认唯一，前三季隐藏，第四季四条证据', count==4 and north_count==1)
    checked('足迹按确认景观汇总', '北大楼' in get(member,'/footprints?year=2025'))
    post(member,record_url+'/publish',{'action':'publish','category':'daily'})
    assert avatar_url in get(guest,'/njuers') and guest.get(avatar_url).status_code==200
    post(member,record_url+'/publish',{'action':'revoke'})
    get(guest,avatar_url,404)
    checked('自定义头像随公开分享可见，最后一条撤回后恢复隔离',True)
    post(member,record_url+'/share')
    link = re.search(r'href="(/shared/[0-9a-f]{32})"',get(member,record_url)).group(1)
    get(guest,link)
    assert guest.get(f'{link}/photo/{last_photo}').status_code==200
    post(member,record_url+'/share')
    get(guest,link,404)
    get(guest,f'{link}/photo/{last_photo}',404)
    post(member,f'{record_url}/photo/{last_photo}/delete')
    checked('分享可撤回，移除照片后保留解锁历史并重算资格','当前依据不足' in get(member,'/badges').split('南雍四季',1)[1].split('</details>',1)[0])

    land_title = '业务验收景观 '+suffix
    post(member,'/workshop',{'kind':'landmark','title':land_title,'description':'合成验收数据','campus':cid,'location':'测试地点','category':'测试','public':'yes','reference':'yes','photo':photo(5)})
    not_yet = get(guest,'/explore')
    with transaction() as conn:
        pid = one(conn,'SELECT id FROM Proposal WHERE title=?',land_title)[0]
    get(guest,f'/proposal/{pid}/image',404)
    post(other,f'/admin/review/{pid}',{'decision':'approved'},403)
    get(admin,'/admin')
    post(admin,f'/admin/review/{pid}',{'decision':'approved'})
    with transaction() as conn:
        published = one(conn,'SELECT landmark_id FROM Proposal WHERE id=?',pid)[0]
    checked('新景观待审隔离与审批发布',land_title not in not_yet and land_title in get(guest,'/explore') and published)
    get(guest,f'/explore/{published}')
    get(guest,f'/proposal/{pid}/image')
    candidate_record = post(member,'/memory/new',{'title':'识别参考测试','photos':photo(5)})
    selected_option = f'<option value="{published}"'
    checked('授权参考图会预填地点', ' selected>' in get(member,candidate_record).split(selected_option,1)[1].split('</option>',1)[0])
    post(member,f'/proposal/{pid}/revoke',{'mode':'public'})
    get(guest,f'/proposal/{pid}/image',404)
    post(member,f'/proposal/{pid}/revoke',{'mode':'reference'})
    candidate_record = post(member,'/memory/new',{'title':'参考撤回测试','photos':photo(5)})
    checked('展示与参考授权可分别撤回', ' selected>' not in get(member,candidate_record).split(selected_option,1)[1].split('</option>',1)[0])
    idea = '业务验收成就 '+suffix
    fields = {'kind':'achievement','title':idea,'description':'两条已保存记忆','rule':'memories','threshold':'2'}
    post(member,'/workshop',fields)
    with transaction() as conn:
        reject_id = one(conn,'SELECT id FROM Proposal WHERE title=?',idea)[0]
    post(admin,f'/admin/review/{reject_id}',{'decision':'rejected','reason':'请修改说明'})
    get(member,f'/workshop?retry={reject_id}')
    assert idea not in get(member,'/badges')
    post(member,'/workshop',{**fields,'retry':reject_id})
    with transaction() as conn:
        approved_id = one(conn,"SELECT id FROM Proposal WHERE title=? AND status='pending'",idea)[0]
    post(admin,f'/admin/review/{approved_id}',{'decision':'approved'})
    checked('驳回留因、修改重投、发布后历史记忆参与匹配',idea in get(member,'/badges') and '请修改说明' in get(member,'/workshop'))
    unread = get(member,'/notifications?filter=unread')
    assert '获得成就' in unread and '共创审核通过' in unread and idea in unread
    assert idea not in get(other,'/notifications') and '获得成就' not in get(other,'/notifications')
    with transaction() as conn:
        event = one(conn,'SELECT TOP 1 kind,event_id FROM v_account_notice WHERE owner_id=? ORDER BY created_at DESC',uid)
    post(other,'/notifications/read',{'action':'open','kind':event.kind,'event_id':event.event_id},404)
    assert post(member,'/notifications/read',{'action':'open','kind':event.kind,'event_id':event.event_id}) in {'/badges','/workshop'}
    post(member,'/notifications/read',{'action':'all'})
    assert '没有未读通知' in get(member,'/notifications?filter=unread')
    assert 'masthead-unread' not in get(member,'/')
    checked('真实成就和审核通知、逐条与批量已读及账号归属',True)
    post(member,memory+'/delete')
    get(member,memory,404)
    checked('删除记忆同步清除相册收录与封面','改过的标题' not in get(member,b))
    for path in ('/auth','/explore','/albums','/footprints','/badges','/workshop'):
        get(member,path)
    checked('主要页面与表单渲染',True)


def cleanup():
    with transaction() as conn:
        owners = [r.id for r in conn.execute('SELECT id FROM Account WHERE username IN(?,?,?)',member_name,other_name,admin_name)]
        for owner in owners:
            conn.execute('DELETE FROM PersonalBadge WHERE owner_id=?',owner)
            conn.execute('DELETE FROM Album WHERE owner_id=?',owner)
            conn.execute('DELETE FROM Unlock WHERE owner_id=?',owner)
            conn.execute('DELETE FROM LandmarkFavorite WHERE owner_id=?',owner)
            conn.execute('DELETE FROM Memory WHERE owner_id=?',owner)
            conn.execute('DELETE FROM Review WHERE proposal_id IN(SELECT id FROM Proposal WHERE owner_id=?)',owner)
            conn.execute('DELETE FROM Proposal WHERE owner_id=?',owner)
            conn.execute('DELETE FROM RuleVersion WHERE achievement_id IN(SELECT id FROM Achievement WHERE author_id=?)',owner)
            conn.execute('DELETE FROM Achievement WHERE author_id=?',owner)
            conn.execute('DELETE FROM Landmark WHERE contributor_id=?',owner)
            conn.execute('DELETE FROM Account WHERE id=?',owner)
        conn.execute('DELETE FROM Tag WHERE name=? AND is_scene=0','课程-'+suffix)


if __name__=='__main__':
    start = perf_counter()
    create_admin(admin_name,password)
    try:
        test()
    finally:
        cleanup()
    output = Path('docs/evidence')
    output.mkdir(exist_ok=True,parents=True)
    (output/'web-checks.json').write_text(json.dumps({'checks':checks,'seconds':round(perf_counter()-start,2)},ensure_ascii=False,indent=2),encoding='utf-8')
