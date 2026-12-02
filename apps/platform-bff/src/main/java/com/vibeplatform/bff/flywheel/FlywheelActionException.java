package com.vibeplatform.bff.flywheel;

/**
 * 飞轮状态机拒绝了操作（如未评测就审批、灰度指标越界）。
 *
 * <p>保留 AI Core 的 HTTP 状态与错误码，前端据此展示具体原因，而不是
 * 统一降级成 502。</p>
 */
public class FlywheelActionException extends RuntimeException {

    private final int status;
    private final String code;

    public FlywheelActionException(int status, String code, String message) {
        super(message);
        this.status = status;
        this.code = code;
    }

    public int status() {
        return status;
    }

    public String code() {
        return code;
    }
}
