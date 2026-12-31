package org.javaup.ratelimit.extension;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 限流场景
 * @author: StarStage
 **/
public enum RateLimitScene {
    /** 发令牌接口 */
    ISSUE_TOKEN,
    /** 下单（秒杀）接口 */
    SECKILL_ORDER
}