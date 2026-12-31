package org.javaup.util;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 分布式锁 方法类型执行 无返回值的业务
 * @author: StarStage
 **/
@FunctionalInterface
public interface TaskRun {
    
    /**
     * 执行任务
     * */
    void run();
}
