# Copyright 2026 Hitachi Vantara. Licensed under the Apache License, Version 2.0.
"""Wait for a background (async) task quietly and report how long it took.

ansible.builtin.async_status with until/retries prints "FAILED - RETRYING" on every poll, which reads
as an error. This action polls the same job status itself and returns once, with the module's result
plus waited_s (seconds this task waited for it).
"""
from __future__ import absolute_import, division, print_function

__metaclass__ = type

import time

from ansible.plugins.action import ActionBase
from ansible.utils.vars import merge_hash

DOCUMENTATION = r"""
module: vsp_async_wait
short_description: Wait quietly for an async job
options:
  jid: {description: The ansible_job_id of the async task., type: str, required: true}
  timeout: {description: Seconds to wait before failing., type: int, default: 1800}
  interval: {description: Seconds between checks., type: float, default: 2}
"""


class ActionModule(ActionBase):
    _VALID_ARGS = frozenset(("jid", "timeout", "interval"))

    def run(self, tmp=None, task_vars=None):
        result = super(ActionModule, self).run(tmp, task_vars)
        args = self._task.args
        jid = str(args.get("jid") or "")
        timeout = int(args.get("timeout", 1800))
        interval = float(args.get("interval", 2))
        if not jid:
            return merge_hash(result, {"failed": True, "msg": "jid is required"})
        async_dir = self._remote_expand_user(self.get_shell_option("async_dir", default="~/.ansible_async"))
        start = time.time()
        while True:
            status = self._execute_module(module_name="ansible.legacy.async_status", task_vars=task_vars,
                                          module_args={"jid": jid, "mode": "status", "_async_dir": async_dir})
            if status.get("finished") or (status.get("failed") and not status.get("started")):
                break
            if time.time() - start > timeout:
                return merge_hash(result, {"failed": True, "msg": "gave up waiting after %d s" % timeout})
            time.sleep(interval)
        status.pop("started", None)
        status.pop("finished", None)
        status["waited_s"] = round(time.time() - start, 1)
        return merge_hash(result, status)
