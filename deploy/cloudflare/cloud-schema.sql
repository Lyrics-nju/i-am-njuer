CREATE TABLE Account(
 id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE,
 display_name TEXT NOT NULL, password_hash TEXT NOT NULL,
 role TEXT NOT NULL DEFAULT 'member' CHECK(role IN ('member','admin')),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE Campus(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE);
CREATE TABLE Landmark(
 id INTEGER PRIMARY KEY AUTOINCREMENT, campus_id INTEGER NOT NULL REFERENCES Campus(id),
 name TEXT NOT NULL, category TEXT NOT NULL DEFAULT '建筑',
 location TEXT NOT NULL DEFAULT '', description TEXT NOT NULL,
 season TEXT NOT NULL DEFAULT '', source TEXT NULL,
 contributor_id INTEGER NULL REFERENCES Account(id), UNIQUE(campus_id,name)
);
CREATE TABLE Tag(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, is_scene INTEGER NOT NULL DEFAULT 0);
CREATE TABLE Memory(
 id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL REFERENCES Account(id),
 title TEXT NOT NULL DEFAULT '', body TEXT NOT NULL DEFAULT '',
 happened TEXT NULL, mood TEXT NOT NULL DEFAULT '', location TEXT NOT NULL DEFAULT '',
 favorite INTEGER NOT NULL DEFAULT 0, share_token TEXT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX UX_Memory_Share ON Memory(share_token) WHERE share_token IS NOT NULL;
CREATE TABLE Photo(
 id INTEGER PRIMARY KEY AUTOINCREMENT, memory_id INTEGER NOT NULL REFERENCES Memory(id) ON DELETE CASCADE,
 data BLOB NOT NULL, mime TEXT NOT NULL CHECK(mime='image/jpeg'),
 digest TEXT NOT NULL, taken TEXT NULL, landmark_id INTEGER NULL REFERENCES Landmark(id),
 confirmed INTEGER NOT NULL DEFAULT 0, candidate TEXT NULL CHECK(candidate IS NULL OR json_valid(candidate)=1),
 uploaded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(memory_id,digest)
);
CREATE TABLE MemoryTag(
 memory_id INTEGER NOT NULL REFERENCES Memory(id) ON DELETE CASCADE, tag_id INTEGER NOT NULL REFERENCES Tag(id),
 PRIMARY KEY(memory_id,tag_id)
);
CREATE TABLE PhotoTag(
 photo_id INTEGER NOT NULL REFERENCES Photo(id) ON DELETE CASCADE, tag_id INTEGER NOT NULL REFERENCES Tag(id),
 PRIMARY KEY(photo_id,tag_id)
);
CREATE TABLE Album(
 id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL REFERENCES Account(id),
 name TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('theme','year','graduate')),
 cover_id INTEGER NULL REFERENCES Memory(id)
);
CREATE TABLE AlbumMemory(
 album_id INTEGER NOT NULL REFERENCES Album(id) ON DELETE CASCADE,
 memory_id INTEGER NOT NULL REFERENCES Memory(id) ON DELETE CASCADE,
 position INTEGER NOT NULL CHECK(position>0), PRIMARY KEY(album_id,memory_id)
);
CREATE TABLE LandmarkFavorite(
 owner_id INTEGER NOT NULL REFERENCES Account(id), landmark_id INTEGER NOT NULL REFERENCES Landmark(id),
 PRIMARY KEY(owner_id,landmark_id)
);
CREATE TABLE Achievement(
 id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE, author_id INTEGER NULL REFERENCES Account(id)
);
CREATE TABLE RuleVersion(
 id INTEGER PRIMARY KEY AUTOINCREMENT, achievement_id INTEGER NOT NULL REFERENCES Achievement(id),
 version INTEGER NOT NULL CHECK(version>0), name TEXT NOT NULL, description TEXT NOT NULL,
 icon TEXT NOT NULL, hidden INTEGER NOT NULL DEFAULT 0,
 kind TEXT NOT NULL CHECK(kind IN ('landmark','scene','places','campuses','memories','seasons','discovery','designer','combination')),
 threshold INTEGER NOT NULL CHECK(threshold BETWEEN 1 AND 1000),
 landmark_id INTEGER NULL REFERENCES Landmark(id), tag_id INTEGER NULL REFERENCES Tag(id),
 start_date TEXT NULL, end_date TEXT NULL, active INTEGER NOT NULL DEFAULT 1,
 CHECK(start_date IS NULL OR end_date IS NULL OR start_date<=end_date),
 CHECK((kind NOT IN ('landmark','combination') OR landmark_id IS NOT NULL) AND
       (kind NOT IN ('scene','combination') OR tag_id IS NOT NULL)),
 UNIQUE(achievement_id,version), UNIQUE(achievement_id,id)
);
CREATE UNIQUE INDEX UX_Rule_Active ON RuleVersion(achievement_id) WHERE active=1;
CREATE TABLE Unlock(
 id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL REFERENCES Account(id),
 achievement_id INTEGER NOT NULL REFERENCES Achievement(id), rule_id INTEGER NOT NULL REFERENCES RuleVersion(id),
 obtained_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, eligible INTEGER NOT NULL DEFAULT 1,
 UNIQUE(owner_id,achievement_id),
 FOREIGN KEY(achievement_id,rule_id) REFERENCES RuleVersion(achievement_id,id)
);
CREATE TABLE Evidence(
 unlock_id INTEGER NOT NULL REFERENCES Unlock(id) ON DELETE CASCADE,
 memory_id INTEGER NOT NULL REFERENCES Memory(id) ON DELETE CASCADE,
 PRIMARY KEY(unlock_id,memory_id)
);
CREATE TABLE PersonalBadge(
 id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL REFERENCES Account(id), name TEXT NOT NULL,
 description TEXT NOT NULL DEFAULT '', icon TEXT NOT NULL, happened TEXT NULL,
 memory_id INTEGER NULL REFERENCES Memory(id)
);
CREATE TABLE Proposal(
 id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL REFERENCES Account(id),
 kind TEXT NOT NULL CHECK(kind IN ('landmark','achievement','supplement')),
 title TEXT NOT NULL, payload TEXT NOT NULL CHECK(json_valid(payload)=1),
 image BLOB NULL, allow_public INTEGER NOT NULL DEFAULT 0, allow_reference INTEGER NOT NULL DEFAULT 0,
 status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected')),
 landmark_id INTEGER NULL REFERENCES Landmark(id), achievement_id INTEGER NULL REFERENCES Achievement(id),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE Review(
 id INTEGER PRIMARY KEY AUTOINCREMENT, proposal_id INTEGER NOT NULL UNIQUE REFERENCES Proposal(id),
 reviewer_id INTEGER NOT NULL REFERENCES Account(id), decision TEXT NOT NULL CHECK(decision IN ('approved','rejected')),
 reason TEXT NOT NULL DEFAULT '', reviewed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IX_Memory_Timeline ON Memory(owner_id,happened DESC,id DESC);
CREATE INDEX IX_Proposal_Queue ON Proposal(status,created_at,id);
ALTER TABLE Memory ADD COLUMN latitude REAL;
ALTER TABLE Memory ADD COLUMN longitude REAL CHECK (
    (latitude IS NULL AND longitude IS NULL) OR
    (latitude IS NOT NULL AND longitude IS NOT NULL AND latitude BETWEEN -90 AND 90
     AND longitude BETWEEN -180 AND 180));
ALTER TABLE Photo ADD COLUMN is_cover INTEGER NOT NULL DEFAULT 0 CHECK(is_cover IN (0,1));
CREATE UNIQUE INDEX UX_Photo_Cover ON Photo(memory_id) WHERE is_cover=1;
ALTER TABLE Account ADD COLUMN avatar_choice TEXT NOT NULL DEFAULT 'b' CHECK(avatar_choice IN ('a','b','c'));
ALTER TABLE Account ADD COLUMN avatar_image BLOB;
ALTER TABLE Account ADD COLUMN bio TEXT NOT NULL DEFAULT '';
CREATE TABLE MemoryPin(owner_id INTEGER PRIMARY KEY REFERENCES Account(id),
    memory_id INTEGER NOT NULL UNIQUE REFERENCES Memory(id) ON DELETE CASCADE);
CREATE TABLE CommunityPost(memory_id INTEGER PRIMARY KEY REFERENCES Memory(id) ON DELETE CASCADE,
    category TEXT NOT NULL CHECK(category IN ('daily','study','life')),
    published_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE AccountNoticeRead(account_id INTEGER NOT NULL REFERENCES Account(id) ON DELETE CASCADE,
    kind INTEGER NOT NULL CHECK(kind IN (1,2)), event_id INTEGER NOT NULL,
    PRIMARY KEY(account_id,kind,event_id));
CREATE VIEW v_public_landmark AS
SELECT l.id,l.name,c.name AS campus,l.category,l.location,l.description,l.season,l.source
FROM Landmark l JOIN Campus c ON c.id=l.campus_id;
CREATE VIEW v_account_notice AS
SELECT u.owner_id,1 AS kind,u.id AS event_id,u.obtained_at AS created_at,
    rv.name AS title,rv.description AS description,'earned' AS decision
FROM Unlock u JOIN RuleVersion rv ON rv.id=u.rule_id
UNION ALL
SELECT p.owner_id,2,rv.id,rv.reviewed_at,p.title,rv.reason,rv.decision
FROM Proposal p JOIN Review rv ON rv.proposal_id=p.id;
