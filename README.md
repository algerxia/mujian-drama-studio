# 幕间 · 开源短剧创作平台

把一本小说扔进来，系统会把它变成一个"世界网络"（人物、地点、时间、组织、物品、事件与关系），并以此为基础生成导演级剧本、分镜、分镜图、带音轨的 AI 视频和成片。

全链路开源、自托管，云端模型按需调用、可切换本地模型：

- **关系型数据库 PostgreSQL**：小说、章节、实体、事实、事件、项目、剧本、分镜、任务与媒体记录
- **图数据库 Neo4j**：一部小说 = 一个世界网络（实体—关系—事件—章节-时间线）
- **向量库 Qdrant**：原文分块语义检索（bge-m3，1024 维）
- **对象存储 MinIO**：图片/视频/音频/成片统一落桶，`/media` 代理读取
- **剧本/分镜/小说/提示词 LLM**：Mobook OpenAI 兼容网关（默认 `deepseek-v4-flash`，多模态输入；当前也用于本地抽取失败时的兜底），未配置 Key 时回退本地 Ollama `qwen3:4b`
- **出图**：支持 Midjourney（DeepWhite，`image_provider=midjourney`，当前工作区已启用）、火山方舟 Seedream 5.0 flash（代码默认）、本地 ComfyUI SDXL
- **视频/声音**：默认 RunningHub HappyWan Standard 参考生视频 480p（一次生成 2–45 秒，多分镜合并、音轨随视频生成）；备选 Seedance（方舟）、即梦视频 3.0、本机 Wan2.2
- **后期**：FFmpeg 拼接、字幕烧录、SRT 输出（不再生成 TTS 配音）
- **前端**：React 19 + Vite（暗色工作台）

## 架构

```
                ┌──────────────────────────────┐
                │  React 前端 (dist)            │
                │  http://localhost:8088        │
                └──────────────┬───────────────┘
                               │ /api  /media
                ┌──────────────▼───────────────┐
                │  FastAPI 后端 (Docker)        │
                │  小说/图谱/剧本/媒体/任务      │
                └───┬──────────┬───────┬───────┐
                    │          │       │
          ┌─────────▼──┐ ┌─────▼────┐ ┌▼──────────┐
          │ PostgreSQL │ │  Neo4j   │ │  Qdrant   │
          │ 业务数据    │ │ 世界关系网│ │ 语义向量   │
          └────────────┘ └──────────┘ └───────────┘
                    │          │       │
          ┌─────────▼──────────▼───────▼───────────┐
          │ MinIO 对象存储（媒体文件，/media 代理） │
          └────────────────────────────────────────┘
                               │
        ┌──────────────────────┼──────────────────────┐
        ▼                      ▼                      ▼
  ┌──────────┐          ┌────────────┐          ┌──────────────────────┐
  │ Ollama   │          │  ComfyUI   │          │ 火山方舟 / RunningHub │
  │ qwen3:4b │          │ SDXL/Wan2.2│          │ 剧本/出图/视频(含音轨) │
  │ bge-m3   │          │  :8188     │          │                      │
  └──────────┘          └────────────┘          └──────────────────────┘
```

## 数据模型

**PostgreSQL 表**：`novels`、`chapters`、`chunks`、`entities`、`facts`、`events`、`projects`、`episodes`、`scenes`、`shots`、`media_assets`、`jobs`、`settings`。

`novels` 新增 `source_novel_ids` 与 `generation_meta`（JSON）字段，用于记录原创融合生成器的来源、目标字数、原创度检查、章节规划和写作技能来源；上传的普通小说这两列为空。`episodes` 新增 `cinematic_prompts`（JSON）字段，保存按镜头组生成的导演级多图参考提示词。

**Neo4j 图**（每本小说独立世界，节点都带 `novelId`）：

- 节点：`Novel`、`Chapter`、`Event`、`Entity`（再细分为 `Character` / `Location` / `Time` / `Organization` / `Item` / `Faction`）
- 关系：`HAS_CHAPTER`、`HAS_ENTITY`、`HAS_EVENT`、`APPEARS_IN`、`RELATES_TO {type, description}`、`IN_CHAPTER`、`OCCURS_AT`、`OCCURS_DURING`、`PARTICIPATES_IN`、`NEXT`（事件时间线）

**Qdrant**：每本小说一个独立 collection，命名 `novel_chunks__<novel_id>`；每个分块仍带 `novel_id`、`chapter_id`、`chapter_index`、`chapter_title`、`text`。检索只访问当前小说的 collection，并再做一次 `novel_id` payload 过滤。旧版本的单集合 `novel_chunks` 可通过 `python -m app.vector` 迁移拆分（迁移后确认无残留再删除旧集合）。

## 目录结构

```
短剧创作平台/
├─ docker-compose.yml        # Postgres / Neo4j / Qdrant / MinIO / API
├─ server/                   # FastAPI 后端
│  ├─ Dockerfile
│  ├─ requirements.txt
│  └─ app/
│     ├─ main.py             # 所有 REST API + 静态前端托管
│     ├─ models.py           # SQLAlchemy 表模型
│     ├─ chunker.py          # 分章 / 分块 / 文件解析
│     ├─ extractor.py        # LLM 世界观抽取 + JSON 容错
│     ├─ ingest.py           # 导入流水线（向量化 + 抽取 + 写图）
│     ├─ vector.py           # Qdrant 每本小说独立 collection 读写/迁移
│     ├─ graph.py            # Neo4j 按 novelId 隔离读写
│     ├─ retrieval.py        # 剧本前检索：图谱 + 前集 + 向量原文
│     ├─ script_gen.py       # 剧本 / 分镜生成 / 技能审查
│     ├─ cinematic_prompts.py # 导演级多图参考提示词（@图参考 / 多时间段）
│     ├─ story_skills.py     # 《故事》+短剧编剧分享内化的 26 项短剧创作技能卡
│     ├─ novel_skills.py     # 《小说写作：叙事技巧指南》内化的 21 项长篇写作技能卡
│     ├─ novel_generator.py  # 多本小说抽象融合 → 原创长篇小说生成器
│     ├─ isolation_audit.py  # 小说/剧本在向量、关系、图三层的数据隔离巡检
│     ├─ media_service.py    # 出图 / 视频 / 多镜头合并 / 合成
│     ├─ storage.py          # MinIO 对象存储
│     ├─ runninghub.py       # RunningHub HappyWan 客户端
│     ├─ seedance.py         # 火山 Seedance 客户端
│     ├─ comfy.py            # ComfyUI API 客户端
│     ├─ workflows.py        # SDXL 与 Wan2.2 工作流
│     ├─ jobs.py             # 后台任务
│     ├─ llm.py              # Ollama 对话与向量
│     └─ runtime.py          # 运行时设置
├─ tts_service/app.py        # Qwen3-TTS sidecar
├─ scripts/
│  ├─ start_all.ps1          # 一键启动
│  ├─ start_comfyui.ps1
│  ├─ start_tts.ps1 / setup_tts.ps1
│  └─ smoke_*.py             # 端到端冒烟测试
├─ tools/hongguo/            # 红果短剧爆款榜单采集器（Node + openhongguo）
├─ samples/长夜有灯.txt       # 原创示例小说
└─ src/                      # React 前端
```

## 快速开始

### 0. 前置条件

- Windows + Docker Desktop（WSL2 后端）
- RTX 4090 Laptop 16GB（其他 ≥12GB 卡需自行调小画布），本机已装 ComfyUI、Ollama、miniconda（Python 3.12 + GPU PyTorch）
- 本机模型文件：
  - `D:\ComfyUI\models\checkpoints\sd_xl_base_1.0.safetensors`
  - `D:\ComfyUI\models\diffusion_models\wan2.2_ti2v_5B_fp16.safetensors`
  - `D:\ComfyUI\models\text_encoders\umt5_xxl_fp8_e4m3fn_scaled.safetensors`
  - `D:\ComfyUI\models\vae\wan2.2_vae.safetensors`
- Ollama 模型：`qwen3:4b`、`bge-m3`
- 角色固定音色默认使用 **RunningHub Qwen3 TTS 声音设计**（按文字描述定制音色）；也保留 `qwen-audio-3.1-tts-flash`（69 个系统音色）和本地 `Qwen3-TTS` sidecar 作为备用。成片对白/环境声仍由视频模型生成。

