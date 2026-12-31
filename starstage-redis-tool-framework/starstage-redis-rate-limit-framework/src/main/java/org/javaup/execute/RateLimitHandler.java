package org.javaup.execute;
import org.javaup.ratelimit.extension.RateLimitScene;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 限流执行 接口
 * @author: StarStage
 **/
public interface RateLimitHandler {
   
    /**
     * 执行限流
     * @param voucherId 优惠券id
     * @param userId 用户id
     * @param scene 限流参数
     * */
    void execute(Long voucherId, Long userId, RateLimitScene scene);
}
