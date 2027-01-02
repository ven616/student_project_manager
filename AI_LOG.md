# 人工智能工具使用记录（AI_LOG）

> 记录写作规范（依据 agent.md 第 8 节）：
> 每条记录标题固定为 `## 记录 N —— <类型>`，类型只能是 **代码生成 / 错误排查 / 测试编写 / 文档整理**；
> 六要素齐全：**工具、提示词原文、工具输出摘要、本人的审查与改动、改动理由、验证方式**（另附任务说明）。

---

## 记录 1 —— 代码生成

- 工具：WorkBuddy
- 任务：搭建项目骨架与数据库层，涉及 `config.py`、`database/schema.sql`、`database/db.py`、`main.py`、`requirements.txt`
- 提示词：我在做一个 Python 标准的《学生项目管理系统》课程项目，使用 sqlite3。请只用标准库搭建数据层：1）`config.py` 统一管理数据库与建表脚本路径，不硬编码；2）`schema.sql` 建立 students、projects、enrollments、tasks、grades 五张表，设置主键、外键、CHECK 约束与 UNIQUE 约束，外键采用级联更新/删除，并建常用查询索引；3）`db.py` 提供 `get_conn()`（开启外键约束与 Row 行工厂）、`init_db()` 与参数化查询工具函数，函数带类型注解与文档字符串；4）`main.py` 只做入口：初始化数据库后启动界面，不承载业务规则；5）`requirements.txt` 记录仅标准库、无第三方依赖。
- 输出摘要：生成了 config.py（BASE_DIR / DB_PATH / SCHEMA_PATH）、schema.sql（五张表、CHECK、UNIQUE、外键级联、索引）、db.py（DatabaseError 统一异常、get_conn、init_db、execute/fetch_one/fetch_all 参数化工具）、main.py 与 requirements.txt。
- 审查与改动：1）在 `db.py` 增加 `EXPECTED_SCHEMA` 与 `check_schema()`，在 init_db 建表前检测"旧库表存在但字段不匹配"的情况并给出明确提示，避免后续建索引报难懂的 `no such column`；2）`PRAGMA foreign_keys = ON` 必须对每个连接显式开启（SQLite 默认关闭），已写入 `get_conn`；3）`init_db` 依赖 `CREATE TABLE IF NOT EXISTS`，保证重复启动不重复建表、不清空已有数据。
- 改动理由：任务书要求数据库设计包含五类实体、主键与外键约束合理，且"关闭程序后重新启动原有数据仍然存在"。结构校验与显式外键是保证这两点的必要条件。
- 验证方式：连续启动 `python main.py` 两次，确认表未重复创建且数据保留；用 `PRAGMA table_info` 逐个核对五张表字段与 schema.sql 一致。

---

## 记录 2 —— 代码生成

- 工具：WorkBuddy
- 任务：生成实体模型、学生/项目业务服务与输入校验，涉及 `models/base.py`、`models/student.py`、`models/project.py`、`models/grade.py`、`services/student_service.py`、`services/project_service.py`、`utils/validators.py`
- 提示词：基于已有 `database/schema.sql`，请为系统编写模型层与业务层：1）models 用 dataclass 封装 Student、Project、Grade，提供 `from_row()` 与 `to_dict()`，空值安全转换；2）`student_service` 实现学生增删改查、按姓名模糊查询；3）`project_service` 实现项目增删改查、按项目名称/指导教师模糊筛选，以及 `join_project` 选题：依次校验学号合法、学生存在、未重复选题、项目名额（capacity=0 表示不限名额）；4）`utils/validators.py` 提供学号、姓名、分数（0~100）、名额、角色校验；5）所有写操作返回布尔值、区分 IntegrityError 与其它数据库错误并回滚；6）全部参数化查询、snake_case 命名、类型注解、文档字符串，只用标准库。
- 输出摘要：生成了 base.py 的行转字典与类型安全转换工具、三个实体 dataclass、student_service 的全套 CRUD 与学生查询、project_service 的项目 CRUD / search_projects / join_project / update_member_role / list_project_members，以及 validators 的校验函数集。
- 审查与改动：1）将 `join_project` 的重复选题校验放在名额校验之前，避免"名额已满"掩盖"已选过"的真实原因；2）`update_project` 收紧名额时检查不能小于当前已选人数；3）`update_project` 改用后台查询统计已选人数后再更新，防止绕过业务规则；4）在测试中发现 `student_service` 缺少 `add_student` 与 `get_student_by_id`，已补齐并保留 `get_student` 别名。
- 改动理由：任务书明确要求"选题关联管理需对项目名额与重复选题进行校验"，校验顺序影响用户能否得到准确提示；补齐缺失函数保证测试与界面能调用。
- 验证方式：运行 `python -m unittest tests.test_services`，名额已满、重复选题、重复学号、班级统计等用例全部通过；用 CLI 手工走通学生与项目增删改查。

