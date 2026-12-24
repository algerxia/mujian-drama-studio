#!/usr/bin/env node
/**
 * 爆款要素分析：读取视频转写文案 + 榜单元数据，逐部抽取结构化的"爆款要素"，
 * 再汇总成跨剧规律报告。
 *
 * 用法：
 *   node tools/hongguo/analyze_hits.mjs
 *   node tools/hongguo/analyze_hits.mjs --refresh        # 忽略逐部缓存重分析
 *   node tools/hongguo/analyze_hits.mjs --concurrency 3
 *
 * 输出：
 *   data/hongguo/hit_elements/<series_id>.json   单部剧结构化分析
 *   data/hongguo/hit_elements/analysis.json       全部单部结果 + 聚合统计
 *   data/hongguo/hit_elements/analysis.csv        单部结果平表
 *   data/hongguo/hit_elements/synthesis.json      跨剧规律综合
 *   data/hongguo/hot_elements_report.md           最终报告
 */
import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '../..');
const OUT_DIR = path.join(ROOT, 'data', 'hongguo');
const ANALYSIS_DIR = path.join(OUT_DIR, 'hit_elements');
const REPORT_FILE = path.join(OUT_DIR, 'hot_elements_report.md');

const HOOK_TYPES = ['身份反差', '当众羞辱', '退婚/背叛', '死亡/重生', '穿越/穿书', '系统/金手指降临', '危机求生', '悬念倒叙', '强冲突对峙', '日常温情', '其他'];
const GOLDEN_TYPES = ['系统', '重生/预知', '穿越/穿书', '隐藏身份', '血脉/天赋', '空间/法宝', '信息差', '能力型', '无', '其他'];
const CONFLICT_TYPES = ['家庭/亲情', '婚恋/情感', '职场/商战', '权谋/朝堂', '复仇/打脸', '生存/末世', '修仙/升级', '悬疑/探案', '其他'];
const CLIFF_TYPES = ['身份即将暴露', '强敌登场', '反转/误会', '危机倒计时', '关系变化', '新地图/新任务', '真相揭示', '其他'];

function parseArgs(argv) {
  const args = { refresh: false, concurrency: 3, delay: 300, model: process.env.ARK_MODEL || 'doubao-seed-2-0-lite-260428', limit: 0 };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--refresh') args.refresh = true;
    else if (a === '--concurrency') args.concurrency = Math.min(6, Math.max(1, Number(argv[++i]) || 3));
    else if (a === '--delay') args.delay = Math.max(0, Number(argv[++i]) || 0);
    else if (a === '--model') args.model = argv[++i];
    else if (a === '--limit') args.limit = Math.max(0, Number(argv[++i]) || 0);
    else if (a === '--help' || a === '-h') {
      console.log('用法: node tools/hongguo/analyze_hits.mjs [--refresh] [--concurrency 3] [--delay 300] [--model ...] [--limit N]');
      process.exit(0);
    } else {
      console.warn(`未知参数，已忽略: ${a}`);
    }
  }
  return args;
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function nowShanghai() {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
  }).formatToParts(new Date());
  const get = (type) => parts.find((p) => p.type === type)?.value ?? '';
  return `${get('year')}-${get('month')}-${get('day')} ${get('hour')}:${get('minute')}:${get('second')} +08:00`;
}

function csvCell(value) {
  const s = value === null || value === undefined ? '' : String(value);
  return `"${s.replace(/"/g, '""')}"`;
}
function toCsv(columns, rows) {
  const lines = [columns.map(csvCell).join(',')];
  for (const row of rows) lines.push(columns.map((col) => csvCell(row[col])).join(','));
  return `\uFEFF${lines.join('\r\n')}\r\n`;
}

function mdCell(value) {
  return String(value ?? '').replace(/\|/g, '\\|').replace(/\r?\n/g, ' ').trim();
}

function parseJsonLoose(text) {
  let t = String(text ?? '').trim();
  t = t.replace(/^```(?:json)?\s*/i, '').replace(/```\s*$/i, '').trim();
  try {
    return JSON.parse(t);
  } catch {
    const first = t.indexOf('{');
    const last = t.lastIndexOf('}');
    if (first >= 0 && last > first) return JSON.parse(t.slice(first, last + 1));
    throw new Error('无法解析模型输出为 JSON');
  }
}

function normalizeEnum(value, allowed) {
  const v = String(value ?? '').trim();
  if (allowed.includes(v)) return v;
  for (const item of allowed) {
    if (item !== '其他' && v.includes(item)) return item;
  }
  return '其他';
}

