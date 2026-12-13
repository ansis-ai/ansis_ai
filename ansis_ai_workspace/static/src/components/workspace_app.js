/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { LeftRail } from "./left_rail";
import { ChatSidebar } from "./chat_sidebar";
import { ChatStage } from "./chat_stage";
import { ContextPanel } from "./context_panel";
import { ByokSettings } from "./byok_settings";
import { ApprovalCard } from "./approval_card";

export class WorkspaceApp extends Component {
    static template = "ansis_ai_workspace.WorkspaceApp";
    static components = {
        LeftRail,
        ChatSidebar,
        ChatStage,
        ContextPanel,
        ByokSettings,
        ApprovalCard,
    };
    static props = ["*"];

    setup() {
        this.store = useService("ansis_ai_workspace.store");
        this.state = useState(this.store.state);

        onWillStart(async () => {
            if (!this.state.loaded) {
                await this.store.bootstrap();
            }
        });
    }

    async jumpToSession(sessionId) {
        if (!sessionId) {
            return;
        }
        this.state.activeRailTab = "chats";
        await this.store.selectSession(sessionId);
    }
}

registry.category("actions").add("ansis_ai_workspace.app", WorkspaceApp);
