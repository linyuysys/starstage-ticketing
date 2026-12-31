package org.javaup.lockinfo;

import org.aspectj.lang.JoinPoint;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 锁信息抽象
 * @author: StarStage
 **/
public interface LockInfoHandle {
   
    String getLockName(JoinPoint joinPoint, String name, String[] keys);
    
    String simpleGetLockName(String name,String[] keys);
}
