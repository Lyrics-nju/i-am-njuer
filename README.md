<p align="center">
  <img src="static/art/identity/app-icon.png" width="88" height="88" alt="I am NJUer 应用图标">
</p>

<h1 align="center">I am NJUer</h1>

<p align="center">给南大学生和校友的校园纪念册</p>

<p align="center">
  <a href="https://i-am-njuer.zackcloud.workers.dev/"><strong>打开在线版</strong></a>
  · <a href="https://i-am-njuer.zackcloud.workers.dev/explore">校园图鉴</a>
  · <a href="https://i-am-njuer.zackcloud.workers.dev/njuers">@NJUers</a>
</p>

把照片、文字和校园地点写在同一页。日后可以沿着月份、相册和校园足迹翻回那一天，也可以把愿意公开的故事贴到 @NJUers。

校园图鉴和公开影像墙可直接浏览。登录后，点「今日记录」就能写第一篇手账。新记录默认仅自己可见。

## 产品预览

| 首页 | 今日记录 | 我的记忆 |
| --- | --- | --- |
| <img src="docs/screenshots/home.png" width="215" alt="四季主题首页和底部校园照片带"> | <img src="docs/screenshots/journal.png" width="215" alt="今日记录手账，左侧叠放相片，右上角为保存入口"> | <img src="docs/screenshots/memories.png" width="215" alt="记忆墙上的置顶照片、相片卡片和月份切换"> |

| 探索校园 | 成就柜 | @NJUers |
| --- | --- | --- |
| <img src="docs/screenshots/atlas.png" width="215" alt="校园图鉴的校区筛选和建筑实景照片"> | <img src="docs/screenshots/achievements.png" width="215" alt="木质成就柜中的插画徽章与达成进度"> | <img src="docs/screenshots/community.png" width="215" alt="公开影像墙上的校园明信片"> |

截图来自产品的手机视口，画面中的账号和记录为演示数据。

## 你可以用它做什么

- **写手账、翻回忆**　用文字和最多 6 张照片记录一天，补填日期、地点、心情和标签。记忆墙按月翻阅，可用关键词、地点和标签查找，也能通过「那一天」回看往年同日。
- **收藏、整理相册**　把喜欢的记忆放进收藏柜，将同一条记录加入不同相册，整理一学期的生活、年度回顾或毕业纪念册。记忆墙也可以置顶一条记录。
- **逛四个校区、打卡集徽章**　浏览鼓楼、仙林、浦口和苏州校区。添加照片时会逐张匹配已支持的校园地点，匹配结果直接填进地点字段，可手动调整。确认照片标注后才计入校园足迹和相应成就。目前支持汉口路校门、仙林校门、北大楼和杜厦图书馆。
- **分享故事、参与共创**　给朋友生成一条可撤回的记忆链接，或者把带照片的记录发布到 @NJUers。也可以投稿新地点、校园照片或成就点子，经审核后公开。
- **管理个人资料和通知**　设定昵称、简介和头像。成就解锁或投稿有审核结果时，可从右上角的通知入口查看。

## 开发与部署

在线版托管在 Cloudflare Workers。本机开发使用 Flask 和 Microsoft SQL Server。安装、数据库初始化、部署和回归测试见 [运行与部署指南](docs/运行与部署.md)。
