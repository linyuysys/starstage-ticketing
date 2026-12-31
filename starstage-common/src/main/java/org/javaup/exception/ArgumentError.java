package org.javaup.exception;

import lombok.Data;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 参数错误
 * @author: StarStage
 **/
@Data
public class ArgumentError {
	
	private String argumentName;
	
	private String message;
}
