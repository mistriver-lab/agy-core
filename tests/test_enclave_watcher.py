"""
Tests for Enclave Event-Driven Bus & Watcher (飞地总线事件驱动与监听守护测试)
严格遵循 TDD 先红后绿原则，测试飞地消息拉取、消费归档与监听守护器。
"""
import os
import json
import time
import pytest
import tempfile
import shutil
from pathlib import Path
from agy_builder.enclave_watcher import EnclaveWatcher, EnclaveArtifact
import agy


class TestEnclaveWatcherAndBus:
    @pytest.fixture
    def custom_bus_dir(self):
        tmp_dir = tempfile.mkdtemp(prefix="test_bus_")
        bus_path = Path(tmp_dir)
        yield bus_path
        if bus_path.exists():
            shutil.rmtree(bus_path, ignore_errors=True)

    def test_bus_fetch_and_filter(self, custom_bus_dir):
        # 绑定独立 bus 目录进行测试
        test_bus = agy._EnclaveBusAPI(bus_dir=custom_bus_dir)

        # 写入 3 个不同 intent 和 caller 的工件
        f1 = test_bus.emit(intent="novel.outline", payload={"title": "逆天狂神"}, caller="novel_writer")
        f2 = test_bus.emit(intent="grid.audit", payload={"danger_level": "RED"}, caller="grid_checker")
        f3 = test_bus.emit(intent="novel.review", payload={"score": 92}, caller="claude_refiner")

        assert f1.exists()
        assert f2.exists()
        assert f3.exists()

        # 测试 fetch 全量
        all_artifacts = test_bus.fetch()
        assert len(all_artifacts) == 3

        # 测试 按 intent 过滤
        novel_artifacts = test_bus.fetch(intent="novel.outline")
        assert len(novel_artifacts) == 1
        assert novel_artifacts[0]["payload"]["title"] == "逆天狂神"

        # 测试 按 caller 过滤
        grid_artifacts = test_bus.fetch(caller="grid_checker")
        assert len(grid_artifacts) == 1
        assert grid_artifacts[0]["payload"]["danger_level"] == "RED"

    def test_bus_consume_and_archive(self, custom_bus_dir):
        test_bus = agy._EnclaveBusAPI(bus_dir=custom_bus_dir)

        test_bus.emit(intent="os.feedback", payload={"issue": "Need more GPU"}, caller="app_writer")
        test_bus.emit(intent="os.feedback", payload={"issue": "BOM detected"}, caller="app_reader")

        consumed_records = []

        def handle_feedback(artifact):
            consumed_records.append(artifact["payload"]["issue"])
            return True

        # 执行消费
        count = test_bus.consume(intent="os.feedback", handler=handle_feedback, archive=True)
        assert count == 2
        assert len(consumed_records) == 2
        assert "Need more GPU" in consumed_records
        assert "BOM detected" in consumed_records

        # 消费后归档，未消费文件应为 0
        remaining = test_bus.fetch(intent="os.feedback", unconsumed_only=True)
        assert len(remaining) == 0

        # 检查归档目录中是否存在文件
        archive_dir = custom_bus_dir / "archive"
        assert archive_dir.exists()
        archived_files = list(archive_dir.glob("*.json"))
        assert len(archived_files) == 2

    def test_enclave_watcher_dispatch(self, custom_bus_dir):
        watcher = EnclaveWatcher(bus_dir=custom_bus_dir)

        dispatched = []

        def on_event(event: EnclaveArtifact):
            dispatched.append(event.intent)

        watcher.register_handler("data.sync", on_event)

        test_bus = agy._EnclaveBusAPI(bus_dir=custom_bus_dir)
        test_bus.emit(intent="data.sync", payload={"version": "1.0"}, caller="app_sync")

        # 运行单次轮询处理
        handled_count = watcher.poll_once()
        assert handled_count == 1
        assert len(dispatched) == 1
        assert dispatched[0] == "data.sync"

        # 再次轮询应该为 0
        assert watcher.poll_once() == 0
