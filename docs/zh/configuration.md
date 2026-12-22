# 配置

大多数情况下都不需要改配置。真要改时，一共只有两个文件，都在你私有的 dotbrain 主目录里：一个管本机，一个管单个项目。

```mermaid
treeView-beta
  accTitle: Where dotbrain's configuration files live
  ~/dotbrain/
    config.yaml ## machine: every global setting
    skills/ ## your skill sources
    subagents/ ## your custom subagent sources
    brainspaces/
      my-app/
        .brain/
          project.yaml ## one project
```

| 文件 | 范围 | 由谁初始化 |
| --- | --- | --- |
| `~/dotbrain/config.yaml` | 本机：基础设施、runtime profiles、全局 skills 和 subagents | `dotbrain bootstrap` |
| `brainspaces/<name>/.brain/project.yaml` | 单个项目 | `dotbrain wire` |

修改项目声明后，运行 `dotbrain refresh`（或 `dotbrain refresh --all`）。全局资源的变化用
`dotbrain skills link --scope global` 或 `dotbrain subagents link --scope global` 同步。

## 环境变量 {#environment}

| 变量 | 默认值 | 用途 |
| --- | --- | --- |
| `DOTBRAIN_HOME` | `~/dotbrain`（Windows 上是 `%USERPROFILE%\dotbrain`） | Brainspace 和配置存放的位置 |
| `HERMES_HOME` | `~/.hermes` | Hermes 自己的主目录；dotbrain 把 Hermes 插件副本和 Hermes 全局 skills 放在这里 |
| `XDG_CONFIG_HOME` | `~/.config` | OpenCode 配置目录的上一级；dotbrain 把 OpenCode plugin 文件、打包的 skills 和 OpenCode 全局 skills 放在 `$XDG_CONFIG_HOME/opencode` 下 |
| `PI_CODING_AGENT_DIR` | `~/.pi/agent` | Pi 的 Agent 目录；dotbrain 把 Pi 扩展副本和 Pi 全局 skills 放在这里 |

## `config.yaml`

