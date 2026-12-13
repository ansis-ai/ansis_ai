/** @odoo-module **/

import { Component, useEffect, useRef, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { renderMarkdown } from "../services/markdown";
import { MessageBubble } from "./message_bubble";
import { Composer } from "./composer";

export class ChatStage extends Component {
    static template = "ansis_ai_workspace.ChatStage";
    static components = { MessageBubble, Composer };
    static props = {};

    setup() {
        this.store = useService("ansis_ai_workspace.store");
        this.state = useState(this.store.state);
        this.transcriptRef = useRef("transcript");

        useEffect(
            () => {
                const el = this.transcriptRef.el;
                if (el) {
                    el.scrollTop = el.scrollHeight;
                }
            },
            () => [this.state.messages.length, this.state.streamBuffer.text, this.state.streaming]
        );
    }

    get activeSess() {
        return this.store.activeSession();
    }

    get streamingHtml() {
        return renderMarkdown(this.state.streamBuffer.text || "");
    }

    async onModelChange(ev) {
        const sess = this.activeSess;
        if (sess) {
            await this.store.updateSession(sess.id, { model_override: ev.target.value });
        }
    }

    async onToggleSearch() {
        const sess = this.activeSess;
        if (sess) {
            await this.store.updateSession(sess.id, { enable_web_search: !sess.enable_web_search });
        }
    }

    onToggleContextPanel() {
        this.state.contextPanelOpen = !this.state.contextPanelOpen;
    }

    openSettings() {
        this.state.activeRailTab = "settings";
    }
}
