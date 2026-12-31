package org.javaup.service;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 对账执行 接口
 * @author: StarStage
 **/
public interface IReconciliationTaskService {
    
    void reconciliationTaskExecute();

    /**
     * 删除指定券的 Redis 库存键，触发按需重载。
     */
    void delRedisStock(Long voucherId);
}
