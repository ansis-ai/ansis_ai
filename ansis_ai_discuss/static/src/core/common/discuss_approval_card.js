/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";

export class DiscussApprovalCard extends Component {
    static template = "ansis_ai_discuss.DiscussApprovalCard";
    static props = {
        approval: Object,
        messageId: { type: Number, optional: true },
    };

    setup() {
        this.notification = useService("notification");
        this.state = useState({
            busy: false,
            answer: "",
            resolvedOverride: null,
        });
    }

    get approval() {
        return this.state.resolvedOverride || this.props.approval || {};
    }

    get formattedArgs() {
        const args = this.approval.arguments;
        if (!args || (typeof args === "object" && !Object.keys(args).length)) {
            return "";
        }
        try {
            return JSON.stringify(args, null, 2);
        } catch {
            return String(args);
        }
    }

    get statusBadgeLabel() {
        const st = this.approval.status;
        if (st === "approved") {
            return this.approval.decision_scope === "session" ? "Allowed for Session" : "Approved";
        }
        if (st === "rejected") {
            return "Denied";
        }
        return "Needs You";
    }

    async decide(decision) {
        if (!this.approval.id || this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const res = await rpc("/ansis_ai/discuss/approval/resolve", {
                approval_id: this.approval.id,
                decision,
                message_id: this.props.messageId || null,
            });
            if (res && res.approval) {
                this.state.resolvedOverride = res.approval;
            }
        } catch (err) {
            this.notification.add(err?.data?.message || err?.message || "Failed to resolve request.", {
                type: "danger",
            });
        } finally {
            this.state.busy = false;
        }
    }

    async submitAnswer(answerText) {
        const clean = (answerText || "").trim();
        if (!clean || !this.approval.id || this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const res = await rpc("/ansis_ai/discuss/approval/resolve", {
                approval_id: this.approval.id,
                decision: "once",
                answer: clean,
                message_id: this.props.messageId || null,
            });
            if (res && res.approval) {
                this.state.resolvedOverride = res.approval;
            }
            this.state.answer = "";
        } catch (err) {
            this.notification.add(err?.data?.message || err?.message || "Failed to send answer.", {
                type: "danger",
            });
        } finally {
            this.state.busy = false;
        }
    }
}
