package org.javaup.model;

import lombok.Data;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: redis 中的记录日志信息
 * @author: StarStage
 **/
@Data
public class RedisTraceLogModel {

    private String logType;
    
    private Long ts;
    
    private String orderId;
    
    private String traceId;
    
    private String userId;
    
    private String voucherId;
    
    private Integer beforeQty;
    
    private Integer changeQty;
    
    private Integer afterQty;
}
