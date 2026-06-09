"""
模块二：博弈论协商模块 API routes

基于室友的显式偏好，计算帕累托前沿、纳什谈判解和卡莱-斯莫罗丁斯基解，
并提供方案提交和投票功能。
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database import get_db
from app.deps import get_current_user
from app.models.shared import (
    User, Preference, UserHabit, CovenanPlan, Vote, VoteRecord, Room,
)
from app.schemas.request import CommitPlanRequest, CreateVoteRequest, CastVoteRequest
from app.utils.response_wrapper import ResponseWrapper
from datetime import datetime, timedelta
from itertools import product as iter_product
import uuid
import json
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/negotiation", tags=["Negotiation"])


# ==================== 效用函数 ====================


def _parse_sleep_to_minutes(time_str: str) -> int:
    """HH:mm → 分钟数（凌晨视为24+小时）。"""
    if not time_str:
        return -1
    try:
        parts = time_str.strip().split(":")
        h, m = int(parts[0]), int(parts[1])
        if h < 6:
            h += 24
        return h * 60 + m
    except (ValueError, IndexError):
        return -1


def _minutes_to_time(minutes: int) -> str:
    """分钟数 → HH:mm。"""
    h = (minutes // 60) % 24
    m = minutes % 60
    return f"{h:02d}:{m:02d}"


def _map_temp_pref(temp_pref: str) -> int:
    """定性温度偏好 → 数值。"""
    return {"怕冷": 28, "适中": 26, "怕热": 24}.get(temp_pref, 26)


def _get_roommate_preferences(db: Session, room_id: str) -> list:
    """获取寝室所有成员的偏好数据。

    返回 [{"user_id", "username", "ideal_temp", "ideal_sleep_min"}, ...]
    """
    members = db.query(User).filter(User.room_id == room_id).all()
    if not members:
        return []

    result = []
    for m in members:
        habit = db.query(UserHabit).filter(UserHabit.user_id == m.user_id).first()
        pref = db.query(Preference).filter(
            Preference.user_id == m.user_id,
            Preference.room_id == room_id,
        ).first()

        # 理想温度
        ideal_temp = 26  # 默认
        if habit and habit.temp_preference:
            ideal_temp = _map_temp_pref(habit.temp_preference)
        elif pref and pref.ac_temp_preference:
            ideal_temp = pref.ac_temp_preference

        # 理想睡觉时间（分钟数）
        ideal_sleep = 23 * 60  # 默认 23:00
        if habit and habit.sleep_time:
            parsed = _parse_sleep_to_minutes(habit.sleep_time)
            if parsed > 0:
                ideal_sleep = parsed
        elif pref and pref.sleep_time:
            parsed = _parse_sleep_to_minutes(pref.sleep_time)
            if parsed > 0:
                ideal_sleep = parsed

        result.append({
            "user_id": m.user_id,
            "username": m.username,
            "ideal_temp": ideal_temp,
            "ideal_sleep_min": ideal_sleep,
        })

    return result


def _compute_utility(member: dict, temp: int, sleep_min: int) -> float:
    """计算单个成员对某个方案的效用值（0-10）。

    效用 = 10 - 温度偏离惩罚 - 时间偏离惩罚
    温度偏离：每偏离1°C扣1分
    时间偏离：每偏离30分钟扣1分
    """
    temp_penalty = abs(temp - member["ideal_temp"]) * 1.0
    sleep_penalty = abs(sleep_min - member["ideal_sleep_min"]) / 30.0
    utility = max(0.0, 10.0 - temp_penalty - sleep_penalty)
    return round(utility, 2)


def _generate_plan_candidates() -> list:
    """生成所有候选方案组合。

    温度: 22-28°C，步长1
    睡觉时间: 22:00-01:00，步长30分钟
    """
    temps = list(range(22, 29))  # 22, 23, 24, 25, 26, 27, 28
    sleep_mins = list(range(22 * 60, 25 * 60 + 1, 30))  # 22:00 ~ 01:00 (25:00)

    plans = []
    for t, s in iter_product(temps, sleep_mins):
        plans.append({"temp": t, "sleep_min": s})
    return plans


def _find_pareto_frontier(utilities: list) -> list:
    """从效用向量列表中找出帕累托前沿。

    utilities: [[u1, u2, ...], [u1, u2, ...], ...]
    返回帕累托最优的索引列表。
    """
    n = len(utilities)
    pareto_indices = []

    for i in range(n):
        dominated = False
        for j in range(n):
            if i == j:
                continue
            # j 支配 i：j 的所有维度 >= i，且至少一个 >
            all_geq = all(utilities[j][k] >= utilities[i][k] for k in range(len(utilities[i])))
            any_gt = any(utilities[j][k] > utilities[i][k] for k in range(len(utilities[i])))
            if all_geq and any_gt:
                dominated = True
                break
        if not dominated:
            pareto_indices.append(i)

    return pareto_indices


def _solve_nash(points: list, utilities: list) -> int:
    """纳什谈判解：最大化各成员效用的乘积。

    返回最优方案在 points 列表中的索引。
    """
    best_idx = 0
    best_product = -1

    for i in range(len(utilities)):
        product = 1.0
        for u in utilities[i]:
            product *= max(u, 0.01)  # 避免零乘
        if product > best_product:
            best_product = product
            best_idx = i

    return best_idx


def _solve_ks(points: list, utilities: list, n_members: int) -> int:
    """卡莱-斯莫罗丁斯基解：最小化到理想比例线的距离。

    KS解 = 帕累托前沿上距离理想点 (max_u1, max_u2, ...) 等比例最近的点。
    返回最优方案在 points 列表中的索引。
    """
    # 找每个成员的效用上界
    max_utilities = [max(utilities[i][k] for i in range(len(utilities))) for k in range(n_members)]

    best_idx = 0
    best_distance = float("inf")

    for i in range(len(utilities)):
        # 计算到理想比例线的距离
        # 比例 t 使得 t * max_u_k = u_k 对所有 k 成立
        # 最小化 Σ (u_k - t * max_u_k)^2
        # 最优 t = Σ(u_k * max_u_k) / Σ(max_u_k^2)
        numerator = sum(utilities[i][k] * max_utilities[k] for k in range(n_members))
        denominator = sum(mk ** 2 for mk in max_utilities)

        if denominator > 0:
            t = numerator / denominator
        else:
            t = 0

        distance = sum((utilities[i][k] - t * max_utilities[k]) ** 2 for k in range(n_members))

        if distance < best_distance:
            best_distance = distance
            best_idx = i

    return best_idx


# ==================== 路由端点 ====================


@router.get("/pareto-frontier")
async def get_pareto_frontier(
    room_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """获取帕累托前沿数据点 (Pareto Frontier)

    基于寝室成员的显式偏好，计算所有候选方案的效用，
    筛选出帕累托最优的方案集合。
    """
    try:
        roommates = _get_roommate_preferences(db, room_id)
        if len(roommates) < 2:
            return ResponseWrapper.client_error("寝室至少需要2名成员才能进行协商")

        # 生成候选方案
        candidates = _generate_plan_candidates()

        # 计算每个方案对每个成员的效用
        all_utilities = []
        for plan in candidates:
            utils = [_compute_utility(m, plan["temp"], plan["sleep_min"]) for m in roommates]
            all_utilities.append(utils)

        # 找帕累托前沿
        pareto_indices = _find_pareto_frontier(all_utilities)

        # 构建响应
        dimensions = [f"{m['username']}_满意度" for m in roommates]
        points = []
        for idx in pareto_indices:
            plan = candidates[idx]
            points.append({
                "planId": f"P_FRONT_{idx:03d}",
                "satisfactionVector": all_utilities[idx],
                "details": {
                    "acTemp": plan["temp"],
                    "lightsOffTime": _minutes_to_time(plan["sleep_min"]),
                },
            })

        # 按第一个成员的效用排序
        points.sort(key=lambda p: p["satisfactionVector"][0], reverse=True)

        # 限制返回数量（最多20个点）
        if len(points) > 20:
            # 均匀采样
            step = len(points) // 20
            points = points[::step][:20]

        frontier_data = {
            "roomId": room_id,
            "dimensions": dimensions,
            "points": points,
            "totalCandidates": len(candidates),
            "paretoOptimalCount": len(pareto_indices),
        }
        return ResponseWrapper.success(data=frontier_data)

    except Exception as e:
        logger.error(f"Pareto frontier error: {e}")
        return ResponseWrapper.server_error(str(e))


@router.get("/optimal-solutions")
async def get_optimal_solutions(
    room_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """获取博弈最优解 (纳什谈判解 & KS解)

    在帕累托前沿上分别计算纳什解和卡莱-斯莫罗丁斯基解。
    """
    try:
        roommates = _get_roommate_preferences(db, room_id)
        if len(roommates) < 2:
            return ResponseWrapper.client_error("寝室至少需要2名成员才能计算最优解")

        n_members = len(roommates)

        # 生成候选方案
        candidates = _generate_plan_candidates()

        # 计算效用
        all_utilities = []
        for plan in candidates:
            utils = [_compute_utility(m, plan["temp"], plan["sleep_min"]) for m in roommates]
            all_utilities.append(utils)

        # 帕累托前沿
        pareto_indices = _find_pareto_frontier(all_utilities)

        if not pareto_indices:
            return ResponseWrapper.client_error("无法计算帕累托前沿，偏好数据可能不足")

        pareto_points = [candidates[i] for i in pareto_indices]
        pareto_utilities = [all_utilities[i] for i in pareto_indices]

        # 纳什解
        nash_idx = _solve_nash(pareto_points, pareto_utilities)
        nash_plan = pareto_points[nash_idx]
        nash_utils = pareto_utilities[nash_idx]

        # KS解
        ks_idx = _solve_ks(pareto_points, pareto_utilities, n_members)
        ks_plan = pareto_points[ks_idx]
        ks_utils = pareto_utilities[ks_idx]

        # 如果两个解相同，微调 KS 解以提供多样性
        if nash_idx == ks_idx and len(pareto_points) > 1:
            # 选一个离纳什解最远的帕累托点
            max_dist = -1
            alt_idx = 0
            for i in range(len(pareto_points)):
                if i == nash_idx:
                    continue
                dist = sum((pareto_utilities[i][k] - nash_utils[k]) ** 2 for k in range(n_members))
                if dist > max_dist:
                    max_dist = dist
                    alt_idx = i
            ks_idx = alt_idx
            ks_plan = pareto_points[ks_idx]
            ks_utils = pareto_utilities[ks_idx]

        # 3. 平等解 (Egalitarian) - 最大化最小效用
        egal_idx = 0
        egal_max_min = -1
        for i in range(len(pareto_utilities)):
            min_util = min(pareto_utilities[i])
            if min_util > egal_max_min:
                egal_max_min = min_util
                egal_idx = i
        egal_plan = pareto_points[egal_idx]
        egal_utils = pareto_utilities[egal_idx]

        # 4. 功利主义解 (Utilitarian) - 最大化总效用
        util_idx = 0
        util_max_sum = -1
        for i in range(len(pareto_utilities)):
            total = sum(pareto_utilities[i])
            if total > util_max_sum:
                util_max_sum = total
                util_idx = i
        util_plan = pareto_points[util_idx]
        util_utils = pareto_utilities[util_idx]

        # 5. 折中解 - 选择最接近平均效用的点
        avg_utils = [sum(pareto_utilities[i][k] for i in range(len(pareto_utilities))) / len(pareto_utilities) for k in range(n_members)]
        comp_idx = 0
        comp_min_dist = float('inf')
        for i in range(len(pareto_utilities)):
            dist = sum((pareto_utilities[i][k] - avg_utils[k]) ** 2 for k in range(n_members))
            if dist < comp_min_dist:
                comp_min_dist = dist
                comp_idx = i
        comp_plan = pareto_points[comp_idx]
        comp_utils = pareto_utilities[comp_idx]

        def build_plan_description(plan, utils, method_name, method_label, basis):
            temp = plan["temp"]
            sleep = _minutes_to_time(plan["sleep_min"])
            utils_str = ", ".join(
                f"{roommates[k]['username']}={utils[k]:.1f}" for k in range(n_members)
            )
            details = {
                "acTemp": temp,
                "lightsOffTime": sleep,
            }
            for k in range(n_members):
                details[f"{roommates[k]['username']}满意度"] = f"{utils[k]:.1f}"
            return {
                "planId": f"P_{method_name.upper()}_{uuid.uuid4().hex[:4].upper()}",
                "methodName": method_name,
                "methodLabel": method_label,
                "mathematicalBasis": basis,
                "description": f"{method_label}（各成员效用: {utils_str}）",
                "details": details,
            }

        # Build formula strings separately to avoid f-string backslash issues
        nash_formula = " × ".join(f"U_{m['username']}" for m in roommates)
        util_formula = " + ".join(f"U_{m['username']}" for m in roommates)

        all_solutions = [
            build_plan_description(nash_plan, nash_utils, "nash", "纳什博弈解",
                f"Maximize {nash_formula}"),
            build_plan_description(ks_plan, ks_utils, "ks", "卡莱-斯莫罗丁斯基解",
                "Proportional to Ideal Maximum Payoff (最小化到理想比例线的距离)"),
            build_plan_description(egal_plan, egal_utils, "egalitarian", "平等解",
                "Maximize min(U_i) (最大化最低效用，保障弱势方)"),
            build_plan_description(util_plan, util_utils, "utilitarian", "功利主义解",
                f"Maximize {util_formula} (最大化总效用)"),
            build_plan_description(comp_plan, comp_utils, "compromise", "折中解",
                "Minimize distance to average utility (最接近全体平均满意度)"),
        ]

        solutions = {
            "roomId": room_id,
            "solutions": all_solutions,
            "roommates": [
                {"userId": m["user_id"], "username": m["username"],
                 "idealTemp": m["ideal_temp"],
                 "idealSleepTime": _minutes_to_time(m["ideal_sleep_min"])}
                for m in roommates
            ],
        }
        return ResponseWrapper.success(data=solutions)

    except Exception as e:
        logger.error(f"Optimal solutions error: {e}")
        return ResponseWrapper.server_error(str(e))


@router.post("/commit-plan")
async def commit_plan(
    request: CommitPlanRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """提交最终协商方案

    将选定的方案保存到 CovenanPlan 表。
    """
    try:
        # 权限校验
        if user.room_id != request.room_id:
            return ResponseWrapper.forbidden("只能为自己所在寝室提交方案")

        # 验证同意人数
        room = db.query(Room).filter(Room.room_id == request.room_id).first()
        if not room:
            return ResponseWrapper.not_found("未找到该寝室")

        members = db.query(User).filter(User.room_id == request.room_id).all()
        member_ids = {m.user_id for m in members}

        # 验证同意的用户确实在该寝室
        invalid_users = set(request.agreed_user_ids) - member_ids
        if invalid_users:
            return ResponseWrapper.client_error(f"用户 {invalid_users} 不在该寝室中")

        # 构建方案详情
        plan_details = request.custom_adjustment or {}
        plan_details["agreedUserIds"] = request.agreed_user_ids
        plan_details["agreedCount"] = len(request.agreed_user_ids)
        plan_details["totalMembers"] = len(members)
        if request.plan_content:
            plan_details["planContent"] = request.plan_content

        # 归档该房间之前的活跃方案
        old_plans = db.query(CovenanPlan).filter(
            CovenanPlan.room_id == request.room_id,
            CovenanPlan.status == "active",
        ).all()
        for p in old_plans:
            p.status = "archived"

        # 创建新方案
        plan_id = f"P_{uuid.uuid4().hex[:8].upper()}"
        plan = CovenanPlan(
            plan_id=plan_id,
            room_id=request.room_id,
            plan_type="custom",
            plan_details=json.dumps(plan_details, ensure_ascii=False),
            status="active",
        )
        db.add(plan)
        db.commit()
        db.refresh(plan)

        data = {
            "roomId": request.room_id,
            "covenantPlanId": plan.id,
            "planId": plan_id,
            "chosenPlanId": request.chosen_plan_id,
            "agreedUserIds": request.agreed_user_ids,
            "status": "committed",
            "createdAt": plan.created_at.isoformat(),
        }
        return ResponseWrapper.success(data=data, message="协商方案已保存并生效")

    except Exception as e:
        logger.error(f"Commit plan error: {e}")
        db.rollback()
        return ResponseWrapper.server_error(str(e))


# ==================== 投票系统 ====================


@router.post("/votes/create")
async def create_vote(
    request: CreateVoteRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """创建投票"""
    try:
        # 权限校验
        if user.room_id != request.room_id:
            return ResponseWrapper.forbidden("只能为自己所在寝室创建投票")

        # 统计寝室人数
        members = db.query(User).filter(User.room_id == request.room_id).all()

        vote_id = f"VOTE_{uuid.uuid4().hex[:8].upper()}"
        now = datetime.utcnow()
        expires_at = now + timedelta(hours=request.expires_in_hours)

        vote = Vote(
            vote_id=vote_id,
            room_id=request.room_id,
            title=request.title,
            description=request.description,
            vote_type=request.vote_type,
            status="ACTIVE",
            options=json.dumps(request.options, ensure_ascii=False),
            related_plan_id=request.related_plan_id,
            total_voters=len(members),
            expires_at=expires_at,
        )
        db.add(vote)
        db.commit()
        db.refresh(vote)

        # 构建返回的选项列表
        vote_options = [
            {"index": i, "text": opt, "vote_count": 0, "voter_ids": []}
            for i, opt in enumerate(request.options)
        ]

        data = {
            "voteId": vote_id,
            "roomId": request.room_id,
            "title": request.title,
            "description": request.description,
            "voteType": request.vote_type,
            "status": "ACTIVE",
            "options": vote_options,
            "totalVoters": len(members),
            "totalVoted": 0,
            "relatedPlanId": request.related_plan_id,
            "createdAt": now.isoformat(),
            "expiresAt": expires_at.isoformat(),
            "result": None,
        }
        return ResponseWrapper.success(data=data, message="投票已创建")

    except Exception as e:
        logger.error(f"Create vote error: {e}")
        db.rollback()
        return ResponseWrapper.server_error(str(e))


@router.get("/votes/list")
async def list_votes(
    room_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """获取寝室投票列表"""
    try:
        votes = db.query(Vote).filter(
            Vote.room_id == room_id,
        ).order_by(Vote.created_at.desc()).all()

        now = datetime.utcnow()
        result = []

        for v in votes:
            # 检查是否过期
            if v.status == "ACTIVE" and v.expires_at and v.expires_at < now:
                v.status = "EXPIRED"

            # 查询投票记录
            records = db.query(VoteRecord).filter(VoteRecord.vote_id == v.vote_id).all()
            option_texts = json.loads(v.options) if v.options else []

            # 统计各选项得票
            vote_options = []
            for i, text in enumerate(option_texts):
                voter_ids = [r.voter_id for r in records if r.option_index == i]
                vote_options.append({
                    "index": i,
                    "text": text,
                    "vote_count": len(voter_ids),
                    "voter_ids": voter_ids,
                })

            # 判断结果
            result_text = None
            if v.status in ("PASSED", "REJECTED", "EXPIRED"):
                result_text = v.result
            elif len(records) >= v.total_voters:
                # 所有人已投票，自动判定
                max_opt = max(vote_options, key=lambda o: o["vote_count"])
                result_text = f"通过: {max_opt['text']}"

            result.append({
                "voteId": v.vote_id,
                "roomId": v.room_id,
                "title": v.title,
                "description": v.description,
                "voteType": v.vote_type,
                "status": v.status,
                "options": vote_options,
                "totalVoters": v.total_voters,
                "totalVoted": len(records),
                "relatedPlanId": v.related_plan_id,
                "createdAt": v.created_at.isoformat() if v.created_at else None,
                "expiresAt": v.expires_at.isoformat() if v.expires_at else None,
                "result": result_text,
            })

        db.commit()  # 保存状态更新

        return ResponseWrapper.success(data={
            "votes": result,
            "total": len(result),
        })

    except Exception as e:
        logger.error(f"List votes error: {e}")
        return ResponseWrapper.server_error(str(e))


@router.post("/votes/cast")
async def cast_vote(
    request: CastVoteRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """投票"""
    try:
        voter_id = request.voter_id or user.user_id

        # 查找投票
        vote = db.query(Vote).filter(Vote.vote_id == request.vote_id).first()
        if not vote:
            return ResponseWrapper.not_found("未找到该投票")

        if vote.status != "ACTIVE":
            return ResponseWrapper.client_error(f"该投票已结束（状态: {vote.status}）")

        # 检查是否过期
        if vote.expires_at and vote.expires_at < datetime.utcnow():
            vote.status = "EXPIRED"
            db.commit()
            return ResponseWrapper.client_error("该投票已过期")

        # 检查是否已投过票
        existing = db.query(VoteRecord).filter(
            VoteRecord.vote_id == request.vote_id,
            VoteRecord.voter_id == voter_id,
        ).first()
        if existing:
            return ResponseWrapper.client_error("你已经投过票了")

        # 验证选项索引
        option_texts = json.loads(vote.options) if vote.options else []
        if request.option_index < 0 or request.option_index >= len(option_texts):
            return ResponseWrapper.client_error(f"无效的选项索引，有效范围: 0-{len(option_texts)-1}")

        # 记录投票
        record = VoteRecord(
            vote_id=request.vote_id,
            voter_id=voter_id,
            option_index=request.option_index,
        )
        db.add(record)

        # 检查是否所有人都投完了
        total_voted = db.query(func.count(VoteRecord.id)).filter(
            VoteRecord.vote_id == request.vote_id,
        ).scalar() + 1  # +1 因为当前这条还没 commit

        if total_voted >= vote.total_voters:
            # 自动判定结果
            all_records = db.query(VoteRecord).filter(
                VoteRecord.vote_id == request.vote_id,
            ).all()
            all_records.append(record)  # 加上当前投票

            vote_counts = {}
            for r in all_records:
                vote_counts[r.option_index] = vote_counts.get(r.option_index, 0) + 1

            winner_idx = max(vote_counts, key=vote_counts.get)
            winner_text = option_texts[winner_idx]
            vote.status = "PASSED"
            vote.result = f"通过: {winner_text}（{vote_counts[winner_idx]}票）"

        db.commit()

        data = {
            "voteId": request.vote_id,
            "voterId": voter_id,
            "optionIndex": request.option_index,
            "optionText": option_texts[request.option_index],
            "status": "recorded",
            "message": "投票已记录",
        }
        return ResponseWrapper.success(data=data, message="投票成功")

    except Exception as e:
        logger.error(f"Cast vote error: {e}")
        db.rollback()
        return ResponseWrapper.server_error(str(e))


@router.get("/votes/{vote_id}")
async def get_vote_detail(
    vote_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """获取投票详情"""
    try:
        vote = db.query(Vote).filter(Vote.vote_id == vote_id).first()
        if not vote:
            return ResponseWrapper.not_found("未找到该投票")

        # 检查是否过期
        if vote.status == "ACTIVE" and vote.expires_at and vote.expires_at < datetime.utcnow():
            vote.status = "EXPIRED"
            db.commit()

        # 查询投票记录
        records = db.query(VoteRecord).filter(VoteRecord.vote_id == vote_id).all()
        option_texts = json.loads(vote.options) if vote.options else []

        vote_options = []
        for i, text in enumerate(option_texts):
            voter_ids = [r.voter_id for r in records if r.option_index == i]
            vote_options.append({
                "index": i,
                "text": text,
                "vote_count": len(voter_ids),
                "voter_ids": voter_ids,
            })

        data = {
            "voteId": vote.vote_id,
            "roomId": vote.room_id,
            "title": vote.title,
            "description": vote.description,
            "voteType": vote.vote_type,
            "status": vote.status,
            "options": vote_options,
            "totalVoters": vote.total_voters,
            "totalVoted": len(records),
            "relatedPlanId": vote.related_plan_id,
            "createdAt": vote.created_at.isoformat() if vote.created_at else None,
            "expiresAt": vote.expires_at.isoformat() if vote.expires_at else None,
            "result": vote.result,
        }
        return ResponseWrapper.success(data=data)

    except Exception as e:
        logger.error(f"Vote detail error: {e}")
        return ResponseWrapper.server_error(str(e))
