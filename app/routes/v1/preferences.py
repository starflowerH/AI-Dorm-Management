"""
模块一：行为洞察与数据深度模块 API routes
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.deps import get_current_user
from app.models.shared import User, Preference, UserHabit
from app.schemas.request import (
    ExplicitPreferenceRequest,
    FullPreferenceRequest,
)
from app.utils.response_wrapper import ResponseWrapper
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/preferences", tags=["Preferences"])


@router.post("/explicit")
async def submit_explicit_preference(
    request: ExplicitPreferenceRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """提交/更新个人显式偏好

    将用户的睡觉时间、空调温度、噪音容忍度存入 Preference 表（explicit 类型）。
    """
    try:
        # 查找已有的显式偏好记录
        existing = db.query(Preference).filter(
            Preference.user_id == request.user_id,
            Preference.room_id == request.room_id,
            Preference.preference_type == "explicit",
        ).first()

        if existing:
            # 更新
            existing.sleep_time = request.sleep_time
            existing.ac_temp_preference = request.ac_temp_preference
            existing.noise_tolerance_level = request.noise_tolerance_level
            existing.updated_at = datetime.utcnow()
        else:
            # 新建
            pref = Preference(
                user_id=request.user_id,
                room_id=request.room_id,
                sleep_time=request.sleep_time,
                ac_temp_preference=request.ac_temp_preference,
                noise_tolerance_level=request.noise_tolerance_level,
                preference_type="explicit",
            )
            db.add(pref)

        db.commit()

        data = {
            "userId": request.user_id,
            "roomId": request.room_id,
            "sleepTime": request.sleep_time,
            "acTempPreference": request.ac_temp_preference,
            "noiseToleranceLevel": request.noise_tolerance_level,
            "saved": True,
        }
        return ResponseWrapper.success(data=data, message="偏好已保存")

    except Exception as e:
        logger.error(f"Save explicit preference error: {e}")
        db.rollback()
        return ResponseWrapper.server_error(str(e))


@router.post("/full")
async def submit_full_preference(
    request: FullPreferenceRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """提交/更新完整生活偏好"""
    try:
        # 查找现有记录
        habit = db.query(UserHabit).filter(UserHabit.user_id == user.user_id).first()

        data = request.model_dump()

        # 过滤出 UserHabit 模型支持的字段（排除 room_id 等无关字段）
        habit_fields = {key: value for key, value in data.items() if hasattr(UserHabit, key) and key != 'user_id'}

        if habit:
            # 更新现有记录
            for key, value in habit_fields.items():
                setattr(habit, key, value)
            habit.updated_at = datetime.utcnow()
        else:
            # 创建新记录
            habit = UserHabit(user_id=user.user_id, **habit_fields)
            db.add(habit)

        db.commit()
        db.refresh(habit)

        return ResponseWrapper.success(data={"saved": True}, message="完整偏好已保存")

    except Exception as e:
        logger.error(f"Save full preference error: {e}")
        db.rollback()
        return ResponseWrapper.server_error(str(e))


@router.get("/my")
async def get_my_preference(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """获取当前用户的偏好设置"""
    try:
        habit = db.query(UserHabit).filter(UserHabit.user_id == user.user_id).first()

        if not habit:
            return ResponseWrapper.success(data=None, message="暂无偏好数据")

        # 转换为前端需要的格式
        data = {
            "sleepTime": habit.sleep_time or "",
            "wakeTime": habit.wake_time or "",
            "expectedSleepTime": habit.expected_sleep_time or "",
            "expectedWakeTime": habit.expected_wake_time or "",
            "weekendDiff": habit.weekend_diff or "",
            "alarmHabit": habit.alarm_habit or "",
            "napHabit": habit.nap_habit or False,
            "stayUpLate": habit.stay_up_late or False,
            "cleanliness": habit.cleanliness or "",
            "cleanLevel": habit.clean_level or 3,
            "showerFreq": habit.shower_freq or "",
            "clothesWash": habit.clothes_wash or "",
            "trashDuty": habit.trash_duty or "",
            "mealRegularity": habit.meal_regularity or "",
            "strongFood": habit.strong_food or "",
            "deliveryFreq": habit.delivery_freq or "",
            "tempPreference": habit.temp_preference or "",
            "windowVentilation": habit.window_ventilation or False,
            "lightPreference": habit.light_preference or "",
            "acHabit": habit.ac_habit or "",
            "nightLight": habit.night_light or "",
            "noiseSensitivity": habit.noise_sensitivity or "",
            "useHeadphones": habit.use_headphones or False,
            "gameVideoSound": habit.game_video_sound or False,
            "videoCallTolerance": habit.video_call_tolerance or "",
            "videoCallFreq": habit.video_call_freq or "",
            "personality": habit.personality or "",
            "bringFriends": habit.bring_friends or "",
            "smoking": habit.smoking or False,
            "snoring": habit.snoring or False,
            "hasPartner": habit.has_partner or False,
            "partnerCallFreq": habit.partner_call_freq or "",
            "studyLocation": habit.study_location or "",
            "quietStudy": habit.quiet_study or False,
            "examBehavior": habit.exam_behavior or "",
            "remoteWork": habit.remote_work or False,
            "roomTime": habit.room_time or "",
            "itemSharing": habit.item_sharing or "",
            "borrowTolerance": habit.borrow_tolerance or "",
            "eatNearDesk": habit.eat_near_desk or "",
            "publicSpace": habit.public_space or "",
            "conflictResolution": habit.conflict_resolution or "",
            "covenantWillingness": habit.covenant_willingness or False,
            "dutySystem": habit.duty_system or "",
            "specialSchedule": habit.special_schedule or "",
        }

        return ResponseWrapper.success(data=data)

    except Exception as e:
        logger.error(f"Get preference error: {e}")
        return ResponseWrapper.server_error(str(e))


@router.get("/contrast-report")
async def get_contrast_report(
    user_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """获取"自报 vs 真实"偏好校准报告

    委托给 insights 模块的实现。
    """
    from app.routes.v1.insights import (
        _get_explicit_profile,
        _get_implicit_profile,
        _generate_conflict_tags,
        _generate_conclusion,
    )

    try:
        room_id = user.room_id
        if not room_id:
            return ResponseWrapper.client_error("用户尚未加入寝室，无法生成对比报告")

        explicit = _get_explicit_profile(db, user_id, room_id)
        implicit = _get_implicit_profile(db, user_id, room_id)
        conflict_tags = _generate_conflict_tags(explicit, implicit)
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
    """获取寝室时序冲突预警

    委托给 insights 模块的实现。
    """
    from app.routes.v1.insights import (
        _calc_violation_risk,
        _calc_preference_divergence,
        _calc_recent_activity_risk,
        _calc_day_risk,
        _build_prediction_message,
    )
    from app.utils.constants import CONFLICT_PREDICTION_THRESHOLD

    try:
        trigger_factors = []
        risk_components = []

        v_score, v_desc = _calc_violation_risk(db, room_id)
        risk_components.append(v_score * 0.3)
        if v_desc:
            trigger_factors.append(v_desc)

        p_score, p_desc = _calc_preference_divergence(db, room_id)
        risk_components.append(p_score * 0.3)
        if p_desc:
            trigger_factors.append(p_desc)

        a_score, a_desc = _calc_recent_activity_risk(db, room_id)
        risk_components.append(a_score * 0.2)
        if a_desc:
            trigger_factors.append(a_desc)

        d_score, d_desc = _calc_day_risk()
        risk_components.append(d_score * 0.2)
        if d_desc:
            trigger_factors.append(d_desc)

        probability = min(sum(risk_components), 0.99)

        if not trigger_factors:
            probability = 0.05
            trigger_factors = ["暂无明显风险信号"]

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
