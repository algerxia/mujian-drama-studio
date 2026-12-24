"""年代 / 季节 / 服装 / 环境一致性规则。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Entity, Episode, Project, Scene

WINTER_KW = (
    "冬", "雪", "寒", "冷", "腊月", "除夕", "春节", "大寒", "初冬", "深冬", "冬夜",
    "风雪", "雪夜", "冰", "厚棉", "棉袄", "围巾",
)
SUMMER_KW = ("夏", "暑", "炎热", "蝉鸣", "盛夏", "初夏", "夏日", "酷热")


def detect_season(db: Session, project: Project, scene: Scene | None = None) -> str:
    parts: list[str] = []
    if scene is not None:
        parts += [scene.title or "", scene.action or "", scene.time_of_day or "", scene.notes or ""]
    episodes = db.execute(select(Episode).where(Episode.project_id == project.id)).scalars().all()
    for ep in episodes:
        scenes = db.execute(select(Scene).where(Scene.episode_id == ep.id)).scalars().all()
        for sc in scenes:
            parts += [sc.title or "", sc.action or "", sc.time_of_day or "", sc.notes or ""]
    time_entities = db.execute(
        select(Entity).where(Entity.novel_id == project.novel_id, Entity.type == "time")
    ).scalars().all()
    parts += [e.name or "" for e in time_entities]
    text = " ".join(parts)
    if any(k in text for k in WINTER_KW):
        return "winter"
    if any(k in text for k in SUMMER_KW):
        return "summer"
    return "unknown"


def season_context(db: Session, project: Project, scene: Scene | None = None) -> dict[str, str]:
    season = detect_season(db, project, scene)
    if season == "winter":
        return {
            "season": "winter",
            "zh": (
                "当前为冬季/雪天：所有人物必须穿厚冬装（厚棉袄、长衫、长裤或厚长裙配靴子、围巾），"
                "严禁光腿、短裙、连衣裙、短袖、凉鞋等夏季装束；环境需保持冬季细节（积雪、寒风、呼气白雾等）一致。"
            ),
            "en": (
                "Winter setting with snow: every visible character wears warm winter clothing — thick padded cotton coat, "
                "long trousers or long thick skirt, boots and scarf; absolutely no bare legs, no thin dress, no short skirt, "
                "no short sleeves, no sleeveless clothing, no summer clothing, no sandals."
            ),
            "negative": (
                "bare legs, bare arms, thin dress, thin skirt, light blouse, light clothing, short skirt, shorts, "
                "short sleeves, sleeveless, summer clothing, sandals, light summer dress"
            ),
            "env_en": "winter season, snow on ground where appropriate, cold breath, heavy winter atmosphere",
            "wardrobe_en": "a thick grey padded cotton winter coat over a dark long skirt or long trousers, dark leather boots, and a grey scarf",
            "wardrobe_female_en": "a thick grey padded cotton winter coat over a dark long thick skirt or trousers, dark leather boots, a grey scarf",
            "wardrobe_male_en": "a thick dark blue padded cotton long gown and dark loose trousers, dark leather shoes, a dark scarf",
        }
    if season == "summer":
        return {
            "season": "summer",
            "zh": "当前为夏季：人物穿轻薄夏装，避免厚重棉袄、围巾、皮草等冬季装束；环境保持夏季细节一致。",
            "en": (
                "Summer setting: characters wear light summer clothing; no heavy winter coats, no fur, no scarves, no snow."
            ),
            "negative": "heavy winter coat, fur, scarf, snow, winter clothing",
            "env_en": "summer season, warm light, green foliage, summer atmosphere",
            "wardrobe_en": "a light 1930s summer cotton blouse and long skirt, low cloth shoes",
            "wardrobe_female_en": "a light 1930s summer cotton blouse and long skirt, low cloth shoes",
            "wardrobe_male_en": "a light 1930s summer cotton shirt and loose trousers, low cloth shoes",
        }
    return {
        "season": "unknown",
        "zh": "",
        "en": "",
        "negative": "",
        "env_en": "",
        "wardrobe_en": "plain 1930s Republic-era Chinese cotton clothing",
        "wardrobe_female_en": "plain 1930s Republic-era Chinese cotton blouse and long skirt",
        "wardrobe_male_en": "plain 1930s Republic-era Chinese cotton jacket and trousers",
    }
