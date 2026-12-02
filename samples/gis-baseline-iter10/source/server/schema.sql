-- 由 DBA Agent 根据《全栈实施契约》生成。
-- contract: ctr_3b7a7e492953483d93ee
-- table: users
-- 目标数据库: mysql（生产通过 DATABASE_URL 连接）
-- 说明：本文件是沙盒 SQLite 的预览建表语句；
-- 生产结构变更必须使用 server/migrations/*.sql，并由
-- `node server/migrate.mjs` 显式执行，禁止 Sequelize sync() 自动建表。

CREATE TABLE IF NOT EXISTS "users" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "username" TEXT,
  "password_hash" TEXT,
  "role" TEXT,
  "is_active" INTEGER,
  "created_at" TEXT,
  "updated_at" TEXT
);
CREATE TABLE IF NOT EXISTS "facility_points" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "name" TEXT,
  "location_type" TEXT,
  "longitude" REAL,
  "latitude" REAL,
  "status" TEXT,
  "created_by" INTEGER,
  "created_at" TEXT,
  "updated_at" TEXT
);
CREATE TABLE IF NOT EXISTS "inspection_tasks" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "facility_point_id" INTEGER,
  "assignee_id" INTEGER,
  "creator_id" INTEGER,
  "status" TEXT,
  "scheduled_at" TEXT,
  "completed_at" TEXT,
  "created_at" TEXT,
  "updated_at" TEXT
);
CREATE TABLE IF NOT EXISTS "image_records" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "inspection_task_id" INTEGER,
  "facility_point_id" INTEGER,
  "uploaded_by" INTEGER,
  "image_url" TEXT,
  "caption" TEXT,
  "recorded_at" TEXT,
  "created_at" TEXT
);
