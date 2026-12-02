package com.vibeplatform.bff.flywheel;

/** AI Core 飞轮接口不可用；由 AdminExceptionHandler 映射为 502。 */
public class FlywheelUnavailableException extends RuntimeException {

    public FlywheelUnavailableException(String message, Throwable cause) {
        super(message, cause);
    }
}
