import argparse
from getpass import getpass
import json
from pathlib import Path
import re
import secrets

from werkzeug.security import generate_password_hash

from db import connect, database_name, insert, one, transaction

ROOT = Path(__file__).parent
CAMPUS_SOURCE = 'https://slle.nju.edu.cn/bxtj/xyhj/index.html'
BUILDING_SOURCE = 'https://www.nju.edu.cn/ndfh1/ndjz.htm'
LANDMARKS = [
    ('鼓楼','鼓楼校园风光','校园风光','鼓楼校区北园及周边','沿三江路与北园小径，留意春樱、林荫和老建筑间的季节变化。','四季','https://dawww.nju.edu.cn/info/1201/11871.htm'),
    ('仙林','仙林校园风光','校园风光','仙林校区','从教学区的树影到园林屋檐，记录校园日常里的光线与季节。','四季','https://dawww.nju.edu.cn/info/1201/11871.htm'),
    ('苏州','苏州校园风光','校园风光','南京大学苏州校区','从花径、院落到西区的新建筑，记录南大在苏州的校园风貌。','四季','https://ltx.nju.edu.cn/yfsh/sy/jsnltzsyzpjj/20251205/i353895.html'),
    ('鼓楼','校史博物馆','历史建筑','鼓楼校区北园','校史博物馆坐落在原金陵大学图书馆旧址。','四季','https://www.nju.edu.cn/info/1056/429851.htm'),
    ('仙林','香雪海','校园风光','仙林校区','早春可在梅林一带赏花。','春','https://www.nju.edu.cn/info/1056/429851.htm'),
    ('仙林','尚园樱花','校园风光','仙林校区政府管理学院尚园','三月可在尚园附近看到樱花。','春','https://m.thepaper.cn/newsDetail_forward_31021468'),
    ('鼓楼','汉口路校门','校园入口','鼓楼校区汉口路22号','汉口路上的鼓楼校区正门，进门后沿中大路向北可到北园。','四季','https://zcc.nju.edu.cn/DFS/file/2024/09/20/20240920103404667kkasuw.pdf'),
    ('仙林','仙林校门','校园入口','仙林校区','仙林校区的主入口。','四季','https://www.nju.edu.cn/info/1056/429851.htm'),
    ('仙林','二源广场','校园广场','仙林校区','广场的名称纪念南京大学校史的两个源头。','四季','https://alumni.nju.edu.cn/2782/list.psp'),
    ('仙林','仙林校园全景','校园风光','仙林校区','从空中看校园的轴线、建筑群和南侧山地。','四季','https://slle.nju.edu.cn/bxtj/xyhj/index.html'),
    ('仙林','邵逸夫楼','校园建筑','仙林校区','红砖立面与错落的窗格是这组建筑的外观特征。','四季','https://www.nju.edu.cn/info/3191/164561.htm'),
    ('浦口','玉辉楼','校园建筑','浦口校区大平台一带','从两侧台阶和广场可以看到校园的建筑群。','四季','https://xiaobao.nju.edu.cn/b8/63/c18181a309347/page.htm'),
    ('鼓楼','北大楼','历史建筑','北园金陵苑','南京大学标志性建筑。','四季','https://www.nju.edu.cn/info/3191/123651.htm'),
    ('鼓楼','百年大鼎','纪念景观','鼓楼校区','可收入校园历史主题相册。','四季',BUILDING_SOURCE),
    ('鼓楼','赛珍珠纪念馆','历史建筑','鼓楼校区','南大建筑档案中的校园历史景观。','四季',BUILDING_SOURCE),
    ('鼓楼','二源壁','纪念景观','鼓楼校区','南大建筑档案中的校园纪念景观。','四季',BUILDING_SOURCE),
    ('鼓楼','小礼堂（钟亭）','历史建筑','鼓楼校区','鼓楼校区礼堂建筑，可作为校园历史记录的取景地点。','四季',BUILDING_SOURCE),
    ('鼓楼','大礼堂','历史建筑','鼓楼校区','南大建筑档案中收录的鼓楼礼堂建筑。','四季',BUILDING_SOURCE),
    ('鼓楼','西大楼','历史建筑','鼓楼校区','鼓楼校区传统校园建筑。','四季',BUILDING_SOURCE),
    ('鼓楼','东大楼','历史建筑','鼓楼校区','鼓楼校区传统校园建筑。','四季',BUILDING_SOURCE),
    ('仙林','杜厦图书馆','学习空间','仙林校区','仙林校区图书馆，可记录自习、借阅和校园日常。','四季','https://lib.nju.edu.cn/info/1057/1071.htm'),
    ('仙林','方肇周体育馆','体育空间','仙林校区','南京大学校园环境档案收录的仙林地标。','四季',CAMPUS_SOURCE),
    ('仙林','左涤江天文台','科研建筑','仙林校区','南京大学校园环境档案收录的仙林地标。','四季',CAMPUS_SOURCE),
    ('仙林','行政南楼','校园建筑','仙林校区','南京大学建筑档案收录的仙林建筑。','四季','https://www.nju.edu.cn/info/4031/421721.htm'),
    ('浦口','南大之星','纪念景观','浦口校区','南京大学校园环境档案收录的浦口景观。','四季',CAMPUS_SOURCE),
    ('浦口','科学会堂','校园建筑','浦口校区','南京大学校园环境档案收录的浦口建筑。','四季',CAMPUS_SOURCE),
    ('浦口','思源图书馆','学习空间','浦口校区','南京大学校园环境档案收录的浦口图书馆。','四季',CAMPUS_SOURCE),
    ('苏州','苏州校区图书馆','学习空间','苏州校区西区一楼大厅','图书馆苏州分馆的读者服务点。','四季','https://lib.nju.edu.cn/gytsg/lxwm.htm')
]
TAGS = ['夕阳晚霞','雪景','夜色','银杏','春花','雨景','建筑','林荫','晨光','云景','倒影','秋叶','雾景','湖畔','校园活动','阅读']


