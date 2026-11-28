"""测试节目交接包：民俗节庆按会场导出交接包，展演组织凭回执逐场确认开演。

场景对应业务故事：
主会场同一上午有三场节目，第二场临近交接请求调整方案；调度员持回执先为
已获准的第一、三场确认开演，第二场仍在待审批时不能把预览当开演凭据；
第二场补完审批后重新打开节目包再交接，三个场次逐条留下自己的开演记录。
"""
from __future__ import annotations

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

from app.services import service_for
from app.services.handover import handover_service
from app.store import store


@pytest.fixture(autouse=True)
def clean_handover_state():
    """每个用例从空的交接仓库开始，互不污染。"""
    handover_service.reset()
    yield
    handover_service.reset()


def _make_festival(name: str, publish: bool = True) -> int:
    svc = service_for("festival")
    entry, missing = svc.create_entry({
        "节庆名称": name, "举办地区": "测试地区", "举办时段": "2026-12-20至2026-12-22",
    })
    assert not missing
    festival_id = int(entry["id"])
    if publish:
        svc.run_action(festival_id, "审核记录")
        svc.run_action(festival_id, "公开发布")
    return festival_id


def _make_exhibition(name: str, venue: str, slot: str, approve: bool = True) -> int:
    svc = service_for("exhibition")
    entry, missing = svc.create_entry({
        "展演名称": name, "参展项目": "测试项目", "举办日期": slot, "举办场地": venue,
    })
    assert not missing
    exhibition_id = int(entry["id"])
    if approve:
        svc.run_action(exhibition_id, "审批展演")
    return exhibition_id


class TestHandoverStory:
    """完整业务故事：两场已批准先交接，第二场补审批后再交接。"""

    def test_full_handover_story(self):
        festival_svc = service_for("festival")
        exhibition_svc = service_for("exhibition")
        festival_id = _make_festival("故事民俗文化节")
        venue = "故事主会场"
        adjacent = "故事分会场"

        # 主会场同一上午三场节目；夹在中间的第二场临近交接请求调整方案
        first = _make_exhibition("迎宾鼓舞", venue, "2026-12-20 09:00-09:40")
        second = _make_exhibition("织锦走秀", venue, "2026-12-20 10:00-10:40")
        third = _make_exhibition("傩戏面具舞", venue, "2026-12-20 11:00-11:40")
        # 相邻会场的同名展演，不能借用资格
        same_named = _make_exhibition("迎宾鼓舞", adjacent, "2026-12-20 09:30-10:10")
        exhibition_svc.run_action(second, "调整方案")
        assert store.find("exhibition", second)["status"] == "待审批"

        # 按会场导出节目交接包
        receipt, message, created = festival_svc.export_handover(festival_id, venue)
        assert created and receipt is not None, message
        receipt_no = receipt["receipt_no"]
        assert [item["展演编号"] for item in receipt["items"]] == [first, second, third]

        # 调度员持回执先为已获准的第一场确认开演，第三场同样获准
        record, message, created = exhibition_svc.confirm_start(first, receipt_no)
        assert created and record is not None, message
        assert record["展演编号"] == first and record["时段"] == "2026-12-20 09:00-09:40"
        record3, message, created3 = exhibition_svc.confirm_start(third, receipt_no)
        assert created3 and record3 is not None, message

        # 整段仍在等待审批：不能把节目单预览当作开演凭据
        denied, message, _ = exhibition_svc.confirm_start(second, receipt_no)
        assert denied is None
        assert "预览" in message and "审批" in message

        # 不能从相邻会场的同名展演借用资格
        denied, message, _ = exhibition_svc.confirm_start(same_named, receipt_no)
        assert denied is None
        assert "节目单" in message

        # 节庆重新发同一份交接包，只能找到原交接结果
        again, message, created = festival_svc.export_handover(festival_id, venue)
        assert not created and again is not None
        assert again["receipt_no"] == receipt_no
        assert [item["展演编号"] for item in again["items"]] == [first, second, third]

        # 第二场改期后，已经发出的节目包仍能下载原文件
        store.find("exhibition", second)["举办日期"] = "2026-12-21 10:00-10:40"
        downloaded = festival_svc.download_handover(festival_id, venue)
        assert downloaded is not None
        filename, content = downloaded
        assert filename == receipt["package_file"]
        assert "2026-12-20 10:00-10:40" in content
        assert "2026-12-21" not in content

        # 回执关联到当时已经确认的场次（第一、三场）
        receipt_view = festival_svc.handover_receipt(festival_id, venue)
        assert receipt_view is not None
        assert [c["展演编号"] for c in receipt_view["confirmations"]] == [first, third]

        # 第二场补完审批后，重新打开节目包再交接：仍是原回执
        exhibition_svc.run_action(second, "审批展演")
        reopened, message, created = festival_svc.export_handover(festival_id, venue)
        assert not created and reopened is not None
        assert reopened["receipt_no"] == receipt_no

        # 随后在展演组织逐项确认：第二场留下自己的开演记录
        record2, message, created2 = exhibition_svc.confirm_start(second, receipt_no)
        assert created2 and record2 is not None, message
        assert record2["展演编号"] == second and record2["时段"] == "2026-12-20 10:00-10:40"

        # 第一和第三场不会在第二次交接被重复确认
        dup1, message, created = exhibition_svc.confirm_start(first, receipt_no)
        assert not created and dup1 is not None and dup1["展演编号"] == first
        dup3, message, created = exhibition_svc.confirm_start(third, receipt_no)
        assert not created and dup3 is not None and dup3["展演编号"] == third

        # 三个场次逐条留下自己的开演记录
        final = festival_svc.handover_receipt(festival_id, venue)
        assert final is not None
        confirmations = final["confirmations"]
        assert len(confirmations) == 3
        by_no = {c["展演编号"]: c for c in confirmations}
        assert set(by_no) == {first, second, third}
        assert by_no[first]["时段"] == "2026-12-20 09:00-09:40"
        assert by_no[second]["时段"] == "2026-12-20 10:00-10:40"
        assert by_no[third]["时段"] == "2026-12-20 11:00-11:40"

        # 退出交接页面返回后仍能查原回执
        reread = handover_service.get_receipt_by_no(receipt_no)
        assert reread is not None and reread["receipt_no"] == receipt_no
        assert len(reread["confirmations"]) == 3


