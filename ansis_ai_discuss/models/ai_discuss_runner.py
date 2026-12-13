# -*- coding: utf-8 -*-
import logging
import re
import threading
import time

from markupsafe import Markup, escape

from odoo import _, api
from odoo.exceptions import UserError
from odoo.modules.registry import Registry

from odoo.addons.ansis_ai_base.models.ai_stream_engine import (
    parse_sse_frame,
    stream_turn_events,
)

_logger = logging.getLogger(__name__)

_CODE_BLOCK_RE = re.compile(r'```([a-zA-Z0-9_-]*)\n([\s\S]*?)```')
_INLINE_CODE_RE = re.compile(r'`([^`\n]+)`')
_BOLD_RE = re.compile(r'\*\*(.+?)\*\*')
_ITALIC_RE = re.compile(r'(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)')
_LINK_RE = re.compile(r'\[([^\]]+)\]\((https?://[^\s)]+)\)')


def _format_inline_markdown(escaped_line):
    """Apply inline formatting to already HTML-escaped text."""
    text = escaped_line
    text = _LINK_RE.sub(
        r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>',
        text,
    )
    text = _INLINE_CODE_RE.sub(r'<code class="px-1 rounded bg-light border">\1</code>', text)
    text = _BOLD_RE.sub(r'<strong>\1</strong>', text)
    text = _ITALIC_RE.sub(r'<em>\1</em>', text)
    return text


def render_discuss_markdown(markdown_text):
    """Safely convert Markdown text into clean Odoo Discuss HTML."""
    raw = (markdown_text or '').strip()
    if not raw:
        return Markup('')

    code_blocks = []

    def _stash_code(match):
        lang = escape(match.group(1) or '')
        code = escape(match.group(2).rstrip('\n'))
        token = f"@@ANSIS_CODE_BLOCK_{len(code_blocks)}@@"
        cls = f' class="language-{lang}"' if lang else ''
        code_blocks.append(
            f'<pre class="p-2 rounded bg-dark text-light small overflow-auto mb-2"><code{cls}>{code}</code></pre>'
        )
        return token

    stashed = _CODE_BLOCK_RE.sub(_stash_code, raw)
    parts = []
    list_mode = None

    def _close_list():
        nonlocal list_mode
        if list_mode == 'ul':
            parts.append('</ul>')
        elif list_mode == 'ol':
            parts.append('</ol>')
        list_mode = None

    for line in stashed.splitlines():
        stripped = line.strip()
        if stripped.startswith('@@ANSIS_CODE_BLOCK_') and stripped.endswith('@@'):
            _close_list()
            parts.append(stripped)
            continue

        if not stripped:
            _close_list()
            continue

        heading_match = re.match(r'^(#{1,4})\s+(.+)$', stripped)
        if heading_match:
            _close_list()
            level = min(len(heading_match.group(1)) + 2, 6)
            content = _format_inline_markdown(str(escape(heading_match.group(2))))
            parts.append(f'<h{level} class="mt-2 mb-1 fw-bold">{content}</h{level}>')
            continue

        ul_match = re.match(r'^[-*]\s+(.+)$', stripped)
        if ul_match:
            if list_mode != 'ul':
                _close_list()
                parts.append('<ul class="mb-2 ps-3">')
                list_mode = 'ul'
            content = _format_inline_markdown(str(escape(ul_match.group(1))))
            parts.append(f'<li>{content}</li>')
            continue

        ol_match = re.match(r'^\d+\.\s+(.+)$', stripped)
        if ol_match:
            if list_mode != 'ol':
                _close_list()
                parts.append('<ol class="mb-2 ps-3">')
                list_mode = 'ol'
            content = _format_inline_markdown(str(escape(ol_match.group(1))))
            parts.append(f'<li>{content}</li>')
            continue

        _close_list()
        content = _format_inline_markdown(str(escape(stripped)))
        parts.append(f'<p class="mb-1">{content}</p>')

    _close_list()
    html = '\n'.join(parts)
    for idx, block_html in enumerate(code_blocks):
        html = html.replace(f'@@ANSIS_CODE_BLOCK_{idx}@@', block_html)
    return Markup(html)


