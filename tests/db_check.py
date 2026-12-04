"""SQL Server constraint, execution-plan and restore exercises in a uniquely named lab database."""
import json
from io import BytesIO
from PIL import Image
from hashlib import sha256
import re
from pathlib import Path
from statistics import median, quantiles
import sys
from time import perf_counter
from uuid import uuid4

import pyodbc

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from db import connect, one

OUT = Path('docs/evidence')
QUERY = """SELECT TOP (24) id,title,happened,favorite,mood,location FROM Memory
WHERE owner_id=42 AND happened>='20250101' AND happened<'20260101'
ORDER BY happened DESC,id DESC OPTION(RECOMPILE,MAXDOP 1)"""


def result_sets(cursor):
    while True:
        if cursor.description:
            yield [c[0] for c in cursor.description], cursor.fetchall()
        if not cursor.nextset():
            break


def observe(conn,label):
    elapsed = []
    for index in range(32):
        start = perf_counter()
        found = conn.execute(QUERY).fetchall()
        assert len(found)==24
        if index>=2:
            elapsed.append((perf_counter()-start)*1000)
    cursor = conn.execute('SET STATISTICS XML ON')
    cursor.execute(QUERY)
    xml = next(data[0][0] for columns,data in result_sets(cursor) if data and 'ShowPlanXML' in str(data[0][0])[:250])
    cursor.execute('SET STATISTICS XML OFF')
    (OUT/(label+'.sqlplan')).write_text(xml,encoding='utf-8')
    return {'median_ms':round(median(elapsed),3),'p95_ms':round(quantiles(elapsed,n=20)[18],3),
            'seek':'Index Seek' in xml,'sort':'PhysicalOp="Sort"' in xml,'samples':len(elapsed)}


def constraint(conn,statement,number):
    try:
        conn.execute(statement)
    except pyodbc.Error as err:
        assert f'({number})' in str(err),str(err)
        return number
    raise AssertionError('SQL Server accepted a prohibited row: '+statement)


def quote(path):
    return "N'"+path.replace("'","''")+"'"


