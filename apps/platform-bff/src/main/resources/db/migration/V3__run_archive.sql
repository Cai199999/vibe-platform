-- Run / 审批 / 指标持久化与保留策略。
--
-- 此前 Run 事件与指标只存在 BFF 内存和 Redis，进程重启后看板口径会丢失。
-- 这里把终态 Run 的汇总、HITL Diff 审批决策落到 MySQL，并按租户隔离：
--   * 写入由 TenantGuardJdbcTemplate + 触发器强制 tenant_id 一致；
--   * 读取由仓储的 tenant_id 谓词与 JDBC 读守卫共同约束；
--   * 过期数据由 RetentionService 按天清理（默认 Run 90 天、审批 180 天）。

CREATE TABLE IF NOT EXISTS vibe_run_archive (
  tenant_id VARCHAR(64) NOT NULL,
  run_id VARCHAR(128) NOT NULL,
  agent_id VARCHAR(64) NOT NULL,
  agent_name VARCHAR(128) NULL,
  status VARCHAR(32) NOT NULL,
  sandbox_id VARCHAR(128) NULL,
  started_at DATETIME(6) NULL,
  finished_at DATETIME(6) NULL,
  duration_ms BIGINT NOT NULL DEFAULT -1,
  input_tokens BIGINT NOT NULL DEFAULT 0,
  output_tokens BIGINT NOT NULL DEFAULT 0,
  cached_input_tokens BIGINT NOT NULL DEFAULT 0,
  usage_calls INT NOT NULL DEFAULT 0,
  cost_amount DECIMAL(18,6) NOT NULL DEFAULT 0,
  cost_currency VARCHAR(8) NOT NULL DEFAULT 'CNY',
  event_count INT NOT NULL DEFAULT 0,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
    ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (tenant_id, run_id),
  KEY idx_run_archive_finished (tenant_id, finished_at),
  KEY idx_run_archive_created (tenant_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS vibe_approval_archive (
  tenant_id VARCHAR(64) NOT NULL,
  run_id VARCHAR(128) NOT NULL,
  approval_id VARCHAR(128) NOT NULL,
  status VARCHAR(32) NOT NULL,
  decision VARCHAR(32) NULL,
  comment TEXT NULL,
  decided_at DATETIME(6) NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
    ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (tenant_id, run_id, approval_id),
  KEY idx_approval_archive_decided (tenant_id, decided_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

DROP TRIGGER IF EXISTS trg_run_archive_tenant_insert;
DROP TRIGGER IF EXISTS trg_run_archive_tenant_update;
DROP TRIGGER IF EXISTS trg_run_archive_tenant_delete;

CREATE TRIGGER trg_run_archive_tenant_insert BEFORE INSERT ON vibe_run_archive
FOR EACH ROW
BEGIN
  IF @vibe_tenant_id IS NULL OR NEW.tenant_id <> @vibe_tenant_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'TENANT_GUARD: vibe_run_archive insert tenant mismatch';
  END IF;
END;

CREATE TRIGGER trg_run_archive_tenant_update BEFORE UPDATE ON vibe_run_archive
FOR EACH ROW
BEGIN
  IF @vibe_tenant_id IS NULL
     OR OLD.tenant_id <> @vibe_tenant_id
     OR NEW.tenant_id <> OLD.tenant_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'TENANT_GUARD: vibe_run_archive update tenant mismatch';
  END IF;
END;

CREATE TRIGGER trg_run_archive_tenant_delete BEFORE DELETE ON vibe_run_archive
FOR EACH ROW
BEGIN
  IF @vibe_tenant_id IS NULL OR OLD.tenant_id <> @vibe_tenant_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'TENANT_GUARD: vibe_run_archive delete tenant mismatch';
  END IF;
END;

DROP TRIGGER IF EXISTS trg_approval_archive_tenant_insert;
DROP TRIGGER IF EXISTS trg_approval_archive_tenant_update;
DROP TRIGGER IF EXISTS trg_approval_archive_tenant_delete;

CREATE TRIGGER trg_approval_archive_tenant_insert BEFORE INSERT ON vibe_approval_archive
FOR EACH ROW
BEGIN
  IF @vibe_tenant_id IS NULL OR NEW.tenant_id <> @vibe_tenant_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'TENANT_GUARD: vibe_approval_archive insert tenant mismatch';
  END IF;
END;

CREATE TRIGGER trg_approval_archive_tenant_update BEFORE UPDATE ON vibe_approval_archive
FOR EACH ROW
BEGIN
  IF @vibe_tenant_id IS NULL
     OR OLD.tenant_id <> @vibe_tenant_id
     OR NEW.tenant_id <> OLD.tenant_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'TENANT_GUARD: vibe_approval_archive update tenant mismatch';
  END IF;
END;

CREATE TRIGGER trg_approval_archive_tenant_delete BEFORE DELETE ON vibe_approval_archive
FOR EACH ROW
BEGIN
  IF @vibe_tenant_id IS NULL OR OLD.tenant_id <> @vibe_tenant_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'TENANT_GUARD: vibe_approval_archive delete tenant mismatch';
  END IF;
END;
