package org.javaup.servicelock.info;


/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 策略
 * @author: StarStage
 **/
public enum LockTimeOutStrategy implements LockTimeOutHandler{
    /**
     * 快速失败
     * */
    FAIL(){
        @Override
        public void handler(String lockName) {
            String msg = String.format("%s请求频繁",lockName);
            throw new RuntimeException(msg);
        }
    }
}
