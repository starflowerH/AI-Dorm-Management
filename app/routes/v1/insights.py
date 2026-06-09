"""
行为洞察接口 API routes
"""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from app.database import get_db
from app.deps import get_current_user
from app.models.shared import User, IoTData, Violation, Preference, UserHabit
from app.utils.response_wrapper import ResponseWrapper
from app.utils.constants import CONFLICT_PREDICTION_THRESHOLD
from typing import Optional
from datetime import datetime, timedelta
from collections import defaultdict
from statistics import mean, stdev
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/insights", tags=["Insights"])


# ==================== 辅助函数 ====================


def _parse_time_to_minutes(time_str: str) -> int:
    """将 HH:mm 时间字符串转换为从午夜开始的分钟数。支持跨日（如 01:30 视为 25:30）。"""
    if not time_str:
        return -1
    try:
        parts = time_str.strip().split(":")
        h, m = int(parts[0]), int(parts[1])
        # 凌晨 0-5 点视为前一天的延续（25-30 小时）
        if h < 6:
            h += 24
        return h * 60 + m
    except (ValueError, IndexError):
        return -1


def _minutes_to_time(minutes: int) -> str:
    """将分钟数转换回 HH:mm 格式（处理跨日）。"""
    if minutes < 0:
        return "未知"
    h = minutes // 60
    m = minutes % 60
    if h >= 24:
        h -= 24
    return f"{h:02d}:{m:02d}"


def _map_temp_to_number(temp_pref: str) -> int:
    """将定性温度偏好映射为数值。"""
    mapping = {"怕冷": 28, "适中": 26, "怕热": 24}
    return mapping.get(temp_pref, 26)


def _get_explicit_profile(db: Session, user_id: str, room_id: str) -> dict:
    """获取用户自报的偏好画像。"""
    habit = db.query(UserHabit).filter(UserHabit.user_id == user_id).first()
    pref = db.query(Preference).filter(
        Preference.user_id == user_id,
        Preference.room_id == room_id,
    ).first()

    sleep_time = None
    ac_temp = None

    if habit:
        sleep_time = habit.sleep_time
        if habit.temp_preference:
            ac_temp = _map_temp_to_number(habit.temp_preference)

    if pref:
        if not sleep_time and pref.sleep_time:
            sleep_time = pref.sleep_time
        if not ac_temp and pref.ac_temp_preference:
            ac_temp = pref.ac_temp_preference

    return {
        "sleepTime": sleep_time or "未填写",
        "acTemp": ac_temp if ac_temp else "未填写",
    }


