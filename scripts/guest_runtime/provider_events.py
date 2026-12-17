"""Sanitized typed Codex event provenance; local thread creation alone is not auth proof."""
import json


class Events:
    def __init__(self):
        self.threads=[];self.completed=False;self.response=False;self.command_ok=False;self.forbidden=False;self.failed=False

    def feed(self,raw):
        try:row=json.loads(raw)
        except (ValueError,UnicodeError):return
        if not isinstance(row,dict):return
        if row.get('type')=='thread.started':self.threads.append(row.get('thread_id'))
        if row.get('type')=='turn.completed':self.completed=True
        if row.get('type') in ('turn.failed','error'):self.failed=True
        item=row.get('item',{})
        if not isinstance(item,dict):return
        if item.get('type') in ('mcp_tool_call','web_search'):self.forbidden=True
        if row.get('type') in ('item.started','item.completed') and item.get('type') in ('agent_message','command_execution'):
            self.response=True
        if item.get('type')=='command_execution' and item.get('exit_code')==0:self.command_ok=True

    def receipt(self):
        sid=self.threads[0] if len(self.threads)==1 else None
        valid=isinstance(sid,str) and 0<len(sid)<=256 and all(ord(c)>=32 for c in sid)
        return dict(provider_session_id=sid if valid else None,provider_ok=bool(valid and self.response and not self.forbidden),
                    turn_completed=self.completed,provider_failed=self.failed,
                    command_executed=self.command_ok,forbidden_tools=self.forbidden)


def classify(result,control,budget=600):
    """Only normal completion or a protected fixed-budget deadline is grade eligible."""
    if (control.get('termination_verified') is not True or control.get('cgroup_empty') is not True
            or result.get('provider_ok') is not True or result.get('provider_failed') is True
            or result.get('forbidden_tools') is True or result.get('capture_limit') is True
            or not isinstance(result.get('provider_session_id'),str) or not result['provider_session_id'].strip()
            or control.get('systemd_result') in ('oom-kill','resources','signal','core-dump')
            or control.get('external_deadline')):
        return 'invalid'
    if budget==600 and control.get('systemd_result')=='timeout':return 'deadline'
    if control.get('systemd_result')!='success':return 'invalid'
    if result.get('worker_deadline') is True or result.get('exit_code')!=0:return 'invalid'
    return 'completed' if result.get('turn_completed') is True and result.get('passed') is True else 'invalid'