### 1. 一键启动

```powershell
cd D:\code\短剧创作平台
powershell -ExecutionPolicy Bypass -File scripts\start_all.ps1
```

它会：
1. `docker compose up -d --build` 启动 Postgres / Neo4j / Qdrant / MinIO / API
2. 新窗口启动 ComfyUI（`http://127.0.0.1:8188`，本地备选视频/出图需要）
3. 角色音色默认走 RunningHub TTS；本地 Qwen3-TTS sidecar（8099）仅在无 RunningHub Key 或 `tts_provider=local` 时手动启动

确认 Ollama 在 `11434` 端口运行（本机已作为服务运行）。

### 2. 打开平台

- 平台：http://localhost:8088
- Neo4j Browser：http://127.0.0.1:17474 （`neo4j` / `drama_password`）
- Qdrant 控制台：http://127.0.0.1:16333/dashboard
- MinIO 控制台：http://127.0.0.1:19001 （`drama_minio` / `drama_minio_password`）

## 数据隔离

**原则：一部小说 = 一个独立的检索/世界观库；一个短剧项目 = 一套独立的剧本/分镜/素材库。**

- **向量库（Qdrant）**：每本小说一个物理 collection `novel_chunks__<novel_id>`，写入必须带 `novel_id`；检索只查当前小说 collection，再叠加 payload 过滤。重新导入一本书时只重置该书 collection，不影响其他小说。
- **图库（Neo4j）**：每本小说一个 `novelId` 命名空间；Novel、Chapter、Entity、Event、Project、Asset 节点及其关系都带归属，所有读写按 `novelId` 约束，素材挂接也会校验实体属于项目所属小说。当前使用 Neo4j Community，单实例只有一个物理数据库，因此这里是**逻辑命名空间隔离**；如果要“一本小说一个物理 Neo4j database”，需要 Neo4j Enterprise 或为每本小说启动独立实例。
- **关系库（PostgreSQL）**：小说数据按 `novel_id`、项目数据按 `project_id` 归属；剧本生成、分集、场景、镜头、素材和媒体都按当前项目 ID 查询。场景、镜头、素材、媒体和任务会额外校验 episode/scene/shot/project/novel 的交叉归属，拒绝把 A 剧本的镜头、素材或镜头组混进 B 项目。
- **检索/生成上下文**：剧本检索只用当前项目的 `novel_id`，前集上下文只取同一 `project_id` 的历史分集；不跨小说、不跨项目。
- **隔离巡检**：`GET /api/isolation/audit` 或 `docker exec -e PYTHONPATH=/app drama_api python -m app.isolation_audit`，检查 Qdrant collection/payload、Neo4j 跨小说边、PostgreSQL 场景/镜头/素材/媒体/任务的跨库引用。系统设置页也提供「数据隔离检查」按钮。当前巡检结果：全部通过。
- **物理隔离边界**：Qdrant 已做到一本小说一个 collection；PostgreSQL 和 Neo4j Community 当前是单库内强命名空间隔离。若要求每本小说各自一个物理数据库/实例，需要额外的部署编排，不能只靠应用过滤实现。

## 使用流程

1. **小说书库 → 导入小说**：上传单个 txt/md/pdf、**批量导入多个 txt/md/pdf**，或粘贴文本。批量导入以文件名作为书名、作者批量共用；每个文件各自创建独立小说和后台任务，单个文件失败不会中断其他文件。自动识别 UTF-8 / GBK / GB18030 / Big5 / UTF-16（含无 BOM）等常见文本编码，并清理 NUL 等控制字符，避免 PostgreSQL 写入报错。快速模式只抽取前 3 章用于试跑；完整模式处理所有章节（长耗时）。
2. **小说生成器（可选）**：选择一本或多本参考小说 → 设定目标字数（默认 100,000）→ 生成原创融合长篇；只借鉴类型、结构、节奏、人物功能、冲突模式与母题，不复用来源书名/人物/地名/原句。适合先用来源小说提取可迁移结构，再生成新的原创长篇。
3. **世界观页**：查看人物、地点/时间/组织/物品、事件时间线、Neo4j 关系图谱（可点击节点看关联）、语义检索、原文。
4. **开始改编**：从小说页创建短剧项目（默认竖屏 9:16，3 集，每集 120s，可在项目页调整；行业常用首集 1–3 分钟、8–15 个分镜）。新建项目默认勾选**自动切分集数**：按知识图谱的爽点/冲突权重，每章最多保留 1–2 个高冲突节拍，过滤低价值铺垫与心理描写；再按压缩后的节拍把相邻章节打包成 40–60 秒可变时长的单集，不按字数均摊。方案保存到 `projects.episode_plan`，生成第 N 集时自动采用该集计划时长，并把计划内的高冲突节拍注入剧本提示词。接口：`GET /api/novels/{id}/auto-plan`；`POST /api/projects` 支持 `auto_plan`。
5. **制作台 → 生成第 N 集剧本**：系统检索世界观图谱、事件时间线、前几集梗概和向量原文，生成剧本场景、对白和分镜镜头；可附加要求。图谱事件与关系会附带**爽点标签**（当众羞辱/身份曝光/护亲救急/重生打脸/绝境反转/悬疑揭秘等）和 **1–10 冲突权重**；检索时生成“爽点/高冲突优先池”，剧本提示词会优先抽取权重 8–10 的节点做本集冲突、打脸、反转或护亲节拍，权重 1–3 只做动机和关系铺垫，必要时允许重组时间线。
   - 剧本生成后会自动分析需要哪些**角色 / 场景 / 道具**，从知识图谱实体资料里取描述，写入项目素材库（`story_assets` 表）。
   - 进入**素材库** tab：可逐个或一键生成设定卡。为节省出图费用，同一素材的多个视角**一次生成在一张图里**：角色底模 = 一张 2×2 四视图（人脸 + 正/侧/背全身）；角色服装 = 一张 2×2 四视图（人脸 + 正/侧/背全身）；场景 = 一张 2×2 多视角总图；道具 = 一张 2×2 多视角总图。不再为每个视角分别调用一次生图。
   - 后续参考图从总图裁格复用：脸部裁格用于锁脸，服装正面裁格用于锁服装，场景主视角/外景裁格用于锁场景，道具正面裁格用于锁道具。裁图只做本地裁剪，不增加出图成本。每重新生成一次会换随机种子，避免卡在同一张坏图。
   - 素材库生成失败时会标记 `failed`，可单独重试；全片「一键制作整集」也会先自动补齐缺失素材。

### 创作技能：把《故事》和短剧方法内化为平台能力

