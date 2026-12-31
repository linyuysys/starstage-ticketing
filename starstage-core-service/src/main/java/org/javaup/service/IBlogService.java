package org.javaup.service;

import org.javaup.dto.Result;
import org.javaup.entity.Blog;
import com.baomidou.mybatisplus.extension.service.IService;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 博客接口
 * @author: StarStage
 **/
public interface IBlogService extends IService<Blog> {

    Result queryHotBlog(Integer current);

    Result queryBlogById(Long id);

    Result likeBlog(Long id);

    Result queryBlogLikes(Long id);

    Result saveBlog(Blog blog);

    Result queryBlogOfFollow(Long max, Integer offset);

}
