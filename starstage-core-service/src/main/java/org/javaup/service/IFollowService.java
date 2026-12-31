package org.javaup.service;

import org.javaup.dto.Result;
import org.javaup.entity.Follow;
import com.baomidou.mybatisplus.extension.service.IService;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 关注接口
 * @author: StarStage
 **/
public interface IFollowService extends IService<Follow> {

    Result follow(Long followUserId, Boolean isFollow);

    Result isFollow(Long followUserId);

    Result followCommons(Long id);
}
