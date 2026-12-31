package org.javaup.dto;

import lombok.Data;

import java.util.List;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 滚动-结果
 * @author: StarStage
 **/
@Data
public class ScrollResult {
    private List<?> list;
    private Long minTime;
    private Integer offset;
}
