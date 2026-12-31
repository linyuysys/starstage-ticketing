package org.javaup.toolkit;

import lombok.Data;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: workId和dataCenterId对象
 * @author: StarStage
 **/
@Data
public class WorkDataCenterId {

    private Long workId;
    
    private Long dataCenterId;
}
