# SPDX-License-Identifier: MPL-2.0

"""Domain phrases for lexical retrieval, independent of the original brief."""

import re

# These are search cues, never constraints or numeric defaults.
CUES = {
    "自车|主车": "ego",
    "前车|前方车辆|领航车": "lead vehicle",
    "车辆|汽车|轿车": "car",
    "货车|卡车": "truck",
    "公交车|大巴": "bus",
    "行人": "pedestrian",
    "小孩|儿童|小朋友": "child",
    "骑行者|自行车": "cyclist bicycle",
    "停放|停着|路边停车": "parked",
    "冲出|窜出|遮挡": "obstructed darting",
    "横穿|横过": "crossing",
    "沿着?道路|沿路|纵向行走": "longitudinal walking along road",
    "急刹|猛踩刹车|紧急制动|紧急刹车": "emergency brake",
    "静止障碍物|静止车辆": "stationary obstacle",
    "匀速行驶": "constant speed",
    "前方一辆车": "lead vehicle ahead",
    r"\b(?:moves?|merges?) into (?:my|ego.s) lane\b": "cut in",
    r"\balong (?:the )?road\b": "longitudinal",
    "减速": "deceleration",
    "跟车|跟随": "following",
    "切入|加塞|插队|并入(?:我的|自车|本)车道": "cut in",
    "切出|驶离本车道": "cut out",
    "变道|换道": "lane change",
    "左侧|左边": "left",
    "右侧|右边": "right",
    "高速公路|高速路": "highway",
    "路口|交叉口": "junction",
    "左转|右转": "turn",
    "人行横道|斑马线": "crosswalk",
    "弯道": "curve",
    "直道|直路": "straight",
    r"\bleaves? (?:the |its )?lane\b.*\breveal\w*": "cut out",
}
PATTERNS = [(re.compile(key, re.I), value) for key, value in CUES.items()]


def expand(text):
    """Add domain cues while keeping literal terms and protocol IDs."""
    return " ".join(
        [text, *(cue for pattern, cue in PATTERNS if pattern.search(text))]
    )


def excludes_lane_change(text):
    """Recognize unqualified prohibitions without inferring actor scope."""
    return bool(
        re.match(
            r"^(?:不要|禁止|不允许|不能|不)(?:变道|换道)(?:[，。,.、\s]|$)"
            r"|^(?:no lane changes?|do not change lanes?)\b",
            text.strip(),
            re.I,
        )
    )


def maneuver_weights(prompt, cues):
    """Score only recognizable intent, leaving unspecified details open."""
    weights = {}
    cut = re.search(r"\bcut(?:s|ting)?[ -]?(in|out)\b", expand(prompt), re.I)
    if cut:
        weights["Cut" + cut[1].title()] = 0.45
    elif "stationary" in cues and "obstacle" in cues:
        weights["CutOut"] = -0.3
        weights["Stationary"] = 0.3
    if {"junction", "turn"} <= cues:
        weights["Turning"] = 0.45
    if "longitudinal" in cues:
        weights["Longitudinal"] = 0.45
    if ("following" in cues or {"lead", "constant"} <= cues) and not (
        {"brake", "deceleration", "emergency"} & cues
    ):
        weights.update(Following=0.3, Braking=-0.45)
    return weights
