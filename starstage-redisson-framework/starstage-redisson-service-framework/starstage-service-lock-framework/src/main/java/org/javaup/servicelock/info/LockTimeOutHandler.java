package org.javaup.servicelock.info;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 处理失败抽象
 * @author: StarStage
 **/
public interface LockTimeOutHandler {
    
    /**
     * 处理
     * @param lockName 锁名
     * */
    void handler(String lockName);
}