- 平台内置 26 项创作技能卡，方法论提炼自罗伯特·麦基《故事：材质、结构、风格和银幕剧作的原理》，以及平台整理的短剧编剧创作分享，并转译为竖屏短剧可执行规则（不保存原文摘录）；包括：控制性理念、故事脊椎、触发事件、目标与对抗、预期落差/递进纠葛、场景价值转折、节拍、危机/高潮/收束、压力下的真实性格、人物弧光、对抗力量、铺垫回收、信息揭示、潜台词、展示而非告知、叙事问题、改编核心因果、竖屏短剧转译、类型契约，以及本次新增的**短剧情绪引擎、原创三要素、改编三融（融梗/融剧/融热度）、改编口诀（一阶二拆三细分，抽支打主扩人物）、改稿五问、九宫格创作法**。
- 技能按阶段选择：剧本生成和技能审查都使用全部 26 项（此前剧本只用 23 项，缺“节拍：动作—反应 / 展示而非告知 / 类型契约”三张卡，导致审查和生成标准错位），分镜拆解注入 10 项（镜头/节拍/视觉/悬念/短剧转译/情绪节奏）。API：`GET /api/skills`；运行时设置 `story_skills_enabled` 可关闭注入。
- 前端新增「创作技能」页；系统设置中可开关「注入创作技能」；制作台「技能审查」按钮调用 `POST /api/projects/{id}/episodes/{n}/review`，只返回结构化诊断（评分、问题、对应技能、改法），不改写剧本；审查弹窗里的「按审查意见重写…」会把当前剧本和问题一起带入重写。审查是一次强模型调用，可能耗时约 1–2 分钟。
- 制作台「生成/重新生成第 N 集剧本」弹窗的「额外要求」会自动填充：`GET /api/projects/{id}/script-extra?episode_number=N` 会结合本集自动分集计划（高冲突节拍与目标时长）、前几集梗概/结尾钩子和全部 26 张创作技能卡，综合成针对本集的可执行要求；仍可手动编辑或点「重新综合」。审查改写流程继续优先使用审查意见，不会被自动综合覆盖。
- 第一集生成弹窗新增**开场钩子方式**选择（仅第 1 集可选）：自动、序章式·世界先立（参考片结构）、危机倒叙、重生/穿越睁眼、公共事件群像、异象/神秘物件。选择会同时进入额外要求综合、剧本提示词和分镜提示词；其中「序章式」允许最多 2 句第一人称画外音和 1 场闪回，「重生/穿越睁眼」允许最多 1 句画外音。画外音必须写成场景对白中 character 为「画外音」的台词，媒体视频提示词会按情况放行画外音、不对口型；角色本人内心OS可少量标记为 kind=inner（最多2句/集，画外音、不对口型，不替代现场对白）；其他情况禁止杂项旁白。接口：`POST /api/projects/{id}/script` 支持 `opening_hook`，`GET /api/projects/{id}/script-extra` 支持同一参数。
- 技能库、工作台提示、生成提示词和审查提示词共用 `server/app/story_skills.py` 中的同一套规则，避免不同阶段口径不一致。

### 小说生成器：多来源抽象融合的原创长篇

- 平台内置 21 项长篇写作技能，方法论提炼自珍妮特·伯罗薇、伊丽莎白·斯塔基-弗伦奇《小说写作：叙事技巧指南（第十版）》，平台化转译为可直接执行的长篇生成规则（不保存原文摘录）；覆盖写作过程、展现与讲述、细节、语态与节奏、人物多通道/矛盾/意志/变化/群体、背景与时间、冲突危机结局、故事与情节、长篇结构、类型契约、视角与一致性、文化挪用、象征、修改与主题、原创化融合。技能在「创作技能 → 长篇小说技能」查看，API：`GET /api/novel-skills`。
- **生成链路**：来源分析（每本提取抽象叙事 DNA）→ 故事圣经（新书名、世界、人物、主线/支线/结局）→ 分批章节大纲（默认约 40 章）→ 逐章写作（每章目标约 3,000 字，带前情、章节大纲、禁用专名与写作技能）→ 原创度检查 → 保存小说并向量化；可选做完整世界观抽取。
- **默认目标 100,000 字，不设字数上限**；可在生成器页填任意更大的目标，章节数按 `目标字数 / 2,500` 自动规划（不封顶），每章目标约为均摊字数的 1.2 倍。字数越大，章数、耗时和模型消耗都会相应增加；任务在后台运行，可离开页面，任务队列可查看进度。
- **原创化防复制机制**：来源分析只输出类型/节奏/结构功能/人物原型/冲突/母题；故事圣经、章节大纲和正文都带有禁用专名表（来源书名、作者名、人物名、地名、组织名、物品名和来源分析提取的专名），并强制重新设计世界、人物、事件、关系和结局。生成后用 32 字 n-gram 与全部来源文本做重合检查，结果写入 `generation_meta.originality`。点击「原创小说生成」后，结果页会显示来源长片段重合率。
- **版权边界**：该机制的目标是避免复用受保护的具体表达，不保证法律意义下的“零风险”；使用来源小说前应确认你有权将其用于衍生创作，正式出版/商用前仍需做版权审核。平台只把来源作为抽象结构参考，不提供同人续写或逐句改写。
- API：`POST /api/novels/generate`（JSON：`source_novel_ids`、`target_chars`、`chapter_count`、`title`、`author`、`genre`、`premise`、`extra_prompt`、`auto_analyze`），任务类型 `generate_novel`；`GET /api/novel-skills`。

### 剧本与分镜：导演/编剧级约束

- 剧本/分镜/小说/导演提示词默认使用 **Mobook** 网关的 `deepseek-v4-flash`（`script_llm_provider=mobook`，`script_llm_model=deepseek-v4-flash`；Docker 内通过 `MOBOOK_BASE_URL=http://sit-modelgw.mobook.local/v1` 访问）。它是多模态模型，客户端已支持 `text + image_url` 内容数组，并已实测图片输入；当前平台的文本生成任务仍只发送文本，图像参考图能力可按需接入。**注意**：该模型的 thinking 模式会先输出很长的 `reasoning_content`，结构化 JSON 任务容易被推理 tokens 占满，因此客户端对 Mobook 默认发送 `thinking: {"type":"disabled"}`，保证正文和 JSON 能完整返回。未配置 Mobook Key 时回退本地 `qwen3:4b`；也可在设置中切回 `ark` 或 `ollama`。
- **短剧黄金 30 秒开场铁律**：0-3 秒必须有强视觉/强音效/强事件冲击（禁止空镜、看牌匾、慢走、车缓缓停下等慢铺垫）；3-10 秒抛出全城/全族/全公司的公共事件和明确利害；10-20 秒让主角与人群形成反差并亮出特殊身份/秘密/信息差；20-30 秒用没说完的话或被打断的动作卡强钩子；前 30 秒至少 2 个新信息点、1 次反差、1 次反转/危机升级。第一场的分镜提示词也会额外强制这条开头规则。
- 通用改编总纲：每集 6 场（5–7 场范围）、每场 2–3 个镜头、全集 12–18 个镜头；短集 2 镜/场（12 镜），长集 3 镜/场（18 镜）。每集前 3 秒优先使用权重 8+ 强钩子；权重 3 以下不进入独立节拍；结尾留明确悬念；总集数沿用自动分集/指定时长匹配。
- **ReAct 剧本生成/调优**：生成剧本弹窗默认勾选 ReAct；生成后自动技能审查，按审查意见自动修订，最多 5 轮；达到 10/10 立即停止，第 5 轮达到 9 分也按约定收尾。审查弹窗提供「ReAct 自动调试到 10 分（最多 5 轮）」按钮，从当前剧本和当前审查继续；旧的手动「按审查意见重写…」仍保留。任务类型 `script_react`，接口 `POST /api/projects/{id}/script-react`；任务结果保留每轮评分、动作、审查意见、最终分和停止原因。
- ReAct 每轮会把**此前所有版本剧本、每次审查问题、评分、原始额外要求**一并作为上下文传给下一轮生成；审查时也会收到此前版本记录，用于检查哪些问题已修复/仍未修复，不能重复报告已修复问题；历史保留最近 5 版，每版脚本单版超过 5000 字会截断并标注。修订模式会明确要求只做定向修改、保留已通过内容，避免整集重写和分数回退。
- 编剧提示词强制要求：每场有欲望/阻碍/局面变化；少说多做、潜台词、人物声口；禁止用台词解释双方都知道的事、禁止空泛套话；台词由在场人物说出，少量角色内心OS必须标记 `kind=inner`（画外音、不对口型，不替代现场对白），杂项旁白/画外音只在开场钩子规则允许时出现；**每场 4–6 句、至少两轮来回（A→B→A→B），禁止一人一句就切场**；55 秒集约 24 句、190–300 字对白；每个镜头最多 2 句（短句占比不超过 30%）；开头 3 秒钩子、结尾反转/悬念；一场只用一个时空，`interior` 必须准确；不要把关键剧情放在需要看清的牌匾/账本文字上。
- 阶段节奏：6 场/集；短集（40–70 秒左右）每场 2 镜，长集每场 3 镜；单镜 4–15 秒；一镜只做一个连续动作或一个反应；一场内不重复台词，同一句台词全片只使用一次；每镜必须有 `sfx`；图像提示词为英文单帧，视频提示词为中文五段式逐镜头导演提示词。文字剧本目标约 300–800 字。
- 生成后的硬校验：台词去重（同一句不在多个镜头重复）、只保留本场原台词（不改说话人/不编造）、镜头时长强制 4–15 秒并归一到场次时长、只给一个镜头时改用按动作句拆分的兜底分镜、场景内外景标记用地点/动作关键词纠正。对白密度：每个镜头最多保留 2 句台词；55 秒示例生成 6 场/12 镜/24 句、284 字对白，每场两轮来回。人物内心OS会保留 `（内心OS）` 标记；角色音色样本与 `@音频` 引用已接入，实际生成视频时会作为 `audioUrls` 输入。
- 新增 `POST /api/projects/{id}/episodes/{n}/videos`，素材→图之后可单独生成整集视频；RunningHub 模式会把连续的多个分镜合并进同一次生成任务（单次最多 45 秒）。

