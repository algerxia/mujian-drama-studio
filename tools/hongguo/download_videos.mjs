#!/usr/bin/env node
/**
 * 下载红果短剧爆款样本视频（官方网页 fallback-play-info 返回的完整 360p MP4，前 N 集）
 *
 * 数据来源：hongguoduanju.com 官方网页的详情页 + 匿名可用的 fallback-play-info 接口。
 * 默认样本：全站热播榜 Top 30 + 真人剧热播榜 Top 10，每部前 5 集。
 *
 * 用法：
 *   node tools/hongguo/download_videos.mjs
 *   node tools/hongguo/download_videos.mjs --top 50 --human-top 10 --episodes 5
 *   node tools/hongguo/download_videos.mjs --top 10 --episodes 1 --concurrency 2
 *   node tools/hongguo/download_videos.mjs --refresh   # 已下载文件也重新下载
 *
 * 输出（data/hongguo/videos/、data/hongguo/videos_manifest.json/.csv）
 */
import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { Readable } from 'node:stream';
import { pipeline } from 'node:stream/promises';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '../..');
const OUT_DIR = path.join(ROOT, 'data', 'hongguo');
const VIDEO_DIR = path.join(OUT_DIR, 'videos');
const MANIFEST_FILE = path.join(OUT_DIR, 'videos_manifest.json');
const CSV_FILE = path.join(OUT_DIR, 'videos_manifest.csv');

const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
const SITE = 'https://hongguoduanju.com';
const REFERER = `${SITE}/`;
const FALLBACK_PLAY_API = `${SITE}/api/video/protected/fallback-play-info`;

