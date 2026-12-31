package org.javaup.dto;

import lombok.Data;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 登录-入参
 * @author: StarStage
 **/
@Data
public class LoginFormDTO {
    private String phone;
    private String code;
    private String password;
}