---

## 记录 3 —— 代码生成

- 工具：WorkBuddy
- 任务：实现基础数据统计与命令行界面，涉及 `services/stats_service.py`、`ui/cli.py`、`services/__init__.py`、`models/__init__.py`
- 提示词：请为已有模型和服务的系统补充统计与命令行界面：1）`stats_service` 用 NamedTuple 返回结果，实现 `count_students_per_project`（各项目参与人数，没有选题的项目也列出并为 0）与 `class_statistics`（各班级学生人数与平均成绩，无成绩时平均分为空）；2）`ui/cli.py` 实现主菜单与子菜单（学生管理、项目管理、选题管理、数据统计），所有输入错误就地提示并返回上级，绝不抛异常；3）表格输出按中文显示宽度对齐；4）界面层不允许出现任何 SQL，只调用 services 层；5）只用标准库。
- 输出摘要：生成了 stats_service.py 的两个统计函数与 NamedTuple 结果类型，以及 cli.py 的菜单定义、输入辅助函数、中文宽度对齐表格、子菜单循环与异常兜底。
- 审查与改动：1）用 `unicodedata.east_asian_width` 计算显示宽度解决中英文混排表格错位；2）参与人数统计以 projects 左连接 enrollments，保证"未开张"的项目也能出现在结果中；3）`_submenu_loop` 捕获 Exception 记日志并提示，保证界面不崩；4）所有输入校验与格式化留在 service/validators，cli 只做输入与展示。
- 改动理由：任务书要求"数据展示清晰可读、空结果给出明确提示、界面具备基本输入校验且不因非法输入异常终止"。
- 验证方式：启动 `python main.py` 走通全部菜单路径，空表查询给出提示，非数字项目编号给出提示而不崩溃；3 个单元测试全部通过。

---

## 记录 4 —— 测试编写

- 工具：WorkBuddy
- 任务：编写初版单元测试并修复测试暴露的缺失函数，涉及 `tests/test_services.py`、`services/student_service.py`
- 提示词：请用 unittest 为项目编写 3 个测试用例：1）新增学生成功后可被按学号查到，重复学号返回 False；2）名额已满与重复选题时 `join_project` 返回 False；3）`count_students_per_project` 统计人数正确（验证无人参与的项目人数为 0）。使用 `':memory:'` 内存数据库并执行 `schema.sql` 建表，每个用例独立，不操作磁盘文件。若导入报错请定位问题。
- 输出摘要：生成了 `TestServices` 三个用例；测试导入时提示 `student_service` 缺少 `add_student`、`get_student_by_id` 等定义，需先补齐。
- 审查与改动：在 `student_service.py` 补齐 `add_student`、`get_student_by_id`（别名 `get_student`）等函数，确保重复学号捕获 IntegrityError 后返回 False 并回滚。
- 改动理由：测试是提交材料的核心证据之一；缺失函数导致测试无法导入，说明代码不完整，补齐后才能验证业务规则。
- 验证方式：`python -m unittest tests.test_services -v` 全部 OK；重新启动 `main.py` 确认 CLI 全流程可运行。

---

## 记录 5 —— 代码生成

