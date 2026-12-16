# 学生项目管理系统 — 项目需求

## 1. 项目概述

开发「学生项目管理系统」，面向学生与教师两类用户，对学生课程项目的选题、分组、进度跟踪与成绩评定进行统一管理，实现项目信息管理的完整流程。

## 2. 功能需求

### 2.1 基础功能（必须实现）

1. **数据库初始化**：使用 SQLite 建立数据表，包含学生、项目、选题关系、任务、成绩五类实体，主键与外键约束设置合理。
2. **学生信息管理**：支持学生记录的增加、删除、修改与查询，并可按学号或姓名检索。
3. **项目信息管理**：支持项目记录的增加、删除、修改与查询，并可按项目名称或指导教师筛选。
4. **选题关联管理**：支持学生选题与教师分配，并校验项目名额与重复选题。
5. **数据展示**：以清晰、可读的格式展示各类数据，对空结果给出明确提示。
6. **基础统计**：至少实现两项统计，例如各项目参与人数、各班级学生人数或平均成绩。
7. **交互界面**：提供 Tkinter 桌面界面，完成上述全部功能，具备清晰的交互路径与基本布局设计。

### 2.2 扩展功能（选做）

- **用户登录与角色权限控制**：区分学生权限与教师权限。
- **进度跟踪**：任务状态在待办、进行中、已完成之间流转，并提供逾期提示。
- **成绩分析**：排名、最高分、最低分与分数分布统计，可用 matplotlib 绘制图表。
- **数据导入与导出**：支持 CSV 或 JSON 格式。
- **模糊检索**：按关键字匹配项目名称或学生姓名。
- **单元测试**：使用 pytest 覆盖核心业务逻辑。
- **输入校验与安全处理**：参数化查询，并校验输入数据的合法性。

> 优先完成全部基础功能；功能完整、运行稳定的基础实现，优先于功能零散、难以运行的实现。

## 3. 核心数据实体

| 实体 | 主要字段 | 说明 |
|---|---|---|
| 学生 | 学号、姓名、班级、电子邮箱、联系电话 | 学号为主键 |
| 项目 | 编号、名称、简介、指导教师、截止日期、名额 | 一个项目可由多名学生参与 |
| 选题关系 | 学号、项目编号、组内角色、加入时间 | 学生与项目之间的多对多关联 |
| 任务 | 编号、项目编号、任务名称、负责人、状态、截止日期 | 用于记录项目进度 |
| 成绩 | 项目编号、学号、分数、评语 | 教师评定的结果 |

## 4. 数据库设计

`schema.sql` 应包含以下五张表：

```sql
-- 学生表
CREATE TABLE IF NOT EXISTS students (
    student_id  TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    class_name  TEXT,
    email       TEXT,
    phone       TEXT
);

-- 项目表
CREATE TABLE IF NOT EXISTS projects (
    project_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    description TEXT,
    teacher     TEXT,
    deadline    TEXT,
    capacity    INTEGER DEFAULT 4
);

-- 选题关联表
CREATE TABLE IF NOT EXISTS enrollments (
    student_id  TEXT,
    project_id  INTEGER,
    role        TEXT DEFAULT 'member',
    joined_at   TEXT,
    PRIMARY KEY (student_id, project_id),
    FOREIGN KEY (student_id) REFERENCES students(student_id),
    FOREIGN KEY (project_id) REFERENCES projects(project_id)
);

-- 任务进度表
CREATE TABLE IF NOT EXISTS tasks (
    task_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER,
    title       TEXT NOT NULL,
    owner_id    TEXT,
    status      TEXT DEFAULT 'todo',
    due_date    TEXT,
    FOREIGN KEY (project_id) REFERENCES projects(project_id),
    FOREIGN KEY (owner_id)  REFERENCES students(student_id)
);

-- 成绩表
CREATE TABLE IF NOT EXISTS grades (
    project_id  INTEGER,
    student_id  TEXT,
    score       REAL,
    comment     TEXT,
    PRIMARY KEY (project_id, student_id),
    FOREIGN KEY (project_id) REFERENCES projects(project_id),
    FOREIGN KEY (student_id) REFERENCES students(student_id)
);
```

## 5. 技术栈

