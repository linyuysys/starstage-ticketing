package org.javaup.ratelimit.extension;

import org.javaup.enums.BaseCode;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 默认空实现
 * @author: StarStage
 **/
public class NoOpRateLimitPenaltyPolicy implements RateLimitPenaltyPolicy {
    @Override
    public void apply(RateLimitContext ctx, BaseCode reason) {
        // no-op
    }
}