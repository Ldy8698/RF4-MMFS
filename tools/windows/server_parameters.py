"""Schema for the supported GoServer startup fields and admin tunables."""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Field:
    label: str
    description: str
    default: object
    choices: tuple = ()
    limits: tuple = ()

    def validate(self,value):
        if self.choices:
            if type(value) is type(self.default) and value in self.choices:
                return value
            raise ValueError(f'{self.label}可选值为 {", ".join(map(str,self.choices))}')
        try:
            value = float(value)
        except (ValueError,TypeError):
            raise ValueError(f'{self.label}需要有效数字') from None
        low,high = self.limits
        if not isfinite(value) or not low<=value<=high:
            raise ValueError(f'{self.label}须在 {low} 至 {high} 之间')
        return value


HOT = {
    'bite_probability': Field('全局上鱼概率','0 至 1。钓场有单独规则时，以钓场规则为准。',1.0,limits=(0,1)),
    'bite_delay_scale': Field('全局咬钩延迟倍率','作用于按分布计算的等待时间。钓场可单独覆盖。',1.0,limits=(0.05,10)),
    'bite_delay_fixed': Field('全局固定咬钩延迟','单位秒。0 使用分布计算；正数切换到固定等待。钓场可单独覆盖。',0.0,limits=(0,600)),
    'fish_ecology_enabled': Field('鱼类生态规则','开启后使用现有生态规则计算鱼种分布。',False,choices=(False,True)),
}

RESTART = {
    'log.level': Field('日志级别','控制 Gateway 和 GameServer 进程的日志级别。','info',('debug','info','warn','error')),
    'log.format': Field('日志格式','控制服务端日志采用普通文本或结构化 JSON。','text',('text','json')),
    'game.keepalive_interval_sec': Field('主服世界时钟推送间隔','单位秒。过长可能使客户端断开，界面限制为 1 至 8 秒。',5.0,limits=(1,8)),
}


def effective_values(config):
    output = {}
    for key,spec in RESTART.items():
        group,name = key.split('.')
        output[key] = config.get(group,{}).get(name,spec.default)
    return output


def validate_startup(changes):
    if not isinstance(changes,dict) or set(changes)-RESTART.keys():
        raise ValueError('包含不支持的启动参数')
    return {key:RESTART[key].validate(value) for key,value in changes.items()}


def apply_startup(config, changes):
    for key,value in validate_startup(changes).items():
        group,name = key.split('.')
        config.setdefault(group,{})[name] = value