def get_or_open_dm_channel(env, human_user, agent_user):
    """Return a pinned 1:1 Discuss DM channel and active AI session for the user + agent."""
    if not agent_user or not agent_user.is_ai_agent or not agent_user.active:
        raise UserError(_("Selected AI Virtual Agent is inactive or invalid."))

    channel = env['discuss.channel'].with_user(human_user).channel_get(
        partners_to=[agent_user.partner_id.id],
        pin=True,
    )
    session = env['ai.agent.session'].search([
        ('channel_id', '=', channel.id),
        ('agent_id', '=', agent_user.id),
        ('state', '=', 'active'),
    ], order='id desc', limit=1)
    if not session:
        session = env['ai.agent.session'].create({
            'name': f"Discuss: {agent_user.name}",
            'user_id': human_user.id,
            'agent_id': agent_user.id,
            'channel_id': channel.id,
            'state': 'active',
        })
    return channel, session


def _push_bot_message_update(env, message_id, body_html=None, approval_id=None, approval_payload=None):
    """Update placeholder bot message body/approval and push live Store diff over Bus."""
    msg = env['mail.message'].sudo().browse(int(message_id)).exists()
    if not msg:
        return None
    write_vals = {}
    if body_html is not None:
        write_vals['body'] = Markup(body_html)
    if approval_id:
        write_vals['ai_approval_id'] = int(approval_id)
    if write_vals:
        msg.write(write_vals)

    store_vals = {
        'body': msg.body,
        'write_date': msg.write_date,
    }
    if approval_payload is not None:
        store_vals['ai_approval'] = approval_payload
    elif msg.ai_approval_id:
        store_vals['ai_approval'] = env['ai.workspace.adapter']._serialize_approval(msg.ai_approval_id)

    msg._bus_send_store(msg, store_vals)
    return msg


def _format_error_html(error_msg):
    safe_err = escape(error_msg or _('Unexpected agent error.'))
    lower = (error_msg or '').lower()
    if 'api key' in lower or 'llm provider' in lower or 'credential' in lower:
        return Markup(
            f'<div class="alert alert-warning mb-0 py-2 px-3 small">'
            f'<strong>AI Provider Key Needed:</strong> {safe_err}'
            f'<br/><span class="text-muted">Open <strong>AI Agents &rarr; My AI Settings</strong> '
            f'to save your personal BYOK key (Gemini, Ollama Cloud, OpenAI, or Claude), '
            f'or ask your administrator to configure a company provider key.</span>'
            f'</div>'
        )
    return Markup(
        f'<div class="alert alert-danger mb-0 py-2 px-3 small">'
        f'<strong>Agent Error:</strong> {safe_err}</div>'
    )