class TestHandoverExportRules:
    """导出交接包的门槛与幂等。"""

    def test_export_requires_public_release(self):
        festival_id = _make_festival("未发布节庆", publish=False)
        _make_exhibition("节目甲", "未发布会场", "2026-12-20 09:00-09:40")
        receipt, message, created = handover_service.export_handover(festival_id, "未发布会场")
        assert receipt is None and not created
        assert "公开发布" in message

    def test_export_unknown_festival(self):
        receipt, message, _ = handover_service.export_handover(99999, "任意会场")
        assert receipt is None
        assert "不存在" in message

    def test_export_requires_venue(self):
        festival_id = _make_festival("缺会场节庆")
        receipt, message, _ = handover_service.export_handover(festival_id, "  ")
        assert receipt is None
        assert "会场" in message

    def test_export_venue_without_programs(self):
        festival_id = _make_festival("空会场节庆")
        receipt, message, _ = handover_service.export_handover(festival_id, "没有节目的会场")
        assert receipt is None
        assert "没有可交接" in message

    def test_reexport_keeps_original_snapshot(self):
        festival_id = _make_festival("快照节庆")
        venue = "快照会场"
        first = _make_exhibition("节目一", venue, "2026-12-20 09:00-09:40")
        receipt, _, created = handover_service.export_handover(festival_id, venue)
        assert created and receipt is not None
        # 导出后同会场新增节目，重发交接包仍只能找到原交接结果
        _make_exhibition("节目二", venue, "2026-12-20 10:00-10:40")
        again, _, created = handover_service.export_handover(festival_id, venue)
        assert not created and again is not None
        assert again["receipt_no"] == receipt["receipt_no"]
        assert [item["展演编号"] for item in again["items"]] == [first]
        _, content = handover_service.download_package(festival_id, venue)
        assert "节目一" in content and "节目二" not in content

    def test_same_venue_different_festivals_handover_independently(self):
        venue = "共享会场"
        _make_exhibition("共享节目", venue, "2026-12-20 09:00-09:40")
        festival_a = _make_festival("节庆甲")
        festival_b = _make_festival("节庆乙")
        receipt_a, _, _ = handover_service.export_handover(festival_a, venue)
        receipt_b, _, _ = handover_service.export_handover(festival_b, venue)
        assert receipt_a is not None and receipt_b is not None
        assert receipt_a["receipt_no"] != receipt_b["receipt_no"]