def _get_implicit_profile(db: Session, user_id: str, room_id: str) -> dict:
    """从自报数据或 IoT 数据推断用户实际行为画像。"""

    # 优先从自报 implicit 偏好中读取
    implicit_pref = db.query(Preference).filter(
        Preference.user_id == user_id,
        Preference.room_id == room_id,
        Preference.preference_type == "implicit",
    ).first()

    if implicit_pref:
        actual_sleep_time = implicit_pref.sleep_time if implicit_pref.sleep_time else "未知"
        actual_ac_temp = implicit_pref.ac_temp_preference if implicit_pref.ac_temp_preference else None
        return {
            "actualAverageSleepTime": actual_sleep_time,
            "actualAcTemp": actual_ac_temp if actual_ac_temp else "数据不足",
        }

    # 没有自报数据，从 IoT 数据推断
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)

    # --- 实际睡觉时间推断 ---
    sleep_events = db.query(IoTData).filter(
        IoTData.room_id == room_id,
        IoTData.operator_id == user_id,
        IoTData.device_type == "SMART_PLUG",
        IoTData.action == "POWER_TOGGLE",
        IoTData.value.in_(["OFF", "0", "false"]),
        IoTData.event_timestamp >= thirty_days_ago,
    ).all()

    # 如果该用户没有操作记录，退而取房间级别的晚间最后一次 SMART_PLUG OFF
    if not sleep_events:
        sleep_events = db.query(IoTData).filter(
            IoTData.room_id == room_id,
            IoTData.device_type == "SMART_PLUG",
            IoTData.action == "POWER_TOGGLE",
            IoTData.value.in_(["OFF", "0", "false"]),
            IoTData.event_timestamp >= thirty_days_ago,
        ).all()

    actual_sleep_minutes = []
    if sleep_events:
        # 按日期分组，取每天最后一次晚间事件
        daily_last = {}
        for evt in sleep_events:
            ts = evt.event_timestamp
            hour = ts.hour
            # 晚间时段：20:00-次日05:59
            if hour >= 20 or hour < 6:
                # 如果是凌晨，归到前一天
                date_key = ts.date() if hour >= 20 else (ts - timedelta(days=1)).date()
                minutes = hour * 60 + ts.minute
                if hour < 6:
                    minutes += 24 * 60
                daily_last[date_key] = max(daily_last.get(date_key, 0), minutes)

        actual_sleep_minutes = list(daily_last.values())

    avg_sleep_minutes = (
        int(mean(actual_sleep_minutes)) if actual_sleep_minutes else -1
    )
    actual_sleep_time = _minutes_to_time(avg_sleep_minutes)

    # --- 实际空调温度推断 ---
    # 取该房间 SMART_AC TEMP_CHANGE 事件的平均值
    ac_events = db.query(IoTData).filter(
        IoTData.room_id == room_id,
        IoTData.device_type == "SMART_AC",
        IoTData.action == "TEMP_CHANGE",
        IoTData.event_timestamp >= thirty_days_ago,
    ).all()

    actual_ac_temp = None
    if ac_events:
        temps = []
        for evt in ac_events:
            try:
                temps.append(float(evt.value))
            except (ValueError, TypeError):
                continue
        if temps:
            actual_ac_temp = round(mean(temps), 1)

    # 用隐式数据生成 Preference 记录（如果尚不存在）
    if actual_ac_temp or avg_sleep_minutes > 0:
        existing_implicit = db.query(Preference).filter(
            Preference.user_id == user_id,
            Preference.room_id == room_id,
            Preference.preference_type == "implicit",
        ).first()

        if not existing_implicit:
            implicit_pref = Preference(
                user_id=user_id,
                room_id=room_id,
                sleep_time=_minutes_to_time(avg_sleep_minutes) if avg_sleep_minutes > 0 else None,
                ac_temp_preference=int(actual_ac_temp) if actual_ac_temp else None,
                preference_type="implicit",
            )
            db.add(implicit_pref)
            db.commit()
        else:
            if avg_sleep_minutes > 0:
                existing_implicit.sleep_time = _minutes_to_time(avg_sleep_minutes)
            if actual_ac_temp:
                existing_implicit.ac_temp_preference = int(actual_ac_temp)
            db.commit()

    return {
        "actualAverageSleepTime": actual_sleep_time,
        "actualAcTemp": actual_ac_temp if actual_ac_temp else "数据不足",
    }


def _generate_conflict_tags(explicit: dict, implicit: dict) -> list:
    """对比自报与实际数据，生成冲突标签。"""
    tags = []

    # 睡觉时间偏差
    explicit_min = _parse_time_to_minutes(explicit["sleepTime"])
    implicit_min = _parse_time_to_minutes(implicit["actualAverageSleepTime"])

    if explicit_min > 0 and implicit_min > 0:
        diff_hours = (implicit_min - explicit_min) / 60
        if diff_hours > 1.0:
            tags.append("习惯性晚睡")
        elif diff_hours < -1.0:
            tags.append("习惯性早睡")
        if abs(diff_hours) > 2.0:
            tags.append("作息认知严重偏差")

    # 温度偏差
    if isinstance(explicit["acTemp"], (int, float)) and isinstance(implicit["actualAcTemp"], (int, float)):
        temp_diff = implicit["actualAcTemp"] - explicit["acTemp"]
        if temp_diff < -2:
            tags.append("强嗜冷体质")
        elif temp_diff > 2:
            tags.append("强耐热体质")
        if abs(temp_diff) > 3:
            tags.append("温度认知偏差大")

    if not tags:
        if implicit["actualAverageSleepTime"] == "未知" and implicit["actualAcTemp"] == "数据不足":
            tags.append("数据采集中")
        else:
            tags.append("行为与自报一致")

    return tags