- 工具：WorkBuddy
- 任务：补全成绩管理与项目/任务状态功能，涉及 `models/task.py`、`models/project.py`、`services/grade_service.py`、`services/task_service.py`、`services/stats_service.py`、`services/project_service.py`、`utils/validators.py`、`ui/cli.py`
- 提示词：我的学生项目管理系统数据库里已有 grades 表和 projects.status、tasks.status 字段，但模型层、业务层和 CLI 界面都没有贯通成绩和状态功能。请按分层架构补全：Project 模型增加 status 字段；新增 Task 模型含状态流转规则与逾期判断；新增 grade_service 实现成绩增删改查与录入校验（分数 0~100、学生须已选题）；新增 task_service 实现任务增删改查、状态流转与逾期提示；stats_service 增加成绩排名（同分并列）、最高/最低/平均分与分数分布；CLI 增加成绩管理和任务进度管理菜单。要求全部参数化查询、类型注解、文档字符串，不使用第三方库。
- 输出摘要：给出了各层完整实现。项目状态取值为未开始/进行中/已结束，任务状态为未开始/进行中/已完成；成绩排名用竞赛排名法；任务逾期由 SQL 粗筛加模型精确判断。
- 审查与改动：1）原方案把"已完成"设为终态无法流转，改为允许重开为"进行中"，符合任务书三态双向流转的要求；2）原任务服务把空负责人写成空串触发外键约束失败，改为写入 NULL，并同步处理 `database/seed.py`；3）CLI 打印成绩/任务列表的辅助函数原想用全局变量传递数据库连接，改为显式传入 `conn` 参数，保持分层清晰；4）补充 `set_project_status` 与 `count_projects_by_status`，使项目状态既能单独修改又能在统计中展示。
- 改动理由：保证成绩与状态功能从数据层到界面层全链路可用，符合任务书的校验、异常处理与工程规范要求。
- 验证方式：在内存数据库中构造 2 名学生、1 个项目、2 条选题，验证成绩越界/未选题/重复录入均被拒绝，排名与分布统计正确；验证项目状态与任务状态流转、非法状态被拒绝；验证逾期任务仅包含"未完成且过期"的记录。单元测试共 6 个用例全部通过。

---

## 记录 6 —— 错误排查

- 工具：WorkBuddy
- 任务：修复新增任务时的外键约束错误，涉及 `services/task_service.py`、`database/seed.py`
- 提示词：运行新增任务功能时报 `sqlite3.IntegrityError: FOREIGN KEY constraint failed`，任务的 assignee_id 允许为空但对应 students 表外键。请指出原因并给出最小修改方案，不要重写整个函数。
- 输出摘要：指出空字符串 "" 被当作外键值去匹配 students 表，表中不存在学号为空串的学生，导致约束失败；应把空串规范化为 NULL。
- 审查与改动：在 `add_task` 与 `update_task` 的参数绑定处将 `normalize_text(assignee_id) or None` 传入；`database/seed.py` 构造任务数据时同样把空负责人转为 None。校验函数 `_student_exists` 对空串仍返回 True（表示未分配合法），无需改动。
- 改动理由：NULL 是 SQL 中表示"无值"的正确方式，空串不是合法外键；最小改动避免影响其它校验逻辑。
- 验证方式：构造无负责人的任务成功新增，任务列表显示负责人为 "-"，逾期与状态流转功能正常；重新运行单元测试全部通过。

---

## 记录 7 —— 测试编写

- 工具：WorkBuddy
- 任务：为成绩、状态与逾期功能编写单元测试，涉及 `tests/test_services.py`
- 提示词：请为以下业务函数编写 unittest 测试用例，使用内存数据库 `':memory:'` 并执行 `schema.sql` 建表：`grade_service.add_grade` 的分数越界与未选题校验、`stats_service.grade_ranking` 的并列排名、`stats_service.score_distribution` 的分数段计数、`project_service.set_project_status`、`task_service.set_task_status` 的状态流转规则、`task_service.list_overdue_tasks` 的逾期判断（需传入固定参考日期便于测试）。要求用例独立、断言明确。
- 输出摘要：给出了新增测试类 `TestGradeAndStatus`，含 3 个用例，`setUp` 中准备公共数据，每个用例验证一项核心业务逻辑。
- 审查与改动：1）原用例断言分数段计数有误（把 90 分和 80 分都算进 80-89 段），核对分数段定义后改为分别断言 90-100 段 1 条、80-89 段 1 条；2）补充 `from datetime import date` 导入，供逾期用例传入固定参考日期；3）增加断言验证"同分并列"与"重复录入失败"等边界。
- 改动理由：测试用例是材料评审的核心证据之一，必须断言准确、可一键运行。
- 验证方式：`python -m unittest tests.test_services -v`，结果 Ran 6 tests OK。

---

## 记录 8 —— 文档整理

- 工具：WorkBuddy
- 任务：补全提交材料说明，涉及 `README.md`、`AI_LOG.md`
- 提示词：根据期末考核提交材料说明补全 README.md，要求包含功能说明、运行环境、依赖安装、启动命令、目录结构，并说明示例数据由程序脚本生成；补充项目说明书要求的算法与数据结构说明、SQL 执行链路说明两段；在 AI_LOG.md 中按六要素格式记录本次改动。
- 输出摘要：给出了完整 README，含六模块功能说明、分层结构图、关键算法说明与"录入成绩"的 SQL 执行链路说明；目录结构更新为补全后的文件清单。
- 审查与改动：核对 README 中的文件路径与实际代码一致；补充成绩/任务示例数据条数与逾期任务的说明，明确这些是程序生成数据；将 AI_LOG 由阶段总结升级为含六要素的规范记录。
- 改动理由：本次考核取消现场答辩，提交材料是评分主要依据，凡材料中找不到证据的内容按未实现处理。
- 验证方式：逐项对照提交材料说明的自查清单核对 README 章节完整性；确认文中命令（`python main.py`、`python database/seed.py`、`python -m unittest tests.test_services -v`）均可实际执行。

