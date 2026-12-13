/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

export class ChatSidebar extends Component {
    static template = "ansis_ai_workspace.ChatSidebar";
    static props = {};

    setup() {
        this.store = useService("ansis_ai_workspace.store");
        this.state = useState(this.store.state);
        this.searchTimer = null;
    }

    async onNewChat() {
        await this.store.createSession();
    }

    async onStartWithBot(botId) {
        await this.store.createSession(botId);
    }

    async onSelectSession(sessionId) {
        await this.store.selectSession(sessionId);
    }

    async onTogglePin(sess) {
        await this.store.updateSession(sess.id, { pinned: !sess.pinned });
        await this.store.bootstrap({ selectFirst: false });
    }

    async onToggleArchive(sess) {
        await this.store.updateSession(sess.id, { archived: !sess.archived });
        await this.store.bootstrap({ selectFirst: false });
    }

    async onToggleArchived(ev) {
        this.state.includeArchived = ev.target.checked;
        await this.store.bootstrap({ selectFirst: false });
    }

    onSearchInput(ev) {
        this.state.searchQuery = ev.target.value;
        clearTimeout(this.searchTimer);
        this.searchTimer = setTimeout(() => {
            this.store.bootstrap({ selectFirst: false });
        }, 250);
    }
}
