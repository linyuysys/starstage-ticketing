package org.javaup.exception;


import lombok.Data;
import lombok.EqualsAndHashCode;
import org.javaup.enums.BaseCode;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 业务异常
 * @author: StarStage
 **/
@EqualsAndHashCode(callSuper = true)
@Data
public class StarStageException extends BaseException {
	
	private Integer code;
	
	private String message;

	public StarStageException() {
		super();
	}

	public StarStageException(String message) {
		super(message);
	}
	
	public StarStageException(Integer code, String message) {
		super(message);
		this.code = code;
		this.message = message;
	}
	
	public StarStageException(BaseCode baseCode) {
		super(baseCode.getMsg());
		this.code = baseCode.getCode();
		this.message = baseCode.getMsg();
	}

	public StarStageException(Throwable cause) {
		super(cause);
	}

	public StarStageException(String message, Throwable cause) {
		super(message, cause);
		this.message = message;
	}
}
