package org.javaup.service.impl;

import com.baomidou.mybatisplus.extension.service.impl.ServiceImpl;
import org.javaup.entity.RollbackFailureLog;
import org.javaup.mapper.RollbackFailureLogMapper;
import org.javaup.service.IRollbackFailureLogService;
import org.springframework.stereotype.Service;

/**
 * @program: 星幕票务 StarStage（演出票务与观演社区平台）
 * @description: 回滚失败日志 接口实现
 * @author: StarStage
 **/
@Service
public class RollbackFailureLogServiceImpl extends ServiceImpl<RollbackFailureLogMapper, RollbackFailureLog>
        implements IRollbackFailureLogService {
}