| 层次 | 方案 |
|---|---|
| 编程语言 | Python 3.10 及以上 |
| 数据库 | SQLite（`sqlite3` 标准库） |
| 界面 | Tkinter 桌面界面 |
| 数据可视化 | matplotlib、pandas（可选） |
| 测试 | pytest |
| 依赖管理 | `venv` + `requirements.txt` |
| 版本管理（选做） | Git（至少 3 次有实质内容的提交） |

## 6. 项目目录结构

```
student-project-manager/
├── main.py                   # 程序入口：启动界面并初始化数据库
├── config.py                 # 配置常量（如数据库文件路径）
├── database/
│   ├── db.py                 # 数据库连接与建表初始化
│   └── schema.sql            # 建表语句
├── models/                   # 数据模型：用类封装各实体
│   ├── student.py
│   ├── project.py
│   └── grade.py
├── services/                 # 业务逻辑层：增删改查、校验与统计
│   ├── student_service.py
│   ├── project_service.py
│   └── stats_service.py
├── ui/
│   └── gui.py                # Tkinter 界面
├── utils/                    # 工具函数：日期处理、输入校验
├── tests/
│   └── test_services.py      # 单元测试
├── requirements.txt
├── README.md
└── AI_LOG.md                 # 人工智能工具使用记录
```

**分层要求**：界面层负责交互，业务层负责业务规则与校验，数据层负责存储与读取。修改界面无须改动业务逻辑，调整业务规则亦无须改动数据表结构。

## 7. 代码规范

### 7.1 语法运用

- 正确运用数据类型（列表、字典、集合、元组）、流程控制、函数、类与对象、异常处理、文件读写与模块组织等基础语法要素。
- 函数正确使用位置参数、关键字参数、默认参数、返回值与变量作用域；类正确封装属性、方法与 `self`；合理组织包与模块；可运用列表推导式、`lambda`、f-string。
- 函数与变量使用 `snake_case`；关键函数具备类型注解与文档字符串；注释说明设计依据而非复述代码。
- 使用 `try/except/finally` 处理重复主键、无效输入、数据库锁定等异常；输入错误不应导致程序异常终止。
- 文件读写使用 `with open()`；配置常量（如数据库路径）统一由 `config.py` 管理。
- 仅使用 Python 标准库及 `requirements.txt` 中声明的第三方库。

### 7.2 算法实现

- 实现数据增删改查、查找、排序、统计等常用处理，合理选用数据结构（如列表与字典的取舍及效率差异）。
- 至少实现一种排序算法（如按学号或成绩排序），能说明其适用条件与时间复杂度级别。
- 数据库操作开启外键约束，SQL 一律使用参数化查询；程序关闭重启后原有数据仍然存在。

### 7.3 系统实现

- 遵循分层结构：界面层负责交互，业务层负责业务规则与校验，数据层负责存储与读取。
- 修改界面不改动业务逻辑，调整业务规则不改动数据表结构。
- 界面具备基本布局设计、列表数据对齐与清晰交互路径，不得把命令行输出简单搬入窗口。
- 对学号、分数等输入进行合法性校验，并给出明确的错误提示。

### 7.4 工具协作

- 每次改动完成后，提示用户对改动内容进行审查；用户审查后，记录审查记录（审查内容、发现的问题及处理结果）。
- 每次使用人工智能工具后，按第 8 节格式在 `AI_LOG.md` 中追加一条记录。

### 7.5 工程规范

- 规范命名、类型注解、注释撰写、单元测试、版本管理与文档编写。
- 至少编写三个单元测试用例，覆盖核心业务逻辑。
- `README.md` 应包含功能说明、运行环境、依赖安装、启动命令与目录结构。

## 8. AI_LOG.md 更新要求

- 项目根目录维护 `AI_LOG.md`，记录所有人工智能工具的使用过程。
- 每次使用人工智能工具（代码生成、错误排查、测试编写、文档整理）或更新代码后，必须同时在 `AI_LOG.md` 中按以下格式追加一条记录。
- 每条记录须包含六要素：所用工具、提示词原文、工具输出摘要、本人的审查与改动、改动理由、验证方式。

记录格式：

```markdown
## 记录 N —— <类型>

- 工具：<所用工具>
- 任务：<本次任务说明>
- 提示词：<提示词原文>
- 输出摘要：<工具输出摘要>
- 审查与改动：<本人的审查与改动>
- 改动理由：<修改原因>
- 验证方式：<验证方式>
```

记录类型：代码生成 / 错误排查 / 测试编写 / 文档整理。
