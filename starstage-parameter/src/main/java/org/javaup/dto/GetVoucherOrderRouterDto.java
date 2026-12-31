package org.javaup.dto;

import jakarta.validation.constraints.NotNull;
import lombok.Data;
import lombok.EqualsAndHashCode;

import java.io.Serial;
import java.io.Serializable;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 获取优惠券订单路由
 * @author: StarStage
 **/
@Data
@EqualsAndHashCode(callSuper = false)
public class GetVoucherOrderRouterDto implements Serializable {

    @Serial
    private static final long serialVersionUID = 1L;
    
    /**
     * 优惠券id
     */
    @NotNull
    private Long voucherId;
}
