# I am NJUer · 我的南大四季记忆

I am NJUer 是给南京大学学生和校友用的校园纪念册。把一段文字、几张照片和校园地点记在同一页，之后可以沿着月份、地点和相册把那一天找回来。你也可以逛四个校区的图鉴，或者把愿意分享的相片贴到 @NJUers。

[打开在线版](https://i-am-njuer.zackcloud.workers.dev)

<img src="docs/screenshots/home.png" width="260" alt="四季徽章首页，底部展示自动滚动的校园照片带">

## 写下自己的南大时光

| 今日记录 | 我的记忆 | 收藏柜 |
| --- | --- | --- |
| <img src="docs/screenshots/journal.png" width="235" alt="今日记录手账，叠放两张相片，右上角是保存按钮"> | <img src="docs/screenshots/memories.png" width="235" alt="记忆墙上的置顶照片、可翻转相片和月份切换"> | <img src="docs/screenshots/collection.png" width="235" alt="木质收藏柜中的校园记忆"> |

- **今日记录**可以只写文字，也可以给一篇手账加最多 6 张照片并指定封面。经历日期支持补记，地点可手写、取当前位置或选择图鉴地标，还能加心情和标签。文字草稿能在同一个浏览器标签页恢复。
- **我的记忆**按经历月份排列。可以按关键词、地点或标签筛选，翻面看照片背后的文字，置顶一条记忆，或者用「那一天」找回往年同一天的记录。
- **收藏、相册与足迹**可以收藏单条记忆、将一条记忆加入多本相册，制作年度回顾或毕业纪念册，并查看确认过的校园地点。

## 逛校园、收成就、分享给同学

| 校园图鉴 | 地点详情 | @NJUers |
| --- | --- | --- |
| <img src="docs/screenshots/atlas.png" width="235" alt="探索校园，展示校区筛选和校园景观照片"> | <img src="docs/screenshots/landmark.png" width="235" alt="校园景观详情及在这里记录入口"> | <img src="docs/screenshots/community.png" width="235" alt="公开影像墙，显示四张校园明信片"> |

- **探索校园**收录鼓楼、仙林、浦口和苏州四个校区。可按校区、景观类型和关键词查找，打开地点照片与详情，也可以从地标直接开始一条记录。
- **照片识别与地标打卡**从保存后的记忆墙打开「识别地标并打卡」，浏览器会从照片推荐汉口路校门、仙林校门、北大楼、杜厦图书馆四处地标。用户确认打卡后记录才计入足迹和已有成就。匹配依据不足时可手动选择，识别过程在浏览器中完成。
- **成就柜**按记录、校园足迹和确认过的场景解锁。例如，同一景观在春、夏、秋、冬各有一份有效的照片记忆后，才会揭晓四季成就。每枚成就都能查看达成条件和证据。
- **@NJUers**是按校园日常、学习打卡和生活分享分类的公开影像墙。有照片的私人记忆可以由作者主动发布，之后也可以撤回。还可以单独创建一条持链接可看的分享，供指定的人打开。
- **校园共创**允许补充景观、照片、资料或新成就。审核通过后才会进入相应的公共版块。照片的展示授权和识别参考授权可以分别撤回。

## 通知和个人信息

| 成就柜 | 通知 | 个人信息 |
| --- | --- | --- |
| <img src="docs/screenshots/achievements.png" width="235" alt="木质成就柜展示徽章、达成状态和进度"> | <img src="docs/screenshots/notifications.png" width="235" alt="通知页面显示成就解锁和未读状态"> | <img src="docs/screenshots/profile.png" width="235" alt="个人信息页面显示昵称、简介和头像设置"> |

右上角铃铛查看成就解锁和共创审核结果，可筛选未读、打开对应内容或全部标为已读。点头像可修改昵称与简介，从三张手绘头像里选一个，也可上传自己的照片。

以上均为 Web 版在 393 × 852 手机视口的实机截图，记录与账号为演示数据。

## 运行与部署

项目由 Flask、Waitress、浏览器原生 HTML/CSS/JS 和 Microsoft SQL Server 组成。照片与记忆一起存入数据库，私人内容、公开发布和持链接访问各自检查访问权限。

### Windows 本机启动

安装 Python 3.11+、SQL Server 和 Microsoft ODBC Driver 18。默认使用 Windows 集成身份验证，初始化身份需能创建数据库和数据表。

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

打开 `http://127.0.0.1:8091` 即可注册。需要共创审核时，可以为自己的环境创建管理员。

```powershell
.venv\Scripts\python.exe seed.py --admin my-admin
```

### 公网部署

在线版运行在 Cloudflare Workers，沿用 Flask 页面、功能和静态素材。账号、记录和照片由独立的 SQLite Durable Object 保存。本机版仍使用 SQL Server，两个环境各有自己的数据。

部署文件位于 `deploy/cloudflare/`。在仓库根目录运行 `python deploy/cloudflare/build.py`，在 `.runtime/cloudflare-build` 生成 Wrangler 发布目录。已在 Cloudflare 配置 `NJU_SECRET` 的项目可从发布目录运行 `npx wrangler deploy` 更新。全新项目需要设置强随机的 `NJU_SECRET`，并使用新的 Worker 名称绑定独立资源。密钥保存在 Cloudflare 的 Secret 配置中。

如果希望自行托管 SQL Server 版本，可以部署到支持 Python 和 Microsoft ODBC Driver 18 的应用环境，并连接持久化的 SQL Server 数据库。[Azure App Service 的 Python 部署文档](https://learn.microsoft.com/en-us/azure/app-service/quickstart-python) · [Azure SQL Database 免费配额](https://learn.microsoft.com/en-us/azure/azure-sql/database/free-offer)

| 环境变量 | 用途 |
| --- | --- |
| `NJU_SQL` | SQL Server 的 ODBC 连接串，不带 `DATABASE`，云端连接使用加密。 |
| `NJU_DATABASE` | 应用数据库名，默认 `NJUMemories`。 |
| `NJU_SECRET` | 各实例共用的强随机会话密钥，写入平台的密钥配置。 |
| `NJU_SECURE_COOKIES` | HTTPS 环境设为 `1`。 |
| `NJU_HOST`、`PORT` | 容器场景可将监听地址设为 `0.0.0.0`，端口由托管平台提供。`NJU_PORT` 可覆盖 `PORT`。 |

云数据库已建好时，用迁移身份执行 `python seed.py --existing-database` 初始化架构和公共图鉴，应用启动命令为 `python run.py`。在反向代理启用 HTTPS，并为私有数据库保留持续备份。上线后用新账号验证注册、图片上传、重新登录后读取和公开发布。

### 验证

```powershell
.venv\Scripts\python.exe tests/verify.py
.venv\Scripts\python.exe tests/db_check.py
```

数据库专项测试需要建库、备份和恢复权限，会使用单独的测试数据库。网页回归会创建并清理测试账号。另见 [成就审核清单](docs/成就审核清单.md)。
