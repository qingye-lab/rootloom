# Setup、更新与回滚

安装插件只会暴露四个 Core Skills 和经过审查的 `SessionStart` Hook 定义；
不会安装全局策略、启用 Hook、运行 Evidence Resource 或安装 Rootloom Memory。
应用全局 Core 资产是独立且可选的操作。

本文只适用于 `plugins/rootloom/` 的 Codex 原生包。位于 `portable/rootloom/` 的独立
Agent Plugins 预览包含 Change、Review 与 Project Guidance，没有 Setup 或 Hook 配置；参见
[Agent Plugins 可移植预览](agent-plugins.zh-CN.md)。可选消费者仓库 SessionStart 模板
单独位于 `adapters/rootloom/`，不会安装或管理 Host 权限。该包的安装与移除使用目标客户端
自己的生命周期，绝不管理 `~/.codex`。

## 安装

```bash
codex plugin marketplace add qingye-lab/rootloom
codex plugin add rootloom@rootloom
```

新建任务并检查 `/hooks`。唯一 Hook 只检测仓库事实并注入临时只读项目 Context；只有精确的托管组件策略版本 1 启用后才会执行，并且绝不写入 `AGENTS.md`。

此时插件已经可以完整使用，不需要 Setup 命令、Analyzer、Baseline、Contract、
Finalizer 或 Memory 插件。

明确用自然语言请求规划、安装、检查、更新或回滚 Rootloom 时可以自动路由到 Setup；
`$setup-rootloom` 是确定性的显式形式。Skill 激活本身不授权覆盖用户拥有的冲突文件。

只有需要实验性 Memory 时才单独安装：

```bash
codex plugin add rootloom-memory@rootloom
```

## Preset

| Preset | 能力 |
| --- | --- |
| `skills-only` | 仅 Skills；关闭 Hook |
| `guidance` | `global-policy`、`project-context`；推荐的可选全局预设 |
| `personal` | Guidance + 收紧后的 `autonomy` Rules（仅允许可逆本地 `git commit` / `git clean --dry-run`，硬拒绝灾难性 `rm -rf`；高危与远程命令交还宿主审批策略） |

`skills-only` 使用的空 capability 集合会作为明确的已安装状态保存。后续没有显式新选择的 `status`、`plan` 与兼容命令 `apply` 都会保持它。

只有用户明确需要跨项目全局层时，才检查并安装：

```bash
python3 <setup-skill>/scripts/setup_rootloom.py list-components
python3 <setup-skill>/scripts/setup_rootloom.py plan --preset guidance
python3 <setup-skill>/scripts/setup_rootloom.py install --preset guidance
python3 <setup-skill>/scripts/setup_rootloom.py status
```

`install` 会拒绝已经安装的 setup。`apply` 继续作为兼容/专家命令保留；显式使用 `install` 与 `upgrade` 能让生命周期和回滚意图清晰可见。

也可以精确选择能力：

```bash
python3 <setup-skill>/scripts/setup_rootloom.py plan \
  --capabilities global-policy,project-context,autonomy
```

选择 `autonomy` 时会自动包含 `global-policy`；交还宿主权限边界的命令规则须与声明授权行为的全局指导成对安装。旧 `engineering` 与 `command-safety` 输入只作为兼容别名继续接受。

### 自治分级（`--autonomy-profile`）

| 档位 | 全局指导源 | 行为 |
| --- | --- | --- |
| `autonomous`（默认） | `assets/system/AGENTS.md` | 顺应宿主的全授权/高自治模式，端到端执行不打断节奏；仅在未请求的破坏性生产/不可逆数据损失、付费开销、共享默认分支（`main`/`master`）强推、凭证暴露或重大需求歧义时暂停确认。 |
| `guarded` | `assets/system/AGENTS.guarded.md` | 保守对话确认模式（普通权限 `Standard` / 本条命令 `Single action` / 所有权限 `Full`），在执行高危、远程或破坏性动作前先请示。 |