function normalizeAnalysis(raw) {
  const a = raw && typeof raw === 'object' ? raw : {};
  const golden = a.golden_finger && typeof a.golden_finger === 'object' ? a.golden_finger : {};
  const protagonist = a.protagonist && typeof a.protagonist === 'object' ? a.protagonist : {};
  const opening3 = a.opening_3s && typeof a.opening_3s === 'object' ? a.opening_3s : {};
  return {
    one_line_premise: String(a.one_line_premise ?? ''),
    protagonist: {
      identity: String(protagonist.identity ?? ''),
      starting_situation: String(protagonist.starting_situation ?? ''),
      goal: String(protagonist.goal ?? ''),
      edge: String(protagonist.edge ?? ''),
    },
    antagonist_or_pressure: String(a.antagonist_or_pressure ?? ''),
    golden_finger: {
      type: normalizeEnum(golden.type, GOLDEN_TYPES),
      description: String(golden.description ?? ''),
    },
    opening_hook_type: normalizeEnum(a.opening_hook_type, HOOK_TYPES),
    opening_3s: {
      content: String(opening3.content ?? ''),
      strategy: String(opening3.strategy ?? ''),
    },
    opening_30s: String(a.opening_30s ?? ''),
    core_conflict: normalizeEnum(a.core_conflict, CONFLICT_TYPES),
    episode_endings: Array.isArray(a.episode_endings)
      ? a.episode_endings.map((x) => ({
          episode: Number(x.episode) || null,
          cliffhanger_type: normalizeEnum(x.cliffhanger_type, CLIFF_TYPES),
          summary: String(x.summary ?? ''),
        }))
      : [],
    escalation_pattern: String(a.escalation_pattern ?? ''),
    payoff_types: Array.isArray(a.payoff_types) ? a.payoff_types.map(String).filter(Boolean) : [],
    tropes: Array.isArray(a.tropes) ? [...new Set(a.tropes.map(String).filter(Boolean))] : [],
    cliffhanger_types: Array.isArray(a.cliffhanger_types)
      ? [...new Set(a.cliffhanger_types.map((x) => normalizeEnum(x, CLIFF_TYPES)))]
      : [],
    formula: String(a.formula ?? ''),
    key_lines: Array.isArray(a.key_lines) ? a.key_lines.map(String).filter(Boolean) : [],
    why_it_hits: Array.isArray(a.why_it_hits) ? a.why_it_hits.map(String).filter(Boolean) : [],
    takeaways: Array.isArray(a.takeaways) ? a.takeaways.map(String).filter(Boolean) : [],
  };
}

function loadEnv() {
  const text = fs.readFileSync(path.join(ROOT, '.env'), 'utf8');
  const get = (key) => text.split(/\r?\n/).find((l) => l.startsWith(`${key}=`))?.split('=').slice(1).join('=').trim();
  return {
    apiKey: get('ARK_API_KEY'),
    baseUrl: get('ARK_BASE_URL') || 'https://ark.cn-beijing.volces.com/api/v3',
  };
}

async function chat(env, model, messages, maxTokens = 4096) {
  let lastError = null;
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    try {
      const res = await fetch(`${env.baseUrl}/chat/completions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${env.apiKey}` },
        body: JSON.stringify({ model, messages, max_tokens: maxTokens, temperature: 0.2 }),
        signal: AbortSignal.timeout(300000),
      });
      const text = await res.text();
      if (!res.ok) {
        lastError = `HTTP ${res.status}: ${text.slice(0, 300)}`;
        if (res.status === 429 || res.status >= 500) {
          await sleep(1500 * attempt);
          continue;
        }
        break;
      }
      const json = JSON.parse(text);
      const choice = json.choices?.[0];
      const content = choice?.message?.content ?? '';
      if (!content.trim()) {
        lastError = `empty content (finish_reason=${choice?.finish_reason})`;
        await sleep(1000 * attempt);
        continue;
      }
      return { ok: true, content, finishReason: choice?.finish_reason ?? null, usage: json.usage ?? null, model: json.model ?? model };
    } catch (err) {
      lastError = String(err?.message ?? err);
      await sleep(1000 * attempt);
    }
  }
  return { ok: false, error: lastError ?? 'unknown error' };
}

