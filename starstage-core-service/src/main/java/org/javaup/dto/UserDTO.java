package org.javaup.dto;

import lombok.Data;
/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 用户-入参
 * @author: StarStage
 **/
@Data
public class UserDTO {
    private Long id;
    private String nickName;
    private String icon;
}
