package org.javaup.utils;

import org.javaup.dto.UserDTO;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 用户持有器-星幕票务普通版本和plus版本使用
 * @author: StarStage
 **/
public class UserHolder {
    private static final ThreadLocal<UserDTO> TL = new ThreadLocal<>();

    public static void saveUser(UserDTO user){
        TL.set(user);
    }

    public static UserDTO getUser(){
        return TL.get();
    }

    public static void removeUser(){
        TL.remove();
    }
}