function parseArgs(argv) {
  const args = {
    top: 30,
    humanTop: 10,
    episodes: 5,
    concurrency: 3,
    delay: 250,
    refresh: false,
    dryRun: false,
    detailRetries: 3,
  };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--top') args.top = Math.max(0, Number(argv[++i]) || 0);
    else if (a === '--human-top') args.humanTop = Math.max(0, Number(argv[++i]) || 0);
    else if (a === '--episodes') args.episodes = Math.max(1, Number(argv[++i]) || 5);
    else if (a === '--concurrency') args.concurrency = Math.min(6, Math.max(1, Number(argv[++i]) || 3));
    else if (a === '--delay') args.delay = Math.max(0, Number(argv[++i]) || 0);
    else if (a === '--refresh') args.refresh = true;
    else if (a === '--dry-run') args.dryRun = true;
    else if (a === '--detail-retries') args.detailRetries = Math.min(5, Math.max(1, Number(argv[++i]) || 1));
    else if (a === '--help' || a === '-h') {
      console.log('用法: node tools/hongguo/download_videos.mjs [--top 30] [--human-top 10] [--episodes 5] [--concurrency 3] [--delay 250] [--detail-retries 3] [--refresh] [--dry-run]');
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

function csvCell(value) {
  const s = value === null || value === undefined ? '' : String(value);
  return `"${s.replace(/"/g, '""')}"`;
}

function toCsv(columns, rows) {
  const lines = [columns.map(csvCell).join(',')];
  for (const row of rows) lines.push(columns.map((col) => csvCell(row[col])).join(','));
  return `\uFEFF${lines.join('\r\n')}\r\n`;
}

/** 从详情页 HTML 中提取 `_ROUTER_DATA = {...}` 的 JSON。 */
function extractRouterData(html) {
  const marker = '_ROUTER_DATA = {';
  const start = html.indexOf(marker);
  if (start < 0) throw new Error('页面中没有找到 _ROUTER_DATA');
  const jsonStart = html.indexOf('{', start);
  let depth = 0;
  let inStr = false;
  let esc = false;
  for (let i = jsonStart; i < html.length; i += 1) {
    const ch = html[i];
    if (inStr) {
      if (esc) esc = false;
      else if (ch === '\\') esc = true;
      else if (ch === '"') inStr = false;
    } else if (ch === '"') inStr = true;
    else if (ch === '{') depth += 1;
    else if (ch === '}') {
      depth -= 1;
      if (depth === 0) return JSON.parse(html.slice(jsonStart, i + 1));
    }
  }
  throw new Error('_ROUTER_DATA JSON 未闭合');
}

function rankTop(dramas, chartKey, n) {
  if (!n) return [];
  return dramas
    .map((drama) => ({ drama, membership: drama.charts.find((c) => c.chart_key === chartKey && !c.promoted) }))
    .filter((x) => x.membership)
    .sort((a, b) => a.membership.rank - b.membership.rank)
    .slice(0, n);
}

function selectTargets(dataset, args) {
  const hot = rankTop(dataset.dramas, 'hot_all', args.top).map(({ drama, membership }) => ({
    drama,
    hot_rank: membership.rank,
    human_rank: null,
  }));
  const human = rankTop(dataset.dramas, 'hot_human', args.humanTop);
  const byId = new Map(hot.map((t) => [t.drama.series_id, t]));
  for (const { drama, membership } of human) {
    const existing = byId.get(drama.series_id);
    if (existing) existing.human_rank = membership.rank;
    else byId.set(drama.series_id, { drama, hot_rank: null, human_rank: membership.rank });
  }
  return [...byId.values()];
}

async function fetchSeriesInfo(target) {
  const seriesId = target.drama.series_id;
  const url = `${SITE}/detail?series_id=${seriesId}`;
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    try {
      const res = await fetch(url, { headers: { 'User-Agent': UA, 'Accept-Language': 'zh-CN,zh;q=0.9' } });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const html = await res.text();
      const state = extractRouterData(html);
      const page = state.loaderData?.detail_page;
      const sd = page?.seriesDetail;
      if (!sd) throw new Error('seriesDetail 缺失');
      const social = page.seriesSocialInfo ?? {};
      return {
        series_id: seriesId,
        title: sd.series_name ?? target.drama.title,
        content_type_name: target.drama.content_type_name,
        hot_rank: target.hot_rank,
        human_rank: target.human_rank,
        heat: social.hot_score_data?.text ?? target.drama.heat_display,
        tags: sd.tags ?? [],
        official_url: url,
        detail_fetched_at: nowShanghai(),
        episode_cnt: sd.episode_cnt ?? null,
        accessible_episode_cnt: sd.accessible_episode_cnt ?? null,
        pay_type: sd.pay_type ?? null,
        vid_list: sd.vid_list ?? [],
        rating: social.rating ?? null,
        rank_label: social.rank_label ?? '',
        favorite_count: social.series_favorite_count ?? null,
        like_count: social.series_like_count ?? null,
        downloads: [],
      };
    } catch (err) {
      if (attempt === 3) {
        return {
          series_id: seriesId,
          title: target.drama.title,
          content_type_name: target.drama.content_type_name,
          hot_rank: target.hot_rank,
          human_rank: target.human_rank,
          heat: target.drama.heat_display,
          tags: target.drama.tags ?? [],
          official_url: url,
          detail_fetched_at: nowShanghai(),
          error: String(err?.message ?? err),
          vid_list: [],
          downloads: [],
        };
      }
      await sleep(700 * attempt);
    }
  }
}

async function probeMedia(file) {
  const tmp = `${file}.ffprobe.json`;
  let fd = null;
  try {
    // 沙箱里 Node 的 stdout 管道会 spawn EPERM，这里把 ffprobe 的 stdout 直接重定向到普通文件
    fd = fs.openSync(tmp, 'w');
    const result = spawnSync(
      'ffprobe',
      ['-v', 'error', '-show_entries', 'format=duration:stream=codec_type', '-of', 'json', file],
      { stdio: ['ignore', fd, 'ignore'], timeout: 30000 },
    );
    fs.closeSync(fd);
    fd = null;
    if (result.error) throw result.error;
    const json = JSON.parse(fs.readFileSync(tmp, 'utf8'));
    const streams = json.streams ?? [];
    return {
      duration: Number(json.format?.duration ?? 0),
      hasVideo: streams.some((s) => s.codec_type === 'video'),
      hasAudio: streams.some((s) => s.codec_type === 'audio'),
    };
  } catch (err) {
    return { duration: 0, hasVideo: false, hasAudio: false, error: String(err?.message ?? err) };
  } finally {
    if (fd !== null) fs.closeSync(fd);
    await fsp.rm(tmp, { force: true }).catch(() => {});
  }
}

/** 调官方网页的 fallback-play-info，拿到可下载的完整 MP4 地址（360p，匿名可用）。 */
async function resolveFallbackUrl(seriesId, vid) {
  const referer = `${SITE}/player/${seriesId}/${vid}`;
  let lastError = null;
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    try {
      const res = await fetch(FALLBACK_PLAY_API, {
        method: 'POST',
        headers: {
          'User-Agent': UA,
          Referer: referer,
          Origin: SITE,
          'Content-Type': 'application/json',
          Accept: 'application/json, text/plain, */*',
        },
        body: JSON.stringify({ item_id: vid, force_refresh: attempt > 1 }),
      });
      const text = await res.text();
      if (!res.ok) {
        lastError = `fallback-play-info HTTP ${res.status}: ${text.slice(0, 200)}`;
        if ([401, 403, 404].includes(res.status)) break;
        throw new Error(lastError);
      }
      const json = JSON.parse(text);
      if (!json.main_url) {
        lastError = `fallback-play-info 无 main_url: ${text.slice(0, 200)}`;
        throw new Error(lastError);
      }
      return { url: json.main_url, expiresAt: json.url_expire ?? null };
    } catch (err) {
      lastError = String(err?.message ?? err);
      if (attempt < 3) await sleep(600 * attempt);
    }
  }
  throw new Error(lastError ?? 'fallback-play-info 失败');
}

