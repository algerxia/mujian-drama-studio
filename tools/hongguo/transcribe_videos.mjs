#!/usr/bin/env node
/**
 * 把下载好的短剧视频转写为中文文案（对白 + 旁白），用于爆款要素分析。
 *
 * 流程：视频 -> ffmpeg 抽 16k 单声道 mp3 -> 火山方舟音频理解模型转写。
 * 音频和转写结果都带缓存，可断点续跑。
 *
 * 用法：
 *   node tools/hongguo/transcribe_videos.mjs
 *   node tools/hongguo/transcribe_videos.mjs --refresh      # 忽略缓存重转
 *   node tools/hongguo/transcribe_videos.mjs --concurrency 2 --delay 500
 *
 * 输出：
 *   data/hongguo/audio/<series_id>/epXX.mp3
 *   data/hongguo/transcripts/<series_id>/epXX.json
 *   data/hongguo/transcripts/<series_id>/transcript.md
 *   data/hongguo/transcripts.json
 *   data/hongguo/transcripts.csv
 */
import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '../..');
const OUT_DIR = path.join(ROOT, 'data', 'hongguo');
const MANIFEST_FILE = path.join(OUT_DIR, 'videos_manifest.json');
const AUDIO_DIR = path.join(OUT_DIR, 'audio');
const TRANSCRIPT_DIR = path.join(OUT_DIR, 'transcripts');
const COMBINED_JSON = path.join(OUT_DIR, 'transcripts.json');
const COMBINED_CSV = path.join(OUT_DIR, 'transcripts.csv');

const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';

const PROMPT = [
  '请逐字转写这段短剧视频里的中文旁白/对白。按时间顺序用「[MM:SS] 说话人：台词」逐行输出；',
  '说话人尽量用角色名，无法判断时写男声/女声/旁白；听不清写[听不清]，不要推测、不要补写。',
  '最后用以下四行总结：',
  '本集梗概：...',
  '前3秒钩子：...',
  '结尾卡点：...',
  '最抓人的台词：...',
].join('\n');

