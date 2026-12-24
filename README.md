# Sync to Gitee

将 GitHub 仓库当前检出的文件同步到 Gitee 仓库。此仓库是一个可复用的 composite GitHub Action，使用 GitHub Actions runner 上预装的 Git 和 Python 3，不需要安装第三方 Python 包。

## 使用方法

在调用仓库中创建 `.github/workflows/sync-to-gitee.yml`：

```yaml
name: Sync to Gitee

on:
  push:
    branches: [main]
  workflow_dispatch:

jobs:
  sync:
    runs-on: ubuntu-latest
    steps:
      - name: Check out GitHub repository
        uses: actions/checkout@v5

      - name: Sync to Gitee
        uses: worm-holes/sync-to-gitee-action@main
        with:
          repo_id: your-name/your-repository
          username: ${{ secrets.GITEE_USERNAME }}
          token: ${{ secrets.GITEE_TOKEN }}
```

将 `GITEE_USERNAME` 和 `GITEE_TOKEN` 添加到调用仓库的 **Settings → Secrets and variables → Actions**。Token 必须有权向目标 Gitee 仓库推送。

## 输入参数

| 参数         | 必填 | 默认值              | 说明                                                                                      |
| ------------ | ---- | ------------------- | ----------------------------------------------------------------------------------------- |
| `repo_id`    | 是   | —                   | Gitee 仓库标识，格式为 `owner/repo`，Action 自动拼接为 `https://gitee.com/owner/repo.git` |
| `username`   | 是   | —                   | Gitee 登录用户名                                                                          |
| `token`      | 是   | —                   | Gitee 个人访问令牌；请通过 GitHub Secret 传入                                             |
| `branch`     | 否   | 触发的分支名        | 要更新的 Gitee 分支                                                                       |
| `src_dir`    | 否   | `$GITHUB_WORKSPACE` | 已 checkout 的 GitHub 仓库目录                                                            |
| `commit_msg` | 否   | `Sync from GitHub`  | 目标仓库发生变化时使用的提交信息                                                          |

Action 会在临时目录中克隆 Gitee 仓库，将当前源目录的文件镜像到目标分支（删除源端已不存在的文件），仅在检测到差异时创建提交并推送。不会改动调用方工作区的 `.git`。如果目标分支不存在，会从目标仓库默认分支创建；空仓库也可首次推送。

## 本地运行

`sync.sh` 是 `sync.py` 的便捷入口。设置与 Action 输入同名的大写环境变量后运行：

```bash
REPO_ID=your-name/your-repository \
USERNAME=your-name \
TOKEN=your-token \
bash sync.sh
```

`requirements.txt` 记录了依赖状态：当前实现仅使用 Python 标准库，没有需要通过 pip 安装的依赖。

## 安全说明

- 请将令牌存储在 GitHub Actions Secrets 中，不要写入 workflow 明文或仓库文件。
- 认证通过临时的 Git askpass 脚本传递，令牌不会写入远程 URL 或 Git 配置。
- 该 Action 会将源目录镜像到目标分支，请确认目标 Gitee 分支适合被覆盖同步。
