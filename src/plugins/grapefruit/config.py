from typing import Any
from pydantic import BaseModel

class GrapeConfigInfo(BaseModel):
    # 自动处理群申请
    toggle_check_group_request: str = "(boolean) 启用群请求检查"
    limit_entry_level: str = "(integer) 最小进群等级"
    limit_entry_comment: str = "(string) 群验证消息（使用正则表达式，如'.*HanShuo.*'表示包含'HanShuo'的验证消息，空表示不设要求）"
    message_reject_level: str = "(string) 不满足等级要求时发送的拒绝原因"
    message_reject_comment: str = "(string) 不满足验证消息要求时发送的拒绝原因"
    toggle_auto_pass: str = "(boolean) 直接接受满足上述要求的所有群请求"
    # 登录保护日志
    message_keepalive_to: str = "(string) 将保活日志发送给目标QQ号（使用self指代自己）"
    # 签到
    toggle_enable_signin: str = "(boolean) 是否开启签到系统"
    toggle_sign_to_me: str = "(string) 在群里签到时，是否需要 @机器人"
    message_signin_failed: str = "(message/string) 签到成功时发送的消息体，详情见OneBot v11标准，可在纯文本字段中使用{{points/total_points/total_days/continuous_days}}变量"
    message_signin_success: str = "(message/string) 签到失败（今日已签）时发送的消息体，可在纯文本字段中使用{{total_points/total_days/continuous_days}}变量"
    # 定时消息

class GrapeConfig(BaseModel):
    # 自动处理群申请
    toggle_check_group_request: bool = True
    limit_entry_level: int = 16
    limit_entry_comment: str = ""
    message_reject_level: str = "[auto]请开启QQ等级展示并达到等级要求"
    message_reject_comment: str = "[auto]请输入正确的验证消息"
    toggle_auto_pass: bool = False
    # 登录保活日志
    message_keepalive_to: str = "self"
    # 签到
    toggle_enable_signin: bool = True
    toggle_sign_to_me: bool = True
    message_signin_success: list[dict[str, Any]] | str = "签到成功! 获取{{ points }}点"
    message_signin_failed: list[dict[str, Any]] | str = "今日已签! 总计点数{{ total_points }}，连续签到{{ continuous_days }}天, 总计签到{{ total_days }}天"
    # 定时消息 

class Config(BaseModel):
    grapefruit: GrapeConfig = GrapeConfig()
