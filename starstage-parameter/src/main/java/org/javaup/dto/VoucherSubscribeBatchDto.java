package org.javaup.dto;

import jakarta.validation.constraints.NotNull;
import lombok.Data;
import lombok.EqualsAndHashCode;

import java.io.Serial;
import java.io.Serializable;
import java.util.List;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 优惠券订阅批量查询
 * @author: StarStage
 **/
@Data
@EqualsAndHashCode(callSuper = false)
public class VoucherSubscribeBatchDto implements Serializable {
    
    @Serial
    private static final long serialVersionUID = 1L;
    
    /**
     * 优惠券id集合
     * */
    @NotNull
    private List<Long> voucherIdList;
}
