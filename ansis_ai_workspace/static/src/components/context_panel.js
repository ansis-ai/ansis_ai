/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

export class ContextPanel extends Component {
    static template = "ansis_ai_workspace.ContextPanel";
    static props = {};

    setup() {
        this.store = useService("ansis_ai_workspace.store");
        this.notification = useService("notification");
        this.state = useState(this.store.state);
        this.local = useState({
            personaOpen: false,
            personaLoading: false,
            personaAgentId: null,
            identity: null,
            soulMd: "",
            agentsMd: "",
            referenceMd: "",
            skills: [],
            canEdit: false,
            editing: false,
        });
    }

    get activeSess() {
        return this.store.activeSession();
    }

    get sessionAttachments() {
        const seen = new Set();
        const out = [];
        for (const msg of this.state.messages || []) {
            for (const att of msg.attachments || []) {
                if (!seen.has(att.id)) {
                    seen.add(att.id);
                    out.push(att);
                }
            }
        }
        return out;
    }

    get totalTokens() {
        const sess = this.activeSess;
        if (sess && sess.total_tokens_used) {
            return sess.total_tokens_used;
        }
        return (this.state.messages || []).reduce((acc, m) => acc + (m.token_count || 0), 0);
    }

    get formattedCostUsd() {
        const sess = this.activeSess;
        const val = (sess && typeof sess.total_cost_usd === "number")
            ? sess.total_cost_usd
            : (this.state.messages || []).reduce((acc, m) => acc + (m.estimated_cost_usd || 0), 0);
        return `$${val.toFixed(4)}`;
    }

    async togglePersona() {
        const sess = this.activeSess;
        if (!sess || !sess.agent_id) {
            return;
        }
        this.local.personaOpen = !this.local.personaOpen;
        if (this.local.personaOpen) {
            await this.fetchPersona(sess.agent_id);
        }
    }

    async fetchPersona(agentId) {
        this.local.personaLoading = true;
        try {
            const data = await this.store.loadBotPersona(agentId);
            if (data) {
                this.local.personaAgentId = data.agent_id;
                this.local.identity = data.identity || null;
                this.local.soulMd = data.soul_md || "";
                this.local.agentsMd = data.agents_md || "";
                this.local.referenceMd = data.reference_md || "";
                this.local.skills = data.skills || [];
                this.local.canEdit = !!data.can_edit;
                this.local.editing = false;
            }
        } catch (err) {
            this.notification.add(err?.data?.message || err?.message || "Failed to load bot persona.", { type: "danger" });
        } finally {
            this.local.personaLoading = false;
        }
    }

    async savePersona() {
        if (!this.local.personaAgentId) {
            return;
        }
        this.local.personaLoading = true;
        try {
            await this.store.saveBotPersona(
                this.local.personaAgentId,
                this.local.soulMd,
                this.local.agentsMd,
                this.local.referenceMd,
            );
            this.local.editing = false;
            this.notification.add("SOUL.md, AGENTS.md, and REFERENCE.md saved.", { type: "success" });
        } catch (err) {
            this.notification.add(err?.data?.message || err?.message || "Failed to save persona.", { type: "danger" });
        } finally {
            this.local.personaLoading = false;
        }
    }

    async openViewingRecord() {
        const rec = this.state.viewingRecord;
        if (rec) {
            await this.store.openOdooRecord(rec.res_model, rec.res_id);
        }
    }
}
