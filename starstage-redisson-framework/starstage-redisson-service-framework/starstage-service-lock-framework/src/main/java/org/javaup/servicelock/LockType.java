package org.javaup.servicelock;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 分布式锁 锁类型
 * @author: StarStage
 **/
public enum LockType {
    /**
     * 锁类型
     */
    Reentrant,
    
    Fair,
   
    Read,
    
    Write;

    LockType() {
    }

}