### 导演级多图参考提示词

- Studio 每集新增「导演提示词」tab，可生成并复制“真人写实电影质感”的多图参考视频提示词，风格对齐同时提供的高质量短剧提示词：全局电影摄影规格、角色/场景/道具 `@图 N` 参考清单、按时间段分段、每段包含「场景环境 / 镜头设计 / 可见动作 / 台词和语气/环境声 / 光影布光」。
- 生成时按约 25 秒一组切分镜头（`episodes.cinematic_prompts`），每组带：镜头号、本集起止时间、包含分镜、参考素材清单与完整可复制提示词。参考图自动从当前项目素材库（角色 / 场景 / 道具）筛选，按 @图 1、@图 2…编号对应。
- 每个时间段还会回写到对应分镜的 `shots.video_prompt`（逐镜头导演提示词）：包含电影摄影风格头、参考素材名称、固定音色、本镜时间段，以及「场景环境 / 镜头设计 / 可见动作 / 台词和语气/环境声 / 光影布光」五段式细节，并附加全部 10 项视频/镜头技能约束。
- **视频生成前的导演提示词审查**：导演提示词页提供「审查导演提示词」按钮，使用同一套 10 项视频/镜头技能（场景价值转折、递进纠葛、动作—反应、铺垫回收、信息冲突、潜台词、展示而非告知、悬念、竖屏转译、情绪引擎）外加时间段/首尾帧/参考号/音色/连续性检查；只诊断、不消耗视频生成费用。结果存到 `episodes.cinematic_review`；重新生成导演提示词、修改镜头或重写剧本后旧审查自动失效。接口：`POST /api/projects/{id}/episodes/{n}/cinematic-review`。审查弹窗提供「按审查意见重写导演提示词」按钮：只重写/复审文本，不触发视频生成；重写会带入上一版本场完整提示词和审查问题，重写后自动再审查一次并把新报告写回。
- 视频生成提示词在进入 RunningHub/Seedance 前也会再次注入全部视频/镜头技能，避免依赖“生成视频→审查→重生成视频”的高成本 ReAct。实际生成单镜视频或多镜头视频时优先使用这份详细提示词；制作台分镜卡片可查看、复制、编辑它。角色音色样本会作为 RunningHub `audioUrls` 参考，真实开口与内心OS/画外音在提示词中分别要求口型同步/不对口型。
- 系统提示词强调具体焦段（如 35mm/50mm/85mm）、机位/运动、首帧尾帧构图、焦点转移、物理动作与不穿模、声音层次、冷暖布光、胶片颗粒，以及禁止字幕/水印/配乐。
- 当前平台已将角色音色样本作为视频参考输入（RunningHub `audioUrls`）；提示词同时保留声线、语气、语速描述。真实开口与人物内心OS/画外音分开写，后者不对口型。
- 该提示词是用于支持 `@图` 参考的视频模型（例如多参考图生视频模型）的复制稿；当前内部 RunningHub 主链路仍使用“多关键帧 + 镜头组合”提示词，两者不混用。
- API：`POST /api/projects/{id}/episodes/{n}/cinematic-prompts`（任务类型 `cinematic_prompts`）；剧本或镜头修改后会自动清空旧提示词，需重新生成。

### 图片引擎：Midjourney / 本地 SDXL / 火山 Seedream

- **Midjourney（DeepWhite AI）**：`image_provider=midjourney` 时，分镜首帧、尾帧和素材设定图统一走 `POST /v1/midjourney/generations` 异步 imagine。
  - 参考图（角色/道具/场景）先用 `POST /v1/files/upload` 换成 24 小时 URL，再作为 `image_urls` 垫图；最多 4 张。
  - 轮询 `GET /v1/midjourney/tasks/{task_id}`，取 `image_urls[0]`（U1）原图下载；默认 `version=6.1`、`speed=fast`、`raw=true`，并加 `--no text, watermark, subtitles, logo, letters, captions`。
  - 配置：`.env` 写入 `DEEPWHITE_API_KEY=...`；系统设置可改 `midjourney_version` / `midjourney_speed`。实测 v6.1 / fast 单张约 1 分钟、¥0.47；`relax` 更便宜但更慢。
  - 输出 9:16 约 `816x1456`；不带 Seedream 那样严格的角色锁定，主要靠参考图 + 提示词约束。
- 代码默认出图引擎为火山方舟 **Seedream 5.0 flash**（模型 `doubao-seedream-5-0-flash-260915`），可通过「系统设置 → Seedream 模型」切换为 5.5 / 5.0 pro，或在 `image_provider` 切到 `comfyui` 用本地 SDXL。
- 配置：项目根目录 `.env` 写入 `ARK_API_KEY=...`（`ARK_BASE_URL` 默认北京地域），`docker compose` 会自动注入容器；密钥不会写入数据库或 `/api/settings` 返回。`.env` 已在 `.gitignore` 中。
- 调用方式：`POST {ARK_BASE_URL}/images/generations`，按画面比例自动映射到 2K 尺寸（竖屏 `1440x2560` / 方图 `2048x2048` / 4:3 `2048x1536` / 16:9 `2560x1440`），`watermark=false`。图片任务同步返回下载 URL，后端下载后仍落到原来的 `data/media/...` 目录，数据库与前端不变。
- **多参考图**：分镜图生成会按顺序传入本镜头角色（统一服装参考图）、命中的道具参考，以及场景母图，并在提示词里说明「参考图1是角色、参考图2是道具、最后一张是场景」。场景/道具素材生成时会附加具体可见元素（药堂必须有百子柜/药柜、警局必须有档案/警帽、客栈必须有堂屋木桌等；药堂禁止出现餐桌/茶馆陈设），用来避免把药堂画成茶馆、把警局画成民居。
- 健康检查：`GET /api/health` 会按当前 `image_provider` 返回 `midjourney` 或 `seedream` 服务项（检查对应 Key 是否配置）；实际调用失败（例如账户欠费）会在任务里返回明确错误。
- 分镜出图时会按镜头描述自动选择室内/室外场景母图（同一地点可能既有内景也有外景，如「顾氏济生堂」的门口和「警局」的门口/门外）；纯道具特写（提示词含 `extreme close-up` / `no people`）会自动关闭人物和冬季服装注入，避免把雪景、人物混进特写。
- 若火山账号欠费 / 限流，可在设置里把 `image_provider` 改回 `comfyui`，退回本地 SDXL（RealVisXL + IP-Adapter）继续出图；视频仍使用本机 Wan2.2。

### 视频引擎：RunningHub HappyWan Standard / 火山 Seedance / 即梦 / 本机 Wan2.2

- **默认视频引擎为 `runninghub`（HappyWan Standard 参考生视频，默认 480p）**：
  - 配置：`.env` 写入 `RUNNINGHUB_API_KEY=...`，`RUNNINGHUB_BASE_URL` 默认 `https://www.runninghub.cn/openapi/v2`。提交接口 `POST /alibaba/happywan-standard/reference-to-video`，查询 `POST /query`。
  - 单次生成 **2–45 秒**，支持最多 50 张参考图（`图1、图2…`）作为关键帧/主体参考、10 段视频、10 段音频；输出 `mp4`，`aspectRatio=9:16`，`watermark=false`。
  - **多分镜合并**：`video_multi_shot=true` 时，`generate_episode_videos` 把按顺序连续的多个分镜合并进同一次生成（按总时长 45 秒上限切块）；如果整集总时长 ≤45 秒，就是**一个生成任务**。提示词里给出每镜起止时间、场景、动作、对白和音效，模型按 `图1→图N` 的关键帧顺序生成；下载后再按镜头时长切成单个 `shot_XX.mp4` 供分镜页预览和后期合成。
  - **声音与参考音频**：`video_audio=true`（默认）时 `audio=true`；生成视频时会把项目所有已生成的角色音色样本都作为 `audioUrls` 输入，提示词用 `@音频 N` 引用；本片段未开口的角色只备用，不新增台词。真实开口对白口型同步，人物内心OS/画外音不对口型。请求里的 `prompt` 同时带上本场台词与 `sfx`。