def initialize(existing_database=False):
    schema = (ROOT/'sql/01_schema.sql').read_text(encoding='utf-8-sig')
    if existing_database:
        schema = schema.split('USE NJUMemories;',1)[1]
    else:
        schema = schema.replace('NJUMemories',database_name())
    conn = connect(None if existing_database else 'master',autocommit=True)
    try:
        for batch in re.split(r'^GO\s*$',schema,flags=re.M):
            if batch.strip():
                conn.execute(batch)
    finally:
        conn.close()
    with transaction() as conn:
        campus_ids = {}
        for name in ('鼓楼','仙林','浦口','苏州'):
            found = one(conn,'SELECT id FROM Campus WHERE name=?',name)
            campus_ids[name] = found.id if found else insert(conn,'INSERT Campus(name) OUTPUT inserted.id VALUES(?)',name)
        for campus,name,category,location,description,season,source in LANDMARKS:
            cid = campus_ids[campus]
            if not one(conn,'SELECT id FROM Landmark WHERE campus_id=? AND name=?',cid,name):
                conn.execute('INSERT Landmark(campus_id,name,category,location,description,season,source) VALUES(?,?,?,?,?,?,?)',cid,name,category,location,description,season,source)
        for name in TAGS:
            if not one(conn,'SELECT id FROM Tag WHERE name=?',name):
                conn.execute('INSERT Tag(name,is_scene) VALUES(?,1)',name)
        for code,name,description,icon,kind,target,selector,hidden in json.loads((ROOT/'data/achievement-drafts.json').read_text(encoding='utf-8')):
            if one(conn,'SELECT id FROM Achievement WHERE code=?',code):
                continue
            lid = one(conn,'SELECT id FROM Landmark WHERE name=?',selector) if kind=='landmark' else None
            tid = one(conn,'SELECT id FROM Tag WHERE name=?',selector) if kind=='scene' else None
            aid = insert(conn,'INSERT Achievement(code) OUTPUT inserted.id VALUES(?)',code)
            conn.execute("""INSERT RuleVersion(achievement_id,version,name,description,icon,hidden,kind,threshold,landmark_id,tag_id)
                         VALUES(?,1,?,?,?,?,?,?,?,?)""",aid,name,description,icon,hidden,kind,target,lid.id if lid else None,tid.id if tid else None)
        for table in ('Campus','Landmark','Tag','Achievement','RuleVersion'):
            print(table,one(conn,'SELECT COUNT(*) FROM '+table)[0])


def create_admin(username,password):
    if len(username.encode('utf-16-le'))>80 or not username or not 8<=len(password)<=128:
        raise SystemExit('请使用不超过 40 字的账号和 8 至 128 字的密码。')
    with transaction() as conn:
        if one(conn,'SELECT id FROM Account WHERE username=?',username):
            raise SystemExit('账号已经存在。')
        conn.execute("INSERT Account(username,display_name,password_hash,role) VALUES(?,?,?,'admin')",
                     username,'管理员',generate_password_hash(password))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--admin')
    parser.add_argument('--local-admin',action='store_true')
    parser.add_argument('--existing-database',action='store_true')
    args = parser.parse_args()
    initialize(args.existing_database)
    if args.admin:
        create_admin(args.admin.strip().lower(),getpass('管理员密码: '))
    elif args.local_admin:
        password = secrets.token_urlsafe(18)
        create_admin('course-admin',password)
        path = ROOT/'.runtime'/'local-admin.txt'
        path.parent.mkdir(exist_ok=True)
        path.write_text('course-admin\n'+password+'\n',encoding='utf-8')
        print('本地管理员凭据已保存到 .runtime/local-admin.txt')