def _generate_conclusion(explicit: dict, implicit: dict, tags: list) -> str:
    """生成对比报告的结论文本。"""
    if "数据采集中" in tags:
        return "IoT 数据正在收集中，暂无足够数据生成对比分析。请等待更多行为数据积累。"

    parts = []

    explicit_min = _parse_time_to_minutes(explicit["sleepTime"])
    implicit_min = _parse_time_to_minutes(implicit["actualAverageSleepTime"])

    if explicit_min > 0 and implicit_min > 0:
        diff_hours = (implicit_min - explicit_min) / 60
        if abs(diff_hours) > 0.5:
            direction = "晚" if diff_hours > 0 else "早"
            parts.append(
                f"数据眼中的你比自报的睡得更{direction}"
                f"（平均{direction}睡{abs(diff_hours):.1f}小时）"
            )

    if isinstance(explicit["acTemp"], (int, float)) and isinstance(implicit["actualAcTemp"], (int, float)):
        temp_diff = implicit["actualAcTemp"] - explicit["acTemp"]
        if abs(temp_diff) > 1:
            direction = "低" if temp_diff < 0 else "高"
            parts.append(
                f"实际空调温度比自报{direction}{abs(temp_diff):.0f}°C"
            )

    if parts:
        return "。".join(parts) + "。存在认知与实际行为的偏差。"
    return "你的实际行为与自报偏好基本一致，自我认知准确。"


# ==================== 冲突预测算法 ====================


def _calc_violation_risk(db: Session, room_id: str) -> tuple:
    """计算历史违约风险因子。返回 (risk_score, description)。"""
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)
    count = db.query(func.count(Violation.id)).filter(
        Violation.room_id == room_id,
        Violation.created_at >= thirty_days_ago,
    ).scalar() or 0

    # 归一化：0次=0, 3次以上=1
    score = min(count / 3.0, 1.0)
    if count == 0:
        return 0.0, None
    elif count <= 2:
        return score, f"近30天有{count}次违约记录"
    else:
        return score, f"近30天有{count}次违约记录，频率偏高"


def _calc_preference_divergence(db: Session, room_id: str) -> tuple:
    """计算室友间偏好分歧度。返回 (risk_score, description)。"""
    members = db.query(User).filter(User.room_id == room_id).all()
    if len(members) < 2:
        return 0.0, None

    # 收集所有成员的睡觉时间和温度偏好
    sleep_minutes = []
    temp_prefs = []

    for m in members:
        habit = db.query(UserHabit).filter(UserHabit.user_id == m.user_id).first()
        pref = db.query(Preference).filter(
            Preference.user_id == m.user_id,
            Preference.room_id == room_id,
        ).first()

        st = None
        if habit and habit.sleep_time:
            st = _parse_time_to_minutes(habit.sleep_time)
        elif pref and pref.sleep_time:
            st = _parse_time_to_minutes(pref.sleep_time)
        if st and st > 0:
            sleep_minutes.append(st)

        tp = None
        if habit and habit.temp_preference:
            tp = _map_temp_to_number(habit.temp_preference)
        elif pref and pref.ac_temp_preference:
            tp = pref.ac_temp_preference
        if tp:
            temp_prefs.append(tp)

    score = 0.0
    desc_parts = []

    # 睡觉时间标准差
    if len(sleep_minutes) >= 2:
        sd = stdev(sleep_minutes)
        # 标准差 > 90分钟（1.5小时）视为高分歧
        score += min(sd / 120.0, 1.0) * 0.5
        if sd > 90:
            max_diff = max(sleep_minutes) - min(sleep_minutes)
            desc_parts.append(
                f"作息差异大（最晚与最早相差{max_diff // 60}小时{max_diff % 60}分钟）"
            )

    # 温度偏好跨度
    if len(temp_prefs) >= 2:
        temp_range = max(temp_prefs) - min(temp_prefs)
        score += min(temp_range / 4.0, 1.0) * 0.5
        if temp_range > 2:
            desc_parts.append(
                f"温度偏好跨度{temp_range}°C（{min(temp_prefs)}~{max(temp_prefs)}°C）"
            )

    desc = "；".join(desc_parts) if desc_parts else None
    return min(score, 1.0), desc


def _calc_recent_activity_risk(db: Session, room_id: str) -> tuple:
    """计算近期深夜活动风险。返回 (risk_score, description)。"""
    seven_days_ago = datetime.utcnow() - timedelta(days=7)

    recent_events = db.query(IoTData).filter(
        IoTData.room_id == room_id,
        IoTData.event_timestamp >= seven_days_ago,
    ).all()

    if not recent_events:
        return 0.0, None

    late_night_count = sum(
        1 for e in recent_events
        if e.event_timestamp.hour >= 0 and e.event_timestamp.hour < 6
    )
    ratio = late_night_count / len(recent_events) if recent_events else 0

    score = min(ratio * 2.0, 1.0)  # 50%深夜活动 → 满分

    desc = None
    if ratio > 0.3:
        desc = f"近7天{ratio:.0%}的IoT事件发生在深夜(0:00-6:00)"

    return score, desc