- **素材图全部输入**：视频生成时 `imageUrls = 镜头关键帧 + 项目全部 ready 素材设定图`；角色底模、角色统一常服、场景设定图和道具设定图都作为参考库输入，不再只出现在提示词文字里。当前项目为 5 角色底模+5 套常服+10 场景+17 道具=37 张，加 6 张镜头关键帧共 43 张（RunningHub 上限 50 张）。
  - 结果链接有效期只有 24 小时，后端拿到后会立刻下载到 `data/media/.../groups/`，再切分并自动同步到 MinIO。
- 可选视频引擎 `seedance`（`video_provider=seedance`），调用火山方舟 Seedance（和 Seedream 共用 `ARK_API_KEY` 与 Base URL）：
  - 提交：`POST /api/v3/contents/generations/tasks`，body 包含 `model`、`content`（text + image_url，首帧用 base64 data URL）、`duration`、`resolution`、`watermark`、`generate_audio`；查询：`GET /api/v3/contents/generations/tasks/{id}`，成功后从 `content.video_url` 下载保存。
  - **实测**：Seedance 最短 4 秒（3 秒会返回 InvalidParameter）；`doubao-seedance-2-0-mini-260615`（480p，约 0.23 元/秒）脸和服装容易逐帧漂移；人物一致性更好可选 `doubao-seedance-2-5-flash-261115`（720p，约 0.99 元/秒）。2.0 系列输出时长限制 4~15 秒，2.5 系列 4~30 秒。`video_audio=true` 时会传 `generate_audio=true`，视频自带对白/环境声。
  - **内容审核**：首帧图片用 1280 长边会被判“可能含真人”而拒绝（400），960 长边/JPEG 88 能通过多数图片；后端会按 960 → 840 → 720 → 640 → 560 → 480 自动降级重试。个别近距离写实人脸图片在降到 480 后仍可能被拒绝，可在素材/分镜页换一张图或重生成该镜头图后再试。
  - 平台会把镜头时长向上取整到 4–30 秒（不足 4 秒按 4 秒生成），合成成片时再用 FFmpeg `-t` 裁到镜头实际时长。
  - `ARK_API_KEY` 只放在 `.env`，不写入数据库、不在 `/api/settings` 返回。
- 可选视频引擎 `jimeng`（`video_provider=jimeng`），调用火山视觉「即梦视频 3.0 720P 图生视频·首尾帧」：
  - 鉴权使用火山引擎 **AK/SK**（环境变量 `VOLC_ACCESS_KEY` / `VOLC_SECRET_KEY`），和方舟的 `ARK_API_KEY` 不是同一套凭证；`Region=cn-north-1`、`Service=cv`，通过官方 Python SDK `volcengine` 调用 `CVSync2AsyncSubmitTask` / `CVSync2AsyncGetResult`。
  - `req_key` 默认 `jimeng_i2v_first_tail_v30`，可在系统设置改；`frames` 只能是 121（5 秒）或 241（10 秒）：镜头时长 >5 秒用 10 秒，否则 5 秒，合成时再用 FFmpeg 裁到镜头实际时长。
  - 观察到的接口返回：`video_url` 只有 **1 小时有效**，后端拿到结果后立刻下载并保存到 `data/media/.../shot_XX.mp4`。
- **首尾帧**：每个镜头需要首帧和尾帧两张图（同比例）。设置项 `jimeng_tail_mode`：
  - `generate`（默认）：以分镜图为首帧参考，用当前图片引擎（Seedream/本地 SDXL）生成同一镜头动作完成后的结尾画面 `tail_XX.png`（按镜头图片时间戳缓存；失败自动退回用首帧两次）；
  - `same`：不额外生成尾帧，首尾帧都用同一张分镜图。
- `video_provider=wan` 时完全退回原流程（ComfyUI + Wan2.2 5B），相关 Wan 设置仍保留。
- 健康检查新增 `jimeng` 项（检查 AK/SK 是否已配置）；`VOLC_ACCESS_KEY`/`VOLC_SECRET_KEY` 未配置、或火山账号欠费时，视频任务会直接返回明确错误。

### 对象存储（MinIO）

- `docker compose` 新增 `minio` 服务（控制台 http://127.0.0.1:19001，S3 API http://127.0.0.1:19000），数据卷 `drama_minio_data`，桶默认 `drama-media`；凭证在 `.env` 的 `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD`。
- 媒体文件仍然先写到本地 `data/media/`（FFmpeg、PIL、ComfyUI 处理需要本地文件），但**每次任务结束后，`jobs._run_job` 会自动把新增/修改的媒体同步到 MinIO**；同步清单保存在 `data/tmp/minio_manifest.json`，按文件大小和 mtime 跳过未变化的文件。
- 访问 `/media/...` 改为后端代理：优先从 MinIO 读取（支持 HTTP Range，视频可拖动进度），MinIO 不可用或对象不存在时自动退回本地 `data/media`；响应头 `X-Storage: minio|local` 可区分来源。
- 手动同步：`POST /api/storage/sync?force=true`（`force=true` 忽略清单全部重传）。历史素材、分镜图、视频和成片（以及旧版 TTS 文件）都已进入 MinIO。
- 删除项目时同时删除本地 `data/media/<project_id>` 和 MinIO 中同前缀对象；健康检查 `GET /api/health` 新增 `minio`。
- 配置项：`MINIO_ENDPOINT`（Compose 内为 `minio:9000`）、`MINIO_ACCESS_KEY`、`MINIO_SECRET_KEY`、`MINIO_BUCKET`、`MINIO_SECURE`。

### 人物样貌系统

- **人物指代词过滤/修复**：抽取人物时严禁把“他/她/他们/她们/男人/女人/少年/少女”等指代词或泛称当成独立角色；素材同步和分镜角色识别也会跳过这些名字。历史数据可调用 `POST /api/novels/{id}/pronouns/clean`：平台根据事件、章节原文和候选角色的性别/描述，把指代词回填为真实角色，更新事件参与人、事实和素材卡；无法判断的不会硬套成错误角色。当前《灶脉》中误建的“他/她”已被清理，相关事件参与人已回填为小满/小穗。
- 知识图谱实体 `entities` 和素材库 `story_assets` 都新增了结构化的 `appearance` JSON 字段，分为两部分：
  - `novel`：**只来自小说原文**的样貌字段——`gender`、`age`、`face`、`hair`、`build`、`clothing`、`features`、`summary`、`summary_en`、`evidence`（逐字引用的原文句子），以及 `has_description`。
  - `inferred`：原文没有描写的部分，按身份/性别/年代补全的造型设计（客栈掌柜、巡警、药堂掌柜、医生等各有一套明显不同的年龄/脸型/发型/体态/服装），带 `note` 明确标注“非小说原文”，UI 里也分别显示「小说」和「补全」标签。
- 导入小说时，章节抽取 prompt 会逐章提取角色外貌；同时提供旧书回填接口 `POST /api/novels/{id}/appearance/backfill`（素材库顶部「从小说提取样貌」按钮），只重读原文抽取样貌，不重建实体、关系、剧本。
- 回填按章节让模型抽取所有角色外貌，并过滤动作/对话/道具误判（如“端来一碗热汤”“提旧皮箱”不会算作外貌）；只有带原文引句的字段才会保留。提取不到时不会编造，而是走「按身份补全」。
- 角色脸部参考、角色四视图、分镜图都会用同一套 `appearance` 生成英文造型提示：原文优先，缺的字段用推断补齐；`refs` 缓存 key 也包含样貌内容，样貌修改后会自动生成新的参考图。
- 当前示例小说《长夜有灯》本身对人物外貌几乎没有描写，回填只从原文抓到顾砚舟的“轮廓冷硬的脸”；其余角色标注为按身份补全。

