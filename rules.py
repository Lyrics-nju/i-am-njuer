from collections import defaultdict


def evaluations(conn, owner, rules):
    records = conn.execute("SELECT id,happened FROM Memory WHERE owner_id=? ORDER BY id", owner).fetchall()
    photos = conn.execute("""
        SELECT p.id,p.memory_id,p.digest,p.taken,p.landmark_id,l.campus_id
        FROM Photo p JOIN Memory m ON p.memory_id=m.id
        LEFT JOIN Landmark l ON l.id=p.landmark_id
        WHERE m.owner_id=? AND p.confirmed=1 ORDER BY p.id
    """, owner).fetchall()
    tags = defaultdict(set)
    for photo_id, tag_id in conn.execute("""
        SELECT p.id,t.tag_id FROM PhotoTag t JOIN Photo p ON p.id=t.photo_id
        JOIN Memory m ON m.id=p.memory_id WHERE m.owner_id=? AND p.confirmed=1
    """, owner):
        tags[photo_id].add(tag_id)
    approvals = dict(conn.execute("SELECT kind,COUNT(*) FROM Proposal WHERE owner_id=? AND status='approved' GROUP BY kind", owner).fetchall())

    for rule in rules:
        def in_range(day):
            if not rule.start_date and not rule.end_date:
                return True
            return day is not None and (not rule.start_date or day >= rule.start_date) and (not rule.end_date or day <= rule.end_date)

        matches = {}
        if rule.kind == 'memories':
            matches = {ident: ident for ident, day in records if in_range(day)}
        elif rule.kind in ('discovery', 'designer'):
            count = approvals.get('landmark' if rule.kind == 'discovery' else 'achievement', 0)
            yield rule, count, []
            continue
        else:
            seasons = defaultdict(dict)
            used = set()
            for photo in photos:
                if photo.digest in used or not in_range(photo.taken):
                    continue
                landmark = photo.landmark_id
                has_tag = rule.tag_id in tags[photo.id]
                key = None
                if rule.kind == 'landmark' and landmark == rule.landmark_id:
                    key = photo.digest
                elif rule.kind == 'scene' and has_tag:
                    key = photo.digest
                elif rule.kind == 'combination' and landmark == rule.landmark_id and has_tag:
                    key = photo.digest
                elif rule.kind == 'places':
                    key = landmark
                elif rule.kind == 'campuses':
                    key = photo.campus_id
                elif rule.kind == 'seasons' and landmark and photo.taken:
                    season = (photo.taken.month % 12) // 3
                    if season not in seasons[landmark]:
                        existing = seasons[landmark]
                        if photo.memory_id not in existing.values():
                            existing[season] = photo.memory_id
                            used.add(photo.digest)
                if key is not None and key not in matches:
                    matches[key] = photo.memory_id
                    used.add(photo.digest)
            if rule.kind == 'seasons':
                matches = max(seasons.values(), key=len, default={})
        yield rule, len(matches), list(dict.fromkeys(list(matches.values())[:rule.threshold]))


def reconcile(conn, owner):
    unlocked = []
    existing = {entry.achievement_id: entry for entry in conn.execute('SELECT * FROM Unlock WHERE owner_id=?', owner)}
    rules = conn.execute("""
        SELECT r.* FROM RuleVersion r LEFT JOIN Unlock u
        ON u.achievement_id=r.achievement_id AND u.owner_id=?
        WHERE u.rule_id=r.id OR (u.id IS NULL AND r.active=1)
    """, owner).fetchall()
    for rule, count, evidence in evaluations(conn, owner, rules):
        unlock = existing.get(rule.achievement_id)
        eligible = count >= rule.threshold
        if unlock is None and not eligible:
            continue
        if unlock is None:
            unlock_id = conn.execute("""
                INSERT Unlock(owner_id,achievement_id,rule_id) OUTPUT inserted.id VALUES(?,?,?)
            """, owner, rule.achievement_id, rule.id).fetchone()[0]
            unlocked.append(rule.name)
        else:
            unlock_id = unlock.id
            if unlock.eligible != eligible:
                conn.execute('UPDATE Unlock SET eligible=? WHERE id=?', eligible, unlock_id)
        previous = {row.memory_id for row in conn.execute('SELECT memory_id FROM Evidence WHERE unlock_id=?', unlock_id)}
        current = set(evidence) if eligible else set()
        for ident in previous - current:
            conn.execute('DELETE FROM Evidence WHERE unlock_id=? AND memory_id=?', unlock_id, ident)
        for ident in current - previous:
            conn.execute('INSERT Evidence VALUES(?,?)', unlock_id, ident)
    return unlocked