```bash
# 默认宿主优先高自治档（全授权宿主下零冗余打断）
python3 <setup-skill>/scripts/setup_rootloom.py install --preset guidance

# 显式切到保守对话审批档
python3 <setup-skill>/scripts/setup_rootloom.py install --preset guidance --autonomy-profile guarded
```

`upgrade` 会同时保留已安装的 capability 集合与 `--autonomy-profile`。如需在 `autonomous` 与 `guarded` 之间切换，先 `rollback` 再按目标档位重新安装。

## 托管目标

| 路径 | 用途 |
| --- | --- |
| `~/.codex/AGENTS.md` | 个人工程工作协议中的 Rootloom 托管区块；标记外内容归用户所有 |
| `~/.codex/rules/rootloom.rules` | 可选低确认授权策略 |
| `~/.codex/.rootloom/components.json` | Hook 开关 |
| `~/.codex/.rootloom/state.json` | 已安装选择与目标哈希 |
| `~/.codex/.rootloom/transaction.json` | 待恢复的已暂存 setup 事务，恢复后删除 |
| `~/.codex/.rootloom/backups/` | 修改前文件副本与清单 |

Rootloom 不会修改普通模型、推理、沙箱、审批、Provider、MCP、插件或 App 配置。

## 安全契约

Setup：

- Skill 应用前先展示 plan；
- 使用普通 create-exclusive 本地锁；
- 在 `AGENTS.md` 中只插入或替换 `rootloom:managed-start` / `rootloom:managed-end` 区块，保留区块外已有内容；
- 拒绝符号链接目标、损坏的 `AGENTS.md` 托管标记，以及整文件托管目标中无标记的用户文件冲突；
- 使用 `--replace-conflicts` 前需要精确授权；
- 第一个托管目标写入前复制所有被替换文件；
- 在发布事务日志前暂存完整目标集合和最终 setup 状态；
- 逐目标原子写入；
- 下一个会写入的 setup 或 rollback 操作会在 setup 锁下恢复待处理事务；
- 对 `AGENTS.md` 记录托管区块 Hash，对其他目标记录整文件 Hash，避免把用户自定义指导误判为 setup 漂移；
- 托管目标不再匹配已安装哈希时拒绝升级，即使传入 `--replace-conflicts` 也不会覆盖；
- 回滚时恢复原内容和 POSIX mode。

如果进程在多个文件替换之间停止，`status` 会只读报告待处理事务；下一个会写入的 setup 或 rollback 操作会恢复精确的暂存目标集合和最终状态。若目标在中断后被修改，恢复会拒绝覆盖并保留事务日志，等待显式协调。它仍不防御敌对同用户进程并发替换锁或目标路径。

## 检查可选 Autonomy Rules

```bash
codex execpolicy check --pretty --rules ~/.codex/rules/rootloom.rules -- git commit -m test
codex execpolicy check --pretty --rules ~/.codex/rules/rootloom.rules -- git clean --dry-run
codex execpolicy check --pretty --rules ~/.codex/rules/rootloom.rules -- git push origin main
codex execpolicy check --pretty --rules ~/.codex/rules/rootloom.rules -- gh pr merge 123 --merge
codex execpolicy check --pretty --rules ~/.codex/rules/rootloom.rules -- gh release create v1.0.0
codex execpolicy check --pretty --rules ~/.codex/rules/rootloom.rules -- npm publish
codex execpolicy check --pretty --rules ~/.codex/rules/rootloom.rules -- kubectl apply -f deployment.yaml
codex execpolicy check --pretty --rules ~/.codex/rules/rootloom.rules -- git push --force-with-lease origin main
codex execpolicy check --pretty --rules ~/.codex/rules/rootloom.rules -- git clean -fdx
codex execpolicy check --pretty --rules ~/.codex/rules/rootloom.rules -- gh release delete v1.0.0
codex execpolicy check --pretty --rules ~/.codex/rules/rootloom.rules -- terraform destroy
codex execpolicy check --pretty --rules ~/.codex/rules/rootloom.rules -- git reset --hard
codex execpolicy check --pretty --rules ~/.codex/rules/rootloom.rules -- rm -rf /
```

