package org.javaup.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import org.javaup.entity.Voucher;
import org.apache.ibatis.annotations.Param;

import java.util.List;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 优惠券 Mapper
 * @author: StarStage
 **/
public interface VoucherMapper extends BaseMapper<Voucher> {

    List<Voucher> queryVoucherOfShop(@Param("shopId") Long shopId);
}
