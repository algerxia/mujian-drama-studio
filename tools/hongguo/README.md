# 红果短剧爆款采集器

一条可重复运行的红果短剧爆款研究流水线：

1. **抓榜单**：用 [openhongguo](https://github.com/beilunyang/openhongguo)（非官方 Node.js SDK，匿名设备、无需登录）读取红果短剧 App 的排行榜与短剧详情；
2. **下视频**：从红果短剧官方网页（hongguoduanju.com）下载头部样本前几集的完整 360p MP4；
3. **转文案**：用火山方舟音频理解模型把视频音轨转写为中文对白/旁白；
4. **分析爆款要素**：逐部抽取开场钩子、金手指、冲突、卡点、公式等结构化要素，再汇总成报告。

## 环境要求

- Node.js 20+
- `ffmpeg` / `ffprobe` 在 PATH 中（抽音频、校验视频时长）
- `.env` 中配置 `ARK_API_KEY`（以及可选的 `ARK_BASE_URL`、`ARK_MODEL`），用于语音转写和文本分析
- 首次运行安装依赖：`npm --prefix tools/hongguo install`

## 用法

```powershell
cd D:\code\短剧创作平台

# 1) 抓榜单与短剧详情（写入 data/hongguo/）
node tools/hongguo/crawl_hot.mjs

# 2) 下载视频：默认全站热播榜 Top 30 + 真人剧热播榜 Top 10，每部前 5 集
node tools/hongguo/download_videos.mjs

# 3) 把已下载视频转写为文案（有缓存，可断点续跑）
node tools/hongguo/transcribe_videos.mjs --concurrency 4

# 4) 分析爆款要素并生成报告
node tools/hongguo/analyze_hits.mjs
```

常用参数：

```powershell
# 只重抓榜单
node tools/hongguo/crawl_hot.mjs --refresh

# 扩大样本（例如热播榜 Top 50、每部前 5 集）
node tools/hongguo/download_videos.mjs --top 50 --human-top 10 --episodes 5

# 只补缺集 / 忽略详情页可看集数波动
node tools/hongguo/download_videos.mjs --detail-retries 4

# 强制重下、重转、重分析
node tools/hongguo/download_videos.mjs --refresh
node tools/hongguo/transcribe_videos.mjs --refresh
node tools/hongguo/analyze_hits.mjs --refresh

# 小批量试跑
node tools/hongguo/download_videos.mjs --top 3 --human-top 0 --episodes 2
node tools/hongguo/transcribe_videos.mjs --limit 4
```

### 视频下载说明

- 下载地址来自官方网页播放器接口 `fallback-play-info`，返回的是**完整可播放的 360p MP4（含音轨）**，不是 10 秒预览。
- 官方网页对匿名访客开放的「前几集」数量会波动（常见 3/5/8/10 集）。脚本默认会把详情页多取几次并选 `vid_list` 最长的结果，尽量拿到前 5 集；`--detail-retries` 可以再调大。
- 视频清单会合并历史记录，重复运行只补缺集，不会丢掉上一轮已下载的记录。
- 当前默认样本 37 部 × 5 集约 1.4 GB。请按需调整 `--top` / `--episodes`，不要无节制抓取。

## 抓取的榜单

| 频道 | 榜单 | 接口 content / board |
| --- | --- | --- |
| 全部 | 热播榜 | `all` / `ranklist_hot_play_sc` |
| 全部 | 推荐榜 | `all` / `ranklist_hot_sc` |
| 全部 | 热搜榜 | `all` / `ranklist_hot_search_sc` |
| 全部 | 新剧榜 | `all` / `ranklist_new_rank_sc` |
| 全部 | 必看榜 | `all` / `ranklist_must_watch` |
| 全部 | 收藏榜 | `all` / `ranklist_followed` |
| 全部 | 追更榜 | `all` / `ranklist_chase_update` |
| 真人剧 | 热播榜 | `human` / `human_hot_play` |
| 漫剧 | 热播榜 | `comic_series_rank` / `comic_series_hot_play` |
| AI剧 | 热播榜 | `ai_playlet` / `ai_playlet_hot_play` |
| 系列剧 | 推荐榜 | `series_album` / `series_album_hot_sc` |

每个榜单最多抓 10 页（约 100 条，含「平台推荐」行）。想增减榜单，改 `crawl_hot.mjs` 顶部的 `CHARTS` 数组即可。

## 输出文件（`data/hongguo/`）

| 文件 | 内容 |
| --- | --- |
| `hot_dramas.json` / `hot_dramas.csv` | 去重后的短剧明细：热度、播放量、追剧数、评分、题材、演员/角色、简介、原著、榜单名次 |
| `chart_entries.csv` | 榜单条目表，一行 = 一部剧在一个榜单上的一行 |
| `raw_charts.json` | 各榜单原始抓取结果 |
| `hot_dramas_report.md` | 榜单分析报告（全站/分类热播榜、类型与题材分布、多榜在榜） |
| `videos/<series_id>/epXX_<vid>.mp4` | 下载的视频（360p 完整 MP4） |
| `videos_manifest.json` / `.csv` | 视频清单：剧名、集数、vid、时长、字节数、文件路径、来源 |
| `audio/<series_id>/epXX.mp3` | 从视频抽出的 16k 单声道音频 |
| `transcripts/<series_id>/epXX.json` / `transcript.md` | 每集转写结果 / 单剧合并文案 |
| `transcripts.json` / `transcripts.csv` | 全部短剧的转写文案 |
| `hit_elements/analysis.json` / `.csv` | 每部剧的结构化爆款要素（开场钩子、金手指、冲突、卡点、公式、金句等） |
| `hit_elements/synthesis.json` | 跨剧综合归纳 |
| `hot_elements_report.md` | 爆款要素分析报告 |

主要字段：

- `heat`：红果热度值原始数字；`heat_display`：App 展示文案（如 `9973万热度`）
- `play_count`：总播放量；`follow_count`：追剧/关注数
- `rating_value`：评分（部分剧无评分）
- `tags`：题材标签；`cast`：演员（真人剧）或角色（漫剧）
- `best_hot_rank`：在「全部·热播榜」中的名次（去掉平台推荐行后的实际名次）
- `charts`：该剧在各榜单上的名次与榜单分值
- `duration_seconds`：每集视频时长；`videos_manifest.json` 里还记录 `media` 和来源 URL

## 说明与免责声明

- 榜单和热度是抓取时刻的快照，会随时间变化；不同次抓取之间可能有小幅波动。
- 「平台推荐」行（`promoted`）不计入实际名次，在表格中会被过滤，但保留在 `raw_charts.json` 和 `chart_entries.csv` 里。
- 语音转写是自动识别，可能有同音字、漏句、说话人归属错误；引用台词前请回看原视频核对。
- 视频只抓官方网页匿名可看的前几集（360p），不是完整季；样本来自头部榜单，没有低播放对照组，分析结论只适合作为选题与写法参考，不能当作严格因果结论。
- 数据与视频仅用于个人学习、选题和创作研究，**不作为商用**，不批量传播或搬运原剧内容；请遵守平台条款与版权要求。