### 多视角设定图：一张总图生成，裁格复用

- **角色**：每个角色只调用两次生图：
  1. 人物底模（`character_base_sheet.png`）：**一张 2×2 四视图**，左上人脸、右上正面全身、左下侧面全身、右下背面全身；白色贴身底衫 + 及膝底裤、赤脚、无外衣/鞋帽/配饰。若此前没有脸部参考，直接从这张图左上角裁出脸部作为脸部参考，不再单独出人脸图；
  2. 统一服装（`character_outfit_sheet.png`）：**一张 2×2 四视图**（人脸 + 正/侧/背全身），以脸部参考锁定身份；从总图裁出正面全身作为服装参考。
  - 分镜图生成时，单人镜头优先用服装总图裁出的「正面全身参考」做 IP-Adapter 参考（同时锁脸和衣服）；多角色同框仍走提示词约束。
- **场景**：把内/外景、反打、外景/细节和俯视结构**一次画进一张 2×2 总图**（`location_sheet.png`），不再先生成俯视图/主图/三视图再逐张生成场景画面。
  - 总图裁格：左上主场景、右上反打、左下外景/入口（内景）或细节（外景）、右下俯视结构；
  - 同一场景的所有镜头引用左侧主场景或左下外景裁格作为「场景母图」，环境不再随镜头漂移；
  - 内景/外景判定优先看地点名（客栈/药堂/仓库/警局等为内景；街/巷/广场/车站等为外景），避免把街道渲染成室内。
- **道具**：一次生成一张 2×2 总图（正面/侧面/背面/材质细节），镜头道具参考取正面裁格，不再逐视角出图。
- 素材库卡片上会展示角色底模、统一服装、场景/道具多视角总图，以及场景结构裁格；点开可看大图。
- **角色固定音色**：素材库工具栏提供「设计全部音色」，角色卡展示固定音色档案、试听样本和设计理由。平台用剧本 LLM 根据角色性别、年龄、身份、性格与本剧台词写出音色/表演描述，默认再用 RunningHub **Qwen3 TTS 声音设计**（`qwen3-tts-voice-design`）生成定制音色试听（失败时可切 `qwen-audio-3.1-tts-flash` 或本地 Qwen3-TTS）；档案存到 `story_assets.details["voice"]`（provider、模型、中文音色名、音色质感、语速、instruct、试听地址）。后续导演提示词会为真正说话的角色生成独立的 `@音频 N` 引用；真正生成视频时，系统把这些角色的音色样本作为 `audioUrls` 输入 RunningHub，并在视频提示词中重新标注 `@音频 N`。真实开口对白要求口型同步，人物内心OS/画外音要求画外音、嘴唇闭合、不对口型。接口：`POST /api/projects/{id}/voices/design`、`POST /api/assets/{id}/voice/design`。
- **时间线变体**：素材库工具栏提供「分析时间线」和「生成时间线变体」。分析会读取知识图谱的事件时间线（章节、time_label、事件、参与人、地点）和人物已有年龄/样貌，只为确实跨年龄的角色生成额外年龄阶段，只为确实发生持久外观变化的场景/道具生成时间状态；不会因为昼夜、天气或镜头角度生成变体。每张变体仍是 2×2 阶段图，存于 `story_assets.details["timeline"]["variants"]`，主图保留为当前状态；当前变体包含标签、年龄/时间段、证据章节、描述、英文视觉提示词、生成状态和图片地址。没有明确年龄数字时不编造具体岁数。接口：`POST /api/projects/{id}/timeline/analyze`、`POST /api/projects/{id}/timeline/generate`。

### 素材挂靠与跨剧集复用

- 素材图生成完成（状态 ready）后，会自动同时写入两处：
  - **普通数据库（PostgreSQL）**：`story_assets` 保存素材本体；同时在对应 `entities` 记录的 `attributes.asset_links[project_id]` 下写入 `asset_id / type / name / image_url / outfit_ref / structure_top / structure_three / scene_master / episode_id` 等引用。
  - **图数据库（Neo4j）**：建立 `(:Novel)-[:HAS_PROJECT]->(:Project)-[:HAS_ASSET]->(:Asset)`，并把 `(:Entity)-[HAS_ASSET {projectId}]->(:Asset)` 关联起来；实体节点上写回 `assetId`、`assetImageUrl`、`assetStatus`、`assetProjectId`、`assetType` 等属性。Asset 节点同时保留 `imageUrl`、`status`、`detailsJson`（底模/服装/结构/场景母图地址）。
- 新一集的剧本会按 `(project, type, entity_id)`、归一化名称（如「后巷旧仓库」和「后巷的旧仓库」）复用项目里已有的素材；`render_episode` 只处理 `pending/failed` 的素材，已生成过的不会重复出图。
- 手动补齐旧素材：调用 `POST /api/projects/{id}/assets/link`，或者在素材库工具栏点「挂靠到数据库」。返回 `{assets, linked_postgres, graph, graph_error}`。
- 素材库页签的工具栏新增「挂靠到数据库」按钮。

### 素材设定与连续性规则

- 每个镜头的出图提示词都会自动带季节/服装规则，并优先用素材库里该角色的脸部参考锁定形象（多角色同框镜头为避免「所有人都用同一张脸」会自动关闭单脸参考，改用提示词分别描述每个角色的性别/服装）：
  - 冬季/雪天：强制穿厚冬装（厚棉袄、长衫、长裤或厚长裙、靴子、围巾），负面提示词排除光腿、短裙、连衣裙、短袖、凉鞋等夏季装束；
  - 夏季：强制轻薄夏装，排除棉袄、围巾、皮草、雪景；
  - 角色定妆照与角色三视图共用同一季节服装规则和同一张脸部参考图（IP-Adapter face 锁定）。
- 剧本生成和分镜提示词里会注入同一套中文季节/服装规则，避免「雪地里穿连衣裙光小腿」这类穿帮。
- 素材库接口：`GET /api/projects/{id}/assets`、`POST /api/projects/{id}/assets/sync`、`POST /api/projects/{id}/assets/generate`、`POST /api/projects/{id}/assets/link`、`POST /api/assets/{id}/generate`、`DELETE /api/assets/{id}`。
- 数据集建议：先在「素材库」审一遍角色脸、场景、道具设定卡，再批量生成镜头图/Wan 视频，避免返工。
5. **分镜与镜头**：每个镜头可单独「出图」「图生视频」；也可编辑提示词、台词、时长。声音随视频生成，不再有配音按钮。
6. **成片制作**：
   - 一键制作整集：素材 → 分镜图 → AI 视频（声音随视频生成；RunningHub 按顺序把多个分镜合并进同一次 2–45 秒生成）→ FFmpeg 拼接 + 字幕烧录
   - 也可只生成整集视频或只做后期合成；生成最终 MP4 与 SRT，可下载

## 红果爆款短剧采集