def _calc_day_risk() -> tuple:
    """基于当前星期几的风险因子。返回 (risk_score, description)。"""
    now = datetime.utcnow()
    weekday = now.weekday()  # 0=Monday

    # 周日晚上（次日周一）→ 需要早起，作息冲突风险高
    if weekday == 6 and now.hour >= 18:
        return 0.3, "今晚是周日，明日有课需要早起"
    # 周四晚上（次日周五有课）
    if weekday == 3 and now.hour >= 18:
        return 0.15, "工作日临近，注意作息调整"
    # 周五晚上（周末可能放纵）
    if weekday == 4 and now.hour >= 18:
        return 0.1, "周五晚间，周末作息可能放松"

    return 0.0, None


def _build_prediction_message(level: str, probability: float, factors: list) -> str:
    """生成冲突预测的摘要消息。"""
    if level == "LOW":
        return f"当前寝室氛围和谐，冲突概率仅{probability:.0%}，继续保持良好沟通。"
    elif level == "MEDIUM":
        factor_summary = factors[0] if factors else "多种因素"
        return f"检测到潜在风险（{probability:.0%}）：{factor_summary}，建议提前沟通达成共识。"
    else:
        factor_summary = " + ".join(factors[:2]) if factors else "多种因素叠加"
        return (
            f"预警：{factor_summary}，因空调温度与作息冲突的概率高达{probability:.0%}，"
            f"建议今晚提前制定折中预案，避免深夜摩擦。"
        )


# ==================== 路由端点 ====================


