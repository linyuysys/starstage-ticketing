package org.javaup.ratelimit.extension;

import org.javaup.enums.BaseCode;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 限流事件监听扩展点：用于对限流流程进行埋点/审计/告警等。
 * @author: StarStage
 **/
public interface RateLimitEventListener {

    /**
     * 脚本执行前回调（已计算出keys与参数）
     */
    void onBeforeExecute(RateLimitContext ctx);

    /**
     * 允许通过时回调
     */
    void onAllowed(RateLimitContext ctx);

    /**
     * 命中限流阻断时回调（区分 IP / 用户）
     */
    void onBlocked(RateLimitContext ctx, BaseCode reason);
}