function buildAnalysisPrompt(series, meta) {
  const episodes = series.episodes
    .filter((ep) => ep.transcript && ep.transcript.length > 20)
    .map((ep) => `【第${ep.episode}集】\n${ep.transcript.slice(0, 4000)}`)
    .join('\n\n');
  const description = meta?.description ?? '';
  const tags = (meta?.tags ?? series.tags ?? []).join(' / ');
  const system = '你是严格的竖屏短剧爆款分析师。只依据给定文案和元数据，不编造剧情；不要编造未提供的指标（播放量、完播率、留存率、转化率、用户画像、行业均值等）；原因/启示允许推测，但请用“可能”等措辞。只输出合法 JSON，不要 markdown 代码块，不要额外解释。';
  const user = `请分析下面这部红果短剧前几集的爆款要素。

短剧信息：
- 剧名：${series.title}
- 类型：${series.content_type_name ?? '-'}
- 热度：${series.heat ?? '-'}
- 榜单名次：热播榜 ${series.hot_rank ?? '-'} / 真人剧榜 ${series.human_rank ?? '-'}
- 平台标签：${tags || '-'}
- 总集数：${meta?.episode_count ?? series.episode_cnt ?? '-'}
- 简介：${description || '-'}

前几集语音转写文案：
${episodes}

请输出一个 JSON 对象，字段如下（枚举字段必须从给定选项中原样选一个）：
{
  "one_line_premise": "一句话故事核（不超过40字）",
  "protagonist": {"identity": "主角身份", "starting_situation": "开场处境", "goal": "目标/欲望", "edge": "能力/优势"},
  "antagonist_or_pressure": "主要压迫者或困境",
  "golden_finger": {"type": "系统|重生/预知|穿越/穿书|隐藏身份|血脉/天赋|空间/法宝|信息差|能力型|无|其他 中选一个", "description": "具体说明"},
  "opening_hook_type": "身份反差|当众羞辱|退婚/背叛|死亡/重生|穿越/穿书|系统/金手指降临|危机求生|悬念倒叙|强冲突对峙|日常温情|其他 中选一个",
  "opening_3s": {"content": "前3秒发生了什么/说了什么", "strategy": "用了什么钩子手法"},
  "opening_30s": "前30秒的钩子展开方式",
  "core_conflict": "家庭/亲情|婚恋/情感|职场/商战|权谋/朝堂|复仇/打脸|生存/末世|修仙/升级|悬疑/探案|其他 中选一个",
  "episode_endings": [{"episode": 1, "cliffhanger_type": "身份即将暴露|强敌登场|反转/误会|危机倒计时|关系变化|新地图/新任务|真相揭示|其他 中选一个", "summary": "结尾卡点简述"}],
  "escalation_pattern": "前几集冲突如何递进/升级（1-2句）",
  "payoff_types": ["爽点/情绪价值类型，如 打脸、装逼、护短、逆袭、甜宠、虐心、悬疑解密等"],
  "tropes": ["题材/桥段标签，最多6个"],
  "cliffhanger_types": ["前几集常见的卡点类型，最多3个"],
  "formula": "可复用的爆款公式（一句话，包含主角+金手指+冲突+爽点）",
  "key_lines": ["3-5句最抓人的原台词，必须来自文案"],
  "why_it_hits": ["2-3条它可能成为爆款的原因"],
  "takeaways": ["2-3条对我们做短剧的启示"]
}`;
  return { system, user };
}

function statLine(label, list, limit = 8) {
  return `${label}：${list.slice(0, limit).map(([k, v]) => `${k} ${v} 部`).join('、')}`;
}

function buildSynthesisPrompt({ stats, perSeries, sample }) {
  const byType = Object.entries(stats.byContentType)
    .map(([type, g]) => `${type}（${g.count} 部）：${statLine('核心冲突', g.conflicts, 3)}；${statLine('金手指', g.golden, 2)}；${statLine('开场钩子', g.hooks, 3)}`)
    .join('；');
  const statsSummary = [
    `样本：${sample.seriesCount} 部剧（漫剧 27 部、真人短剧 10 部），前 5 集共 ${sample.episodeCount} 集。`,
    statLine('开场钩子', stats.openingHookTypes),
    statLine('金手指', stats.goldenFingerTypes),
    statLine('核心冲突', stats.coreConflicts),
    `${statLine('结尾卡点', stats.cliffhangerTypes)}；另有 ${stats.cliffhangerOther} 部含无法归类的卡点（其他）`,
    statLine('爽点', stats.payoffTypes, 8),
    `分类型统计：${byType}`,
  ].join('\n');
  const condensed = perSeries.map((s) => ({
    title: s.title,
    type: s.content_type_name,
    hot_rank: s.hot_rank,
    human_rank: s.human_rank,
    premise: s.analysis.one_line_premise,
    opening_hook_type: s.analysis.opening_hook_type,
    golden_finger: `${s.analysis.golden_finger.type}：${s.analysis.golden_finger.description}`,
    core_conflict: s.analysis.core_conflict,
    cliffhanger_types: s.analysis.cliffhanger_types,
    tropes: s.analysis.tropes,
    payoff_types: s.analysis.payoff_types,
    formula: s.analysis.formula,
  }));
  const system = '你是短剧内容策略负责人。请只依据给定数据做归纳，不要虚构数据；不得编造任何比例、完播率、留存率、转化率、用户画像或行业均值；没有数据支持的结论要明确标注“样本未覆盖”；把“基于统计的发现”和“创作建议”区分开。严禁使用“所有”“必然”“普遍高于行业均值”等绝对化或未测量的表述；概括时写“在本样本中”并尽量附上给定部数/占比。凡是引用比例，必须直接使用“关键统计”里的部数/百分比，不得四舍五入成“7成以上”等模糊说法。不要从单个类别计数推断并集覆盖率或跨剧覆盖，除非数据明确给出；不要用“均/全部”概括逐部结果。不要把“其他”当成一种有效类型来总结。只输出合法 JSON。';
  const user = `下面是从红果短剧热播榜头部样本（${sample.seriesCount} 部剧、${sample.episodeCount} 集开场文案）中抽取的结构化爆款要素。请做跨剧归纳。

样本说明：${sample.note}
关键统计（以下数字请直接引用，不要改写或四舍五入）：
${statsSummary}

聚合统计 JSON：
${JSON.stringify(stats, null, 2)}

逐部摘要：
${JSON.stringify(condensed, null, 2)}

请输出 JSON，字段：
{
  "top_findings": ["5-8条最重要的跨剧规律，每条一句，尽量带数字或案例"],
  "opening_formula": "开场3-30秒最有效的钩子公式（2-3句）",
  "golden_finger_rules": ["3-5条金手指/主角优势的设计规律"],
  "escalation_rules": ["3-5条前几集冲突升级/节奏规律"],
  "cliffhanger_rules": ["3-5条结尾卡点规律"],
  "genre_differences": ["3-5条漫剧与真人剧、不同题材之间的差异"],
  "reusable_formulas": [{"name": "公式名", "formula": "一句话公式", "examples": ["剧名"]}],
  "creator_checklist": ["8-12条可直接执行的创作/改编检查项"],
  "risks": ["2-3条这种样本分析的局限或误用风险"]
}
reusable_formulas 给 3-5 个，examples 只引用逐部摘要里真实存在的剧名。`;
  return { system, user };
}

