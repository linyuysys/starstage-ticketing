package org.javaup.service;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 令牌
 * @author: StarStage
 **/
public interface ISeckillAccessTokenService {
  
    boolean isEnabled();
 
    String issueAccessToken(Long voucherId, Long userId);
    
    boolean validateAndConsume(Long voucherId, Long userId, String token);
}