-- ============================================================
-- 学生项目管理系统 —— 数据库建表脚本（阶段 2 对齐版）
-- 数据库：SQLite 3
-- 表：students / projects / enrollments / tasks / grades
-- 说明：字段与 models 层实体一一对应
--      students.student_id  = 学号（业务主键）
--      projects.teacher     = 指导教师
--      projects.deadline    = 截止日期
--      enrollments.role     = 组内角色（组长 / 组员）
--      grades 以 (project_id, student_id) 唯一标识一条成绩
-- ============================================================

PRAGMA foreign_keys = ON;

-- ------------------------------------------------------------
-- 1. 学生表 students
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS students (
    student_id  TEXT    PRIMARY KEY,                        -- 学号（业务主键）
    name        TEXT    NOT NULL,                           -- 姓名
    class_name  TEXT    NOT NULL DEFAULT '',                -- 班级
    email       TEXT    NOT NULL DEFAULT '',                -- 邮箱
    phone       TEXT    NOT NULL DEFAULT '',                -- 联系电话
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ------------------------------------------------------------
-- 2. 项目表 projects（教师发布的项目 / 课题）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS projects (
    project_id  INTEGER PRIMARY KEY AUTOINCREMENT,          -- 项目编号（自增主键）
    title       TEXT    NOT NULL,                           -- 项目名称
    description TEXT    NOT NULL DEFAULT '',                -- 项目简介
    teacher     TEXT    NOT NULL,                           -- 指导教师
    deadline    TEXT    NOT NULL DEFAULT '',                -- 截止日期 YYYY-MM-DD
    capacity    INTEGER NOT NULL DEFAULT 0                  -- 名额，0 表示不限
                        CHECK (capacity >= 0),
    status      TEXT    NOT NULL DEFAULT '进行中'            -- 项目状态
                        CHECK (status IN ('未开始', '进行中', '已结束')),
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ------------------------------------------------------------
-- 3. 报名 / 选题表 enrollments（学生与项目的多对多关联）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS enrollments (
    enrollment_id  INTEGER PRIMARY KEY AUTOINCREMENT,       -- 报名编号（自增主键）
    student_id     TEXT    NOT NULL,                        -- 学号（外键 -> students）
    project_id     INTEGER NOT NULL,                        -- 项目编号（外键 -> projects）
    role           TEXT    NOT NULL DEFAULT '组员'           -- 组内角色
                           CHECK (role IN ('组长', '组员')),
    enroll_time    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (student_id) REFERENCES students (student_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY (project_id) REFERENCES projects (project_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    -- 同一学生不得重复选同一项目（数据库层兜底）
    UNIQUE (student_id, project_id)
);

-- ------------------------------------------------------------
-- 4. 任务表 tasks（项目下的具体任务）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tasks (
    task_id     INTEGER PRIMARY KEY AUTOINCREMENT,          -- 任务编号（自增主键）
    project_id  INTEGER NOT NULL,                           -- 所属项目（外键 -> projects）
    title       TEXT    NOT NULL,                           -- 任务标题
    description TEXT    NOT NULL DEFAULT '',                -- 任务详情
    assignee_id TEXT,                                       -- 负责人学号（可为空）
    deadline    TEXT    NOT NULL DEFAULT '',                -- 截止日期 YYYY-MM-DD
    status      TEXT    NOT NULL DEFAULT '未开始'
                        CHECK (status IN ('未开始', '进行中', '已完成')),
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (project_id) REFERENCES projects (project_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY (assignee_id) REFERENCES students (student_id)
        ON UPDATE CASCADE ON DELETE SET NULL
);

-- ------------------------------------------------------------
-- 5. 成绩表 grades（学生在某个项目中的成绩）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS grades (
    grade_id    INTEGER PRIMARY KEY AUTOINCREMENT,          -- 成绩编号（自增主键）
    project_id  INTEGER NOT NULL,                           -- 项目编号（外键 -> projects）
    student_id  TEXT    NOT NULL,                           -- 学号（外键 -> students）
    score       REAL    NOT NULL                            -- 分数
                        CHECK (score >= 0 AND score <= 100),
    comment     TEXT    NOT NULL DEFAULT '',                -- 教师评语
    graded_at   TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (project_id) REFERENCES projects (project_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY (student_id) REFERENCES students (student_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    -- 一个学生在同一个项目下只有一条成绩
    UNIQUE (project_id, student_id)
);

-- ------------------------------------------------------------
-- 索引：常用查询列
-- ------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_students_name        ON students (name);
CREATE INDEX IF NOT EXISTS idx_projects_teacher     ON projects (teacher);
CREATE INDEX IF NOT EXISTS idx_enrollments_student  ON enrollments (student_id);
CREATE INDEX IF NOT EXISTS idx_enrollments_project  ON enrollments (project_id);
CREATE INDEX IF NOT EXISTS idx_tasks_project        ON tasks (project_id);
CREATE INDEX IF NOT EXISTS idx_tasks_assignee       ON tasks (assignee_id);
CREATE INDEX IF NOT EXISTS idx_grades_student       ON grades (student_id);