# -*- coding: utf-8 -*-
import copy
import json
import logging
import time
import uuid

from google.adk.events import Event
from google.adk.memory import BaseMemoryService
from google.adk.memory.base_memory_service import MemoryEntry, SearchMemoryResponse
from google.adk.sessions import BaseSessionService, Session
from google.adk.sessions.base_session_service import ListSessionsResponse
from google.adk.tools import BaseTool
from google.genai import types

_logger = logging.getLogger(__name__)


def _safe_schema_dict(raw_schema):
    default_schema = {'type': 'object', 'properties': {}, 'required': []}
    if not raw_schema:
        return default_schema
    if isinstance(raw_schema, dict):
        parsed = dict(raw_schema)
    else:
        try:
            parsed = json.loads(raw_schema)
        except Exception:
            return default_schema
    if not isinstance(parsed, dict):
        return default_schema
    parsed.setdefault('type', 'object')
    parsed.setdefault('properties', {})
    return parsed


class OdooSessionService(BaseSessionService):
    """
    Odoo-backed ADK SessionService using short-lived ``with_env`` cursor blocks.

    Hydrates recent ``ai.agent.message`` rows on demand and holds in-turn state
    for ADK ``Runner.run_async()`` without leaving any PostgreSQL transaction open
    across async awaits.
    """

    def __init__(self, with_env, human_uid, agent_uid, history_limit=24, exclude_message_id=False, author_name='assistant'):
        self.with_env = with_env
        self.human_uid = int(human_uid)
        self.agent_uid = int(agent_uid)
        self.history_limit = int(history_limit or 24)
        self.exclude_message_id = int(exclude_message_id or 0)
        self.author_name = author_name or 'assistant'
        self._sessions = {}

    def _cache_key(self, app_name, user_id, session_id):
        return (str(app_name), str(user_id), str(session_id))

    def _hydrate_events_from_odoo(self, session_id):
        sid = int(session_id)

        def _load(env):
            domain = [('session_id', '=', sid)]
            if self.exclude_message_id:
                domain.append(('id', '!=', self.exclude_message_id))
            msgs = env['ai.agent.message'].search(domain, order='id desc', limit=self.history_limit)
            rows = []
            for m in reversed(msgs):
                tc_list = []
                if m.tool_calls_json:
                    try:
                        tc_list = json.loads(m.tool_calls_json) or []
                    except Exception:
                        tc_list = []
                rows.append({
                    'id': m.id,
                    'role': m.role,
                    'content': m.content or '',
                    'tool_call_id': m.tool_call_id or '',
                    'tool_calls': tc_list,
                    'approval_id': m.approval_id.id if m.approval_id else False,
                    'ts': m.create_date.timestamp() if m.create_date else time.time(),
                })
            return rows

        rows = self.with_env(_load)
        events = []
        call_name_by_id = {}
        for idx, row in enumerate(rows):
            role = row['role']
            text = row['content']
            if role == 'user':
                if not text:
                    continue
                ev = Event(
                    id=f"odoo_msg_{row['id']}",
                    invocation_id=f"hist_{row['id']}",
                    author='user',
                    timestamp=row['ts'],
                    content=types.Content(role='user', parts=[types.Part(text=text)]),
                )
                events.append(ev)
            elif role == 'assistant':
                parts = []
                if text:
                    parts.append(types.Part(text=text))
                for tc in row.get('tool_calls') or []:
                    fn = tc.get('function') or {}
                    fn_name = fn.get('name') or ''
                    tc_id = tc.get('id') or f"call_{row['id']}_{idx}"
                    if fn_name:
                        call_name_by_id[tc_id] = fn_name
                    raw_args = fn.get('arguments') or {}
                    if isinstance(raw_args, str):
                        try:
                            args_dict = json.loads(raw_args)
                        except Exception:
                            args_dict = {'raw': raw_args}
                    elif isinstance(raw_args, dict):
                        args_dict = raw_args
                    else:
                        args_dict = {}
                    if fn_name:
                        parts.append(types.Part(
                            function_call=types.FunctionCall(id=tc_id, name=fn_name, args=args_dict)
                        ))
                if not parts:
                    continue
                ev = Event(
                    id=f"odoo_msg_{row['id']}",
                    invocation_id=f"hist_{row['id']}",
                    author=self.author_name,
                    timestamp=row['ts'],
                    content=types.Content(role='model', parts=parts),
                )
                events.append(ev)
            elif role == 'tool':
                tc_id = row.get('tool_call_id') or ''
                fn_name = call_name_by_id.get(tc_id, 'odoo_tool')
                try:
                    resp_obj = json.loads(text) if text else {}
                except Exception:
                    resp_obj = {'result': text}
                if not isinstance(resp_obj, dict):
                    resp_obj = {'result': resp_obj}
                ev = Event(
                    id=f"odoo_msg_{row['id']}",
                    invocation_id=f"hist_{row['id']}",
                    author='tool',
                    timestamp=row['ts'],
                    content=types.Content(
                        role='user',
                        parts=[
                            types.Part(
                                function_response=types.FunctionResponse(
                                    id=tc_id or None,
                                    name=fn_name,
                                    response=resp_obj,
                                )
                            )
                        ],
                    ),
                )
                events.append(ev)
        return events

    async def create_session(self, *, app_name: str, user_id: str, state=None, session_id=None) -> Session:
        sid = str(session_id or uuid.uuid4().hex)
        events = self._hydrate_events_from_odoo(sid) if sid.isdigit() else []
        sess = Session(
            id=sid,
            app_name=app_name,
            user_id=str(user_id),
            state=dict(state or {}),
            events=events,
            last_update_time=time.time(),
        )
        self._sessions[self._cache_key(app_name, user_id, sid)] = sess
        return copy.deepcopy(sess)

    async def get_session(self, *, app_name: str, user_id: str, session_id: str, config=None):
        key = self._cache_key(app_name, user_id, session_id)
        sess = self._sessions.get(key)
        if sess is None and str(session_id).isdigit():
            events = self._hydrate_events_from_odoo(session_id)
            sess = Session(
                id=str(session_id),
                app_name=app_name,
                user_id=str(user_id),
                state={},
                events=events,
                last_update_time=time.time(),
            )
            self._sessions[key] = sess
        if sess is None:
            return None
        copied = copy.deepcopy(sess)
        if config and getattr(config, 'num_recent_events', None):
            copied.events = copied.events[-int(config.num_recent_events):]
        return copied

    async def list_sessions(self, *, app_name: str, user_id=None) -> ListSessionsResponse:
        sessions = [
            copy.deepcopy(s)
            for (a, u, _sid), s in self._sessions.items()
            if a == str(app_name) and (user_id is None or u == str(user_id))
        ]
        return ListSessionsResponse(sessions=sessions)

    async def delete_session(self, *, app_name: str, user_id: str, session_id: str) -> None:
        self._sessions.pop(self._cache_key(app_name, user_id, session_id), None)

    async def append_event(self, session: Session, event: Event) -> Event:
        if event.partial:
            return event
        event = await super().append_event(session=session, event=event)
        session.last_update_time = event.timestamp
        key = self._cache_key(session.app_name, session.user_id, session.id)
        stored = self._sessions.get(key)
        if stored is None:
            self._sessions[key] = copy.deepcopy(session)
        elif stored is not session:
            stored.events.append(copy.deepcopy(event))
            stored.last_update_time = event.timestamp
            if event.actions and event.actions.state_delta:
                deltas = self._extract_state_delta_safe(event.actions.state_delta)
                stored.state.update(deltas)
        return event

    @staticmethod
    def _extract_state_delta_safe(delta):
        return {
            k: v for k, v in (delta or {}).items()
            if isinstance(k, str) and not k.startswith('temp:')
        }


