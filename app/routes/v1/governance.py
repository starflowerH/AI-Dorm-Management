"""
模块三：自治治理模块 API routes
"""

from fastapi import APIRouter, Depends, UploadFile, File, Form, Form
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database import get_db
from app.deps import get_current_user
from app.models.shared import (
    User, Violation, CovenanPlan, GovernanceRevision, IoTData, UserHabit, Preference, Vote, VoteRecord
)
from app.schemas.request import (
    SyncIoTRulesRequest, ViolationRequest, NVCRequest
)
from app.utils.response_wrapper import ResponseWrapper
from app.utils.constants import VIOLATION_DEDUCTION_RULES, RuleType, BASE_CREDIT_SCORE
from datetime import datetime, timedelta
import os
import uuid
import shutil
import json
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/governance", tags=["Governance"])

# 证据图片存储目录
EVIDENCE_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "uploads", "evidence",
)
os.makedirs(EVIDENCE_DIR, exist_ok=True)


# ==================== 辅助函数 ====================


def _recalc_voting_weight(credit_score: int) -> float:
    """根据信用积分计算投票权重修正器。"""
    if credit_score >= 90:
        return 1.0
    elif credit_score >= 70:
        return 0.85
    elif credit_score >= 50:
        return 0.7
    elif credit_score >= 30:
        return 0.5
    else:
        return 0.3


def _generate_nvc_narrative(
    conflict_type: str,
    involved_parties: list,
    friction_count: int,
    habits: dict,
    preferences: dict,
) -> str:
    """基于 NVC（非暴力沟通）四步法生成调解叙述。"""

    # 冲突类型的中文映射
    conflict_labels = {
        "LIGHT_AND_NOISE": "关灯与噪音",
        "AC_TEMPERATURE": "空调温度",
        "SCHEDULE_MISMATCH": "作息时间差异",
        "GENERAL": "日常相处",
    }
    conflict_label = conflict_labels.get(conflict_type, "日常相处")

    # NVC 四步：观察 → 感受 → 需要 → 请求
    observation = (
        f"系统观察提示：在过去一周，关于{conflict_label}的问题发生了"
        f"{friction_count}次轻微摩擦。"
    )

    # 根据冲突类型生成不同的感受和需要描述
    if conflict_type == "LIGHT_AND_NOISE":
        feeling_a = "晚睡的一方可能感到被束缚，觉得自己的自由受到了限制"
        feeling_b = "早睡的一方可能感到疲惫和烦躁，因为休息质量受到了影响"
        need = "双方都需要在「个人自由」和「集体休息」之间找到平衡点"
        request = "建议协商一个明确的熄灯时间，并为晚睡一方提供静音台灯或耳机等替代方案"
        transitional = {
            "lightsOffTime": "23:30",
            "specialClause": "晚睡方可使用静音台灯，音量需控制在40dB以下",
            "reviewDate": "一周后回顾执行情况",
        }
    elif conflict_type == "AC_TEMPERATURE":
        feeling_a = "怕热的一方可能感到闷热不适，影响睡眠和学习效率"
        feeling_b = "怕冷的一方可能感到身体不适，甚至影响健康"
        need = "双方都需要一个舒适的体感温度环境"
        request = "建议采用折中温度，并允许使用个人调温设备（小风扇/薄毯）进行微调"
        transitional = {
            "acTemp": 25,
            "specialClause": "怕冷方可使用个人薄毯，怕热方可使用USB小风扇",
            "reviewDate": "一周后回顾执行情况",
        }
    elif conflict_type == "SCHEDULE_MISMATCH":
        feeling_a = "早起的一方可能感到焦虑，担心打扰到还在休息的室友"
        feeling_b = "晚起的一方可能感到被噪音打扰，影响休息质量"
        need = "双方都需要尊重彼此的作息节奏"
        request = "建议早起一方尽量轻声行动，晚起一方可使用耳塞和眼罩"
        transitional = {
            "morningProtocol": "早起方使用振动闹钟，轻声行动",
            "nightProtocol": "晚睡方23:30后使用耳机",
            "reviewDate": "一周后回顾执行情况",
        }
    else:
        feeling_a = "一方可能感到自己的需求被忽视"
        feeling_b = "另一方可能感到被指责或不被理解"
        need = "双方都需要感到被尊重和被倾听"
        request = "建议双方坐下来坦诚交流各自的需求，共同制定双方都能接受的方案"
        transitional = {
            "action": "安排一次寝室会议，每人轮流表达需求",
            "reviewDate": "一周后回顾执行情况",
        }

    narrative = (
        f"【观察】{observation}\n\n"
        f"【感受】在这类冲突中，{feeling_a}；而{feeling_b}。\n\n"
        f"【需要】{need}。\n\n"
        f"【请求】{request}。\n\n"
        f"——以上由寝室智能自治系统基于行为数据生成，仅供参考。"
    )

    return narrative


