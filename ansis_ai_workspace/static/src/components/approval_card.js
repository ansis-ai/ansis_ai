/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

export class ApprovalCard extends Component {
    static template = "ansis_ai_workspace.ApprovalCard";
    static props = {
        approval: Object,
    };

    setup() {
        this.store = useService("ansis_ai_workspace.store");
        this.notification = useService("notification");
        this.local = useState({
            busy: false,
            answer: "",
        });
    }

    get formattedArgs() {
        const args = this.props.approval.arguments;
        if (!args || (typeof args === "object" && !Object.keys(args).length)) {
            return "";
        }
        try {
            return JSON.stringify(args, null, 2);
        } catch {
            return String(args);
        }
    }

    async decide(decision) {
        this.local.busy = true;
        try {
            await this.store.resolveApproval(this.props.approval.id, decision);
        } catch (err) {
            this.notification.add(err?.message || "Failed to submit approval.", { type: "danger" });
        } finally {
            this.local.busy = false;
        }
    }

    async submitClarification(answerText) {
        const clean = (answerText || "").trim();
        if (!clean) {
            return;
        }
        this.local.busy = true;
        try {
            await this.store.resolveApproval(this.props.approval.id, "once", clean);
            this.local.answer = "";
        } catch (err) {
            this.notification.add(err?.message || "Failed to send answer.", { type: "danger" });
        } finally {
            this.local.busy = false;
        }
    }
}
