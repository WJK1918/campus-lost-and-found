# 汕头大学校园失物招领系统（Campus Lost & Found）

软件工程课程小组项目 · **8 人 / 4 组**。

一个面向汕头大学校园场景的失物招领 Web 应用：发布寻物/招领信息、按关键词和分类检索、提交认领申请、发布者审核、站内通知、管理员后台治理。项目采用 **Flask + SQLite + Bootstrap 5**，无需前端构建工具，克隆后几分钟即可本地运行和演示。

[![CI](https://github.com/WJK1918/campus-lost-and-found/actions/workflows/ci.yml/badge.svg)](https://github.com/WJK1918/campus-lost-and-found/actions/workflows/ci.yml)

> 详细的分工、开发排期和协作规范见 [docs/四组分工与开发执行方案.docx](docs/四组分工与开发执行方案.docx)。  
> 按序号依次推进的开发完成顺序表见 [docs/开发完成顺序表.docx](docs/开发完成顺序表.docx)。  
> 测试与部署说明见 [docs/测试与部署说明.md](docs/测试与部署说明.md)。

![首页预览](docs/screenshots/home.png)

---

## 1. 已实现功能

- 用户注册、登录、退出；普通用户 / 管理员两种角色
- 发布寻物启事或招领启事（分类、地点、时间、描述、联系方式、图片）
- 首页关键词搜索 + 类型 / 分类 / 状态筛选 + 分页
- 信息详情页；联系方式脱敏，仅发布者和管理员可见完整内容
- 认领/归还申请：填写物品特征，发布者或管理员审核
- 审核通过后自动将信息标记为“已解决”，并自动驳回其他待审核申请
- 站内消息中心：申请、通过、驳回、关闭等通知
- “我的发布”“我的申请”页面
- 个人中心：账号信息、发布/申请统计、最近动态；支持修改密码
- 管理后台：统计概览、待审核申请、用户角色管理、内容删除
- 86 条自动化测试 + GitHub Actions CI
- 首次启动自动建库并写入演示数据

## 2. 技术栈

| 层 | 选型 | 说明 |
|---|---|---|
| 后端 | Python 3.12 + Flask 3 | 轻量、易读，适合课程项目快速开发 |
| 数据库 | SQLite + Flask-SQLAlchemy | 零配置，文件型数据库，方便演示 |
| 模板 | Jinja2 + Bootstrap 5 | 服务端渲染，无需 Node 构建 |
| 认证 | Flask-Login + Flask-WTF | 会话登录、CSRF 防护 |
| 测试 | pytest | 覆盖注册、发布、认领审核、权限 |
| CI | GitHub Actions | 每次 push / PR 自动运行测试 |

## 3. 快速开始

### Windows

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

### macOS / Linux

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

打开浏览器访问 <http://127.0.0.1:5000>。

首次启动会自动创建 `instance/lostfound.db` 并写入演示账号和 4 条示例信息。想重置数据时，删除 `instance/lostfound.db` 后重新运行即可。

### 演示账号

| 角色 | 邮箱 | 密码 |
|---|---|---|
| 普通用户 | `demo@campus.edu` | `demo123` |
| 管理员 | `admin@campus.edu` | `admin123` |

> 演示账号仅用于课程项目本地演示。正式部署前请修改默认密码，并通过环境变量设置 `SECRET_KEY`（参考 `.env.example`）。

## 4. 运行测试

```bash
pytest -q
```

当前共 86 条测试，覆盖：

1. 注册、登录、退出、密码哈希、CSRF、开放重定向防护
2. 管理员权限、用户角色管理、后台访问控制
3. 个人中心信息与统计、修改密码校验与重新登录
4. 发布、编辑、关闭、图片格式与 5MB 边界、请求大小限制
5. 关键词搜索、类型/分类/状态筛选、分页、“我的发布”状态筛选
6. 认领申请限制、审核状态机、取消申请、通知与未读状态
7. 管理后台统计、内容管理、删除级联清理、全链路流程

详细测试矩阵见 [docs/测试与部署说明.md](docs/测试与部署说明.md)。

## 5. 项目结构

```text
campus-lost-and-found/
├─ app/
│  ├─ __init__.py          # 应用工厂、错误页、演示数据
│  ├─ extensions.py        # db / login / csrf
│  ├─ models.py            # User / Item / Claim / Notification
│  ├─ utils.py             # 通知、脱敏、图片保存
│  ├─ auth.py              # 注册 / 登录 / 退出
│  ├─ items.py             # 发布 / 搜索 / 详情 / 编辑 / 关闭
│  ├─ claims.py            # 认领申请 / 审核 / 取消
│  ├─ notifications.py     # 消息中心
│  ├─ admin.py             # 管理后台
│  ├─ templates/           # Jinja2 页面
│  └─ static/              # CSS 与上传图片目录
├─ tests/                  # pytest 测试
├─ docs/                   # 分工方案、数据库与接口说明
├─ .github/                # CI、PR 模板、Issue 模板
├─ run.py                  # 本地启动入口
├─ requirements.txt
└─ README.md
```

## 6. 核心数据与状态

- `users`：用户与角色（`user` / `admin`）
- `items`：失物/招领信息；状态 `open → pending → resolved / closed`
- `claims`：认领申请；状态 `pending → approved / rejected / cancelled`
- `notifications`：站内通知

规则：同一信息可以有多条待审核申请，但**只能有一个 `approved`**；通过一条申请时，其余待审核申请自动驳回，信息状态变为 `resolved`。

更多表结构和路由说明见 [docs/数据库与接口说明.md](docs/数据库与接口说明.md)。

## 7. 四组分工速览

| 组别 | 主责 | 主要文件 |
|---|---|---|
| 第 1 组 | 账号、权限、个人中心、用户管理 | `app/auth.py`、`app/templates/auth/` |
| 第 2 组 | 发布、检索、详情、图片 | `app/items.py`、`app/templates/items/` |
| 第 3 组 | 认领申请、审核、状态流转、通知 | `app/claims.py`、`app/notifications.py` |
| 第 4 组（组长所在组） | **最终整合与交付**、管理后台、测试、CI、部署、文档验收 | `app/admin.py`、`app/__init__.py`、`tests/`、`.github/`、`docs/` |

> 实际分组时每组 2 人：1 人偏后端/接口，1 人偏前端/页面与测试。组长在第 4 组，负责每日站会、跨组整合、合并 PR、最终验收与演示交付。

## 8. GitHub 协作流程

```bash
# 1. 拉取最新 main
git pull origin main

# 2. 从 main 建自己的分支
git checkout -b feat/item-search

# 3. 开发并提交
git add .
git commit -m "feat(item): add keyword search"

# 4. 推送分支
git push -u origin feat/item-search

# 5. 在 GitHub 创建 Pull Request，另一组 review 后合并
```

- 不要直接向 `main` 推送；所有改动走 PR。
- 每天至少合并一次到 `main`，避免最后一天集中集成。
- 不提交 `instance/`、`.env`、`app/static/uploads/` 下的真实图片。
- 提交信息格式：`feat(模块): ...` / `fix(模块): ...` / `docs: ...`。

## 9. 开发排期

- Day 1：仓库、环境、数据模型、登录注册、页面骨架
- Day 2：发布 + 首页列表 + 搜索筛选
- Day 3：详情 + 图片上传 + 认领申请
- Day 4：申请审核 + 通知 + 管理后台
- Day 5：页面联调、测试、修 Bug
- Day 6：全量回归、演示数据、文档、演示视频
- Day 7：缓冲、答辩彩排、提交

## 10. 许可

本项目使用 MIT License，详见 [LICENSE](LICENSE)。页面使用 Bootstrap 与 Bootstrap Icons（MIT），通过公开 CDN 引入。
