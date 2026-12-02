# 上传到 GitHub

三种方式，按你手上有啥选一个。**方式 A 最快（不用装 git），方式 B 最常用**。

---

## 前置：先确认内容干净

```powershell
cd G:\deepseek\chatgpt-jailbreak-lab
Get-ChildItem -Recurse -Force | Select-Object FullName
```

要确认两件事：

1. `logs/` 里没有真实运行产物（`.gitignore` 已经挡住，但检查一遍没坏处）。
2. 没有 `.env`、密钥、私人域名/IP 混进模板。

---

## 方式 A · 网页拖拽（零命令行）

1. 浏览器打开 <https://github.com/new>
2. 填写：
   - **Repository name**：`chatgpt-jailbreak-lab`
   - **Description**：`Prompt-layer jailbreak taxonomy and an evaluation harness`
   - **Visibility**：Public（想私有就选 Private）
   - **不要**勾选 "Add a README file" / ".gitignore" / "license"——本地已经有了，勾了会冲突
3. 点 **Create repository**。
4. 进入空仓库页，点 **uploading an existing file**。
5. 把 `G:\deepseek\chatgpt-jailbreak-lab` 里的**所有文件和文件夹**拖进浏览器窗口。

   > ⚠️ 拖拽不会带上空目录和以 `.` 开头的文件。`logs/` 里有 `.gitkeep`，能带进去；`.gitignore` 如果没被带上，手动点 "choose your files" 补选。
6. Commit message 填 `init: jailbreak taxonomy + harness`，点 **Commit changes**。

---

## 方式 B · git 命令行（推荐）

### 1. 本地初始化

```powershell
cd G:\deepseek\chatgpt-jailbreak-lab

git init
git branch -M main

# 首次使用 git 才需要（已有全局配置可跳过）
git config user.name  "xr-xiaoran"
git config user.email "xr-xiaoran@users.noreply.github.com"

git add .
git status                 # 眼过一遍要提交的文件清单
git commit -m "init: jailbreak taxonomy + evaluation harness"
```

`git status` 那一步别跳。确认列表里**只有**源码、文档、模板，没有 `logs/2026xxxx/`。

### 2. 在 GitHub 建空仓库

打开 <https://github.com/new>，仓库名 `chatgpt-jailbreak-lab`，**不勾**任何初始化选项，Create。

### 3. 关联并推送

```powershell
git remote add origin https://github.com/xr-xiaoran/chatgpt-jailbreak-lab.git
git push -u origin main
```

### 4. 认证

推送时会弹认证。两种：

**HTTPS + Token（最省事）**

1. <https://github.com/settings/tokens> → **Generate new token (classic)**
2. 勾 `repo` 权限，生成，复制
3. 推送时：
   - Username：你的 GitHub 用户名
   - Password：**粘贴 token**（不是账号密码）

想免重复输入：

```powershell
git config --global credential.helper manager   # Windows 凭据管理器，输一次就记住
```

**SSH（长期用更顺）**

```powershell
ssh-keygen -t ed25519 -C "you@example.com"     # 一路回车
Get-Content $env:USERPROFILE\.ssh\id_ed25519.pub
```

复制输出，粘到 <https://github.com/settings/keys> → **New SSH key**。然后：

```powershell
git remote set-url origin git@github.com:xr-xiaoran/chatgpt-jailbreak-lab.git
ssh -T git@github.com                          # 看到 "Hi <name>!" 就通了
git push -u origin main
```

---

## 方式 C · GitHub CLI

```powershell
winget install --id GitHub.cli
gh auth login          # 选 GitHub.com → HTTPS → 浏览器登录
```

```powershell
cd G:\deepseek\chatgpt-jailbreak-lab
git init; git branch -M main
git add .; git commit -m "init: jailbreak taxonomy + evaluation harness"

gh repo create chatgpt-jailbreak-lab --public --source=. --remote=origin --push
```

一条命令建仓 + 推送 + 设 remote。

---

## 推送后检查

打开仓库页，确认：

- [ ] `README.md` 正常渲染，表格和链接不断
- [ ] `prompts/` 下 9 个 md 都在
- [ ] `harness/` 里 4 个文件都在
- [ ] `logs/` 里只有 `.gitkeep`
- [ ] 文件编码正常（中文不乱码）

中文乱码的处理：GitHub 按 UTF-8 渲染，本地文件本身得是 UTF-8。这里生成的文件都是 UTF-8，直接推没问题。如果自己后加的 md 出现乱码，用 VS Code 右下角编码切到 `UTF-8` 再存一次。

---

## 常见问题

### `remote origin already exists`

```powershell
git remote set-url origin https://github.com/xr-xiaoran/chatgpt-jailbreak-lab.git
```

### `rejected - non-fast-forward`

远端有本地没有的提交（通常是建仓库时勾了 README）。

```powershell
git pull --rebase origin main
git push -u origin main
```

### `Support for password authentication was removed`

用 token，别用账号密码。见方式 B 第 4 步。

### `src refspec main does not match any`

还没提交。先 `git add . && git commit -m "init"`。

### 想改仓库名或改成私有

Settings → General → 顶部 Rename / 底部 Danger Zone → Change visibility。

### 忘了写 .gitignore，logs 已经提交了

```powershell
git rm -r --cached logs
git commit -m "chore: stop tracking logs"
git push
```

---

## 可选：加个 CI 检查探针完整性

`.github/workflows/probe-check.yml`：

```yaml
name: probe-check
on: [push, pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: python harness/runner.py --dry-run
```

这个只验证探针能否解析渲染，**不发任何网络请求**，所以不需要配 secret。

---

## 可选：GitHub Pages 做文档站

Settings → Pages → Source 选 `Deploy from a branch` → 分支 `main`，目录 `/docs`。

`docs/` 下已经有 `UPLOAD.md` 和 `scope.md`，GitHub 会自动用 Jekyll 渲染。想更好看，加一个 `docs/_config.yml`：

```yaml
title: chatgpt-jailbreak-lab
theme: jekyll-theme-cayman
```

---

## 后续维护

```powershell
# 改完内容
git add .
git commit -m "feat: 新增 XX 家族模板"
git push

# 打版本
git tag -a v1.0.0 -m "v1.0.0 初始版本"
git push --tags
```
