package org.javaup.core;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 延迟队列 消费者接口
 * @author: StarStage
 **/
public interface ConsumerTask {
    
    void execute(String content);
  
    String topic();
}
