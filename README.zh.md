> 中文 · **[English](README.md)**

# ratch

人可以守一份团队约定。Agent 没有那种尴尬：写成 prompt 或政策文件，
下一轮仍可能再犯，而 git 的 author 已经不能标明是哪智能体在推进。
ratch 把约定做成每次提交都能复算的事实 —— agent 结对下的极限编程。

## 安装

```bash
pip install ratch
```

需要 Python 3.12 或更高版本。

仓库根放 `ratch_checks.py`（最小样例见 `examples/ratch_checks.py`）。没有这份文件则什么都不跑。然后：

```bash
python -m ratch check
python -m ratch check --compact
python -m ratch check --format json
python -m ratch --version
python -m ratch list
python -m ratch list --format json
python -m ratch describe no-forbidden-literal
python -m ratch describe no-forbidden-literal --format json
```

闸失败则非零退出；空 `patterns=` / `needles=` 为 VACUOUS（退出 2），逼你配针。眼睛只打印，不改退出码。`ratch check --format json` 输出一份版本化 JSON 报告；`--only ID` 只跑指定检查；`ratch --version` 打印已安装版本。`ratch list` 标 enabled / catalog / meta。`ratch list --format json` 与 `ratch describe ID --format json` 输出 schema_version 1 的发现文档；list JSON 在 manifest 加载失败时仍列出 catalog 条目并带 `manifest_error`，退出 3。`examples/new_code_diff.py` 按 finding 身份 `(label, rule_id, path, anchor)` 比较两份 JSON 报告，忽略仅展示的 line/count/message。写本地检查可从 `examples/custom_check.py` 起步：必需成员为 id、check(ws)、plants(ws)、fixture(kit)；kind、min_surface、tolerates_unparseable 用严格 getattr 默认值；`verdict()` 生成状态；`exemptions()` 返回 `(kind, glob, *reserved)` 条目；`ratch.testing` 的 `assert_bites()` 重验 plants 与干净 fixture；实例放进 manifest 的 CHECKS 列表。Check 契约、Workspace 接口、SemVer 策略、信任边界与空 run 行为写在 `ratch/check.py`；方向见 `docs/roadmap.md`，0.2.0 计划见 `docs/0.2.0-plan.md`。

pytest 里跑同一份 manifest：把 `--ratch` 加进 `addopts`；插件从 pytest
rootdir 向上找到仓库根再解析 `ratch_checks.py`。`--ratch` 没有 manifest
是用法错误；没有启用任何检查时会在 stderr 打一行。什么都没检查到的检查是
VACUOUS（退出 2）；NOT_APPLICABLE（退出 0）表示该检查在本仓库没有适用面，
例如没有网页文件的仓库里的 `no-external-font-cdn`。

## 插件

**出处** — 提交身份不再是某个人：

- `no-forbidden-literal` — 你传入的字面量；worktree/HEAD 视图下扫 HEAD commit 的 author/committer/subject/body（默认 `commit="HEAD"`；`commit="history"` 扫 rng..HEAD，anchor 形如 `<sha>:<field>:<value>`，index 视图跳过，浅克隆 FAIL，`rng=` 只能配 history；`commit=None` 关闭所有 commit 向量）；空 `patterns=` 为 VACUOUS；`exclude_paths=` 跳过内容和文件名
- `no-first-person` — 记录散文去掉第一人称；`paths=` / `exclude_paths=`；`strip_code=` 在 .md 中挖掉围栏与任意长度反引号行内代码；`docstrings=True` 只扫 Python docstring（默认路径变为 `*.md` + `*.py`）；CJK 自称按子串匹配
- `no-ai-signatures` — 归属拖车；`sources=` 可加 tags/files；`rng=` 把扫描锚定到某个 commit SHA；`allow=` 按命中行放行；`identity_allow=` 对 author/committer 的 name/email 身份行做 fullmatch（仅 name 条目不会压住 email 命中且算 stale；消息正文命中仍需 `allow=`）；`fail_stale=` 要求每个 allow/identity_allow 正则至少压住一条命中行；浅克隆 FAIL（需 `fetch-depth: 0`）；`allow=`/`identity_allow=` 作为 allow_regex/identity_allow_regex 暴露给 exemption-growth

**树里会留下的残渣：**

- `no-conflict-markers` — 没结束的合并标记
- `no-vacuous-assert` — 占位的 `assert True` / `assert False`；`paths=` / `exclude_paths=`
- `no-skipped-tests` — 不变量测试里的 skip 会把闸变成静默通过；pytest（skip/marks/importorskip、别名）与 unittest（@skip/@skipIf/@skipUnless、self.skipTest、SkipTest）由 `frameworks=` 选择；`paths=` / `exclude_paths=`
- `no-hash-named-test` — 文件名带一段随后没人认得的十六进制；`paths=` / `exclude_paths=`
- `todo-has-issue-ref` — 没有 issue 引用的欠债标记；连字符遮蔽数字不算标记；`paths=` / `exclude_paths=`
- `bdd-test-conventions` — 测试名读成一句话；正文恰好两个空行，分成 given / when / then 三段；扫 `Test*` 类方法，跳过 fixture、xunit 生命周期 hook 与 `conftest.py`；`prefix=` / `blank_blocks=` / `forbid_comment_labels=` / `require_when=` / `paths=` / `exclude_paths=`；`grouped_over=` 阈值模式（需 `blank_blocks=0`）
- `no-circular-import` — 只有一种 import 顺序能装上的包
- `no-reassurance-words` — 让读者停止核对的安抚腔
- `loc-cap` — Python 模块超过 1000 行；`budgets=` 为指定文件设上限，stale 或 missing 都 FAIL，预算条目由 exemption-growth 棘轮约束（新增/上调需 waiver）
- `no-external-font-cdn` — 已交付 HTML/CSS/JS 去拉远程字体；没有网页文件则为不适用

