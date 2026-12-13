/** @odoo-module **/

import { Component, useEffect, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { renderMarkdown } from "../services/markdown";
import { MessageBubble } from "./message_bubble";
import { Composer } from "./composer";

export class QuickAskDrawer extends Component {
    static template = "ansis_ai_workspace.QuickAskDrawer";
    static components = { MessageBubble, Composer };
    static props = {};

    setup() {
        this.store = useService("ansis_ai_workspace.store");
        this.state = useState(this.store.state);
        this.transcriptRef = useRef("drawerTranscript");

        useEffect(
            () => {
                const el = this.transcriptRef.el;
                if (el) {
                    el.scrollTop = el.scrollHeight;
                }
            },
            () => [this.state.drawerOpen, this.state.messages.length, this.state.streamBuffer.text]
        );
    }

    get streamingHtml() {
        return renderMarkdown(this.state.streamBuffer.text || "");
    }

    closeDrawer() {
        this.store.toggleDrawer(false);
    }

    async openFull() {
        await this.store.openFullWorkspace();
    }

    async openInDiscuss() {
        await this.store.openAgentInDiscuss();
    }
}

registry.category("main_components").add("ansis_ai_workspace.QuickAskDrawer", {
    Component: QuickAskDrawer,
});
