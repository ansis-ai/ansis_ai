# -*- coding: utf-8 -*-
import base64
import json
import logging
import math
from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class AIKnowledgeCollection(models.Model):
    _name = 'ai.knowledge.collection'
    _description = 'AI Knowledge Base Collection'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'

    name = fields.Char(string="Collection Name", required=True, tracking=True)
    code = fields.Char(string="Collection Code", required=True, index=True, tracking=True)
    description = fields.Text(string="Description", help="Summary of contents (e.g. Sales Playbook, Return Policies).")
    
    chunk_ids = fields.One2many('ai.knowledge.chunk', 'collection_id', string="Knowledge Chunks")
    chunk_count = fields.Integer(string="Chunks Count", compute='_compute_chunk_count')
    
    provider_id = fields.Many2one(
        'llm.provider',
        string="Embedding Provider",
        help="Provider used to compute vector embeddings for this collection."
    )
    active = fields.Boolean(default=True, tracking=True)

    _sql_constraints = [
        ('code_unique', 'unique(code)', 'Collection code must be unique!'),
    ]

    @api.depends('chunk_ids')
    def _compute_chunk_count(self):
        for rec in self:
            rec.chunk_count = len(rec.chunk_ids)

    def action_generate_all_embeddings(self):
        """Enqueue embedding generation for all chunks in this collection."""
        for rec in self:
            for chunk in rec.chunk_ids:
                chunk.with_delay().generate_embedding_job()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Embedding Generation Enqueued"),
                'message': _("Embedding jobs enqueued for collection '%s'.") % self.name,
                'type': 'info',
                'sticky': False,
            }
        }

    def action_import_from_attachments(self):
        """
        Import knowledge chunks directly from standard Odoo ir.attachment files attached to this record.
        """
        self.ensure_one()
        attachments = self.env['ir.attachment'].search([
            ('res_model', '=', self._name),
            ('res_id', '=', self.id),
        ])

        if not attachments:
            raise UserError(_("No documents attached to this collection. Upload files via the Chatter attachment button first."))

        created_chunks = 0
        for att in attachments:
            if not att.datas:
                continue
            try:
                raw_bytes = base64.b64decode(att.datas)
                # Attempt decoding text
                text_content = ""
                for encoding in ('utf-8', 'latin-1', 'cp1252'):
                    try:
                        text_content = raw_bytes.decode(encoding)
                        break
                    except UnicodeDecodeError:
                        continue

                if not text_content or len(text_content.strip()) < 10:
                    continue

                # Create chunk
                self.env['ai.knowledge.chunk'].create({
                    'collection_id': self.id,
                    'title': att.name,
                    'content': text_content,
                    'source_reference': f"Attachment: {att.name}",
                    'metadata_json': json.dumps({'attachment_id': att.id, 'mimetype': att.mimetype}),
                })
                created_chunks += 1
            except Exception as e:
                _logger.warning("Could not extract text from attachment %s: %s", att.name, e)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Import Completed"),
                'message': _("Successfully imported %s knowledge chunks from attachments.") % created_chunks,
                'type': 'success',
                'sticky': False,
            }
        }


