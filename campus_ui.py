from datetime import date, datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from flask import abort, g, request

from db import one


CATEGORIES = {'daily': '校园日常', 'study': '学习打卡', 'life': '生活分享'}
BADGES = [
    ('memory_edit', '今日记录', '春', '北大楼', 'spring'),
    ('home', '我的记忆', '夏', '杜厦图书馆', 'summer'),
    ('explore', '探索校园', '秋', '小礼堂', 'autumn'),
    ('feed', '@NJUers', '冬', '科学会堂', 'winter'),
]


def local_today():
    return datetime.now(ZoneInfo('Asia/Shanghai')).date()


def local_next(value):
    if not value or not value.startswith('/') or value.startswith('//') or '\\' in value or any(ord(char)<32 for char in value):
        return None
    parts = urlsplit(value)
    return value if not parts.scheme and not parts.netloc else None


def checked_month(value):
    try:
        month = date.fromisoformat(value + '-01')
        return month if month.year >= 1900 else None
    except (ValueError, TypeError):
        return None


def adjacent_month(value, direction):
    index = value.year * 12 + value.month - 1 + direction
    year, month = divmod(index, 12)
    return f'{year:04}-{month + 1:02}' if 1900 <= year <= 9999 else None


def publish(conn, mid):
    action = request.form.get('action')
    if action == 'revoke':
        conn.execute('DELETE FROM CommunityPost WHERE memory_id=?', mid)
        return '已从 @NJUers 撤下。'
    category = request.form.get('category')
    if action != 'publish' or category not in CATEGORIES:
        abort(400)
    if not one(conn,'SELECT TOP 1 id FROM Photo WHERE memory_id=?',mid):
        raise ValueError('公开分享至少需要一张照片。')
    if one(conn,'SELECT memory_id FROM CommunityPost WHERE memory_id=?',mid):
        conn.execute('UPDATE CommunityPost SET category=? WHERE memory_id=?',category,mid)
    else:
        conn.execute('INSERT CommunityPost(memory_id,category) VALUES(?,?)',mid,category)
    return '已发布到 @NJUers。'