---

## 记录 9 —— 文档整理

- 工具：WorkBuddy
- 任务：按 agent.md 沉淀"每次执行"的规则、按格式规范 AI_LOG、更新 README 并初始化 Git 提交记录，涉及 `AI_LOG.md`、`README.md`、`.gitignore`、`.workbuddy/memory/MEMORY.md`
- 提示词：按照 agent.md 记录几条规则每次执行；按照格式更新那个 AI_LOG；更新 README；提交 git。
- 输出摘要：提炼 agent.md 的执行规则清单；把 AI_LOG 统一为 `## 记录 N —— <类型>` 格式并补齐六要素；更新 README 增加开发规范与版本管理章节；初始化 Git 仓库并按模块分次提交。
- 审查与改动：1）AI_LOG 记录标题由 `###` 调整为规范的 `## 记录 N —— <类型>`，早期阶段总结整理为记录 1~4 并补全六要素；2）新增 `.gitignore`，忽略 `__pycache__/`、`*.pyc`、`.idea/`、`.workbuddy/`，避免本机 IDE 配置与内部目录进入仓库；3）在仓库内配置本地提交身份，按"数据库与模型层 → 业务服务层 → 界面与测试 → 文档与示例数据"分次提交，提交信息写明实际改动；4）规则写入 `.workbuddy/memory/MEMORY.md` 作为后续每次执行的约束。
- 改动理由：agent.md 第 8 节要求每次使用 AI 或变更代码后按格式追加 AI_LOG；第 7.5 节与提交材料说明要求 Git 记录能看出做了什么；规则沉淀避免后续遗漏更新记录。
- 验证方式：`git log --oneline` 确认多次有实质内容的提交、`git status` 确认工作区干净；核对 AI_LOG 每条记录均包含六要素且类型属于四种允许类型；`python -m unittest tests.test_services` 仍全部通过。

---

## 记录 10 —— 文档整理

- 工具：WorkBuddy
- 任务：将本地 Git 仓库关联到 GitHub 远程仓库并推送，涉及 `.git/config`（远程 origin）、`README.md`、`AI_LOG.md`
- 提示词：可以创建完之后，拿那个链接给AI，他叫他帮你push，配置一下git 网站https://github.com/ven616/student_project_manager.git
- 输出摘要：添加远程 `origin` 指向 `https://github.com/ven616/student_project_manager.git`；`git push -u origin main` 推送成功，本地 `main` 建立对 `origin/main` 的跟踪。
- 审查与改动：1）推送前先 `ls-remote` 确认远程仓库可访问且为空仓库，避免远程已有内容导致冲突；2）用 `git ls-remote origin` 复核远程 `main` 已指向最新提交 `dbb3e50`；3）在 README 版本管理章节补充远程仓库地址与 `git push` 用法。
- 改动理由：提交材料说明要求有 Git 提交记录，推送到 GitHub 便于教师查看完整提交历史；README 写明远程地址方便后续协作。
- 验证方式：`git remote -v` 显示 origin 地址正确；`git status -sb` 显示 `## main...origin/main` 无落后提示；`git ls-remote origin` 返回与本地最新提交一致的 `refs/heads/main`。

---

## 记录 11 —— 代码生成

