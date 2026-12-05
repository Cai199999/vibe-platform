package com.vibeplatform.bff.identity;

/**
 * 租户表读取缺少 tenant_id 谓词；属于代码缺陷，不应被业务吞掉。
 */
public class TenantReadViolationException extends RuntimeException {

    private final String table;

    public TenantReadViolationException(String table) {
        super("TENANT_GUARD: read of " + table + " requires a tenant_id predicate");
        this.table = table;
    }

    public String table() {
        return table;
    }
}
