package org.javaup.utils;

import lombok.Data;

import java.time.LocalDateTime;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: redis数据
 * @author: StarStage
 **/
@Data
public class RedisData {
    private LocalDateTime expireTime;
    private Object data;
}
