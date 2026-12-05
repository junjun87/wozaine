#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""家庭档案：这台机器陪的是谁、用谁的身份说话、各自在哪个城市。

所有「因人而异」的信息都集中在 family.json（不进 git），代码里不再写死任何人名地名。
第一次部署：cp family.example.json family.json，然后照着改。
人怎么说话、家里有哪些人这类细节，写在 persona.md（同样从 persona.example.md 复制）。
"""
import json
import os
import re

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PATH = os.environ.get("COMPANION_FAMILY", os.path.join(BASE_DIR, "family.json"))
EXAMPLE_PATH = os.path.join(BASE_DIR, "family.example.json")

DEFAULTS = {
    # ★ 孩子成长记录版：elder_* 填【孩子】（设备前聊天的人），child_* 填【AI 扮演的家人】。
    # 角色不是固定枚举：child_role 可以是妈妈、爸爸、奶奶、爷爷等任意称呼；elder_label 可以是宝贝、豆豆、儿子、女儿等。
    "elder_name": "豆豆",            # 孩子的全名（只在成长纪念册里用）
    "elder_brief": "五岁，活泼好动",  # 一句话介绍孩子，给模型做背景，如「五岁，幼儿园大班，爱看动画片」
    "elder_birth": "2021 年",         # 大概出生年月，写纪念册用
    "child_name": "林晓",             # AI 扮演的那个家人的名字（声音也是克隆他/她的）
    "child_nickname": "晓晓",         # 系统里对这个 AI 的昵称（管理台、提示词里用）
    "child_role": "妈妈",             # AI 扮演的角色（妈妈/爸爸/奶奶/爷爷/…，用于提示词、日报和书的副标题）
    "elder_city": {"name": "北京", "lat": 39.90, "lon": 116.40},   # 孩子所在城市（报天气）
    "child_city": {"name": "北京", "lat": 39.90, "lon": 116.40},   # AI 扮演的家人所在城市；和孩子同城就填一样的
    "book_title": "豆豆长大啦",       # 成长纪念册书名
    "elder_label": "宝贝",            # 管理台和提示词里对孩子的称呼（宝贝/儿子/女儿/…）
    "elder_call": "",                # 口头呼唤孩子的称呼（如孩子小名；不填就按 elder_label 推导）
    "elder_formal": "",              # 书面称呼（不填就按 elder_label 推导）
    "elder_pronoun": "",             # 怎么指代孩子：她 / 他；建议显式填，否则按称呼猜（儿子/孙子/男孩 → 他；女儿/孙女/女孩 → 她）
    "asr_context": "说话人是一个五六岁的小朋友，口齿还不太清楚。常说的词：爸爸妈妈、幼儿园、老师、玩具。",  # 给语音识别的提示
    "asr_hotwords": "",              # 腾讯云识别热词，格式「词|权重,词|权重」，如「豆豆|11」
    "timezone_offset_hours": 8,      # 时区（北京时间 = 8）
}


def _default_elder_call(label):
    if label in ("妈妈", "老妈"):
        return "妈"
    if label in ("爸爸", "老爸"):
        return "爸"
    return label


def _default_elder_formal(label):
    if label in ("妈妈", "老妈"):
        return "母亲"
    if label in ("爸爸", "老爸"):
        return "父亲"
    return label


def _default_greetings(call, self_role="妈妈"):
    """成长版：AI 扮演家人，用克隆声音开口。self_role 是 AI 扮演的角色（妈妈/爸爸/其他家人称呼）。"""
    return [
        f"{call}，{self_role}在呢。今天怎么样？",
        f"{call}，{self_role}在呢。想{self_role}啦？",
        f"{call}，{self_role}在呢。跟{self_role}说说今天的事。",
        f"{call}，{self_role}在呢。今天在学校玩什么了？",
        f"{call}，{self_role}在呢。你先说，{self_role}听着。",
        f"{call}，{self_role}在呢。怎么啦？",
        f"{call}，{self_role}在呢。今天开心吗？",
        f"{call}，{self_role}在呢。慢慢说，不急。",
        f"{call}，{self_role}在呢。今天学了什么新本事？",
        f"{call}，{self_role}在呢。{self_role}想听你讲讲。",
    ]


def _default_proactive_greetings(call):
    return [
        f"{call}，你在吗？",
        f"{call}，在吗？",
    ]


def _load():
    data = dict(DEFAULTS)
    for p in (PATH,) if os.path.exists(PATH) else (EXAMPLE_PATH,):
        try:
            with open(p, "r", encoding="utf-8") as f:
                data.update({k: v for k, v in json.load(f).items() if not k.startswith("_")})
        except Exception as exc:  # 档案写坏了也不能让设备哑掉，用默认值顶上
            print(f"[family] 读取 {p} 失败，用默认值：{exc}")
    return data


P = _load()
ELDER_NAME = P["elder_name"]
ELDER_BRIEF = P["elder_brief"]
ELDER_BIRTH = P["elder_birth"]
CHILD_NAME = P["child_name"]
CHILD_NICK = P["child_nickname"]
CHILD_ROLE = P.get("child_role") or "妈妈"
ELDER_CITY = P["elder_city"]
CHILD_CITY = P["child_city"]
BOOK_TITLE = P["book_title"]
ELDER_LABEL = P.get("elder_label") or "宝贝"
ELDER_CALL = P.get("elder_call") or _default_elder_call(ELDER_LABEL)
ELDER_FORMAL = P.get("elder_formal") or _default_elder_formal(ELDER_LABEL)


def _guess_elder_pronoun(label):
    """按称呼猜孩子用「他」还是「她」。
    先看女/男性的字，避免「孙女」被「孙」带成「他」；不确定时默认「她」，但建议在 family.json 显式填 elder_pronoun。"""
    if any(c in label for c in "妈奶婆姑姨婶姐妹女"):
        return "她"
    if any(c in label for c in "爸爷公伯叔舅哥弟兄子男"):
        return "他"
    return "她"


ELDER_PRONOUN = P.get("elder_pronoun") or _guess_elder_pronoun(ELDER_LABEL)
ASR_CONTEXT = P["asr_context"]
ASR_HOTWORDS = P["asr_hotwords"]
TZ_HOURS = P["timezone_offset_hours"]
SAME_CITY = ELDER_CITY.get("name") == CHILD_CITY.get("name")

GREETINGS = [str(x).strip() for x in (P.get("greetings") or []) if str(x).strip()] or _default_greetings(ELDER_CALL, CHILD_ROLE)
PROACTIVE_GREETINGS = (
    [str(x).strip() for x in (P.get("proactive_greetings") or []) if str(x).strip()]
    or _default_proactive_greetings(ELDER_CALL)
)
LOW_BATTERY_TEXT = str(P.get("low_battery_text") or "").strip() or f"{ELDER_CALL}，{CHILD_ROLE}这边快没电了，告诉大人帮我接上充电线，给我充充电吧。"
FALLBACK_TEXT = str(P.get("fallback_text") or "").strip() or f"{ELDER_CALL}，{CHILD_ROLE}这边网络有点不好，你等一会儿再拍一下按钮找{CHILD_ROLE}。"

_PROMPT_TOKEN_RE = re.compile(r"妈妈|母亲|妈|她|儿子")


def adapt_prompt(text):
    """把静态提示词模板里的默认称谓（妈妈/母亲/妈/她/儿子）单趟替换成当前家庭配置。
    只用于静态模板，严禁套在孩子的原话上。"""
    mapping = {
        "妈妈": ELDER_LABEL,
        "母亲": ELDER_FORMAL,
        "妈": ELDER_CALL,
        "她": ELDER_PRONOUN,
        "儿子": CHILD_ROLE,
    }
    return _PROMPT_TOKEN_RE.sub(lambda m: mapping[m.group(0)], text)


PERSONA_PATH = os.path.join(BASE_DIR, "persona.md")
PERSONA_EXAMPLE_PATH = os.path.join(BASE_DIR, "persona.example.md")


def read_persona():
    """人设：persona.md；还没建就先用模板顶上（模板里有【方括号】占位，正式用之前一定要改）。"""
    for p in (PERSONA_PATH, PERSONA_EXAMPLE_PATH):
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as f:
                return f.read()
    return ""
