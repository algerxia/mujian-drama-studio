#!/usr/bin/env node
/**
 * 红果短剧「爆款」榜单采集器
 *
 * 通过 openhongguo（非官方 SDK，匿名设备）抓取红果短剧排行榜，
 * 并为每部剧补齐热度、播放量、追剧数、评分、题材标签、演员/角色、简介等信息。
 *
 * 用法：
 *   node tools/hongguo/crawl_hot.mjs                 # 抓取全部榜单 + 补详情
 *   node tools/hongguo/crawl_hot.mjs --refresh       # 忽略详情缓存，全部重新抓
 *   node tools/hongguo/crawl_hot.mjs --max-pages 3   # 每个榜单最多抓 3 页
 *   node tools/hongguo/crawl_hot.mjs --no-details    # 只抓榜单，不补详情
 *
 * 输出（data/hongguo/）：
 *   hot_dramas.json      去重后的短剧明细 + 各榜单成员关系
 *   hot_dramas.csv       短剧明细表（带 BOM，可直接用 Excel 打开）
 *   chart_entries.csv    榜单条目表（一行 = 一部剧在一个榜单上的一行）
 *   raw_charts.json      各榜单原始抓取结果
 *   hot_dramas_report.md 爆款榜单分析报告
 */
import { createClient, OpenhongguoError } from 'openhongguo';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '../..');
const OUT_DIR = path.join(ROOT, 'data', 'hongguo');
const CACHE_DIR = path.join(OUT_DIR, '.cache');
const PROFILE = path.join(HERE, '.profile', 'anonymous.json');

// 榜单 ID 来自红果短剧「短剧排行榜」的目录（shortRank().contents）。
// 想少抓/多抓榜单，直接增删这里的条目即可。
const CHARTS = [
  { key: 'hot_all', content: 'all', contentName: '全部', board: 'ranklist_hot_play_sc', boardName: '热播榜', primary: true },
  { key: 'recommend_all', content: 'all', contentName: '全部', board: 'ranklist_hot_sc', boardName: '推荐榜' },
  { key: 'search_all', content: 'all', contentName: '全部', board: 'ranklist_hot_search_sc', boardName: '热搜榜' },
  { key: 'new_all', content: 'all', contentName: '全部', board: 'ranklist_new_rank_sc', boardName: '新剧榜' },
  { key: 'must_watch_all', content: 'all', contentName: '全部', board: 'ranklist_must_watch', boardName: '必看榜' },
  { key: 'followed_all', content: 'all', contentName: '全部', board: 'ranklist_followed', boardName: '收藏榜' },
  { key: 'chase_update_all', content: 'all', contentName: '全部', board: 'ranklist_chase_update', boardName: '追更榜' },
  { key: 'hot_human', content: 'human', contentName: '真人剧', board: 'human_hot_play', boardName: '热播榜' },
  { key: 'hot_comic', content: 'comic_series_rank', contentName: '漫剧', board: 'comic_series_hot_play', boardName: '热播榜' },
  { key: 'hot_ai', content: 'ai_playlet', contentName: 'AI剧', board: 'ai_playlet_hot_play', boardName: '热播榜' },
  { key: 'recommend_series_album', content: 'series_album', contentName: '系列剧', board: 'series_album_hot_sc', boardName: '推荐榜' },
];

const CONTENT_TYPE = {
  0: '未知',
  1: '真人短剧',
  2: '场景剧',
  3: '专家荐书',
  4: 'PPT 荐书',
  5: '电影',
  6: '电视剧',
  7: '短剧',
  1000: '投放素材',
  1001: 'PUGC',
  1002: '虚拍短剧',
  1003: '合集',
  1004: '漫剧',
};

const STATUS = {
  0: '连载中',
  1: '已完结',
  3: '今日更新',
  4: '停止更新',
};

const RANK_CHANGE_KIND = { 0: '新上榜', 1: '上升', 2: '下降', 3: '不变' };