def run_discuss_turn_with_runner(
    with_env,
    channel_id,
    session_id,
    human_uid,
    agent_user_id,
    prompt_text='',
    attachment_ids=None,
    placeholder_msg_id=None,
    resume_only=False,
):
    """Execute one streaming agent turn and push live chunks into a Discuss mail.message."""
    if not placeholder_msg_id:
        def _create_placeholder(env):
            channel = env['discuss.channel'].sudo().browse(int(channel_id)).exists()
            agent = env['res.users'].sudo().browse(int(agent_user_id)).exists()
            if not channel or not agent:
                return None
            msg = channel.with_context(
                mail_create_nosubscribe=True,
                skip_discuss_ai_thread=True,
            ).message_post(
                body=Markup('<p class="text-muted mb-0"><em>Thinking&#8230;</em></p>'),
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
                author_id=agent.partner_id.id,
            )
            msg.write({'ai_session_id': int(session_id)})
            return msg.id

        placeholder_msg_id = with_env(_create_placeholder)

    if not placeholder_msg_id:
        return None

    text_chunks = []
    tool_status = []
    pending_approval = None
    last_flush_ts = time.time()
    last_flushed_len = 0
    saw_error = False

    def _build_streaming_html():
        sections = []
        if tool_status:
            status_line = ' &middot; '.join(str(escape(s)) for s in tool_status[-2:])
            sections.append(
                f'<p class="small text-muted mb-1"><em>{status_line}</em></p>'
            )
        combined = ''.join(text_chunks)
        if combined.strip():
            sections.append(str(render_discuss_markdown(combined)))
        elif not pending_approval:
            sections.append('<p class="text-muted mb-0"><em>Thinking&#8230;</em></p>')
        elif pending_approval:
            sections.append('<p class="text-muted mb-1"><em>Waiting for your approval below&#8230;</em></p>')
        return Markup('\n'.join(sections))

    for raw_frame in stream_turn_events(
        with_env=with_env,
        session_id=session_id,
        human_uid=human_uid,
        prompt_text=prompt_text,
        attachment_ids=attachment_ids,
        resume_only=resume_only,
    ):
        ev_name, payload = parse_sse_frame(raw_frame)

        if ev_name == 'token':
            chunk = payload.get('text') or ''
            if chunk:
                text_chunks.append(chunk)
                now = time.time()
                total_len = sum(len(c) for c in text_chunks)
                if (now - last_flush_ts >= 0.28) or (total_len - last_flushed_len >= 48):
                    html = _build_streaming_html()
                    with_env(lambda env, h=html: _push_bot_message_update(env, placeholder_msg_id, body_html=h))
                    last_flush_ts = now
                    last_flushed_len = total_len

        elif ev_name == 'tool_call':
            skill_label = payload.get('name') or 'tool'
            tool_status.append(f"Running {skill_label}...")
            html = _build_streaming_html()
            with_env(lambda env, h=html: _push_bot_message_update(env, placeholder_msg_id, body_html=h))
            last_flush_ts = time.time()

        elif ev_name == 'tool_result':
            skill_label = payload.get('name') or 'tool'
            ok = payload.get('ok', True)
            tool_status.append(f"{skill_label}: {'done' if ok else 'failed'}")

        elif ev_name == 'approval_required':
            pending_approval = payload.get('approval') or None
            if pending_approval and pending_approval.get('id'):
                html = _build_streaming_html()
                approval_id = pending_approval['id']
                with_env(
                    lambda env, h=html, aid=approval_id, ap=pending_approval: _push_bot_message_update(
                        env,
                        placeholder_msg_id,
                        body_html=h,
                        approval_id=aid,
                        approval_payload=ap,
                    )
                )

        elif ev_name == 'error':
            saw_error = True
            err_html = _format_error_html(payload.get('message'))
            with_env(lambda env, h=err_html: _push_bot_message_update(env, placeholder_msg_id, body_html=h))

        elif ev_name == 'done' and not saw_error:
            combined = ''.join(text_chunks).strip()
            final_approval = payload.get('approval') or pending_approval
            if combined:
                final_html = render_discuss_markdown(combined)
            elif final_approval:
                final_html = Markup('<p class="text-muted mb-1"><em>Action paused — your response is needed below.</em></p>')
            elif payload.get('interrupted'):
                final_html = Markup('<p class="text-muted mb-0"><em>Generation stopped.</em></p>')
            else:
                final_html = Markup('<p class="text-muted mb-0"><em>Completed.</em></p>')

            approval_id = final_approval.get('id') if final_approval else None
            with_env(
                lambda env, h=final_html, aid=approval_id, ap=final_approval: _push_bot_message_update(
                    env,
                    placeholder_msg_id,
                    body_html=h,
                    approval_id=aid,
                    approval_payload=ap,
                )
            )

    return placeholder_msg_id


def run_discuss_turn_async(
    dbname,
    uid,
    channel_id,
    session_id,
    agent_user_id,
    prompt_text='',
    attachment_ids=None,
    placeholder_msg_id=None,
    resume_only=False,
):
    """Run ``run_discuss_turn_with_runner`` using short-lived cursors in a daemon thread."""

    def _with_env(fn):
        with Registry(dbname).cursor() as cr:
            env = api.Environment(cr, uid, {'skip_discuss_ai_thread': True})
            res = fn(env)
            cr.commit()
            return res

    def _worker():
        try:
            run_discuss_turn_with_runner(
                with_env=_with_env,
                channel_id=channel_id,
                session_id=session_id,
                human_uid=uid,
                agent_user_id=agent_user_id,
                prompt_text=prompt_text,
                attachment_ids=attachment_ids,
                placeholder_msg_id=placeholder_msg_id,
                resume_only=resume_only,
            )
        except Exception as exc:
            _logger.error("Discuss AI streaming worker failed: %s", exc, exc_info=True)
            if placeholder_msg_id:
                try:
                    err_html = _format_error_html(str(exc))
                    _with_env(lambda env: _push_bot_message_update(env, placeholder_msg_id, body_html=err_html))
                except Exception:
                    _logger.exception("Failed to push error banner to Discuss message %s", placeholder_msg_id)

    thread = threading.Thread(
        target=_worker,
        name=f"ansis-ai-discuss-{session_id}",
        daemon=True,
    )
    thread.start()
    return thread