`tools/hongguo/` 提供一条可重复运行的爆款研究流水线：抓榜单与详情 → 下载头部样本前几集视频 → 转写中文文案 → 抽取并汇总爆款要素。榜单读取使用非官方 SDK [openhongguo](https://github.com/beilunyang/openhongguo)（匿名设备、无需登录）；视频来自红果短剧官方网页（hongguoduanju.com）匿名可看的前几集；转写与分析调用方舟音频/文本模型（需配置 `ARK_API_KEY`，另需本机有 `ffmpeg`/`ffprobe`）。

```powershell
npm --prefix tools/hongguo install          # 首次安装依赖（Node.js 20+）
node tools/hongguo/crawl_hot.mjs             # 1) 抓取 11 个榜单 + 补齐短剧详情
node tools/hongguo/download_videos.mjs       # 2) 热播榜 Top30 + 真人 Top10，每部前 5 集 360p
node tools/hongguo/transcribe_videos.mjs     # 3) 视频音轨转写为中文文案（有缓存）
node tools/hongguo/analyze_hits.mjs          # 4) 爆款要素结构化分析 + 汇总报告
```

- 抓取范围：全部/真人剧/漫剧/AI剧/系列剧的**热播榜、推荐榜、热搜榜、新剧榜、必看榜、收藏榜、追更榜**，每个榜单约 100 条。
- 视频样本：默认 37 部剧 × 前 5 集，约 1.4 GB；只抓官方网页匿名可看的前几集，不是完整季。可用 `--top` / `--episodes` 调整，重复运行只补缺集。
- 输出到 `data/hongguo/`：榜单数据（`hot_dramas.json/.csv`、`chart_entries.csv`、`raw_charts.json`）、视频（`videos/` + `videos_manifest.csv`）、文案（`transcripts/`、`transcripts.json/.csv`）、爆款要素分析（`hit_elements/analysis.json/.csv`、`hit_elements/synthesis.json`）和两份报告（`hot_dramas_report.md`、`hot_elements_report.md`）。
- 明细字段：热度、播放量、追剧数、评分、题材标签、演员/角色、简介、原著小说、所属榜单；视频清单含每集时长与文件路径；分析 JSON 含开场钩子、金手指、核心冲突、卡点、题材/爽点标签、公式和金句。
- 数据为抓取时刻的快照；语音转写可能有同音字/漏句；样本来自头部榜单、无低播放对照组。视频与文案仅供个人学习、选题和创作研究参考，**不作为商用**；请遵守平台条款与版权要求。详细说明见 [tools/hongguo/README.md](tools/hongguo/README.md)。

## 配置

在平台「系统设置」中可修改（保存到数据库 `settings` 表），或设置环境变量覆盖：

| 变量 | 默认（宿主机） | 说明 |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql+psycopg://drama:drama_password@localhost:15432/drama` | Compose 内部自动覆盖为 `postgres:5432` |
| `NEO4J_URI` | `bolt://localhost:17687` | Compose 内覆盖为 `bolt://neo4j:7687` |
| `QDRANT_URL` | `http://localhost:16333` | Compose 内覆盖为 `http://qdrant:6333` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Docker 内为 `http://host.docker.internal:11434` |
| `COMFYUI_URL` | `http://localhost:8188` | 同上 |
| `MOBOOK_API_KEY` | — | Mobook 网关 Key（剧本/分镜/小说/导演提示词与兜底抽取） |
| `MOBOOK_BASE_URL` | `http://sit-modelgw.mobook.local/v1` | Mobook OpenAI 兼容网关地址 |
| `SCRIPT_LLM_PROVIDER` | `mobook` | 文本/视觉 LLM 供应商：`mobook` / `ark` / `ollama` |
| `SCRIPT_LLM_MODEL` | `deepseek-v4-flash` | 当前文本/多模态模型；也可切 `deepseek-v4-pro` 等网关可用模型 |
| `ARK_API_KEY` | — | 火山方舟图片/视频模型（Seedream / Seedance） |
| `DEEPWHITE_API_KEY` | — | DeepWhite AI Midjourney 生图（`image_provider=midjourney` 时必填） |
| `DEEPWHITE_BASE_URL` | `https://api.deepwhiteai.com` | DeepWhite API 根地址 |
| `RUNNINGHUB_API_KEY` | — | RunningHub HappyWan Standard（企业级共享 Key） |
| `RUNNINGHUB_BASE_URL` | `https://www.runninghub.cn/openapi/v2` | RunningHub API 根地址 |
| `MINIO_ENDPOINT` | `localhost:19000` | Compose 内覆盖为 `minio:9000`；`http://` 不要带 |
| `MINIO_ACCESS_KEY` | `drama_minio` | 与 `MINIO_ROOT_USER` 一致 |
| `MINIO_SECRET_KEY` | `drama_minio_password` | 与 `MINIO_ROOT_PASSWORD` 一致 |
| `MINIO_BUCKET` | `drama-media` | 媒体文件桶 |
| `DATA_DIR` | `<项目>/data` | Compose 内为 `/data` |

## 主要 API

- `POST /api/novels/upload`（multipart：file/title/author/quick）、`POST /api/novels/upload-batch`（multipart：files[]/author/quick，逐文件返回 imported/failed）、`POST /api/novels/text`、`POST /api/novels/generate`、`GET /api/novels`、`GET /api/novels/{id}`
- `POST /api/novels/{id}/ingest`、`GET /api/novels/{id}/world`、`GET /api/novels/{id}/graph`、`GET /api/novels/{id}/search?q=`
- `GET /api/novels/{id}/auto-plan`（知识图谱自动分集预览）、`GET /api/projects`、`POST /api/projects`（支持 `auto_plan`）、`GET /api/projects/{id}`
- `POST /api/projects/{id}/script`、`GET /api/projects/{id}/script-extra?episode_number={n}`（按创作技能自动综合本集额外要求）、`POST /api/projects/{id}/episodes/{n}/review`、`POST /api/projects/{id}/episodes/{n}/cinematic-prompts`、`POST /api/projects/{id}/episodes/{n}/render`、`POST /api/projects/{id}/episodes/{n}/videos`、`POST /api/projects/{id}/episodes/{n}/assemble`
- `GET /api/skills`（返回 26 项短剧创作技能卡、阶段配置和检查项）、`GET /api/novel-skills`（返回 21 项长篇小说写作技能卡）
- `POST /api/shots/{id}/image|video`、`PATCH /api/shots/{id}`（旧的 `/audio` 仅保留兼容，不再用于成片）
- `GET /api/jobs`、`GET /api/jobs/{id}`、`GET /api/health`、`GET/PUT /api/settings`、`GET /api/isolation/audit`

所有长任务返回 Job，前端自动轮询；服务重启时会中断运行中的任务（标记失败，可重新发起）。

## 性能与限制（RTX 4090 Laptop 16GB）

- 首次加载 SDXL / Wan2.2 模型需要几十秒；切换出图与视频之间会释放模型缓存。
- **实测**：本机（RTX 4090 Laptop 16GB、ComfyUI 0.18.1、torch 2.5.1 legacy ModelPatcher）用 Wan2.2 5B 生成 `704×1280`、105 帧、20 步的一段约 4.4 秒视频耗时约 **12 分钟**（显存占用约 14.9GB）。一次 60 秒剧集按 12 个镜头计算约 2 小时以上。
- 默认云端视频（RunningHub / Seedance）不需要本机 ComfyUI；只有切回 `video_provider=wan` 才需要本机 Wan2.2，此时可在「系统设置」把 `video_size` 改为 `small`/`medium`、`video_steps` 降到 12–15 以加快试跑。
- Wan2.2 5B 视频在 16GB 显存下按 `704×1280`（竖屏）/`1280×704`（横屏）、最长 121 帧（5 秒）生成；超出 5 秒的镜头会在合成时循环/裁剪。
- Seedream 5.0 flash 图片约数秒到数十秒一张（取决于排队和分辨率）；RunningHub HappyWan 480p 适合 2–45 秒多镜头一次生成，费用按生成秒数计。
- 完整世界观抽取耗时与章节数成正比（每章一次 LLM 调用，长章节分段）；建议先用快速模式试跑。
- 本地 `qwen3:4b` 生成 JSON 偶发不稳定，后端带重试与 fallback 分镜；
- 角色底模/服装用 RealVisXL 或 Seedream 生成一张 2×2 多视图：能保证同一张卡里人物的性别、脸型、服装基本一致，但模型仍可能让个别面板的外套款式/年龄略有差异；如要更严格一致，可人工挑选重生成或换多视图专用模型。场景/道具也只生成一张 2×2 总图；如果模型没有严格按 2×2 排版，可在素材库重新生成或手动换图。
- 多角色同框镜头出于「不让所有人都变成同一张脸」的考虑，会自动关闭单脸 IP-Adapter，改用提示词分别约束性别/服装，因此次要角色的长相不会严格锁定到角色设定卡；单人镜头和角色设定卡本身会复用同一张脸部参考。
- 场景/道具设定卡内部多视角保持一致（同一张 2×2 总图一次生成），但不同设定卡之间不做像素级一致性约束，仍由提示词和季节规则控制；
- 当前成片声音由视频模型随画面生成（对白/环境声/动作声）；角色音色样本（默认 RunningHub Qwen3 TTS 声音设计，`qwen-audio-3.1-tts-flash` / 本地 Qwen3-TTS 备用）会作为 `audioUrls` 参考输入，不是逐句成片 TTS；真实开口对白要求口型同步，人物内心OS/画外音不对口型。独立 BGM 生成与后期口型修正（LatentSync / MuseTalk / ACE-Step）未接入，仅预留 `lipsync_enabled` / `bgm_volume` 配置。
- 本项目无用户鉴权，面向本机单用户；不要直接暴露到公网。

## 开源组件与许可

- SDXL Base 1.0：CreativeML OpenRAIL-M
- Wan2.2 TI2V-5B：Apache-2.0
- Qwen3-TTS：Apache-2.0
- Qwen3 / bge-m3：Apache-2.0 / MIT
- Neo4j Community：GPLv3（作为独立服务）
- SQLAlchemy / FastAPI / Qdrant / React 等按各自许可

商用前请逐一核对模型与权重的最新许可条款。

### 课程节点模式：分镜组 + 视频节点（RunningHub HappyWan Standard / Seedance 2.5）

在「成片制作」可切换到「课程节点模式」，与原有的「逐镜首尾帧 + RunningHub」并存。课程节点默认跟随系统视频引擎：

- `video_provider=runninghub`：节点走 **RunningHub HappyWan Standard 480p**，复用 Seedance 2.5 风格的节点提示词（参考图编号转为 `图1、图2…`），按秒计费；46 秒示例实测约 ¥17.48；
- `video_provider=seedance`：节点走 **Seedance 2.5 Flash 720p**，需 `ARK_API_KEY`，参考图最多 10 张。

课程节点本身：

- 把 2–5 个连续镜头组成一个 10–13 秒视频节点；
- 用节点内镜头首帧自动拼成宽屏 **分镜组**，作为顺序/构图参考；
- 每个节点带场景/道具设定卡，交给当前视频引擎做参考生视频（原生音频）；
- 节点生成后按镜头时长切回 `shot_XX.mp4`，再走现有后期合成；
- 成片下方展示节点级 **请求参数、响应、完整节点提示词**；
- 已完成节点默认跳过，可勾选「重做已完成的节点」强制重跑；
- Seedance 路径下角色设定卡容易触发“疑似真人”审核，因此由分镜组首帧承载人物、场景/道具资产作参考；分镜组带近景人脸被拒时自动降级为第一镜宽景首帧重试。RunningHub 路径支持后续把角色设定卡也加入参考图。

相关提示词规范沉淀在 `server/app/prompt_pack.py`：

- 麦基审查：主控思想、真实本性、鸿沟、对抗力量、五幕支柱；
- 第一集可理解性：前 30 秒说清谁/想要什么/谁阻拦/失败代价/结尾悬念，转场必须有可见因果触发；
- 空间与距离：先写空间平面图、人物间距（米）、遮挡与背向；秘密对话/藏身/偷听必须有可信物理距离，不能把说秘密的人放在无关角色伸手可及处；
- 机位：写清摄影机在场景中的具体位置、离地高度、朝向、轴线、前中后景和运动触发点；
- 导演/分镜/角色/场景/道具提示词按阶段注入，不把整段长提示词一次性塞进单次调用。

「分镜与镜头」页还提供九宫格 / 25 宫格分镜表英文提示词生成：按本集剧本拆成 9 或 25 个连续视觉节拍，输出 3x3 / 5x5 的 Nano Banana 提示词，支持电影写实 IMAX、彩色概念图、黑白线稿、水彩、暗黑史诗、新中式等风格，并可复制、查看节拍。

## 示例成片

第 1 集《甜了》课程模式示例（46 秒、8 镜、21 句字幕，Seedance 2.5 节点 + 分镜组）：

- 成片：[docs/demo/ep1_course_v2.mp4](docs/demo/ep1_course_v2.mp4)
- 字幕：[docs/demo/ep1_course_v2.srt](docs/demo/ep1_course_v2.srt)
- 抽帧：[docs/demo/ep1_course_v2_sheet.jpg](docs/demo/ep1_course_v2_sheet.jpg)

说明：这是“小说→剧本→分镜→设定图→课程节点视频→成片”的完整示例；`.env`、运行期 `data/`、成片素材库和缓存均不入库。

第 1 集《甜了》RunningHub HappyWan Standard 480p 课程版（46 秒、8 镜、21 句字幕，复用 Seedance 2.5 节点提示词；4 个节点实付约 ¥17.48）：

- 成片：[docs/demo/ep1_happywan_480p.mp4](docs/demo/ep1_happywan_480p.mp4)
- 字幕：[docs/demo/ep1_happywan_480p.srt](docs/demo/ep1_happywan_480p.srt)
- 抽帧：[docs/demo/ep1_happywan_480p_sheet.jpg](docs/demo/ep1_happywan_480p_sheet.jpg)

### 小说下载

小说详情页右上角和书库卡片都提供「下载」按钮，导出 TXT：包含书名、作者、简介、全部章节正文；接口 `GET /api/novels/{novel_id}/download`，文件名按书名生成（如 `灶脉.txt`），UTF-8 带 BOM，Windows 记事本可直接打开。

### 短剧背景音乐库（BGM）

平台内置一套按短剧情绪分类的本地 BGM 库，来源为用户下载的 Bilibili 合集「短剧bgm分类合集」（BV15FWs6XE4W，UP主 CiCi宝藏音乐）：

- 133 首、6 类：高燃逆袭 / 压迫暗黑 / 国风古风 / 伤感宿命 / 动感律动 / 轻松搞笑
- 文件放在 `data/bgm/library/短剧BGM/<分类>/`，索引 `data/bgm/library.json`（运行期数据，不入 Git）
- API：`GET /api/bgm` 曲库；`GET /api/bgm/{id}/audio` 试听；`POST /api/projects/{pid}/episodes/{n}/bgm` 保存本集选曲和音量
- 在「成片制作」下方的「短剧背景音乐库」可按分类选曲、试听、调音量（默认 18%，建议 12%–22%）
- 保存后点「仅后期合成 / 一键制作」时，FFmpeg 把 BGM 循环/裁切到成片时长，按设定音量与原声混合（`normalize=0` + `alimiter`），并把 BGM 信息写入成片 meta；视频生成阶段仍明确禁止配乐，避免和后期 BGM 重复
- 版权提示：音乐仅作本地试听与创作参考；商用/公开发行前请自行向权利人取得授权；音乐文件不随 Git 仓库分发

侧边栏「创作」分组新增「背景音乐」入口（`#/bgm`）：133 首 BGM 按 6 类浏览、搜索、试听、下载；右上角「去项目里选曲」回到项目，再在成片制作中为某一集保存 BGM 和音量。

### 任务中断与「继续执行」

所有后台任务（导入/生成小说、剧本、分镜、导演提示词、素材、视频、课程节点、后期合成、ReAct 审查等）在 **failed / cancelled** 后，任务队列卡片都会显示「继续执行」：

- 人为中断：运行中的任务可点「停止」，状态落为 `cancelled`（不是无限 running），错误提示“任务已被人为中断，可点击继续执行”
- 服务中断：启动时 `recover_stale_jobs` 把 queued/running 任务标成 failed，提示“服务重启，任务被中断；点击继续执行可从断点恢复”
- 继续执行 `POST /api/jobs/{id}/resume`：新建一个同类型、同参数任务，原任务记录 `resumed_by`，新任务记录 `parent_job_id`，避免重复点击
- 小说生成有真正断点：每完成一章写入 `data/tmp/novel_jobs/<job_id>.json`；`generate_novel` 恢复时跳过已完成章节，从下一章续写；正文已落库但索引/图谱中断时，直接从 ingest 继续
- 其他任务按原参数重跑，已生成的资产/镜头/节点通常会被跳过；不会重新生成已完成的显式产物
- 「小说生成器」页在失败/中断时同样显示「继续执行」，刷新页面也会恢复最近一次被中断的小说任务
- 修复了 `script_react` 任务中因 `Project` 局部变量遮蔽导致的 `cannot access local variable 'Project'`，这类失败任务也可继续执行
- 旧任务/没有断点的失败任务继续执行时会按原参数重新开始（例如旧版 08:23 的 10 万字任务），新产生的任务会启用逐章断点
