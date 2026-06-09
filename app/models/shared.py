"""
Shared database models and base classes.
"""

from sqlalchemy import Column, String, Integer, DateTime, Float, Boolean, Text, ForeignKey
from datetime import datetime
from app.database import Base


class TimestampMixin:
    """时间戳混入类"""
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class User(Base, TimestampMixin):
    """用户模型"""
    __tablename__ = "users"

    user_id = Column(String(50), primary_key=True, index=True)
    school_id = Column(String(50), ForeignKey("schools.school_id"), nullable=False, index=True)
    room_id = Column(String(50), index=True, nullable=True)
    username = Column(String(100), nullable=False)
    real_name = Column(String(50), nullable=True)  # 真实姓名
    student_id = Column(String(30), nullable=True, index=True)  # 学号
    email = Column(String(100), unique=True, nullable=True, index=True)
    phone = Column(String(20), unique=True, nullable=True, index=True)
    password_hash = Column(String(255), nullable=False)
    is_email_verified = Column(Boolean, default=False)
    is_phone_verified = Column(Boolean, default=False)
    credit_score = Column(Integer, default=100)  # 信用积分
    voting_weight_modifier = Column(Float, default=1.0)  # 投票权重修正器
    role = Column(String(20), default="user")  # user / school_admin / super_admin
    is_banned = Column(Boolean, default=False)  # 封禁状态


class Room(Base, TimestampMixin):
    """房间模型"""
    __tablename__ = "rooms"

    room_id = Column(String(50), primary_key=True, index=True)
    school_id = Column(String(50), ForeignKey("schools.school_id"), nullable=False, index=True)
    room_name = Column(String(100), nullable=False)
    capacity = Column(Integer, default=4)
    current_cycle = Column(String(50), nullable=True)  # 当前周期ID


class Preference(Base, TimestampMixin):
    """用户偏好模型"""
    __tablename__ = "preferences"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(50), index=True)
    room_id = Column(String(50), index=True)
    sleep_time = Column(String(5), nullable=True)  # HH:mm format
    ac_temp_preference = Column(Integer, nullable=True)  # 摄氏度
    noise_tolerance_level = Column(Integer, nullable=True)  # 1-5
    preference_type = Column(String(20), default="explicit")  # explicit or implicit


class IoTData(Base, TimestampMixin):
    """IoT设备数据模型"""
    __tablename__ = "iot_data"

    id = Column(Integer, primary_key=True, index=True)
    room_id = Column(String(50), index=True)
    device_type = Column(String(50), nullable=False)
    action = Column(String(50), nullable=False)
    value = Column(String(255), nullable=True)
    operator_id = Column(String(50), nullable=True)
    event_timestamp = Column(DateTime, nullable=False)


class Violation(Base, TimestampMixin):
    """违约事件模型"""
    __tablename__ = "violations"

    id = Column(Integer, primary_key=True, index=True)
    room_id = Column(String(50), index=True)
    reporter_id = Column(String(50), index=True)  # 举报者
    violator_id = Column(String(50), index=True)  # 违约者
    rule_type = Column(String(50), nullable=False)
    evidence_log = Column(Text, nullable=False)
    evidence_images = Column(Text, nullable=True)  # JSON array of image URLs
    deducted_points = Column(Integer, default=0)  # 扣分（AI通过后才真正扣）
    # 状态流转: pending_analysis → analyzed → appealed → reviewed
    status = Column(String(20), default="pending_analysis")
    # AI分析结果
    ai_score = Column(Float, nullable=True)  # AI评分 0-1
    ai_decision = Column(String(20), nullable=True)  # pass / reject
    ai_analysis = Column(Text, nullable=True)  # 结构化分析JSON（不返前端）
    # 申诉相关
    appeal_reason = Column(Text, nullable=True)  # 申诉理由
    appeal_status = Column(String(20), nullable=True)  # pending / upheld / overturned
    reviewer_id = Column(String(50), nullable=True)  # 审核管理员
    review_note = Column(Text, nullable=True)  # 管理员备注
    reviewed_at = Column(DateTime, nullable=True)


class CovenanPlan(Base, TimestampMixin):
    """寝室公约方案模型"""
    __tablename__ = "covenant_plans"

    id = Column(Integer, primary_key=True, index=True)
    plan_id = Column(String(50), unique=True, index=True)
    room_id = Column(String(50), index=True)
    plan_type = Column(String(50), nullable=False)  # nash, kalai_smorodinsky, custom
    plan_details = Column(Text, nullable=False)  # JSON format
    status = Column(String(20), default="active")  # active, archived
    voting_ids = Column(Text, nullable=True)  # JSON array