# ==================== 路由端点 ====================


@router.post("/upload-evidence")
async def upload_evidence(
    images: list[UploadFile] = File(...),
    user: User = Depends(get_current_user),
):
    """上传违约证据图片"""
    try:
        urls = []
        for image in images:
            ext = os.path.splitext(image.filename)[1] if image.filename else '.jpg'
            filename = f"{uuid.uuid4().hex}{ext}"
            filepath = os.path.join(EVIDENCE_DIR, filename)

            with open(filepath, "wb") as buffer:
                shutil.copyfileobj(image.file, buffer)

            urls.append(f"/uploads/evidence/{filename}")

        return ResponseWrapper.success(
            data={"urls": urls, "count": len(urls)},
            message="证据图片上传成功",
        )

    except Exception as e:
        return ResponseWrapper.server_error(str(e))


@router.post("/sync-iot-rules")
async def sync_iot_rules(
    request: SyncIoTRulesRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """同步公约规则至 IoT 自动化平台

    将公约规则以 JSON 格式记录到最新的 GovernanceRevision 中，
    供外部 IoT 平台通过 API 拉取执行。
    """
    try:
        # 找到该房间最新的活跃治理周期
        revision = db.query(GovernanceRevision).filter(
            GovernanceRevision.room_id == request.room_id,
            GovernanceRevision.status == "active",
        ).order_by(GovernanceRevision.cycle_number.desc()).first()

        if not revision:
            return ResponseWrapper.not_found("未找到活跃的治理周期，请先发起公约迭代")

        # 将规则序列化为 JSON 存入 execution_report
        rules_data = []
        for rule in request.rules:
            rules_data.append({
                "ruleId": rule.rule_id,
                "targetDevice": rule.target_device,
                "cronExpression": rule.cron_expression,
                "executionAction": rule.execution_action,
                "payload": rule.payload,
            })

        report = json.loads(revision.execution_report) if revision.execution_report else {}
        report["iotRules"] = rules_data
        report["syncedAt"] = datetime.utcnow().isoformat()
        revision.execution_report = json.dumps(report, ensure_ascii=False)
        db.commit()

        data = {
            "roomId": request.room_id,
            "cycleId": revision.cycle_id,
            "rulesCount": len(request.rules),
            "synced": True,
            "message": "公约规则已同步至治理周期记录，IoT平台可通过API拉取执行",
        }
        return ResponseWrapper.success(data=data)

    except Exception as e:
        logger.error(f"Sync IoT rules error: {e}")
        return ResponseWrapper.server_error(str(e))


@router.post("/violations")
async def report_violation(
    request: ViolationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """违约事件判定与寝室信用积分扣减

    1. 将违约事件存入 Violation 表
    2. 根据 rule_type 查表确定扣分
    3. 扣除违约者信用分
    4. 更新投票权重
    5. 返回处理结果
    """
    try:
        # 验证违约者存在
        violator = db.query(User).filter(User.user_id == request.violator_id).first()
        if not violator:
            return ResponseWrapper.not_found("未找到该用户")

        if violator.room_id != request.room_id:
            return ResponseWrapper.client_error("该用户不在指定寝室中")

        # 不能举报自己
        if user.user_id == request.violator_id:
            return ResponseWrapper.client_error("不能举报自己的违约行为")

        # 确定扣分
        rule_type = request.rule_type.upper()
        try:
            rule_enum = RuleType(rule_type)
        except ValueError:
            return ResponseWrapper.client_error(
                f"不支持的规则类型: {rule_type}，支持: {[e.value for e in RuleType]}"
            )

        deducted_points = VIOLATION_DEDUCTION_RULES.get(rule_enum, 3)

        # 处理证据图片列表
        evidence_images_str = json.dumps(request.evidence_images) if request.evidence_images else None

        # 创建违约记录
        violation = Violation(
            room_id=request.room_id,
            reporter_id=user.user_id,
            violator_id=request.violator_id,
            rule_type=rule_type,
            evidence_log=request.evidence_log,
            evidence_images=evidence_images_str,
            deducted_points=deducted_points,
            status="pending_analysis",
        )
        db.add(violation)
        db.flush()  # 获取 violation.id

        # 扣除信用分
        old_score = violator.credit_score
        violator.credit_score = max(0, violator.credit_score - deducted_points)

        # 更新投票权重
        violator.voting_weight_modifier = _recalc_voting_weight(violator.credit_score)

        db.commit()
        db.refresh(violation)

        # 构建广播通知
        rule_labels = {
            "LIGHTS_OFF": "灯光管理",
            "AC_TEMP": "空调温度",
            "NOISE": "噪音控制",
        }
        rule_label = rule_labels.get(rule_type, rule_type)
        broadcast_notice = (
            f"【寝室治理通告】：检测到{rule_label}违规行为，"
            f"扣除{violator.username}信用分{deducted_points}分"
            f"（{old_score}→{violator.credit_score}）。"
            f"当前投票权重调整为{violator.voting_weight_modifier:.0%}。"
        )

        data = {
            "violationId": violation.id,
            "userId": request.violator_id,
            "deductedPoints": deducted_points,
            "remainingCreditScore": violator.credit_score,
            "votingWeightModifier": violator.voting_weight_modifier,
            "broadcastNotice": broadcast_notice,
            "status": "pending_analysis",
        }
        return ResponseWrapper.success(data=data, message="违约事件已记录并触发信用惩罚")

    except Exception as e:
        logger.error(f"Report violation error: {e}")
        db.rollback()
        return ResponseWrapper.server_error(str(e))


@router.get("/violations/my")
async def get_my_violations(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """获取当前用户相关的违约记录（我举报的 + 举报我的）"""
    try:
        violations = db.query(Violation).filter(
            (Violation.violator_id == user.user_id) |
            (Violation.reporter_id == user.user_id)
        ).order_by(Violation.created_at.desc()).all()

        records = []
        for v in violations:
            # 查举报者和被举报者的用户名
            reporter = db.query(User).filter(User.user_id == v.reporter_id).first()
            violator = db.query(User).filter(User.user_id == v.violator_id).first()

            records.append({
                "id": v.id,
                "roomId": v.room_id,
                "reporterId": v.reporter_id,
                "reporterName": reporter.username if reporter else "未知",
                "violatorId": v.violator_id,
                "violatorName": violator.username if violator else "未知",
                "ruleType": v.rule_type,
                "evidenceLog": v.evidence_log,
                "evidenceImages": json.loads(v.evidence_images) if v.evidence_images else [],
                "deductedPoints": v.deducted_points,
                "status": v.status,
                "aiScore": v.ai_score,
                "aiDecision": v.ai_decision,
                "appealReason": v.appeal_reason,
                "appealStatus": v.appeal_status,
                "createdAt": v.created_at.isoformat() if v.created_at else None,
                "role": "violator" if v.violator_id == user.user_id else "reporter",
            })

        return ResponseWrapper.success(data={
            "total": len(records),
            "records": records,
        })

    except Exception as e:
        logger.error(f"Get my violations error: {e}")
        return ResponseWrapper.server_error(str(e))


@router.post("/violations/appeal")
async def appeal_violation(
    violation_id: int = Form(...),
    reason: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """对违约记录提交申诉"""
    try:
        violation = db.query(Violation).filter(Violation.id == violation_id).first()
        if not violation:
            return ResponseWrapper.not_found("未找到该违约记录")

        # 只有被举报者才能申诉
        if violation.violator_id != user.user_id:
            return ResponseWrapper.forbidden("只有被举报者才能提交申诉")

        # 已经申诉过了
        if violation.appeal_status == "pending":
            return ResponseWrapper.client_error("已提交过申诉，请等待审核")

        violation.appeal_reason = reason
        violation.appeal_status = "pending"
        violation.status = "appealed"
        db.commit()

        return ResponseWrapper.success(message="申诉已提交，等待审核")

    except Exception as e:
        logger.error(f"Appeal violation error: {e}")
        db.rollback()
        return ResponseWrapper.server_error(str(e))


@router.post("/revisions/initiate")
async def initiate_revision(
    room_id: str = Form(...),
    covenant_content: str = Form(None),
    covenant_file: UploadFile = File(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """发起新一轮公约迭代周期

    基于该房间的历史违约数据生成执行报告，并创建新的治理周期。
    """
    try:
        # 权限校验
        if user.room_id != room_id:
            return ResponseWrapper.forbidden("只能在自己所在寝室发起公约迭代")

        # 获取上一个周期
        last_revision = db.query(GovernanceRevision).filter(
            GovernanceRevision.room_id == room_id,
        ).order_by(GovernanceRevision.cycle_number.desc()).first()

        # 如果有上一个周期，将其标记为已完成
        if last_revision and last_revision.status == "active":
            last_revision.status = "completed"

        # 计算新周期号
        cycle_number = (last_revision.cycle_number + 1) if last_revision else 1

        # 生成执行报告：统计上一周期的违约数据
        thirty_days_ago = datetime.utcnow() - timedelta(days=30)
        violations = db.query(Violation).filter(
            Violation.room_id == room_id,
            Violation.created_at >= thirty_days_ago,
        ).all()

        # 按规则类型统计
        rule_counts = {}
        for v in violations:
            rule_counts[v.rule_type] = rule_counts.get(v.rule_type, 0) + 1

        most_friction_rule = max(rule_counts, key=rule_counts.get) if rule_counts else "无"
        rule_labels = {
            "LIGHTS_OFF": "灯光管理纠纷",
            "AC_TEMP": "空调温度纠纷",
            "NOISE": "噪音控制纠纷",
        }
        most_friction_label = rule_labels.get(most_friction_rule, most_friction_rule)

        # 检测行为趋势（基于 IoT 数据）
        recent_iot = db.query(IoTData).filter(
            IoTData.room_id == room_id,
            IoTData.event_timestamp >= datetime.utcnow() - timedelta(days=7),
        ).all()

        behavior_trend = "行为数据暂无明显趋势变化"
        late_night_events = [
            e for e in recent_iot
            if e.event_timestamp.hour >= 0 and e.event_timestamp.hour < 6
        ]
        if len(late_night_events) > len(recent_iot) * 0.3 and len(recent_iot) > 5:
            behavior_trend = "近两周深夜活动频率偏高，作息平衡可能已被打破"

        execution_report = {
            "totalViolationsRecorded": len(violations),
            "ruleBreakdown": rule_counts,
            "mostFrictionRule": most_friction_label,
            "behaviorShiftTrend": behavior_trend,
            "reportGeneratedAt": datetime.utcnow().isoformat(),
        }

        # 创建新周期
        cycle_id = f"CYC_{datetime.utcnow().strftime('%Y_W%W')}_{cycle_number:02d}"
        # 保存公约文件
        covenant_file_url = None
        if covenant_file:
            ext = os.path.splitext(covenant_file.filename)[1] if covenant_file.filename else '.pdf'
            filename = f"covenant_{uuid.uuid4().hex}{ext}"
            filepath = os.path.join(EVIDENCE_DIR, filename)
            with open(filepath, "wb") as buffer:
                shutil.copyfileobj(covenant_file.file, buffer)
            covenant_file_url = f"/uploads/evidence/{filename}"

        revision = GovernanceRevision(
            cycle_id=cycle_id,
            room_id=room_id,
            cycle_number=cycle_number,
            status="active",
            execution_report=json.dumps(execution_report, ensure_ascii=False),
            covenant_content=covenant_content,
            covenant_file_url=covenant_file_url,
        )
        db.add(revision)
        db.commit()
        db.refresh(revision)

        # 创建配套投票会话
        # 创建关联投票
        vote_session_id = f"VOTE_{uuid.uuid4().hex[:8].upper()}"
        member_count = db.query(User).filter(User.room_id == room_id).count() or 4
        vote = Vote(
            vote_id=vote_session_id,
            room_id=room_id,
            title=f"Revision Vote - Cycle {cycle_number}",
            description="New covenant revision initiated. Please vote.",
            vote_type="REVISION",
            status="ACTIVE",
            options='["Agree", "Disagree"]',
            total_voters=member_count,
            expires_at=datetime.utcnow() + timedelta(days=3),
        )
        db.add(vote)
        revision.vote_session_id = vote_session_id
        db.commit()

        data = {
            "roomId": room_id,
            "cycleId": cycle_id,
            "cycleNumber": cycle_number,
            "executionReport": execution_report,
            "voteSessionId": vote_session_id,
            "status": "AWAITING_RE_NEGOTIATION",
        }
        return ResponseWrapper.success(data=data, message="新周期公约迭代已就绪")

    except Exception as e:
        logger.error(f"Initiate revision error: {e}")
        return ResponseWrapper.server_error(str(e))


@router.get("/covenant-history")
async def get_covenant_history(
    room_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """获取公约历史记录"""
    try:
        # 从数据库查询真实的公约历史
        revisions = db.query(GovernanceRevision).filter(
            GovernanceRevision.room_id == room_id,
        ).order_by(GovernanceRevision.cycle_number.desc()).all()

        plans = db.query(CovenanPlan).filter(
            CovenanPlan.room_id == room_id,
        ).all()

        history = []
        for rev in revisions:
            # 解析执行报告
            report = json.loads(rev.execution_report) if rev.execution_report else {}

            # 找到关联的公约方案
            plan_data = None
            for p in plans:
                plan_details = json.loads(p.plan_details) if p.plan_details else {}
                plan_data = {
                    "planId": p.plan_id,
                    "type": p.plan_type,
                    "rules": plan_details,
                }
                break

            history.append({
                "cycleId": rev.cycle_id,
                "cycleNumber": rev.cycle_number,
                "status": rev.status.upper(),
                "createdAt": rev.created_at.isoformat() if rev.created_at else None,
                "plan": plan_data,
                "executionReport": report,
                "covenantContent": rev.covenant_content,
                "covenantFileUrl": rev.covenant_file_url,
            })

        return ResponseWrapper.success(data={
            "roomId": room_id,
            "history": history,
            "total": len(history),
        })

    except Exception as e:
        logger.error(f"Covenant history error: {e}")
        return ResponseWrapper.server_error(str(e))


@router.get("/votes/active")
async def get_active_votes(
    room_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Get active governance votes for the room"""
    try:
        # Query active votes from the votes table
        active_votes = db.query(Vote).filter(
            Vote.room_id == room_id,
            Vote.status == "ACTIVE",
        ).all()

        now = datetime.utcnow()
        votes = []

        for v in active_votes:
            # Check expiration
            if v.expires_at and v.expires_at < now:
                v.status = "EXPIRED"
                continue

            # Get vote records
            records = db.query(VoteRecord).filter(VoteRecord.vote_id == v.vote_id).all()
            option_texts = json.loads(v.options) if v.options else []

            # Count votes per option
            vote_options = []
            for i, text in enumerate(option_texts):
                voter_ids = [r.voter_id for r in records if r.option_index == i]
                vote_options.append({
                    "index": i,
                    "text": text,
                    "vote_count": len(voter_ids),
                    "voter_ids": voter_ids,
                })

            votes.append({
                "voteId": v.vote_id,
                "title": v.title,
                "description": v.description or "",
                "voteType": v.vote_type,
                "status": v.status,
                "options": vote_options,
                "totalVoters": v.total_voters,
                "totalVoted": len(records),
                "createdAt": v.created_at.isoformat() if v.created_at else None,
                "expiresAt": v.expires_at.isoformat() if v.expires_at else None,
            })

        db.commit()  # Update expired status

        return ResponseWrapper.success(data={
            "votes": votes,
            "total": len(votes),
        })

    except Exception as e:
        logger.error(f"Active votes error: {e}")
        return ResponseWrapper.server_error(str(e))

@router.post("/mediation/nvc-generate")
async def generate_nvc_mediation(
    request: NVCRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """生成非暴力沟通 (NVC) 冲突调解话术

    基于冲突类型、当事人实际偏好数据，生成结构化的 NVC 四步调解叙述。
    """
    try:
        # 权限校验
        if user.room_id != request.room_id:
            return ResponseWrapper.forbidden("只能为自己所在寝室生成调解话术")

        # 收集当事人的习惯和偏好数据
        habits = {}
        preferences = {}
        for uid in request.involved_parties:
            habit = db.query(UserHabit).filter(UserHabit.user_id == uid).first()
            pref = db.query(Preference).filter(
                Preference.user_id == uid,
                Preference.room_id == request.room_id,
            ).first()
            if habit:
                habits[uid] = {
                    "sleep_time": habit.sleep_time,
                    "temp_preference": habit.temp_preference,
                    "noise_sensitivity": habit.noise_sensitivity,
                    "stay_up_late": habit.stay_up_late,
                }
            if pref:
                preferences[uid] = {
                    "sleep_time": pref.sleep_time,
                    "ac_temp_preference": pref.ac_temp_preference,
                    "noise_tolerance_level": pref.noise_tolerance_level,
                }

        # 生成 NVC 叙述
        mediation_narrative = _generate_nvc_narrative(
            conflict_type=request.conflict_type,
            involved_parties=request.involved_parties,
            friction_count=request.recent_friction_count,
            habits=habits,
            preferences=preferences,
        )

        # 生成过渡方案（基于冲突类型和实际偏好）
        if request.conflict_type == "AC_TEMPERATURE":
            # 取所有当事人的温度偏好的平均值
            temps = []
            for uid in request.involved_parties:
                if uid in preferences and preferences[uid].get("ac_temp_preference"):
                    temps.append(preferences[uid]["ac_temp_preference"])
                elif uid in habits and habits[uid].get("temp_preference"):
                    # 定性温度偏好映射为数值
                    temp_map = {"怕冷": 28, "适中": 26, "怕热": 24}
                    temps.append(temp_map.get(habits[uid]["temp_preference"], 26))

            suggested_temp = round(sum(temps) / len(temps)) if temps else 25
            transitional = {
                "acTemp": suggested_temp,
                "specialClause": "怕冷方可使用个人薄毯，怕热方可使用USB小风扇",
                "reviewDate": "一周后回顾执行情况",
            }
        elif request.conflict_type == "LIGHT_AND_NOISE":
            transitional = {
                "lightsOffTime": "23:30",
                "specialClause": "晚睡方可使用静音台灯，音量需控制在40dB以下",
                "reviewDate": "一周后回顾执行情况",
            }
        elif request.conflict_type == "SCHEDULE_MISMATCH":
            transitional = {
                "morningProtocol": "早起方使用振动闹钟，轻声行动",
                "nightProtocol": "晚睡方23:30后使用耳机",
                "reviewDate": "一周后回顾执行情况",
            }
        else:
            transitional = {
                "action": "安排一次寝室会议，每人轮流表达需求",
                "reviewDate": "一周后回顾执行情况",
            }

        data = {
            "roomId": request.room_id,
            "conflictType": request.conflict_type,
            "mediationNarrative": mediation_narrative,
            "suggestedTransitionalPlan": transitional,
        }
        return ResponseWrapper.success(data=data, message="NVC调解叙事话术生成成功")

    except Exception as e:
        logger.error(f"NVC mediation error: {e}")
        return ResponseWrapper.server_error(str(e))
