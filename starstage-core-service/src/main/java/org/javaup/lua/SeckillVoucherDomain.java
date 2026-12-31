package org.javaup.lua;

import lombok.Data;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: lua秒杀返回数据
 * @author: StarStage
 **/
@Data
public class SeckillVoucherDomain {

    private Integer code;
    
    private Integer beforeQty;
    
    private Integer deductQty;
    
    private Integer afterQty;

}
