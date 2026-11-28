"""民俗节庆领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

节目交接包：节庆「公开发布」后可按会场导出节目交接包，交给展演调度逐场确认开演；
具体规则见 app/services/handover.py。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.handover import handover_service


class FestivalService(BaseModuleService):
    MODULE = "festival"
    ENTITY = "节庆记录"
    OPERATION_TERM = "审核记录"
    LIST_FIELDS = ["节庆名称", "举办地区", "举办时段", "参与人数", "主要活动", "组织单位", "记录形式", "备注说明"]
    REQUIRED_FIELDS = ["节庆名称", "举办地区", "举办时段"]
    STATUS_ORDER = ["草稿", "待审核", "已记录", "已发布"]
    ACTION_RULES = {"审核记录": "已记录", "补充资料": "草稿", "公开发布": "已发布"}
    NEGATIVE_ACTIONS = []

    # ── 节目交接包 ────────────────────────────────────────────

    def export_handover(
        self, festival_id: int, venue: str
    ) -> tuple[dict[str, Any] | None, str, bool]:
        """按会场导出节目交接包；重复导出同一份交接包只返回原交接回执。"""
        return handover_service.export_handover(festival_id, venue)

    def handover_receipt(self, festival_id: int, venue: str) -> dict[str, Any] | None:
        """按会场查原交接回执（含当时已经确认的场次）。"""
        return handover_service.get_receipt(festival_id, venue)

    def list_handovers(self, festival_id: int) -> list[dict[str, Any]]:
        """列出本节庆已发出的全部交接回执。"""
        return handover_service.list_receipts(festival_id)

    def download_handover(self, festival_id: int, venue: str) -> tuple[str, str] | None:
        """下载节目包原文件；展演改期后仍返回导出时的快照。"""
        return handover_service.download_package(festival_id, venue)
