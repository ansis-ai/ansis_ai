# -*- coding: utf-8 -*-
import json
import logging
import math
from odoo import api, fields, models
from ..hooks import ensure_memory_vector_table

_logger = logging.getLogger(__name__)


class AIAgentMemory(models.Model):
    _name = 'ai.agent.memory'
    _description = 'AI Agent Long-Term User Memory & Facts (pgvector-backed)'
    _order = 'importance desc, write_date desc'

    user_id = fields.Many2one(
        'res.users',
        string="Human User",
        required=True,
        ondelete='cascade',
        index=True,
        help="The human user this memory is associated with.",
    )
    agent_id = fields.Many2one(
        'res.users',
        string="Learned By Agent",
        domain=[('is_ai_agent', '=', True)],
        ondelete='set null',
        help="Optional AI Agent that learned this memory.",
    )
    memory_type = fields.Selection([
        ('fact', 'Fact'),
        ('preference', 'User Preference'),
        ('decision', 'Decision'),
        ('policy', 'Policy / Rule'),
        ('episode', 'Session Episode'),
    ], string="Type", default='fact', index=True)
    key = fields.Char(
        string="Topic / Fact Key",
        required=True,
        index=True,
        help="Summary topic or key of the memory (e.g. 'preferred_currency', 'project_name', 'reporting_format').",
    )
    value = fields.Text(
        string="Memory Detail / Fact",
        required=True,
        help="The exact fact, preference, or context learned.",
    )
    importance = fields.Float(
        string="Importance (1-10)",
        default=5.0,
        help="Priority/Importance score from 1.0 (trivial) to 10.0 (critical).",
    )
    source_session_id = fields.Many2one(
        'ai.agent.session',
        string="Source Session",
        ondelete='set null',
    )
    embedding_status = fields.Selection([
        ('pending', 'Pending'),
        ('ready', 'Indexed (pgvector)'),
        ('failed', 'Unavailable'),
    ], string="Vector Status", default='pending', index=True)
    active = fields.Boolean(default=True)

    def _get_embedding_provider(self, provider=None):
        if provider and provider.active:
            return provider
        return self.env['llm.provider'].sudo().search([
            ('active', '=', True),
            ('embedding_model', '!=', False),
        ], order='sequence asc, id asc', limit=1)

    def _save_memory_vector(self, vector):
        self.ensure_one()
        ensure_memory_vector_table(self.env.cr)
        cr = self.env.cr
        vec_json = json.dumps([float(x) for x in vector])
        if len(vector) == 1536:
            vec_str = "[" + ",".join(str(float(x)) for x in vector) + "]"
            try:
                with cr.savepoint():
                    cr.execute("""
                        INSERT INTO ai_agent_memory_embedding (memory_id, embedding, embedding_json)
                        VALUES (%s, %s::vector, %s)
                        ON CONFLICT (memory_id) DO UPDATE
                        SET embedding = EXCLUDED.embedding,
                            embedding_json = EXCLUDED.embedding_json,
                            created_at = (NOW() AT TIME ZONE 'utc');
                    """, (self.id, vec_str, vec_json))
                    return
            except Exception as exc:
                _logger.debug("pgvector insert fallback to JSON for memory %s: %s", self.id, exc)

        with cr.savepoint():
            cr.execute("""
                INSERT INTO ai_agent_memory_embedding (memory_id, embedding_json)
                VALUES (%s, %s)
                ON CONFLICT (memory_id) DO UPDATE
                SET embedding_json = EXCLUDED.embedding_json,
                    created_at = (NOW() AT TIME ZONE 'utc');
            """, (self.id, vec_json))

    def compute_embedding(self, provider=None):
        """Compute and persist vector embedding for each memory record."""
        prov = self._get_embedding_provider(provider)
        if not prov:
            self.write({'embedding_status': 'pending'})
            return False
        for rec in self:
            text_to_embed = f"[{rec.memory_type or 'fact'}] {rec.key}: {rec.value}"
            try:
                vec = prov.generate_embedding(text_to_embed)
                if vec:
                    rec._save_memory_vector(vec)
                    rec.write({'embedding_status': 'ready'})
            except Exception as exc:
                _logger.debug("Memory embedding skipped for %s: %s", rec.id, exc)
                rec.write({'embedding_status': 'failed'})
        return True

    @api.model
    def get_top_memories(self, user, limit=15):
        """Retrieve top active memories for a given user."""
        return self.search([
            ('user_id', '=', user.id),
            ('active', '=', True),
        ], order='importance desc, write_date desc', limit=limit)

    @api.model
    def semantic_search(self, user, query_text, limit=8, threshold=0.25, provider=None):
        """
        Perform pgvector HNSW cosine similarity search over the user's long-term memories.
        Falls back to Python cosine similarity and then keyword ILIKE search when needed.
        """
        if not user or not (query_text or '').strip():
            return []

        prov = self._get_embedding_provider(provider)
        if prov:
            try:
                query_vector = prov.generate_embedding(query_text.strip())
            except Exception:
                query_vector = None
        else:
            query_vector = None

        if query_vector:
            ensure_memory_vector_table(self.env.cr)
            cr = self.env.cr
            if len(query_vector) == 1536:
                vec_str = "[" + ",".join(str(float(x)) for x in query_vector) + "]"
                try:
                    with cr.savepoint():
                        cr.execute("""
                            SELECT m.id, 1 - (e.embedding <=> %s::vector) AS similarity
                            FROM ai_agent_memory_embedding e
                            JOIN ai_agent_memory m ON m.id = e.memory_id
                            WHERE m.user_id = %s
                              AND m.active = TRUE
                              AND e.embedding IS NOT NULL
                              AND (1 - (e.embedding <=> %s::vector)) >= %s
                            ORDER BY e.embedding <=> %s::vector ASC
                            LIMIT %s;
                        """, (vec_str, user.id, vec_str, float(threshold), vec_str, int(limit)))
                        rows = cr.fetchall()
                        if rows:
                            ids = [r[0] for r in rows]
                            sim_map = {r[0]: round(float(r[1]), 4) for r in rows}
                            recs = self.browse(ids).exists()
                            ordered = sorted(recs, key=lambda r: sim_map.get(r.id, 0.0), reverse=True)
                            return ordered
                except Exception as exc:
                    _logger.debug("pgvector memory query fallback to JSON cosine: %s", exc)

            # Pure Python cosine fallback over embedding_json
            try:
                with cr.savepoint():
                    cr.execute("""
                        SELECT m.id, e.embedding_json
                        FROM ai_agent_memory_embedding e
                        JOIN ai_agent_memory m ON m.id = e.memory_id
                        WHERE m.user_id = %s
                          AND m.active = TRUE
                          AND e.embedding_json IS NOT NULL
                    """, (user.id,))
                    rows = cr.fetchall()
                norm_q = math.sqrt(sum(a * a for a in query_vector))
                scored = []
                for mem_id, emb_json in rows:
                    try:
                        emb = json.loads(emb_json)
                        norm_e = math.sqrt(sum(b * b for b in emb))
                        if not norm_q or not norm_e:
                            continue
                        sim = sum(a * b for a, b in zip(query_vector, emb)) / (norm_q * norm_e)
                        if sim >= float(threshold):
                            scored.append((mem_id, sim))
                    except Exception:
                        continue
                if scored:
                    scored.sort(key=lambda x: x[1], reverse=True)
                    top_ids = [m_id for m_id, _ in scored[:int(limit)]]
                    return self.browse(top_ids).exists()
            except Exception as exc:
                _logger.debug("Python cosine fallback failed: %s", exc)

        # Keyword fallback when no embedding provider/key is active
        tokens = [t.strip() for t in query_text.split() if len(t.strip()) >= 3][:4]
        if not tokens:
            return self.browse([])
        domain = [('user_id', '=', user.id), ('active', '=', True)]
        if len(tokens) == 1:
            domain += ['|', ('key', 'ilike', tokens[0]), ('value', 'ilike', tokens[0])]
        else:
            ors = []
            for _ in range(len(tokens) * 2 - 1):
                ors.append('|')
            for tok in tokens:
                ors.append(('key', 'ilike', tok))
                ors.append(('value', 'ilike', tok))
            domain += ors
        return self.search(domain, order='importance desc, write_date desc', limit=limit)

    @api.model
    def recall_for_prompt(self, user, query_text='', top_pinned=5, semantic_limit=5, provider=None):
        """Merge high-importance pinned memories with pgvector semantic recall (deduplicated)."""
        pinned = self.get_top_memories(user, limit=top_pinned)
        semantic = self.semantic_search(user, query_text, limit=semantic_limit, provider=provider) if query_text else self.browse([])
        seen = set()
        merged = []
        for rec in list(pinned) + list(semantic):
            if rec.id not in seen:
                seen.add(rec.id)
                merged.append(rec)
        return self.browse([r.id for r in merged])

    @api.model
    def upsert_memory(
        self,
        user_id,
        key,
        value,
        importance=5.0,
        agent_id=None,
        session_id=None,
        memory_type='fact',
    ):
        """Insert or update a memory record for a user and index into pgvector if available."""
        existing = self.search([
            ('user_id', '=', user_id),
            ('key', '=', key),
        ], limit=1)
        if existing:
            existing.write({
                'value': value,
                'memory_type': memory_type or existing.memory_type or 'fact',
                'importance': max(existing.importance, float(importance)),
                'agent_id': agent_id or existing.agent_id.id,
                'source_session_id': session_id or existing.source_session_id.id,
                'active': True,
            })
            rec = existing
        else:
            rec = self.create({
                'user_id': user_id,
                'key': key,
                'value': value,
                'memory_type': memory_type or 'fact',
                'importance': float(importance),
                'agent_id': agent_id,
                'source_session_id': session_id,
                'active': True,
            })
        # Best-effort embedding generation (never fail upsert if embedding provider is offline)
        try:
            rec.compute_embedding()
        except Exception:
            pass
        return rec
