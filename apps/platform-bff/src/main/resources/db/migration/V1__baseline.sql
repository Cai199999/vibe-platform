-- vibe-platform BFF 基线 schema。
--
-- 历史版本由各 Repository 在启动时 CREATE TABLE IF NOT EXISTS；
-- 这里用同一份定义纳入 Flyway 版本管理。baseline-version=0 保证
-- 已有库会执行 V1（IF NOT EXISTS 幂等），空库也会得到完整结构。

CREATE TABLE IF NOT EXISTS projects (
  id VARCHAR(64) NOT NULL,
  tenant_id VARCHAR(64) NOT NULL,
  owner_user_id VARCHAR(64) NULL,
  name VARCHAR(200) NOT NULL,
  app_type VARCHAR(64) NULL,
  framework VARCHAR(64) NULL,
  build_tool VARCHAR(64) NULL,
  source_mode VARCHAR(32) NULL,
  status VARCHAR(32) NOT NULL DEFAULT 'ACTIVE',
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
    ON UPDATE CURRENT_TIMESTAMP(6),
  deleted_at DATETIME(6) NULL,
  PRIMARY KEY (id),
  KEY idx_projects_tenant_updated (tenant_id, updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS project_contracts (
  id CHAR(26) NOT NULL,
  tenant_id VARCHAR(64) NOT NULL,
  project_id VARCHAR(64) NOT NULL,
  contract_id VARCHAR(128) NOT NULL,
  status VARCHAR(32) NOT NULL DEFAULT 'CONFIRMED',
  payload JSON NOT NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
    ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uk_project_contract (tenant_id, contract_id),
  KEY idx_project_contracts_project (tenant_id, project_id, updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS vibe_project_source (
  tenant_id VARCHAR(64) NOT NULL,
  project_id VARCHAR(64) NOT NULL,
  project_name VARCHAR(200) NULL,
  entry_file VARCHAR(255) NOT NULL,
  source_name VARCHAR(255) NULL,
  file_count INT NOT NULL,
  total_bytes BIGINT NOT NULL,
  content_hash CHAR(64) NOT NULL,
  revision INT NOT NULL,
  object_prefix VARCHAR(512) NOT NULL,
  created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
    ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (tenant_id, project_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS vibe_project_source_file (
  tenant_id VARCHAR(64) NOT NULL,
  project_id VARCHAR(64) NOT NULL,
  path VARCHAR(512) NOT NULL,
  size_bytes BIGINT NOT NULL,
  content_hash CHAR(64) NOT NULL,
  object_key VARCHAR(1024) NOT NULL,
  PRIMARY KEY (tenant_id, project_id, path)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS vibe_audit_event (
  id BIGINT NOT NULL AUTO_INCREMENT,
  tenant_id VARCHAR(64) NOT NULL,
  trace_id VARCHAR(128) NULL,
  actor VARCHAR(128) NULL,
  method VARCHAR(16) NOT NULL,
  path VARCHAR(512) NOT NULL,
  status INT NOT NULL,
  detail TEXT NULL,
  created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  KEY idx_audit_tenant_created (tenant_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