所有全局设置都在这里：[server 模式](beads-backend.md#server-mode)的 Beads、[主目录同步](#sync)、
额外的 runtime 主目录，以及分发到你个人 Agent 主目录的 skills 和 subagents。初始化出来的文件里，这些段落都是注释掉的。

```yaml
# ~/dotbrain/config.yaml
version: 4

beads:
  server:
    host: db.example.internal
    port: "3307"
    user: beads
    ssh_host: bastion.example.internal   # optional SSH hop, used by beads drop-db

profiles:                     # extra Claude Code and Codex homes
  claude-code: [~/.claude-work]
  codex: [~/.codex-work]

runtimes:                     # optional per-runtime global delivery settings
  hermes:
    global-skills: false      # keep the dotbrain plugin without global skill links

skills:                       # global skills, under ~/dotbrain/skills/
  - my-collection/my-skill
  - another-collection        # select every descendant skill

subagents:                    # custom subagents, under ~/dotbrain/subagents/
  - some-shared-subagent
```

::: warning
不要把凭据写进 `config.yaml`，请放在你的密钥存储里。
:::

### `sync:` {#sync}

[主目录同步](session-context.md#home-sync)把 dotbrain 主目录里没提交的改动记录为提交，再和主目录的
远程仓库交换。没有这一段时，同步是开启的。只有要关闭同步或调整大小上限时，才需要加上它：

```yaml
# ~/dotbrain/config.yaml
sync:
  enabled: false        # default true
  max-file-size: 5MB    # default 1MB
```

| 键 | 默认值 | 含义 |
| --- | --- | --- |
| `sync.enabled` | `true` | 设为 `false` 会关闭 hook 里的同步和 `dotbrain sync`，主目录要你自己提交和推送 |
| `sync.max-file-size` | `1MB` | 超过这个大小的文件不会提交，并会被报告。可以写字节数，如 `1048576`；也可以写 `500KB`、`1MB`、`2GB` 这样的大小（1 KB = 1024 字节） |

远程仓库就是主目录当前分支的上游，没有单独的配置项。`config.yaml` 通过这个远程仓库在所有机器间共享，
所以设置对每台机器都生效。同步在提交信息里用主机名标出是哪台机器。

## `project.yaml`

项目的身份，以及与全局默认值不同的地方。一个使用 server 模式 Beads、额外加了一个 skill 的项目是这样的：

```yaml
# ~/dotbrain/brainspaces/<name>/.brain/project.yaml
# 省略 agents 则跟随本机配置；显式列表只启用所列项。
agents:            # claude, codex, hermes, opencode, pi, cursor, antigravity
  - claude
  - codex

beads:                        # deviations from global defaults only
  mode: server                # embedded | server | none
  remote: https://doltremoteapi.dolthub.com/owner/repo
  database: project_beads

skills:                       # extra skills for this project's workspaces
  - some-collection/some-skill

subagents:                    # project-only custom subagents
  - some-project-only-subagent
```

| 键 | 默认值 | 含义 |
| --- | --- | --- |
| `agents` | 本机已配置的 runtime | Claude、Codex 按 CLI 是否在 PATH 上判断；[`hermes`](getting-started.md#hermes)、[`opencode`](getting-started.md#opencode)、[`pi`](getting-started.md#pi)、[`cursor`](getting-started.md#cursor)、[`antigravity`](getting-started.md#antigravity) 按 dotbrain 自己分发的副本是否存在判断。显式列表只启用所列项；`[]` 全部禁用。新项目默认注释掉此键，已有列表保持不变。 |
| `beads.mode` | 配置了服务器主机时为 `server`，否则为 `embedded` | `embedded`、`server` 或 `none` |
| `beads.remote` | — | embedded 跟踪器的 Dolt remote |
| `beads.database` | 项目名 | 服务器上的数据库名 |
| `skills` | `[]` | 链接到这个项目工作区的 skills |
| `subagents` | `[]` | 只给这个项目用的自定义 subagents |

如果某个 runtime 专用工作区已存在，但对应的 runtime 不在 `agents` 的解析结果中，refresh 会报告该工作区。
refresh 会保留无关内容和用户自己的文件。

Codex 和 Antigravity 共用 `<checkout>/.agents/skills/` 存放项目 skills。Codex 的配置和 subagents 放在
`.codex/` 下。旧链接迁移和冲突处理见 [skills 同步](skills.md#select-and-reconcile-skills)。

Antigravity 使用固定的用户配置目录 `~/.gemini/config`。全局 skills 放在 `~/.gemini/config/skills/`，
Dotbrain 插件放在 `~/.gemini/config/plugins/dotbrain`。

`packaged-subagents`、`retro`、`execution-engine`、`public-tracker` 和 `public-tracker-id`
已废弃并忽略。refresh 会报告，但不改写用户声明。请阅读[升级说明](upgrading.md)后明确删除这些键，保留无关设置。

::: info
`dotbrain refresh` 会逐字节保留项目声明。有意更新 Beads 配置时，会保留不相关的键、未知的嵌套值和显式的
空选择；这类显式更新可能会重新排版 YAML 注释。
:::

## 全局 skills 和 profiles {#global-skills}

`skills:` 列出你的全局 skills，它们会链接到这台机器上的每个 Agent 会话。每一项是 `~/dotbrain/skills/`
下某个 skill 文件夹的路径。
`dotbrain skills link <entry> --scope global` 和 `dotbrain skills unlink` 会替你编辑这个列表；
见 [skills](skills.md#select-and-reconcile-skills)。

Claude Code 和 Codex 的 skills 会链接到默认主目录（`~/.claude` 和 `~/.codex`）及 `profiles` 中每个额外
主目录下的 `skills/`。本机不存在的 profile 主目录会静默跳过，方便多台机器共享此文件。其他 runtime 继续
沿用各自的路径重定位变量和插件安装方式，不接受 profiles。

如果某个 runtime 需要保留 dotbrain 插件，但不想接收全局 skills 软链，可以在 `config.yaml` 中设置
`runtimes.<runtime>.global-skills: false`。下次运行 `dotbrain skills link --scope global` 时，
dotbrain 会清理该 runtime skills 目录中由 dotbrain 管理的旧软链并保留用户自己的 skills，`dotbrain doctor`
也会将其视为正常状态。

位于已连接 checkout 或 worktree 内的主目录会被拒绝，其中的链接不会被改动；主目录及其上级目录可以是
符号链接。Doctor 还会检查每个 Claude Code 主目录是否安装了 dotbrain 插件。

包含 `SKILL.md` 的条目只选中这一个 skill。否则，它的目录会递归展开为所有包含 `SKILL.md` 的子目录，
`node_modules` 除外。选中同一来源的重叠条目会去重。不同来源映射到同一个目标名时，会在任何链接或清理之前
失败；路径不存在或 skill bundle 为空也会失败。在选中的 skill bundle 里增删 skills，下次同步时就会生效，不需要改这里的声明。

## 全局 subagents {#global-subagents}

`subagents:` 列出分发到你个人 Agent 主目录的自定义 subagents。每个名字对应
`~/dotbrain/subagents/claude/<name>.md` 或 `~/dotbrain/subagents/codex/<name>.toml` 下的源文件。
删除一个条目后，下次运行 `dotbrain subagents link --scope global` 时会清理它对应的资源。

核心不提供工作流 agents，选择的名称都指向你自己的来源。
`dotbrain-` 前缀保留，用来安全处理旧版资源。

Claude Code 和 Codex 会把 Agent 分发到默认主目录和同一组 `profiles` 下的 `agents/`。不存在的 profile
会跳过；位于已连接 checkout 内的目标会报错并跳过。

skills 和 Claude Agent 定义是符号链接。Codex Agent 定义是可随时丢弃的真实 TOML 副本，带有归属标记
`# dotbrain-managed-agent: v1`；请编辑 `~/dotbrain/subagents/` 下的源定义，而不是分发出去的副本。dotbrain 会迁移
自己的 Codex 符号链接，覆盖带标记的副本，保留没有标记的文件和其他来源的链接。如果和用户自己的文件重名，
会报告冲突，而不是替换。

runtime 参数用 `--runtime claude|codex|hermes|opencode|pi|cursor|antigravity|all`。profiles 的键是 `claude-code` 和 `codex`；
只有 Claude Code 和 Codex 使用 `subagents:` 配置项。项目链接默认作用于当前已连接的 checkout；`--scope global`
需要显式指定，并且不能和项目选择参数或 `--all` 一起用。

## 从旧版本升级 {#upgrading}

修改实际安装前请阅读[breaking upgrade 指南](upgrading.md)。核心不保留旧工程工作流实现模式。

较旧的全局设置仍可使用现有 bootstrap 迁移到 `config.yaml` version 4。
它合并支持的 profiles、skills 和自定义 subagents 选择，将原件备份到 `~/dotbrain/.cache/config-backups/`，
并报告退役条目。默认 runtime targets 会删除，自定义 Claude Code/Codex 主目录会转为 profiles。
旧 `agents/` 来源只在安全时移到 `subagents/`。未知、冲突声明或两个来源目录并存时会停止，不猜测。
清理完成前全局交付暂停；请检查报告，并用备份手动恢复。这不会恢复旧打包角色。
