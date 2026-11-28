"""展演组织领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

确认开演：调度员持民俗节庆发出的交接回执，在本模块按收到的节目逐场确认开演；
具体规则见 app/services/handover.py。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.handover import handover_service


class ExhibitionService(BaseModuleService):
    MODULE = "exhibition"
    ENTITY = "展演计划"
    OPERATION_TERM = "审批展演"
    LIST_FIELDS = ["展演名称", "参展项目", "举办日期", "举办场地", "观展人数", "媒体报道", "展演状态", "备注说明"]
    REQUIRED_FIELDS = ["展演名称", "参展项目", "举办日期"]
    STATUS_ORDER = ["草稿", "待审批", "已批准", "已闭幕"]
    ACTION_RULES = {"审批展演": "已批准", "调整方案": "待审批", "闭幕总结": "已闭幕"}
    NEGATIVE_ACTIONS = []

    # ── 确认开演 ──────────────────────────────────────────────

    def confirm_start(
        self, exhibition_id: int, receipt_no: str, slot: str | None = None
    ) -> tuple[dict[str, Any] | None, str, bool]:
        """凭交接回执确认开演：只认回执节目单内的展演编号与时段，
        且展演计划自身须处于「已批准」；重复确认沿用原开演记录。"""
        return handover_service.confirm_start(receipt_no, exhibition_id, slot)
