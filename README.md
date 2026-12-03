# 会员空间平台 · 招商 AI 写入工具（sai_start_lead_assess / sai_start_visit_minutes）

面向会员空间平台员工助手的两个 **internal_write** 工具，让员工在对话里一句话发起
「招商 AI 线索初判」和「招商 AI 拜访纪要起草」。两个工具都遵循
**提出 → 确认卡 → 用户确认 →（才）调用招商 AI →（复核进度卡）** 的写入闭环：

* 模型只能 `propose`（提出调用），此阶段**绝不**触碰招商 AI 接口；
* 用户点确认卡后，运行时才用该 `call_id` 调 `confirm`，此时才调用招商 AI 接口拿到 `task_id`；
* 拿到任务后显示复核进度卡：「草稿生成后进入你的复核队列，确认后才会写入 CRM」；
* 工具本身**不写回 CRM、不导出报价、不对外发送**。

## 目录

```
app/
  main.py            FastAPI 应用与工具端点
  tools/
    registry.py      工具注册表（区分 read_only / internal_write）
    sai_write_tools.py  两个工具的注册、描述、参数 schema、handler
    schema.py        参数校验（模型 schema 与请求校验同源）
    write_service.py 三条分支：propose / confirm / decline 的核心编排
  clients/
    crm.py           S2-CRM 读取桩（线索、拜访、录音同意，只读）
    sai.py           S5-SAI 招商 AI 接口桩（初判 / 纪要任务）
    consent.py       录音同意登记接口桩（工具层不调用，仅用于审计与对接说明）
    base.py          HTTP 调用薄封装（超时与错误映射）
  iam.py             S2-IAM 身份 / 角色 / 数据范围
  permissions.py     线索 / 拜访的编辑权限判定
  audit.py           计数器（读 sai_upstream_call / sai_consent_registration_call 表）
  models.py          业务表（统一列集）
  seed.py            全虚构种子数据
  config.py          全部来自环境变量
  errors.py          稳定的错误码封套
migrations/          Alembic 迁移
tests/               验收测试 + 六个虚构对话测试
docs/checks/         机读证据
scripts/             证据采集脚本
```

## 依赖与运行

* Python 3.11+
* 生产：PostgreSQL 16（可选 pgvector 扩展）、Redis；开发 / 测试：SQLite
* 依赖见 `requirements.txt`（fastapi / uvicorn / pydantic / sqlalchemy / alembic），
  开发依赖见 `requirements-dev.txt`（pytest / httpx）

```bash
python -m pip install -r requirements-dev.txt
export DATABASE_URL="sqlite:///./dev.db"     # 生产改为 postgresql+psycopg://...
python -m alembic upgrade head               # 建表
python -m app.seed                           # 灌入虚构种子数据
uvicorn app.main:app --port 8000   # 本地起服务（默认监听本机，可用 HOST 环境变量覆盖）
```

测试（含 6 个虚构对话）：

```bash
python -m pytest -q
```

## 工具契约

### sai_start_lead_assess —— 发起线索初判

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `lead_id` | string(UUID, 36) | 要发起初判的线索 ID |

### sai_start_visit_minutes —— 发起拜访纪要起草

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `visit_id` | string(UUID, 36) | 要起草纪要的拜访 ID |
| `source` | `recording` \| `notes` | 素材来源：录音 / 手写要点 |
| `notes_text` | string, 20–5000 字 | `source=notes` 时必填；`source=recording` 时忽略 |

两个工具都是 `kind=internal_write`、`needs_confirmation=true`。注册表层强制
internal_write 必须声明 `needs_confirmation=True`，否则注册直接报错。

## HTTP 端点

```
GET  /healthz
GET  /api/v1/tools
POST /api/v1/tools/sai_start_lead_assess/propose
POST /api/v1/tools/sai_start_lead_assess/confirm
POST /api/v1/tools/sai_start_lead_assess/decline
POST /api/v1/tools/sai_start_visit_minutes/propose
POST /api/v1/tools/sai_start_visit_minutes/confirm
POST /api/v1/tools/sai_start_visit_minutes/decline
GET  /api/v1/audit/counters
```

* `propose` 返回 `status=confirmation_required` 与 `call_id`，**不调用上游**；
* `confirm` 必须携带属于当前用户、未消费、未过期的 `call_id`（默认 TTL 900s），
  才会调用招商 AI 接口，返回 `task_id` 与复核进度卡；
* `decline` 表示用户拒绝确认，不调用上游、不建任务。

### 错误码

| code | HTTP | 场景 |
| --- | --- | --- |
| `unauthenticated` | 401 | 身份头缺失 / 签名不合法 |
| `permission_denied` | 403 | 当前用户对该线索 / 拜访无编辑权限 |
| `invalid_argument` | 422 | 参数不合法（含 notes_text 长度） |
| `not_found` | 404 | 线索 / 拜访不存在 |
| `CONSENT_REQUIRED` | 409 | `source=recording` 但未登记录音同意 |
| `confirmation_conflict` | 409 | call_id 已处理 / 已过期 |
| `upstream_unavailable` | 502 | 招商 AI 接口不可用 |

