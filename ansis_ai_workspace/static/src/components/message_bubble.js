/** @odoo-module **/

import { Component } from "@odoo/owl";
import { renderMarkdown } from "../services/markdown";
import { ApprovalCard } from "./approval_card";

export class MessageBubble extends Component {
    static template = "ansis_ai_workspace.MessageBubble";
    static components = { ApprovalCard };
    static props = {
        message: Object,
    };

    get contentHtml() {
        return renderMarkdown(this.props.message.content || "");
    }

    get thinkingHtml() {
        return renderMarkdown(this.props.message.thinking || "");
    }

    get usageMetaText() {
        const msg = this.props.message || {};
        if (msg.role !== "assistant") {
            return "";
        }
        const parts = [];
        const model = msg.model_name || (msg.metadata && msg.metadata.model) || "";
        if (model) {
            parts.push(model);
        }
        const totalTok = msg.token_count || ((msg.input_tokens || 0) + (msg.output_tokens || 0) + (msg.thought_tokens || 0));
        if (totalTok > 0) {
            parts.push(`${totalTok.toLocaleString()} tok`);
        }
        if (typeof msg.estimated_cost_usd === "number" && msg.estimated_cost_usd > 0) {
            parts.push(`$${msg.estimated_cost_usd.toFixed(4)}`);
        }
        if (msg.duration_ms && msg.duration_ms > 0) {
            parts.push(`${(msg.duration_ms / 1000).toFixed(1)}s`);
        }
        return parts.join(" · ");
    }
}