@router.get("/contrast-report")
async def get_contrast_report(
    user_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """
    获取"自报 vs 真实"偏好校准报告

    对比用户自报的作息/温度偏好与 IoT 数据推断的实际行为
    """
    try:
        # 权限校验：只能查看自己的报告，或同寝室成员
        if user.user_id != user_id and user.room_id:
            target = db.query(User).filter(User.user_id == user_id).first()
            if not target or target.room_id != user.room_id:
                return ResponseWrapper.forbidden("只能查看自己或同寝室成员的报告")

        room_id = user.room_id
        if not room_id:
            return ResponseWrapper.client_error("用户尚未加入寝室，无法生成对比报告")

        # 1. 获取显式（自报）画像
        explicit = _get_explicit_profile(db, user_id, room_id)

        # 2. 获取隐式（IoT推断）画像
        implicit = _get_implicit_profile(db, user_id, room_id)

        # 3. 生成冲突标签
        conflict_tags = _generate_conflict_tags(explicit, implicit)

        # 4. 生成结论
        conclusion = _generate_conclusion(explicit, implicit, conflict_tags)

        report = {
            "userId": user_id,
            "explicitProfile": explicit,
            "implicitProfile": implicit,
            "conflictTags": conflict_tags,
            "conclusion": conclusion,
        }
        return ResponseWrapper.success(data=report)

    except Exception as e:
        logger.error(f"Contrast report error: {e}")
        return ResponseWrapper.server_error(str(e))


@router.get("/conflict-prediction")
async def get_conflict_prediction(
    room_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """
    获取寝室时序冲突预警

    综合历史违约、偏好分歧、近期活动模式、星期风险等因素预测冲突概率
    """
    try:
        # 权限校验
        if user.room_id != room_id:
            return ResponseWrapper.forbidden("只能查看自己所在寝室的冲突预警")

        trigger_factors = []
        risk_components = []

        # Factor 1: 历史违约频率（权重 0.3）
        v_score, v_desc = _calc_violation_risk(db, room_id)
        risk_components.append(v_score * 0.3)
        if v_desc:
            trigger_factors.append(v_desc)

        # Factor 2: 偏好分歧度（权重 0.3）
        p_score, p_desc = _calc_preference_divergence(db, room_id)
        risk_components.append(p_score * 0.3)
        if p_desc:
            trigger_factors.append(p_desc)

        # Factor 3: 近期深夜活动（权重 0.2）
        a_score, a_desc = _calc_recent_activity_risk(db, room_id)
        risk_components.append(a_score * 0.2)
        if a_desc:
            trigger_factors.append(a_desc)

        # Factor 4: 星期风险（权重 0.2）
        d_score, d_desc = _calc_day_risk()
        risk_components.append(d_score * 0.2)
        if d_desc:
            trigger_factors.append(d_desc)

        # 综合概率
        probability = min(sum(risk_components), 0.99)

        # 如果没有任何风险因子，设为低风险
        if not trigger_factors:
            probability = 0.05
            trigger_factors = ["暂无明显风险信号"]

        # 确定预警等级
        if probability >= 0.7:
            warning_level = "HIGH"
        elif probability >= CONFLICT_PREDICTION_THRESHOLD:
            warning_level = "MEDIUM"
        else:
            warning_level = "LOW"

        prediction_message = _build_prediction_message(
            warning_level, probability, trigger_factors
        )

        prediction = {
            "roomId": room_id,
            "warningLevel": warning_level,
            "probability": round(probability, 2),
            "triggerFactors": trigger_factors,
            "predictionMessage": prediction_message,
        }
        return ResponseWrapper.success(data=prediction)

    except Exception as e:
        logger.error(f"Conflict prediction error: {e}")
        return ResponseWrapper.server_error(str(e))


@router.get("/trends")
async def get_behavior_trends(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """
    获取行为趋势数据（7天）

    返回每日 IoT 操作次数和违约次数，以及按设备类型细分的数据
    """
    try:
        if not user.room_id:
            return ResponseWrapper.success(data={
                "labels": [],
                "datasets": [],
            })

        seven_days_ago = datetime.utcnow() - timedelta(days=7)

        # 按日期 + 设备类型分组的 IoT 数据
        iot_by_type = db.query(
            func.date(IoTData.event_timestamp).label("date"),
            IoTData.device_type.label("device_type"),
            func.count(IoTData.id).label("count"),
        ).filter(
            IoTData.room_id == user.room_id,
            IoTData.event_timestamp >= seven_days_ago,
        ).group_by(
            func.date(IoTData.event_timestamp),
            IoTData.device_type,
        ).all()

        # IoT 总量
        iot_total = db.query(
            func.date(IoTData.event_timestamp).label("date"),
            func.count(IoTData.id).label("count"),
        ).filter(
            IoTData.room_id == user.room_id,
            IoTData.event_timestamp >= seven_days_ago,
        ).group_by(
            func.date(IoTData.event_timestamp),
        ).all()

        # 违约数据
        violations = db.query(
            func.date(Violation.created_at).label("date"),
            func.count(Violation.id).label("count"),
        ).filter(
            Violation.room_id == user.room_id,
            Violation.created_at >= seven_days_ago,
        ).group_by(
            func.date(Violation.created_at),
        ).all()

        # 深夜 IoT 事件（0:00-6:00）
        late_night = db.query(
            func.date(IoTData.event_timestamp).label("date"),
            func.count(IoTData.id).label("count"),
        ).filter(
            IoTData.room_id == user.room_id,
            IoTData.event_timestamp >= seven_days_ago,
            func.extract("hour", IoTData.event_timestamp) < 6,
        ).group_by(
            func.date(IoTData.event_timestamp),
        ).all()

        # 构建日期标签
        labels = []
        iot_values = []
        violation_values = []
        late_night_values = []

        # 按设备类型细分
        type_data = defaultdict(lambda: [0] * 7)
        type_colors = {
            "SMART_AC": "#f59e0b",
            "SMART_PLUG": "#8b5cf6",
            "CHAT_METRIC": "#06b6d4",
        }

        for i in range(6, -1, -1):
            date = datetime.utcnow() - timedelta(days=i)
            date_str = date.strftime("%m-%d")
            date_key = date.strftime("%Y-%m-%d")
            idx = 6 - i
            labels.append(date_str)

            # IoT 总量
            iot_count = next(
                (r.count for r in iot_total if str(r.date) == date_key), 0
            )
            iot_values.append(iot_count)

            # 违约
            violation_count = next(
                (r.count for r in violations if str(r.date) == date_key), 0
            )
            violation_values.append(violation_count)

            # 深夜
            ln_count = next(
                (r.count for r in late_night if str(r.date) == date_key), 0
            )
            late_night_values.append(ln_count)

            # 按设备类型
            for r in iot_by_type:
                if str(r.date) == date_key:
                    type_data[r.device_type][idx] = r.count

        datasets = [
            {
                "label": "IoT 操作",
                "data": iot_values,
                "color": "#3b82f6",
            },
            {
                "label": "违约事件",
                "data": violation_values,
                "color": "#ef4444",
            },
            {
                "label": "深夜活动(0-6点)",
                "data": late_night_values,
                "color": "#6366f1",
            },
        ]

        # 添加设备类型细分
        for device_type, values in type_data.items():
            if any(v > 0 for v in values):
                datasets.append({
                    "label": device_type,
                    "data": values,
                    "color": type_colors.get(device_type, "#94a3b8"),
                })

        return ResponseWrapper.success(data={
            "labels": labels,
            "datasets": datasets,
        })

    except Exception as e:
        logger.error(f"Trends error: {e}")
        return ResponseWrapper.server_error(str(e))


@router.get("/room-comparison")
async def get_room_comparison(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """
    获取室友行为对比数据
    """
    try:
        if not user.room_id:
            return ResponseWrapper.success(data={
                "members": [],
                "metrics": [],
            })

        members = db.query(User).filter(User.room_id == user.room_id).all()

        member_data = []
        for m in members:
            habit = db.query(UserHabit).filter(UserHabit.user_id == m.user_id).first()
            pref = db.query(Preference).filter(
                Preference.user_id == m.user_id,
                Preference.room_id == user.room_id,
            ).first()

            violation_count = db.query(func.count(Violation.id)).filter(
                Violation.violator_id == m.user_id,
                Violation.room_id == user.room_id,
            ).scalar()

            # 取睡觉时间（优先 habit，其次 preference）
            sleep_time = None
            if habit and habit.sleep_time:
                sleep_time = habit.sleep_time
            elif pref and pref.sleep_time:
                sleep_time = pref.sleep_time

            # 取噪音容忍度
            noise_tolerance = None
            if pref and pref.noise_tolerance_level:
                noise_tolerance = pref.noise_tolerance_level
            elif habit and habit.noise_sensitivity:
                mapping = {"很敏感": 1, "较敏感": 2, "一般": 3, "不太敏感": 4, "完全不在意": 5}
                noise_tolerance = mapping.get(habit.noise_sensitivity, 3)

            # 取温度偏好
            temp_pref = None
            if habit and habit.temp_preference:
                temp_pref = habit.temp_preference
            elif pref and pref.ac_temp_preference:
                temp_pref = f"{pref.ac_temp_preference}°C"

            member_data.append({
                "user_id": m.user_id,
                "username": m.username,
                "credit_score": m.credit_score,
                "violation_count": violation_count,
                "sleep_time": sleep_time,
                "noise_tolerance": noise_tolerance,
                "temp_preference": temp_pref,
            })

        return ResponseWrapper.success(data={
            "members": member_data,
            "metrics": [
                {"key": "credit_score", "label": "信用积分", "max": 100},
                {"key": "violation_count", "label": "违约次数", "max": 10},
                {"key": "noise_tolerance", "label": "噪音容忍度", "max": 5},
            ],
        })

    except Exception as e:
        logger.error(f"Room comparison error: {e}")
        return ResponseWrapper.server_error(str(e))


# ==================== 自报实际行为 ====================


class SelfReportRequest(BaseModel):
    """用户自报实际行为数据"""
    actual_sleep_time: Optional[str] = None  # HH:mm format
    actual_ac_temp: Optional[int] = None  # 摄氏度


@router.post("/self-report")
async def self_report(
    request: SelfReportRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """用户自报实际行为数据（实际睡觉时间、实际空调温度等）

    将数据存入 Preference 表的 implicit 类型记录中。
    """
    try:
        room_id = user.room_id
        if not room_id:
            return ResponseWrapper.client_error("用户尚未加入寝室，无法提交自报数据")

        # 查找或创建 implicit 类型的 Preference 记录
        existing = db.query(Preference).filter(
            Preference.user_id == user.user_id,
            Preference.room_id == room_id,
            Preference.preference_type == "implicit",
        ).first()

        if existing:
            if request.actual_sleep_time is not None:
                existing.sleep_time = request.actual_sleep_time
            if request.actual_ac_temp is not None:
                existing.ac_temp_preference = request.actual_ac_temp
            existing.updated_at = datetime.utcnow()
        else:
            implicit_pref = Preference(
                user_id=user.user_id,
                room_id=room_id,
                sleep_time=request.actual_sleep_time,
                ac_temp_preference=request.actual_ac_temp,
                preference_type="implicit",
            )
            db.add(implicit_pref)

        db.commit()

        return ResponseWrapper.success(
            data={
                "userId": user.user_id,
                "roomId": room_id,
                "actualSleepTime": request.actual_sleep_time,
                "actualAcTemp": request.actual_ac_temp,
                "saved": True,
            },
            message="实际行为数据已保存",
        )

    except Exception as e:
        logger.error(f"Self report error: {e}")
        db.rollback()
        return ResponseWrapper.server_error(str(e))