- 工具：WorkBuddy
- 任务：新增 Tkinter 图形交互界面并改造程序入口，涉及 `ui/gui.py`、`main.py`、`README.md`
- 提示词：再新增ui交互界面，并且同步上传到git仓库
- 输出摘要：新增 `ui/gui.py`：`App` 主窗口（顶部标题栏、左侧六个功能页导航、底部状态栏）与 `StudentsPage`、`ProjectsPage`、`EnrollPage`、`GradesPage`、`TasksPage`、`StatsPage` 六个页面；提供 `StudentDialog`、`ProjectDialog`、`ChoiceDialog`、`EnrollDialog`、`RoleDialog`、`GradeDialog`、`TaskDialog` 表单弹窗与 `TableDialog` 只读表格弹窗；`main.py` 默认启动图形界面，`--cli` 切换命令行界面，缺少 tkinter 时提示并自动降级到 CLI。
- 审查与改动：1）界面层只调用 `student_service` / `project_service` / `grade_service` / `task_service` / `stats_service` 与 `utils.validators`，未写任何 SQL；2）学号、成绩的“项目 + 学生”等主键字段在编辑时禁用，避免修改主键破坏外键关联；3）录入成绩时学生下拉框随所选项目动态刷新为该项目成员，防止给未选题学生打分；4）编辑任务时禁用项目与状态，状态仅能通过「流转状态」按 `TASK_STATUS_TRANSITIONS` 规则流转；5）任务表格用红色标注逾期行并设「逾期」列，统计页补充参与人数、班级统计、成绩排名、分数分布、项目状态、逾期任务六个选项卡；6）列表为空或筛选无结果时给出明确文字提示，删除前弹出确认框；7）补充 README 的功能说明、运行环境、启动命令、目录结构、分层结构与图形界面交互路径。
- 改动理由：`agent.md` 第 2.1 节第 7 条要求提供 Tkinter 桌面界面，第 7.3 节要求界面具备布局设计、输入校验与清晰交互路径且不得把命令行输出简单搬入窗口；原系统只有 CLI，本次补全图形界面并保留 CLI 以兼容无 Tk 环境。
- 验证方式：使用带 Tk 的 Python 3.14 运行 `ui/gui.py` 与 `main.py` 语法编译通过；用真实 `project.db` 加载六个页面均成功（学生 6、项目 5、成绩 9、任务 7、分数分布 9 条/平均 78.89/最高 95/最低 58、项目状态概览与逾期任务列表正常）；逐一构建 11 种表单弹窗无异常；默认 Python（无 tkinter）运行 `python main.py` 时自动提示并降级进入 CLI 主菜单；现有 6 个服务层测试仍全部通过。

---

## 记录 12 —— 测试编写

- 工具：WorkBuddy
- 任务：为图形界面编写冒烟测试，涉及 `tests/test_gui.py`
- 提示词：请为新增的 Tkinter 图形界面编写冒烟测试：使用内存数据库与示例数据创建主窗口，切换全部六个功能页并断言表格展示记录数；当运行环境没有 tkinter 或没有图形显示环境时自动跳过，保证不影响现有测试。
- 输出摘要：新增 `tests/test_gui.py`，包含 `TestGuiSmoke.test_pages_build_and_refresh` 一个用例：在内存数据库中写入 2 名学生、1 个项目、1 条选题、1 条成绩、1 条任务，创建 `App` 后逐页切换并断言各表格行数（学生 2、项目 1、选题 1、成绩 1、任务 1，统计页参与人数 1、排名 1、分数分布 5 段）。
- 审查与改动：1）用 `try/except` 包裹模块级 `import tkinter`，缺失时通过 `@unittest.skipUnless` 整类跳过，避免默认 Python 缺少 Tk 时整个测试模块导入失败；2）在 `setUp` 中捕获 `tk.TclError`（无图形显示环境）并调用 `skipTest`，同时关闭数据库连接；3）`tearDown` 中销毁窗口并关闭连接，保证用例独立、不操作磁盘数据库文件。
- 改动理由：图形界面是本系统的主要入口，需有可重复执行的回归测试验证页面与表格能正常构建刷新；同时测试必须能在无 Tk 的默认 Python 环境优雅跳过。
- 验证方式：`"/d/Program Files/Python3.14/python.exe" -m unittest tests.test_gui -v` → Ran 1 test OK；同解释器 `python -m unittest discover -s tests -v` → Ran 7 tests OK；默认 Python 运行 `discover -s tests` → Ran 7 tests OK（skipped=1）；`python -m unittest tests.test_services` → Ran 6 tests OK。

---

## 记录 13 —— 代码生成