// ---------------------------------------------------------------------------
// 参数
// ---------------------------------------------------------------------------
function parseArgs(argv) {
  const args = {
    refresh: false,
    noDetails: false,
    maxPages: 10,
    concurrency: 3,
    delay: 250,
  };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--refresh') args.refresh = true;
    else if (a === '--no-details') args.noDetails = true;
    else if (a === '--max-pages') args.maxPages = Math.max(1, Number(argv[++i]) || 10);
    else if (a === '--concurrency') args.concurrency = Math.min(8, Math.max(1, Number(argv[++i]) || 3));
    else if (a === '--delay') args.delay = Math.max(0, Number(argv[++i]) || 0);
    else if (a === '--help' || a === '-h') {
      console.log('用法: node tools/hongguo/crawl_hot.mjs [--refresh] [--no-details] [--max-pages N] [--concurrency N] [--delay MS]');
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
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(new Date());
  const get = (type) => parts.find((p) => p.type === type)?.value ?? '';
  return `${get('year')}-${get('month')}-${get('day')} ${get('hour')}:${get('minute')}:${get('second')} +08:00`;
}

function fmtWan(n) {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return '-';
  const v = Number(n);
  if (v >= 10000) return `${Math.round(v / 10000)}万`;
  return String(v);
}

function fmtScore(n) {
  if (n === null || n === undefined) return '-';
  return `${Number(n).toFixed(1)}`;
}

// 热度展示优先用 App 榜单文案（如「8835万热度」），避免与 App 取整不一致
function heatLabel(drama) {
  if (drama.heat_display) {
    return drama.heat_display.replace(/^红果热度值/, '').replace(/热度$/, '');
  }
  return drama.heat != null ? fmtWan(drama.heat) : '-';
}

function mdEscape(value) {
  return String(value ?? '').replace(/\|/g, '\\|').replace(/\r?\n/g, ' ').trim();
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

// ---------------------------------------------------------------------------
// 详情解析
// ---------------------------------------------------------------------------
function splitNames(text) {
  return String(text ?? '')
    .replace(/^(演员|角色)·/, '')
    .split(/[\s,，、]+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function parseRows(rows = []) {
  const tags = [];
  const actors = [];
  const roles = [];
  const others = [];
  let rating = null;
  let season = null;
  for (const row of rows) {
    switch (row.kind) {
      case 3:
      case 9:
      case 40:
        tags.push(row.text);
        break;
      case 33:
        actors.push(...splitNames(row.text));
        break;
      case 48:
        roles.push(...splitNames(row.text));
        break;
      case 4:
        rating = row.text;
        break;
      case 43:
        season = row.text;
        break;
      default:
        others.push({ kind: row.kind, text: row.text });
    }
  }
  return {
    tags: [...new Set(tags)],
    actors: [...new Set(actors)],
    roles: [...new Set(roles)],
    rating,
    ratingValue: rating ? Number.parseFloat(rating) : null,
    season,
    others,
  };
}

function heatFromScore(score) {
  if (!score) return null;
  const m = String(score).match(/^([\d.]+)(万|亿)热度/);
  if (!m) return null;
  return Math.round(Number.parseFloat(m[1]) * (m[2] === '亿' ? 100000000 : 10000));
}

function buildChartEntries(rawCharts) {
  const entries = [];
  for (const chart of rawCharts) {
    let ordinal = 0;
    for (const item of chart.items) {
      if (!item.series_id) continue;
      const promoted = Boolean(item.promoted);
      if (!promoted) ordinal += 1;
      entries.push({
        chart_key: chart.key,
        chart_name: `${chart.content_name}·${chart.board_name}`,
        content_name: chart.content_name,
        board_name: chart.board_name,
        series_id: item.series_id,
        title: item.title ?? '',
        cover_url: item.cover_url ?? '',
        episode_count: item.episode_count ?? null,
        api_rank: item.rank ?? null,
        api_position: item.position ?? null,
        rank: promoted ? null : ordinal,
        promoted,
        score: item.score ?? null,
        change: item.change ?? null,
      });
    }
  }
  return entries;
}

function buildDramas(entries, details) {
  const byId = new Map();
  for (const entry of entries) {
    let drama = byId.get(entry.series_id);
    if (!drama) {
      const detail = details[entry.series_id]?.data ?? null;
      const rows = parseRows(detail?.rows);
      drama = {
        series_id: entry.series_id,
        title: detail?.title ?? entry.title,
        description: detail?.description ?? '',
        cover_url: detail?.cover_url ?? entry.cover_url ?? '',
        episode_count: detail?.episode_count ?? entry.episode_count ?? null,
        content_type: detail?.content_type ?? null,
        content_type_name: detail?.content_type !== undefined ? (CONTENT_TYPE[detail.content_type] ?? `未知(${detail.content_type})`) : '',
        status: detail?.status ?? null,
        status_name: detail?.status !== undefined ? (STATUS[detail.status] ?? `未知(${detail.status})`) : '',
        heat: detail?.heat ?? null,
        heat_display: '',
        play_count: detail?.play_count ?? null,
        follow_count: detail?.follow_count ?? null,
        digg_count: detail?.digg_count ?? null,
        rating: rows.rating ?? null,
        rating_value: rows.ratingValue ?? null,
        season_label: rows.season ?? null,
        tags: rows.tags,
        actors: rows.actors,
        roles: rows.roles,
        cast: rows.actors.length ? rows.actors : rows.roles,
        cast_type: rows.actors.length ? '演员' : rows.roles.length ? '角色' : '',
        novel: detail?.novel
          ? {
              book_id: detail.novel.book_id,
              title: detail.novel.title,
              short_title: detail.novel.short_title ?? '',
              tags: detail.novel.tags ?? [],
              reads: detail.novel.reads ?? null,
            }
          : null,
        created_at: detail?.created_at ?? null,
        right_text: detail?.right_text ?? '',
        charts: [],
        detail_status: details[entry.series_id]?.error ? 'failed' : detail ? 'ok' : 'missing',
        detail_error: details[entry.series_id]?.error ?? null,
      };
      byId.set(entry.series_id, drama);
    }
    drama.charts.push({
      chart_key: entry.chart_key,
      chart_name: entry.chart_name,
      rank: entry.rank,
      api_rank: entry.api_rank,
      api_position: entry.api_position,
      promoted: entry.promoted,
      score: entry.score,
      change: entry.change,
    });
  }

  const dramas = [...byId.values()];
  for (const drama of dramas) {
    const hotMemberships = drama.charts.filter((c) => c.chart_key.startsWith('hot_') && !c.promoted && c.rank);
    const primary = hotMemberships.find((c) => c.chart_key === 'hot_all') ?? hotMemberships[0];
    if (primary) {
      drama.heat_display = primary.score ?? '';
      if (drama.heat === null) drama.heat = heatFromScore(primary.score);
    }
    if (!drama.heat_display && drama.heat !== null) {
      drama.heat_display = `红果热度值${Math.round(drama.heat / 10000)}万`;
    }
    drama.best_hot_rank = primary?.rank ?? null;
    drama.best_hot_chart = primary?.chart_name ?? null;
    drama.chart_count = drama.charts.filter((c) => !c.promoted).length;
    drama.is_hot_100 = Boolean(drama.charts.some((c) => c.chart_key === 'hot_all' && !c.promoted));
    drama.charts.sort((a, b) => CHARTS.findIndex((c) => c.key === a.chart_key) - CHARTS.findIndex((c) => c.key === b.chart_key));
  }
  dramas.sort((a, b) => {
    const ah = a.heat ?? -1;
    const bh = b.heat ?? -1;
    return bh - ah || (a.title || '').localeCompare(b.title || '', 'zh-CN');
  });
  return dramas;
}

// ---------------------------------------------------------------------------
// 抓取
// ---------------------------------------------------------------------------
async function fetchChart(client, chart, args) {
  const items = [];
  const seen = new Set();
  let cursor;
  let pages = 0;
  let hasMore = false;
  do {
    const page = await client.shortRank({ content: chart.content, board: chart.board, cursor });
    pages += 1;
    for (const item of page.items) {
      if (!item.series_id || seen.has(item.series_id)) continue;
      seen.add(item.series_id);
      items.push(item);
    }
    hasMore = Boolean(page.has_more && page.cursor);
    cursor = hasMore ? page.cursor : undefined;
    if (hasMore && pages < args.maxPages) await sleep(400);
  } while (hasMore && pages < args.maxPages);
  console.log(`[榜单] ${chart.contentName}·${chart.boardName}: ${items.length} 条（${pages} 页${hasMore ? '，已达页数上限' : ''}）`);
  return {
    key: chart.key,
    content: chart.content,
    content_name: chart.contentName,
    board: chart.board,
    board_name: chart.boardName,
    primary: Boolean(chart.primary),
    pages,
    has_more: hasMore,
    fetched_at: nowShanghai(),
    items,
  };
}

async function loadCache() {
  try {
    const text = await fs.readFile(path.join(CACHE_DIR, 'series_details.json'), 'utf8');
    return JSON.parse(text);
  } catch {
    return {};
  }
}

async function writeJson(file, value) {
  await fs.mkdir(path.dirname(file), { recursive: true });
  const tmp = `${file}.tmp`;
  await fs.writeFile(tmp, JSON.stringify(value, null, 2), 'utf8');
  await fs.rename(tmp, file);
}

async function fetchDetails(client, ids, args, cache) {
  const result = { ...cache };
  const queue = ids.filter((id) => args.refresh || !result[id]?.data);
  console.log(`[详情] 需要抓取 ${queue.length} 部（缓存命中 ${ids.length - queue.length} 部）`);
  if (queue.length === 0) return result;

  let next = 0;
  let done = 0;
  let failed = 0;
  let flushChain = Promise.resolve();

  const flush = () => {
    flushChain = flushChain.then(() => writeJson(path.join(CACHE_DIR, 'series_details.json'), result)).catch(() => {});
    return flushChain;
  };

  async function worker() {
    while (true) {
      const index = next;
      next += 1;
      if (index >= queue.length) return;
      const id = queue[index];
      let data = null;
      let error = null;
      for (let attempt = 1; attempt <= 3; attempt += 1) {
        try {
          data = await client.getSeries(id);
          error = null;
          break;
        } catch (err) {
          error = err instanceof OpenhongguoError ? `${err.code}: ${err.message}` : String(err?.message ?? err);
          const retryable = err instanceof OpenhongguoError ? err.retryable : true;
          if (!retryable || attempt === 3) break;
          await sleep(800 * attempt);
        }
      }
      result[id] = { fetched_at: nowShanghai(), data, error };
      done += 1;
      if (error) {
        failed += 1;
        console.warn(`[详情] 失败 ${id}: ${error}`);
      }
      if (done % 25 === 0) {
        console.log(`[详情] 进度 ${done}/${queue.length}（失败 ${failed}）`);
        await flush();
      }
      await sleep(args.delay);
    }
  }

  await Promise.all(Array.from({ length: args.concurrency }, () => worker()));
  await flush();
  console.log(`[详情] 完成 ${done} 部（失败 ${failed}）`);
  return result;
}

// ---------------------------------------------------------------------------
// 输出
// ---------------------------------------------------------------------------
function reportTable(dramas, { limit, showScore = false }) {
  const head = ['排名', '剧名', '类型', '热度', '播放量', '追剧', '评分', '集数', '题材标签', '演员/角色'];
  if (showScore) head.push('榜单分值');
  const lines = [
    `| ${head.join(' | ')} |`,
    `| ${head.map((_, i) => (i === 1 || i === head.length - 1 || i === 8 || i === 9 ? '---' : '---:')).join(' | ')} |`,
  ];
  for (const d of dramas.slice(0, limit)) {
    const row = [
      d.rank ?? '-',
      mdEscape(d.title),
      mdEscape(d.content_type_name || '-'),
      heatLabel(d),
      fmtWan(d.play_count),
      fmtWan(d.follow_count),
      fmtScore(d.rating_value),
      d.episode_count ?? '-',
      mdEscape((d.tags ?? []).slice(0, 3).join(' / ') || '-'),
      mdEscape((d.cast ?? []).slice(0, 2).join(' / ') || '-'),
    ];
    if (showScore) row.push(mdEscape(d.chart_score || '-'));
    lines.push(`| ${row.join(' | ')} |`);
  }
  return lines.join('\n');
}

function buildReport({ charts, entries, dramas, generatedAt }) {
  const byId = new Map(dramas.map((d) => [d.series_id, d]));
  const chartEntries = new Map();
  for (const entry of entries) {
    if (!chartEntries.has(entry.chart_key)) chartEntries.set(entry.chart_key, []);
    chartEntries.get(entry.chart_key).push(entry);
  }
  const chartDramas = (key) => {
    const list = (chartEntries.get(key) ?? [])
      .filter((e) => !e.promoted)
      .map((e) => ({ ...(byId.get(e.series_id) ?? { title: e.title, series_id: e.series_id }), rank: e.rank, chart_score: e.score }))
      .filter((d) => d.series_id)
      .sort((a, b) => a.rank - b.rank);
    return list;
  };

  const primary = chartDramas('hot_all');
  const primaryCount = (chartEntries.get('hot_all') ?? []).filter((e) => !e.promoted).length;

  const lines = [];
  lines.push('# 红果短剧爆款榜');
  lines.push('');
  lines.push(`- 抓取时间：${generatedAt}`);
  lines.push(`- 数据来源：红果短剧 App 匿名接口（通过 [openhongguo](https://github.com/beilunyang/openhongguo) SDK 读取），无需登录`);
  lines.push(`- 抓取范围：${charts.length} 个榜单，共 ${entries.length} 条榜单记录，去重后 ${dramas.length} 部短剧`);
  lines.push(`- 榜单口径：名次为去掉「平台推荐」行后的实际名次；热度为红果热度值（App 展示为「N万热度」）；播放量、追剧数来自短剧详情`);
  lines.push('');
  lines.push('> 说明：榜单为抓取时刻的快照，会随时间变化；数据仅供选题与创作研究参考，请遵守平台条款，不要用于商业转载或大规模分发。');
  lines.push('');
  lines.push('## 一、全站热播榜 TOP 50');
  lines.push('');
  lines.push(reportTable(primary, { limit: 50 }));
  lines.push('');

  for (const [key, title, limit] of [
    ['hot_human', '二、真人剧热播榜 TOP 20', 20],
    ['hot_comic', '三、漫剧热播榜 TOP 20', 20],
    ['hot_ai', '四、AI剧热播榜 TOP 20', 20],
  ]) {
    const list = chartDramas(key);
    if (!list.length) continue;
    lines.push(`## ${title}`);
    lines.push('');
    lines.push(reportTable(list, { limit }));
    if (key === 'hot_ai') {
      lines.push('');
      lines.push('> 注：AI剧榜里的作品在接口中多标注为「漫剧」（AI 动态漫）或「虚拍短剧」，因此「类型」列仍按接口的内容类型显示。');
    }
    lines.push('');
  }

  lines.push('## 五、其他榜单 TOP 10');
  lines.push('');
  const secondaryKeys = new Set(
    charts.filter((c) => !c.primary && !['hot_human', 'hot_comic', 'hot_ai', 'search_all'].includes(c.key)).map((c) => c.key),
  );
  for (const chart of charts.filter((c) => secondaryKeys.has(c.key))) {
    const list = chartDramas(chart.key);
    if (!list.length) continue;
    lines.push(`### ${chart.content_name}·${chart.board_name}`);
    lines.push('');
    lines.push(reportTable(list, { limit: 10, showScore: chart.board_name === '推荐榜' || chart.key === 'search_all' }));
    lines.push('');
  }

  const searchList = chartDramas('search_all');
  if (searchList.length) {
    lines.push('### 热搜榜');
    lines.push('');
    lines.push(reportTable(searchList, { limit: 10, showScore: true }));
    lines.push('');
  }

  // 类型分布
  const typeStats = new Map();
  for (const d of primary) {
    const key = d.content_type_name || '未知';
    const stat = typeStats.get(key) ?? { count: 0, heatSum: 0, heatCount: 0 };
    stat.count += 1;
    if (d.heat != null) {
      stat.heatSum += d.heat;
      stat.heatCount += 1;
    }
    typeStats.set(key, stat);
  }
  lines.push('## 六、全站热播榜类型分布');
  lines.push('');
  lines.push('| 类型 | 部数 | 占比 | 平均热度 |');
  lines.push('| --- | ---: | ---: | ---: |');
  for (const [type, stat] of [...typeStats.entries()].sort((a, b) => b[1].count - a[1].count)) {
    lines.push(`| ${mdEscape(type)} | ${stat.count} | ${((stat.count / primary.length) * 100).toFixed(1)}% | ${stat.heatCount ? fmtWan(stat.heatSum / stat.heatCount) : '-'} |`);
  }
  lines.push('');

  // 题材标签分布
  const tagStats = new Map();
  for (const d of primary) {
    for (const tag of d.tags ?? []) {
      const stat = tagStats.get(tag) ?? { count: 0, heatSum: 0, heatCount: 0 };
      stat.count += 1;
      if (d.heat != null) {
        stat.heatSum += d.heat;
        stat.heatCount += 1;
      }
      tagStats.set(tag, stat);
    }
  }
  lines.push('## 七、全站热播榜题材标签 TOP 20');
  lines.push('');
  lines.push('| 题材标签 | 上榜部数 | 平均热度 |');
  lines.push('| --- | ---: | ---: |');
  for (const [tag, stat] of [...tagStats.entries()].sort((a, b) => b[1].count - a[1].count || b[1].heatSum / b[1].heatCount - a[1].heatSum / a[1].heatCount).slice(0, 20)) {
    lines.push(`| ${mdEscape(tag)} | ${stat.count} | ${stat.heatCount ? fmtWan(stat.heatSum / stat.heatCount) : '-'} |`);
  }
  lines.push('');

  lines.push('## 八、榜单概览');
  lines.push('');
  lines.push('| 榜单 | 条目数 | 其中推荐位 | 抓取页数 |');
  lines.push('| --- | ---: | ---: | ---: |');
  for (const chart of charts) {
    const list = chartEntries.get(chart.key) ?? [];
    const promoted = list.filter((e) => e.promoted).length;
    lines.push(`| ${mdEscape(`${chart.content_name}·${chart.board_name}`)} | ${list.length} | ${promoted} | ${chart.pages} |`);
  }
  lines.push('');
  lines.push(`> 全站热播榜有效名次共 ${primaryCount} 部；上表条目数包含「平台推荐」行。`);
  lines.push('');

  // 多榜在榜
  const multi = dramas
    .filter((d) => d.chart_count >= 2)
    .sort((a, b) => b.chart_count - a.chart_count || (b.heat ?? 0) - (a.heat ?? 0))
    .slice(0, 15);
  if (multi.length) {
    lines.push('## 九、多榜在榜短剧 TOP 15');
    lines.push('');
    lines.push('| 剧名 | 上榜榜单数 | 榜单 | 热度 |');
    lines.push('| --- | ---: | --- | ---: |');
    for (const d of multi) {
      const names = d.charts.filter((c) => !c.promoted).map((c) => c.chart_name).join('、');
      lines.push(`| ${mdEscape(d.title)} | ${d.chart_count} | ${mdEscape(names)} | ${heatLabel(d)} |`);
    }
    lines.push('');
  }

  lines.push('## 数据文件');
  lines.push('');
  lines.push('- `hot_dramas.json`：去重后的短剧明细（热度、播放量、追剧、评分、题材标签、演员/角色、简介、原著小说、榜单成员关系）');
  lines.push('- `hot_dramas.csv`：短剧明细表（UTF-8 BOM，可直接用 Excel 打开）');
  lines.push('- `chart_entries.csv`：榜单条目表（每行 = 一部剧在一个榜单上的一行）');
  lines.push('- `raw_charts.json`：各榜单原始抓取结果');
  lines.push('');
  return lines.join('\n');
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  await fs.mkdir(OUT_DIR, { recursive: true });
  await fs.mkdir(CACHE_DIR, { recursive: true });

  const debug = process.env.HONGGUO_DEBUG === '1';
  const client = await createClient({
    profile: PROFILE,
    log: debug ? (line) => console.error('[sdk]', line) : undefined,
  });

  const generatedAt = nowShanghai();
  console.log(`[开始] ${generatedAt}`);

  // 1. 榜单
  const rawCharts = [];
  for (const chart of CHARTS) {
    rawCharts.push(await fetchChart(client, chart, args));
    await sleep(300);
  }
  await writeJson(path.join(OUT_DIR, 'raw_charts.json'), {
    generated_at: generatedAt,
    source: 'hongguo shortRank (openhongguo)',
    charts: rawCharts,
  });

  const entries = buildChartEntries(rawCharts);
  const ids = [...new Set(entries.map((e) => e.series_id))];
  console.log(`[汇总] 榜单条目 ${entries.length} 条，去重后 ${ids.length} 部短剧`);

  // 2. 详情
  let details = {};
  if (!args.noDetails) {
    const cache = args.refresh ? {} : await loadCache();
    details = await fetchDetails(client, ids, args, cache);
  }

  // 3. 数据集
  const dramas = buildDramas(entries, details);
  const dataset = {
    generated_at: generatedAt,
    source: {
      name: '红果短剧',
      api: '短剧排行榜（shortRank）与短剧详情（getSeries）',
      sdk: 'openhongguo',
      profile: 'anonymous device',
    },
    notes: [
      '名次为去掉「平台推荐」行后的实际名次。',
      '热度为红果热度值原始数字；heat_display 为 App 展示文案。',
      'play_count 为总播放量，follow_count 为追剧/关注数（以接口返回为准）。',
      '榜单为抓取时刻快照，会随时间变化。',
    ],
    charts: CHARTS.map((c) => ({ ...c })),
    dramas,
  };
  await writeJson(path.join(OUT_DIR, 'hot_dramas.json'), dataset);

  const dramaColumns = [
    'best_hot_rank',
    'title',
    'series_id',
    'content_type_name',
    'heat',
    'heat_display',
    'play_count',
    'follow_count',
    'rating_value',
    'episode_count',
    'tags',
    'cast',
    'cast_type',
    'season_label',
    'novel_title',
    'created_at',
    'chart_count',
    'charts',
    'description',
  ];
  const dramaRows = dramas.map((d) => ({
    best_hot_rank: d.best_hot_rank ?? '',
    title: d.title,
    series_id: d.series_id,
    content_type_name: d.content_type_name,
    heat: d.heat ?? '',
    heat_display: d.heat_display,
    play_count: d.play_count ?? '',
    follow_count: d.follow_count ?? '',
    rating_value: d.rating_value ?? '',
    episode_count: d.episode_count ?? '',
    tags: (d.tags ?? []).join('|'),
    cast: (d.cast ?? []).join('|'),
    cast_type: d.cast_type,
    season_label: d.season_label ?? '',
    novel_title: d.novel?.title ?? '',
    created_at: d.created_at ?? '',
    chart_count: d.chart_count,
    charts: d.charts.filter((c) => !c.promoted).map((c) => `${c.chart_name}#${c.rank}`).join('; '),
    description: d.description,
  }));
  await fs.writeFile(path.join(OUT_DIR, 'hot_dramas.csv'), toCsv(dramaColumns, dramaRows), 'utf8');

  const entryColumns = ['chart_key', 'chart_name', 'rank', 'promoted', 'score', 'series_id', 'title', 'episode_count', 'api_position', 'api_rank', 'change'];
  const entryRows = entries.map((e) => ({
    chart_key: e.chart_key,
    chart_name: e.chart_name,
    rank: e.rank ?? '',
    promoted: e.promoted ? 'Y' : '',
    score: e.score ?? '',
    series_id: e.series_id,
    title: e.title,
    episode_count: e.episode_count ?? '',
    api_position: e.api_position ?? '',
    api_rank: e.api_rank ?? '',
    change: e.change ? `${RANK_CHANGE_KIND[e.change.kind] ?? e.change.kind}${e.change.places ? ` ${e.change.places}` : ''}` : '',
  }));
  await fs.writeFile(path.join(OUT_DIR, 'chart_entries.csv'), toCsv(entryColumns, entryRows), 'utf8');

  // 4. 报告
  const report = buildReport({ charts: rawCharts, entries, dramas, generatedAt });
  await fs.writeFile(path.join(OUT_DIR, 'hot_dramas_report.md'), report, 'utf8');

  const top = dramas
    .map((d) => ({
      drama: d,
      hot: d.charts.find((c) => c.chart_key === 'hot_all' && !c.promoted),
    }))
    .filter((x) => x.hot)
    .sort((a, b) => a.hot.rank - b.hot.rank)
    .slice(0, 10);
  console.log(`[完成] 短剧 ${dramas.length} 部，输出目录 ${OUT_DIR}`);
  console.log('[热播榜 Top 10]');
  for (const { drama: d, hot } of top) {
    console.log(`  #${hot.rank} ${d.title} | 热度 ${hot.score || d.heat_display || '-'} | 播放 ${fmtWan(d.play_count)} | 类型 ${d.content_type_name || '-'}`);
  }
}

main().catch((err) => {
  console.error('[失败]', err);
  process.exitCode = 1;
});