async function mapLimit(items, limit, fn) {
  let next = 0;
  const workers = Array.from({ length: Math.min(limit, items.length) }, async () => {
    while (true) {
      const index = next;
      next += 1;
      if (index >= items.length) return;
      await fn(items[index], index);
    }
  });
  await Promise.all(workers);
}

function tally(list) {
  const map = new Map();
  for (const item of list) map.set(item, (map.get(item) ?? 0) + 1);
  return [...map.entries()].sort((a, b) => b[1] - a[1]);
}

function topExamples(series, keyFn, limit = 5) {
  return series
    .slice()
    .sort((a, b) => (a.hot_rank ?? 999) - (b.hot_rank ?? 999) || (a.human_rank ?? 999) - (b.human_rank ?? 999))
    .filter((s) => keyFn(s.analysis))
    .slice(0, limit);
}

function renderReport({ generatedAt, sample, stats, perSeries, synthesis, metaById }) {
  const lines = [];
  lines.push('# 红果短剧爆款要素分析（热播榜头部样本 · 前几集）');
  lines.push('');
  lines.push(`- 生成时间：${generatedAt}`);
  lines.push(`- 样本：热播榜 Top 30 + 真人剧热播榜 Top 10，共 ${sample.seriesCount} 部剧、${sample.episodeCount} 集开场文案`);
  lines.push(`- 视频来源：红果短剧官方网页（hongguoduanju.com）匿名可看的前几集，360p 完整 MP4`);
  lines.push(`- 文案来源：视频音轨自动语音转写；分析模型：${sample.model}`);
  lines.push(`- 数据口径：只基于每部剧前 5 集的文案与榜单元数据，不含完整季剧情`);
  lines.push('');
  lines.push('> 说明：这是头部热播样本的共性观察，没有与低播放样本做对照，因此只能作为选题与写法参考，不能当作严格因果结论。样本、文案和自动转写均可能带来偏差；数据仅供内部创作研究，非商用，不批量传播原剧内容。');
  lines.push('');

  lines.push('## 一、核心发现');
  lines.push('');
  for (const f of synthesis.top_findings ?? []) lines.push(`- ${f}`);
  lines.push('');
  lines.push('> 注：核心发现由模型基于样本统计和逐部文案归纳；样本没有低播放对照组，也没有平台完播率/留存率数据，涉及效果判断的表述只能当作创作假设，不能当作已证实的因果结论。');
  lines.push('');

  lines.push('## 二、样本概览');
  lines.push('');
  lines.push('| 类型 | 部数 | 占比 |');
  lines.push('| --- | ---: | ---: |');
  const typeRows = tally(perSeries.map((s) => s.content_type_name || '未知'));
  for (const [type, count] of typeRows) {
    lines.push(`| ${mdCell(type)} | ${count} | ${((count / sample.seriesCount) * 100).toFixed(1)}% |`);
  }
  lines.push('');
  lines.push(`- 共 ${sample.episodeCount} 集文案，平均每集 ${sample.avgDuration.toFixed(1)} 秒；${sample.seriesWithVideo} 部至少 1 集有完整视频。`);
  lines.push(`- 视频总大小约 ${sample.totalGB.toFixed(2)} GB。`);
  lines.push('');
  lines.push('### 全站热播榜 Top 10 样本');
  lines.push('');
  lines.push('| 名次 | 剧名 | 类型 | 热度 | 金手指 | 开场钩子 | 核心冲突 |');
  lines.push('| ---: | --- | --- | ---: | --- | --- | --- |');
  for (const s of perSeries.filter((x) => x.hot_rank && x.hot_rank <= 10).sort((a, b) => a.hot_rank - b.hot_rank)) {
    lines.push(`| ${s.hot_rank} | ${mdCell(s.title)} | ${mdCell(s.content_type_name)} | ${mdCell(s.heat)} | ${mdCell(s.analysis.golden_finger.type)} | ${mdCell(s.analysis.opening_hook_type)} | ${mdCell(s.analysis.core_conflict)} |`);
  }
  lines.push('');

  lines.push('## 三、开场钩子：3 秒抓人，30 秒立局');
  lines.push('');
  lines.push(`**开场钩子类型分布（共 ${perSeries.length} 部）**`);
  lines.push('');
  lines.push('');
  lines.push('| 开场钩子类型 | 部数 | 占比 | 代表剧集 |');
  lines.push('| --- | ---: | ---: | --- |');
  for (const [type, count] of stats.openingHookTypes) {
    const examples = topExamples(perSeries, (a) => a.opening_hook_type === type, 3).map((s) => s.title).join('、');
    lines.push(`| ${mdCell(type)} | ${count} | ${((count / perSeries.length) * 100).toFixed(1)}% | ${mdCell(examples)} |`);
  }
  lines.push('');
  lines.push(`**开场公式：** ${synthesis.opening_formula ?? ''}`);
  lines.push('');
  const hookExamples = topExamples(perSeries, (a) => a.opening_3s.content, 6);
  if (hookExamples.length) {
    lines.push('**前 3 秒写法样本：**');
    lines.push('');
    lines.push('| 剧名 | 开场钩子 | 前 3 秒内容 | 手法 |');
    lines.push('| --- | --- | --- | --- |');
    for (const s of hookExamples) {
      lines.push(`| ${mdCell(s.title)} | ${mdCell(s.analysis.opening_hook_type)} | ${mdCell(s.analysis.opening_3s.content)} | ${mdCell(s.analysis.opening_3s.strategy)} |`);
    }
    lines.push('');
  }

  lines.push('## 四、金手指与主角设定');
  lines.push('');
  lines.push('| 金手指类型 | 部数 | 占比 | 代表剧集 |');
  lines.push('| --- | ---: | ---: | --- |');
  for (const [type, count] of stats.goldenFingerTypes) {
    const examples = topExamples(perSeries, (a) => a.golden_finger.type === type, 3).map((s) => s.title).join('、');
    lines.push(`| ${mdCell(type)} | ${count} | ${((count / perSeries.length) * 100).toFixed(1)}% | ${mdCell(examples)} |`);
  }
  lines.push('');
  lines.push('> 以下条目是基于样本的创作归纳/建议，不是统计因果。');
  lines.push('');
  for (const r of synthesis.golden_finger_rules ?? []) lines.push(`- ${r}`);
  lines.push('');

  lines.push('## 五、冲突升级与五集节奏');
  lines.push('');
  lines.push('| 核心冲突 | 部数 | 占比 | 代表剧集 |');
  lines.push('| --- | ---: | ---: | --- |');
  for (const [type, count] of stats.coreConflicts) {
    const examples = topExamples(perSeries, (a) => a.core_conflict === type, 3).map((s) => s.title).join('、');
    lines.push(`| ${mdCell(type)} | ${count} | ${((count / perSeries.length) * 100).toFixed(1)}% | ${mdCell(examples)} |`);
  }
  lines.push('');
  lines.push('> 以下条目是基于样本的创作归纳/建议，不是统计因果。');
  lines.push('');
  for (const r of synthesis.escalation_rules ?? []) lines.push(`- ${r}`);
  lines.push('');
  lines.push('**典型节奏写法：**');
  lines.push('');
  const escalationExamples = topExamples(perSeries, (a) => a.escalation_pattern, 5);
  for (const s of escalationExamples) {
    lines.push(`- **${s.title}**：${s.analysis.escalation_pattern}`);
  }
  lines.push('');

  lines.push('## 六、结尾卡点');
  lines.push('');
  lines.push('| 卡点类型（每部可出现多个） | 出现次数 |');
  lines.push('| --- | ---: |');
  for (const [type, count] of stats.cliffhangerTypes) lines.push(`| ${mdCell(type)} | ${count} |`);
  lines.push('');
  if (stats.cliffhangerOther) {
    lines.push(`> 另有 ${stats.cliffhangerOther} 部包含未能归入上述类型的卡点（记为“其他”），未计入上表。`);
    lines.push('');
  }
  lines.push('> 以下条目是基于样本的创作归纳/建议，不是统计因果。');
  lines.push('');
  for (const r of synthesis.cliffhanger_rules ?? []) lines.push(`- ${r}`);
  lines.push('');

  lines.push('## 七、题材标签与爽点');
  lines.push('');
  lines.push('**高频题材/桥段标签**');
  lines.push('');
  lines.push('| 标签 | 部数 |');
  lines.push('| --- | ---: |');
  for (const [tag, count] of stats.tropes.slice(0, 20)) lines.push(`| ${mdCell(tag)} | ${count} |`);
  lines.push('');
  lines.push('**高频爽点/情绪价值**');
  lines.push('');
  lines.push('| 爽点类型 | 部数 |');
  lines.push('| --- | ---: |');
  for (const [tag, count] of stats.payoffTypes.slice(0, 15)) lines.push(`| ${mdCell(tag)} | ${count} |`);
  lines.push('');

  lines.push('## 八、类型差异（漫剧 vs 真人剧）');
  lines.push('');
  lines.push('| 类型 | 部数 | 头部开场钩子 Top 3 | 头部金手指 Top 2 | 核心冲突 Top 2 |');
  lines.push('| --- | ---: | --- | --- | --- |');
  for (const [type, group] of Object.entries(stats.byContentType)) {
    lines.push(`| ${mdCell(type)} | ${group.count} | ${mdCell(group.hooks.slice(0, 3).map(([k, v]) => `${k}(${v})`).join('、'))} | ${mdCell(group.golden.slice(0, 2).map(([k, v]) => `${k}(${v})`).join('、'))} | ${mdCell(group.conflicts.slice(0, 2).map(([k, v]) => `${k}(${v})`).join('、'))} |`);
  }
  lines.push('');
  for (const r of synthesis.genre_differences ?? []) lines.push(`- ${r}`);
  lines.push('');

  lines.push('## 九、可复用爆款公式');
  lines.push('');
  lines.push('> 以下公式为基于样本的创作建议摘要，案例均来自本次 37 部样本。');
  lines.push('');
  for (const f of synthesis.reusable_formulas ?? []) {
    lines.push(`### ${f.name}`);
    lines.push('');
    lines.push(`**公式：** ${f.formula}`);
    lines.push('');
    if (f.examples?.length) lines.push(`**案例：** ${f.examples.join('、')}`);
    lines.push('');
  }

  lines.push('## 十、创作/改编落地清单');
  lines.push('');
  lines.push('> 以下为创作建议清单，不是平台官方规则；数字阈值（如“3 秒”“2 分钟”）是经验建议，不是本次样本统计得出的唯一标准。');
  lines.push('');
  for (const item of synthesis.creator_checklist ?? []) lines.push(`- [ ] ${item}`);
  lines.push('');

  lines.push('## 十一、局限与风险');
  lines.push('');
  for (const r of synthesis.risks ?? []) lines.push(`- ${r}`);
  lines.push('');
  lines.push('- 只看了每部前几集，不代表整季或全剧的完整结构；续季剧的开场还受前作认知影响。');
  lines.push('- 自动语音转写可能有同音字、漏句、说话人归属错误；引用台词前建议回看原视频核对。');
  lines.push('- 样本全部来自当前热播榜头部，存在幸存者偏差；没有低播放对照组。');
  lines.push('');

  lines.push('## 十二、分剧速查表');
  lines.push('');
  lines.push('| 剧名 | 类型 | 热播榜 | 开场钩子 | 金手指 | 核心冲突 | 一句话公式 |');
  lines.push('| --- | --- | ---: | --- | --- | --- | --- |');
  for (const s of perSeries) {
    lines.push(`| ${mdCell(s.title)} | ${mdCell(s.content_type_name)} | ${s.hot_rank ?? '-'} | ${mdCell(s.analysis.opening_hook_type)} | ${mdCell(s.analysis.golden_finger.type)} | ${mdCell(s.analysis.core_conflict)} | ${mdCell(s.analysis.formula)} |`);
  }
  lines.push('');
  lines.push('## 数据文件');
  lines.push('');
  lines.push('- `videos/`：下载的 MP4 视频（360p，按 series_id 分目录）');
  lines.push('- `videos_manifest.csv` / `videos_manifest.json`：视频清单、集数、时长、来源');
  lines.push('- `transcripts.json` / `transcripts.csv`：语音转写文案');
  lines.push('- `hit_elements/analysis.json`：每部剧的结构化爆款要素');
  lines.push('- `hit_elements/analysis.csv`：单部要素平表');
  lines.push('- `hit_elements/synthesis.json`：跨剧综合分析');
  lines.push('- `hot_elements_report.md`：本报告');
  lines.push('');
  return lines.join('\n');
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const env = loadEnv();
  if (!env.apiKey) throw new Error('缺少 ARK_API_KEY（在 .env 中配置）');
  await fsp.mkdir(ANALYSIS_DIR, { recursive: true });

  const transcripts = JSON.parse(await fsp.readFile(path.join(OUT_DIR, 'transcripts.json'), 'utf8'));
  const manifest = JSON.parse(await fsp.readFile(path.join(OUT_DIR, 'videos_manifest.json'), 'utf8'));
  const hot = JSON.parse(await fsp.readFile(path.join(OUT_DIR, 'hot_dramas.json'), 'utf8'));
  const metaById = new Map(hot.dramas.map((d) => [d.series_id, d]));

  let seriesList = transcripts.series.filter((s) => s.episodes.some((ep) => ep.transcript && ep.transcript.length > 20));
  if (args.limit > 0) {
    seriesList = seriesList.slice().sort((a, b) => (a.hot_rank ?? 999) - (b.hot_rank ?? 999)).slice(0, args.limit);
  }
  const manifestById = new Map(manifest.series.map((s) => [s.series_id, s]));
  console.log(`[输入] ${seriesList.length} 部剧进行分析`);

  const generatedAt = nowShanghai();
  let done = 0;
  const results = [];
  await mapLimit(seriesList, args.concurrency, async (series) => {
    const cacheFile = path.join(ANALYSIS_DIR, `${series.series_id}.json`);
    let record = null;
    if (!args.refresh) {
      try {
        const cached = JSON.parse(await fsp.readFile(cacheFile, 'utf8'));
        if (cached.analysis && cached.analysis.opening_hook_type) record = cached;
      } catch {
        // 没有缓存
      }
    }

    if (!record) {
      const meta = metaById.get(series.series_id) ?? manifestById.get(series.series_id) ?? {};
      const { system, user } = buildAnalysisPrompt(series, meta);
      const res = await chat(env, args.model, [
        { role: 'system', content: system },
        { role: 'user', content: user },
      ], 4096);
      if (!res.ok) {
        record = {
          series_id: series.series_id, title: series.title, content_type_name: series.content_type_name,
          hot_rank: series.hot_rank, human_rank: series.human_rank, heat: series.heat,
          error: res.error, generated_at: nowShanghai(),
        };
      } else {
        try {
          const analysis = normalizeAnalysis(parseJsonLoose(res.content));
          record = {
            series_id: series.series_id,
            title: series.title,
            content_type_name: series.content_type_name,
            hot_rank: series.hot_rank,
            human_rank: series.human_rank,
            heat: series.heat,
            model: res.model,
            generated_at: nowShanghai(),
            usage: res.usage,
            analysis,
            raw_content: res.content,
          };
        } catch (err) {
          record = {
            series_id: series.series_id, title: series.title, content_type_name: series.content_type_name,
            hot_rank: series.hot_rank, human_rank: series.human_rank, heat: series.heat,
            error: `JSON 解析失败: ${err.message}`, raw_content: res.content, generated_at: nowShanghai(),
          };
        }
      }
      await fsp.writeFile(cacheFile, JSON.stringify(record, null, 2), 'utf8');
    }

    done += 1;
    if (record.error) console.warn(`[${done}/${seriesList.length}] ${series.title} 失败: ${record.error}`);
    else console.log(`[${done}/${seriesList.length}] ${series.title} | ${record.analysis.opening_hook_type} | ${record.analysis.golden_finger.type}`);
    results.push(record);
    await sleep(args.delay);
  });

  results.sort((a, b) => (a.hot_rank ?? 999) - (b.hot_rank ?? 999) || (a.human_rank ?? 999) - (b.human_rank ?? 999));
  const perSeries = results.filter((r) => !r.error && r.analysis);

  const hookCounts = tally(perSeries.map((s) => s.analysis.opening_hook_type));
  const goldenCounts = tally(perSeries.map((s) => s.analysis.golden_finger.type));
  const conflictCounts = tally(perSeries.map((s) => s.analysis.core_conflict));
  const cliffRaw = tally(perSeries.flatMap((s) => [...new Set(s.analysis.cliffhanger_types)]));
  const cliffOther = cliffRaw.find(([k]) => k === '其他')?.[1] ?? 0;
  const cliffCounts = cliffRaw.filter(([k]) => k !== '其他');
  const tropeCounts = tally(perSeries.flatMap((s) => [...new Set(s.analysis.tropes)]));
  const payoffCounts = tally(perSeries.flatMap((s) => [...new Set(s.analysis.payoff_types)]));

  const byContentType = {};
  for (const [type, count] of tally(perSeries.map((s) => s.content_type_name || '未知'))) {
    const group = perSeries.filter((s) => (s.content_type_name || '未知') === type);
    byContentType[type] = {
      count,
      hooks: tally(group.map((s) => s.analysis.opening_hook_type)),
      golden: tally(group.map((s) => s.analysis.golden_finger.type)),
      conflicts: tally(group.map((s) => s.analysis.core_conflict)),
    };
  }

  const allDownloads = manifest.series.flatMap((s) => s.downloads.filter((d) => d.status === 'ok'));
  const durations = allDownloads.map((d) => d.duration_seconds).filter((x) => Number.isFinite(x));
  const totalBytes = allDownloads.reduce((n, d) => n + (d.bytes ?? 0), 0);
  const sample = {
    seriesCount: perSeries.length,
    seriesWithVideo: perSeries.length,
    episodeCount: allDownloads.length,
    avgDuration: durations.length ? durations.reduce((a, b) => a + b, 0) / durations.length : 0,
    totalGB: totalBytes / 1073741824,
    model: args.model,
    note: `热播榜 Top 30 + 真人剧榜 Top 10 的前几集，共 ${perSeries.length} 部剧、${allDownloads.length} 集视频文案（360p）`,
  };
  const stats = {
    openingHookTypes: hookCounts,
    goldenFingerTypes: goldenCounts,
    coreConflicts: conflictCounts,
    cliffhangerTypes: cliffCounts,
    cliffhangerOther: cliffOther,
    tropes: tropeCounts,
    payoffTypes: payoffCounts,
    byContentType,
  };

  const analysisJson = {
    generated_at: generatedAt,
    model: args.model,
    sample,
    notes: [
      'opening_hook_type、golden_finger.type、core_conflict、cliffhanger_types 为模型按固定枚举从文案中归纳的结果。',
      'why_it_hits / takeaways 是模型基于文案的创作推测，不是平台数据或已证实的因果结论。',
      '长尾题材/爽点标签为模型自由抽取，存在同义表述（如“悬疑解密/悬念解密”）；汇总时未做人工合并。',
    ],
    stats,
    series: results,
  };
  await fsp.writeFile(path.join(ANALYSIS_DIR, 'analysis.json'), JSON.stringify(analysisJson, null, 2), 'utf8');

  const rows = results.map((r) => {
    const a = r.analysis ?? {};
    return {
      series_id: r.series_id,
      title: r.title,
      content_type_name: r.content_type_name,
      hot_rank: r.hot_rank ?? '',
      human_rank: r.human_rank ?? '',
      heat: r.heat ?? '',
      error: r.error ?? '',
      one_line_premise: a.one_line_premise ?? '',
      opening_hook_type: a.opening_hook_type ?? '',
      golden_finger_type: a.golden_finger?.type ?? '',
      golden_finger_desc: a.golden_finger?.description ?? '',
      core_conflict: a.core_conflict ?? '',
      cliffhanger_types: (a.cliffhanger_types ?? []).join('|'),
      tropes: (a.tropes ?? []).join('|'),
      payoff_types: (a.payoff_types ?? []).join('|'),
      formula: a.formula ?? '',
      key_lines: (a.key_lines ?? []).join(' | '),
      why_it_hits: (a.why_it_hits ?? []).join(' | '),
      takeaways: (a.takeaways ?? []).join(' | '),
    };
  });
  await fsp.writeFile(
    path.join(ANALYSIS_DIR, 'analysis.csv'),
    toCsv(
      ['series_id', 'title', 'content_type_name', 'hot_rank', 'human_rank', 'heat', 'error', 'one_line_premise', 'opening_hook_type', 'golden_finger_type', 'golden_finger_desc', 'core_conflict', 'cliffhanger_types', 'tropes', 'payoff_types', 'formula', 'key_lines', 'why_it_hits', 'takeaways'],
      rows,
    ),
    'utf8',
  );

  console.log('[综合] 生成跨剧规律...');
  const { system, user } = buildSynthesisPrompt({ stats, perSeries, sample });
  const synthRes = await chat(env, args.model, [
    { role: 'system', content: system },
    { role: 'user', content: user },
  ], 4096);
  let synthesis = {};
  if (!synthRes.ok) {
    console.error('[综合] 失败:', synthRes.error);
    synthesis = { top_findings: [], creator_checklist: [], risks: ['综合分析调用失败，请检查模型接口。'] };
  } else {
    try {
      synthesis = parseJsonLoose(synthRes.content);
    } catch (err) {
      console.error('[综合] JSON 解析失败:', err.message);
      synthesis = { top_findings: [], creator_checklist: [], risks: [`综合分析 JSON 解析失败：${err.message}`], raw_content: synthRes.content };
    }
  }
  await fsp.writeFile(path.join(ANALYSIS_DIR, 'synthesis.json'), JSON.stringify({ generated_at: nowShanghai(), model: args.model, sample, stats, synthesis, usage: synthRes.usage ?? null, raw_content: synthRes.content ?? null }, null, 2), 'utf8');

  const report = renderReport({ generatedAt, sample, stats, perSeries, synthesis, metaById });
  await fsp.writeFile(REPORT_FILE, report, 'utf8');
  console.log(`[完成] 分析 ${perSeries.length} 部，报告 ${REPORT_FILE}`);
}

main().catch((err) => {
  console.error('[失败]', err);
  process.exitCode = 1;
});
