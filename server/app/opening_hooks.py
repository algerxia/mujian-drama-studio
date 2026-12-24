"""第一集可选的开场钩子方式。

参考片的第一集开场不是“主角遇事”，而是：
世界奇观 → 公共事件与利益 → 低位主角 → 前世/身份闪回 → 生存钩子。
"""
from __future__ import annotations

from typing import Any

OPENING_HOOKS: list[dict[str, Any]] = [
    {
        "value": "",
        "label": "自动（按当前技能与题材）",
        "description": "不额外指定开场方式，按题材、原著和本集计划自动选择。",
        "allow_voiceover": False,
    },
    {
        "value": "world_prologue",
        "label": "序章式·世界先立（参考片结构）",
        "description": "先给世界奇观与公共事件，再给低位主角，随后前世/身份闪回，最后落在生存钩子；允许有限画外音和一场闪回。",
        "allow_voiceover": True,
    },
    {
        "value": "crisis_flashback",
        "label": "危机倒叙·先给后果",
        "description": "前 1-2 个镜头直接给公开危机、羞辱、事故或背叛的结果，再倒叙原因；结尾抛新问题。",
        "allow_voiceover": False,
    },
    {
        "value": "rebirth_awakening",
        "label": "重生/穿越睁眼",
        "description": "主角先睁眼/醒来，用感官错位和身份落差让观众知道她被换到了另一个身体或时空；允许一句画外音。",
        "allow_voiceover": True,
    },
    {
        "value": "public_event",
        "label": "公共事件群像",
        "description": "仙门收徒、退婚、拍卖、拆迁、选秀、审判、封赏等公共事件开场，先把全场的利益和欲望立起来，再把主角从人群中单独拎出。",
        "allow_voiceover": False,
    },
    {
        "value": "mystery_object",
        "label": "异象/神秘物件",
        "description": "先用陨石、古物、账册、照片、尸体、奇观或规则异常抓住观众，再让主角接触它并触发不可逆后果。",
        "allow_voiceover": False,
    },
]

_HOOK_BY_VALUE = {str(h["value"]): h for h in OPENING_HOOKS}


def get_opening_hook(value: str | None) -> dict[str, Any] | None:
    return _HOOK_BY_VALUE.get(str(value or "").strip())


def opening_hook_allows_voiceover(value: str | None) -> bool:
    hook = get_opening_hook(value)
    return bool(hook and hook.get("allow_voiceover"))


def opening_hook_prompt(value: str | None, duration: int) -> str:
    key = str(value or "").strip()
    if not key:
        return ""
    if key == "world_prologue":
        return f"""
【本集开场钩子方式：序章式·世界先立（最高优先级，覆盖上方通用开场与禁止旁白规则）】
本集第1集，目标时长 {duration} 秒。按参考片结构，可压缩但不要改变顺序：
A. 世界奇观（约前4秒）：天象、御剑、异象、奇观或地点字卡；可以没有主角、没有反派，但必须给强视觉+强声音，不能是人物慢走或空镜拖延。
B. 公共事件与利益（约4-15秒）：一个把全镇/全族/全公司卷入的公共事件；用2-3句短对白或群像反应交代规则、名额、赏罚或利益，让观众知道所有人都在抢什么。
C. 主角低位反差（约15-22秒）：把主角从人群边缘单独拎出来；先给她的最低处境/身份（饿、穷、被排除、无人替她排队、被退婚等），用一个动作或物件让观众看出她和别人不一样。
D. 前世/身份闪回（约22-30秒，最多1场）：如果原著主角有穿越、重生、现代记忆、隐藏身份或旧案，允许一个短闪回交代前世死因或关键秘密；回到现在时立刻落在新身份或生存问题上。没有这些设定就用原著已有秘密/童年/旧案等价替代，禁止硬加穿越、仙门、修仙、陨石。
E. 生存钩子：最后用一句画外音或一个动作把问题卡在“她下一步怎么活/怎么进/怎么报仇”；不要在这30秒内让她解决问题。
如果本集长于30秒，前30秒完成上述序章，剩余时长写主角的第一个选择/行动/后果，结尾仍卡在生存、机会或秘密上。
本集最多允许2句第一人称“画外音”：必须写在 scene.dialogue 中，character 必须写“画外音”，不对口型；只用于D/E段或关键信息差。其他对白仍只能由在场人物说。
本集最多允许1场前世/现代/童年闪回。不要照搬参考片的“仙门/修仙/天才画师/陨石”设定，只学习它的信息顺序和反差。
"""
    if key == "crisis_flashback":
        return f"""
【本集开场钩子方式：危机倒叙·先给后果（最高优先级）】
本集第1集，目标时长 {duration} 秒。前1-2个镜头直接给一个已经发生的公开危机、羞辱、事故、背叛或身份曝光的结果；先让观众看到代价，再倒叙人物关系和原因。结尾抛出新问题。禁止从世界观介绍、地点介绍或主角起床慢铺垫开始。
"""
    if key == "rebirth_awakening":
        return f"""
【本集开场钩子方式：重生/穿越睁眼（最高优先级）】
本集第1集，目标时长 {duration} 秒。第一个镜头让主角睁眼、醒来或从死亡/昏厥中恢复；用感官错位、服装、环境或旁人的称呼立刻让观众知道她回到了过去、换了身体或进入了另一个时空。允许最多1句画外音标明“我重生了/我穿越了”，但不要用长旁白交代背景；前30秒明确她此刻最急的目标和最大阻碍。
"""
    if key == "public_event":
        return f"""
【本集开场钩子方式：公共事件群像（最高优先级）】
本集第1集，目标时长 {duration} 秒。第一个画面就是公共事件：仙门收徒、退婚、拍卖、拆迁、选秀、审判、封赏、分家等；用人群反应、规则和利益把事件立起来，再把主角从人群边缘/队伍中被单独拎出。不要把事件留到第二集，不要先做人物小传。
"""
    if key == "mystery_object":
        return f"""
【本集开场钩子方式：异象/神秘物件（最高优先级）】
本集第1集，目标时长 {duration} 秒。第一个镜头给一个异常物件、异象、尸体、古物、账册、照片或规则异常；先物件后人物，用视觉和声音让观众产生“这是什么”的问题，再让主角接触它并触发不可逆后果。不要用旁白解释物件来历。
"""
    return ""
