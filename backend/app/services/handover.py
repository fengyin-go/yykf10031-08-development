"""节目交接包领域服务：民俗节庆按会场导出节目单，展演调度凭交接回执逐场确认开演。

业务规则：
- 节庆记录必须先「公开发布」，才能按会场导出节目交接包。
- 同一节庆同一会场只交接一次：重复导出同一份交接包只能找到原交接回执。
- 节目包文件在导出时快照存档；展演改期后下载仍返回原文件，
  回执始终关联到当时已经确认的场次。
- 确认开演只认回执节目单内的展演编号与时段，且展演计划自身须处于「已批准」：
  节目单预览不能当作开演凭据，也不能借用相邻会场同名展演的资格。
- 同一回执内同一展演编号重复确认不新增开演记录，返回原记录。
"""
from __future__ import annotations

import csv
import datetime
import io
from typing import Any

from app.store import store

FESTIVAL_MODULE = "festival"
EXHIBITION_MODULE = "exhibition"
PUBLISHED_STATUS = "已发布"
APPROVED_STATUS = "已批准"


def _csv_safe(value: Any) -> Any:
    """与通用导出一致的公式注入防护。"""
    text = str(value) if value is not None else ""
    return "'" + text if text.startswith(("=", "+", "-", "@")) else value


class HandoverService:
    """节目交接包 / 交接回执 / 开演记录的内存仓库与业务规则。"""

    def __init__(self) -> None:
        # (festival_id, venue) -> 节目包（含导出时快照文件）
        self._packages: dict[tuple[int, str], dict[str, Any]] = {}
        # receipt_no -> 交接回执
        self._receipts: dict[str, dict[str, Any]] = {}
        # 开演记录（每条记录属于一个回执下的一个展演编号）
        self._confirmations: list[dict[str, Any]] = []
        self._seq = 0

    # ── 导出交接 ──────────────────────────────────────────────

    def export_handover(
        self, festival_id: int, venue: str
    ) -> tuple[dict[str, Any] | None, str, bool]:
        """按会场导出节目交接包并完成交接。

        返回 (回执视图, 消息, 是否新建)；重复导出返回原交接回执。
        """
        venue = (venue or "").strip()
        festival = store.find(FESTIVAL_MODULE, festival_id)
        if festival is None:
            return None, f"节庆记录 {festival_id} 不存在或已归档", False
        if not venue:
            return None, "请指定要导出节目交接包的会场", False
        key = (festival_id, venue)
        package = self._packages.get(key)
        if package is not None:
            receipt = self._receipt_view(self._receipts[package["receipt_no"]])
            return receipt, "该会场已交接过同一份节目包，返回原交接回执", False
        if festival.get("status") != PUBLISHED_STATUS:
            return None, (
                f"节庆记录当前状态为「{festival.get('status')}」，"
                "公开发布后才能导出节目交接包"
            ), False
        programs = [
            row for row in store.rows(EXHIBITION_MODULE)
            if str(row.get("举办场地", "")).strip() == venue
        ]
        if not programs:
            return None, f"会场「{venue}」没有可交接的展演节目", False
        programs.sort(key=lambda row: (str(row.get("举办日期", "")), int(row.get("id", 0))))
        items = [
            {
                "展演编号": int(row.get("id", 0)),
                "展演名称": row.get("展演名称", ""),
                "时段": row.get("举办日期", ""),
                "会场": row.get("举办场地", ""),
                "快照状态": row.get("status", ""),
            }
            for row in programs
        ]
        self._seq += 1
        receipt_no = f"JJ{festival_id:03d}-{self._seq:04d}"
        exported_at = datetime.datetime.now().isoformat(timespec="seconds")
        filename = f"festival-{festival_id}-handover-{self._seq:04d}.csv"
        package = {
            "receipt_no": receipt_no,
            "festival_id": festival_id,
            "venue": venue,
            "filename": filename,
            "content": self._render_csv(festival, venue, receipt_no, items, exported_at),
        }
        receipt = {
            "receipt_no": receipt_no,
            "festival_id": festival_id,
            "节庆名称": festival.get("节庆名称", ""),
            "venue": venue,
            "exported_at": exported_at,
            "package_file": filename,
            "items": items,
        }
        self._packages[key] = package
        self._receipts[receipt_no] = receipt
        return self._receipt_view(receipt), f"节目交接包已导出并完成交接，交接回执 {receipt_no}", True

    # ── 回执查询 ──────────────────────────────────────────────

    def get_receipt(self, festival_id: int, venue: str) -> dict[str, Any] | None:
        """按节庆与会场查原交接回执（含当时已确认的场次）。"""
        package = self._packages.get((festival_id, (venue or "").strip()))
        if package is None:
            return None
        return self._receipt_view(self._receipts[package["receipt_no"]])

    def get_receipt_by_no(self, receipt_no: str) -> dict[str, Any] | None:
        """按回执编号查原交接回执（含当时已确认的场次）。"""
        receipt = self._receipts.get((receipt_no or "").strip())
        return self._receipt_view(receipt) if receipt is not None else None

    def list_receipts(self, festival_id: int) -> list[dict[str, Any]]:
        """列出一个节庆已发出的全部交接回执。"""
        return [
            self._receipt_view(receipt)
            for receipt in self._receipts.values()
            if receipt["festival_id"] == festival_id
        ]

    def download_package(self, festival_id: int, venue: str) -> tuple[str, str] | None:
        """下载节目包原文件：导出时的快照内容，展演改期后也不变。"""
        package = self._packages.get((festival_id, (venue or "").strip()))
        if package is None:
            return None
        return package["filename"], package["content"]

    # ── 确认开演 ──────────────────────────────────────────────

    def confirm_start(
        self, receipt_no: str, exhibition_id: int, slot: str | None = None
    ) -> tuple[dict[str, Any] | None, str, bool]:
        """调度员凭交接回执为节目单内的展演确认开演（幂等）。

        返回 (开演记录, 消息, 是否新建)；重复确认返回原开演记录。
        """
        receipt = self._receipts.get((receipt_no or "").strip())
        if receipt is None:
            return None, f"交接回执「{receipt_no}」不存在，请先在民俗节庆导出节目交接包", False
        exhibition = store.find(EXHIBITION_MODULE, exhibition_id)
        if exhibition is None:
            return None, f"展演计划 {exhibition_id} 不存在或已归档", False
        item = next(
            (entry for entry in receipt["items"] if int(entry["展演编号"]) == int(exhibition_id)),
            None,
        )
        if item is None:
            return None, (
                f"展演编号 {exhibition_id} 不在回执 {receipt['receipt_no']} 的节目单内，"
                "不能借用其他会场的交接资格"
            ), False
        if slot and slot.strip() and slot.strip() != str(item["时段"]):
            return None, (
                f"展演编号 {exhibition_id} 的时段「{slot.strip()}」"
                f"与节目单时段「{item['时段']}」不一致"
            ), False
        if exhibition.get("status") != APPROVED_STATUS:
            return None, (
                f"展演「{item['展演名称']}」尚未获得生效审批"
                f"（当前状态：{exhibition.get('status')}），节目单预览不能当作开演凭据"
            ), False
        for record in self._confirmations:
            if (
                record["receipt_no"] == receipt["receipt_no"]
                and int(record["展演编号"]) == int(exhibition_id)
            ):
                return dict(record), "该场次已确认开演，沿用原开演记录", False
        record = {
            "id": len(self._confirmations) + 1,
            "receipt_no": receipt["receipt_no"],
            "festival_id": receipt["festival_id"],
            "节庆名称": receipt["节庆名称"],
            "venue": receipt["venue"],
            "展演编号": int(exhibition_id),
            "展演名称": item["展演名称"],
            "时段": item["时段"],
            "confirmed_at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        self._confirmations.append(record)
        return dict(record), f"展演「{item['展演名称']}」已确认开演", True

    # ── 内部工具 ──────────────────────────────────────────────

    def _receipt_view(self, receipt: dict[str, Any]) -> dict[str, Any]:
        """回执视图：节目单快照 + 当时已经确认的场次。"""
        view = dict(receipt)
        view["items"] = [dict(item) for item in receipt["items"]]
        view["confirmations"] = [
            dict(record)
            for record in self._confirmations
            if record["receipt_no"] == receipt["receipt_no"]
        ]
        return view

    @staticmethod
    def _render_csv(
        festival: dict[str, Any],
        venue: str,
        receipt_no: str,
        items: list[dict[str, Any]],
        exported_at: str,
    ) -> str:
        output = io.StringIO()
        output.write("﻿")  # BOM，保证 Excel 打开中文不乱码
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(["节目交接包", f"回执编号:{receipt_no}"])
        writer.writerow(["节庆名称", _csv_safe(festival.get("节庆名称", ""))])
        writer.writerow(["会场", _csv_safe(venue)])
        writer.writerow(["导出时间", exported_at])
        writer.writerow(["展演编号", "展演名称", "时段", "会场", "快照状态"])
        for item in items:
            writer.writerow([
                item["展演编号"],
                _csv_safe(item["展演名称"]),
                _csv_safe(item["时段"]),
                _csv_safe(item["会场"]),
                _csv_safe(item["快照状态"]),
            ])
        return output.getvalue()

    def reset(self) -> None:
        """清空交接数据（测试用）。"""
        self._packages.clear()
        self._receipts.clear()
        self._confirmations.clear()
        self._seq = 0


handover_service = HandoverService()
