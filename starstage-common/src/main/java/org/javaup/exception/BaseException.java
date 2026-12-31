package org.javaup.exception;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 基础异常
 * @author: StarStage
 **/
public class BaseException extends RuntimeException{
	
	public BaseException() {
		
	}
	
	public BaseException(String message) {
		super(message);
	}
	
	public BaseException(Throwable cause) {
		super(cause);
	}
	
	public BaseException(String message, Throwable cause) {
		super(message, cause);
	}

	public BaseException(Integer code, String message, Throwable cause) {
		super(message, cause);
	}
}
