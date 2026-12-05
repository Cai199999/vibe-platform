#!/usr/bin/env python3
"""租户隔离数据库守卫生效验证（只读探针 + 可清理）。

通过 geo-mysql 容器执行真实 SQL：

  1. 以 tenant_rls_probe_a 写入一条探针项目；
  2. 以 tenant_rls_probe_b 查询：强制 tenant 谓词返回 0 行；
  3. 以 B 会话更新 / 删除 A 的行：被数据库触发器以 SQLSTATE 45000 拒绝；
  4. 以 B 会话插入 tenant_id=A 的行：同样被拒绝；
  5. 清理探针数据。

MySQL 8 没有原生 RLS，本脚本验证的是平台采用的 RLS 等价实现：
会话变量 + BEFORE INSERT/UPDATE/DELETE 触发器（见 V2__tenant_guard.sql）。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

TENANT_A = "tenant_rls_probe_a"
TENANT_B = "tenant_rls_probe_b"
PROJECT_ID = "proj_tenant_rls_probe"


def mysql(sql: str, *, container: str, database: str) -> tuple[int, str]:
    command = (
        f'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" --batch --raw '
        f"--skip-column-names {database}"
    )
    completed = subprocess.run(
        ["docker", "exec", "-i", container, "sh", "-c", command],
        input=sql,
        text=True,
        capture_output=True,
        check=False,
    )
    output = (completed.stdout or "") + (completed.stderr or "")
    return completed.returncode, output.strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", default="geo-mysql")
    parser.add_argument("--database", default="geo_ai_db")
    args = parser.parse_args()

    results: dict[str, object] = {
        "tenants": [TENANT_A, TENANT_B],
        "projectId": PROJECT_ID,
        "checks": {},
    }

    def run(label: str, sql: str) -> tuple[int, str]:
        code, output = mysql(sql, container=args.container, database=args.database)
        results["checks"][label] = {
            "ok": code == 0,
            "output": output.splitlines()[-1][:240] if output else "",
        }
        return code, output

    # 清理可能残留的探针行（上一轮异常中断）。
    run(
        "cleanup_before",
        f"SET @vibe_tenant_id='{TENANT_A}';\n"
        f"DELETE FROM projects WHERE id='{PROJECT_ID}' AND tenant_id='{TENANT_A}';",
    )

    code, _ = run(
        "same_tenant_insert",
        f"SET @vibe_tenant_id='{TENANT_A}';\n"
        f"INSERT INTO projects (id, tenant_id, owner_user_id, name, status) "
        f"VALUES ('{PROJECT_ID}','{TENANT_A}','','RLS probe','ACTIVE');",
    )
    if code != 0:
        print(json.dumps({**results, "ok": False}, ensure_ascii=False))
        return 1

    _, count_output = mysql(
        f"SET @vibe_tenant_id='{TENANT_B}';\n"
        f"SELECT COUNT(*) FROM projects "
        f"WHERE tenant_id=@vibe_tenant_id AND id='{PROJECT_ID}';",
        container=args.container,
        database=args.database,
    )
    count_lines = [
        line.strip()
        for line in count_output.splitlines()
        if line.strip() and not line.startswith("mysql: [Warning]")
    ]
    results["checks"]["cross_tenant_read"] = {
        "ok": count_lines[-1:] == ["0"],
        "output": count_lines[-1:] or [""],
    }

    code, output = run(
        "cross_tenant_update",
        f"SET @vibe_tenant_id='{TENANT_B}';\n"
        f"UPDATE projects SET name='hijacked' WHERE id='{PROJECT_ID}';",
    )
    update_blocked = code != 0 and "TENANT_GUARD" in output

    code, output = run(
        "cross_tenant_delete",
        f"SET @vibe_tenant_id='{TENANT_B}';\n"
        f"DELETE FROM projects WHERE id='{PROJECT_ID}';",
    )
    delete_blocked = code != 0 and "TENANT_GUARD" in output

    code, output = run(
        "cross_tenant_insert",
        f"SET @vibe_tenant_id='{TENANT_B}';\n"
        f"INSERT INTO projects (id, tenant_id, owner_user_id, name, status) "
        f"VALUES ('proj_tenant_rls_forbidden','{TENANT_A}','','forbidden','ACTIVE');",
    )
    insert_blocked = code != 0 and "TENANT_GUARD" in output

    run(
        "cleanup_after",
        f"SET @vibe_tenant_id='{TENANT_A}';\n"
        f"DELETE FROM projects WHERE id='{PROJECT_ID}' AND tenant_id='{TENANT_A}';",
    )

    blocked = update_blocked and delete_blocked and insert_blocked
    results["crossTenantBlocked"] = 1 if blocked else 0
    results["readIsolated"] = 1 if results["checks"]["cross_tenant_read"]["ok"] else 0
    results["ok"] = bool(blocked and results["checks"]["cross_tenant_read"]["ok"])
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0 if results["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