class OdooPgVectorMemoryService(BaseMemoryService):
    """
    ADK MemoryService backed by ``ai.agent.memory`` (1536-dim pgvector HNSW + fallback).
    """

    def __init__(self, with_env, human_uid, provider_id=False, limit=8):
        self.with_env = with_env
        self.human_uid = int(human_uid)
        self.provider_id = int(provider_id or 0)
        self.limit = int(limit or 8)

    async def add_session_to_memory(self, session: Session) -> None:
        # Explicit long-term memories are persisted in ai.agent.memory records.
        return None

    async def search_memory(self, *, app_name: str, user_id: str, query: str) -> SearchMemoryResponse:
        q = (query or '').strip()
        if not q:
            return SearchMemoryResponse(memories=[])

        def _query_db(env):
            target_uid = int(user_id) if str(user_id).isdigit() else self.human_uid
            human_user = env['res.users'].browse(target_uid).exists()
            if not human_user:
                return []
            prov = env['llm.provider'].sudo().browse(self.provider_id).exists() if self.provider_id else None
            recs = env['ai.agent.memory'].semantic_search(
                human_user,
                q,
                limit=self.limit,
                provider=prov,
            )
            return [
                {
                    'id': str(r.id),
                    'memory_type': r.memory_type or 'fact',
                    'key': r.key or '',
                    'value': r.value or '',
                    'importance': float(r.importance or 5.0),
                }
                for r in recs
            ]

        rows = self.with_env(_query_db)
        entries = [
            MemoryEntry(
                id=row['id'],
                author='memory',
                content=types.Content(
                    role='user',
                    parts=[types.Part(text=f"[{row['memory_type']}] {row['key']}: {row['value']}")],
                ),
                custom_metadata={
                    'key': row['key'],
                    'memory_type': row['memory_type'],
                    'importance': row['importance'],
                },
            )
            for row in rows
        ]
        return SearchMemoryResponse(memories=entries)


