"""
IoT数据源接口 API routes
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.shared import IoTData
from app.schemas.request import IoTWebhookRequest
from app.utils.response_wrapper import ResponseWrapper
from app.utils.constants import DeviceType, ActionType
from dateutil.parser import parse as parse_datetime
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/data-sources", tags=["Data Sources"])


@router.post("/iot-webhook")
async def iot_webhook(
    request: IoTWebhookRequest,
    db: Session = Depends(get_db)
):
    """
    外部行为数据上报 Webhook

    接收智能插座、智能空调日志以及群聊频次数据流

    - **roomId**: 物联网设备或群聊所在的房间ID
    - **deviceType**: 数据源类型 (SMART_AC / SMART_PLUG / CHAT_METRIC)
    - **action**: 发生的动作 (TEMP_CHANGE / POWER_TOGGLE / HIGH_FREQUENCY_CHAT)
    - **value**: 具体数值
    - **operatorId**: 操作人ID (可选)
    - **timestamp**: 事件时间戳 (ISO 8601格式)
    """
    try:
        # 1. 验证设备类型和动作类型
        valid_devices = [e.value for e in DeviceType]
        valid_actions = [e.value for e in ActionType]

        if request.device_type not in valid_devices:
            return ResponseWrapper.client_error(
                f"不支持的设备类型: {request.device_type}，支持: {valid_devices}"
            )

        if request.action not in valid_actions:
            return ResponseWrapper.client_error(
                f"不支持的动作类型: {request.action}，支持: {valid_actions}"
            )

        # 2. 解析时间戳
        try:
            event_ts = parse_datetime(request.timestamp)
        except (ValueError, TypeError):
            return ResponseWrapper.client_error("时间戳格式无效，需 ISO 8601 格式")

        # 3. 存储到 IoT 数据表
        iot_record = IoTData(
            room_id=request.room_id,
            device_type=request.device_type,
            action=request.action,
            value=str(request.value) if request.value is not None else None,
            operator_id=request.operator_id,
            event_timestamp=event_ts,
        )
        db.add(iot_record)
        db.commit()
        db.refresh(iot_record)

        logger.info(
            f"IoT event recorded: room={request.room_id}, "
            f"device={request.device_type}, action={request.action}, "
            f"value={request.value}, operator={request.operator_id}"
        )

        data = {
            "recordId": iot_record.id,
            "roomId": request.room_id,
            "deviceType": request.device_type,
            "action": request.action,
            "value": request.value,
            "timestamp": request.timestamp,
            "recorded": True,
        }
        return ResponseWrapper.success(data=data, message="数据已记录")

    except Exception as e:
        logger.error(f"IoT webhook error: {e}")
        return ResponseWrapper.server_error(str(e))