## 三段式确认闭环（关键设计）

1. `propose`：校验参数、检查编辑权限、`source=recording` 时检查录音同意、
   检查同对象是否已有进行中任务；以上任一不满足即短路返回（不建卡或直接报错）。
   满足则落一行 `sai_tool_call`（`awaiting_confirmation`）并返回确认卡，**上游调用 0 次**。
2. `confirm`：重新校验 call_id 归属（属于本用户）、状态（未消费）、时效（未过期 TTL），
   再复跑权限 / 同意 / 已有任务检查，全部通过后才调用招商 AI 接口，落 `sai_task` 与
   `sai_upstream_call`，返回复核进度卡。
3. `decline`：把该 call 标记为已拒绝，不触碰上游。

幂等：propose 与 confirm 两个阶段都会查同对象的进行中任务；命中则返回原 `task_id`、
`reused_existing_task=true`、不新建、不调上游。

## 对接点（S5-SAI / S2-IAM）

* **S5-SAI 招商 AI**：真实环境把 `SAI_WRITE_USE_STUBS=false` 并配置 `SAI_BASE_URL` 与
  `SAI_API_KEY` 即走 HTTP：
  * `POST {SAI_BASE_URL}/tasks/lead-assessment`（body: `lead_id`）
  * `POST {SAI_BASE_URL}/tasks/visit-minutes`（body: `visit_id`、`source`、`notes_text?`）
  * 两个接口都应返回 `task_id`；缺失则报 `upstream_unavailable`。
* **S2-IAM**：身份来自签名或可信网关注入的 `x-iam-*` 头（用户、角色、组织、站点、
  可管理站点）。角色为 `org_admin` 可编辑本组织全部对象；`sales` / `manager` 需
  `crm_object_editor` 显式授权，且对象站点必须在可见范围内。

### 身份模式：默认 `signed`（fail-closed）

`IAM_MODE` 未设置时，模式**默认是 `signed`**，与 `APP_ENV` 无关。此时每个请求都必须带
`x-iam-timestamp` 与 `x-iam-signature`（对规范身份串做的 HMAC-SHA256，密钥取自
`IAM_SHARED_SECRET`），时间戳超过 300 秒即视为重放，缺签名 / 签名不符 / 密钥不符一律
返回 `401 unauthenticated`，在读任何业务数据之前就拒绝。

`trusted_gateway`（直接信任入站 `x-iam-*` 头，不做签名校验）**不是默认值**，必须同时满足
两个条件才会生效：

1. 显式设置 `IAM_MODE=trusted_gateway`；
2. `APP_ENV` 属于开发环境（`dev` / `development` / `test` / `local`）。

任一条件不满足——包括「显式设了 `trusted_gateway` 但跑在非开发环境」——都会在请求入口
返回 `401 unauthenticated`，`details.required_mode=signed`。这样即使网关剥离请求头的逻辑
被绕过或漏配，客户端也无法自报 `org_admin` 越权。

`IAM_SHARED_SECRET` **只从环境变量读取**，不接受配置文件、命令行参数或代码内常量，
仓库中不含任何密钥值：

```bash
export IAM_MODE=signed                  # 生产默认，可省略（省略即 signed）
export IAM_SHARED_SECRET="<secret>"     # 由密钥管理系统注入，勿写入仓库
```

本地开发要临时走网关注入头时，显式切换到开发模式：

```bash
export APP_ENV=dev
export IAM_MODE=trusted_gateway         # 显式开启，仅开发环境生效
```
* **S2-CRM 录音同意**：工具只读 `crm_recording_consent`。缺同意时返回 `CONSENT_REQUIRED`，
  `consent_registration_called=false`，**绝不替用户登记**。人类侧登记走
  `POST {CRM_BASE_URL}/visits/{visit_id}/recording-consent`，该调用不在工具代码路径内。

## 安全与卫生

* 所有密钥（含 `IAM_SHARED_SECRET`）仅从环境变量读取，仓库不含任何凭据；
* 身份默认 `signed`（fail-closed），`trusted_gateway` 必须显式设置且在开发环境才生效；
* 示例主机一律写 `*.example.internal` 域名，不使用回环地址或裸 IP；
* 种子数据全部虚构，不出现真实公司名或个人信息；
* 统一软删除（`deleted_at`），业务代码不物理删除行；
* 金额字段按「分」存整数（本单无报价字段，仅为平台约定）。

## 数据模型（统一列集）

每张业务表都带 `id(UUID) / org_id / site_id / created_at / created_by / updated_at / deleted_at`：
`crm_lead`、`crm_visit`、`crm_object_editor`、`crm_recording_consent`、`sai_task`、
`sai_tool_call`、`sai_upstream_call`、`sai_consent_registration_call`。