async function downloadEpisode(seriesId, episode, vid, args) {
  const dir = path.join(VIDEO_DIR, seriesId);
  await fsp.mkdir(dir, { recursive: true });
  const filename = `ep${String(episode).padStart(2, '0')}_${vid}.mp4`;
  const finalPath = path.join(dir, filename);
  const relativeFile = path.relative(ROOT, finalPath).replace(/\\/g, '/');

  if (!args.refresh) {
    try {
      const st = await fsp.stat(finalPath);
      if (st.size > 100000) {
        const probe = await probeMedia(finalPath);
        if (probe.duration > 20 && probe.hasAudio) {
          return {
            episode, vid, file: relativeFile, bytes: st.size, status: 'ok', skipped: true,
            duration_seconds: Math.round(probe.duration * 100) / 100, media: 'fallback-360p',
          };
        }
        // 旧文件是 10 秒预览或损坏文件，删掉重下
        await fsp.rm(finalPath, { force: true });
      }
    } catch {
      // 文件不存在，继续下载
    }
  }

  const partPath = `${finalPath}.part`;
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    try {
      const { url, expiresAt } = await resolveFallbackUrl(seriesId, vid);
      const res = await fetch(url, {
        headers: { 'User-Agent': UA, Referer: REFERER, Accept: 'video/mp4,video/*;q=0.9,*/*;q=0.8' },
      });
      if (res.status === 404) {
        return { episode, vid, file: relativeFile, bytes: 0, status: 'missing', error: 'HTTP 404' };
      }
      if (!res.ok) throw new Error(`media HTTP ${res.status}`);
      const contentType = res.headers.get('content-type') ?? '';
      if (contentType && !contentType.includes('video') && !contentType.includes('octet-stream')) {
        throw new Error(`unexpected content-type: ${contentType}`);
      }
      await fsp.rm(partPath, { force: true });
      await pipeline(Readable.fromWeb(res.body), fs.createWriteStream(partPath));
      const st = await fsp.stat(partPath);
      const expected = Number(res.headers.get('content-length'));
      if (st.size < 100000 || (Number.isFinite(expected) && expected > 0 && st.size !== expected)) {
        throw new Error(`incomplete file: ${st.size}/${expected || '?'} bytes`);
      }
      // ffprobe 对 .part 扩展名不友好，先重命名再校验；失败再删除重试
      await fsp.rename(partPath, finalPath);
      const probe = await probeMedia(finalPath);
      if (!(probe.duration > 20) || !probe.hasAudio || !probe.hasVideo) {
        await fsp.rm(finalPath, { force: true });
        throw new Error(`不是完整可播放视频（duration=${probe.duration}, audio=${probe.hasAudio}, video=${probe.hasVideo}, probeError=${probe.error ?? ''}）`);
      }
      return {
        episode,
        vid,
        url,
        file: relativeFile,
        bytes: st.size,
        status: 'ok',
        fetched_at: nowShanghai(),
        duration_seconds: Math.round(probe.duration * 100) / 100,
        media: 'fallback-360p',
        source_expires_at: expiresAt,
      };
    } catch (err) {
      await fsp.rm(partPath, { force: true }).catch(() => {});
      if (attempt === 3) {
        return { episode, vid, file: relativeFile, bytes: 0, status: 'failed', error: String(err?.message ?? err) };
      }
      await sleep(800 * attempt);
    }
  }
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

