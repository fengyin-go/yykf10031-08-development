"""统一资源接口：查询、导出、登记和动作按模块 key 分派到领域服务。

跨模块数据流端点：GET /api/data-flows、POST /api/data-flows/{flow_id}/execute
"""
from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app.schemas import (
    ActionPayload,
    ActionResult,
    ConfirmStartPayload,
    EntryPayload,
    HandoverPayload,
    PageResult,
)
from app.services import service_for
from app.services.base import BaseModuleService
from app.services.data_flow import data_flow_service
from app.services.handover import handover_service

router = APIRouter(prefix="/api", tags=["业务资源"])


def require_service(module: str):
    service = service_for(module)
    if service is None:
        raise HTTPException(status_code=404, detail=f"未知业务模块：{module}")
    return service


# ── 节目交接包：民俗节庆按会场导出，展演组织凭回执逐场确认开演 ──
# 注意：这些固定前缀路由必须放在通用 {module} 路由之前，
# 否则 /api/handover/{receipt_no} 会被 /{module}/{entry_id} 抢先匹配。

@router.post("/festival/{festival_id}/handover", response_model=ActionResult)
def export_festival_handover(festival_id: int, payload: HandoverPayload) -> ActionResult:
    """按会场导出节目交接包并完成交接；重复导出同一份交接包只返回原交接回执。"""
    receipt, message, created = handover_service.export_handover(
        festival_id, payload.venue or "")
    result = ActionResult(ok=receipt is not None, message=message)
    if receipt is not None:
        result.entry = {"created": created, "receipt": receipt}
    return result


@router.get("/festival/{festival_id}/handover")
def get_festival_handover(
    festival_id: int, venue: str | None = Query(default=None)
) -> Any:
    """查交接回执：带 venue 查该会场的原回执，不带则列出本节庆全部回执。"""
    service = require_service("festival")
    if service.get_entry(festival_id) is None:
        raise HTTPException(status_code=404, detail=f"节庆记录 {festival_id} 不存在或已归档")
    if venue and venue.strip():
        receipt = handover_service.get_receipt(festival_id, venue.strip())
        if receipt is None:
            raise HTTPException(
                status_code=404, detail=f"会场「{venue.strip()}」还没有交接回执")
        return receipt
    return handover_service.list_receipts(festival_id)


@router.get("/festival/{festival_id}/handover/download")
def download_festival_handover(
    festival_id: int, venue: str = Query(default="")
) -> StreamingResponse:
    """下载节目包原文件：导出时的快照，展演改期后内容不变。"""
    found = handover_service.download_package(festival_id, venue.strip())
    if found is None:
        raise HTTPException(status_code=404, detail=f"会场「{venue}」还没有已发出的节目包")
    filename, content = found
    return StreamingResponse(
        iter([content]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/handover/{receipt_no}")
def get_handover_receipt(receipt_no: str) -> dict[str, Any]:
    """按回执编号查原交接回执（含当时已经确认的场次）。"""
    receipt = handover_service.get_receipt_by_no(receipt_no)
    if receipt is None:
        raise HTTPException(status_code=404, detail=f"交接回执「{receipt_no}」不存在")
    return receipt


@router.post("/exhibition/{entry_id}/confirm-start", response_model=ActionResult)
def confirm_exhibition_start(entry_id: int, payload: ConfirmStartPayload) -> ActionResult:
    """调度员凭交接回执为节目单内的展演确认开演；重复确认沿用原开演记录。"""
    record, message, created = handover_service.confirm_start(
        payload.receipt_no or "", entry_id, payload.slot)
    result = ActionResult(ok=record is not None, message=message)
    if record is not None:
        result.entry = {"created": created, "record": record}
    return result


@router.get("/{module}", response_model=PageResult[dict])
def list_entries(
    module: str,
    request: Request,
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
) -> PageResult[dict]:
    service = require_service(module)
    filters = {
        key: value.strip()
        for key, value in request.query_params.items()
        if key in service.LIST_FIELDS and value.strip()
    }
    items, total = service.list_entries(
        filters=filters, keyword=keyword, status=status, page=page, size=size)
    return PageResult(items=items, total=total, page=page, size=size)


@router.get("/{module}/export")
def export_entries(
    module: str,
    request: Request,
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
) -> StreamingResponse:
    service = require_service(module)
    filters = {
        key: value.strip()
        for key, value in request.query_params.items()
        if key in service.LIST_FIELDS and value.strip()
    }
    items, _ = service.list_entries(
        filters=filters, keyword=keyword, status=status, page=1, size=1_000_000)
    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["id", *service.LIST_FIELDS, "status"])
    for item in items:
        values = [item.get("id"), *(item.get(field, "") for field in service.LIST_FIELDS),
                  item.get("status", "")]
        writer.writerow([
            "'" + str(value) if str(value or "").startswith(("=", "+", "-", "@")) else value
            for value in values
        ])
    return StreamingResponse(
        iter([output.getvalue()]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{module}.csv"'},
    )


@router.get("/{module}/{entry_id}", response_model=dict)
def get_entry(module: str, entry_id: int) -> dict[str, Any]:
    service = require_service(module)
    entry = service.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"{service.ENTITY} {entry_id} 不存在或已归档")
    return entry


@router.post("/{module}", response_model=ActionResult)
def create_entry(module: str, payload: EntryPayload) -> ActionResult:
    service = require_service(module)
    entry, missing = service.create_entry(payload.values)
    if missing:
        return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message=f"{service.ENTITY}已登记", entry=entry)


@router.post("/{module}/{entry_id}/actions", response_model=ActionResult)
def run_action(module: str, entry_id: int, payload: ActionPayload) -> ActionResult:
    service = require_service(module)
    entry, message = service.run_action(entry_id, payload.action.strip())

    # 检查并返回触发的跨模块数据流结果
    cross_flow_results: list[dict[str, Any]] = []
    hooks = BaseModuleService.get_cross_hooks(module, payload.action.strip())
    if entry is not None and hooks:
        for hook in hooks:
            try:
                result = hook(entry)
                if isinstance(result, dict):
                    cross_flow_results.append(result)
            except Exception:
                pass

    result = ActionResult(ok=entry is not None, message=message, entry=entry)
    if cross_flow_results:
        result.entry = result.entry or {}
        result.entry["_cross_flows"] = cross_flow_results
    return result


# ── 跨模块数据流专用端点 ────────────────────────────────────────

@router.get("/data-flows")
def list_data_flows() -> list[dict[str, Any]]:
    """列出所有已注册的跨模块数据流。"""
    return data_flow_service.list_flows()


@router.post("/data-flows/{flow_id}/execute")
def execute_data_flow(flow_id: str, entry: dict[str, Any]) -> dict[str, Any]:
    """手动执行一条数据流（用于测试和调试）。"""
    result = data_flow_service.execute_flow(flow_id, entry)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("message", "执行失败"))
    return result
