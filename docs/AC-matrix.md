# 验收标准 × 产物 × 证据

| AC | 验收标准（原文） | 实现入口 | 证据 |
| --- | --- | --- | --- |
| AC1 | 用户确认前招商 AI 接口桩调用次数为 0，确认后为 1（有对应的计数器断言测试） | `WriteToolService.propose_lead_assess` / `confirm`，`SaiClient._start_task` 只在 confirm 分支被调用 | `tests/test_ac1_confirmation_gate.py`、`docs/checks/ac1_confirmation_gate.log` |
| AC2 | 未登记录音同意时返回 `CONSENT_REQUIRED`，且没有发出任何同意登记请求（断言） | `WriteToolService._require_recording_consent`（只读，无登记调用） | `tests/test_ac2_consent.py`、`docs/checks/ac2_consent.log` |
| AC3 | 同一线索已有进行中任务时返回原 `task_id`，不重复创建（测试） | `SaiClient.find_in_progress_task` + `_existing_task_outcome` | `tests/test_ac3_idempotent_task.py`、`docs/checks/ac3_idempotent.log` |
| AC4 | 6 个虚构对话测试全部通过，其中拒绝确认、无权限、未登记同意为负面场景 | `tests/test_dialogues.py` | `docs/checks/dialogues_pytest.log`、`docs/checks/dialogues.log` |
