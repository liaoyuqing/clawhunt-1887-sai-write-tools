# 机读证据

所有文件均由命令现跑生成，提交时保持原样。

| 文件 | 生成命令 | 说明 |
| --- | --- | --- |
| `ac-states.log` | `python -m scripts.capture_evidence` | 固定 5 列 `AC编号\|状态项\|期望值\|实测值\|证据文件`，每行期望=实测 |
| `ac1_confirmation_gate.log` | `python -m pytest tests/test_ac1_confirmation_gate.py -v` | AC1：确认前后上游调用次数、拒绝确认 |
| `ac2_consent.log` | `python -m pytest tests/test_ac2_consent.py -v` | AC2：未登记同意返回 CONSENT_REQUIRED 且不代登记 |
| `ac3_idempotent.log` | `python -m pytest tests/test_ac3_idempotent_task.py -v` | AC3：同对象进行中任务复用 |
| `dialogues_pytest.log` | `python -m pytest tests/test_dialogues.py -v` | AC4：六个虚构对话（含 3 个负面场景） |
| `dialogues.log` | `python -m scripts.capture_evidence` | 六个对话逐项结论 |
| `reverse_control.log` | `python -m scripts.capture_evidence` | 反向对照：故意改坏每个守卫，检查必须变红 |
| `pytest.log` | `python -m pytest` | 全量测试 |
| `ruff.log` | `python -m ruff check app tests scripts` | 静态检查 |
| `mypy.log` | `python -m mypy app` | 类型检查 |
| `alembic.log` | `DATABASE_URL=... python -m alembic upgrade head` | 迁移可执行 |
| `compile.log` | `python -m compileall -q app tests scripts` | 语法编译 |
| `pytest_clean_copy.log` / `mypy_clean_copy.log` / `ruff_clean_copy.log` | 在干净拷贝中复跑 | 干净副本复跑结果 |