- 工具：WorkBuddy
- 任务：在学生信息管理页补上删除按钮并保证其稳定可见，涉及 `ui/gui.py`、`README.md`
- 提示词：再补一个删除按钮，学生管理页加进去
- 输出摘要：`StudentsPage._build` 将原来的单行工具栏拆分为「筛选栏」（关键字、查询、重置）与「操作栏」（新增学生、修改、删除、刷新）两行；删除按钮保存为 `self.delete_button` 供测试与交互引用；`README.md` 图形界面交互路径补充两行布局说明。
- 审查与改动：1）排查发现删除按钮原本已在学生页工具栏中，但该行同时放了筛选框与 5 个按钮，总宽约 964px，窗口缩到最小尺寸 1000px 或系统放大字体/高 DPI 时「删除」「刷新」会被挤出可视区域而看不到——这正是用户感知为"没有删除按钮"的原因；2）按钮切到独立操作栏并置左，与项目管理页的「筛选栏 + 操作栏」布局保持一致；3）删除仍沿用 `messagebox.askyesno` 二次确认，确认后调用 `student_service.delete_student` 并刷新列表与状态栏；4）未改动任何 SQL 或业务规则，界面仍只调用 service 层。
- 改动理由：删除是学生管理页的基本操作，按钮必须始终可见可用；单行工具栏在最小窗口尺寸下存在裁剪隐患，拆行后布局在 1180x740 与 1000x640 两种尺寸下均不会裁剪。
- 验证方式：用带 Tk 的 Python 3.14 在真实 `project.db` 上检查「删除」按钮映射状态与坐标——默认 1180x740 与最小 1000x640 下均为 mapped=1、x=434~548（完全位于窗口内）；在内存数据库中选中记录后调用 `delete_button.invoke()`（确认框打桩返回 True），列表行数由 1 变为 0、`student_service.get_student` 返回 None、状态栏显示"已删除学生：T001。"；`python -m unittest discover -s tests` → Ran 7 tests OK。

---

## 记录 14 —— 文档整理

- 工具：WorkBuddy
- 任务：根据当前项目代码、配置与测试数据生成《学生项目管理系统_项目说明书.docx》及配套《测试数据执行清单.md》，并同步更新 README 目录结构，涉及 `学生项目管理系统_项目说明书.docx`、`测试数据执行清单.md`、`README.md`
- 提示词：根据当前项目文件夹中的代码、配置和测试数据，生成一份项目说明书并保存到该文件夹中。说明书需涵盖项目概述、核心功能、目录结构、运行依赖、启动与使用方式、配置说明、测试说明及注意事项。同时提供一份测试数据执行清单，明确运行测试数据所需的程序或脚本、执行顺序、每步的输入文件或参数、预期输出和结果验证方法，步骤需详细且可直接按序执行。
- 输出摘要：生成 14 章说明书（封面、目录、项目概述、核心功能、设计思路与系统架构、目录结构、运行依赖、启动与使用方式、配置说明、算法与数据结构说明、SQL 执行链路说明、测试说明、测试数据执行清单、注意事项、遇到的问题与解决办法、运行截图待补充、附录示例数据明细），共 20 张表格与 22 段代码块；另输出独立的 `测试数据执行清单.md`，包含步骤总览表与 12 个逐步可执行步骤（程序/脚本、输入参数、预期输出、验证方法）及异常处理表。
- 审查与改动：1）说明书内容全部核对自项目实际文件与实跑结果：五表记录数 6/5/12/7/9、成绩分布 9 条/平均 78.89/最高 95/最低 58、项目状态 1/3/1、逾期任务按 2027-01-02 为 4 条、CLI 统计表 5 行，均来自 database/seed.py、services/stats_service.py、project_service.py、task_service.py 与实跑输出；2）如实标注未实现的提高要求（登录与角色权限、CSV/JSON 导入导出）与未嵌入的运行截图（以【待填：运行截图】占位并列出建议拍摄清单）；3）执行清单中每条命令均在项目根目录实测（seed.py 幂等输出、unittest 7 项 OK、CLI 管道输入、统计复核脚本、新增-重启-查询-删除持久化验证），长命令注明适用终端；4）README 目录结构补充说明书与执行清单两项；5）文档经构建脚本契约检查通过（ok=true，仅长命令行提示 warning）并成功转换为 docx。
- 改动理由：提交材料说明要求项目说明书为 Word 或 PDF，须包含算法与数据结构说明、SQL 执行链路说明及问题与解决办法；同时需要可直接执行的测试数据清单便于评阅复现示例数据与统计结果。
- 验证方式：`build.py` 返回 ok=true（20 tables / 22 code blocks，仅有长行 warning 与 1 处待补充截图占位）；`deliver.py` 返回 success=true 并生成 `学生项目管理系统_项目说明书.docx`；执行清单中的 seed、记录数、unittest、CLI 统计与复核命令已逐条运行验证，结果与文档预期一致；`python -m unittest discover -s tests` 7 项 OK（默认无 Tk 解释器为 6 项通过 + 1 项跳过）。
