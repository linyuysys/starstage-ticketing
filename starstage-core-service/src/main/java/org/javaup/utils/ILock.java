package org.javaup.utils;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 锁-星幕票务普通版本使用
 * @author: StarStage
 **/
public interface ILock {

    /**
     * 尝试获取锁
     * @param timeoutSec 锁持有的超时时间，过期后自动释放
     * @return true代表获取锁成功; false代表获取锁失败
     */
    boolean tryLock(long timeoutSec);

    /**
     * 释放锁
     */
    void unlock();
}