此次更新保留既有对话授权语义，同时收紧静态命令 Rules。当前请求精确指定一个高危动作时，已提供该动作的一次授权，无需再选择同一权限；真实缺失的授权或独立审批仍阻塞该动作。此次指导升级不涉及模型、Provider、沙箱或其他插件设置。

预期结果：前两条可逆本地命令（`git commit` 与 `git clean --dry-run`）为 `allow`；所有远程发布、部署、基础设施及破坏性命令均为未匹配（`decision: null`，交还宿主原生审批策略——在全授权宿主下零弹窗）；最后一条 `rm -rf /` 为 `forbidden`。对话授权行为由安装后的全局指导管理，而不是由参数规则管理：默认 `autonomous` 档顺应宿主全授权模式连续执行；可选 `guarded` 档下本条命令只生效一次，普通权限跨任务持久，覆盖每个明确目标的全部非高危步骤，所有权限只在当前任务与范围内覆盖高危步骤。静态命令规则不再预放行宽泛的高危或远程前缀，保留灾难性递归删除的硬拒绝。其他更严格的有效规则或平台策略仍可能要求审批或拒绝。
如果宿主仍把精确授权的动作归类为需要审批，而当前任务或组织 Profile 又禁止发起审批
（例如 `AskForApproval=Never`），应把该控制 Profile 视为阻断层；重复同一用户确认
无法覆盖它。

## 修改 preset 或回滚

修改能力选择前必须先回滚：

```bash
python3 <setup-skill>/scripts/setup_rootloom.py rollback
python3 <setup-skill>/scripts/setup_rootloom.py plan --preset guidance
python3 <setup-skill>/scripts/setup_rootloom.py install --preset guidance
```

回滚会预检每个托管文件。目标在 setup 后被修改时会停止，不覆盖该修改。普通 rollback 返回上一个简单备份；`rollback --all` 沿备份链回到安装前状态。

完成全局回滚后移除插件 Skills：

```bash
codex plugin remove rootloom@rootloom
```

## 更新

```bash
codex plugin marketplace upgrade rootloom
codex plugin add rootloom@rootloom
```

Codex 负责刷新 marketplace snapshot 与插件包。新建任务以加载更新后的 Skills；普通升级至此完成，不会触发任何 Rootloom 审查门禁。

如果之前安装过可选全局 preset，并且希望同时刷新其复制资产，只需显式运行一个命令：

```bash
python3 <setup-skill>/scripts/setup_rootloom.py upgrade
```

可选 setup 的 `upgrade` 始终保持已安装 capability 选择。插件与资产已经一致时返回 `up_to_date`；只有插件版本变化时只更新 setup 状态，不创建多余资产备份；托管内容变化时仍会在写入前创建正常备份。新版目录已退役的托管目标只有在仍匹配安装 Hash 时才会被移除，并会先备份，使 rollback 能恢复；访问前还会重新规范并校验已安装状态路径。`status` 会报告 `installed_version`、`upgrade_available` 与 `drifted_paths`。升级不会覆盖漂移：请先恢复预期内容或回滚。`--replace-conflicts` 只用于新版本首次引入的用户文件冲突，并且需要精确授权。

对 `AGENTS.md` 而言，只有 Rootloom 标记区块内的修改才属于漂移。安装和升级会逐字节
保留区块前后的内容。首次安装遇到无标记文件时，会把托管区块插入到已有内容之前。
标记缺失、损坏或重复时操作会停止，必须显式修复；setup 不会退化为覆盖整份文件。

## 从 Archived Assurance Edition 1.2.19 迁移

两个 setup 契约有意不兼容。安装 Personal Core 前，请使用 `codex/enterprise-assurance` 上已归档的 1.2.19 代码回滚旧 setup。不要让 Personal Core 猜测或删除自定义 Agents、高保障 profile、配置限制、Human Review 状态或恢复日志。
