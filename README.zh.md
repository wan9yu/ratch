> 中文 · **[English](README.md)**

# ratch

人可以守一份团队约定。Agent 没有那种尴尬：写成 prompt 或政策文件，
下一轮仍可能再犯，而 git 的 author 已经不能标明是哪智能体在推进。
ratch 把约定做成每次提交都能复算的事实 —— agent 结对下的极限编程。

检查规则与政策文件会漂移：没有东西会再去核对规则是否仍生效、仍成立、仍抓得住它声称能抓到的问题。ratch 把一份书面团队约定变成每次提交都由 git 重新验证的闸门。每个闸门都内置反例与干净夹具，一旦不再咬人就会失败而非通过；豁免与规则配置只会越收越紧，除非有经过评审的 waiver 明确放宽，而唯一的记录是 git 历史——不是基线文件。ratch 提供的是约定及其证明，而不是规则广度型 linter：快的 linter 负责覆盖面，ratch 守住规则本身的诚实。

团队约定模型、模板、waiver 评审、上手与对比：[团队约定](https://github.com/wan9yu/ratch/blob/main/docs/team-agreement.md) · [工作协议模板](https://github.com/wan9yu/ratch/blob/main/docs/working-agreements.md) · [评审 waiver](https://github.com/wan9yu/ratch/blob/main/docs/reviewing-waivers.md) · [上手](https://github.com/wan9yu/ratch/blob/main/docs/onboarding.md) · [对比](https://github.com/wan9yu/ratch/blob/main/docs/comparison.md)。

## 安装

```bash
pip install ratch
```

需要 Python 3.12 或更高版本。`pip install ratch` 后，在仓库根放
`ratch_checks.py`（最小样例见 `examples/ratch_checks.py`），再运行
`python -m ratch check`；没有这份文件则什么都不跑。

```bash
python -m ratch check
python -m ratch check --compact
python -m ratch check --staged
python -m ratch check --format json
python -m ratch --version
python -m ratch list
python -m ratch list --format json
python -m ratch describe no-forbidden-literal
python -m ratch describe no-forbidden-literal --format json
python -m ratch diff old.json new.json
python -m ratch diff old.json new.json --format json
```

闸失败则非零退出；空 `patterns=` / `needles=` 为 VACUOUS（退出 2）。
眼睛只打印，不改退出码。`--format json` 输出一份版本化报告；`--only ID`
选择检查；`--staged` 扫 index。`ratch list` 标 enabled / catalog / meta；
`ratch describe ID` 打印 docstring。发现 JSON 为 schema_version 1；
list JSON 在 manifest 加载失败时仍列出 catalog 条目并带 `manifest_error`，
退出 3。`ratch diff old.json new.json` 比较两份报告（新增或计数上升、状态变差、条目消失；眼睛单列；退出 0/1/3），`--format json` 输出 schema_version 1；已移除的 API（`NoPytestSkip`、`collect_exemptions`、`examples/new_code_diff.py`、`_ID_ALIASES`/legacy list tolerance）与严格默认值（configured、check_scopes、fail_stale）见 [CONTRACT.md](CONTRACT.md) 与 [docs/migration-0.3.0.md](docs/migration-0.3.0.md)（升级步骤与显式 opt-out）。

写本地检查可从 `examples/custom_check.py` 起步：必需成员为 id、check(ws)、
plants(ws)、fixture(kit)；可选成员用严格 getattr 默认值；`verdict()` 生成
状态；`exemptions()` 返回 `(kind, value, *extra)` 条目；`ratch.testing` 的
`assert_bites()` 重验 plants 与干净 fixture；实例放进 manifest 的 CHECKS。
Check 契约、Workspace 接口、版本策略、信任边界与空 run 行为写在
`ratch/check.py`；方向见 `docs/roadmap.md`。公开的消费者契约见 `CONTRACT.md`，JSON Schema 文件为 `schema/report-v1.json` 与 `schema/diff-v1.json`；外部工具只解析 JSON，converter 留在核心之外。

pytest 里跑同一份 manifest：把 `--ratch` 加进 `addopts`；插件从 pytest
rootdir 向上找到仓库根再解析 `ratch_checks.py`。`--ratch` 没有 manifest
是用法错误；没有启用任何检查时会在 stderr 打一行。什么都没检查到的检查是
VACUOUS（退出 2）；NOT_APPLICABLE（退出 0）表示该检查在本仓库没有适用面。

## 插件

**采用方** — 公开使用 ratch gates 或 JSON 报告的项目列在
[docs/adopters.md](docs/adopters.md)，含规则与 badge/CI 片段。维护者项目与工具：
argus-redact、tremor，以及独立报告转换器
[ratch-sarif](https://github.com/wan9yu/ratch-sarif)（PyPI v0.1.0：SARIF 2.1.0 + GitHub 注解）；外部采用方：暂无。运行 gate 的项目可使用链接到规则文件的
[gated by ratch badge](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/wan9yu/ratch/main/docs/badge/gated.json)；
注册表计数驱动 [adopters badge](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/wan9yu/ratch/main/docs/badge/adopters.json)。
徽章属于使用方自行声明，不代表背书或认证，也不声称 “gates proven”。

**出处** — 提交身份不再是某个人：

- `no-forbidden-literal` — 你传入的字面量；扫内容、文件名与提交身份；`commit="history"` 增加历史提交（`rng=` 限定 rng..HEAD，省略则扫全部提交；index 视图跳过；浅克隆 FAIL）；空 `patterns=` 为 VACUOUS；`exclude_paths=` 跳过内容和文件名
- `no-first-person` — 记录散文去掉第一人称；`paths=` / `exclude_paths=`；`strip_code=` 在 .md 中挖掉围栏与任意长度反引号行内代码；`docstrings=True` 只扫 Python docstring（默认路径变为 `*.md` + `*.py`）；CJK 自称按子串匹配
- `no-ai-signatures` — 历史里的归属形态；`allow=` 按命中行放行；`identity_allow=` 对 author/committer 身份行做 fullmatch（仅 name 条目算 stale；正文命中仍需 `allow=`）；`fail_stale=`（默认 True；`fail_stale=False` opt-out；无 allow 时无效果）要求每个正则确实压住命中；`rng=` 为完整 40 位 SHA 锚点，空范围返回 NOT_APPLICABLE（measured 记录 0 commits）并跳过 fail_stale，浅克隆/坏锚点 FAIL/ERROR；正则暴露给 exemption-growth

**树里会留下的残渣：**

- `no-conflict-markers` — 没结束的合并标记
- `no-vacuous-assert` — 占位的 `assert True` / `assert False`；`paths=` / `exclude_paths=`
- `no-skipped-tests` — 不变量测试里的 skip 会把闸变成静默通过；pytest（skip/marks/importorskip、别名）与 unittest（@skip/@skipIf/@skipUnless、self.skipTest、SkipTest）由 `frameworks=` 选择；`paths=` / `exclude_paths=`；可选 `allow=(("importorskip", "mcp"), ("skipif_reason", r"POSIX|win32"))` 只放行字面量 module/reason，stale allow FAIL，并通过 skip_allow_importorskip/skip_allow_skipif_reason 接入 exemption-growth 棘轮
- `no-hash-named-test` — 文件名带一段随后没人认得的十六进制；`paths=` / `exclude_paths=`
- `todo-has-issue-ref` — 没有 issue 引用的欠债标记；连字符遮蔽数字不算标记；`paths=` / `exclude_paths=`
- `bdd-test-conventions` — 测试名读成一句话；正文恰好两个空行，分成 given / when / then 三段；扫 `Test*` 类方法，跳过 fixture、xunit 生命周期 hook 与 `conftest.py`；`prefix=` / `blank_blocks=` / `forbid_comment_labels=` / `require_when=` / `paths=` / `exclude_paths=`；`grouped_over=` 阈值模式（需 `blank_blocks=0`）
- `no-circular-import` — 只有一种 import 顺序能装上的包
- `no-reassurance-words` — 让读者停止核对的安抚腔
- `loc-cap` — Python 模块超过 1000 行；`budgets=` 为指定文件设上限，stale 或 missing 都 FAIL，预算条目由 exemption-growth 棘轮约束（新增/上调需 waiver）；超限 finding 使用稳定 anchor `over-cap`，count 为行数
- `no-external-font-cdn` — 已交付 HTML/CSS/JS 去拉远程字体；没有网页文件则为不适用

**约定也必须套在约定上：**

- `plugin-registry` — 每个 catalog 插件与 manifest 本地 check 都必须有植物、夹具、四段标题且证明会咬；`configured=True`（默认；`configured=False` opt-out）额外证明配置后的内置 manifest 实例（`self_test="sample"` / `sample_limited(check, reason)` 在 PASS 结果上输出 diagnostic 提示而非 finding）（meta）
- `manifest-purity` — `ratch_checks.py` 可导入且可重复
- `no-internal-refs` — 你传入的针；空 `needles=` 为 VACUOUS；`paths=` / `exclude_paths=`
- `doc-counts-match-ssot` — README 的 `catalog_n` 等于 `discover()`（meta）
- `value-parity` — 单个 source 正则捕获钉住多个目标文件的捕获；不一致或目标缺失 FAIL，source 损坏为 ERROR；`multiline=True` 用 `re.MULTILINE` 整文件匹配目标（anchor 含 pattern，line 取自捕获位置）；可选目标选择器 `(path, regex, {"first": True})` 只比较首个匹配（anchor 追加 `:first`，默认比较全部）
- `exemption-liveness` — 路径 glob 排除（exclude_paths / allow_paths / attr_allow_paths）必须匹配某个 tracked 路径；allow_regex、identity_allow_regex 与 budget 条目跳过且不计入；带 `until(...)` 日期的条目会过期（过期 FAIL、格式错 ERROR、measured 报告最近到期日）；`check_scopes=True`（默认；`check_scopes=False` opt-out）还会通过 `scopes()` 校验声明的 `paths=`/`files=` 选择器（paths 按 glob，files 按精确路径）；零条目为 NOT_APPLICABLE（meta）
- `exemption-growth` — 路径排除、allow/identity 正则与预算只在有 waiver trailer 时增长；预算按方向比较（新增或上调 cap FAIL，下调/移除通过）；默认 anchor HEAD，shallow/缺失/非祖先锚点 ERROR，anchor=None VACUOUS；当锚点 manifest 记录了旧 anchor 时，重钉需要 `Ratch-Reanchor: <old> -> <new>` commit trailer（缺失 FAIL、格式错 ERROR；首次采用不需要；无 writer/自动续期）（meta）
- `docs-equal-fresh-render` — 生成区等于现场渲染（meta）
- `tests-repo-root-ssot` — 测试共用一个 ROOT，不自己 walk 到仓库根的 `__file__` 链（深度感知 AST；嵌套 fixture 相对路径放行）；`paths=` / `exclude_paths=`；`ssot=` 是唯一豁免
- `injected-clock` — 接缝之外的 `time` / `asyncio` / `datetime` 读取，调用与裸引用都算；`strftime` 和无参转换按参数个数判定，字面零 sleep 是让出执行而非读取；`extra_time_attrs=` / `extra_dt_attrs=`；
  `clock_path` / `clock_paths=` 按完整路径或目录后缀豁免；无接缝默认为 NOT_APPLICABLE，设 `require_armed=` 为 VACUOUS，设 `budgets=` 为 FAIL；`budgets=` 钉住读取数并由 exemption-growth 棘轮约束
- `confined-import` — 列出的 import 只许在 `allow_paths=`；`attr_allow_paths=` 豁免 attr 扫描（默认继承 allow_paths；传 `()` 保持生效）；`paths=` 选择文件，`match="call"` 解析规范点号名（别名/from-import/builtins.open；按出现位置、带行号）且 `match="reference"` 捕获规范名的任意读取；空 `names=`/`attrs=` 为 VACUOUS
- `doc-cli-examples-valid` — 文档里 shell 围栏与行内反引号中的 ratch 命令能被 argparse 解析；按提取命令计数，零命令为 VACUOUS；`inline=` 开关行内抓取；自定义 `parser=` 的 fixture 会推导合法命令（`check`/`--help`/`-h`）或记录 diagnostic sample 限制；用法纲要放 `text` 或裸围栏（不解析）
- `no-autoclose-keywords-in-commits` — 提交说明不会误关 issue；`rng=` 锚定扫描；浅克隆 FAIL（需 `fetch-depth: 0`）


规则完整性、回放与 proof：每个 shipped check 显式 `config()` 声明做集合归一化与方向判定；exemption 归 `exemption-growth` 单独 ratchet（一次 exemption 变更只需一个 waiver）。GateIntegrity finding 会打印可直接复制的单行 JSON `Ratch-Gate-Change:` trailer；多项变更需要多行 trailer。`--rules-from $BASE` 以 base 规则回放当前树（仅 base；归档快照使用归档树的 manifest 与 helper）；阻断 CI 使用 `--rules-from $BASE --only gate-integrity --only exemption-growth --require-checks`，首次采用需两套 PR（先提交迁移兼容的 manifest 含这些检查，再加阻断步骤）。`proof.config` 表示 configured self-test 在本次运行通过；`proof.sample` 表示 configured bite 未运行；null/缺失表示未 attest。本地 check 应实现 `config()`，否则会出现在 opaque diagnostic。`rules_digest` 与 diff 的 `rules_changed`/`proof_changes` 是 schema v1 additive 元数据。完整 `--rules-from` 回放是 advisory（用 base 规则看当前树；新增合法豁免/测试可能被旧规则 FAIL，而阻断 `gate-integrity`/`exemption-growth` 配方通过）；回放时 `plugin-registry` 为 NOT_APPLICABLE，entry `proof` 缺失。同级 exemption 转移输出可读的 `exemption transferred: <from> -> <to> (<kind> <value>)`，接受最小 `{kind,value}` waiver。已移除 `_ID_ALIASES` 与 legacy list tolerance：旧 id waiver 在重新 re-anchor/重写前会以 unwaived growth FAIL。
**配方**

pre-commit hook：`.pre-commit-hooks.yaml` 提供 `ratch`
（`python -m ratch check --staged --require-checks`；Python >=3.12；index 视图
跳过已提交历史，CI 仍需 `fetch-depth: 0`；hook 可被 `--no-verify` 跳过，
required CI check 仍是权威；manifest 是可执行代码）。远程片段：

```yaml
repos:
  - repo: https://github.com/wan9yu/ratch
    rev: v0.4.0
    hooks:
      - id: ratch
```

隔离环境缺少项目依赖时可用 local/system hook：

```yaml
repos:
  - repo: local
    hooks:
      - id: ratch
        name: ratch
        entry: python -m ratch check --staged --require-checks
        language: system
        pass_filenames: false
        always_run: true
```
commit-msg hook（`ratch-commit-msg`，`stages: [commit-msg]`，`pass_filenames: true`）：用 `--message-file` 传入待提交消息；pending waiver 与 `anchor..HEAD` trailers 合并（amend 重复去重；CI 仍是权威）。脚本：`hooks/commit-msg`。



- 两实例模式：用两个 `NoFirstPerson` 实例覆盖不同 token 集合或路径（一个 `strip_code=True`，一个 `exclude_paths=`）；重复 id 显示为 `#1` 和 `#2`。
- 用法纲要围栏：shell 围栏（`bash` / `sh` / `shell` / `console`）是可执行示例；用法纲要放 `text` 或裸围栏，不解析（没有 `skip_synopsis` 开关）。
- 混合 squash 提交：`allow=` 按行生效；用精确正则逐行放行每个非 AI 身份行（例如 dependabot 拖车与人类 co-author 拖车）；仍有未放行行的混合提交会 FAIL。
- 自带本地检查：见 `examples/custom_check.py`，manifest 本地类带四段标题、plants、fixture 与可选 `exemptions()` 钩子；`kind` 与 `min_surface` 用 getattr 默认值。
- 已收集但未执行的测试可达性属于消费 ratch 输出的独立工具（需要 CI 工件与测试执行）。

- Waiver：`Ratch-Exemption-Growth: <check_id> <kind> <value>`；regex 类取该行剩余部分（允许空格，不加引号）；budget 用 `path=cap`，只豁免到该上限。
- 有期限的豁免：用 `until(value, "YYYY-MM-DD")` 包住路径 glob 或预算 cap；只有启用 `exemption-liveness` 才执行，且不计入 growth 键。
- 增量启用 docstring 检查：先用 `NoFirstPerson(docstrings=True, exclude_paths=(...))` 排除存量，保存 JSON 基线报告，再用 `ratch diff old.json new.json` 只拦截新增 finding，同时逐步收缩排除列表。
- 缩小 skip 检查范围：`NoSkippedTests(paths=("tests/test_*.py",))` 保留不变量测试，排除 `tests/audit_*.py`；优先用 `allow=(("importorskip", "mcp"), ("skipif_reason", r"POSIX|win32"))` 而不是整文件排除；新增 allow 需要 `Ratch-Exemption-Growth: no-skipped-tests skip_allow_importorskip mcp` 之类 waiver。
- 首次采用 budgets：第 1 个提交加入 manifest 和 budgets（不启用 ExemptionGrowth），第 2 个提交加入 `ExemptionGrowth(anchor="<commit1-sha>")`，delta 为零，无需 waiver/reanchor；不提供自动 budget baseline 代码。
- 报告消费者：`ratch-sarif`（独立 PyPI 包）把 JSON 报告转成 SARIF 2.1.0 或 GitHub workflow-command 注解；单 job CI 可保存 `ratch check --format json` 退出码、转换/注解、在允许时上传 SARIF、最后按保存的退出码失败。
- 稳定标签：`labelled(check, "name")` 设置全局唯一的报告标签；显式空/重复/冲突标签会使 manifest 加载失败（退出 3）。
- CI 里的报告 diff：把上一份 JSON 报告存成 artifact，再跑 `ratch diff old.json new.json`；退出 1 表示新增/计数上升、非眼睛状态变差或非眼睛条目消失。LocCap/InjectedClock 使用稳定 anchor（`over-cap`、`over-budget`）加 count，缩小后的报告会显示为 resolved 而不是 new。

**眼睛** — 证据，从不让一次运行失败：

- `catalog-size` — `enabled_n` 对 `catalog_n`（轮子入口数，不是欠债）
- `commit-heatmap` — 仍跟踪的文件 × 时间；`--compact` 压成一行

不闸品味、命名、抽象、散文和测试是否有意义。本仓用根上 `ratch_checks.py`
自托管。完整英文正文见 [README.md](README.md)。目录现算，不在此手抄数量。

## License

[Apache License 2.0](LICENSE).
