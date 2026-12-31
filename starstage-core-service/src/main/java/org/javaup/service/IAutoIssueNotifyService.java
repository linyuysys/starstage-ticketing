package org.javaup.service;


/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 自动发券成功后的用户通知服务接口
 * @author: StarStage
 **/
public interface IAutoIssueNotifyService {
    
    void sendAutoIssueNotify(Long voucherId, Long userId, Long orderId);
}