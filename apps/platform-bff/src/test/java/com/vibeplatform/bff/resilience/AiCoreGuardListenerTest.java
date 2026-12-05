package com.vibeplatform.bff.resilience;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;

class AiCoreGuardListenerTest {

    @Test
    void openListenerFiresOncePerTransitionAndSwallowsFailures() {
        AiCoreGuard guard = new AiCoreGuard("run", 4, 0, 2, 1_000, 1);
        AtomicInteger opened = new AtomicInteger();
        guard.setOpenListener(channel -> {
            assertThat(channel).isEqualTo("run");
            opened.incrementAndGet();
            throw new IllegalStateException("alert channel down");
        });

        guard.recordFailure();
        assertThat(opened.get()).isZero();
        guard.recordFailure();
        assertThat(opened.get()).isEqualTo(1);

        // 已经是 OPEN，重复失败不得重复告警。
        guard.recordFailure();
        assertThat(opened.get()).isEqualTo(1);
        assertThat(guard.snapshot()).containsEntry("state", "OPEN");
    }
}
