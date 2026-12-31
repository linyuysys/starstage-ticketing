package org.javaup.service;

import org.javaup.entity.RollbackFailureLog;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 回滚失败通知服务：用于发送短信/邮件告警（可插拔实现）。
 * @author: StarStage
 **/
public interface IRollbackAlertService {

    void sendRollbackAlert(RollbackFailureLog log);
}