class TestConfirmStartRules:
    """确认开演的核对规则。"""

    def _setup_receipt(self) -> tuple[int, int, str]:
        festival_id = _make_festival("确认规则节庆")
        venue = "确认规则会场"
        exhibition_id = _make_exhibition("规则节目", venue, "2026-12-20 09:00-09:40")
        receipt, _, _ = handover_service.export_handover(festival_id, venue)
        assert receipt is not None
        return festival_id, exhibition_id, receipt["receipt_no"]

    def test_confirm_with_unknown_receipt(self):
        _, exhibition_id, _ = self._setup_receipt()
        record, message, _ = handover_service.confirm_start("JJ000-0000", exhibition_id)
        assert record is None
        assert "不存在" in message

    def test_confirm_unknown_exhibition(self):
        _, _, receipt_no = self._setup_receipt()
        record, message, _ = handover_service.confirm_start(receipt_no, 99999)
        assert record is None
        assert "不存在" in message

    def test_confirm_checks_own_slot(self):
        _, exhibition_id, receipt_no = self._setup_receipt()
        record, message, _ = handover_service.confirm_start(
            receipt_no, exhibition_id, slot="2026-12-20 15:00-15:40")
        assert record is None
        assert "时段" in message
        # 报对节目单上的时段则通过
        record, message, created = handover_service.confirm_start(
            receipt_no, exhibition_id, slot="2026-12-20 09:00-09:40")
        assert created and record is not None, message

    def test_confirm_requires_effective_approval(self):
        festival_id = _make_festival("待审批节庆")
        venue = "待审批会场"
        exhibition_id = _make_exhibition(
            "待审批节目", venue, "2026-12-20 09:00-09:40", approve=False)
        receipt, _, _ = handover_service.export_handover(festival_id, venue)
        assert receipt is not None
        record, message, _ = handover_service.confirm_start(receipt["receipt_no"], exhibition_id)
        assert record is None
        assert "预览" in message

    def test_confirm_is_idempotent(self):
        _, exhibition_id, receipt_no = self._setup_receipt()
        first, _, created = handover_service.confirm_start(receipt_no, exhibition_id)
        assert created and first is not None
        again, _, created = handover_service.confirm_start(receipt_no, exhibition_id)
        assert not created and again is not None
        assert again["id"] == first["id"]
        receipt = handover_service.get_receipt_by_no(receipt_no)
        assert receipt is not None and len(receipt["confirmations"]) == 1


class TestHandoverSeedScenario:
    """种子数据里的武陵山区民俗文化节场景。"""

    def test_seed_festival_and_main_venue_programs(self):
        festival_svc = service_for("festival")
        festival = next(
            row for row in store.rows("festival") if row["节庆名称"] == "武陵山区民俗文化节")
        festival_id = int(festival["id"])
        # 节庆要先公开发布才能导出交接包
        receipt, message, _ = festival_svc.export_handover(festival_id, "武陵主会场")
        assert receipt is None and "公开发布" in message
        festival_svc.run_action(festival_id, "公开发布")
        receipt, message, created = festival_svc.export_handover(festival_id, "武陵主会场")
        assert created and receipt is not None, message
        names = [item["展演名称"] for item in receipt["items"]]
        assert names == ["苗鼓迎宾展演", "西兰卡普织锦秀", "傩戏面具舞展演"]
        # 相邻会场的同名展演不在主会场节目单内
        adjacent = next(
            row for row in store.rows("exhibition") if row["举办场地"] == "武陵分会场")
        assert all(item["展演编号"] != int(adjacent["id"]) for item in receipt["items"])
