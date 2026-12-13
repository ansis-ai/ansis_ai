# -*- coding: utf-8 -*-
import base64
import io
import logging
from odoo import api, models

_logger = logging.getLogger(__name__)

INLINE_MAX_BYTES = 10 * 1024 * 1024  # 10 MB inline threshold

IMAGE_MIMES = {'image/png', 'image/jpeg', 'image/jpg', 'image/webp', 'image/gif'}
AUDIO_MIMES = {'audio/mpeg', 'audio/mp3', 'audio/wav', 'audio/ogg', 'audio/webm', 'audio/mp4', 'audio/aac'}
TEXT_MIMES = {'text/plain', 'text/csv', 'text/markdown', 'application/json', 'text/xml', 'application/xml'}


class AIGeminiFileBridge(models.AbstractModel):
    _name = 'ai.gemini.file.bridge'
    _description = 'Bridge Odoo ir.attachment records to Gemini Interactions Multimodal Content'

    @api.model
    def attachment_to_content_block(self, attachment, client=None):
        """
        Convert an ``ir.attachment`` into an Interactions API ContentParam dict.
        - Plain text / CSV <= 256 KB is forwarded inline as text context so models inspect tabular data cleanly.
        - Images / Audio / PDF <= 10 MB are encoded as inline base64 Content blocks.
        - Larger files (> 10 MB) are uploaded via ``client.files.upload`` when a client is supplied.
        """
        mime = (attachment.mimetype or 'application/octet-stream').split(';')[0].strip().lower()
        raw_bytes = attachment.raw or b''
        if not raw_bytes and attachment.datas:
            raw_bytes = base64.b64decode(attachment.datas)
        if not raw_bytes:
            return None

        if mime in TEXT_MIMES and len(raw_bytes) <= 256 * 1024:
            try:
                text_body = raw_bytes.decode('utf-8', errors='replace')
                return {
                    'type': 'text',
                    'text': f"[Attached file: {attachment.name} ({mime})]\n{text_body}",
                }
            except Exception:
                pass

        if mime in IMAGE_MIMES:
            content_type = 'image'
        elif mime in AUDIO_MIMES:
            content_type = 'audio'
        else:
            content_type = 'document'
            if mime == 'application/octet-stream':
                mime = 'application/pdf' if (attachment.name or '').lower().endswith('.pdf') else 'text/plain'

        if len(raw_bytes) <= INLINE_MAX_BYTES or client is None:
            b64_str = base64.b64encode(raw_bytes).decode('ascii')
            return {
                'type': content_type,
                'mime_type': mime,
                'data': b64_str,
            }

        try:
            file_obj = client.files.upload(
                file=io.BytesIO(raw_bytes),
                config={'mime_type': mime, 'display_name': attachment.name or 'attachment'},
            )
            return {
                'type': content_type,
                'mime_type': mime,
                'uri': file_obj.uri,
            }
        except Exception as e:
            _logger.warning("Gemini Files API upload failed for %s, falling back to inline: %s", attachment.name, e)
            b64_str = base64.b64encode(raw_bytes).decode('ascii')
            return {
                'type': content_type,
                'mime_type': mime,
                'data': b64_str,
            }
