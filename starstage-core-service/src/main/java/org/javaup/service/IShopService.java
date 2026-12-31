package org.javaup.service;

import org.javaup.dto.Result;
import org.javaup.entity.Shop;
import com.baomidou.mybatisplus.extension.service.IService;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 商铺 接口
 * @author: StarStage
 **/
public interface IShopService extends IService<Shop> {

    Result saveShop(Shop shop);
    
    Result queryById(Long id);

    Result update(Shop shop);

    Result queryShopByType(Integer typeId, Integer current, Double x, Double y);
}
