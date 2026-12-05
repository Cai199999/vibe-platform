-- 租户隔离的数据库层守卫。
--
-- MySQL 8 没有原生 Row Level Security；这里用“会话变量 + 触发器”实现
-- RLS 等价约束：每次借出连接时由 TenantGuardJdbcTemplate 设置
-- `@vibe_tenant_id`，所有租户表的写入都必须与当前会话租户一致。
-- 读取隔离仍由仓储层的强制 tenant_id 谓词保证（见各 Repository）。
--
-- 违规写入会以 SQLSTATE 45000 / MESSAGE_TEXT 前缀 TENANT_GUARD 被拒绝；
-- BFF 全局异常边界捕获后写审计事件（含租户与失败原因）。

DROP TRIGGER IF EXISTS trg_projects_tenant_insert;
DROP TRIGGER IF EXISTS trg_projects_tenant_update;
DROP TRIGGER IF EXISTS trg_projects_tenant_delete;

CREATE TRIGGER trg_projects_tenant_insert BEFORE INSERT ON projects
FOR EACH ROW
BEGIN
  IF @vibe_tenant_id IS NULL OR NEW.tenant_id <> @vibe_tenant_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'TENANT_GUARD: projects insert tenant mismatch';
  END IF;
END;

CREATE TRIGGER trg_projects_tenant_update BEFORE UPDATE ON projects
FOR EACH ROW
BEGIN
  IF @vibe_tenant_id IS NULL
     OR OLD.tenant_id <> @vibe_tenant_id
     OR NEW.tenant_id <> OLD.tenant_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'TENANT_GUARD: projects update tenant mismatch';
  END IF;
END;

CREATE TRIGGER trg_projects_tenant_delete BEFORE DELETE ON projects
FOR EACH ROW
BEGIN
  IF @vibe_tenant_id IS NULL OR OLD.tenant_id <> @vibe_tenant_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'TENANT_GUARD: projects delete tenant mismatch';
  END IF;
END;

DROP TRIGGER IF EXISTS trg_project_contracts_tenant_insert;
DROP TRIGGER IF EXISTS trg_project_contracts_tenant_update;
DROP TRIGGER IF EXISTS trg_project_contracts_tenant_delete;

CREATE TRIGGER trg_project_contracts_tenant_insert BEFORE INSERT ON project_contracts
FOR EACH ROW
BEGIN
  IF @vibe_tenant_id IS NULL OR NEW.tenant_id <> @vibe_tenant_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'TENANT_GUARD: project_contracts insert tenant mismatch';
  END IF;
END;

CREATE TRIGGER trg_project_contracts_tenant_update BEFORE UPDATE ON project_contracts
FOR EACH ROW
BEGIN
  IF @vibe_tenant_id IS NULL
     OR OLD.tenant_id <> @vibe_tenant_id
     OR NEW.tenant_id <> OLD.tenant_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'TENANT_GUARD: project_contracts update tenant mismatch';
  END IF;
END;

CREATE TRIGGER trg_project_contracts_tenant_delete BEFORE DELETE ON project_contracts
FOR EACH ROW
BEGIN
  IF @vibe_tenant_id IS NULL OR OLD.tenant_id <> @vibe_tenant_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'TENANT_GUARD: project_contracts delete tenant mismatch';
  END IF;
END;

DROP TRIGGER IF EXISTS trg_project_source_tenant_insert;
DROP TRIGGER IF EXISTS trg_project_source_tenant_update;
DROP TRIGGER IF EXISTS trg_project_source_tenant_delete;

CREATE TRIGGER trg_project_source_tenant_insert BEFORE INSERT ON vibe_project_source
FOR EACH ROW
BEGIN
  IF @vibe_tenant_id IS NULL OR NEW.tenant_id <> @vibe_tenant_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'TENANT_GUARD: vibe_project_source insert tenant mismatch';
  END IF;
END;

CREATE TRIGGER trg_project_source_tenant_update BEFORE UPDATE ON vibe_project_source
FOR EACH ROW
BEGIN
  IF @vibe_tenant_id IS NULL
     OR OLD.tenant_id <> @vibe_tenant_id
     OR NEW.tenant_id <> OLD.tenant_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'TENANT_GUARD: vibe_project_source update tenant mismatch';
  END IF;
END;

CREATE TRIGGER trg_project_source_tenant_delete BEFORE DELETE ON vibe_project_source
FOR EACH ROW
BEGIN
  IF @vibe_tenant_id IS NULL OR OLD.tenant_id <> @vibe_tenant_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'TENANT_GUARD: vibe_project_source delete tenant mismatch';
  END IF;
END;

DROP TRIGGER IF EXISTS trg_project_source_file_tenant_insert;
DROP TRIGGER IF EXISTS trg_project_source_file_tenant_update;
DROP TRIGGER IF EXISTS trg_project_source_file_tenant_delete;

CREATE TRIGGER trg_project_source_file_tenant_insert BEFORE INSERT ON vibe_project_source_file
FOR EACH ROW
BEGIN
  IF @vibe_tenant_id IS NULL OR NEW.tenant_id <> @vibe_tenant_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'TENANT_GUARD: vibe_project_source_file insert tenant mismatch';
  END IF;
END;

CREATE TRIGGER trg_project_source_file_tenant_update BEFORE UPDATE ON vibe_project_source_file
FOR EACH ROW
BEGIN
  IF @vibe_tenant_id IS NULL
     OR OLD.tenant_id <> @vibe_tenant_id
     OR NEW.tenant_id <> OLD.tenant_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'TENANT_GUARD: vibe_project_source_file update tenant mismatch';
  END IF;
END;

CREATE TRIGGER trg_project_source_file_tenant_delete BEFORE DELETE ON vibe_project_source_file
FOR EACH ROW
BEGIN
  IF @vibe_tenant_id IS NULL OR OLD.tenant_id <> @vibe_tenant_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'TENANT_GUARD: vibe_project_source_file delete tenant mismatch';
  END IF;
END;
