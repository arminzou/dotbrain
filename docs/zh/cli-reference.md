# CLI 参考

所有公开的 `dotbrain` 命令，按用途分组。任何命令加上 `--help`，都能在终端里看到同样的信息（英文）。

面向人的输出会按目标对改动和问题分组，把主目录路径缩写成 `~`，并用表格展示目录和项目信息。空列表、预览和
被跳过的操作都会明确显示。doctor 先显示问题和警告；用 `doctor -v` 可以包括所有健康的检查项。运行时激活状态和
会话的不确定性属于参考信息，只在 `doctor -v` 和 JSON 中显示，不算作通过的检查。缺失的已注册 hook 文件和失败的
插件检查仍然是警告。使用 `--all` 时，如果项目共享的 `.repo` checkout 不在本机上，该项目显示为跳过而不是失败；
`.repo.local` 指向的 checkout 缺失，或用 `--project` 明确选择时，仍然报错。颜色会根据终端能力调整；重定向的输出保持纯文本。

一次性输出结果的命令支持 `--json`：stdout 包含一个结果，里面有命令、总体状态、每个目标的结果和错误。
问题的严重级别有 `info`、`warning` 和 `error`；只有 warning 时不算失败。退出码 `0` 表示成功，`1` 表示操作失败或
批量操作部分失败，`2` 表示调用或选择无效。

JSON 的使用方需要把对 `severity: advisory` 的判断改成 `severity: warning`。旧的严重级别不会再输出；其他结果字段和
退出码不变。

## 命令一览 {#commands-at-a-glance}