class GovernanceRevision(Base, TimestampMixin):
    """治理周期修订模型"""
    __tablename__ = "governance_revisions"

    id = Column(Integer, primary_key=True, index=True)
    cycle_id = Column(String(50), unique=True, index=True)
    room_id = Column(String(50), index=True)
    cycle_number = Column(Integer, nullable=False)
    status = Column(String(20), default="active")  # active, completed
    execution_report = Column(Text, nullable=True)  # JSON format
    vote_session_id = Column(String(50), nullable=True)
    covenant_content = Column(Text, nullable=True)  # 公约内容文本
    covenant_file_url = Column(String(500), nullable=True)  # 公约文件URL


class Vote(Base, TimestampMixin):
    """投票模型"""
    __tablename__ = "votes"

    id = Column(Integer, primary_key=True, index=True)
    vote_id = Column(String(50), unique=True, index=True)
    room_id = Column(String(50), index=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    vote_type = Column(String(20), default="PLAN")  # PLAN, REVISION, GENERAL
    status = Column(String(20), default="ACTIVE")  # ACTIVE, PASSED, REJECTED, EXPIRED
    options = Column(Text, nullable=False)  # JSON array of option texts
    related_plan_id = Column(String(50), nullable=True)
    total_voters = Column(Integer, default=0)
    expires_at = Column(DateTime, nullable=True)
    result = Column(String(200), nullable=True)  # 最终结果描述


class VoteRecord(Base, TimestampMixin):
    """投票记录模型（每人一票）"""
    __tablename__ = "vote_records"

    id = Column(Integer, primary_key=True, index=True)
    vote_id = Column(String(50), index=True)
    voter_id = Column(String(50), index=True)
    option_index = Column(Integer, nullable=False)


class UserHabit(Base, TimestampMixin):
    """用户习惯模型"""
    __tablename__ = "user_habits"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(50), unique=True, index=True)
    sleep_time = Column(String(20), nullable=True)  # 睡觉时间
    wake_time = Column(String(20), nullable=True)  # 起床时间
    expected_sleep_time = Column(String(20), nullable=True)  # 期望睡觉时间
    expected_wake_time = Column(String(20), nullable=True)  # 期望起床时间
    weekend_diff = Column(String(50), nullable=True)  # 周末差异
    alarm_habit = Column(String(50), nullable=True)  # 闹钟习惯
    nap_habit = Column(Boolean, default=False)  # 午休习惯
    stay_up_late = Column(Boolean, default=False)  # 经常熬夜
    cleanliness = Column(String(20), nullable=True)  # 打扫频率
    clean_level = Column(Integer, default=3)  # 整洁度要求 1-5
    shower_freq = Column(String(20), nullable=True)  # 洗澡频率
    clothes_wash = Column(String(20), nullable=True)  # 洗衣习惯
    trash_duty = Column(String(20), nullable=True)  # 倒垃圾频率
    meal_regularity = Column(String(20), nullable=True)  # 饮食规律
    strong_food = Column(String(20), nullable=True)  # 重口味食物
    delivery_freq = Column(String(20), nullable=True)  # 外卖频率
    temp_preference = Column(String(10), nullable=True)  # 温度偏好
    window_ventilation = Column(Boolean, default=False)  # 喜欢开窗
    light_preference = Column(String(20), nullable=True)  # 照明偏好
    ac_habit = Column(String(20), nullable=True)  # 空调习惯
    night_light = Column(String(20), nullable=True)  # 夜灯习惯
    noise_sensitivity = Column(String(20), nullable=True)  # 噪音敏感度
    use_headphones = Column(Boolean, default=False)  # 戴耳机
    game_video_sound = Column(Boolean, default=False)  # 游戏视频外放
    video_call_tolerance = Column(String(20), nullable=True)  # 视频通话容忍度
    video_call_freq = Column(String(20), nullable=True)  # 视频通话频率
    personality = Column(String(10), nullable=True)  # 性格
    bring_friends = Column(String(10), nullable=True)  # 带朋友频率
    smoking = Column(Boolean, default=False)  # 抽烟
    snoring = Column(Boolean, default=False)  # 打呼噜
    has_partner = Column(Boolean, default=False)  # 有对象
    partner_call_freq = Column(String(20), nullable=True)  # 与对象通话频率
    study_location = Column(String(20), nullable=True)  # 学习地点
    quiet_study = Column(Boolean, default=False)  # 需要安静备考
    exam_behavior = Column(String(20), nullable=True)  # 考试期间行为
    remote_work = Column(Boolean, default=False)  # 远程办公
    room_time = Column(String(20), nullable=True)  # 在寝室时间
    item_sharing = Column(String(20), nullable=True)  # 物品分享
    borrow_tolerance = Column(String(20), nullable=True)  # 借用容忍度
    eat_near_desk = Column(String(20), nullable=True)  # 在书桌旁吃东西
    public_space = Column(String(20), nullable=True)  # 公共空间使用
    conflict_resolution = Column(String(20), nullable=True)  # 冲突解决方式
    covenant_willingness = Column(Boolean, default=False)  # 公约意愿
    duty_system = Column(String(20), nullable=True)  # 值日制度
    special_schedule = Column(Text, nullable=True)  # 特殊作息说明
