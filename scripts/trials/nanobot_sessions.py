"""Public/synthetic session bundle operations using the pinned upstream SDK."""
import json,sys
from pathlib import Path
sys.path[:0]=['/candidate','/home/node/build/_vendor']
from nanobot.config.home import set_home_path
from nanobot.session.manager import SessionManager
set_home_path(Path('/tmp/nanobot-home'))
payload=json.loads(Path('/input/payload.txt').read_text())
workspace=Path('/tmp/agent-workspace');workspace.mkdir()
root=Path('/tmp/session-store')
manager=SessionManager(workspace,sessions_root=root)
key='cli:public-session';session=manager.get_or_create(key)
for message in payload['messages']:
    if message.get('role') not in {'user','assistant'} or not isinstance(message.get('content'),str):raise ValueError('MESSAGE_CONTRACT')
    session.add_message(message['role'],message['content'])
session.metadata.update(title=payload.get('title','Public research session'),goal_state={'status':'ACTIVE'})
manager.save(session,fsync=True)
# A new manager reads disk rather than the first client's in-memory object.
resumed=SessionManager(workspace,sessions_root=root)
loaded=resumed.get_existing(key)
branch=resumed.fork_session_before_user_index(key,'webui:public-branch',payload.get('fork_before_user_index',1))
deleted=resumed.delete_session('webui:public-branch')
still_present=SessionManager(workspace,sessions_root=root).get_existing(key)
output={'restored_messages':loaded.messages,'history':loaded.get_history(),'listed':resumed.list_sessions(),
    'branch_messages':branch.messages if branch else None,'branch_metadata':branch.metadata if branch else None,
    'branch_deleted':deleted,'original_preserved':still_present is not None and still_present.messages==session.messages,
    'scope':'Upstream durable JSONL session store, fresh-manager resume, fork boundary and independent deletion; no model/gateway/client/service integration'}
text=json.dumps(output,ensure_ascii=False)
if len(text.encode())>65536:raise ValueError('OUTPUT_BOUND')
Path('/output/result.json').write_text(text)
