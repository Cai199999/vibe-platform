package com.vibeplatform.bff.archive;

import com.vibeplatform.bff.archive.ArchiveDtos.RetentionPolicy;
import com.vibeplatform.bff.archive.ArchiveDtos.RetentionResult;
import com.vibeplatform.bff.identity.TenantContext;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.List;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;

/**
 * 归档数据保留策略。
 *
 * <p>跨租户清理必须逐个切换 {@link TenantContext}，否则 V3 触发器会
 * 拒绝跨租户删除。单个租户失败只记录，不阻断其他租户。</p>
 */
@Service
public class RetentionService {

    private static final Logger log = LoggerFactory.getLogger(RetentionService.class);

    private final RunArchiveRepository repository;

    @Value("${vibe.retention.enabled:true}")
    private boolean enabled = true;

    @Value("${vibe.retention.run-days:90}")
    private int runDays = 90;

    @Value("${vibe.retention.approval-days:180}")
    private int approvalDays = 180;

    @Value("${vibe.retention.cron:0 30 3 * * *}")
    private String cron = "0 30 3 * * *";

    public RetentionService(RunArchiveRepository repository) {
        this.repository = repository;
    }

    public RetentionPolicy policy() {
        return new RetentionPolicy(enabled, runDays, approvalDays, cron);
    }

    @Scheduled(cron = "${vibe.retention.cron:0 30 3 * * *}")
    public void scheduledPurge() {
        RetentionResult result = purgeExpired();
        if (result.enabled() && (result.runsDeleted() > 0
                || result.approvalsDeleted() > 0
                || !result.errors().isEmpty())) {
            log.info("归档保留清理完成 tenants={} runs={} approvals={} errors={}",
                    result.tenants(), result.runsDeleted(), result.approvalsDeleted(),
                    result.errors().size());
        }
    }

    public RetentionResult purgeExpired() {
        Instant now = Instant.now();
        Instant runCutoff = now.minus(Math.max(1, runDays), ChronoUnit.DAYS);
        Instant approvalCutoff = now.minus(Math.max(1, approvalDays), ChronoUnit.DAYS);
        if (!enabled) {
            return new RetentionResult(
                    false, 0, 0, 0,
                    runCutoff.toString(), approvalCutoff.toString(), List.of());
        }

        List<String> tenants = repository.listTenantIds();
        int runsDeleted = 0;
        int approvalsDeleted = 0;
        List<String> errors = new ArrayList<>();
        String previous = TenantContext.current();
        try {
            for (String tenant : tenants) {
                try {
                    TenantContext.set(tenant);
                    runsDeleted += repository.deleteRunsBefore(tenant, runCutoff);
                    approvalsDeleted += repository.deleteApprovalsBefore(tenant, approvalCutoff);
                } catch (RuntimeException ex) {
                    errors.add(tenant + ": " + ex.getMessage());
                    log.warn("归档保留清理失败 tenant={} error={}", tenant, ex.getMessage());
                } finally {
                    restore(previous);
                }
            }
        } finally {
            restore(previous);
        }
        return new RetentionResult(
                true,
                tenants.size(),
                runsDeleted,
                approvalsDeleted,
                runCutoff.toString(),
                approvalCutoff.toString(),
                List.copyOf(errors)
        );
    }

    private static void restore(String previous) {
        if (previous == null) {
            TenantContext.clear();
        } else {
            TenantContext.set(previous);
        }
    }
}