async function main() {
  const args = parseArgs(process.argv.slice(2));
  await fsp.mkdir(VIDEO_DIR, { recursive: true });

  const dataset = JSON.parse(await fsp.readFile(path.join(OUT_DIR, 'hot_dramas.json'), 'utf8'));
  const targets = selectTargets(dataset, args);
  let previousManifest = null;
  try {
    previousManifest = JSON.parse(await fsp.readFile(MANIFEST_FILE, 'utf8'));
  } catch {
    // 首次运行没有旧清单
  }
  const previousById = new Map((previousManifest?.series ?? []).map((s) => [s.series_id, s]));
  console.log(`[样本] 热播榜 Top ${args.top} + 真人剧 Top ${args.humanTop} => ${targets.length} 部；每部前 ${args.episodes} 集`);

  if (args.dryRun) {
    for (const t of targets) {
      console.log(`${t.hot_rank ? `#${t.hot_rank}` : `真人#${t.human_rank}`} ${t.drama.title} (${t.drama.series_id}) ${t.drama.content_type_name}`);
    }
    return;
  }

  // 1. 逐部读取官方详情页，拿到前几集的 vid
  const seriesInfos = targets.map((t) => ({
    ...t,
    info: null,
    downloads: [],
  }));
  let metaDone = 0;
  await mapLimit(seriesInfos, 2, async (entry) => {
    let info = await fetchSeriesInfo(entry);
    // 详情页返回的可看集数会有波动；多取几次，选 vid_list 最长的结果
    for (let r = 1; r < args.detailRetries && (info.vid_list?.length ?? 0) < args.episodes; r += 1) {
      await sleep(500);
      const alt = await fetchSeriesInfo(entry);
      if ((alt.vid_list?.length ?? 0) > (info.vid_list?.length ?? 0)) info = alt;
    }
    entry.info = info;
    // 合并上一轮清单里的已下载记录，避免本次返回集数更少时丢失记录
    const oldDownloads = previousById.get(info.series_id)?.downloads ?? [];
    info.downloads = oldDownloads.map((d) => ({ ...d }));
    metaDone += 1;
    console.log(`[详情 ${metaDone}/${seriesInfos.length}] ${info.title} | 可看 ${info.accessible_episode_cnt}/${info.episode_cnt} 集 | vid ${info.vid_list?.length ?? 0}`);
    await sleep(args.delay);
  });

  // 2. 组装下载队列（新 vid_list 覆盖同集旧记录，但保留已下载的集）
  const queue = [];
  for (const entry of seriesInfos) {
    const info = entry.info;
    if (!info || info.error) continue;
    const vids = new Map();
    for (const d of info.downloads) {
      if (d.vid && d.episode) vids.set(d.episode, d.vid);
    }
    (info.vid_list ?? []).slice(0, args.episodes).forEach((vid, i) => vids.set(i + 1, vid));
    for (let episode = 1; episode <= args.episodes; episode += 1) {
      const vid = vids.get(episode);
      if (vid) queue.push({ entry, episode, vid });
    }
  }
  console.log(`[下载] 共 ${queue.length} 个视频，并发 ${args.concurrency}`);

  let done = 0;
  let ok = 0;
  let missing = 0;
  let failed = 0;
  let bytes = 0;
  let lastSave = Date.now();
  const saveManifest = async () => {
    const manifest = buildManifest(seriesInfos, targets, args);
    await fsp.writeFile(MANIFEST_FILE, JSON.stringify(manifest, null, 2), 'utf8');
    lastSave = Date.now();
  };

  await mapLimit(queue, args.concurrency, async (task) => {
    const result = await downloadEpisode(task.entry.info.series_id, task.episode, task.vid, args);
    task.entry.info.downloads.push({ ...result, vid: task.vid, url: result.url });
    done += 1;
    if (result.status === 'ok') {
      ok += 1;
      bytes += result.bytes;
    } else if (result.status === 'missing') missing += 1;
    else failed += 1;
    if (done % 10 === 0 || done === queue.length) {
      console.log(`[下载] ${done}/${queue.length} 成功 ${ok} 缺失 ${missing} 失败 ${failed} 共 ${(bytes / 1048576).toFixed(1)} MB`);
    }
    if (Date.now() - lastSave > 15000) await saveManifest();
    await sleep(args.delay);
  });

  for (const entry of seriesInfos) {
    const info = entry.info;
    if (!info) continue;
    // 按集数排序，并保留缺失的集
    const byEpisode = new Map();
    for (const d of info.downloads) byEpisode.set(d.episode, d);
    info.downloads = [...byEpisode.values()].sort((a, b) => a.episode - b.episode);
  }

  await saveManifest();
  const manifest = buildManifest(seriesInfos, targets, args);
  const rows = [];
  for (const s of manifest.series) {
    for (const d of s.downloads) {
      rows.push({
        series_id: s.series_id,
        title: s.title,
        content_type_name: s.content_type_name,
        hot_rank: s.hot_rank ?? '',
        human_rank: s.human_rank ?? '',
        episode: d.episode,
        vid: d.vid,
        status: d.status,
        bytes: d.bytes,
        duration_seconds: d.duration_seconds ?? '',
        media: d.media ?? '',
        file: d.file,
        error: d.error ?? '',
      });
    }
  }
  await fsp.writeFile(
    CSV_FILE,
    toCsv(['series_id', 'title', 'content_type_name', 'hot_rank', 'human_rank', 'episode', 'vid', 'status', 'bytes', 'duration_seconds', 'media', 'file', 'error'], rows),
    'utf8',
  );

  const okSeries = manifest.series.filter((s) => s.downloads.some((d) => d.status === 'ok')).length;
  console.log(`[完成] ${manifest.series.length} 部，${okSeries} 部至少 1 集成功；视频 ${ok} 个成功、${missing} 个缺失、${failed} 个失败；共 ${(bytes / 1048576).toFixed(1)} MB`);
  console.log(`[清单] ${MANIFEST_FILE}`);
}

function buildManifest(seriesInfos, targets, args) {
  const series = seriesInfos.map((entry) => {
    const info = entry.info ?? {};
    return {
      series_id: info.series_id ?? entry.drama.series_id,
      title: info.title ?? entry.drama.title,
      content_type_name: info.content_type_name ?? entry.drama.content_type_name,
      hot_rank: info.hot_rank ?? entry.hot_rank ?? null,
      human_rank: info.human_rank ?? entry.human_rank ?? null,
      heat: info.heat ?? entry.drama.heat_display,
      tags: info.tags ?? entry.drama.tags ?? [],
      official_url: info.official_url ?? null,
      detail_fetched_at: info.detail_fetched_at ?? null,
      episode_cnt: info.episode_cnt ?? null,
      accessible_episode_cnt: info.accessible_episode_cnt ?? null,
      pay_type: info.pay_type ?? null,
      vid_list: info.vid_list ?? [],
      rating: info.rating ?? null,
      rank_label: info.rank_label ?? '',
      favorite_count: info.favorite_count ?? null,
      like_count: info.like_count ?? null,
      error: info.error ?? null,
      downloads: info.downloads ?? [],
    };
  });
  return {
    generated_at: nowShanghai(),
    source: 'hongguoduanju.com 官方网页 fallback-play-info（匿名可看的前几集，完整 360p MP4，含音轨）',
    note: '仅用于个人学习、选题与创作参考，不作为商用，不批量传播原剧内容。',
    selection: {
      hot_top: args.top,
      human_top: args.humanTop,
      episodes_per_series: args.episodes,
      hot_snapshot: 'data/hongguo/hot_dramas.json',
    },
    totals: {
      series: series.length,
      videos_ok: series.reduce((n, s) => n + s.downloads.filter((d) => d.status === 'ok').length, 0),
      videos_missing: series.reduce((n, s) => n + s.downloads.filter((d) => d.status === 'missing').length, 0),
      videos_failed: series.reduce((n, s) => n + s.downloads.filter((d) => d.status === 'failed').length, 0),
      bytes: series.reduce((n, s) => n + s.downloads.filter((d) => d.status === 'ok').reduce((a, d) => a + (d.bytes ?? 0), 0), 0),
    },
    series,
  };
}

main().catch((err) => {
  console.error('[失败]', err);
  process.exitCode = 1;
});