function parseArgs(argv) {
  const args = { refresh: false, concurrency: 3, delay: 300, maxTokens: 4096, limit: 0, model: process.env.ARK_MODEL || 'doubao-seed-2-0-lite-260428' };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--refresh') args.refresh = true;
    else if (a === '--concurrency') args.concurrency = Math.min(6, Math.max(1, Number(argv[++i]) || 3));
    else if (a === '--delay') args.delay = Math.max(0, Number(argv[++i]) || 0);
    else if (a === '--model') args.model = argv[++i];
    else if (a === '--max-tokens') args.maxTokens = Number(argv[++i]) || 4096;
    else if (a === '--limit') args.limit = Math.max(0, Number(argv[++i]) || 0);
    else if (a === '--help' || a === '-h') {
      console.log('用法: node tools/hongguo/transcribe_videos.mjs [--refresh] [--concurrency 3] [--delay 300] [--model ...] [--max-tokens 4096] [--limit N]');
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

async function writeJson(file, value) {
  await fsp.mkdir(path.dirname(file), { recursive: true });
  const tmp = `${file}.tmp`;
  await fsp.writeFile(tmp, JSON.stringify(value, null, 2), 'utf8');
  await fsp.rename(tmp, file);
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

function loadEnv() {
  const text = fs.readFileSync(path.join(ROOT, '.env'), 'utf8');
  const get = (key) => text.split(/\r?\n/).find((l) => l.startsWith(`${key}=`))?.split('=').slice(1).join('=').trim();
  return {
    apiKey: get('ARK_API_KEY'),
    baseUrl: get('ARK_BASE_URL') || 'https://ark.cn-beijing.volces.com/api/v3',
  };
}

async function extractAudio(videoFile, audioFile, refresh) {
  if (!refresh) {
    try {
      const st = await fsp.stat(audioFile);
      if (st.size > 10000) return { ok: true, skipped: true, bytes: st.size };
    } catch {
      // 继续抽音频
    }
  }
  await fsp.mkdir(path.dirname(audioFile), { recursive: true });
  await fsp.rm(audioFile, { force: true });
  const result = spawnSync(
    'ffmpeg',
    ['-y', '-hide_banner', '-loglevel', 'error', '-i', videoFile, '-vn', '-ac', '1', '-ar', '16000', '-b:a', '64k', audioFile],
    { stdio: 'ignore', timeout: 120000 },
  );
  if (result.error) return { ok: false, error: String(result.error.message ?? result.error) };
  if (result.status !== 0) return { ok: false, error: `ffmpeg exit ${result.status}` };
  const st = await fsp.stat(audioFile).catch(() => null);
  if (!st || st.size < 10000) return { ok: false, error: 'audio file too small' };
  return { ok: true, bytes: st.size };
}

async function callArk({ apiKey, baseUrl }, audioFile, args) {
  const b64 = fs.readFileSync(audioFile).toString('base64');
  const payload = {
    model: args.model,
    messages: [{
      role: 'user',
      content: [
        { type: 'input_audio', input_audio: { data: b64, format: 'mp3' } },
        { type: 'text', text: PROMPT },
      ],
    }],
    max_tokens: args.maxTokens,
    temperature: 0.2,
  };
  let lastError = null;
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    try {
      const res = await fetch(`${baseUrl}/chat/completions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${apiKey}` },
        body: JSON.stringify(payload),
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
      const message = json.choices?.[0]?.message;
      const content = message?.content ?? '';
      if (!content.trim()) {
        lastError = `empty content (finish_reason=${json.choices?.[0]?.finish_reason})`;
        await sleep(1000 * attempt);
        continue;
      }
      return {
        ok: true,
        content,
        finishReason: json.choices?.[0]?.finish_reason ?? null,
        usage: json.usage ?? null,
        model: json.model ?? args.model,
      };
    } catch (err) {
      lastError = String(err?.message ?? err);
      await sleep(1000 * attempt);
    }
  }
  return { ok: false, error: lastError ?? 'unknown error' };
}

function transcriptMarkdown(series) {
  const lines = [];
  lines.push(`# ${series.title}（第 1-${series.episodes.length} 集文案）`);
  lines.push('');
  lines.push(`- 类型：${series.content_type_name ?? '-'}`);
  lines.push(`- 热度：${series.heat ?? '-'}`);
  lines.push(`- 题材：${(series.tags ?? []).join(' / ') || '-'}`);
  lines.push(`- 热播榜名次：${series.hot_rank ?? '-'}`);
  lines.push(`- 真人剧榜名次：${series.human_rank ?? '-'}`);
  lines.push(`- 官方详情页：${series.official_url ?? '-'}`);
  lines.push('');
  lines.push('> 自动语音转写，可能存在同音字/断句误差；仅供内部创作参考。');
  lines.push('');
  for (const ep of series.episodes) {
    lines.push(`## 第 ${ep.episode} 集（${ep.duration_seconds ? `${ep.duration_seconds.toFixed(1)} 秒` : '时长未知'}）`);
    lines.push('');
    lines.push(ep.transcript);
    lines.push('');
  }
  return lines.join('\n');
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const env = loadEnv();
  if (!env.apiKey) throw new Error('缺少 ARK_API_KEY（在 .env 中配置）');

  const manifest = JSON.parse(await fsp.readFile(MANIFEST_FILE, 'utf8'));
  const seriesList = manifest.series.filter((s) => s.downloads?.some((d) => d.status === 'ok'));
  console.log(`[输入] ${seriesList.length} 部短剧，${seriesList.reduce((n, s) => n + s.downloads.filter((d) => d.status === 'ok').length, 0)} 个视频`);

  const allSeries = [];
  const seriesOutputs = new Map(
    seriesList.map((s) => [
      s.series_id,
      {
        series_id: s.series_id,
        title: s.title,
        content_type_name: s.content_type_name,
        hot_rank: s.hot_rank,
        human_rank: s.human_rank,
        heat: s.heat,
        tags: s.tags,
        rating: s.rating,
        official_url: s.official_url,
        episode_cnt: s.episode_cnt,
        episodes: [],
      },
    ]),
  );

  const allTasks = [];
  for (const s of seriesList) {
    for (const d of s.downloads.filter((x) => x.status === 'ok').sort((a, b) => a.episode - b.episode)) {
      allTasks.push({ series: s, download: d });
    }
  }
  const tasks = args.limit > 0 ? allTasks.slice(0, args.limit) : allTasks;
  const total = tasks.length;
  let done = 0;
  let okCount = 0;
  let failCount = 0;

  await mapLimit(tasks, args.concurrency, async ({ series: s, download: d }) => {
    const seriesDir = path.join(TRANSCRIPT_DIR, s.series_id);
    await fsp.mkdir(seriesDir, { recursive: true });
    const episodeLabel = `ep${String(d.episode).padStart(2, '0')}`;
    const transcriptJson = path.join(seriesDir, `${episodeLabel}.json`);
    const audioFile = path.join(AUDIO_DIR, s.series_id, `${episodeLabel}.mp3`);
    const videoFile = path.join(ROOT, d.file);

    let record = null;
    if (!args.refresh) {
      try {
        const cached = JSON.parse(await fsp.readFile(transcriptJson, 'utf8'));
        if (cached.content && cached.content.length > 20) record = cached;
      } catch {
        // 缓存不存在
      }
    }

    if (!record) {
      const audioRes = await extractAudio(videoFile, audioFile, args.refresh);
      if (!audioRes.ok) {
        record = { episode: d.episode, vid: d.vid, error: `audio: ${audioRes.error}`, transcribed_at: nowShanghai() };
        failCount += 1;
      } else {
        const stt = await callArk(env, audioFile, args);
        if (stt.ok) {
          record = {
            episode: d.episode,
            vid: d.vid,
            duration_seconds: d.duration_seconds ?? null,
            model: stt.model,
            finish_reason: stt.finishReason,
            usage: stt.usage,
            content: stt.content,
            audio_file: path.relative(ROOT, audioFile).replace(/\\/g, '/'),
            video_file: d.file,
            transcribed_at: nowShanghai(),
          };
          okCount += 1;
        } else {
          record = { episode: d.episode, vid: d.vid, error: stt.error, transcribed_at: nowShanghai() };
          failCount += 1;
        }
      }
      await writeJson(transcriptJson, record);
    } else {
      okCount += 1;
    }

    done += 1;
    console.log(`[${done}/${total}] ${s.title} ep${d.episode} ${record.error ? '失败: ' + record.error : `成功 ${record.content.length} 字`}`);
    seriesOutputs.get(s.series_id).episodes.push({
      episode: d.episode,
      vid: d.vid,
      duration_seconds: d.duration_seconds ?? null,
      transcript: record.content ?? '',
      error: record.error ?? null,
      usage: record.usage ?? null,
      transcribed_at: record.transcribed_at,
    });
    await sleep(args.delay);
  });

  for (const s of seriesList) {
    const seriesOut = seriesOutputs.get(s.series_id);
    if (seriesOut.episodes.length === 0) continue; // 部分运行（--limit）时跳过未处理的剧
    seriesOut.episodes.sort((a, b) => a.episode - b.episode);
    allSeries.push(seriesOut);
    await fsp.mkdir(path.join(TRANSCRIPT_DIR, s.series_id), { recursive: true });
    await fsp.writeFile(path.join(TRANSCRIPT_DIR, s.series_id, 'transcript.md'), transcriptMarkdown(seriesOut), 'utf8');
  }

  await writeJson(COMBINED_JSON, {
    generated_at: nowShanghai(),
    source: 'hongguoduanju.com 官方网页 video（360p MP4 audio）',
    model: args.model,
    note: '自动语音转写，仅供内部创作参考，可能有同音字/断句误差。',
    series: allSeries,
  });

  const rows = [];
  for (const s of allSeries) {
    for (const ep of s.episodes) {
      rows.push({
        series_id: s.series_id,
        title: s.title,
        content_type_name: s.content_type_name,
        hot_rank: s.hot_rank ?? '',
        human_rank: s.human_rank ?? '',
        episode: ep.episode,
        duration_seconds: ep.duration_seconds ?? '',
        error: ep.error ?? '',
        transcript: ep.transcript,
      });
    }
  }
  await fsp.writeFile(
    COMBINED_CSV,
    toCsv(['series_id', 'title', 'content_type_name', 'hot_rank', 'human_rank', 'episode', 'duration_seconds', 'error', 'transcript'], rows),
    'utf8',
  );

  console.log(`[完成] 转写 ${okCount} 集成功、${failCount} 集失败；系列 ${allSeries.length} 部`);
  console.log(`[输出] ${COMBINED_JSON}`);
}

main().catch((err) => {
  console.error('[失败]', err);
  process.exitCode = 1;
});