class AIKnowledgeChunk(models.Model):
    _name = 'ai.knowledge.chunk'
    _description = 'AI Knowledge Base Chunk (Vector Store)'
    _inherit = ['mail.thread']
    _order = 'id desc'

    collection_id = fields.Many2one(
        'ai.knowledge.collection',
        string="Collection",
        required=True,
        ondelete='cascade',
        index=True,
        tracking=True
    )
    title = fields.Char(string="Chunk Title", required=True, tracking=True)
    content = fields.Text(string="Chunk Text Content", required=True)
    source_reference = fields.Char(string="Source Document / URL")
    metadata_json = fields.Text(string="Metadata (JSON)", default="{}")
    
    embedding_status = fields.Selection([
        ('pending', 'Pending Embedding'),
        ('ready', 'Embedded (Ready)'),
        ('failed', 'Embedding Failed'),
    ], string="Vector Status", default='pending', index=True, tracking=True)

    active = fields.Boolean(default=True, tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            rec.with_delay().generate_embedding_job()
        return records

    def write(self, vals):
        res = super().write(vals)
        if 'content' in vals:
            for rec in self:
                rec.with_delay().generate_embedding_job()
        return res

    def generate_embedding_job(self):
        """
        Compute embedding vector using LLM provider and store in PostgreSQL.
        """
        self.ensure_one()
        if not self.content:
            return

        provider = self.collection_id.provider_id or self.env['llm.provider'].search([('active', '=', True)], limit=1)
        if not provider:
            _logger.warning("No LLM provider available for vector embeddings.")
            self.write({'embedding_status': 'failed'})
            return

        try:
            vector = provider.generate_embedding(self.content)
            self._save_vector_to_db(vector)
            self.write({'embedding_status': 'ready'})
            _logger.info("Successfully generated embedding for chunk ID %s", self.id)
        except Exception as e:
            _logger.error("Failed to generate embedding for chunk ID %s: %s", self.id, e)
            self.write({'embedding_status': 'failed'})

    def _save_vector_to_db(self, vector):
        self.ensure_one()
        cr = self.env.cr
        vector_str = "[" + ",".join(str(float(x)) for x in vector) + "]"
        vector_json = json.dumps(vector)

        try:
            cr.execute("""
                INSERT INTO ai_knowledge_embedding (chunk_id, embedding)
                VALUES (%s, %s::vector)
                ON CONFLICT (chunk_id) DO UPDATE 
                SET embedding = EXCLUDED.embedding, created_at = (NOW() AT TIME ZONE 'utc');
            """, (self.id, vector_str))
        except Exception as e:
            cr.execute("ROLLBACK TO SAVEPOINT before_save_vec;" if hasattr(cr, '_savepoint') else "")
            cr.execute("""
                INSERT INTO ai_knowledge_embedding (chunk_id, embedding_json)
                VALUES (%s, %s)
                ON CONFLICT (chunk_id) DO UPDATE 
                SET embedding_json = EXCLUDED.embedding_json, created_at = (NOW() AT TIME ZONE 'utc');
            """, (self.id, vector_json))

    @api.model
    def similarity_search(self, query_text, collection_ids=None, limit=5, threshold=0.3):
        """
        Perform vector cosine similarity search.
        """
        provider = self.env['llm.provider'].search([('active', '=', True)], limit=1)
        if not provider:
            return []

        try:
            query_vector = provider.generate_embedding(query_text)
        except Exception as e:
            _logger.error("Could not compute query embedding: %s", e)
            return []

        cr = self.env.cr
        query_vector_str = "[" + ",".join(str(float(x)) for x in query_vector) + "]"
        
        coll_filter = ""
        params = [query_vector_str]
        if collection_ids:
            coll_filter = "AND c.collection_id IN %s"
            params.append(tuple(collection_ids))
        params.extend([threshold, limit])

        try:
            cr.execute(f"""
                SELECT c.id, c.title, c.content, c.source_reference,
                       1 - (e.embedding <=> %s::vector) AS similarity
                FROM ai_knowledge_embedding e
                JOIN ai_knowledge_chunk c ON c.id = e.chunk_id
                WHERE c.active = TRUE
                {coll_filter}
                AND (1 - (e.embedding <=> %s::vector)) >= %s
                ORDER BY e.embedding <=> %s::vector ASC
                LIMIT %s;
            """, [query_vector_str] + ([tuple(collection_ids)] if collection_ids else []) + [query_vector_str, threshold, query_vector_str, limit])
            
            rows = cr.fetchall()
            results = []
            for row in rows:
                results.append({
                    'id': row[0],
                    'title': row[1],
                    'content': row[2],
                    'source': row[3],
                    'similarity': round(float(row[4]), 4),
                })
            return results
        except Exception as e:
            _logger.warning("pgvector similarity search failed (%s). Falling back to python cosine similarity.", e)
            return self._fallback_python_search(query_vector, collection_ids, limit, threshold)

    def _fallback_python_search(self, query_vector, collection_ids, limit, threshold):
        cr = self.env.cr
        coll_filter = ""
        params = []
        if collection_ids:
            coll_filter = "AND c.collection_id IN %s"
            params.append(tuple(collection_ids))

        cr.execute(f"""
            SELECT c.id, c.title, c.content, c.source_reference, e.embedding_json
            FROM ai_knowledge_embedding e
            JOIN ai_knowledge_chunk c ON c.id = e.chunk_id
            WHERE c.active = TRUE AND e.embedding_json IS NOT NULL
            {coll_filter}
        """, params)

        rows = cr.fetchall()
        scored = []

        for row in rows:
            try:
                emb = json.loads(row[4])
                dot = sum(a * b for a, b in zip(query_vector, emb))
                norm_a = math.sqrt(sum(a * a for a in query_vector))
                norm_b = math.sqrt(sum(b * b for b in emb))
                sim = dot / (norm_a * norm_b) if norm_a and norm_b else 0.0
                if sim >= threshold:
                    scored.append({
                        'id': row[0],
                        'title': row[1],
                        'content': row[2],
                        'source': row[3],
                        'similarity': round(sim, 4),
                    })
            except Exception:
                continue

        scored.sort(key=lambda x: x['similarity'], reverse=True)
        return scored[:limit]
