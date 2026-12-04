IF DB_ID(N'NJUMemories') IS NULL CREATE DATABASE NJUMemories;
GO
USE NJUMemories;
SET QUOTED_IDENTIFIER ON;
SET ANSI_NULLS ON;
GO
IF OBJECT_ID('dbo.Account') IS NULL
BEGIN
SET XACT_ABORT ON;
BEGIN TRAN;
CREATE TABLE Account(
 id int IDENTITY PRIMARY KEY, username nvarchar(40) NOT NULL UNIQUE,
 display_name nvarchar(60) NOT NULL, password_hash nvarchar(256) NOT NULL,
 role varchar(10) NOT NULL DEFAULT 'member' CHECK(role IN ('member','admin')),
 created_at datetime2 NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE TABLE Campus(id int IDENTITY PRIMARY KEY, name nvarchar(40) NOT NULL UNIQUE);
CREATE TABLE Landmark(
 id int IDENTITY PRIMARY KEY, campus_id int NOT NULL REFERENCES Campus(id),
 name nvarchar(80) NOT NULL, category nvarchar(30) NOT NULL DEFAULT N'建筑',
 location nvarchar(160) NOT NULL DEFAULT N'', description nvarchar(1800) NOT NULL,
 season nvarchar(40) NOT NULL DEFAULT N'', source nvarchar(300) NULL,
 contributor_id int NULL REFERENCES Account(id), UNIQUE(campus_id,name)
);
CREATE TABLE Tag(id int IDENTITY PRIMARY KEY, name nvarchar(40) NOT NULL UNIQUE, is_scene bit NOT NULL DEFAULT 0);
CREATE TABLE Memory(
 id int IDENTITY PRIMARY KEY, owner_id int NOT NULL REFERENCES Account(id),
 title nvarchar(100) NOT NULL DEFAULT N'', body nvarchar(4000) NOT NULL DEFAULT N'',
 happened date NULL, mood nvarchar(24) NOT NULL DEFAULT N'', location nvarchar(120) NOT NULL DEFAULT N'',
 favorite bit NOT NULL DEFAULT 0, share_token char(32) NULL,
 created_at datetime2 NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE UNIQUE INDEX UX_Memory_Share ON Memory(share_token) WHERE share_token IS NOT NULL;
CREATE TABLE Photo(
 id int IDENTITY PRIMARY KEY, memory_id int NOT NULL REFERENCES Memory(id) ON DELETE CASCADE,
 data varbinary(max) NOT NULL, mime varchar(16) NOT NULL CHECK(mime='image/jpeg'),
 digest char(64) NOT NULL, taken date NULL, landmark_id int NULL REFERENCES Landmark(id),
 confirmed bit NOT NULL DEFAULT 0, candidate nvarchar(1000) NULL CHECK(candidate IS NULL OR ISJSON(candidate)=1),
 uploaded_at datetime2 NOT NULL DEFAULT SYSUTCDATETIME(), UNIQUE(memory_id,digest)
);
CREATE TABLE MemoryTag(
 memory_id int NOT NULL REFERENCES Memory(id) ON DELETE CASCADE, tag_id int NOT NULL REFERENCES Tag(id),
 PRIMARY KEY(memory_id,tag_id)
);
CREATE TABLE PhotoTag(
 photo_id int NOT NULL REFERENCES Photo(id) ON DELETE CASCADE, tag_id int NOT NULL REFERENCES Tag(id),
 PRIMARY KEY(photo_id,tag_id)
);
CREATE TABLE Album(
 id int IDENTITY PRIMARY KEY, owner_id int NOT NULL REFERENCES Account(id),
 name nvarchar(100) NOT NULL, kind varchar(10) NOT NULL CHECK(kind IN ('theme','year','graduate')),
 cover_id int NULL REFERENCES Memory(id)
);
CREATE TABLE AlbumMemory(
 album_id int NOT NULL REFERENCES Album(id) ON DELETE CASCADE,
 memory_id int NOT NULL REFERENCES Memory(id) ON DELETE CASCADE,
 position int NOT NULL CHECK(position>0), PRIMARY KEY(album_id,memory_id)
);
CREATE TABLE LandmarkFavorite(
 owner_id int NOT NULL REFERENCES Account(id), landmark_id int NOT NULL REFERENCES Landmark(id),
 PRIMARY KEY(owner_id,landmark_id)
);
CREATE TABLE Achievement(
 id int IDENTITY PRIMARY KEY, code varchar(64) NOT NULL UNIQUE, author_id int NULL REFERENCES Account(id)
);
CREATE TABLE RuleVersion(
 id int IDENTITY PRIMARY KEY, achievement_id int NOT NULL REFERENCES Achievement(id),
 version int NOT NULL CHECK(version>0), name nvarchar(80) NOT NULL, description nvarchar(400) NOT NULL,
 icon nvarchar(12) NOT NULL, hidden bit NOT NULL DEFAULT 0,
 kind varchar(20) NOT NULL CHECK(kind IN ('landmark','scene','places','campuses','memories','seasons','discovery','designer','combination')),
 threshold int NOT NULL CHECK(threshold BETWEEN 1 AND 1000),
 landmark_id int NULL REFERENCES Landmark(id), tag_id int NULL REFERENCES Tag(id),
 start_date date NULL, end_date date NULL, active bit NOT NULL DEFAULT 1,
 CHECK(start_date IS NULL OR end_date IS NULL OR start_date<=end_date),
 CHECK((kind NOT IN ('landmark','combination') OR landmark_id IS NOT NULL) AND
       (kind NOT IN ('scene','combination') OR tag_id IS NOT NULL)),
 UNIQUE(achievement_id,version)
);
CREATE UNIQUE INDEX UX_Rule_Active ON RuleVersion(achievement_id) WHERE active=1;
CREATE TABLE Unlock(
 id int IDENTITY PRIMARY KEY, owner_id int NOT NULL REFERENCES Account(id),
 achievement_id int NOT NULL REFERENCES Achievement(id), rule_id int NOT NULL REFERENCES RuleVersion(id),
 obtained_at datetime2 NOT NULL DEFAULT SYSUTCDATETIME(), eligible bit NOT NULL DEFAULT 1,
 UNIQUE(owner_id,achievement_id)
);
CREATE TABLE Evidence(
 unlock_id int NOT NULL REFERENCES Unlock(id) ON DELETE CASCADE,
 memory_id int NOT NULL REFERENCES Memory(id) ON DELETE CASCADE,
 PRIMARY KEY(unlock_id,memory_id)
);
CREATE TABLE PersonalBadge(
 id int IDENTITY PRIMARY KEY, owner_id int NOT NULL REFERENCES Account(id), name nvarchar(80) NOT NULL,
 description nvarchar(400) NOT NULL DEFAULT N'', icon nvarchar(12) NOT NULL, happened date NULL,
 memory_id int NULL REFERENCES Memory(id)
);
CREATE TABLE Proposal(
 id int IDENTITY PRIMARY KEY, owner_id int NOT NULL REFERENCES Account(id),
 kind varchar(12) NOT NULL CHECK(kind IN ('landmark','achievement','supplement')),
 title nvarchar(80) NOT NULL, payload nvarchar(3000) NOT NULL CHECK(ISJSON(payload)=1),
 image varbinary(max) NULL, allow_public bit NOT NULL DEFAULT 0, allow_reference bit NOT NULL DEFAULT 0,
 status varchar(10) NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected')),
 landmark_id int NULL REFERENCES Landmark(id), achievement_id int NULL REFERENCES Achievement(id),
 created_at datetime2 NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE TABLE Review(
 id int IDENTITY PRIMARY KEY, proposal_id int NOT NULL UNIQUE REFERENCES Proposal(id),
 reviewer_id int NOT NULL REFERENCES Account(id), decision varchar(10) NOT NULL CHECK(decision IN ('approved','rejected')),
 reason nvarchar(400) NOT NULL DEFAULT N'', reviewed_at datetime2 NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE INDEX IX_Memory_Timeline ON Memory(owner_id,happened DESC,id DESC) INCLUDE(title,favorite,mood,location);
CREATE INDEX IX_Proposal_Queue ON Proposal(status,created_at,id) INCLUDE(kind,title,owner_id);
COMMIT;
END;
GO
IF COL_LENGTH('dbo.Memory','latitude') IS NULL
    ALTER TABLE dbo.Memory ADD latitude decimal(9,6) NULL, longitude decimal(9,6) NULL;
GO
IF OBJECT_ID('dbo.CK_Memory_Coordinates','C') IS NULL
    ALTER TABLE dbo.Memory ADD CONSTRAINT CK_Memory_Coordinates CHECK (
        (latitude IS NULL AND longitude IS NULL) OR
        (latitude IS NOT NULL AND longitude IS NOT NULL
         AND latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)
    );
GO
CREATE OR ALTER VIEW dbo.v_my_memory AS
SELECT id,title,body,happened,mood,location,favorite,created_at,latitude,longitude FROM dbo.Memory
WHERE owner_id=TRY_CONVERT(int,SESSION_CONTEXT(N'account_id'));
GO
CREATE OR ALTER VIEW dbo.v_public_landmark AS
SELECT l.id,l.name,c.name AS campus,l.category,l.location,l.description,l.season,l.source
FROM dbo.Landmark l JOIN dbo.Campus c ON c.id=l.campus_id;
GO
CREATE OR ALTER VIEW dbo.v_review_queue AS
SELECT id,owner_id,kind,title,created_at FROM dbo.Proposal WHERE status='pending'
AND EXISTS (SELECT 1 FROM dbo.Account WHERE role='admin' AND id=TRY_CONVERT(int,SESSION_CONTEXT(N'account_id')));
GO

IF NOT EXISTS (SELECT 1 FROM sys.key_constraints WHERE name='UQ_RuleVersion_Identity')
    ALTER TABLE dbo.RuleVersion ADD CONSTRAINT UQ_RuleVersion_Identity UNIQUE(achievement_id,id);
IF NOT EXISTS (SELECT 1 FROM sys.foreign_keys WHERE name='FK_Unlock_RuleIdentity')
    ALTER TABLE dbo.Unlock WITH CHECK ADD CONSTRAINT FK_Unlock_RuleIdentity
        FOREIGN KEY(achievement_id,rule_id) REFERENCES dbo.RuleVersion(achievement_id,id);
GO
SET QUOTED_IDENTIFIER ON;
SET ANSI_NULLS ON;
GO
IF COL_LENGTH('dbo.Photo','is_cover') IS NULL
BEGIN
    ALTER TABLE dbo.Photo ADD is_cover bit NOT NULL CONSTRAINT DF_Photo_Cover DEFAULT 0;
END;
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID('dbo.Photo') AND name='UX_Photo_Cover')
    CREATE UNIQUE INDEX UX_Photo_Cover ON dbo.Photo(memory_id) WHERE is_cover=1;
GO
IF OBJECT_ID('dbo.MemoryPin') IS NULL
    CREATE TABLE dbo.MemoryPin (
        owner_id int PRIMARY KEY REFERENCES dbo.Account(id),
        memory_id int NOT NULL UNIQUE REFERENCES dbo.Memory(id) ON DELETE CASCADE
    );
GO
IF OBJECT_ID('dbo.CommunityPost') IS NULL
    CREATE TABLE dbo.CommunityPost (
        memory_id int PRIMARY KEY REFERENCES dbo.Memory(id) ON DELETE CASCADE,
        category varchar(12) NOT NULL CHECK (category IN ('daily','study','life')),
        published_at datetime2 NOT NULL DEFAULT SYSUTCDATETIME()
    );
GO
IF COL_LENGTH('dbo.Account','avatar_choice') IS NULL
    ALTER TABLE dbo.Account ADD
        avatar_choice char(1) NOT NULL CONSTRAINT DF_Account_AvatarChoice DEFAULT 'b',
        avatar_image varbinary(max) NULL,
        bio nvarchar(180) NOT NULL CONSTRAINT DF_Account_Bio DEFAULT N'';
GO
IF OBJECT_ID('dbo.CK_Account_AvatarChoice','C') IS NULL
    ALTER TABLE dbo.Account ADD CONSTRAINT CK_Account_AvatarChoice CHECK (avatar_choice IN ('a','b','c'));
GO
IF OBJECT_ID('dbo.AccountNoticeRead') IS NULL
    CREATE TABLE dbo.AccountNoticeRead (
        account_id int NOT NULL REFERENCES dbo.Account(id) ON DELETE CASCADE,
        kind tinyint NOT NULL CHECK (kind IN (1,2)),
        event_id int NOT NULL,
        PRIMARY KEY (account_id,kind,event_id)
    );
GO
CREATE OR ALTER VIEW dbo.v_account_notice AS
SELECT u.owner_id,CONVERT(tinyint,1) AS kind,u.id AS event_id,u.obtained_at AS created_at,
       rv.name AS title,CONVERT(nvarchar(400),rv.description) AS description,
       CONVERT(varchar(10),'earned') AS decision
FROM dbo.Unlock u JOIN dbo.RuleVersion rv ON rv.id=u.rule_id
UNION ALL
SELECT p.owner_id,CONVERT(tinyint,2),rv.id,rv.reviewed_at,p.title,rv.reason,rv.decision
FROM dbo.Proposal p JOIN dbo.Review rv ON rv.proposal_id=p.id;
GO