class OdooSkillTool(BaseTool):
    """Wrap an ``ai.skill`` record as a Google ADK ``BaseTool``."""

    def __init__(
        self,
        *,
        skill_id,
        code,
        name_label,
        description,
        input_schema,
        approval_required,
        skill_type,
        with_env,
        session_id,
        human_uid,
        agent_uid,
        turn_state,
    ):
        desc = description or name_label or code
        if approval_required:
            desc += " [NOTE: This tool requires human user approval before execution]."
        super().__init__(name=code, description=desc, title=name_label or code)
        self.skill_id = int(skill_id)
        self.skill_code = code
        self.skill_name = name_label or code
        self.input_schema_dict = _safe_schema_dict(input_schema)
        self.approval_required = bool(approval_required)
        self.skill_type = skill_type
        self.with_env = with_env
        self.session_id = int(session_id)
        self.human_uid = int(human_uid)
        self.agent_uid = int(agent_uid)
        self.turn_state = turn_state

    def _get_declaration(self) -> types.FunctionDeclaration:
        return types.FunctionDeclaration(
            name=self.name,
            description=self.description,
            parameters_json_schema=self.input_schema_dict,
        )

    async def run_async(self, *, args: dict, tool_context) -> dict:
        tc_id = getattr(tool_context, 'function_call_id', None) or f"adk_call_{uuid.uuid4().hex[:10]}"
        call_args = args if isinstance(args, dict) else {}

        def _exec(env):
            session = env['ai.agent.session'].browse(self.session_id)
            human_user = env['res.users'].browse(self.human_uid)
            agent_user = env['res.users'].browse(self.agent_uid)
            skill = env['ai.skill'].browse(self.skill_id).exists()
            if not skill:
                return {'paused': False, 'result': {'success': False, 'error': f"Skill '{self.name}' not found."}}

            res_dict = skill.with_context(current_tool_call_id=tc_id).execute(
                call_args,
                human_user=human_user,
                agent_user=agent_user,
                session=session,
            )
            if res_dict.get('approval_required') and res_dict.get('approval_id'):
                approval_id = int(res_dict['approval_id'])
                approval = env['ai.agent.approval'].browse(approval_id).exists()
                session.append_message(
                    role='assistant',
                    content='',
                    user_id=agent_user.id,
                    approval_id=approval_id,
                    metadata={'kind': 'needs_you', 'tool_call_id': tc_id, 'runtime': 'adk'},
                )
                serialized_app = env['ai.workspace.adapter']._serialize_approval(approval) if approval else None
                return {'paused': True, 'approval': serialized_app, 'result': res_dict}

            session.append_message(
                role='tool',
                content=json.dumps(res_dict, default=str),
                tool_call_id=tc_id,
                user_id=agent_user.id,
            )
            return {'paused': False, 'result': res_dict}

        out = self.with_env(_exec)
        if out.get('paused'):
            self.turn_state['paused_approval'] = out.get('approval')
            return out['result']

        self.turn_state['pending_sse'].append((
            'tool_result',
            {
                'tool_call_id': tc_id,
                'name': self.name,
                'result': out['result'],
            },
        ))
        return out['result']


class OdooMemorySearchTool(BaseTool):
    """Built-in ADK tool exposing pgvector ``OdooPgVectorMemoryService`` semantic search."""

    def __init__(self, *, memory_service: OdooPgVectorMemoryService, app_name: str, user_id: str, turn_state: dict):
        super().__init__(
            name='odoo_memory_search',
            description=(
                "Search the user's long-term semantic memory (pgvector) for prior facts, "
                "preferences, decisions, and policies matching a query."
            ),
            title='Semantic Memory Search',
        )
        self.memory_service = memory_service
        self.app_name = app_name
        self.user_id = str(user_id)
        self.turn_state = turn_state

    def _get_declaration(self) -> types.FunctionDeclaration:
        return types.FunctionDeclaration(
            name=self.name,
            description=self.description,
            parameters_json_schema={
                'type': 'object',
                'properties': {
                    'query': {
                        'type': 'string',
                        'description': 'Natural-language query to recall relevant user memories.',
                    },
                },
                'required': ['query'],
            },
        )

    async def run_async(self, *, args: dict, tool_context) -> dict:
        tc_id = getattr(tool_context, 'function_call_id', None) or f"adk_mem_{uuid.uuid4().hex[:8]}"
        query = (args or {}).get('query', '') if isinstance(args, dict) else str(args or '')
        resp = await self.memory_service.search_memory(
            app_name=self.app_name,
            user_id=self.user_id,
            query=query,
        )
        items = []
        for entry in resp.memories:
            text_parts = [p.text for p in (entry.content.parts or []) if getattr(p, 'text', None)]
            items.append({
                'id': entry.id,
                'text': '\n'.join(text_parts),
                'metadata': entry.custom_metadata or {},
            })
        res = {'success': True, 'count': len(items), 'memories': items}
        self.turn_state['pending_sse'].append((
            'tool_result',
            {'tool_call_id': tc_id, 'name': self.name, 'result': res},
        ))
        return res
