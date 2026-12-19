# 贡献 SoulACP

[English](CONTRIBUTING.md)

感谢您有兴趣为 SoulACP 做出贡献！

> ⚠️ **当前阶段的贡献政策**
>
> 我们欢迎通过 **GitHub Issues 进行讨论**。
> 安全漏洞请按 [SECURITY.md](SECURITY.md) 私下报告。
>
> **当前不接受外部 Pull Request。** 如果您有任何建议 — bug 报告、功能想法、新适配器建议或改进 — 请通过 Issue 描述。如果我们认为有价值，由维护者实现并在 commit/release notes 中署名感谢您。
>
> 此政策未来会重新审视。

> **阶段状态（v0.2.x）**
>
> SoulACP 处于早期开发阶段。下方流程描述的是**目标**开发模型。初期决策由 AIXP Labs 核心维护者做出；社区讨论窗口将随贡献者基数增长而扩大。

## 如何贡献

### 报告 Issue

- 使用 [GitHub Issues](https://github.com/AIXP-Labs/SoulACP/issues) 报告 bug、提议功能或建议新适配器
- 如有添加标签的权限，新 CLI 适配器请求请使用 `new-adapter` 标签
- bug 报告请附复现步骤和 SoulACP 版本（`python -c "import soulacp; print(soulacp.__version__)"`）
- 提供清晰的描述和示例

复现须使用合成 prompt 和数据。不得附上凭据、`.env`、认证文件、session 缓存、
原始 provider 回复、认证 header 或私人路径。模块导入位置可在本机核对，分享前
必须脱敏身份路径。安全敏感问题按 [SECURITY.md](SECURITY.md) 私下报告，
不要放入公开 issue。

### 讨论驱动开发

1. 通过 issue 提出讨论
2. 维护者评估价值、可行性和公理 0 合规性
3. 讨论达成共识后，由维护者实现变更
4. 贡献者在 commit / release notes 中获得署名

### 提议新 CLI 适配器

提议新适配器时，请在 issue 中包含：

- **名称** + GitHub / 官网链接
- **ACP 启动命令**（如 `acp` 子命令、`--acp` 标志或特殊模式）
- **认证**要求（API key、OAuth 等）
- **为什么**应该加入（使用场景、需求）

维护者将评估并实现（如批准）。

## 贡献原则

### 质量标准

- 所有新代码必须包含测试（单元 + 集成测试，在可行时）
- 单元测试：`python -m pytest tests/ -W error -m "not integration" -q`
- 最低支持开发工具链：在新环境运行 [README](README_CN.md#测试) 中的 `lowest-direct` 命令
- 仓库 hook：使用下方独立 Python >=3.11 环境，校验全部文件，不省略任何 hook
- 语句和分支的综合覆盖率须达到 75%
- 代码风格：`python -m ruff check src/soulacp/ tests/ examples/ tools/` 和 `python -m ruff format --check src/soulacp/ tests/ examples/ tools/`
- 必须含类型注解（`py.typed` 包）；使用 `python -m pyright` 与
  `PYTHONPATH=src python -m pyright --verifytypes soulacp --ignoreexternal` 在 Bash 中验证。
  PowerShell 中先设置 `$env:PYTHONPATH = 'src'`，再运行
  `python -m pyright --verifytypes soulacp --ignoreexternal`。恢复原值的写法见 README 测试小节。
- 安全扫描：`python -m bandit -q -r src/soulacp`
- 分发构建及冷安装检查：遵循下方发布身份清单
- 0.2.x patch 保持已记录 API 和行为兼容；任何破坏性变更提案须遵循 [GOVERNANCE.md](GOVERNANCE.md) 的版本与迁移审查
- 不引入必需的 runtime 依赖；OpenTelemetry API 保持可选
- 开发环境包含 OpenTelemetry SDK，用于在内存中实际导出异常事件并验证隐私保护。运行时无需安装该 SDK。

源码 CI 测试矩阵覆盖 Windows 和 Ubuntu 上启用 GIL 的标准 CPython 3.10 至 3.15。
保留全部已有解释器目标和 `-W error`，分开记录默认跳过的集成测试和真实服务方的测试结果。
新增版本分类或安装成功不能证明整个矩阵已通过。Windows `3.16-dev` 预览任务使用
`pytest-asyncio>=2.0.0a1` 运行同一套测试，适配 CPython 3.16 移除的事件循环策略 API。
Windows 3.15 和 3.16 预览任务准备 PyYAML，缺少兼容 wheel 时用
`PYYAML_FORCE_LIBYAML=0` 从源码构建。Ubuntu 3.16 曾在独立本地环境中使用
由上游源码构建的 CFFI wheel 通过测试。将其纳入托管矩阵前，须在新环境中验证
能否使用兼容的公开 CFFI 发行版安装开发依赖。

CI 使用 `-m "not integration"` 排除服务方集成测试，单独记录未选的用例。
12 个常规组合使用默认依赖解析方式，另有一个 Windows 预览组合。独立任务在
Ubuntu 的 Python 3.10 环境验证直接开发依赖的最低版本，并在两个平台的
Python 3.12 新环境验证开发与 hook 依赖，审计这些环境中实际安装的第三方包。
使用 `uv pip` 和 README 中的依赖下限。

现有语句/分支覆盖率门使用
`python -m pytest tests/ -W error -m "not integration" --cov=soulacp --cov-branch --cov-report=term`。
`make check` 覆盖 lint、类型与 Bandit。Windows 可在安装了 `make` 的 Git Bash 或 WSL
中运行，也可在 PowerShell 中逐条执行上述命令。测试、hook、依赖审计和受控构建分别报告。
Provider 集成测试需要明确授权、已安装 CLI 和认证，不能只为消除默认 skip 而启用。

检查已安装包的类型完整性时，应激活目标环境，确保`PATH`与虚拟环境的
`VIRTUAL_ENV`指向该环境，并核对verifier报告的包来源。仅覆盖`PYTHONPATH`或
从另一个Python解释器启动，不能证明Node verifier实际找到了哪份包；源码与安装态
类型检查是不同证据。

### 独立仓库 Hook 环境

运行库及开发测试仍支持 Python 3.10。仓库 hook 使用 Python 3.11 或更高版本，
因为其 `virtualenv` 依赖所需的安全修复版 `filelock` 已不支持 3.10。不得通过安装旧版
filelock 或忽略审计告警来合并环境。
`hooks` extra 在 3.10 上不会安装 hook 工具，不代表该环境能执行 hook；
全部 hook 命令须使用 >=3.11 的解释器。

```bash
python3.11 -m venv .venv-hooks
.venv-hooks/bin/python -m pip install -r requirements-hooks.txt
.venv-hooks/bin/python -m pre_commit install
.venv-hooks/bin/python -m pre_commit run --all-files
```

`--all-files`选择Git已跟踪文件，不包含新增未跟踪文件。审查新输入后，还须对它们
显式运行同一组hook，例如：

```bash
.venv-hooks/bin/python -m pre_commit run --files tests/test_fs_integrity_errors.py tests/test_owned_fs_shutdown.py
```

Windows 使用 `py -3.11 -m venv .venv-hooks` 创建环境，将上述解释器路径替换为
`.\.venv-hooks\Scripts\python.exe`。审计最低开发环境及 hook 环境中实际安装的第三方包，
并在独立的 hook 环境执行仓库 hook。上述本地 pip 示例使用默认解析方式。
CI 质量检查任务通过 `--resolution lowest-direct` 安装直接 hook 依赖的最低版本，
并用该环境的同一解释器执行审计和 hook。

`make hooks` 使用该独立解释器，不调用 PATH 中的全局 `pre-commit`。
自定义位置用 `HOOKS_PYTHON="/absolute/path/to/python"` 指定。没有 make 时，
在 Unix 的 Bash 中运行 `python tools/run_hooks.py --python .venv-hooks/bin/python`，
在 Windows 的 PowerShell 中运行 `python tools/run_hooks.py --python .\.venv-hooks\Scripts\python.exe`。
环境缺失或 Python <3.11 时明确失败，不回落到全局工具。
Git 忽略规则覆盖已记录的本地环境及会话缓存位置，
不能代替提交前审查。

### 发布身份与隐私

当前源码目标为 **0.2.8**：

1. 核对 `pyproject.toml`、`src/soulacp/meta.py`、当前文档页脚和当前 CHANGELOG 条目。不要改写历史版本，也不要把日期当上传回执。
2. 选择全新且不存在的输出目录。受控入口拒绝已有路径并保留失败产物。
   构建时仅将 `tools/sdist-inputs.txt` 已审路径复制到临时源码目录。
   源码包逐件核对这些文件的字节，生成元数据仅允许预期成员。
   新增或移除发布输入时，同步审查并更新该清单。推送前比对 `src/soulacp/`
   下由 Git 跟踪的路径与清单中的对应部分。CI 只能在上传后核对路径。正式验收时通过
   `--source-manifest` 提供独立审定的 JSON 清单。`files` 数组与
   `tools/sdist-inputs.txt` 的已审路径逐项对应，每项包含 `path`（相对仓库的路径）、
   `bytes`（以整数表示的文件字节数）和 `sha256`（十六进制摘要）。
   `make build` 调用普通构建入口，无隐式清理。用 `DIST_DIR` 另选输出目录。
   `make clean` 会删除整个 `dist/`（包括历史发布包），并清理 `build/`、
   `.pytest_cache/`、`htmlcov/`、`__pycache__/` 和 `src/*.egg-info/`。

   ```bash
   # 普通本地构建
   python tools/build_release.py --outdir dist/0.2.8-local
   # 或使用 make build DIST_DIR=dist/another-new-directory

   # 使用已审清单的正式发布构建
   python tools/build_release.py --outdir dist/0.2.8 --source-manifest ../release-source-manifest.json
   ```

3. 核对两个归档的元数据、包内 `__version__` 和包正文，记录每份文件的 SHA-256
   与大小。旧 `dist` 文件和生成的 `build`/`egg-info` 元数据不能证明新分发正确。
4. 分享前检查归档内容，排除凭据、认证存储、session 缓存、本地数据库、原始日志、
   私有审计/备份目录和身份路径。不得为了构建通过而修改隐私检查口径。
5. 在 checkout 外分别为已核验的 wheel 和源码包创建全新环境。
   每个环境只执行一条安装命令，并使用实际产物的绝对路径。

   ```bash
   python -I -m pip install --no-cache-dir --no-deps "/path/to/dist/0.2.8/soulacp-0.2.8-py3-none-any.whl"
   python -I -m pip install --no-cache-dir --no-deps "/path/to/dist/0.2.8/soulacp-0.2.8.tar.gz"
   ```

   `--no-deps` 跳过项目依赖。安装源码包时可能仍需构建依赖。
   在各自环境运行 `python -I -m pip check`。从 checkout 外使用该环境的解释器及 `-I`，
   比较 `importlib.metadata.version('soulacp')` 与 `soulacp.__version__`，并在本机核对
   `soulacp.__file__`。源码测试会优先使用 `src`。私人路径不得外泄。
6. 如实记录测试、失败、skip、平台范围和产物身份。安装 wheel 不等于真实 provider
   集成验收。下游依赖及 lock 独立核对，不静默升级或重启消费应用的活动 worker。

   获准重启消费应用前，核实真实解释器和共享安装影响，比较升级前后`pip check`，
   既有依赖债务单列。检查待执行任务及原有`startup catch-up`行为；活动请求为零
   不证明启动时没有模型调用或新增记录。不得只为数据库摘要不变而禁用策略；保留
   合法新增记录。SDK 的`rollback`不授权用旧快照覆盖 live 数据库。

7. 经维护者发布裁定后，仅上传明确选择的文件，不无差别上传 `dist/*`。文档示例
   本身不是发布授权；对外只提供审阅过的最小发布证据，不能包含凭据或原始私人诊断。

仅文档变化的产物也须列出准确变更输入，重新核验归档隐私、元数据、源码完整性及
冷安装来源。只有运行正文、依赖、测试、平台和参数均未变化的组件才可继承原运行
结果；必须标明组件继承，不能冒称新产物又跑过全矩阵。新增或修改的文档断言须有
独立执行证据，不能覆盖此前已验产物。

### 双语要求

README 和 CONTRIBUTING 同时维护英文和中文版本。Issue 可使用任一语言。
除标题外，示例、API名称、默认值、隐私限制及验收范围也须对齐。AIXP项目表以SoulRun
对应语言的README为准，“本项目”标记改为SoulACP。不能将本地CI结果或既有徽标
冒充GitHub Actions或provider验收结果。

离线文档回归命令：
`python -m pytest tests/test_documentation_consistency.py -W error -q`。
外部来源主张单独复核；本地链接检查不能证明远端页面或模型可用。旧CHANGELOG条目保留历史。

配置示例须区分`ACPConfig()`与`ACPConfig.from_env()`，不得暗示自动加载`.env`。
权限示例须区分 `session/request_permission` 选项选择和 `fs/*`、`terminal/*` 服务
策略。权限处理器优先于自动批准的布尔设置。要禁用宿主回调，请在构造客户端时设置
`enable_host_services=False`。此设置不会改变 CLI 的操作系统权限。
Python 文件中的纯文档改动须比较去掉文档字符串后的执行 AST，并保留运行
回归；文字或链接检查通过不能独自证明行为未变。

## 行为准则

参与本项目即表示您同意遵守 [Code of Conduct](CODE_OF_CONDUCT.md)。

## 贡献的许可

提交即同意您的贡献以 [Apache License 2.0](LICENSE) 授权（无论通过 issue 或未来的 PR）。

Copyright 2026 AIXP Labs AIXP.dev | SoulACP.dev

---

Align Axiom 0: Human Sovereignty and Wellbeing. Version: SoulACP V0.2.8. www.soulacp.dev
