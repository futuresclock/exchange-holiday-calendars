# Exchange holiday calendars / 交易所休市日历

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24710021.svg)](https://doi.org/10.5281/zenodo.24710021)

Weekly, byte-preserving snapshots of Markets Open's free public exchange holiday and daily calendar files / 每周原样保存 Markets Open 免费公开的交易所休市与逐日日历文件。

## English

Source: [Markets Open datasets](https://marketsopen.today/datasets).
Repository: `futuresclock/exchange-holiday-calendars`.
Only the twelve public files listed below are collected; this is a weekly
snapshot, not a live alert service or a complete history of calendar revisions.
Official exchange publications prevail.

### Files

All names in this table are relative to `data/`. Each links to its exact public
source. JSON and CSV are downloaded separately: neither is regenerated from the
other, and their fields need not be identical.

| Files | Initial snapshot, 2026-12-01 UTC |
| --- | --- |
| [china-exchange-holidays-2026.json](https://marketsopen.today/data/china-exchange-holidays-2026.json), [.csv](https://marketsopen.today/data/china-exchange-holidays-2026.csv) | 277 holiday exception rows, 24 market scopes |
| [exchange-holidays-2027.json](https://marketsopen.today/data/exchange-holidays-2027.json), [.csv](https://marketsopen.today/data/exchange-holidays-2027.csv) | 46 rows; JPX, LME, ICE, NYSE |
| [exchange-holidays-2028.json](https://marketsopen.today/data/exchange-holidays-2028.json), [.csv](https://marketsopen.today/data/exchange-holidays-2028.csv) | 11 rows; NYSE |
| [daily-calendars-2026.json](https://marketsopen.today/data/daily-calendars-2026.json), [.csv](https://marketsopen.today/data/daily-calendars-2026.csv) | 1,460 daily rows; SSE, HKEX, NB, SB |
| [daily-calendars-2026.manifest.json](https://marketsopen.today/data/daily-calendars-2026.manifest.json) | Upstream checksums and scope metadata, unchanged |
| [daily-calendar.schema.json](https://marketsopen.today/data/daily-calendar.schema.json) | Upstream daily-calendar schema, unchanged |
| [calendar-fact-changes.json](https://marketsopen.today/data/calendar-fact-changes.json) | Public revision baseline; initially zero changes |
| [calendar-verification-cases.json](https://marketsopen.today/data/calendar-verification-cases.json) | 17 public boundary examples |

These are observations of the initial snapshot, not future coverage guarantees.
The explicit allowlist does not automatically add years or other endpoints.

[`openapi.json`](openapi.json) is an unmodified copy of
[the live contract](https://marketsopen.today/openapi.json), refreshed with the
data. It describes the wider source API; its presence does not mean every API
endpoint is archived here. [`data/manifest.json`](data/manifest.json) is local
snapshot metadata, separate from the upstream daily manifest. For all thirteen
downloads it records `path`, `sha256`, `bytes`, `source_url` and UTC `fetched_at`.
The timestamp records the stored capture. Identical later checks leave it intact
so a new fetch time alone cannot create a commit or release.

### Meaning and free boundary

Source fields, dates, `verified` / `provisional` labels, derivations, nulls and
all source qualifications are preserved byte for byte. Unknown is not closed;
rule-derived is not verified. No missing year or scope is filled from elsewhere.
Keep source links, review dates and `data_version` when citing a result.

MO also has paid data packs and subscriber services. This repository excludes
XLSX/ZIP packs, subscriber keys and billing records, Pro alerts/reminders,
webhook deliveries, private feeds and authenticated account endpoints. The free
public revision baseline is distinct from subscriber alerts. Read-only inspection
of `apps/mo-billing` and `ops/billing` at MO commit `8644117` established that
boundary; the public dataset page separately identifies the free downloads.

The updater uses a fixed HTTPS allowlist without authentication. A recursive
`FORBIDDEN_KEYS` assertion rejects billing/subscriber/credential fields, including
equivalent camelCase spellings, in JSON and CSV headers or embedded JSON cells.
Known Pro alert kinds are rejected too. It fails rather than stripping fields.
Any non-200 response, unexpected redirect or invalid JSON/CSV aborts the update
before outputs are written. Unknown private structures still require review if
the source's public contract changes; a forbidden-field failure calls for review,
not removal of the guard.

### Update and verification

Python 3.10+ and its standard library are sufficient:

```sh
python3 scripts/update.py
python3 -m unittest discover -s tests -v
```

The updater itself never invokes Git. The workflow is scheduled for Mondays at
03:29 UTC (11:29 China time), and supports manual dispatch. Successful changed
snapshots produce one commit, a `vYYYY.MM.DD.<run-number>` tag and a GitHub
Release; unchanged snapshots produce none. A GitHub release failure is visible
in Actions and needs operator recovery; a rerun with unchanged data does not
recreate a missing release automatically. No updater or workflow has been
installed or run on GitHub as part of this local preparation.

### License and citation

Repository compilation and calendar facts: [CC BY 4.0](LICENSE). Attribute
Markets Open and Bruce Wang, retain license/source links, and indicate changes.
Third-party exchange and government documents are linked for provenance; this
license does not relicense those documents.

**DOI: [10.5281/zenodo.24710021](https://doi.org/10.5281/zenodo.24710021)** (concept DOI, always resolves to the latest
version). Each GitHub Release is archived by Zenodo with its own version DOI; the
first release v2026.12.01.initial is [10.5281/zenodo.24710022](https://doi.org/10.5281/zenodo.24710022).

> Wang, Bruce. Exchange holiday calendars / 交易所休市日历. Markets Open.
> Snapshot date/version: [use the selected manifest or release]. CC BY 4.0.
> https://doi.org/10.5281/zenodo.24710021

See [`CITATION.cff`](CITATION.cff) and [`.zenodo.json`](.zenodo.json).

## 中文

数据来自 [Markets Open 公开数据页](https://marketsopen.today/datasets)，
拟用仓库名为 `futuresclock/exchange-holiday-calendars`。
上表列出全部十二个公开文件，保存到 `data/`：2026 年休市表、2027/2028 年
已发布范围的休市表、2026 逐日日历及原站 manifest/schema、公开事实修订和核验案例。
初始快照行数及范围见表；这些数字不承诺未来覆盖范围，不自动补年份或其他数据源。
以交易所官方公告为准。

JSON 与 CSV 分别从原站下载，保留原始字节，不互相生成或补字段。
「按规则推导」「已核验」等标签、空值、来源与限定均不改变；未知不等于休市，
推导不等于已核验。引用时保留来源、核查日期与 `data_version`。
这是每周快照，不提供实时提醒或历史时点查询。

仓库根目录的 `openapi.json` 原样来自原站同名文件，描述原站更广的接口，
不代表仓库收录了全部接口。自建 `data/manifest.json` 与原站逐日 manifest 分开，
记录十三个下载文件的路径、SHA-256、字节数、来源 URL 与 UTC 抓取时间。
输入完全相同时保留上次快照及时间，不因再次抓取而产生空发版。

免费边界已对照 MO 源码 `8644117` 的 `apps/mo-billing`、`ops/billing` 以及
公开文件核查：排除付费 XLSX/ZIP 数据包、订阅者密钥和账务、Pro 提醒/事件、
Webhook 投递、私有订阅与账户接口。公开事实修订不等于付费提醒。
更新脚本只抓固定公开地址，递归禁用字段断言同时检查 JSON 与 CSV；遇到禁用字段、
非 200、重定向或无效 JSON/CSV 会整次失败，在写入前停止，不通过删字段来放行。

本地运行和测试见上方命令，无额外 Python 依赖。Workflow 配置为每周一 UTC 03:29
（北京时间 11:29），仅有变化时提交、打标签并发 GitHub Release；无变化时三者均不做。
若提交后 Release 步骤失败，需检查 Actions 并人工恢复，
无变化重跑不会自动补发。

采用 [CC BY 4.0](LICENSE)，署名 Markets Open 与 Bruce Wang，保留许可和来源，
注明修改；第三方交易所和政府文件不在本许可的重新授权范围内。
DOI：[10.5281/zenodo.24710021](https://doi.org/10.5281/zenodo.24710021)（概念 DOI，始终指向最新版本）。每个 GitHub Release
由 Zenodo 归档并分配版本 DOI；首个版本 v2026.12.01.initial 为 [10.5281/zenodo.24710022](https://doi.org/10.5281/zenodo.24710022)。
