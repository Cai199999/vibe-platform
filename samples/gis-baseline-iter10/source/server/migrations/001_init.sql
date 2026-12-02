-- 001_init.sql · 由 DBACoder 根据《全栈实施契约》生成
-- contract: ctr_3b7a7e492953483d93ee
-- table: users
-- engine: mysql
-- 执行：node server/migrate.mjs（生产发布前必须执行）
-- 说明：迁移执行器会记录文件名与 checksum；禁止修改已发布的历史文件，
--       新增结构变更请创建 002_xxx.sql。

CREATE TABLE IF NOT EXISTS users (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  username VARCHAR(64) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('admin','inspector','viewer') NOT NULL DEFAULT 'viewer',
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uk_users_username (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS facility_points (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(128) NOT NULL,
  location_type VARCHAR(64),
  longitude DECIMAL(10,6) NOT NULL,
  latitude DECIMAL(10,6) NOT NULL,
  status ENUM('active','inactive','maintenance') NOT NULL DEFAULT 'active',
  created_by BIGINT UNSIGNED NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  KEY idx_facility_points_created_by (created_by),
  KEY idx_facility_points_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS inspection_tasks (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  facility_point_id BIGINT UNSIGNED NOT NULL,
  assignee_id BIGINT UNSIGNED NOT NULL,
  creator_id BIGINT UNSIGNED NOT NULL,
  status ENUM('pending','in_progress','completed','overdue') NOT NULL DEFAULT 'pending',
  scheduled_at TIMESTAMP NULL,
  completed_at TIMESTAMP NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  KEY idx_inspection_tasks_facility (facility_point_id),
  KEY idx_inspection_tasks_assignee (assignee_id),
  KEY idx_inspection_tasks_creator (creator_id),
  KEY idx_inspection_tasks_status (status),
  KEY idx_inspection_tasks_scheduled (scheduled_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS image_records (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  inspection_task_id BIGINT UNSIGNED NOT NULL,
  facility_point_id BIGINT UNSIGNED NOT NULL,
  uploaded_by BIGINT UNSIGNED NOT NULL,
  image_url VARCHAR(512) NOT NULL,
  caption TEXT,
  recorded_at TIMESTAMP NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_image_records_task (inspection_task_id),
  KEY idx_image_records_facility (facility_point_id),
  KEY idx_image_records_uploader (uploaded_by)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