def main():
    OUT.mkdir(exist_ok=True,parents=True)
    name = 'NjuLab_'+uuid4().hex[:10]
    restore = name+'_restored'
    admin = connect('master',autocommit=True)
    version, backup, data = one(admin,"""SELECT CAST(SERVERPROPERTY('ProductVersion') AS varchar(24)),
        CAST(SERVERPROPERTY('InstanceDefaultBackupPath') AS nvarchar(260)),
        CAST(SERVERPROPERTY('InstanceDefaultDataPath') AS nvarchar(260))""")
    full_path, diff_path = [str(Path(backup)/(name+ext)) for ext in ('.bak','.dif')]
    names = []
    try:
        admin.execute(f'CREATE DATABASE [{name}]')
        names.append(name)
        schema = Path('sql/01_schema.sql').read_text(encoding='utf-8-sig').replace('NJUMemories',name)
        for batch in re.split(r'^GO\s*$',schema,flags=re.M):
            if batch.strip():
                admin.execute(batch)
        admin.execute('USE master')
        lab = connect(name,autocommit=True)
        try:
            lab.execute("""CREATE TABLE TestAccount(id int PRIMARY KEY, username nvarchar(40) NOT NULL UNIQUE);
                CREATE TABLE TestRating(id int PRIMARY KEY, owner_id int NOT NULL REFERENCES TestAccount(id),
                stars int NOT NULL DEFAULT 3 CHECK(stars BETWEEN 1 AND 5));
                INSERT TestAccount VALUES(1,N'合成账号');
                INSERT TestRating(id,owner_id) VALUES(1,1);
                DROP INDEX IX_Memory_Timeline ON Memory;
                INSERT Account(username,display_name,password_hash)
                SELECT TOP(180) CONCAT('fixture-',ROW_NUMBER() OVER(ORDER BY object_id)),N'压测模拟用户',N'fixture-disabled-login'
                FROM sys.all_objects;""")
            assert one(lab,'SELECT stars FROM TestRating WHERE id=1')[0]==3
            errors = {
                '主键重复':('INSERT TestAccount VALUES(1,N\'另一个\')',2627),
                '用户名重复':('INSERT TestAccount VALUES(2,N\'合成账号\')',2627),
                '外键不存在':('INSERT TestRating VALUES(2,99,3)',547),
                '检查约束':('INSERT TestRating VALUES(2,1,6)',547),
                '空值':('INSERT TestAccount VALUES(2,NULL)',515)
            }
            checks = {label:constraint(lab,*example) for label,example in errors.items()}
            current = connect('NJUMemories',autocommit=True)
            try:
                # Exercise the application schema without storing credentials or sample user data.
                checks['应用相册类型 CHECK'] = constraint(current,
                    "INSERT Album(owner_id,name,kind) SELECT TOP 1 id,N'验收','bad' FROM Account",547)
                checks['应用相册用户 FK'] = constraint(current,
                    "INSERT Album(owner_id,name,kind) VALUES(-1,N'验收','theme')",547)
                checks['应用标签 NOT NULL'] = constraint(current,
                    'INSERT Tag(name) VALUES(NULL)',515)
                checks['应用校区 UNIQUE'] = constraint(current,
                    'INSERT Campus(name) SELECT TOP 1 name FROM Campus',2627)
            finally:
                current.close()
            lab.execute("""WITH numbers AS (
                SELECT TOP (50000) ROW_NUMBER() OVER(ORDER BY (SELECT NULL)) AS n FROM sys.all_objects a CROSS JOIN sys.all_objects b
                )
                INSERT Memory(owner_id,happened,title,mood,location,body)
                SELECT n%180+1,DATEADD(day,n%1080,CONVERT(date,'2024-01-01')),CONCAT(N'模拟记忆 ',n),
                       N'日常',N'合成场所',REPLICATE(N'模拟',140) FROM numbers""")
            before = observe(lab,'timeline-before')
            lab.execute('CREATE INDEX IX_Memory_Timeline ON Memory(owner_id,happened DESC,id DESC) INCLUDE(title,favorite,mood,location)')
            after = observe(lab,'timeline-after')
            first = one(lab,'SELECT MIN(id) FROM Memory')[0]
            image_bytes = BytesIO()
            Image.new('RGB',(32,24),(80,60,100)).save(image_bytes,format='JPEG')
            blob = image_bytes.getvalue()
            digest = sha256(blob).hexdigest()
            lab.execute("INSERT Photo(memory_id,data,mime,digest) VALUES(?,?,'image/jpeg',?)",first,blob,digest)
            lab.execute("CREATE TABLE RestoreProbe(id int PRIMARY KEY, payload nvarchar(100) NOT NULL); INSERT RestoreProbe VALUES(1,N'全量恢复基线');")
        finally:
            lab.close()
        for suffix,command in [('FULL',f'BACKUP DATABASE [{name}] TO DISK={quote(full_path)} WITH INIT,CHECKSUM'),
                               ('DIFF',None)]:
            if suffix=='DIFF':
                lab = connect(name,autocommit=True)
                try:
                    lab.execute("INSERT RestoreProbe VALUES(2,N'差异备份的新增记录')")
                finally:
                    lab.close()
                command = f'BACKUP DATABASE [{name}] TO DISK={quote(diff_path)} WITH DIFFERENTIAL,INIT,CHECKSUM'
            list(result_sets(admin.execute(command)))
        lab = connect(name,autocommit=True)
        try:
            lab.execute('DELETE FROM RestoreProbe; DELETE FROM Photo;')
            assert one(lab,'SELECT COUNT(*) FROM RestoreProbe')[0]==0
        finally:
            lab.close()
        start = perf_counter()
        names.append(restore)
        list(result_sets(admin.execute(f"""RESTORE DATABASE [{restore}] FROM DISK={quote(full_path)}
            WITH NORECOVERY,CHECKSUM,MOVE {quote(name)} TO {quote(str(Path(data)/(restore+'.mdf')))},
            MOVE {quote(name+'_log')} TO {quote(str(Path(data)/(restore+'.ldf')))}""")))
        list(result_sets(admin.execute(f'RESTORE DATABASE [{restore}] FROM DISK={quote(diff_path)} WITH RECOVERY,CHECKSUM')))
        recovered = connect(restore,autocommit=True)
        try:
            records = [r.payload for r in recovered.execute('SELECT payload FROM RestoreProbe ORDER BY id')]
            count = one(recovered,'SELECT COUNT(*) FROM Memory')[0]
            restored_photo = one(recovered,'SELECT data,digest FROM Photo')
            assert sha256(restored_photo.data).hexdigest()==digest==restored_photo.digest
            assert records==['全量恢复基线','差异备份的新增记录'] and count==50000
        finally:
            recovered.close()
        evidence = {'sql_server':version,'constraints':checks,'normal_default':3,
                    'timeline_rows':count,'before':before,'after':after,
                    'restore':{'backups':['全量','差异'],'damaged_rows':0,'photo_checksum_verified':True,'restored_payloads':records,'seconds':round(perf_counter()-start,3),
                               'target_seconds':60}}
        (OUT/'sql-checks.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(evidence,ensure_ascii=False,indent=2))
    finally:
        for created in reversed(names):
            if one(admin,'SELECT DB_ID(?)',created)[0]:
                admin.execute(f'DROP DATABASE [{created}]')
        admin.close()
        # Folders are owned by SQL Server, so permissions may prevent cleanup.
        for path in (full_path,diff_path):
            try:
                Path(path).unlink(missing_ok=True)
            except PermissionError:
                print('SQL Server 备份保留在实例备份目录:',Path(path).name)


if __name__=='__main__':
    main()
