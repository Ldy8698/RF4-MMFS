from pathlib import Path
p=Path(r'E:\RF4-Go-Project\RF4-OverloadFish_System\research\MOD-FRAMEWORK\mf3/rf4-candidate/session_runtime.py');s=p.read_text()
s=s.replace("if size>gate.LOG_LIMIT:terminal.set();raise RuntimeError('LOG_LIMIT')", """if size>gate.LOG_LIMIT-131072 and message.get('event') not in ('cleanup-step','cleanup-summary','stopped'):
    terminal.set();return
   if size>gate.LOG_LIMIT:terminal.set();return
   if output.closed:return""")
s=s.replace("sampling_window_seconds=10,production_identity_pass=False)","sampling_window_seconds=10,production_identity_pass=False,closing_events_not_delivered=event_queue.qsize())")
p.write_text(s)