| 命令 | 作用 |
| --- | --- |
| [`bootstrap`](#dotbrain-bootstrap) | 为 dotbrain 准备这台机器：全局技能和子 Agent 链接。 |
| [`detach`](#dotbrain-detach) | 移除指定运行时的 dotbrain 机器级交付。 |
| [`doctor`](#dotbrain-doctor) | 只读检查机器是否就绪以及所选项目的配置。 |
| [`wire`](#dotbrain-wire) | 创建 Brainspace 或连接一个 checkout，包括链接出来的 worktree。 |
| [`refresh`](#dotbrain-refresh) | 修复配置，同时保留项目声明和内容。 |
| [`unwire`](#dotbrain-unwire) | 移除一个 checkout 的连接，保留它的 Brainspace 和任务跟踪数据库。 |
| [`projects list`](#dotbrain-projects-list) | 根据本地声明和连接，列出所有已注册的项目。 |
| [`projects show`](#dotbrain-projects-show) | 查看当前已连接的项目，或某个指定项目已注册的 checkout。 |
| [`skills list`](#dotbrain-skills-list) | 查找本地可用的技能。 |
| [`skills link`](#dotbrain-skills-link) | 在项目范围或显式的全局范围内同步选定的技能，先选中 ENTRIES。 |
| [`skills unlink`](#dotbrain-skills-unlink) | 从项目或全局选择中移除 ENTRIES，然后同步，清理它们的链接。 |
| [`skills add`](#dotbrain-skills-add) | 把一个技能仓库作为 home 的 submodule 加到 ~/dotbrain/skills，并提交。 |
| [`skills update`](#dotbrain-skills-update) | 把技能仓库移到远程的最新提交，逐个提交，然后重新链接。 |
| [`skills remove`](#dotbrain-skills-remove) | 在所有地方取消选择某个技能仓库的技能，移除它，提交，然后重新链接。 |
| [`subagents list`](#dotbrain-subagents-list) | 查找本地可用的自定义子 Agent。 |
| [`subagents link`](#dotbrain-subagents-link) | 在项目范围或显式的全局范围内同步选定的自定义子 Agent。 |
| [`beads sync`](#dotbrain-beads-sync) | 同步声明的本地任务跟踪绑定，拉取已配置的 remote；从不推送。 |
| [`beads migrate`](#dotbrain-beads-migrate) | 把 embedded 跟踪器迁移到服务器，保留历史和用于回滚的备份。 |
| [`beads list-db`](#dotbrain-beads-list-db) | 列出远程数据库标识，包括没有对应 Brainspace 的数据库。 |
| [`beads drop-db`](#dotbrain-beads-drop-db) | 显式删除一个远程数据库；从不根据当前项目推断。 |
| [`sync`](#dotbrain-sync) | 把 dotbrain home 里未提交的改动记录为同步提交，整合上游，然后推送。 |
| [`hook session-start`](#dotbrain-hook-session-start) | 先同步 home（最多等 10 秒），再输出已连接仓库的 Brain 上下文。 |
| [`hook stop`](#dotbrain-hook-stop) | 在后台启动一次只推送的 home 同步，立即返回。 |
| [`hook session-end`](#dotbrain-hook-session-end) | 在后台启动一次完整的 home 同步，立即返回。 |
| [`hook run`](#dotbrain-hook-run) | 为任意运行时适配器处理一个会话事件，不读取 hook 输入数据。 |
| [`hook antigravity`](#dotbrain-hook-antigravity) | 读取 Antigravity hook 的输入并返回 JSON。 |

## 配置 {#setup}

准备机器并检查它的状态。见[快速开始](getting-started.md)。

### `dotbrain bootstrap` {#dotbrain-bootstrap}

为 dotbrain 准备这台机器：全局技能和子 Agent 链接。

```text
dotbrain bootstrap [OPTIONS]
```

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--runtime` *text* | `all` | 过滤运行时：claude、codex、hermes、opencode、pi、cursor、antigravity 或 all。 |
| `--json` | — | 输出一个结构化结果。 |

### `dotbrain detach` {#dotbrain-detach}

移除指定运行时的 dotbrain 机器级交付，保留其他来源的内容和项目 checkout 的连接。
Claude Code 和 Codex 的 marketplace 插件需单独卸载，输出会给出命令。

```text
dotbrain detach [OPTIONS]
```

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--runtime` *text* | 必填 | claude、codex、hermes、opencode、pi、cursor、antigravity 或 all（全部运行时）。 |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--json` | — | 输出一个结构化结果，每个运行时一个目标。 |

### `dotbrain doctor` {#dotbrain-doctor}

只读检查机器是否就绪以及所选项目的配置。

doctor 的偏差警告及处理方法见[故障排查与常见问题](troubleshooting.md)。

```text
dotbrain doctor [OPTIONS]
```

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--project` *text* | — | 选择一个指定的 Brainspace。 |
| `--all` | — | 检查所有已注册的项目。 |
| `--verbose`, `-v` | — | 包括健康的检查项和参考信息。 |
| `--json` | — | 输出一个结构化结果。 |

## 项目 {#projects}

把代码仓库连接到 Brainspace 并保持同步。见[项目连接](wiring.md)。

### `dotbrain wire` {#dotbrain-wire}

创建 Brainspace 或连接一个 checkout，包括链接出来的 worktree。

```text
dotbrain wire [OPTIONS]
```

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--repo` *path* | — | 要连接的 checkout；默认是当前的 Git checkout。 |
| `--project` *text* | — | 选择一个指定的 Brainspace。 |
| `--skip-beads` | — | 创建时不带任务跟踪。 |
| `--remote` *text* | — | 首次创建任务跟踪时使用的 Dolt remote。 |
| `--server-host` *text* | — | Dolt 服务器主机；默认取自配置。 |
| `--server-port` *text* | — | Dolt 服务器端口；默认取自配置。 |
| `--server-user` *text* | — | Dolt 服务器用户；默认取自配置。 |
| `--database` *text* | — | 任务跟踪数据库；默认是项目名。 |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--json` | — | 输出一个结构化结果。 |

### `dotbrain refresh` {#dotbrain-refresh}

修复配置，同时保留项目声明和内容。

```text
dotbrain refresh [OPTIONS]
```

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--project` *text* | — | 选择一个指定的 Brainspace。 |
| `--all` | — | 刷新所有已注册的项目。 |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--runtime` *text* | `all` | 过滤运行时：claude、codex、hermes、opencode、pi、cursor、antigravity 或 all。 |
| `--json` | — | 输出一个结构化结果。 |

### `dotbrain unwire` {#dotbrain-unwire}

移除一个 checkout 的连接，保留它的 Brainspace 和任务跟踪数据库。

```text
dotbrain unwire [OPTIONS]
```

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--repo` *path* | — | 要移除连接的 checkout。 |
| `--project` *text* | — | 选择一个指定的 Brainspace。 |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--json` | — | 输出一个结构化结果。 |

### `dotbrain projects list` {#dotbrain-projects-list}

根据本地声明和连接，列出所有已注册的项目。

```text
dotbrain projects list [OPTIONS]
```

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--json` | — | 输出一个结构化结果。 |

### `dotbrain projects show` {#dotbrain-projects-show}

查看当前已连接的项目，或某个指定项目已注册的 checkout。

```text
dotbrain projects show [OPTIONS]
```

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--project` *text* | — | 选择一个指定的 Brainspace。 |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--json` | — | 输出一个结构化结果。 |

## 技能和 Agent {#skills-and-agents}

管理技能库，并把技能和运行时原生的子 Agent 链接到 Agent 运行时。见[技能](skills.md)。

### `dotbrain skills list` {#dotbrain-skills-list}

查找本地可用的技能。

```text
dotbrain skills list [OPTIONS]
```

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--runtime` *text* | `all` | 过滤运行时：claude、codex、hermes、opencode、pi、cursor、antigravity 或 all。 |
| `--project` *text* | — | 显示某个指定 Brainspace 的选择。 |
| `--json` | — | 输出一个结构化结果。 |

### `dotbrain skills link` {#dotbrain-skills-link}

在项目范围或显式的全局范围内同步选定的技能，先选中 ENTRIES。

```text
dotbrain skills link [OPTIONS] [ENTRIES]
```

| 参数 | 说明 |
| --- | --- |
| `ENTRIES` | ~/dotbrain/skills 下的技能或 bundle，先加进该范围的选择。 |

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--runtime` *text* | `all` | 过滤运行时：claude、codex、hermes、opencode、pi、cursor、antigravity 或 all。 |
| `--scope` *text* | `project` | 分发范围：project 或 global。 |
| `--project` *text* | — | 选择一个指定的 Brainspace。 |
| `--repo` *path* | — | 选择一个已连接的 checkout；默认是当前 checkout。 |
| `--all` | — | 同步所有已注册的项目。 |
| `--json` | — | 输出一个结构化结果。 |

### `dotbrain skills unlink` {#dotbrain-skills-unlink}

从项目或全局选择中移除 ENTRIES，然后同步，清理它们的链接。

```text
dotbrain skills unlink [OPTIONS] ENTRIES
```

| 参数 | 说明 |
| --- | --- |
| `ENTRIES` | 要从该范围的选择中移除的已选技能或 bundle。 |

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--runtime` *text* | `all` | 过滤运行时：claude、codex、hermes、opencode、pi、cursor、antigravity 或 all。 |
| `--scope` *text* | `project` | 分发范围：project 或 global。 |
| `--project` *text* | — | 选择一个指定的 Brainspace。 |
| `--repo` *path* | — | 选择一个已连接的 checkout；默认是当前 checkout。 |
| `--json` | — | 输出一个结构化结果。 |

### `dotbrain skills add` {#dotbrain-skills-add}

把一个技能仓库作为 home 的 submodule 加到 ~/dotbrain/skills，并提交。

```text
dotbrain skills add [OPTIONS] URL
```

| 参数 | 说明 |
| --- | --- |
| `URL` | 技能仓库的 Git URL。 |

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--name` *text* | — | ~/dotbrain/skills 下的路径，例如 ui-design/example；默认用仓库名。 |
| `--ref` *text* | — | 固定到这个 tag、分支或提交，而不是默认分支。 |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--json` | — | 输出一个结构化结果。 |

### `dotbrain skills update` {#dotbrain-skills-update}

把技能仓库移到远程的最新提交，逐个提交，然后重新链接。

```text
dotbrain skills update [OPTIONS] [NAMES]
```

| 参数 | 说明 |
| --- | --- |
| `NAMES` | 要更新的技能仓库；默认是全部。 |

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--ref` *text* | — | 把一个仓库移到这个 tag、分支或提交，也可以是更旧的提交。 |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--json` | — | 输出一个结构化结果。 |

### `dotbrain skills remove` {#dotbrain-skills-remove}

在所有地方取消选择某个技能仓库的技能，移除它，提交，然后重新链接。

```text
dotbrain skills remove [OPTIONS] NAME
```

| 参数 | 说明 |
| --- | --- |
| `NAME` | ~/dotbrain/skills 下的技能仓库。 |

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--json` | — | 输出一个结构化结果。 |

### `dotbrain subagents list` {#dotbrain-subagents-list}

查找本地可用的自定义子 Agent。

```text
dotbrain subagents list [OPTIONS]
```

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--runtime` *text* | `all` | 过滤运行时：claude、codex、hermes、opencode、pi、cursor、antigravity 或 all。 |
| `--project` *text* | — | 显示某个指定 Brainspace 的选择。 |
| `--json` | — | 输出一个结构化结果。 |

### `dotbrain subagents link` {#dotbrain-subagents-link}

在项目范围或显式的全局范围内同步选定的自定义子 Agent。

```text
dotbrain subagents link [OPTIONS]
```

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--runtime` *text* | `all` | 过滤运行时：claude、codex、hermes、opencode、pi、cursor、antigravity 或 all。 |
| `--scope` *text* | `project` | 分发范围：project 或 global。 |
| `--project` *text* | — | 选择一个指定的 Brainspace。 |
| `--repo` *path* | — | 选择一个已连接的 checkout；默认是当前 checkout。 |
| `--all` | — | 同步所有已注册的项目。 |
| `--json` | — | 输出一个结构化结果。 |

## Beads {#beads}

管理 Beads 任务跟踪的状态和后端。见 [Beads 后端](beads-backend.md)。

### `dotbrain beads sync` {#dotbrain-beads-sync}

同步声明的本地任务跟踪绑定，拉取已配置的 remote；从不推送。

```text
dotbrain beads sync [OPTIONS]
```

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--project` *text* | — | 选择一个指定的 Brainspace。 |
| `--all` | — | 同步所有已注册的项目。 |
| `--dry-run` | — | 预览任务跟踪同步和已配置的拉取。 |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--json` | — | 输出一个结构化结果。 |

### `dotbrain beads migrate` {#dotbrain-beads-migrate}

把 embedded 跟踪器迁移到服务器，保留历史和用于回滚的备份。

```text
dotbrain beads migrate [OPTIONS]
```

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--project` *text* | — | 选择一个指定的 Brainspace。 |
| `--all` | — | 迁移所有已注册的项目。 |
| `--server-host` *text* | — | 目标 Dolt 服务器主机；默认取自配置。 |
| `--server-port` *text* | — | 目标 Dolt 服务器端口；默认取自配置。 |
| `--server-user` *text* | — | 目标 Dolt 服务器用户；默认取自配置。 |
| `--database` *text* | — | 单个项目的数据库覆盖。 |
| `--dry-run` | — | 预览保留历史的迁移。 |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--json` | — | 输出一个结构化结果。 |

### `dotbrain beads list-db` {#dotbrain-beads-list-db}

列出远程数据库标识，包括没有对应 Brainspace 的数据库。

```text
dotbrain beads list-db [OPTIONS]
```

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--server-host` *text* | — | Dolt 服务器主机；默认取自配置。 |
| `--server-port` *text* | — | Dolt 服务器端口；默认取自配置。 |
| `--server-user` *text* | — | Dolt 服务器用户；默认取自配置。 |
| `--ssh-host` *text* | — | 可选的 SSH 跳板；默认取自配置。 |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--json` | — | 输出一个结构化结果。 |

### `dotbrain beads drop-db` {#dotbrain-beads-drop-db}

显式删除一个远程数据库；从不根据当前项目推断。

```text
dotbrain beads drop-db [OPTIONS] NAME
```

| 参数 | 说明 |
| --- | --- |
| `NAME` | 数据库标识，包括孤立的数据库。 |

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--yes` | — | 确认这次破坏性的删除。 |
| `--dry-run` | — | 只预览，不删除。 |
| `--server-host` *text* | — | Dolt 服务器主机；默认取自配置。 |
| `--server-port` *text* | — | Dolt 服务器端口；默认取自配置。 |
| `--server-user` *text* | — | Dolt 服务器用户；默认取自配置。 |
| `--ssh-host` *text* | — | 可选的 SSH 跳板；默认取自配置。 |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--json` | — | 输出一个结构化结果。 |

## 交换 {#exchange}

记录 dotbrain home 的改动，并与它的 remote 交换。

### `dotbrain sync` {#dotbrain-sync}

把 dotbrain home 里未提交的改动记录为同步提交，整合上游，然后推送。

作用于整个 home：每个有改动的 Brainspace 一个提交，其余改动合成一个 home 提交。完整同步接着 fetch 并 merge 上游：两边都改过的文件，保留这台机器的版本，另一边的版本写到旁边的 NAME.sync-conflict-DATE-HOST.ext（一边编辑、一边删除时，保留编辑）。远程已有新提交导致推送被拒时，最多重试 3 次；sync 从不强制推送。超过 config.yaml 里 sync.max-file-size 的文件（字节数，或 500KB、1MB 这样的大小；默认 1MB）不会提交，会在结果中报告。如果传入的改动会覆盖未提交或被忽略的本地文件，Git 会拒绝 merge；sync 会报告 Git 的原始诊断信息，不推送任何内容，并以失败退出。离线、推送被拒、没有 remote 时都以 0 退出，提交留在本地。嵌套的 Git 仓库永远不会被记录。在 .gitmodules 里声明的 submodule，是新加的，或者前移到它的远程仓库里已有的提交时，会被记录；完整同步整合之后，会 checkout 每个记录的 submodule 提交，并克隆新的 submodule。有未提交改动或没推送提交的 submodule 会被报告，保持不动；要回退一个 submodule，需要自己提交这个改动。在 merge、rebase、cherry-pick 或 revert 进行中，有未合并路径，或处于 detached HEAD 时，拒绝记录。用 sync.enabled: false 关闭同步。已知限制：sync 在记录前会先取消所有暂存，所以只存在于暂存区的状态（部分暂存的代码块、git rm `--cached`、暂存的权限变更）会被工作区内容替换。

```text
dotbrain sync [OPTIONS]
```

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--push-only` | — | 记录并推送，不 fetch remote。 |
| `--home` *path* | — | 覆盖私有数据目录。 |
| `--json` | — | 输出一个结构化结果。 |

## 内部命令 {#internal}

由插件的 hook 运行，不需要手动运行。见[会话上下文](session-context.md)。

### `dotbrain hook session-start` {#dotbrain-hook-session-start}

先同步 home（最多等 10 秒），再输出已连接仓库的 Brain 上下文。失败时放行。

```text
dotbrain hook session-start [ARGS]
```

| 参数 | 说明 |
| --- | --- |
| `ARGS` | — |

### `dotbrain hook stop` {#dotbrain-hook-stop}

在后台启动一次只推送的 home 同步，立即返回。失败时放行，不输出任何内容。

```text
dotbrain hook stop [ARGS]
```

| 参数 | 说明 |
| --- | --- |
| `ARGS` | — |

### `dotbrain hook session-end` {#dotbrain-hook-session-end}

在后台启动一次完整的 home 同步，立即返回。失败时放行，不输出任何内容。

```text
dotbrain hook session-end [ARGS]
```

| 参数 | 说明 |
| --- | --- |
| `ARGS` | — |

### `dotbrain hook run` {#dotbrain-hook-run}

为任意运行时适配器处理一个会话事件，不读取 hook 输入数据。失败时放行。

```text
dotbrain hook run [OPTIONS]
```

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--event` *choice* | — | 会话事件：startup、resume、clear、compaction、turn-end 或 session-end。 |
| `--checkout` *path* | — | 事件所属的 checkout。默认是当前工作目录。 |
| `--format` *choice* | `text` | 上下文输出格式：text（原样输出）或 json（一个 additional_context 对象）。 |

### `dotbrain hook antigravity` {#dotbrain-hook-antigravity}

读取 Antigravity hook 的输入并返回 JSON。失败时放行。

```text
dotbrain hook antigravity [OPTIONS]
```

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--event` *antigravityhookevent* | 必填 | Antigravity 事件：startup 或 turn-end。 |