**约定也必须套在约定上：**

- `plugin-registry` — 每个 catalog 插件与 manifest 本地 check 都必须有植物、夹具、四段标题且证明会咬（meta）
- `manifest-purity` — `ratch_checks.py` 可导入且可重复
- `no-internal-refs` — 你传入的针；空 `needles=` 为 VACUOUS；`paths=` / `exclude_paths=`
- `doc-counts-match-ssot` — README 的 `catalog_n` 等于 `discover()`（meta）
- `value-parity` — 单个 source 正则捕获钉住多个目标文件的捕获；不一致或目标缺失 FAIL，source 损坏为 ERROR；`multiline=True` 用 `re.MULTILINE` 整文件匹配目标（anchor 含 pattern，line 取自捕获位置）
- `exemption-liveness` — 路径 glob 排除（exclude_paths / allow_paths / attr_allow_paths）必须匹配某个 tracked 路径；allow_regex、identity_allow_regex 与 budget 条目跳过且不计入；零路径条目为 NOT_APPLICABLE（meta）
- `exemption-growth` — 当前 manifest 豁免与锚点 commit 对比；路径/regex（allow_regex 与 identity_allow_regex，`track_allow_regex=True` 为默认）按多重集棘轮；`budget` 条目按方向比较（新增或上调 cap FAIL，下调/移除通过；同一路径冲突 cap ERROR）；未豁免增长 FAIL；commit trailer `Ratch-Exemption-Growth: <check_id> <kind> <value>` 逐条豁免（regex 类取该行剩余部分作 pattern，允许空格，不加引号）；默认 anchor HEAD，shallow/缺失/非祖先锚点 ERROR，anchor=None VACUOUS（meta）
- `docs-equal-fresh-render` — 生成区等于现场渲染（meta）
- `tests-repo-root-ssot` — 测试共用一个 ROOT，不自己 walk 到仓库根的 `__file__` 链（深度感知 AST；嵌套 fixture 相对路径放行）；`paths=` / `exclude_paths=`；`ssot=` 是唯一豁免
- `injected-clock` — 接缝之外的 `time` / `asyncio` / `datetime` 读取，调用与裸引用都算；`strftime` 和无参转换按参数个数判定，字面零 sleep 是让出执行而非读取；`extra_time_attrs=` / `extra_dt_attrs=`；
  `clock_path` / `clock_paths=` 按完整路径或目录后缀豁免，`clock_paths=` 只要有文件即启用，无需 Clock 类型，`require_armed=` 让缺失的接缝变成 VACUOUS（默认未武装为 NOT_APPLICABLE 且 examined_n=0），`budgets=` 钉住单个文件的 clock 读取数并由 exemption-growth 棘轮约束（配了 budgets 但无接缝则 FAIL）；未武装时显示 `unarmed: no Clock seam`
- `confined-import` — 列出的 import 只许在 `allow_paths=`；`attr_allow_paths=` 豁免 attr 扫描（默认继承 allow_paths；传 `()` 保持生效）；`paths=` 选择文件，`match="call"` 解析规范点号名（别名/from-import/builtins.open；按出现位置、带行号）且 `match="reference"` 捕获规范名的任意读取；空 `names=`/`attrs=` 为 VACUOUS
- `doc-cli-examples-valid` — 文档里 shell 围栏与行内反引号中的 ratch 命令能被 argparse 解析；按提取命令计数，零命令为 VACUOUS；`inline=` 开关行内抓取；用法纲要放 `text` 或裸围栏（不解析）
- `no-autoclose-keywords-in-commits` — 提交说明不会误关 issue；`rng=` 锚定扫描；浅克隆 FAIL（需 `fetch-depth: 0`）

**配方**

- 两实例模式：用两个 `NoFirstPerson` 实例覆盖不同 token 集合或路径（一个 `strip_code=True`，一个 `exclude_paths=`）；重复 id 显示为 `#1` 和 `#2`。
- 用法纲要围栏：shell 围栏（`bash` / `sh` / `shell` / `console`）是可执行示例；用法纲要放 `text` 或裸围栏，不解析（没有 `skip_synopsis` 开关）。
- 混合 squash 提交：`allow=` 按行生效；用精确正则逐行放行每个非 AI 身份行（例如 dependabot 拖车与人类 co-author 拖车）；仍有未放行行的混合提交会 FAIL。
- 自带本地检查：见 `examples/custom_check.py`，manifest 本地类带四段标题、plants、fixture 与可选 `exemptions()` 钩子（0.2.0 前为实验性）；`kind` 与 `min_surface` 通过 getattr 读取。
- 已收集但未执行的测试可达性（把 pytest id 与 CI JUnit 工件对照）不属于核心检查：它需要 CI 工件并运行消费方测试，应由独立工具消费 ratch 输出完成。

**眼睛** — 证据，从不让一次运行失败：

- `catalog-size` — `enabled_n` 对 `catalog_n`（轮子入口数，不是欠债）
- `commit-heatmap` — 仍跟踪的文件 × 时间；`--compact` 压成一行

不闸品味、命名、散文和测试是否有意义。本仓用根上 `ratch_checks.py`
自托管。完整英文正文见 [README.md](README.md)。目录现算，不在此手抄数量。

## License

[Apache License 2.0](LICENSE).
